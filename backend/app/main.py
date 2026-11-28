import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.agents.analytics_agent import ask_analytics_agent
from app.api.analytics import router as analytics_router
from app.api.orders import router as orders_router

logger = logging.getLogger(__name__)

app = FastAPI(
    title="SupportOps AI API",
    description="Agentic AI Customer Operations Platform",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)

class ChatResponse(BaseModel):
    reply: str
    mode: str
    tools_used: list[str]

@app.get("/")
def root():
    return {
        "message": "Welcome to SupportOps AI",
        "version": "0.1.0",
    }

@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "supportops-ai-api",
    }

@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        return await ask_analytics_agent(request.message)

    except RuntimeError as exc:
        if "GEMINI_API_KEY is missing" in str(exc):
            raise HTTPException(
                status_code=503,
                detail="Gemini API key is not configured",
            ) from exc
        logger.exception("Agent runtime error")
        raise HTTPException(
            status_code=502,
            detail="Analytics Agent failed",
        ) from exc

    except Exception as exc:
        logger.exception("Analytics Agent failed")
        raise HTTPException(
            status_code=502,
            detail="Analytics Agent is temporarily unavailable",
        ) from exc

app.include_router(orders_router)
app.include_router(analytics_router)

from app.api.knowledge import router as knowledge_router

app.include_router(knowledge_router)

from app.api.workflow import router as workflow_router

app.include_router(workflow_router)
