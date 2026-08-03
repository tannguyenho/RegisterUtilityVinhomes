import asyncio
import os
import signal

import dotenv

from backend.database import DATABASE_URL, ROOT_DIR, init_db
from backend.job_runner import JobRunner


async def run() -> None:
    dotenv.load_dotenv(ROOT_DIR / ".env")
    if os.getenv("APP_ENV", "development").lower() == "production":
        if DATABASE_URL.startswith("sqlite"):
            raise RuntimeError("Production worker requires PostgreSQL via DATABASE_URL")
        if not os.getenv("TOKEN_ENCRYPTION_KEY"):
            raise RuntimeError("Production worker requires TOKEN_ENCRYPTION_KEY")
    init_db()
    runner = JobRunner()
    runner.start()
    stopped = asyncio.Event()
    loop = asyncio.get_running_loop()
    for name in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(name, stopped.set)
    await stopped.wait()
    await runner.stop()


if __name__ == "__main__":
    asyncio.run(run())
