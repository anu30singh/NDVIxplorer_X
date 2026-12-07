import os
from pathlib import Path

import redis
from dotenv import load_dotenv
from rq import Queue, Worker


def main() -> None:
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    redis_url = os.environ.get("REDIS_URL")
    if not redis_url:
        raise RuntimeError("REDIS_URL must be configured")

    connection = redis.Redis.from_url(redis_url)
    queue = Queue("ndvi-analysis", connection=connection)
    Worker([queue], connection=connection).work()


if __name__ == "__main__":
    main()
