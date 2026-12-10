import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import MenuButtonWebApp, WebAppInfo
from aiohttp import web

import database as db
import keyboards as kb
from api import create_app
from handlers import setup, user


async def main() -> None:
    logging.basicConfig(level=logging.INFO)

    token = os.getenv("BOT_TOKEN")
    if not token:
        raise SystemExit("BOT_TOKEN o'rnatilmagan")
    if not os.getenv("DATABASE_URL"):
        raise SystemExit("DATABASE_URL o'rnatilmagan")
    if not kb.webapp_url().startswith("https://"):
        raise SystemExit("BASE_URL (yoki RENDER_EXTERNAL_URL) https:// bilan bo'lishi kerak")
    if not setup.ADMIN_IDS:
        logging.warning("ADMIN_IDS bo'sh — hech kim sozlay olmaydi!")

    await db.init_db()

    bot = Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))

    runner = web.AppRunner(create_app(bot, token))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", "10000"))).start()

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(setup.router)
    dp.include_router(user.router)

    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text="📱 Ochish", web_app=WebAppInfo(url=kb.webapp_url()))
    )
    await bot.delete_webhook(drop_pending_updates=True)
    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
