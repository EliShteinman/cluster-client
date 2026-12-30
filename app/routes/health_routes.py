from fastapi import APIRouter

from app.consts import LIVE_PATH, READY_PATH
from app.logger.decorators import log_debug
from app.models import HealthStatus

health_router: APIRouter = APIRouter()


@health_router.get(path=LIVE_PATH)
@log_debug
def report_alive() -> HealthStatus:
    return HealthStatus()


@health_router.get(path=READY_PATH)
@log_debug
def report_ready() -> HealthStatus:
    return HealthStatus()
