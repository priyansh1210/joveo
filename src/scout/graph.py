"""The LangGraph StateGraph: nodes, edges and the two routing decisions."""

from __future__ import annotations

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.store.base import BaseStore
from pydantic import BaseModel

from scout import routing, schemas
from scout.context import ScoutContext
from scout.nodes.analyse import aggregate, analyse_batch, measure_market, write_brief
from scout.nodes.intake import assess_clarity, clarify, intake
from scout.nodes.preferences import load_preferences, save_preferences
from scout.nodes.search import broaden_search, clean_postings, fetch_postings, plan_search, review_plan
from scout.state import ScoutState

# Checkpoints only deserialize types on this allowlist, so a tampered checkpoint can't load arbitrary classes.
# Every Pydantic model in scout.schemas may sit in state (nested ones too), so all of them are listed.
SERDE = JsonPlusSerializer(
    allowed_msgpack_modules=[
        ("scout.schemas", name)
        for name, obj in vars(schemas).items()
        if isinstance(obj, type) and issubclass(obj, BaseModel) and obj.__module__ == "scout.schemas"
    ]
)


def build_graph(checkpointer: BaseCheckpointSaver | None = None, store: BaseStore | None = None) -> CompiledStateGraph:
    g = StateGraph(ScoutState, context_schema=ScoutContext)

    g.add_node("load_preferences", load_preferences)  # long-term memory (Store)
    g.add_node("intake", intake)
    g.add_node("assess_clarity", assess_clarity)
    g.add_node("clarify", clarify)  # human-in-the-loop pause #1
    g.add_node("plan_search", plan_search)
    g.add_node("review_plan", review_plan)  # human-in-the-loop pause #2
    g.add_node("fetch_postings", fetch_postings)
    g.add_node("clean_postings", clean_postings)
    g.add_node("broaden_search", broaden_search)
    g.add_node("analyse_batch", analyse_batch)  # runs once per batch, in parallel (Send)
    g.add_node("measure_market", measure_market)  # skill demand across full ad texts (jobs API counts)
    g.add_node("aggregate", aggregate)
    g.add_node("write_brief", write_brief)
    g.add_node("save_preferences", save_preferences)

    g.add_edge(START, "load_preferences")
    g.add_edge("load_preferences", "intake")
    g.add_edge("intake", "assess_clarity")
    g.add_conditional_edges(
        "assess_clarity", routing.after_clarity, {"clarify": "clarify", "plan_search": "plan_search", "done": END}
    )
    g.add_edge("clarify", "intake")  # answers are folded into the request, then clarity is re-checked
    g.add_conditional_edges(
        "plan_search",
        routing.after_plan,
        {"review_plan": "review_plan", "fetch_postings": "fetch_postings", "done": END},
    )
    g.add_conditional_edges("review_plan", routing.after_review, {"fetch_postings": "fetch_postings", "done": END})
    g.add_edge("fetch_postings", "clean_postings")
    g.add_conditional_edges(
        "clean_postings",
        routing.after_clean,
        {"broaden_search": "broaden_search", "analyse_batch": "analyse_batch", "aggregate": "aggregate", "done": END},
    )
    g.add_edge("broaden_search", "fetch_postings")
    g.add_edge("analyse_batch", "measure_market")  # fan-in: runs once, after every batch has finished
    g.add_edge("measure_market", "aggregate")
    g.add_edge("aggregate", "write_brief")
    g.add_edge("write_brief", "save_preferences")
    g.add_edge("save_preferences", END)

    # The checkpointer saves state after every step: that is what lets a paused run resume on its thread.
    # The store outlives threads: that is what lets preferences carry over to the next run.
    return g.compile(checkpointer=checkpointer, store=store)
