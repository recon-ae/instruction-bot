from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

import database as db
import keyboards as kb
from handlers.setup import is_admin, show_setup_menu

router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    if await db.is_locked():
        await message.answer(
            "👋 Assalomu alaykum! Terminal bo‘yicha yordam olish uchun mini appni oching:",
            reply_markup=kb.open_app_kb(),
        )
    elif is_admin(message.from_user.id):
        await show_setup_menu(message)
    else:
        await message.answer("⏳ Bot hozircha sozlanmoqda. Keyinroq urinib ko‘ring.")
