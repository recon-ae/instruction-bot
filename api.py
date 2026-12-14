import asyncio
import base64
import hashlib
import json
import logging
import os
import tempfile
import time
from pathlib import Path
from urllib import error as urllib_error
from urllib import request as urllib_request

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.utils.web_app import safe_parse_webapp_init_data
from aiohttp import web

import database as db
from guides import get_steps

STATIC_DIR = Path(__file__).parent / "static"
INDEX = STATIC_DIR / "index.html"
VIDEO_DIR = Path(tempfile.gettempdir()) / "pos_videos"
COOLDOWN = 20          # soniya: bir odam fayllarni qayta-qayta so'ramasligi uchun
MAX_AUTH_AGE = 86400   # initData eskirishi (24 soat)
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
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


def _call_gemini_sync(api_key: str, prompt_text: str, image_b64: str | None, mime_type: str | None) -> str:
    parts: list[dict] = [{"text": prompt_text}]
    if image_b64:
        # Xavfsizlik uchun base64 ni tekshirib olamiz
        raw = base64.b64decode(image_b64, validate=True)
        b64_clean = base64.b64encode(raw).decode("ascii")
        parts.append({
            "inline_data": {
                "mime_type": mime_type or "image/jpeg",
                "data": b64_clean,
            }
        })

    payload = {
        "systemInstruction": {
            "parts": [{
                "text": (
                    "Siz POS terminallar (Uzcard, Humo, Lane 3000) va drayver/sozlash bo'yicha "
                    "amaliy texnik yordamchisiz. Javoblarni o'zbek tilida, aniq, qisqa va "
                    "bosqichma-bosqich bering. Agar rasm yoki joriy qo'llanma/video konteksti "
                    "berilgan bo'lsa, shunga tayangan holda tushuntiring."
                )
            }]
        },
        "contents": [{"role": "user", "parts": parts}],
    }

    base_url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body_bytes = json.dumps(payload).encode("utf-8")

    # 1-urinish: AQ. auth kalit uchun header orqali, 2-urinish: ?key= orqali
    attempts = [
        (
            base_url,
            {
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
                "Authorization": f"Bearer {api_key}",
            },
        ),
        (
            f"{base_url}?key={api_key}",
            {
                "Content-Type": "application/json",
            },
        ),
    ]

    data = None
    last_err_code = None
    for url, headers in attempts:
        req = urllib_request.Request(url, data=body_bytes, headers=headers, method="POST")
        try:
            with urllib_request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                break
        except urllib_error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            last_err_code = e.code
            logging.error("Gemini HTTP xatosi (%s): %s", e.code, err_body)
            if e.code not in (400, 401, 403):
                return "AI xizmatida vaqtinchalik xatolik yuz berdi. Keyinroq urinib ko'ring."
        except Exception:
            logging.exception("Gemini so'rovida xatolik")
            return "AI bilan bog'lanishda xatolik yuz berdi."

    if data is None:
        if last_err_code in (401, 403):
            return "API kalit (AQ...) ruxsati yoki loyiha sozlamasi rad etildi. Render loglarini tekshiring."
        return "AI xizmatida vaqtinchalik xatolik yuz berdi. Keyinroq urinib ko'ring."

    candidates = data.get("candidates") or []
    if not candidates:
        return "AI javob qaytara olmadi."
    resp_parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text_out = "\n".join(p.get("text", "") for p in resp_parts if p.get("text")).strip()
    return text_out or "Javob matni bo'sh qaytdi."


async def ai_assistant(request: web.Request) -> web.Response:
    _user_id(request)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return web.json_response(
            {"reply": "Serverda GEMINI_API_KEY sozlanmagan. Render Environment bo'limiga GEMINI_API_KEY qo'shing."},
            status=200,
        )

    try:
        body = await request.json()
    except Exception:
        raise web.HTTPBadRequest()

    message = str(body.get("message") or "").strip()
    image_b64 = body.get("image_base64")
    image_mime = body.get("image_mime_type")
    ctx = body.get("context") or {}

    if not message and not image_b64:
        raise web.HTTPBadRequest()

    context_lines = [
        f"Sahifa (view): {ctx.get('view')}",
        f"Terminal: {ctx.get('terminal_name') or 'Tanlanmagan'}",
        f"Bosqich: {(ctx.get('step_index') or 0) + 1}",
        f"Joriy bosqich matni: {ctx.get('current_step_html') or 'Yoq'}",
    ]
    videos = ctx.get("videos") or []
    if videos:
        v_names = ", ".join(v.get("name") or f"video_{v.get('id')}" for v in videos)
        context_lines.append(f"Ushbu terminal videolari: {v_names}")

    full_prompt = (
        "Joriy kontekst:\n"
        + "\n".join(context_lines)
        + "\n\nFoydalanuvchi savoli:\n"
        + (message or "Rasm va kontekst bo'yicha yordam bering.")
    )

    reply_text = await asyncio.to_thread(
        _call_gemini_sync,
        api_key,
        full_prompt,
        image_b64 if isinstance(image_b64, str) and image_b64 else None,
        image_mime if isinstance(image_mime, str) else None,
    )
    return web.json_response({"reply": reply_text})


def create_app(bot: Bot, token: str) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app["token"] = token
    app["tasks"] = set()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_get("/app", index)
    app.router.add_static("/static", STATIC_DIR, show_index=False)
    app.router.add_get("/api/terminals", terminals)
    app.router.add_get("/api/video/{media_id}", video)
    app.router.add_post("/api/send", send)
    app.router.add_post("/api/ai", ai_assistant)
    return app
