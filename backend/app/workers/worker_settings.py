from arq.connections import RedisSettings

from app.core.config import settings
from app.workers.tasks import execute_run_task


def _build_redis_settings() -> RedisSettings:
    """Build ARQ RedisSettings with resilient timeouts/retries for remote TLS Redis."""
    rs = RedisSettings.from_dsn(settings.redis_url)
    rs.conn_timeout = 10
    rs.conn_retries = 10
    rs.conn_retry_delay = 2
    rs.retry_on_timeout = True
    rs.retry_on_error = [ConnectionError, TimeoutError]
    return rs


class WorkerSettings:
    """ARQ worker configuration."""

    functions = [execute_run_task]
    redis_settings = _build_redis_settings()
    retry_jobs = True
    health_check_interval = 300
