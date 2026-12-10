from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


# ---------- Setup (ochiq holat) ----------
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


# ---------- Foydalanuvchi (qulflangan holat) ----------
def main_menu(terminals: list[dict]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for t in terminals:
        b.button(text=t["name"], callback_data=f"u:t:{t['id']}")
    b.adjust(1)
    return b.as_markup()


def step_kb(terminal_id: int, step: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✅ Ishladi", callback_data="u:ok")
    b.button(text="❌ Ishlamadi", callback_data=f"u:bad:{terminal_id}:{step}")
    b.adjust(2)
    return b.as_markup()


def send_kb(terminal_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📥 Tashlayvering", callback_data=f"u:send:{terminal_id}")
    return b.as_markup()


def to_menu_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🏠 Asosiy menyu", callback_data="u:menu")
    return b.as_markup()
