import asyncio
import logging
from datetime import datetime

from aiogram import Bot, Dispatcher
from aiohttp import web, ClientSession  # Додано імпорти для сервера та запитів

from config import get_config
from database.db_client import DBClient
from handlers import admin, user
from middlewares.admin_check import AdminCheckMiddleware


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


# --- ФЕЙКОВИЙ СЕРВЕР ТА ПІНГЕР ---

async def ping_handler(request: web.Request) -> web.Response:
    """Обробник для фейкового сервера."""
    return web.Response(text="Бот працює!")


async def start_fake_server(port: int = 8080) -> web.AppRunner:
    """Запускає легкий aiohttp сервер у фоні."""
    app = web.Application()
    app.router.add_get('/', ping_handler)
    
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    logger.info(f"Фейковий сервер запущено на порту {port}")
    
    return runner


async def self_pinger_worker(url: str) -> None:
    """Відправляє GET-запити на вказаний URL кожні 50 секунд."""
    async with ClientSession() as session:
        while True:
            try:
                async with session.get(url) as response:
                    logger.debug(f"Ping виконано. Статус: {response.status}")
            except Exception as e:
                logger.error(f"Помилка під час ping-запиту: {e}")
            
            await asyncio.sleep(50)

# ---------------------------------


async def contest_notifications_worker(bot: Bot, db, tz) -> None:
    while True:
        now = datetime.now(tz)

        start_cursor = db.contests.find(
            {
                "is_active": False,
                "notified_start": {"$ne": True},
                "start_date": {"$lte": now},
                "end_date": {"$gt": now},
            }
        )

        async for contest in start_cursor:
            await db.contests.update_one(
                {"_id": contest["_id"]},
                {"$set": {"is_active": True, "notified_start": True}},
            )

            users = db.users.find({})
            async for user in users:
                try:
                    await bot.send_message(
                        user["telegram_id"],
                        f"Конкурс розпочато!\n«{contest['name']}» уже приймає вірші.",
                    )
                except Exception:
                    continue

        end_cursor = db.contests.find(
            {
                "is_active": True,
                "notified_end": {"$ne": True},
                "end_date": {"$lte": now},
            }
        )

        async for contest in end_cursor:
            await db.contests.update_one(
                {"_id": contest["_id"]},
                {"$set": {"is_active": False, "notified_end": True}},
            )

            participants = db.submissions.find({"contest_id": str(contest["_id"])})
            sent_to = set()
            async for submission in participants:
                sent_to.add(submission["user_id"])

            for user_id in sent_to:
                try:
                    await bot.send_message(
                        user_id,
                        f"Конкурс «{contest['name']}» завершено. Дякуємо за участь!",
                    )
                except Exception:
                    continue

        await asyncio.sleep(60)


async def main() -> None:
    cfg = get_config()

    db_client = DBClient(cfg.mongo_uri, cfg.mongo_db_name)
    await db_client.ensure_indexes()

    bot = Bot(token=cfg.bot_token)
    dp = Dispatcher()

    dp["db"] = db_client.db

    admin.router.message.middleware(AdminCheckMiddleware())
    admin.router.callback_query.middleware(AdminCheckMiddleware())

    dp.include_router(user.router)
    dp.include_router(admin.router)

    # Запуск фонових задач: нотифікатор, фейковий сервер та пінгер
    notifier_task = asyncio.create_task(contest_notifications_worker(bot, db_client.db, cfg.kyiv_tz))
    
    server_port = 8080 # Можна винести в конфіг (наприклад, cfg.web_port), якщо хостинг вимагає конкретний порт (напр. PORT в Heroku)
    server_runner = await start_fake_server(server_port)
    
    # URL для пінгу. Якщо запускаєш локально або на сервері, який пінгує сам себе - підійде localhost. 
    # Якщо потрібно пінгувати зовнішній домен (наприклад, https://my-bot-app.onrender.com), підстав його сюди.
    ping_url = f"http://127.0.0.1:{server_port}/" 
    pinger_task = asyncio.create_task(self_pinger_worker(ping_url))

    try:
        logger.info("Бот запущено")
        await dp.start_polling(bot)
    finally:
        # Коректне завершення всіх процесів при зупинці бота
        notifier_task.cancel()
        pinger_task.cancel()
        await server_runner.cleanup()
        await db_client.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())