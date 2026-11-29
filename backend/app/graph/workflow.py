from app.schemas.workflow import ChartData, ChartPoint, EmailDraft
from functools import lru_cache

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents.analytics_agent import ask_analytics_agent
from app.agents.knowledge_agent import ask_knowledge_agent
from app.agents.email_agent import draft_email
from app.agents.supervisor import plan_request
from app.graph.state import SupportState
from app.observability import emit, traced_agent


@traced_agent("supervisor")
async def planner_node(state: SupportState) -> dict:
    plan = await plan_request(state["user_request"])

    return {
        "tasks": [task.model_dump() for task in plan.tasks],
        "task_index": 0,
    }


async def router_node(state: SupportState) -> dict:
    index = state["task_index"]
    tasks = state["tasks"]

    next_agent = (
        tasks[index]["agent"]
        if index < len(tasks)
        else "finish"
    )

    await emit("routing_decision", next_agent=next_agent, task_index=index)
    return {"next_agent": next_agent}


@traced_agent("analytics")
async def analytics_node(state: SupportState) -> dict:
    task = state["tasks"][state["task_index"]]
    result = await ask_analytics_agent(task["instruction"])

    updates = {
        "results": state["results"] + [{
            "agent": "analytics",
            "reply": result["reply"],
        }],
        "agents_used": state["agents_used"] + ["analytics"],
        "tools_used": state["tools_used"] + result["tools_used"],
    }

    statistics = result.get("analytics_data")

    if statistics is not None:
        chart = ChartData(
            title=f"Rückgaben der letzten {statistics['days']} Tage",
            days=statistics["days"],
            total=statistics["total_returns"],
            points=[
                ChartPoint(
                    label=item["reason"],
                    value=item["count"],
                )
                for item in statistics["breakdown"]
            ],
        )

        updates["chart"] = chart.model_dump()

    return updates


@traced_agent("knowledge")
async def knowledge_node(state: SupportState) -> dict:
    task = state["tasks"][state["task_index"]]
    result = await ask_knowledge_agent(task["instruction"])

    return {
        "results": state["results"] + [{
            "agent": "knowledge",
            "reply": result["reply"],
        }],
        "agents_used": state["agents_used"] + ["knowledge"],
        "tools_used": (
            state["tools_used"] + result["tools_used"]
        ),
        "sources": list(dict.fromkeys(
            state["sources"] + result["sources"]
        )),
    }


@traced_agent("email")
async def email_node(state: SupportState) -> dict:
    draft = await draft_email(
        user_request=state["user_request"],
        results=state["results"],
    )
    draft = EmailDraft.model_validate(draft).model_copy(update={"to": None}).model_dump()

    return {
        "email_draft": draft,
        "agents_used": state["agents_used"] + ["email"],
        "status": "pending_approval",
    }


def approval_node(state: SupportState) -> dict:
    decision = interrupt({
        "type": "email_approval",
        "draft": state["email_draft"],
        "question": "Diesen E-Mail-Entwurf freigeben?",
    })

    approved = (
        isinstance(decision, dict)
        and decision.get("approved") is True
    )

    return {
        "status": "approved" if approved else "rejected"
    }


def advance_node(state: SupportState) -> dict:
    return {"task_index": state["task_index"] + 1}


def finalize_node(state: SupportState) -> dict:
    if not state["tasks"]:
        return {"status": "unsupported", "reply": "Bitte konkretisiere eine Anfrage zu Rückgaben, Firmenrichtlinien oder einem E-Mail-Entwurf."}
    sections = [
        f"**{item['agent'].title()} Agent**\n{item['reply']}"
        for item in state["results"]
    ]

    status = state.get("status", "completed")

    if status == "approved":
        sections.append(
            "**E-Mail-Entwurf freigegeben.** "
            "Es wurde noch keine E-Mail versendet."
        )
    elif status == "rejected":
        sections.append("**E-Mail-Entwurf abgelehnt.**")

    if not sections and state.get("email_draft"):
        sections.append("E-Mail-Entwurf wurde erstellt.")

    return {
        "reply": "\n\n".join(sections) or "Aufgabe abgeschlossen.",
        "status": (
            status if status in ("approved", "rejected")
            else "completed"
        ),
    }


def dispatch(state: SupportState) -> str:
    return state["next_agent"]


@lru_cache(maxsize=1)
def get_workflow(checkpointer):
    builder = StateGraph(SupportState)

    builder.add_node("planner", planner_node)
    builder.add_node("router", router_node)
    builder.add_node("analytics", analytics_node)
    builder.add_node("knowledge", knowledge_node)
    builder.add_node("email", email_node)
    builder.add_node("approval", approval_node)
    builder.add_node("advance", advance_node)
    builder.add_node("finalize", finalize_node)

    builder.add_edge(START, "planner")
    builder.add_edge("planner", "router")

    builder.add_conditional_edges(
        "router",
        dispatch,
        {
            "analytics": "analytics",
            "knowledge": "knowledge",
            "email": "email",
            "finish": "finalize",
        },
    )

    builder.add_edge("analytics", "advance")
    builder.add_edge("knowledge", "advance")

    builder.add_edge("email", "approval")
    builder.add_edge("approval", "advance")

    builder.add_edge("advance", "router")
    builder.add_edge("finalize", END)

    return builder.compile(checkpointer=checkpointer)
