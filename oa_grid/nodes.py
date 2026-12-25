from __future__ import annotations

import base64
import io
import os
import wave

import folder_paths
import av
import numpy as np
import torch
from comfy.model_management import InterruptProcessingException, processing_interrupted
from comfy_api.latest import ComfyAPI, ComfyExtension, InputImpl, IO, Types
from comfy_extras.nodes_audio import load as load_audio
from PIL import Image
from server import PromptServer

from . import client
from .account import Account

# A "__" user directory: ComfyUI does not serve it over HTTP.
account = Account(os.path.join(folder_paths.get_system_user_directory("openalchemy"), "account.json"))
api = ComfyAPI()

IMAGE_MODELS = ["kanaoka-2.5", "kanaoka-2.5-pe", "kanaoka-2.3", "kanaoka-2.3-anime", "kanaoka-2.1", "kanaoka-2.1-pe",
                "kanaoka-2.1-base"]
NO_LORA = "none"
LORAS = {
    "gpt-anime": "2.3-anime",
    "flat-anime": "2.5, 2.1, 2.1-base",
    "stardust": "2.5",
    "fusal-v3": "2.1, 2.1-base; start the prompt with \"fusal style.\"",
    "consistency": "2.1-base; edits that leave the rest of the picture alone",
    "anime-consistency": "2.1-base; the same anime character in a new pose or expression",
    "multiple-angles": "2.1-base; start the prompt with \"<mva>\", then the angle",
    "filmstills-q21": "2.1-base; realistic film stills",
    "chibi-st2500": "2.1-base; start the prompt with \"zenlesszonezero_chibi\"",
}
MAX_I2V = "kantoku-3-max-i2v"
VIDEO_MODELS = [MAX_I2V, "kantoku-2-i2v"]
MAX_REF = "kantoku-3-max-ref"
# 1080P is a 768P render enlarged on the GPU; 1080P-NATIVE is rendered at 1080P.
MAX_RESOLUTIONS = ["480P", "720P", "768P", "1080P", "1080P-NATIVE"]
HD_TIP = "1080P is rendered at 768P and enlarged; 1080P-NATIVE is rendered at 1080P, takes longer and costs more per second."
RESOLUTIONS = {MAX_I2V: MAX_RESOLUTIONS, "kantoku-2-i2v": ["480P", "576P", "720P"]}
LANGUAGES = ["en", "ja", "zh", "ko", "de", "fr", "ru", "pt", "es", "it"]


def _png(image: torch.Tensor) -> bytes:
    """The first picture of a [B, H, W, C] batch."""
    pixels = (image[0].cpu().numpy() * 255).clip(0, 255).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(pixels).save(out, "PNG")
    return out.getvalue()


def _tensor(data: bytes) -> torch.Tensor:
    picture = Image.open(io.BytesIO(data)).convert("RGB")
    return torch.from_numpy(np.array(picture, dtype=np.float32) / 255.0).unsqueeze(0)


def _wav(audio: dict) -> bytes:
    samples = audio["waveform"][0].cpu().numpy()  # [channels, samples]
    pcm = (samples.T.clip(-1, 1) * 32767).astype("<i2")
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(samples.shape[0])
        f.setsampwidth(2)
        f.setframerate(int(audio["sample_rate"]))
        f.writeframes(pcm.tobytes())
    return out.getvalue()


def _audio(data: bytes) -> dict:
    samples, rate = load_audio(io.BytesIO(data))
    return {"waveform": samples.unsqueeze(0), "sample_rate": rate}


def _with_sound(clip: io.BytesIO, audio: dict) -> io.BytesIO:
    """The clip with this sound in place of its own. The picture is copied, not encoded again, so the clip still joins
    with other clips of the same model."""
    clip.seek(0)
    out = io.BytesIO()
    with av.open(clip) as source, av.open(out, "w", format="mp4") as target:
        picture = source.streams.video[0]
        video = target.add_stream_from_template(picture)
        sound = target.add_stream("aac", rate=48000, layout="stereo")
        for packet in source.demux(picture):
            if packet.dts is not None:
                packet.stream = video
                target.mux(packet)
        wave = audio["waveform"][0]
        if picture.duration:
            wave = wave[:, :round(float(picture.duration * picture.time_base) * audio["sample_rate"])]
        frame = av.AudioFrame.from_ndarray(wave.contiguous().cpu().numpy(), format="fltp",
                                           layout="mono" if len(wave) == 1 else "stereo")
        frame.sample_rate = audio["sample_rate"]
        frame.pts = 0
        for f in (*av.AudioResampler("fltp", "stereo", 48000).resample(frame), None):
            target.mux(sound.encode(f))
    out.seek(0)
    return out


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _reporter(node_id: str):
    async def update(job: dict) -> None:
        cost = job.get("credits") or job.get("estimated_credits")
        text = f"OpenAlchemy: {job.get('stage') or job['status']}"
        if cost:
            text += f" · {float(cost):g} credits" + ("" if job.get("credits") else " (estimate)")
        PromptServer.instance.send_progress_text(text, node_id)
        if job.get("progress") is not None:
            await api.execution.set_progress(job["progress"], 100, node_id=node_id)
    return update


async def _run(job):
    try:
        return await job
    except client.Cancelled:
        raise InterruptProcessingException()


async def _media(path: str, body: dict, node_id: str) -> bytes:
    return await _run(client.make_media(path, account.key(), body, interrupted=processing_interrupted,
                                        on_update=_reporter(node_id)))


async def _video(body: dict, generate_audio: bool, audio: dict | None, node_id: str) -> IO.NodeOutput:
    if generate_audio and audio is not None:
        raise ValueError("Connect audio or turn on generate_audio, not both.")
    if audio is not None:
        body["audio_url"] = _b64(_wav(audio))
    if generate_audio:
        body["advanced"] = {"audio_mode": "generate"}
    data = await _media(client.VIDEOS, body, node_id)
    return IO.NodeOutput(InputImpl.VideoFromFile(io.BytesIO(data)))


def _seed():
    # Fixed by default: a new seed on every Run would spend credits on every Run.
    return IO.Int.Input("seed", default=0, min=0, max=2**32 - 1, control_after_generate=IO.ControlAfterGenerate.fixed)


class OpenAlchemyImage(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="OpenAlchemyImage",
            display_name="OpenAlchemy Image",
            category="OpenAlchemy",
            description="Draws a picture on the OpenAlchemy Grid, or edits the connected pictures. Uses credits.",
            inputs=[
                IO.Combo.Input("model", options=IMAGE_MODELS, default=IMAGE_MODELS[0],
                               tooltip="kanaoka-2.3 and kanaoka-2.3-anime take no reference pictures."),
                IO.String.Input("prompt", multiline=True),
                IO.Int.Input("width", default=1024, min=256, max=4096, step=32),
                IO.Int.Input("height", default=1024, min=256, max=4096, step=32,
                             tooltip="Up to 4096 on kanaoka-2.5, 2048 on 2.3, 1536 on 2.1."),
                _seed(),
                *[IO.Image.Input(f"image_{i}", optional=True, tooltip=f"<Picture {i}> to edit from.")
                  for i in range(1, 5)],
                IO.Combo.Input("lora", options=[NO_LORA, *LORAS], default=NO_LORA, optional=True,
                               tooltip="Each LoRA goes with certain kanaoka models:\n"
                                       + "\n".join(f"{name}: {use}" for name, use in LORAS.items())),
                IO.Float.Input("lora_strength", default=0.8, min=0, max=2, step=0.05, optional=True),
            ],
            outputs=[IO.Image.Output()],
            hidden=[IO.Hidden.unique_id],
        )

    @classmethod
    async def execute(cls, model, prompt, width, height, seed, image_1=None, image_2=None, image_3=None, image_4=None,
                      lora=NO_LORA, lora_strength=0.8):
        fields = {"model": model, "prompt": prompt, "size": f"{width}x{height}", "seed": seed}
        if lora != NO_LORA:
            fields.update(lora=lora, lora_strength=lora_strength)
        references = [_png(i) for i in (image_1, image_2, image_3, image_4) if i is not None]
        data = await _run(client.make_image(account.key(), fields, references, interrupted=processing_interrupted,
                                            on_update=_reporter(cls.hidden.unique_id)))
        return IO.NodeOutput(_tensor(data))


class OpenAlchemyImageToVideo(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="OpenAlchemyImageToVideo",
            display_name="OpenAlchemy Image to Video",
            category="OpenAlchemy",
            description="Makes a clip from a first frame on the OpenAlchemy Grid. Uses credits per second of video.",
            inputs=[
                IO.Combo.Input("model", options=VIDEO_MODELS, default=VIDEO_MODELS[0]),
                IO.Image.Input("first_frame"),
                IO.String.Input("prompt", multiline=True),
                IO.Int.Input("duration", default=5, min=1, max=60, tooltip="Seconds. Each model has its own limit."),
                IO.Combo.Input("resolution", options=["480P", "576P", "720P", "768P", "1080P", "1080P-NATIVE"], default="720P",
                               tooltip="; ".join(f"{m}: {', '.join(r)}" for m, r in RESOLUTIONS.items()) + ". " + HD_TIP),
                IO.Boolean.Input("generate_audio", default=False, tooltip=f"{MAX_I2V} only."),
                _seed(),
                IO.Image.Input("last_frame", optional=True),
                IO.Audio.Input("audio", optional=True, tooltip=f"{MAX_I2V} only: the clip is drawn to this soundtrack."),
            ],
            outputs=[IO.Video.Output()],
            hidden=[IO.Hidden.unique_id],
        )

    @classmethod
    async def execute(cls, model, first_frame, prompt, duration, resolution, generate_audio, seed,
                      last_frame=None, audio=None):
        if model != MAX_I2V and (generate_audio or audio is not None):
            raise ValueError(f"Sound goes with {MAX_I2V} only.")
        if resolution not in RESOLUTIONS[model]:
            raise ValueError(f"{model} makes {', '.join(RESOLUTIONS[model])}, not {resolution}.")
        body = {"model": model, "mode": "i2v", "prompt": prompt, "duration": duration, "resolution": resolution,
                "seed": seed, "first_frame_url": _b64(_png(first_frame))}
        if last_frame is not None:
            body["last_frame_url"] = _b64(_png(last_frame))
        return await _video(body, generate_audio, audio, cls.hidden.unique_id)


class OpenAlchemyReferenceToVideo(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="OpenAlchemyReferenceToVideo",
            display_name="OpenAlchemy Reference to Video",
            category="OpenAlchemy",
            description="Makes a clip with the characters, places and things of the connected pictures on the "
                        "OpenAlchemy Grid. Uses credits per second of video.",
            inputs=[
                IO.Combo.Input("model", options=[MAX_REF], default=MAX_REF),
                IO.Image.Input("image_1", tooltip="<Picture 1> in the prompt."),
                IO.String.Input("prompt", multiline=True,
                                tooltip="Name the connected pictures as <Picture 1>, <Picture 2>…"),
                IO.Int.Input("duration", default=5, min=1, max=60, tooltip="Seconds."),
                IO.Combo.Input("resolution", options=MAX_RESOLUTIONS, default="720P", tooltip=HD_TIP),
                IO.Combo.Input("aspect_ratio", options=["16:9", "9:16", "1:1", "4:3", "3:4", "2.4:1"], default="16:9"),
                IO.Boolean.Input("generate_audio", default=False,
                                 tooltip="Speech and sound from the prompt. Write the spoken lines in it."),
                _seed(),
                *[IO.Image.Input(f"image_{i}", optional=True, tooltip=f"<Picture {i}> in the prompt.")
                  for i in range(2, 5)],
                IO.Audio.Input("audio", optional=True, tooltip="The clip is drawn to this soundtrack."),
                IO.Image.Input("first_frame", optional=True, tooltip="The clip starts on exactly this picture."),
                *[IO.Audio.Input(f"voice_{i}", optional=True,
                                 tooltip=f"<Audio {i}> in the prompt: a voice to speak its lines in. "
                                         "Turn on generate_audio.")
                  for i in range(1, 3)],
            ],
            outputs=[IO.Video.Output()],
            hidden=[IO.Hidden.unique_id],
        )

    @classmethod
    async def execute(cls, model, image_1, prompt, duration, resolution, aspect_ratio, generate_audio, seed,
                      image_2=None, image_3=None, image_4=None, audio=None,
                      first_frame=None, voice_1=None, voice_2=None):
        voices = [_b64(_wav(v)) for v in (voice_1, voice_2) if v is not None]
        if voices and not generate_audio:
            raise ValueError("Turn on generate_audio to use a voice.")
        body = {"model": model, "mode": "ref", "prompt": prompt, "duration": duration, "resolution": resolution,
                "aspect_ratio": aspect_ratio, "seed": seed,
                "reference_image_urls": [_b64(_png(i)) for i in (image_1, image_2, image_3, image_4) if i is not None]}
        if first_frame is not None:
            body["first_frame_url"] = _b64(_png(first_frame))
        if voices:
            body["reference_audio_urls"] = voices
        return await _video(body, generate_audio, audio, cls.hidden.unique_id)


class OpenAlchemyVoice(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="OpenAlchemyVoice",
            display_name="OpenAlchemy Voice",
            category="OpenAlchemy",
            description="Makes a new voice from a description on the OpenAlchemy Grid, speaking one line. Connect it to "
                        "OpenAlchemy Speech or to a voice of OpenAlchemy Reference to Video. Uses credits.",
            inputs=[
                IO.Combo.Input("model", options=["kagura-voice-design"], default="kagura-voice-design"),
                IO.String.Input("description", multiline=True,
                                tooltip="Age, gender, tone, pace, accent. Up to 500 characters."),
                IO.String.Input("line", multiline=True, tooltip="What the voice says. Up to 200 characters."),
                IO.Combo.Input("language", options=LANGUAGES, default="en"),
            ],
            outputs=[IO.Audio.Output("voice"), IO.String.Output("spoken_line", display_name="line")],
            hidden=[IO.Hidden.unique_id],
        )

    @classmethod
    async def execute(cls, model, description, line, language):
        item = {"instruct": description, "text": line, "language": language}
        data = await _run(client.design_voice(account.key(), item, interrupted=processing_interrupted,
                                              on_update=_reporter(cls.hidden.unique_id)))
        return IO.NodeOutput(_audio(data), line)


class OpenAlchemySpeech(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="OpenAlchemySpeech",
            display_name="OpenAlchemy Speech",
            category="OpenAlchemy",
            description="Reads text aloud in the connected voice on the OpenAlchemy Grid. Uses credits per second.",
            inputs=[
                IO.Combo.Input("model", options=["kagura-voice"], default="kagura-voice"),
                IO.Audio.Input("voice", tooltip="A few seconds of the voice to read in."),
                IO.String.Input("voice_line", force_input=True, tooltip="The words spoken in that voice clip."),
                IO.String.Input("text", multiline=True),
                IO.Float.Input("speed", default=1, min=0.5, max=2, step=0.05),
            ],
            outputs=[IO.Audio.Output()],
        )

    @classmethod
    async def execute(cls, model, voice, voice_line, text, speed):
        return IO.NodeOutput(_audio(await client.speak(account.key(), {
            "model": model, "input": text, "speed": speed, "response_format": "wav",
            "voice": "custom", "ref_audio_b64": _b64(_wav(voice)), "ref_text": voice_line, "ref_lang": "auto"})))


class OpenAlchemySoundEffects(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="OpenAlchemySoundEffects",
            display_name="OpenAlchemy Sound Effects",
            category="OpenAlchemy",
            description="Watches a silent clip and makes the sound for it on the OpenAlchemy Grid. Uses credits.",
            inputs=[
                IO.Combo.Input("model", options=["kagura-audio"], default="kagura-audio"),
                IO.Video.Input("video"),
                IO.String.Input("prompt", multiline=True, tooltip="The sounds to hear."),
                IO.String.Input("negative_prompt", default="music, speech", tooltip="The sounds to leave out."),
                _seed(),
            ],
            outputs=[IO.Video.Output(tooltip="The clip with the new sound in place of its own."), IO.Audio.Output()],
            hidden=[IO.Hidden.unique_id],
        )

    @classmethod
    async def execute(cls, model, video, prompt, negative_prompt, seed):
        clip = io.BytesIO()
        video.save_to(clip, format=Types.VideoContainer.MP4)
        audio = _audio(await _media(client.SOUND_EFFECTS, {
            "model": model, "video_url": _b64(clip.getvalue()), "prompt": prompt, "negative_prompt": negative_prompt,
            "seed": seed}, cls.hidden.unique_id))
        return IO.NodeOutput(InputImpl.VideoFromFile(_with_sound(clip, audio)), audio)


class OpenAlchemySong(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="OpenAlchemySong",
            display_name="OpenAlchemy Song",
            category="OpenAlchemy",
            description="Makes a whole song of a few minutes on the OpenAlchemy Grid. Uses credits per song.",
            inputs=[
                IO.Combo.Input("model", options=["kagura-song"], default="kagura-song"),
                IO.String.Input("style", multiline=True, tooltip="Language, genre, instruments, voice, tempo."),
                IO.String.Input("lyrics", multiline=True, default="",
                                tooltip="[Verse], [Chorus] … on their own lines. Empty: instrumental."),
                IO.Int.Input("seed", default=0, min=0, max=2**31 - 1,
                             control_after_generate=IO.ControlAfterGenerate.fixed),
            ],
            outputs=[IO.Audio.Output()],
            hidden=[IO.Hidden.unique_id],
        )

    @classmethod
    async def execute(cls, model, style, lyrics, seed):
        body = {"model": model, "prompt": style, "lyrics": lyrics, "seed": seed}
        return IO.NodeOutput(_audio(await _media(client.SONGS, body, cls.hidden.unique_id)))


class OpenAlchemyExtension(ComfyExtension):
    async def get_node_list(self):
        return [OpenAlchemyImage, OpenAlchemyImageToVideo, OpenAlchemyReferenceToVideo, OpenAlchemyVoice,
                OpenAlchemySpeech, OpenAlchemySoundEffects, OpenAlchemySong]
