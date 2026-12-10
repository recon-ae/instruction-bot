import asyncio
import hashlib
import logging
import tempfile
import time
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web

import database as db
from guides import get_steps

INDEX = Path(__file__).parent / "static" / "index.html"
VIDEO_DIR = Path(tempfile.gettempdir()) / "pos_videos"
COOLDOWN = 20          # soniya: bir odam fayllarni qayta-qayta so'ramasligi uchun
MAX_AUTH_AGE = 86400   # initData eskirishi (24 soat)
_last_send: dict[int, float] = {}
_dl_lock = asyncio.Lock()


def _user_id(request: web.Request) -> int:
    # video <video src> sarlavha yubora olmaydi, shuning uchun ?auth= ham qabul qilinadi
    init_data = request.headers.get("X-Init-Data") or request.query.get("auth", "")
    try:
        data = safe_parse_webapp_init_data(
            token=request.app["token"], init_data=init_data
        )
    except ValueError:
        raise web.HTTPUnauthorized(text="bad init data")
    if data.user is None or time.time() - data.auth_date.timestamp() > MAX_AUTH_AGE:
        raise web.HTTPUnauthorized(text="expired")
    return data.user.id


async def index(request: web.Request) -> web.Response:
    return web.FileResponse(INDEX, headers={"Cache-Control": "no-store"})


async def health(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def terminals(request: web.Request) -> web.Response:
    _user_id(request)
    if not await db.is_locked():
        return web.json_response({"locked": False, "terminals": []})
    result = []
    for t in await db.get_terminals():
        media = await db.get_media(t["id"])
        result.append(
            {
                "id": t["id"],
                "name": t["name"],
                "steps": get_steps(t["kind"]),
                "videos": [
                    {"id": m["id"], "name": m["file_name"]}
                    for m in media
                    if m["file_type"] == "video"
                ],
            }
        )
    return web.json_response({"locked": True, "terminals": result})


async def video(request: web.Request) -> web.StreamResponse:
    _user_id(request)
    if not await db.is_locked():
        raise web.HTTPForbidden()
    try:
        media_id = int(request.match_info["media_id"])
    except ValueError:
        raise web.HTTPBadRequest()
    item = await db.get_media_item(media_id)
    if not item or item["file_type"] != "video":
        raise web.HTTPNotFound()

    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(item["file_id"].encode()).hexdigest()[:20]
    path = VIDEO_DIR / f"{key}.mp4"
    if not path.exists():
        async with _dl_lock:
            if not path.exists():
                tmp = VIDEO_DIR / f"{key}.part"
                try:
                    await request.app["bot"].download(item["file_id"], destination=tmp)
                    tmp.replace(path)
                except TelegramAPIError:
                    logging.exception("Videoni yuklab bo'lmadi (media_id=%s)", media_id)
                    tmp.unlink(missing_ok=True)
                    raise web.HTTPNotFound()
    # FileResponse Range so'rovlarini qo'llaydi (video surish uchun kerak)
    return web.FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


async def _deliver(bot: Bot, user_id: int, terminal: dict, items: list[dict]) -> None:
    try:
        await bot.send_message(
            user_id, f"📦 <b>{terminal['name']}</b> uchun fayllar yuborilmoqda..."
        )
        for item in items:  # yuklangan tartibda
            for _ in range(2):
                try:
                    await bot.send_document(user_id, item["file_id"], caption=item["file_name"])
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after)
            await asyncio.sleep(0.3)
        await bot.send_message(user_id, "✅ Hammasi yuborildi.")
    except TelegramAPIError:
        logging.exception("Fayllarni yuborishda xato (user_id=%s)", user_id)


async def send(request: web.Request) -> web.Response:
    user_id = _user_id(request)
    if not await db.is_locked():
        raise web.HTTPForbidden()
    try:
        body = await request.json()
        tid = int(body.get("terminal_id", 0))
    except (ValueError, TypeError):
        raise web.HTTPBadRequest()

    terminal = await db.get_terminal(tid)
    if not terminal:
        raise web.HTTPNotFound()
    items = [m for m in await db.get_media(tid) if m["file_type"] == "document"]
    if not items:
        return web.json_response({"ok": True, "count": 0})

    wait = COOLDOWN - (time.monotonic() - _last_send.get(user_id, -COOLDOWN))
    if wait > 0:
        return web.json_response({"error": "wait", "retry": int(wait) + 1}, status=429)
    _last_send[user_id] = time.monotonic()

    tasks: set = request.app["tasks"]
    task = asyncio.create_task(_deliver(request.app["bot"], user_id, terminal, items))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return web.json_response({"ok": True, "count": len(items)})


def create_app(bot: Bot, token: str) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app["token"] = token
    app["tasks"] = set()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/app", index)
    app.router.add_get("/api/terminals", terminals)
    app.router.add_get("/api/video/{media_id}", video)
    app.router.add_post("/api/send", send)
    return app
