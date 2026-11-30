from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.jobs.scheduler import shutdown_scheduler, start_scheduler


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.scheduler_enabled:
        start_scheduler()
    yield
    if settings.scheduler_enabled:
        shutdown_scheduler()


app = FastAPI(title="值班管理系统 API", version="0.1.0", lifespan=lifespan)


@app.get("/api/v1/health")
async def health() -> dict:
    return {"status": "ok", "service": settings.anyservice_service_name}


from app.api.v1 import auth as auth_router  # noqa: E402
from app.api.v1 import org as org_router  # noqa: E402
from app.api.v1 import persons as persons_router  # noqa: E402
from app.api.v1 import shifts as shifts_router  # noqa: E402
from app.api.v1 import templates as templates_router  # noqa: E402
from app.api.v1 import roster as roster_router  # noqa: E402
from app.api.v1 import leave as leave_router  # noqa: E402
from app.api.v1 import coverage as coverage_router  # noqa: E402
from app.api.v1 import swap as swap_router  # noqa: E402
from app.api.v1 import substitute as substitute_router  # noqa: E402
from app.api.v1 import duty_logs as duty_logs_router  # noqa: E402
from app.api.v1 import attendance as attendance_router  # noqa: E402

app.include_router(auth_router.router, prefix="/api/v1")
app.include_router(org_router.router, prefix="/api/v1")
app.include_router(persons_router.router, prefix="/api/v1")
app.include_router(shifts_router.router, prefix="/api/v1")
app.include_router(templates_router.router, prefix="/api/v1")
app.include_router(roster_router.router, prefix="/api/v1")
app.include_router(leave_router.router, prefix="/api/v1")
app.include_router(coverage_router.router, prefix="/api/v1")
app.include_router(swap_router.router, prefix="/api/v1")
app.include_router(substitute_router.router, prefix="/api/v1")
app.include_router(duty_logs_router.router, prefix="/api/v1")
app.include_router(attendance_router.router, prefix="/api/v1")

from app.api.v1 import audit as audit_router  # noqa: E402
from app.api.v1 import messages as messages_router  # noqa: E402

app.include_router(messages_router.router, prefix="/api/v1")
app.include_router(audit_router.router, prefix="/api/v1")

from app.api.v1 import dashboard as dashboard_router  # noqa: E402

app.include_router(dashboard_router.router, prefix="/api/v1")

from app.api.v1 import miniapp_auth as miniapp_auth_router  # noqa: E402
from app.api.v1 import system as system_router  # noqa: E402

app.include_router(miniapp_auth_router.router, prefix="/api/v1")
app.include_router(system_router.router, prefix="/api/v1")
