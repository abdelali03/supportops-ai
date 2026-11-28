import logging

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.knowledge_agent import ask_knowledge_agent

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/knowledge",
    tags=["Knowledge"],
)


class KnowledgeRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class KnowledgeResponse(BaseModel):
    reply: str
    mode: str
    tools_used: list[str]
    sources: list[str]


@router.post("/ask", response_model=KnowledgeResponse)
async def ask_knowledge(request: KnowledgeRequest):
    try:
        return await ask_knowledge_agent(request.question)

    except RuntimeError as exc:
        if "GEMINI_API_KEY is missing" in str(exc):
            raise HTTPException(
                status_code=503,
                detail="Gemini API key is not configured",
            ) from exc

        logger.exception("Knowledge Agent runtime error")

        raise HTTPException(
            status_code=502,
            detail="Knowledge Agent failed",
        ) from exc

    except Exception as exc:
        logger.exception("Knowledge Agent failed")

        raise HTTPException(
            status_code=502,
            detail="Knowledge Agent is temporarily unavailable",
        ) from exc
