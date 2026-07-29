"""API v1 router — aggregates all v1 endpoint routers."""

from fastapi import APIRouter

from app.api.v1.audit_logs import router as audit_logs_router
from app.api.v1.auth import router as auth_router
from app.api.v1.customers import router as customers_router
from app.api.v1.development_items import router as development_items_router
from app.api.v1.health import router as health_router
from app.api.v1.instruction_sheets import router as instruction_sheets_router
from app.api.v1.materials import router as materials_router
from app.api.v1.tasks import router as tasks_router
from app.api.v1.users import router as users_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(audit_logs_router)
api_router.include_router(customers_router)
api_router.include_router(development_items_router)
api_router.include_router(instruction_sheets_router)
api_router.include_router(materials_router)
api_router.include_router(tasks_router)
