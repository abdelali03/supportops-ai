from functools import lru_cache

from langchain_core.messages import HumanMessage, SystemMessage

from app.llm import get_llm
from app.schemas.workflow import SupervisorPlan


@lru_cache(maxsize=1)
def get_planner():
    return get_llm().with_structured_output(
        SupervisorPlan.model_json_schema(),
        method="json_schema",
    )


async def plan_request(request: str) -> SupervisorPlan:
    raw = await get_planner().ainvoke([
        SystemMessage(content="""
Du bist der Supervisor von SupportOps AI.

Erstelle einen Plan mit maximal 3 Teilaufgaben.

Verfügbare Spezialagenten:
- analytics: Rückgabezahlen und Geschäftsdaten aus PostgreSQL
- knowledge: Rückgabe-, Versand- und Support-Richtlinien
- email: einen E-Mail-Bericht oder Entwurf vorbereiten

Regeln:
- Wähle nur Agents, die für die Anfrage erforderlich sind.
- Verwende bei kombinierten Aufgaben mehrere Agents.
- Die Email-Aufgabe muss am Ende stehen.
- Erstelle keine erfundenen Analyseergebnisse.
- Jeder AgentTask benötigt eine konkrete instruction.
- Wenn ein Nutzer einen Bericht per E-Mail wünscht,
  verwende den Email Agent.
"""),
        HumanMessage(content=request),
    ])

    plan = SupervisorPlan.model_validate(raw)

    if not plan.tasks:
        raise ValueError("Supervisor returned an empty plan")

    # Technische Begrenzung, unabhängig vom Prompt
    tasks = plan.tasks[:3]

    # E-Mail immer zuletzt, weil danach Freigabe folgt
    tasks.sort(key=lambda task: task.agent == "email")

    return SupervisorPlan(tasks=tasks)
