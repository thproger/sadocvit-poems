from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase


class DBClient:
    def __init__(self, mongo_uri: str, db_name: str) -> None:
        self._client = AsyncIOMotorClient(mongo_uri)
        self.db: AsyncIOMotorDatabase = self._client[db_name]

    async def ensure_indexes(self) -> None:
        await self.db.users.create_index("telegram_id", unique=True)
        await self.db.contests.create_index("is_active")
        await self.db.contests.create_index("start_date")
        await self.db.contests.create_index("end_date")
        await self.db.submissions.create_index([("contest_id", 1), ("submitted_at", -1)])
        await self.db.submissions.create_index("is_reviewed")

    async def close(self) -> None:
        self._client.close()
