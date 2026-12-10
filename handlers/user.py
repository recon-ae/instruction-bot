import asyncio

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import BaseFilter, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

import database as db
import keyboards as kb
from handlers.setup import is_admin, show_setup_menu

router = Router()

MENU_TEXT = "👋 Assalomu alaykum! Terminalingizni tanlang:"
EXE_TEXT = "Terminal uchun shu exeni tashlayman, uni o‘rnating."


class Locked(BaseFilter):
    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return await db.is_locked()


locked = Locked()

# ------------------------------------------------------------------
# QO'LLANMA MATNLARI — kerak bo'lsa shu yerda o'zingizga moslab tahrirlang.
# ------------------------------------------------------------------
UZCARD_STEPS = [
    "1️⃣ Terminalni o‘chirib, 10 soniyadan keyin qayta yoqing.\n"
    "Wi-Fi router yoqilganini va internet borligini tekshiring.",

    "2️⃣ Terminal menyusiga kiring: <b>Menyu → Sozlamalar → Wi-Fi</b>.\n"
    "Kerakli tarmoqni tanlang va Wi-Fi parolini to‘g‘ri kiriting.",

    "3️⃣ Sozlamalar uchun parol so‘ralsa, quyidagi kodni kiriting:\n"
    "<code>1937</code>\n"
    "Keyin tarmoq ulanishini qayta saqlang.",

    "4️⃣ Ulanish hamon bo‘lmasa, ichki (servis) menyuda ushbu kodni kiriting:\n"
    "<code>55555</code>\n"
    "So‘ng terminalni qayta ishga tushiring va ulanishni tekshiring.",
]

GENERIC_STEPS = [
    "🌐 <b>Tarmoq / Wi-Fi tekshiruvi</b>\n\n"
    "1. Terminal va Wi-Fi routerni o‘chirib-yoqing.\n"
    "2. Terminalda Wi-Fi tarmog‘i to‘g‘ri tanlanganini va parol xatosiz "
    "kiritilganini tekshiring.\n"
    "3. Signal kuchini tekshiring — terminalni routerga yaqinroq olib keling.\n"
    "4. Telefoningizda shu Wi-Fi orqali internet ishlayotganini tekshiring.",
]


def get_steps(kind: str) -> list[str]:
    return UZCARD_STEPS if kind == "uzcard" else GENERIC_STEPS


async def show_menu(message: Message, edit: bool = False) -> None:
    markup = kb.main_menu(await db.get_terminals())
    if edit:
        try:
            await message.edit_text(MENU_TEXT, reply_markup=markup)
            return
        except TelegramBadRequest:
            pass
    await message.answer(MENU_TEXT, reply_markup=markup)


# ---------- /start ----------
@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    if await db.is_locked():
        await show_menu(message)
    elif is_admin(message.from_user.id):
        await show_setup_menu(message)
    else:
        await message.answer("⏳ Bot hozircha sozlanmoqda. Keyinroq urinib ko‘ring.")


# ---------- Menyu ----------
@router.callback_query(F.data.in_({"u:menu", "u:ok"}), locked)
async def cb_menu(cb: CallbackQuery):
    if cb.data == "u:ok":
        await cb.message.answer("🎉 Ajoyib, muammo hal bo‘ldi!")
        await show_menu(cb.message)
    else:
        await show_menu(cb.message, edit=True)
    await cb.answer()


# ---------- Terminal tanlandi -> 1-bosqich ----------
async def show_step(cb: CallbackQuery, terminal: dict, step: int) -> None:
    steps = get_steps(terminal["kind"])
    header = f"<b>{terminal['name']}</b>"
    if len(steps) > 1:
        header += f" — {step + 1}/{len(steps)} bosqich"
    await cb.message.edit_text(
        f"{header}\n\n{steps[step]}", reply_markup=kb.step_kb(terminal["id"], step)
    )


@router.callback_query(F.data.startswith("u:t:"), locked)
async def cb_terminal(cb: CallbackQuery):
    terminal = await db.get_terminal(int(cb.data.split(":")[2]))
    if not terminal:
        await cb.answer("Terminal topilmadi", show_alert=True)
        return
    await show_step(cb, terminal, 0)
    await cb.answer()


# ---------- «Ishlamadi» ----------
@router.callback_query(F.data.startswith("u:bad:"), locked)
async def cb_bad(cb: CallbackQuery):
    _, _, tid, step = cb.data.split(":")
    terminal = await db.get_terminal(int(tid))
    if not terminal:
        await cb.answer("Terminal topilmadi", show_alert=True)
        return
    step = int(step)
    steps = get_steps(terminal["kind"])
    if step + 1 < len(steps):
        await show_step(cb, terminal, step + 1)
    else:
        await cb.message.edit_text(EXE_TEXT, reply_markup=kb.send_kb(terminal["id"]))
    await cb.answer()


# ---------- «📥 Tashlayvering» ----------
async def _send_one(cb: CallbackQuery, item: dict) -> None:
    chat_id = cb.message.chat.id
    for attempt in range(2):
        try:
            if item["file_type"] == "video":
                await cb.bot.send_video(chat_id, item["file_id"], caption=item["file_name"])
            else:
                await cb.bot.send_document(chat_id, item["file_id"], caption=item["file_name"])
            return
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after)


@router.callback_query(F.data.startswith("u:send:"), locked)
async def cb_send(cb: CallbackQuery):
    tid = int(cb.data.split(":")[2])
    terminal = await db.get_terminal(tid)
    if not terminal:
        await cb.answer("Terminal topilmadi", show_alert=True)
        return
    items = await db.get_media(tid)
    await cb.answer()
    if not items:
        await cb.message.answer(
            "Bu terminal uchun hozircha fayl yuklanmagan.", reply_markup=kb.to_menu_kb()
        )
        return
    await cb.message.answer(f"📦 <b>{terminal['name']}</b> uchun fayllar yuborilmoqda...")
    for item in items:  # yuklangan tartibda (id bo'yicha)
        await _send_one(cb, item)
        await asyncio.sleep(0.3)
    await cb.message.answer("✅ Hammasi yuborildi.", reply_markup=kb.to_menu_kb())
