"""HTTP endpoints so the browser reuses the Python parser and translation cache.

Without these the frontend would need its own JSON parser and its own call to Google,
which means two implementations that drift apart and a CORS problem on top. The browser
asks the server instead, and the answers come from exactly the same code the run-time
wrapper uses, warmed by exactly the same cache.
"""
import asyncio

from . import h3_json, ko2en


def register():
    try:
        from aiohttp import web
        from server import PromptServer
    except ImportError:
        return False
    instance = getattr(PromptServer, "instance", None)
    if instance is None or not hasattr(instance, "routes"):
        return False
    routes = instance.routes

    async def _offload(func, *args):
        """deep-translator is blocking; keep it off the aiohttp event loop."""
        return await asyncio.get_running_loop().run_in_executor(None, func, *args)

    @routes.get("/h3_ko2en/status")
    async def status(request):
        del request
        config = ko2en.config()
        return web.json_response({
            "enabled": bool(config.get("enabled", True)),
            "target_lang": config.get("target_lang", "en"),
        })

    @routes.post("/h3_ko2en/parse")
    async def parse(request):
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "warnings": ["요청 본문을 읽지 못했습니다."]},
                                     status=400)
        return web.json_response(h3_json.parse(body.get("text") or ""))

    @routes.post("/h3_ko2en/parse_ref")
    async def parse_ref(request):
        """Ref2VA 여섯 섹션. base 세 칸과 자리가 달라 라우트를 나눈다."""
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "warnings": ["요청 본문을 읽지 못했습니다."]},
                                     status=400)
        return web.json_response(h3_json.parse_ref(body.get("text") or ""))

    @routes.post("/h3_ko2en/translate")
    async def translate(request):
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"ok": False, "error": "bad request"}, status=400)
        texts = body.get("texts")
        if not isinstance(texts, list):
            return web.json_response({"ok": False, "error": "texts must be a list"}, status=400)
        if not ko2en.config().get("enabled", True):
            return web.json_response({"ok": True, "texts": texts, "skipped": True})
        try:
            result = await _offload(ko2en.translate_many, texts[:64])
        except Exception as exc:
            return web.json_response({"ok": False, "error": f"{type(exc).__name__}: {exc}",
                                      "texts": texts})
        return web.json_response({"ok": True, "texts": result})

    return True
