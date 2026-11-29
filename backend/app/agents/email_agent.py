from functools import lru_cache

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy

from app.llm import get_llm
from app.schemas.workflow import EmailDraft
from app.observability import callback_config
from app.reliability import invoke_readonly


@lru_cache(maxsize=1)
def get_email_agent():
    return create_agent(
        model=get_llm(),
        tools=[],
        response_format=ToolStrategy(EmailDraft, handle_errors=False),
        system_prompt="""
Du bist der Email Agent von SupportOps AI.

Erstelle professionelle deutschsprachige E-Mail-Entwürfe.

Regeln:
- Verwende ausschließlich bereitgestellte Ergebnisse.
- Erfinde keine Kennzahlen und Richtlinien.
- Erfinde keine Empfängeradressen.
- Wenn kein verifizierter Empfänger vorhanden ist, to=null.
- Sende niemals selbst eine E-Mail.
- Gib Betreff, Inhalt und optional Empfänger strukturiert aus.
""",
    )


async def draft_email(
    user_request: str,
    results: list[dict],
) -> dict:
    context = "\n\n".join(
        f"{item['agent']}:\n{item['reply']}"
        for item in results
    )

    result = await invoke_readonly(lambda: get_email_agent().ainvoke({
        "messages": [{
            "role": "user",
            "content": (
                f"Benutzerauftrag:\n{user_request}\n\n"
                f"Bestätigte Ergebnisse:\n"
                f"{context or 'Keine zusätzlichen Daten vorhanden.'}"
            ),
        }]
    }, config=callback_config()))

    structured = result["structured_response"]
    draft = EmailDraft.model_validate(structured)

    # Sicherheitsregel: Noch keine Empfängerfreigabe implementiert
    draft.to = None

    return draft.model_dump()
