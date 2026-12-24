"""OpenAlchemy HTTP client: the key check, and image, video and audio jobs. No ComfyUI imports."""

from __future__ import annotations

import asyncio
import base64
import json
import os
from typing import Any, Awaitable, Callable

import aiohttp

GRID_URL = os.environ.get("OPENALCHEMY_GRID_URL", "https://grid.openalchemy.io").rstrip("/")
API_URL = os.environ.get("OPENALCHEMY_API_URL", "https://api.openalchemy.io").rstrip("/")
USER_AGENT = "comfyui-openalchemy"
TERMINAL = ("succeeded", "failed", "cancelled")
MAX_POLL_FAILURES = 10


class OpenAlchemyError(Exception):
    def __init__(self, message: str, code: str = "", status: int = 0):
        super().__init__(message)
        self.code = code
        self.status = status


class SignInRequired(OpenAlchemyError):
    """No key is saved, or it was revoked."""


class AccessRequired(OpenAlchemyError):
    """The account is signed in but has not been given Grid access."""


class Cancelled(Exception):
    """The caller asked to stop; the job was cancelled on the Grid."""


def _error(status: int, body: Any) -> OpenAlchemyError:
    if isinstance(body, dict) and isinstance(body.get("detail"), dict):
        body = body["detail"]
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        code, message = str(err.get("code") or ""), str(err.get("message") or "")
    else:
        code = str(err or "")
        message = str(body.get("message") or "") if isinstance(body, dict) else ""
    message = message or code or f"HTTP {status}"
    if status == 401:
        return SignInRequired("Sign in to OpenAlchemy to run this node.", code, status)
    if code == "gpu_quota_exceeded":
        return AccessRequired(
            f"This OpenAlchemy account has no Grid access yet. See {GRID_URL}/billing.", code, status)
    if status == 402:
        return OpenAlchemyError(f"{message} Add credits at {GRID_URL}/billing.", code, status)
    return OpenAlchemyError(message, code, status)


async def request(method: str, url: str, *, token: str | None = None, timeout: float = 60, raw: bool = False,
                  **kw) -> Any:
    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
        async with session.request(method, url, headers=headers, **kw) as resp:
            if raw and resp.status < 400:
                return await resp.read()
            text = await resp.text()
            try:
                body = json.loads(text) if text else {}
            except ValueError:
                body = {}
            if resp.status >= 400:
                raise _error(resp.status, body)
            return body


async def download(url: str) -> bytes:
    """Fetch a finished file. The link is already signed, so no key is sent."""
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600)) as session:
        async with session.get(url, headers={"User-Agent": USER_AGENT}) as resp:
            if resp.status >= 400:
                raise OpenAlchemyError(f"Could not download the result (HTTP {resp.status}).", status=resp.status)
            return await resp.read()


async def check_key(key: str) -> None:
    """Raises SignInRequired when the key is not a live one. Costs nothing."""
    await request("GET", f"{API_URL}/v1/models", token=key)


# --- jobs --------------------------------------------------------------------

async def _wait(poll_url: str, cancel: tuple[str, str] | None, key: str, job: dict,
                interrupted: Callable[[], bool], on_update: Callable[[dict], Awaitable[None]],
                every: int, sleep) -> dict:
    failures = 0
    try:
        await on_update(job)
        while job["status"] not in TERMINAL:
            for _ in range(every):
                if interrupted():
                    raise Cancelled()
                await sleep(1)
            try:
                job = await request("GET", poll_url, token=key)
                failures = 0
            except (aiohttp.ClientError, asyncio.TimeoutError, OpenAlchemyError) as e:
                if isinstance(e, OpenAlchemyError) and e.status < 500 and e.status != 429:
                    raise
                failures += 1
                if failures >= MAX_POLL_FAILURES:
                    raise OpenAlchemyError(f"Lost contact with OpenAlchemy while waiting for job {job['id']}.") from e
                continue
            await on_update(job)
    except (Cancelled, asyncio.CancelledError):
        if cancel is None:
            raise
        try:
            await request(cancel[0], cancel[1], token=key, timeout=15)
        except Exception as e:
            raise OpenAlchemyError(
                f"Stopped waiting, but job {job['id']} could not be cancelled and may still be charged.") from e
        raise
    if job["status"] != "succeeded":
        err = job.get("error") or {}
        raise OpenAlchemyError(err.get("message") or f"The job {job['status']}.", err.get("code") or "")
    return job


async def make_image(key: str, fields: dict, references: list[bytes], *, interrupted, on_update,
                     sleep=asyncio.sleep) -> bytes:
    """Draw one picture, or edit from PNG references. The submit is never retried: it costs credits."""
    base = f"{API_URL}/v1/images/jobs"
    if references:
        form = aiohttp.FormData()
        for name, value in fields.items():
            form.add_field(name, str(value))
        for i, png in enumerate(references, 1):
            form.add_field("image", png, filename=f"reference_{i}.png", content_type="image/png")
        job = await request("POST", f"{base}/edits", token=key, data=form, timeout=180)
    else:
        job = await request("POST", f"{base}/generations", token=key, json=fields)
    url = f"{base}/{job['id']}"
    job = await _wait(url, ("DELETE", url), key, job, interrupted, on_update, 2, sleep)
    data = ((job.get("result") or {}).get("data") or [{}])[0]
    if data.get("b64_json"):
        return base64.b64decode(data["b64_json"])
    if data.get("url"):
        return await download(data["url"])
    raise OpenAlchemyError((job.get("error") or {}).get("message") or "The job returned no picture.")


VIDEOS, SOUND_EFFECTS, SONGS = "/v1/videos", "/v1/audio/sound-effects", "/v1/music/songs"


async def make_media(path: str, key: str, body: dict, *, interrupted, on_update, sleep=asyncio.sleep) -> bytes:
    """Make one clip, sound track or song. The submit is never retried: it costs credits."""
    job = await request("POST", API_URL + path, token=key, json=body, timeout=300)
    url = f"{API_URL}{path}/{job['id']}"
    job = await _wait(url, ("POST", f"{url}/cancel"), key, job, interrupted, on_update, 5, sleep)
    link = (job.get("output") or {}).get("url")
    if not link:
        raise OpenAlchemyError("The job returned no file.")
    return await download(link)


async def design_voice(key: str, item: dict, *, interrupted, on_update, sleep=asyncio.sleep) -> bytes:
    """A new voice speaking one line. The API charges when the finished clip is read, so stopping costs nothing."""
    base = f"{API_URL}/v1/audio/voices/design/jobs"
    job = await request("POST", base, token=key, json={"items": [item]})
    job = await _wait(f"{base}/{job['id']}", None, key, job, interrupted, on_update, 2, sleep)
    voices = (job.get("result") or {}).get("voices") or [{}]
    if not voices[0].get("audio_b64"):
        raise OpenAlchemyError((job.get("error") or {}).get("message") or "The job returned no voice.")
    return base64.b64decode(voices[0]["audio_b64"])


async def speak(key: str, body: dict) -> bytes:
    return await request("POST", f"{API_URL}/v1/audio/speech", token=key, json=body, timeout=300, raw=True)
