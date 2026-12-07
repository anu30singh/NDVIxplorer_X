import os
from pathlib import Path


class JobQueueUnavailable(RuntimeError):
    pass


def is_queue_enabled() -> bool:
    return bool(os.environ.get("REDIS_URL"))


def enqueue_analysis(storage_dir: Path, job_id: str) -> None:
    redis_url = os.environ.get("REDIS_URL")
    if not redis_url:
        raise JobQueueUnavailable("Redis job queue is not configured")

    try:
        import redis
        from rq import Queue
        from app.services.analysis_job import process_queued_analysis
    except ImportError as error:
        raise JobQueueUnavailable(
            "Redis job queue dependencies are unavailable"
        ) from error

    try:
        connection = redis.Redis.from_url(
            redis_url,
            socket_connect_timeout=5,
            socket_timeout=5,
        )
        timeout = int(os.environ.get("ANALYSIS_JOB_TIMEOUT_SECONDS", "7200"))
        queue = Queue("ndvi-analysis", connection=connection)
        queue.enqueue(
            process_queued_analysis,
            str(storage_dir),
            job_id,
            job_timeout=timeout,
            result_ttl=3600,
            failure_ttl=86400,
        )
    except Exception as error:
        raise JobQueueUnavailable(
            "Analysis job could not be added to the processing queue"
        ) from error
