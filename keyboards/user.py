from aiogram.types import ReplyKeyboardMarkup, KeyboardButton


def get_user_main_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    keyboard = [
        [KeyboardButton(text="Надіслати вірш")],
        [KeyboardButton(text="Зв'язок з адміністрацією")],
    ]
    if is_admin:
        keyboard.append([KeyboardButton(text="Панель адміністратора")])

    return ReplyKeyboardMarkup(
        keyboard=keyboard,
        resize_keyboard=True,
    )


def get_cancel_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="Скасувати")]],
        resize_keyboard=True,
    )
