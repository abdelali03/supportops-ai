from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from app.agents.analytics_agent import ask_analytics_agent
from app.api.analytics import router as analytics_router
from app.api.knowledge import router as knowledge_router
from app.api.orders import router as orders_router
from app.api.workflow import router as workflow_router
from app.config import Settings
from app.runtime import PostgresRuntime, get_runtime
from app.security import get_principal
from app.middleware import RequestContextMiddleware
from app.observability import configure_logging, request_id


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    reply: str
    mode: str
    tools_used: list[str]


def create_app(settings: Settings | None = None, runtime=None):
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application):
        configure_logging()
        if runtime is None:
            settings.validate_server()
            resource = await PostgresRuntime(settings).open()
        else:
            resource = runtime
        application.state.runtime = resource
        try:
            yield
        finally:
            await application.state.runtime.close()
            application.state.runtime = None

    application = FastAPI(title="SupportOps AI API", version="0.9.0", lifespan=lifespan)
    application.state.settings = settings
    application.state.runtime = runtime
    application.add_middleware(RequestContextMiddleware, settings=settings)
    application.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
        allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

    @application.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return JSONResponse(status_code=422, content={"detail": "Invalid request", "error": {
            "code": "validation_error", "request_id": request_id.get(),
            "fields": [{"location": list(error["loc"]), "type": error["type"]} for error in exc.errors()],
        }})

    @application.exception_handler(Exception)
    async def service_error(request, exc):
        return JSONResponse(status_code=503, headers={"X-Request-ID": request_id.get() or "unavailable"},
                            content={"detail": "Service temporarily unavailable", "error": {"code": "service_unavailable"}})

    @application.get("/")
    def root():
        return {"message": "Welcome to SupportOps AI", "version": "0.1.0"}

    @application.get("/health")
    def health():
        return {"status": "ok", "service": "supportops-ai-api"}

    @application.get("/ready")
    async def ready(resource=Depends(get_runtime)):
        try:
            await resource.ready()
        except Exception:
            raise HTTPException(503, "Database is unavailable") from None
        return {"status": "ready", "database": "ok", "checkpointer": "ok"}

    @application.post("/chat", response_model=ChatResponse, dependencies=[Depends(get_principal)])
    async def chat(request: ChatRequest):
        try:
            return await ask_analytics_agent(request.message)
        except Exception:
            raise HTTPException(502, "Analytics Agent is temporarily unavailable") from None

    for router in (orders_router, analytics_router, knowledge_router, workflow_router):
        application.include_router(router, dependencies=[Depends(get_principal)])
    return application


app = create_app()
