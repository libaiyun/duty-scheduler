from fastapi import FastAPI

from app.core.config import settings

app = FastAPI(title="值班管理系统 API", version="0.1.0")


@app.get("/api/v1/health")
async def health() -> dict:
    return {"status": "ok", "service": settings.anyservice_service_name}
