from arq.connections import RedisSettings

from app.core.config import settings
from app.workers.tasks import execute_run_task


class WorkerSettings:
    """ARQ worker configuration."""

    functions = [execute_run_task]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
