"""The user's OpenAlchemy key, kept in one private file outside every workflow. No ComfyUI imports."""

from __future__ import annotations

import json
import os

from . import client


class Account:
    def __init__(self, path: str):
        self.path = path

    def _load(self) -> str | None:
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f).get("api_key")
        except (OSError, ValueError, AttributeError):
            return None

    def key(self) -> str:
        key = self._load()
        if not key:
            raise client.SignInRequired("Sign in to OpenAlchemy to run this node.")
        return key

    def status(self) -> dict:
        """What the browser may see: only the last characters of the key."""
        key = self._load()
        return {"signed_in": bool(key), "key_hint": f"…{key[-4:]}" if key else None}

    async def sign_in(self, key: str) -> dict:
        key = key.strip()
        if not key.startswith("oa-sk-"):
            raise client.OpenAlchemyError("That is not an OpenAlchemy key. It starts with oa-sk-.")
        try:
            await client.check_key(key)
        except client.SignInRequired:
            raise client.OpenAlchemyError("OpenAlchemy does not accept this key. Check it, or create a new one.")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + ".tmp"
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"api_key": key}, f)
        os.replace(tmp, self.path)
        return self.status()

    def sign_out(self) -> dict:
        try:
            os.remove(self.path)
        except FileNotFoundError:
            pass
        return self.status()
