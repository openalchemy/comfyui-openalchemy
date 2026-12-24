from __future__ import annotations

import asyncio

import aiohttp
from aiohttp import web
from server import PromptServer

from . import client
from .nodes import account

routes = PromptServer.instance.routes


@routes.get("/openalchemy/account")
async def get_account(_request):
    return web.json_response(account.status())


@routes.post("/openalchemy/sign-in")
async def sign_in(request):
    try:
        key = str((await request.json())["key"])
    except (ValueError, KeyError, TypeError):
        return web.json_response({"error": "A key is required."}, status=400)
    try:
        return web.json_response(await account.sign_in(key))
    except client.OpenAlchemyError as e:
        return web.json_response({**account.status(), "error": str(e)}, status=400)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return web.json_response({**account.status(), "error": "Could not reach OpenAlchemy. Try again."}, status=502)


@routes.post("/openalchemy/sign-out")
async def sign_out(_request):
    return web.json_response(account.sign_out())
