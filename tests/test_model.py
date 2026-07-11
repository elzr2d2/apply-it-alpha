"""Job pydantic model — through the public API (model_validate / model_dump).
Defaults are asserted as literals read from the schema as spec; round-trip is a
genuine invariant (dump then validate is identity), exercised with hypothesis."""
import pytest
from hypothesis import given, strategies as st
from pydantic import ValidationError

from model import Job, StatusEvent


def test_minimal_valid_job_has_expected_defaults():
    j = Job.model_validate({"id": "x", "company": "C", "role": "R"})
    assert j.status == "found"
    assert j.status_history == []
    assert j.next_action == ""
    assert j.files == {}
    assert j.match_score is None
    assert j.decision is None
    assert j.positioning_mode is None
    assert j.positioning_confidence is None
    assert j.positioning_runner_up is None
    assert j.positioning_why is None


def test_missing_required_field_raises():
    with pytest.raises(ValidationError):
        Job.model_validate({"company": "C", "role": "R"})   # no id


def test_status_history_dicts_become_statusevents():
    j = Job.model_validate({"id": "x", "company": "C", "role": "R",
                            "status_history": [{"status": "found", "date": "2026-01-01"}]})
    assert isinstance(j.status_history[0], StatusEvent)
    assert j.status_history[0].status == "found"


def test_add_job_style_meta_conforms_to_schema():
    # a meta dict shaped exactly as add_job.main() emits it must validate
    meta = {
        "id": "2026-01-01__c__r", "company": "C", "role": "R",
        "source": "", "url": "", "date_found": "2026-01-01",
        "match_score": None, "decision": None, "status": "found",
        "status_history": [{"status": "found", "date": "2026-01-01"}],
        "next_action": "", "next_action_date": None, "notes": "", "files": {},
    }
    Job.model_validate(meta)   # must not raise


def test_positioning_fields_conform_to_schema():
    # a meta dict with populated positioning fields (as positioning.py would emit) must validate
    meta = {
        "id": "2026-01-01__c__r", "company": "C", "role": "R",
        "source": "", "url": "", "date_found": "2026-01-01",
        "match_score": None, "decision": None,
        "positioning_mode": "AI Platform / Internal Tools",
        "positioning_confidence": 0.51,
        "positioning_runner_up": "AI SDLC / DevTools",
        "positioning_why": "Strong internal-tooling signals outweigh SDLC keyword overlap.",
        "status": "found",
        "status_history": [{"status": "found", "date": "2026-01-01"}],
        "next_action": "", "next_action_date": None, "notes": "", "files": {},
    }
    j = Job.model_validate(meta)   # must not raise
    assert j.positioning_mode == "AI Platform / Internal Tools"
    assert j.positioning_confidence == 0.51
    assert j.positioning_runner_up == "AI SDLC / DevTools"
    assert j.positioning_why == "Strong internal-tooling signals outweigh SDLC keyword overlap."


@given(
    id=st.text(min_size=1),
    company=st.text(),
    role=st.text(),
    notes=st.text(),
    match_score=st.one_of(st.none(), st.integers()),
)
def test_dump_then_validate_is_identity(id, company, role, notes, match_score):
    j = Job.model_validate({"id": id, "company": company, "role": role,
                            "notes": notes, "match_score": match_score})
    assert Job.model_validate(j.model_dump()) == j
