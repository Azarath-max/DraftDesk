from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth import router as auth_router
from .config import get_settings
from .dashboard import router as dashboard_router
from .inbound import router as inbound_router
from .knowledge import router as knowledge_router
from .observability import RequestContextMiddleware
from .security_headers import SecurityHeadersMiddleware
from .tickets import router as tickets_router

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(SecurityHeadersMiddleware, hsts=settings.enable_hsts)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth_router)
app.include_router(inbound_router)
app.include_router(dashboard_router)
app.include_router(tickets_router)
app.include_router(knowledge_router)
