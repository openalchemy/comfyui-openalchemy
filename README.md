<p align="center">
  <a href="https://openalchemy.io"><img src="docs/logo.png" alt="OpenAlchemy" width="96"></a>
</p>

<h1 align="center">Grid by OpenAlchemy for ComfyUI</h1>

Run image, video, voice and sound models on the [OpenAlchemy](https://openalchemy.io) Grid from your ComfyUI workflows. The model runs on
the Grid, so it needs no local GPU memory and no model download.

<p align="center">
  <a href="https://openalchemy.io"><img src="docs/demo.gif" alt="Midnight Radio, a clip made on OpenAlchemy" width="720"></a>
  <br>
  <sub><i>Midnight Radio</i>, made on OpenAlchemy. See more on <a href="https://openalchemy.io">openalchemy.io</a>.</sub>
</p>

## Nodes

| Node | What it does |
|---|---|
| **OpenAlchemy Image** | Draws a picture from a prompt, or edits from up to 4 connected pictures; takes a LoRA by name |
| **OpenAlchemy Image to Video** | Makes a clip from a first frame, with an optional last frame and soundtrack |
| **OpenAlchemy Reference to Video** | Makes a clip with the characters and places of up to 4 pictures, speaking in up to 2 connected voices |
| **OpenAlchemy Voice** | Makes a new voice from a description |
| **OpenAlchemy Speech** | Reads text aloud in a connected voice |
| **OpenAlchemy Sound Effects** | Watches a clip and makes the sound for it |
| **OpenAlchemy Song** | Makes a whole song from a style and lyrics |

Results are ordinary `IMAGE`, `VIDEO` and `AUDIO` outputs. Stopping a run in ComfyUI cancels image, video, sound effects
and song jobs on the Grid.

## Workflows

Click **Grid by OpenAlchemy** in the top bar and pick one, then **Run**. They need no files of your own and no model download. They
are also in ComfyUI's **Templates**, under Extensions.

| Workflow | Models |
|---|---|
| **Short Film with Voice and Sound** | `kanaoka-2.3-anime`, `kanaoka-2.1`, `kagura-voice-design`, `kantoku-3-max`, `kagura-audio` |
| Kanaoka 2.3 Text to Image | `kanaoka-2.3` |
| Kanaoka 2.3 Anime with LoRA | `kanaoka-2.3-anime` with `gpt-anime` |
| Kanaoka 2.1 Edit Image | `kanaoka-2.1` |
| Kantoku 3 Max Image to Video | `kantoku-3-max-i2v` |
| Kantoku 3 Max Reference to Video | `kantoku-3-max-ref` |

**Short Film with Voice and Sound** goes from words to a finished film in one run. Its groups run from left to right: cast
and places, voice, keyframes, shots, sound effects, final cut. Change the prompts to tell your own story.

Workflows made of ComfyUI's own loader and sampler nodes still run on your machine, not on the Grid.

## Video resolution

Kantoku 3 Max makes clips at `480P`, `720P`, `768P`, `1080P` and `1080P-NATIVE`. `1080P` is rendered at 768P and enlarged on
the Grid; `1080P-NATIVE` is rendered at 1080P, has finer detail, takes longer and costs more per second (80 credits instead of 40). 1080P clips last up to 20 seconds.

## Install

Clone this repository into `ComfyUI/custom_nodes` and restart ComfyUI. There is nothing else to install.

## Sign in

An OpenAlchemy account with Grid access is required. Click **Grid by OpenAlchemy** in the top bar; the dialog leads you through it:

1. [Create an account](https://grid.openalchemy.io/signup) or [log in](https://grid.openalchemy.io/login).
2. Create a key on the [API keys page](https://grid.openalchemy.io/api-keys).
3. Paste it into the dialog.

## Credits

Every run uses credits from your account; the node shows the amount. See
[pricing](https://openalchemy.io/pricing) and [your balance](https://grid.openalchemy.io/billing). The seed is fixed by
default, so running the same workflow again reuses the nodes you did not change, and they are not charged again. ComfyUI
drops those results, and the next run is charged in full, when you run another workflow, restart ComfyUI or run low on
memory. Setting the seed to randomize spends credits on every run.

This plugin only sends jobs to the Grid; it does not connect your GPU to the Grid. To earn credits with your own GPU,
[download OpenAlchemy Studio](https://openalchemy.io/download) and join the Grid from there.

## Your account and privacy

- Your key is stored on the ComfyUI machine in `user/__openalchemy/account.json`. It is never written to workflows or
  to the metadata of saved pictures. **Sign out** deletes it from this machine; revoke it on
  the API keys page.
- Anyone who can open your ComfyUI can run these nodes on your account. Do not expose it to a network you do not trust.
- Prompts and connected pictures, frames and audio are sent to OpenAlchemy and processed on Grid machines.

## Develop

```sh
python -m unittest discover tests   # needs aiohttp; uses a fake server, spends nothing
```

## License

[Apache License 2.0](LICENSE).
