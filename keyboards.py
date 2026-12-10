import os

from aiogram.types import InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder


def webapp_url() -> str:
    # Render RENDER_EXTERNAL_URL ni o'zi beradi; xohlasangiz BASE_URL bilan almashtirish mumkin
    base = os.getenv("BASE_URL") or os.getenv("RENDER_EXTERNAL_URL", "")
    return base.rstrip("/") + "/app"


# ---------- Setup (ochiq holat, faqat admin) ----------
def setup_menu(terminals: list[dict]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for t in terminals:
        b.button(text=f"{t['name']} ({t['cnt']})", callback_data=f"setup:t:{t['id']}")
    b.button(text="➕ Yangi terminal qo‘shish", callback_data="setup:add")
    b.button(text="✅ Tayyor", callback_data="setup:done")
    b.adjust(1)
    return b.as_markup()


def setup_back() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="⬅️ Orqaga", callback_data="setup:menu")
    return b.as_markup()


def confirm_lock() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔒 Ha, muhrlash", callback_data="setup:confirm")
    b.button(text="⬅️ Bekor qilish", callback_data="setup:menu")
    b.adjust(1)
    return b.as_markup()


# ---------- Mini App tugmasi ----------
def open_app_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📱 Ochish", web_app=WebAppInfo(url=webapp_url()))
    return b.as_markup()
