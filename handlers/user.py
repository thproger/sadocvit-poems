from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from database.models import SubmissionModel, UserModel
from keyboards.user import get_cancel_keyboard, get_user_main_keyboard
from states import SubmitPoemState, UserFeedbackState

router = Router(name="user_router")
KYIV_TZ = ZoneInfo("Europe/Kyiv")


@router.message(CommandStart())
async def start_handler(message: Message, db) -> None:
    existing_user = await db.users.find_one({"telegram_id": message.from_user.id})
    is_admin = existing_user.get("is_admin", False) if existing_user else False

    user_data = UserModel(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
        is_admin=is_admin,
    )

    await db.users.update_one(
        {"telegram_id": user_data.telegram_id},
        {"$set": user_data.model_dump()},
        upsert=True,
    )

    await message.answer(
        "Вітаємо у боті поетичних конкурсів!\n"
        "Тут ви можете подавати власні вірші та отримувати результати конкурсів.",
        reply_markup=get_user_main_keyboard(is_admin=is_admin),
    )


@router.message(F.text == "Скасувати")
async def cancel_any_state(message: Message, state: FSMContext, db) -> None:
    user = await db.users.find_one({"telegram_id": message.from_user.id})
    await state.clear()
    await message.answer(
        "Дію скасовано.",
        reply_markup=get_user_main_keyboard(is_admin=user.get("is_admin", False) if user else False),
    )


@router.message(F.text == "Надіслати вірш")
async def submit_poem_start(message: Message, state: FSMContext, db) -> None:
    contest = await db.contests.find_one({"is_active": True})
    if not contest:
        await message.answer("Наразі немає активного конкурсу. Спробуйте трохи пізніше.")
        return

    await state.update_data(contest_id=str(contest["_id"]))
    await state.set_state(SubmitPoemState.waiting_poem)
    await message.answer(
        "Надішліть ваш вірш одним повідомленням.\n"
        "Довжина повинна бути від 10 до 4000 символів.",
        reply_markup=get_cancel_keyboard(),
    )


@router.message(SubmitPoemState.waiting_poem, F.text)
async def submit_poem_finish(message: Message, state: FSMContext, db) -> None:
    data = await state.get_data()
    poem_text = message.text.strip()

    if len(poem_text) < 10 or len(poem_text) > 4000:
        await message.answer("Будь ласка, надішліть текст довжиною від 10 до 4000 символів.")
        return

    submission = SubmissionModel(
        user_id=message.from_user.id,
        contest_id=data["contest_id"],
        poem_text=poem_text,
        submitted_at=datetime.now(KYIV_TZ),
    )

    await db.submissions.insert_one(submission.model_dump())
    await state.clear()

    user = await db.users.find_one({"telegram_id": message.from_user.id})
    await message.answer(
        "Дякуємо! Ваш вірш успішно подано на конкурс.",
        reply_markup=get_user_main_keyboard(is_admin=user.get("is_admin", False) if user else False),
    )

    admins = db.users.find({"is_admin": True})
    async for admin in admins:
        await message.bot.send_message(
            admin["telegram_id"],
            "Нова заявка на конкурс!\n"
            f"Автор: {message.from_user.full_name} (@{message.from_user.username or 'без username'})\n"
            f"Текст:\n{poem_text}",
        )


@router.message(F.text == "Зв'язок з адміністрацією")
async def feedback_start(message: Message, state: FSMContext) -> None:
    await state.set_state(UserFeedbackState.waiting_message)
    await message.answer(
        "Напишіть ваше повідомлення для адміністрації одним текстом.",
        reply_markup=get_cancel_keyboard(),
    )


@router.message(UserFeedbackState.waiting_message)
async def feedback_send(message: Message, state: FSMContext, db) -> None:
    admins = db.users.find({"is_admin": True})
    sent_count = 0

    async for admin in admins:
        await message.forward(chat_id=admin["telegram_id"])
        await message.bot.send_message(
            admin["telegram_id"],
            "Щоб відповісти користувачу, дайте відповідь (Reply) на переслане повідомлення.",
        )
        sent_count += 1

    await state.clear()
    user = await db.users.find_one({"telegram_id": message.from_user.id})

    if sent_count == 0:
        await message.answer(
            "Зараз немає доступних адміністраторів. Спробуйте пізніше.",
            reply_markup=get_user_main_keyboard(is_admin=user.get("is_admin", False) if user else False),
        )
        return

    await message.answer(
        "Ваше повідомлення передано адміністрації. Очікуйте відповідь.",
        reply_markup=get_user_main_keyboard(is_admin=user.get("is_admin", False) if user else False),
    )


@router.message(F.reply_to_message)
async def admin_reply_to_user(message: Message, db) -> None:
    admin = await db.users.find_one({"telegram_id": message.from_user.id, "is_admin": True})
    if not admin:
        return

    replied = message.reply_to_message
    if not replied.forward_from:
        return

    target_user_id = replied.forward_from.id
    await message.bot.send_message(
        target_user_id,
        "Відповідь від адміністрації:\n"
        f"{message.text or 'Адміністратор надіслав повідомлення без тексту.'}",
    )
    await message.answer("Відповідь успішно надіслана користувачу.")
