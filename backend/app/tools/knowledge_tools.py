import json

from langchain.tools import tool

from app.services.knowledge_service import search_policy_chunks


@tool
def search_company_policies(question: str) -> str:
    """Suche relevante Abschnitte aus internen Firmenrichtlinien.

    Verwende dieses Tool für Fragen zu Rückgaben, Versand,
    Reklamationen und Support-Regeln.

    Args:
        question: Die konkrete Suchfrage.
    """

    matches = search_policy_chunks(question, k=3)

    return json.dumps(
        {"matches": matches},
        ensure_ascii=False,
    )
