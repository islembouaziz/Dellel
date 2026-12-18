from fastapi import APIRouter
from ..services import llm_service

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    return {
        "status": "ok",
        "llm": llm_service.check_ollama_health(),
    }
