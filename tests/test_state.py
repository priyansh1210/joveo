"""Every Pydantic type kept in graph state must survive a checkpoint round trip, or resume breaks."""

from __future__ import annotations

from typing import get_args, get_type_hints

from pydantic import BaseModel

from scout.graph import SERDE
from scout.schemas import ClarityAssessment
from scout.state import ScoutState


def _models(tp):
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        yield tp
    for arg in get_args(tp):
        yield from _models(arg)


def test_every_state_model_is_on_the_checkpoint_allowlist():
    # An unlisted type comes back from a checkpoint as a plain dict, so `state["clarity"].questions`
    # would crash after a resume. This catches a new state type that someone forgot to register.
    needed = {m.__name__ for hint in get_type_hints(ScoutState).values() for m in _models(hint)}
    allowed = {name for _, name in SERDE._allowed_msgpack_modules}
    assert needed <= allowed, f"register in scout.graph.SERDE: {needed - allowed}"


def test_round_trip_returns_the_model_not_a_dict():
    obj = ClarityAssessment(is_clear=False, questions=["Which city?"])
    assert SERDE.loads_typed(SERDE.dumps_typed(obj)) == obj
