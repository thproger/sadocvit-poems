from datetime import datetime
from zoneinfo import ZoneInfo

from bson import ObjectId
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from keyboards.admin import admin_main_keyboard, submissions_pagination_keyboard
from keyboards.user import get_cancel_keyboard, get_user_main_keyboard
from states import AdminDirectMessageState, BroadcastState, ContestCreateState

router = Router(name="admin_router")
KYIV_TZ = ZoneInfo("Europe/Kyiv")


def _parse_datetime(text: str) -> datetime | None:
    try:
        parsed = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")
        return parsed.replace(tzinfo=KYIV_TZ)
    except ValueError:
        return None


async def _render_submission(callback: CallbackQuery, db, mode: str, page: int) -> None:
    query = {}
    if mode == "unreviewed":
        query["is_reviewed"] = False

    total = await db.submissions.count_documents(query)
    if total == 0:
        await callback.message.edit_text("Віршів за обраним фільтром поки немає.")
        return

    max_page = max((total - 1) // 1, 0)
    page = max(0, min(page, max_page))

    cursor = db.submissions.find(query).sort("submitted_at", -1).skip(page).limit(1)
    docs = await cursor.to_list(length=1)
    doc = docs[0]

    user = await db.users.find_one({"telegram_id": doc["user_id"]})
    contest = await db.contests.find_one({"_id": ObjectId(doc["contest_id"])})

    text = (
        f"Вірш {page + 1} з {total}\n\n"
        f"Автор: {user.get('full_name', 'Невідомо')}\n"
        f"Конкурс: {contest.get('name', 'Невідомий конкурс') if contest else 'Невідомий конкурс'}\n"
        f"Перевірено: {'Так' if doc.get('is_reviewed') else 'Ні'}\n"
        f"Переможець: {'Так' if doc.get('is_winner') else 'Ні'}\n\n"
        f"Текст:\n{doc.get('poem_text', '')}"
    )

    keyboard = submissions_pagination_keyboard(
        submission_id=str(doc["_id"]),
        user_id=doc["user_id"],
        is_reviewed=doc.get("is_reviewed", False),
        is_winner=doc.get("is_winner", False),
        mode=mode,
        page=page,
        has_prev=page > 0,
        has_next=page < max_page,
    )
    await callback.message.edit_text(text, reply_markup=keyboard)


@router.message(Command("admin"))
async def admin_panel(message: Message) -> None:
    await message.answer("Панель адміністратора", reply_markup=admin_main_keyboard())


@router.message(F.text == "Панель адміністратора")
async def admin_panel_from_button(message: Message) -> None:
    await message.answer("Панель адміністратора", reply_markup=admin_main_keyboard())


@router.message(F.text == "Скасувати")
async def admin_cancel_any_state(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Дію скасовано.",
        reply_markup=get_user_main_keyboard(is_admin=True),
    )


@router.callback_query(F.data == "admin:create_contest")
async def create_contest_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ContestCreateState.waiting_name)
    await callback.message.answer("Введіть назву конкурсу:", reply_markup=get_cancel_keyboard())
    await callback.answer()


@router.message(ContestCreateState.waiting_name, F.text)
async def create_contest_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text.strip())
    await state.set_state(ContestCreateState.waiting_photo)
    await message.answer("Надішліть постер конкурсу (фото).", reply_markup=get_cancel_keyboard())


@router.message(ContestCreateState.waiting_photo, F.photo)
async def create_contest_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(poster_file_id=message.photo[-1].file_id)
    await state.set_state(ContestCreateState.waiting_description)
    await message.answer("Введіть опис конкурсу.", reply_markup=get_cancel_keyboard())


@router.message(ContestCreateState.waiting_description, F.text)
async def create_contest_description(message: Message, state: FSMContext) -> None:
    await state.update_data(description=message.text.strip())
    await state.set_state(ContestCreateState.waiting_start_date)
    await message.answer(
        "Введіть дату початку у форматі РРРР-ММ-ДД ГГ:ХХ (Europe/Kyiv).",
        reply_markup=get_cancel_keyboard(),
    )


@router.message(ContestCreateState.waiting_start_date, F.text)
async def create_contest_start_date(message: Message, state: FSMContext) -> None:
    start_date = _parse_datetime(message.text)
    if not start_date:
        await message.answer("Невірний формат дати. Спробуйте ще раз: РРРР-ММ-ДД ГГ:ХХ")
        return

    await state.update_data(start_date=start_date)
    await state.set_state(ContestCreateState.waiting_end_date)
    await message.answer(
        "Введіть дату завершення у форматі РРРР-ММ-ДД ГГ:ХХ (Europe/Kyiv).",
        reply_markup=get_cancel_keyboard(),
    )


@router.message(ContestCreateState.waiting_end_date, F.text)
async def create_contest_end_date(message: Message, state: FSMContext) -> None:
    end_date = _parse_datetime(message.text)
    if not end_date:
        await message.answer("Невірний формат дати. Спробуйте ще раз: РРРР-ММ-ДД ГГ:ХХ")
        return

    data = await state.get_data()
    if end_date <= data["start_date"]:
        await message.answer("Дата завершення має бути пізніше за дату початку.")
        return

    await state.update_data(end_date=end_date)
    await state.set_state(ContestCreateState.waiting_winners_count)
    await message.answer(
        "Вкажіть кількість переможців (ціле число більше 0).",
        reply_markup=get_cancel_keyboard(),
    )


@router.message(ContestCreateState.waiting_winners_count, F.text)
async def create_contest_winners_count(message: Message, state: FSMContext, db) -> None:
    if not message.text.isdigit() or int(message.text) <= 0:
        await message.answer("Потрібно вказати додатне ціле число.")
        return

    data = await state.get_data()
    winners_count = int(message.text)

    is_active = data["start_date"] <= datetime.now(KYIV_TZ) < data["end_date"]

    contest_doc = {
        "name": data["name"],
        "poster_file_id": data["poster_file_id"],
        "description": data["description"],
        "start_date": data["start_date"],
        "end_date": data["end_date"],
        "winners_count": winners_count,
        "is_active": is_active,
        "notified_start": is_active,
        "notified_end": False,
    }

    await db.contests.insert_one(contest_doc)
    await state.clear()

    await message.answer(
        "Конкурс успішно створено.",
        reply_markup=get_user_main_keyboard(is_admin=True),
    )

    users = db.users.find({})
    sent = 0
    async for user in users:
        try:
            await message.bot.send_photo(
                user["telegram_id"],
                photo=data["poster_file_id"],
                caption=(
                    f"Оголошено новий конкурс «{data['name']}»!\n\n"
                    f"{data['description']}\n\n"
                    f"Початок: {data['start_date'].strftime('%Y-%m-%d %H:%M')}\n"
                    f"Завершення: {data['end_date'].strftime('%Y-%m-%d %H:%M')}\n"
                    f"Кількість переможців: {winners_count}"
                ),
            )
            sent += 1
        except Exception:
            continue

    await message.answer(f"Автоматичну розсилку виконано. Повідомлено {sent} користувачів.")


@router.callback_query(F.data.startswith("admin:view_all:"))
async def view_all_submissions(callback: CallbackQuery, db) -> None:
    page = int(callback.data.split(":")[-1])
    await _render_submission(callback, db, mode="all", page=page)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:view_unreviewed:"))
async def view_unreviewed_submissions(callback: CallbackQuery, db) -> None:
    page = int(callback.data.split(":")[-1])
    await _render_submission(callback, db, mode="unreviewed", page=page)
    await callback.answer()


@router.callback_query(F.data.startswith("admin:mark_reviewed:"))
async def mark_reviewed(callback: CallbackQuery, db) -> None:
    _, _, submission_id, mode, page = callback.data.split(":")
    await db.submissions.update_one({"_id": ObjectId(submission_id)}, {"$set": {"is_reviewed": True}})
    await _render_submission(callback, db, mode=mode, page=int(page))
    await callback.answer("Позначено як перевірений")


@router.callback_query(F.data.startswith("admin:mark_winner:"))
async def mark_winner(callback: CallbackQuery, db) -> None:
    _, _, submission_id, mode, page = callback.data.split(":")

    submission = await db.submissions.find_one({"_id": ObjectId(submission_id)})
    if not submission:
        await callback.answer("Запис не знайдено")
        return

    contest = await db.contests.find_one({"_id": ObjectId(submission["contest_id"])})
    if not contest:
        await callback.answer("Конкурс не знайдено")
        return

    winners_count = await db.submissions.count_documents(
        {"contest_id": submission["contest_id"], "is_winner": True}
    )
    if winners_count >= contest["winners_count"]:
        await callback.answer("Уже обрано максимальну кількість переможців", show_alert=True)
        return

    await db.submissions.update_one(
        {"_id": ObjectId(submission_id)},
        {"$set": {"is_winner": True, "is_reviewed": True}},
    )

    await callback.bot.send_message(
        submission["user_id"],
        f"Вітаємо! Ваш вірш став переможцем у конкурсі «{contest['name']}».",
    )

    await _render_submission(callback, db, mode=mode, page=int(page))
    await callback.answer("Користувача обрано переможцем")


@router.callback_query(F.data == "admin:broadcast")
async def broadcast_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(BroadcastState.waiting_message)
    await callback.message.answer(
        "Надішліть текст розсилки для всіх користувачів.",
        reply_markup=get_cancel_keyboard(),
    )
    await callback.answer()


@router.message(BroadcastState.waiting_message, F.text)
async def broadcast_send(message: Message, state: FSMContext, db) -> None:
    users = db.users.find({})
    sent = 0

    async for user in users:
        try:
            await message.bot.send_message(user["telegram_id"], message.text)
            sent += 1
        except Exception:
            continue

    await state.clear()
    await message.answer(
        f"Розсилку завершено. Надіслано {sent} користувачам.",
        reply_markup=get_user_main_keyboard(is_admin=True),
    )


@router.callback_query(F.data == "admin:direct_message")
async def direct_message_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminDirectMessageState.waiting_username)
    await callback.message.answer(
        "Введіть username користувача (наприклад, @poet_user):",
        reply_markup=get_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminDirectMessageState.waiting_username, F.text)
async def direct_message_username(message: Message, state: FSMContext, db) -> None:
    username = message.text.strip().lstrip("@")
    if not username:
        await message.answer("Будь ласка, введіть коректний username.")
        return

    target_user = await db.users.find_one({"username": username})
    if not target_user:
        await message.answer("Користувача з таким username не знайдено в базі.")
        return

    await state.update_data(target_user_id=target_user["telegram_id"])
    await state.set_state(AdminDirectMessageState.waiting_message)
    await message.answer(
        "Введіть текст повідомлення для користувача:",
        reply_markup=get_cancel_keyboard(),
    )


@router.callback_query(F.data.startswith("admin:message_user:"))
async def message_user_from_submission(callback: CallbackQuery, state: FSMContext) -> None:
    _, _, target_user_id, mode, page = callback.data.split(":")
    await state.update_data(target_user_id=int(target_user_id), return_mode=mode, return_page=int(page))
    await state.set_state(AdminDirectMessageState.waiting_message)
    await callback.message.answer(
        "Введіть текст повідомлення для автора цього вірша:",
        reply_markup=get_cancel_keyboard(),
    )
    await callback.answer()


@router.message(AdminDirectMessageState.waiting_message, F.text)
async def direct_message_send(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    target_user_id = data["target_user_id"]
    return_mode = data.get("return_mode")
    return_page = data.get("return_page")

    try:
        await message.bot.send_message(
            target_user_id,
            "Повідомлення від адміністрації:\n"
            f"{message.text}",
        )
        await message.answer(
            "Повідомлення успішно надіслано користувачу.",
            reply_markup=get_user_main_keyboard(is_admin=True),
        )
        if return_mode is not None and return_page is not None:
            await message.answer(
                f"Щоб повернутись до віршів, натисніть: /admin і відкрийте «{('Усі вірші' if return_mode == 'all' else 'Неперевірені вірші')}»."
            )
    except Exception:
        await message.answer(
            "Не вдалося надіслати повідомлення цьому користувачу.",
            reply_markup=get_user_main_keyboard(is_admin=True),
        )
    finally:
        await state.clear()
