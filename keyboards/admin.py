from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def admin_main_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="Створити конкурс", callback_data="admin:create_contest")
    builder.button(text="Усі вірші", callback_data="admin:view_all:0")
    builder.button(text="Неперевірені вірші", callback_data="admin:view_unreviewed:0")
    builder.button(text="Написати користувачу", callback_data="admin:direct_message")
    builder.button(text="Розсилка", callback_data="admin:broadcast")
    builder.adjust(1)
    return builder.as_markup()


def submissions_pagination_keyboard(
    submission_id: str,
    user_id: int,
    is_reviewed: bool,
    is_winner: bool,
    mode: str,
    page: int,
    has_prev: bool,
    has_next: bool,
) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    if not is_reviewed:
        builder.button(
            text="Позначити як перевірений",
            callback_data=f"admin:mark_reviewed:{submission_id}:{mode}:{page}",
        )
    if not is_winner:
        builder.button(
            text="Обрати переможцем",
            callback_data=f"admin:mark_winner:{submission_id}:{mode}:{page}",
        )
    builder.button(
        text="Написати автору",
        callback_data=f"admin:message_user:{user_id}:{mode}:{page}",
    )

    if has_prev:
        builder.button(text="⬅️ Попередній", callback_data=f"admin:view_{mode}:{page - 1}")
    if has_next:
        builder.button(text="Наступний ➡️", callback_data=f"admin:view_{mode}:{page + 1}")

    builder.adjust(1)
    return builder.as_markup()
