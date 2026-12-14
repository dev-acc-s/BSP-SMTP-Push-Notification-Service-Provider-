from fastapi import APIRouter, Security
from fastapi.security import APIKeyHeader

from app.api.v1.integrations import router as integrations_router
from app.api.v1.messages import router as messages_router
from app.api.v1.jobs import router as jobs_router
from app.api.v1.push import router as push_router

api_key_scheme = APIKeyHeader(
    name="X-API-Key",
    scheme_name="API Key",
    auto_error=False
)

api_router = APIRouter(
    dependencies=[Security(api_key_scheme)]
)

api_router.include_router(integrations_router)
api_router.include_router(messages_router)
api_router.include_router(jobs_router)
api_router.include_router(push_router)