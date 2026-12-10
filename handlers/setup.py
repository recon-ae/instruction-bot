import os

from aiogram import F, Router
from aiogram.filters import BaseFilter, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import database as db
import keyboards as kb

# Admin Telegram ID lari: ADMIN_IDS="123456789,987654321"
ADMIN_IDS = {
    int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x
}

MAX_VIDEO_SIZE = 20 * 1024 * 1024  # Telegram Bot API yuklab bera oladigan chegara


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


class SetupAllowed(BaseFilter):
    """Faqat admin va faqat bot qulflanmagan bo'lsa."""

    async def __call__(self, event: Message | CallbackQuery) -> bool:
        return is_admin(event.from_user.id) and not await db.is_locked()


class SetupStates(StatesGroup):
    new_name = State()
    uploading = State()


router = Router()
router.message.filter(SetupAllowed())
router.callback_query.filter(SetupAllowed())

SETUP_TEXT = (
    "🛠 <b>Sozlash rejimi</b>\n\n"
    "Terminalni tanlang va unga fayl/video tashlang. "
    "Yangi terminal qo‘shish mumkin.\n"
    "Hammasi tayyor bo‘lgach «✅ Tayyor» ni bosing — bot umrbod qulflanadi."
)


async def show_setup_menu(message: Message, edit: bool = False) -> None:
    terminals = await db.get_terminals()
    markup = kb.setup_menu(terminals)
    if edit:
        await message.edit_text(SETUP_TEXT, reply_markup=markup)
    else:
        await message.answer(SETUP_TEXT, reply_markup=markup)


@router.callback_query(F.data == "setup:menu")
async def cb_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await show_setup_menu(cb.message, edit=True)
    await cb.answer()


# ---------- Yangi terminal ----------
@router.callback_query(F.data == "setup:add")
async def cb_add(cb: CallbackQuery, state: FSMContext):
    await state.set_state(SetupStates.new_name)
    await cb.message.edit_text(
        "Yangi terminal (tugma) nomini yozing:", reply_markup=kb.setup_back()
    )
    await cb.answer()


@router.message(StateFilter(SetupStates.new_name), F.text, ~F.text.startswith("/"))
async def msg_new_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not 1 <= len(name) <= 32:
        await message.answer("Nom 1–32 belgi bo‘lishi kerak. Qayta yozing:")
        return
    try:
        ok = await db.add_terminal(name)
    except db.LockedError:
        await state.clear()
        return
    if not ok:
        await message.answer("Bunday terminal allaqachon bor. Boshqa nom yozing:")
        return
    await state.clear()
    await message.answer(f"✅ «{name}» qo‘shildi.")
    await show_setup_menu(message)


# ---------- Terminal tanlash va yuklash ----------
@router.callback_query(F.data.startswith("setup:t:"))
async def cb_terminal(cb: CallbackQuery, state: FSMContext):
    tid = int(cb.data.split(":")[2])
    terminal = await db.get_terminal(tid)
    if not terminal:
        await cb.answer("Terminal topilmadi", show_alert=True)
        return
    await state.set_state(SetupStates.uploading)
    await state.update_data(terminal_id=tid)
    cnt = len(await db.get_media(tid))
    await cb.message.edit_text(
        f"📂 <b>{terminal['name']}</b>\n"
        f"Hozircha yuklangan: <b>{cnt}</b> ta.\n\n"
        "Endi <b>.exe / .zip hujjat</b> (botning o‘zi chatga tashlaydi) yoki "
        "<b>.mp4 video</b> (mini appda ko‘rsatiladi, 20 MB gacha) tashlang. "
        "Ular tashlangan tartibda saqlanadi.\n"
        "Tugagach «⬅️ Orqaga» ni bosing.",
        reply_markup=kb.setup_back(),
    )
    await cb.answer()


async def _save(message: Message, state: FSMContext, ftype: str, fid: str, fname: str):
    data = await state.get_data()
    tid = data["terminal_id"]
    try:
        cnt = await db.add_media(tid, ftype, fid, fname)
    except db.LockedError:
        await state.clear()
        return
    icon = "🎬" if ftype == "video" else "📄"
    await message.answer(f"{icon} Saqlandi: <code>{fname}</code> (jami: {cnt})")


@router.message(StateFilter(SetupStates.uploading), F.document)
async def msg_document(message: Message, state: FSMContext):
    d = message.document
    await _save(message, state, "document", d.file_id, d.file_name or f"file_{d.file_unique_id}")


@router.message(StateFilter(SetupStates.uploading), F.video)
async def msg_video(message: Message, state: FSMContext):
    v = message.video
    if v.file_size and v.file_size > MAX_VIDEO_SIZE:
        await message.answer(
            "⚠️ Video 20 MB dan katta. Telegram cheklovi tufayli mini appda "
            "ko‘rsatib bo‘lmaydi. Siqib (kichraytirib) qayta yuboring."
        )
        return
    await _save(message, state, "video", v.file_id, v.file_name or f"video_{v.file_unique_id}.mp4")


@router.message(StateFilter(SetupStates.uploading))
async def msg_other(message: Message):
    if message.text and message.text.startswith("/"):
        return
    await message.answer("Faqat hujjat (.exe/.zip) yoki video (.mp4) yuboring.")


# ---------- Muhrlash ----------
@router.callback_query(F.data == "setup:done")
async def cb_done(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text(
        "⚠️ <b>Diqqat!</b>\n\n"
        "Muhrlangandan keyin tugma ham, fayl/video ham qo‘shib, "
        "o‘chirib yoki o‘zgartirib <b>bo‘lmaydi</b> (umrbod).\n\n"
        "Davom etamizmi?",
        reply_markup=kb.confirm_lock(),
    )
    await cb.answer()


@router.callback_query(F.data == "setup:confirm")
async def cb_confirm(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await db.lock()
    await cb.message.edit_text("🔒 Bot muhrlandi. Endi foydalanuvchilar uchun ishlaydi.")
    await cb.message.answer(
        "Mini appni shu tugma orqali ochasiz:", reply_markup=kb.open_app_kb()
    )
    await cb.answer("Muhrlandi")
