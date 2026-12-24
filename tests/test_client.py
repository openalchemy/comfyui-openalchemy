"""Against a fake OpenAlchemy on 127.0.0.1: no key, no network, no credits."""
import asyncio
import base64
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from oa_grid import client  # noqa: E402
from oa_grid.account import Account  # noqa: E402

PNG = b"picture"


async def no_sleep(_seconds):
    await asyncio.sleep(0)


async def ignore(_job):
    pass


class Fake:
    def __init__(self):
        self.calls, self.polls = [], 0
        self.key_ok = self.quota = self.finish = True
        app = web.Application()
        app.router.add_route("*", "/{path:.*}", self.handle)
        self.server = TestServer(app)

    async def handle(self, r):
        self.calls.append((r.method, r.path, r.headers.get("Authorization")))
        step = r.path.rsplit("/", 1)[-1]
        if step == "models":
            return web.json_response({"data": []}, status=200 if self.key_ok else 401)
        if step == "file":
            return web.Response(body=PNG)
        if r.method == "POST" and step in ("generations", "edits", "videos", "jobs"):
            self.body = await (r.post() if step == "edits" else r.json())
            if not self.quota:
                return web.json_response({"detail": {"error": {"code": "gpu_quota_exceeded", "message": "no"}}}, status=403)
            return web.json_response({"id": "job1", "status": "queued", "estimated_credits": "15"}, status=202)
        if step == "cancel" or r.method == "DELETE":
            return web.json_response({"id": "job1", "status": "cancelled"})
        self.polls += 1
        if self.polls == 1:
            return web.Response(status=502)
        if not self.finish:
            return web.json_response({"id": "job1", "status": "queued"})
        url = str(self.server.make_url("/file"))
        return web.json_response({"id": "job1", "status": "succeeded", "output": {"url": url},
                                  "result": {"data": [{"b64_json": base64.b64encode(PNG).decode()}],
                                             "voices": [{"audio_b64": base64.b64encode(PNG).decode()}]}})


class Tests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fake = Fake()
        await self.fake.server.start_server()
        client.API_URL = str(self.fake.server.make_url("")).rstrip("/")
        self.dir = tempfile.TemporaryDirectory()
        self.account = Account(str(Path(self.dir.name) / "sub" / "account.json"))

    async def asyncTearDown(self):
        await self.fake.server.close()
        self.dir.cleanup()

    def paths(self):
        return [(m, p.rsplit("/", 1)[-1]) for m, p, _ in self.fake.calls]

    async def test_sign_in_and_out(self):
        with self.assertRaises(client.SignInRequired):
            self.account.key()
        shown = await self.account.sign_in(" oa-sk-abcd1234 ")
        self.assertEqual(shown, {"signed_in": True, "key_hint": "…1234"})
        self.assertEqual(self.account.key(), "oa-sk-abcd1234")
        self.assertFalse(self.account.sign_out()["signed_in"])
        with self.assertRaises(client.SignInRequired):
            self.account.key()

    async def test_bad_keys_are_not_saved(self):
        with self.assertRaises(client.OpenAlchemyError):
            await self.account.sign_in("sk-other")
        self.assertEqual(self.fake.calls, [])
        self.fake.key_ok = False
        with self.assertRaises(client.OpenAlchemyError):
            await self.account.sign_in("oa-sk-revoked")
        self.assertFalse(self.account.status()["signed_in"])

    async def test_image_survives_a_failed_poll_and_submits_once(self):
        got = await client.make_image("k", {"model": "m"}, [], interrupted=lambda: False, on_update=ignore, sleep=no_sleep)
        self.assertEqual(got, PNG)
        self.assertEqual(self.paths().count(("POST", "generations")), 1)

    async def test_edit_sends_every_reference(self):
        await client.make_image("k", {"model": "m"}, [b"1", b"2"], interrupted=lambda: False, on_update=ignore, sleep=no_sleep)
        self.assertEqual(len(self.fake.body.getall("image")), 2)

    async def test_video_downloads_without_the_key(self):
        got = await client.make_media(client.VIDEOS, "k", {}, interrupted=lambda: False, on_update=ignore, sleep=no_sleep)
        self.assertEqual(got, PNG)
        self.assertIsNone(self.fake.calls[-1][2])

    async def test_interrupt_cancels_the_job(self):
        self.fake.finish = False
        for make, args, call in ((client.make_image, ("k", {}, []), ("DELETE", "job1")),
                                 (client.make_media, (client.VIDEOS, "k", {}), ("POST", "cancel"))):
            with self.assertRaises(client.Cancelled):
                await make(*args, interrupted=lambda: True, on_update=ignore, sleep=no_sleep)
            self.assertIn(call, self.paths())

    async def test_voice(self):
        got = await client.design_voice("k", {}, interrupted=lambda: False, on_update=ignore, sleep=no_sleep)
        self.assertEqual(got, PNG)
        self.fake.finish = False
        with self.assertRaises(client.Cancelled):
            await client.design_voice("k", {}, interrupted=lambda: True, on_update=ignore, sleep=no_sleep)

    async def test_no_grid_access(self):
        self.fake.quota = False
        with self.assertRaises(client.AccessRequired):
            await client.make_media(client.VIDEOS, "k", {}, interrupted=lambda: False, on_update=ignore, sleep=no_sleep)

    def test_workflows_need_no_local_model_or_file(self):
        root = Path(__file__).resolve().parents[1]
        ours = set(re.findall(r'node_id="(\w+)"', (root / "oa_grid/nodes.py").read_text()))
        files = {f.stem: json.loads(f.read_text()) for f in (root / "example_workflows").glob("*.json")}
        for name, graph in files.items():
            types = {n["type"] for n in graph["nodes"]}
            self.assertLessEqual(types, ours | {"SaveImage", "SaveVideo", "PreviewImage", "PreviewAudio",
                                                   "ConcatenateVideo", "MarkdownNote"}, name)
            self.assertTrue((root / "example_workflows" / f"{name}.jpg").is_file(), name)
        menu = re.search(r"const WORKFLOWS = \{(.*?)\n\};", (root / "web/openalchemy.js").read_text(), re.S)[1]
        self.assertEqual(set(re.findall(r'^  "(.+?)":', menu, re.M)), set(files))


if __name__ == "__main__":
    unittest.main()
