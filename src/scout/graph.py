"""The LangGraph StateGraph: nodes, edges and the two routing decisions."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from scout import routing, schemas
from scout.context import ScoutContext
from scout.nodes.intake import assess_clarity, clarify, intake
from scout.nodes.search import broaden_search, clean_postings, fetch_postings, plan_search
from scout.state import ScoutState

# Checkpoints only deserialize types on this allowlist, so a tampered checkpoint can't load arbitrary classes.
SERDE = JsonPlusSerializer(
    allowed_msgpack_modules=[
        ("scout.schemas", t.__name__)
        for t in (
            schemas.HiringRequest,
            schemas.ClarityAssessment,
            schemas.QAPair,
            schemas.SearchPlan,
            schemas.Posting,
            schemas.SearchCall,
        )
    ]
)


def build_graph(checkpointer: BaseCheckpointSaver | None = None) -> CompiledStateGraph:
    g = StateGraph(ScoutState, context_schema=ScoutContext)

    g.add_node("intake", intake)
    g.add_node("assess_clarity", assess_clarity)
    g.add_node("clarify", clarify)  # the human-in-the-loop pause
    g.add_node("plan_search", plan_search)
    g.add_node("fetch_postings", fetch_postings)
    g.add_node("clean_postings", clean_postings)
    g.add_node("broaden_search", broaden_search)

    g.add_edge(START, "intake")
    g.add_edge("intake", "assess_clarity")
    g.add_conditional_edges(
        "assess_clarity", routing.after_clarity, {"clarify": "clarify", "plan_search": "plan_search", "done": END}
    )
    g.add_edge("clarify", "intake")  # answers are folded into the request, then clarity is re-checked
    g.add_conditional_edges("plan_search", routing.after_plan, {"fetch_postings": "fetch_postings", "done": END})
    g.add_edge("fetch_postings", "clean_postings")
    g.add_conditional_edges("clean_postings", routing.after_clean, {"broaden_search": "broaden_search", "done": END})
    g.add_edge("broaden_search", "fetch_postings")

    # The checkpointer saves state after every step: that is what lets a paused run resume on its thread.
    return g.compile(checkpointer=checkpointer)
