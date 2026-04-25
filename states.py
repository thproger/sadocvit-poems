from aiogram.fsm.state import State, StatesGroup


class ContestCreateState(StatesGroup):
    waiting_name = State()
    waiting_photo = State()
    waiting_description = State()
    waiting_start_date = State()
    waiting_end_date = State()
    waiting_winners_count = State()


class SubmitPoemState(StatesGroup):
    waiting_poem = State()


class BroadcastState(StatesGroup):
    waiting_message = State()


class UserFeedbackState(StatesGroup):
    waiting_message = State()


class AdminDirectMessageState(StatesGroup):
    waiting_username = State()
    waiting_message = State()
