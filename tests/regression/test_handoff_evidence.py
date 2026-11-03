"""Handoff `ai_evidence` block (T-035): optional, strict, and every existing handoff still validates.

The block carries the Evidence Template fields of docs/ai-testing-kit.md section 4. These are framework regression
tests of the Handoff model and the generated schema; they read agents/handoffs/ and write nothing.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from agents.contracts.models import AIEvidence, Handoff

pytestmark = [pytest.mark.regression, pytest.mark.defect("T-035")]

ROOT = Path(__file__).resolve().parents[2]
HANDOFFS = sorted((ROOT / "agents/handoffs").glob("*.json"))
FULL = {
    "prompt_used": "Prompt 25, unchanged",
    "data_shared": "Page object source only; no secrets, no customer data",
    "ai_output_summary": "One draft test, raw output not kept",
    "tester_changes": "Replaced a CSS selector with get_by_role",
    "verification_steps": "Ran the test against the demo target; make quality",
    "reviewer": "test-lead, 2026-11-03",
}
REQUIRED = ["prompt_used", "data_shared", "verification_steps"]
OPTIONAL = ["ai_output_summary", "tester_changes", "reviewer"]


def _handoff(**extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "task_id": "T-900",
        "agent": "qa-architect",
        "inputs_and_dependencies": [],
        "files_changed": [],
        "test_cases": [],
        "requirement_ids": [],
        "execution_evidence": ["not executed"],
        "risks_and_issues": [],
        "completion_status": "REVIEW",
        "next_action": "review",
    }
    return base | extra


def _rejection(data: dict[str, Any]) -> str:
    """The text of the ValidationError for data, failing the test if it validates."""
    with pytest.raises(ValidationError) as caught:
        Handoff.model_validate(data)
    return str(caught.value)


def test_block_absent_is_valid() -> None:
    assert Handoff.model_validate(_handoff()).ai_evidence is None


def test_full_block_is_valid() -> None:
    block = Handoff.model_validate(_handoff(ai_evidence=FULL)).ai_evidence
    assert block is not None
    assert block.model_dump() == FULL


@pytest.mark.parametrize("omit", [*OPTIONAL, OPTIONAL])
def test_partial_block_with_required_fields_only_is_valid(omit: str | list[str]) -> None:
    gone = [omit] if isinstance(omit, str) else omit
    block = Handoff.model_validate(_handoff(ai_evidence={k: v for k, v in FULL.items() if k not in gone})).ai_evidence
    assert block is not None
    assert all(getattr(block, k) is None for k in gone)


@pytest.mark.parametrize("missing", REQUIRED)
def test_block_without_a_required_field_is_rejected(missing: str) -> None:
    block = {k: v for k, v in FULL.items() if k != missing}
    assert missing in _rejection(_handoff(ai_evidence=block))


@pytest.mark.parametrize("field", REQUIRED)
def test_empty_required_field_is_rejected(field: str) -> None:
    assert field in _rejection(_handoff(ai_evidence=FULL | {field: ""}))


def test_unknown_key_in_the_block_is_rejected() -> None:
    assert "prompt_text" in _rejection(_handoff(ai_evidence=FULL | {"prompt_text": "x"}))


def test_unknown_top_level_key_is_still_rejected() -> None:
    assert "ai_evidance" in _rejection(_handoff(ai_evidance=FULL))


@pytest.mark.parametrize("field", REQUIRED + OPTIONAL)
@pytest.mark.parametrize("bad", [7, ["a"], {"a": 1}])
def test_wrong_type_in_the_block_is_rejected(field: str, bad: object) -> None:
    assert field in _rejection(_handoff(ai_evidence=FULL | {field: bad}))


@pytest.mark.parametrize("bad", ["text", ["x"], 5])
def test_block_that_is_not_an_object_is_rejected(bad: object) -> None:
    assert "ai_evidence" in _rejection(_handoff(ai_evidence=bad))


def test_generated_schema_describes_the_block() -> None:
    schema = json.loads((ROOT / "agents/contracts/handoff.schema.json").read_text())
    assert schema == Handoff.model_json_schema()  # regenerated with `tasks.py schema`, not hand-edited
    assert "ai_evidence" not in schema["required"]
    block = schema["$defs"]["AIEvidence"]
    assert block["additionalProperties"] is False
    assert block["required"] == REQUIRED
    assert set(block["properties"]) == set(AIEvidence.model_fields)


def test_existing_handoffs_are_found() -> None:
    assert len(HANDOFFS) >= 30, "agents/handoffs/ should hold the earlier handoffs"


@pytest.mark.parametrize("path", HANDOFFS, ids=lambda p: p.name)
def test_existing_handoff_still_validates(path: Path) -> None:
    assert Handoff.model_validate_json(path.read_text()).task_id == path.name[:5]
