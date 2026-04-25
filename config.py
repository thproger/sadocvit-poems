from dataclasses import dataclass
import os
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


load_dotenv()


@dataclass(slots=True)
class Config:
    bot_token: str
    mongo_uri: str
    mongo_db_name: str = "poetry_bot"
    kyiv_tz: ZoneInfo = ZoneInfo("Europe/Kyiv")


def get_config() -> Config:
    bot_token = os.getenv("BOT_TOKEN", "")
    mongo_uri = os.getenv("MONGO_URI", "")
    mongo_db_name = os.getenv("MONGO_DB_NAME", "poetry_bot")

    if not bot_token:
        raise ValueError("Змінна середовища BOT_TOKEN не встановлена")
    if not mongo_uri:
        raise ValueError("Змінна середовища MONGO_URI не встановлена")

    return Config(
        bot_token=bot_token,
        mongo_uri=mongo_uri,
        mongo_db_name=mongo_db_name,
    )
