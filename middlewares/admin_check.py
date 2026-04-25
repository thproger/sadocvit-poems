from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject


class AdminCheckMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        from_user = data.get("event_from_user")
        if from_user is None:
            return

        db = data["db"]
        user = await db.users.find_one({"telegram_id": from_user.id})

        if not user or not user.get("is_admin", False):
            if data.get("event_update") and hasattr(event, "answer"):
                await event.answer("Ця команда доступна лише адміністраторам.")
            return

        return await handler(event, data)
