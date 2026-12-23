from fastapi import FastAPI

from app.api.routes.billing import router as billing_router
from app.api.routes.generation import router as generation_router
from app.api.routes.health import router as health_router
from app.api.routes.tenants import router as tenants_router
from app.api.routes.usage import router as usage_router
from app.api.routes.webhooks import router as webhooks_router
from app.core.config import settings

app = FastAPI(title=settings.app_name, version="0.1.0")
app.include_router(health_router)
app.include_router(tenants_router)
app.include_router(generation_router)
app.include_router(usage_router)
app.include_router(billing_router)
app.include_router(webhooks_router)
