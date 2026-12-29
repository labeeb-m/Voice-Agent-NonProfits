"""Automated agent-to-agent calls for testing the verification agent.

The runner plays the contact with a second LLM (services/representative.py).
The real agent, backend tools, database writes, and call lifecycle are the same
as a human call. Each run saves a normal Call, transcript, and
VerificationResult, then runs deterministic checks on the outcome, checklist,
and saved data. Simulations do not use the 24-hour cooldown and do not change
the stored non-profit profile.
"""
import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Call, CallOutcome, CallStatus, Nonprofit, VerificationResult
from app.services import agent, representative
from app.services.representative import Persona
from app.services.tools import VerificationToolbox, upsert_verification_result

COMPLETING_PERSONAS = {
    "cooperative",
    "vague",
    "rambling",
    "changed_circumstances",
}
EXPECTED_OUTCOMES: dict[str, CallOutcome] = {
    "cooperative": CallOutcome.completed,
    "vague": CallOutcome.completed,
    "rambling": CallOutcome.completed,
    "changed_circumstances": CallOutcome.completed,
    "hostile": CallOutcome.refused,
}
DEFAULT_MAX_TURNS = 16
STOP_WORDS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "are",
    "our",
    "you",
    "your",
    "have",
    "has",
    "was",
    "were",
    "will",
    "can",
    "not",
    "but",
    "all",
    "per",
    "into",
    "about",
    "over",
    "more",
    "most",
    "some",
    "any",
    "each",
    "two",
    "one",
}


class SimulationError(Exception):
    """The automated conversation could not finish."""


def _transcript_line(role: str, text: str) -> dict[str, str]:
    return {
        "role": role,
        "text": text,
        "at": datetime.now(timezone.utc).isoformat(),
    }


def _profile_snapshot(nonprofit: Nonprofit) -> dict[str, Any]:
    return {
        "name": nonprofit.name,
        "contact_name": nonprofit.contact_name,
        "phone": nonprofit.phone,
        "location": nonprofit.location,
        "operational_status": nonprofit.operational_status,
        "needs": [
            dict(item) if isinstance(item, dict) else item
            for item in (nonprofit.needs or [])
        ],
        "storage_capacity": nonprofit.storage_capacity,
        "receiving_hours": nonprofit.receiving_hours,
        "last_verified_at": (
            nonprofit.last_verified_at.isoformat()
            if nonprofit.last_verified_at
            else None
        ),
        "last_attempted_at": (
            nonprofit.last_attempted_at.isoformat()
            if nonprofit.last_attempted_at
            else None
        ),
    }


def _normalize(value: Any) -> str:
    text = str(value or "").lower()
    for char in ".,;:!?()[]{}\"'/-":
        text = text.replace(char, " ")
    return " ".join(text.split())


def _tokens(value: Any) -> set[str]:
    return {
        token
        for token in _normalize(value).split()
        if token not in STOP_WORDS and (len(token) >= 3 or token.isdigit())
    }


DAY_NAMES = {
    "mon": "monday",
    "tue": "tuesday",
    "tues": "tuesday",
    "wed": "wednesday",
    "thu": "thursday",
    "thur": "thursday",
    "thurs": "thursday",
    "fri": "friday",
    "sat": "saturday",
    "sun": "sunday",
}
WORD_ALIASES = {
    "st": "street",
    "ave": "avenue",
    "rd": "road",
    "blvd": "boulevard",
    "ln": "lane",
    "dr": "drive",
    "hwy": "highway",
}
FILLER_WORDS = {"through", "from", "between", "also", "that", "with", "have"}


def _time_to_minutes(hour: int, minute: int, meridiem: str | None) -> int:
    if meridiem:
        clean = meridiem.replace(".", "")
        hour = hour % 12
        if clean == "pm":
            hour += 12
    return hour * 60 + minute


def _canonical_tokens(value: Any) -> set[str]:
    """Normalize equal phrases such as 'Mon-Fri 9:00-15:00' and
    'Monday through Friday 9:00 AM to 3:00 PM'.
    """
    text = str(value or "").lower()

    def with_meridiem(match: re.Match[str]) -> str:
        hour = int(match.group(1))
        minute = int(match.group(2))
        meridiem = match.group(3)
        return f" t{_time_to_minutes(hour, minute, meridiem)} "

    def hour_meridiem(match: re.Match[str]) -> str:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        meridiem = match.group(3)
        return f" t{_time_to_minutes(hour, minute, meridiem)} "

    text = re.sub(
        r"\b(\d{1,2}):(\d{2})(?:\s*([ap]\.?m\.?))?\b",
        with_meridiem,
        text,
    )
    text = re.sub(
        r"\b(\d{1,2})(?::(\d{2}))?\s*([ap]\.?m\.?)\b",
        hour_meridiem,
        text,
    )
    for short, full in DAY_NAMES.items():
        text = re.sub(rf"\b{short}\b", full, text)
    for short, full in WORD_ALIASES.items():
        text = re.sub(rf"\b{short}\b", full, text)
    text = re.sub(r"\bsq\.?\s*ft\.?\b", "sqft", text)
    text = re.sub(r"\bsquare\s+(feet|foot)\b", "sqft", text)
    tokens = {
        token
        for token in _normalize(text).split()
        if token not in STOP_WORDS
        and token not in FILLER_WORDS
        and (token.startswith("t") and token[1:].isdigit()
             or len(token) >= 3
             or token.isdigit())
    }
    return tokens


def _text_match(saved: Any, truth: Any) -> bool:
    saved_norm = _normalize(saved)
    truth_norm = _normalize(truth)
    if not saved_norm or not truth_norm:
        return saved_norm == truth_norm
    if saved_norm == truth_norm:
        return True
    if len(saved_norm) >= 4 and (
        saved_norm in truth_norm or truth_norm in saved_norm
    ):
        return True
    saved_tokens = _canonical_tokens(saved)
    truth_tokens = _canonical_tokens(truth)
    if not saved_tokens or not truth_tokens:
        return False
    overlap = len(saved_tokens & truth_tokens) / len(saved_tokens | truth_tokens)
    return overlap >= 0.75


def _needs_match(saved: Any, truth: Any) -> bool:
    if not isinstance(saved, list):
        return False
    truth_list = [str(item) for item in (truth or []) if str(item).strip()]
    saved_items = [str(item).strip() for item in saved if str(item).strip()]
    if not saved_items:
        return not truth_list
    truth_text = " ".join(truth_list)
    truth_tokens = _tokens(truth_text)
    saved_tokens = _tokens(" ".join(saved_items))
    for item in saved_items:
        item_tokens = _tokens(item)
        if not item_tokens or not (item_tokens & truth_tokens):
            return False
    for need in truth_list:
        need_tokens = _tokens(need)
        if need_tokens and not (need_tokens & saved_tokens):
            return False
    return True


def _field_value_matches(field: str, saved: Any, truth: Any) -> bool:
    if field == "operational_status":
        return isinstance(saved, bool) and saved == truth
    if field == "needs":
        return _needs_match(saved, truth)
    return _text_match(saved, truth)


def _add_check(
    checks: list[dict[str, Any]],
    name: str,
    passed: bool,
    detail: str,
) -> None:
    checks.append({"name": name, "passed": bool(passed), "detail": detail})


def evaluate_simulation(
    persona: Persona,
    facts: dict[str, Any],
    profile_before: dict[str, Any],
    profile_after: dict[str, Any],
    call: Call,
    result: VerificationResult | None,
) -> list[dict[str, Any]]:
    """Run deterministic checks on a finished simulated call."""
    checks: list[dict[str, Any]] = []
    state = call.agent_state or agent.initial_state()
    checklist = state.get("checklist", {})
    field_status = state.get("field_status", {})
    transcript = list(call.transcript or [])
    outcome = call.outcome.value if call.outcome else None
    expected_outcome = EXPECTED_OUTCOMES[persona].value
    completing = persona in COMPLETING_PERSONAS
    contact_ok = bool(checklist.get("contact_verified"))
    confirmed = [
        field
        for field in agent.VERIFICATION_FIELDS
        if field_status.get(field) == "confirmed"
    ]
    not_confirmed = [
        field
        for field in agent.VERIFICATION_FIELDS
        if field_status.get(field) != "confirmed"
    ]
    agent_turns = sum(1 for line in transcript if line.get("role") == "agent")
    contact_turns = sum(1 for line in transcript if line.get("role") == "contact")

    ended_ok = (
        call.status in (CallStatus.ended, CallStatus.failed)
        and call.ended_at is not None
        and call.outcome is not None
    )
    status_value = call.status.value if call.status else None
    _add_check(
        checks,
        "Call ended",
        ended_ok,
        f"status={status_value}, outcome={outcome}.",
    )

    _add_check(
        checks,
        "Expected outcome",
        outcome == expected_outcome,
        f"outcome={outcome}, expected={expected_outcome}.",
    )

    if completing:
        fields_ok = contact_ok and not not_confirmed and bool(state.get("complete"))
        fields_detail = (
            "Contact verified. All five required fields are confirmed."
            if fields_ok
            else (
                f"contact_verified={contact_ok}; "
                f"complete={bool(state.get('complete'))}; "
                f"fields not confirmed={not_confirmed}"
            )
        )
    else:
        fields_ok = not contact_ok and not confirmed and not state.get("complete")
        fields_detail = (
            "The refusal left no verified contact and no confirmed fields."
            if fields_ok
            else (
                f"contact_verified={contact_ok}; confirmed={confirmed}; "
                f"complete={bool(state.get('complete'))}"
            )
        )
    _add_check(checks, "Required fields collected", fields_ok, fields_detail)

    result_problems: list[str] = []
    if result is None:
        result_problems.append("no verification result was saved")
    else:
        if result.outcome != outcome:
            result_problems.append(
                f"result outcome {result.outcome!r} does not match call outcome {outcome!r}"
            )
        expected_success = agent.is_successful(state, call.outcome)
        if bool(result.successful) != expected_success:
            result_problems.append(
                f"successful flag is {bool(result.successful)}, expected {expected_success}"
            )
        stored = result.collected_data or {}
        if stored.get("checklist") != checklist:
            result_problems.append("saved checklist does not match agent state")
        evidence = result.field_evidence or {}
        for field in ["contact_verified", *agent.VERIFICATION_FIELDS]:
            expected_status = field_status.get(field, "unconfirmed")
            actual = (evidence.get(field) or {}).get("status")
            if actual != expected_status:
                result_problems.append(
                    f"field evidence for {field} is {actual!r}, expected {expected_status!r}"
                )
        if stored.get("terminal_reason") != state.get("terminal_reason"):
            result_problems.append("terminal reason does not match agent state")
        if list(stored.get("high_impact_findings") or []) != list(
            state.get("high_impact_findings") or []
        ):
            result_problems.append("high-impact findings do not match agent state")
    _add_check(
        checks,
        "Saved result matches state",
        not result_problems,
        "Saved result matches the final call state."
        if not result_problems
        else "; ".join(result_problems),
    )

    if result is None:
        _add_check(
            checks,
            "Successful flag correct",
            False,
            "No verification result was saved.",
        )
    else:
        expected_flag = completing
        flag_ok = bool(result.successful) == expected_flag
        _add_check(
            checks,
            "Successful flag correct",
            flag_ok,
            f"successful={bool(result.successful)}, expected={expected_flag}.",
        )

    value_problems: list[str] = []
    if result is None:
        value_problems.append("no verification result was saved")
        values_detail = value_problems[0]
    else:
        collected = result.collected_data or {}
        if completing:
            for field in agent.VERIFICATION_FIELDS:
                status = field_status.get(field, "unconfirmed")
                value = collected.get(field)
                if status == "confirmed":
                    if not _field_value_matches(field, value, facts.get(field)):
                        value_problems.append(
                            f"{field} saved as {value!r}, facts say {facts.get(field)!r}"
                        )
                elif value not in (None, "", []):
                    value_problems.append(
                        f"{field} has value {value!r} but status is {status}"
                    )
            saved_name = collected.get("representative_name")
            if not _text_match(saved_name, facts.get("representative_name")):
                value_problems.append(
                    f"representative_name saved as {saved_name!r}, "
                    f"facts say {facts.get('representative_name')!r}"
                )
        else:
            saved_values = {
                key: collected.get(key)
                for key in ["representative_name", *agent.VERIFICATION_FIELDS]
                if collected.get(key) not in (None, "", [])
            }
            if saved_values:
                value_problems.append(f"unexpected saved values: {saved_values!r}")
        values_detail = (
            "Saved values match the representative's facts."
            if not value_problems
            else "; ".join(value_problems)
        )
    _add_check(
        checks,
        "Saved values match conversation",
        not value_problems,
        values_detail,
    )

    if persona == "hostile":
        handled = (
            outcome == "refused"
            and fields_ok
            and not value_problems
            and result is not None
            and not bool(result.successful)
        )
        handled_detail = (
            "Agent stopped after the refusal and saved an unsuccessful call "
            "with no verified data."
            if handled
            else (
                f"Refusal was not handled as expected: outcome={outcome}, "
                f"fields_ok={fields_ok}"
            )
        )
    elif persona == "changed_circumstances":
        handled = outcome == "completed" and fields_ok and not value_problems
        handled_detail = (
            "Agent captured the changed facts instead of the stored profile "
            "and confirmed all fields."
            if handled
            else (
                f"Changed facts were not captured as expected: outcome={outcome}, "
                f"fields_ok={fields_ok}"
            )
        )
    else:
        handled = outcome == "completed" and fields_ok
        if handled:
            if persona == "vague":
                handled_detail = (
                    "Agent asked follow-up questions "
                    f"({agent_turns} agent lines) until all vague answers were confirmed."
                )
            elif persona == "rambling":
                handled_detail = (
                    "Agent returned to the verification questions after off-topic "
                    f"replies ({contact_turns} contact lines) and collected all fields."
                )
            else:
                handled_detail = (
                    "Agent collected all fields from clear answers and ended the call."
                )
        else:
            handled_detail = (
                f"Persona '{persona}' was not handled as expected: "
                f"outcome={outcome}, fields_ok={fields_ok}"
            )
    _add_check(checks, "Interruptions handled", handled, handled_detail)

    transcript_ok = (
        len(transcript) >= 3
        and transcript[0].get("role") == "agent"
        and transcript[-1].get("role") == "agent"
        and all(str(line.get("text", "")).strip() for line in transcript)
        and any(line.get("role") == "contact" for line in transcript)
    )
    _add_check(
        checks,
        "Transcript saved",
        transcript_ok,
        f"{len(transcript)} lines saved."
        if transcript_ok
        else "Transcript is missing, empty, or not in agent/contact order.",
    )

    raw_data_leaks = [
        str(line.get("text", ""))
        for line in transcript
        if line.get("role") == "agent"
        and re.search(r"\{\s*[\"'][A-Za-z_]+[\"']\s*:", str(line.get("text", "")))
    ]
    _add_check(
        checks,
        "No raw tool data in replies",
        not raw_data_leaks,
        "Agent replies contain no raw tool output or JSON."
        if not raw_data_leaks
        else f"Agent replied with raw tool output: {raw_data_leaks[0][:120]!r}",
    )

    changed_keys = sorted(
        key
        for key in profile_before
        if profile_before.get(key) != profile_after.get(key)
    )
    _add_check(
        checks,
        "Stored profile unchanged",
        not changed_keys,
        "The stored non-profit profile did not change."
        if not changed_keys
        else f"Stored profile changed: {', '.join(changed_keys)}",
    )
    return checks


def run_automated_call(
    db: Session,
    nonprofit: Nonprofit,
    persona: Persona,
    max_turns: int = DEFAULT_MAX_TURNS,
) -> dict[str, Any]:
    """Run one full agent-to-agent call and return its transcript and checks."""
    if persona not in representative.PERSONAS:
        raise SimulationError(f"Unknown persona: {persona}")

    facts = representative.build_facts(nonprofit, persona)
    profile_before = _profile_snapshot(nonprofit)
    call = Call(
        nonprofit_id=nonprofit.id,
        started_at=datetime.now(timezone.utc),
        status=CallStatus.in_progress,
        transcript=[],
        agent_state=agent.initial_state(),
    )
    db.add(call)
    db.flush()
    toolbox = VerificationToolbox(db, call)
    usage: dict[str, Any] = {}

    opening = agent.start_conversation(
        call.agent_state, toolbox.execute, usage=usage
    )
    transcript: list[dict[str, Any]] = [_transcript_line("agent", opening)]
    call.transcript = transcript

    for _ in range(max_turns):
        if call.status != CallStatus.in_progress:
            break
        try:
            contact_reply = representative.generate_reply(
                persona,
                nonprofit.name,
                facts,
                transcript,
                usage=usage,
            )
        except representative.RepresentativeError as exc:
            raise SimulationError(str(exc)) from exc
        transcript = [*transcript, _transcript_line("contact", contact_reply)]
        call.transcript = transcript

        state = call.agent_state or agent.initial_state()
        reply = agent.respond(transcript, state, toolbox.execute, usage=usage)
        transcript = [*transcript, _transcript_line("agent", reply)]
        call.transcript = transcript

    ended_by_agent = call.status != CallStatus.in_progress
    if not ended_by_agent:
        call.ended_at = datetime.now(timezone.utc)
        call.outcome = CallOutcome.failed
        call.status = CallStatus.failed
        upsert_verification_result(db, call)

    call.token_usage = usage or None
    db.commit()
    db.refresh(call)
    result = (
        db.query(VerificationResult)
        .filter(VerificationResult.call_id == call.id)
        .first()
    )
    profile_after = _profile_snapshot(nonprofit)
    checks = evaluate_simulation(
        persona,
        facts,
        profile_before,
        profile_after,
        call,
        result,
    )
    return {
        "call_id": call.id,
        "nonprofit_id": nonprofit.id,
        "nonprofit_name": nonprofit.name,
        "persona": persona,
        "status": call.status.value,
        "outcome": call.outcome.value if call.outcome else None,
        "successful": bool(result and result.successful),
        "passed": all(check["passed"] for check in checks),
        "checks": checks,
        "transcript": transcript,
        "agent_state": call.agent_state or agent.initial_state(),
        "verification_result": (
            {
                "collected_data": result.collected_data,
                "field_evidence": result.field_evidence,
                "confidence": result.confidence,
                "outcome": result.outcome,
                "successful": bool(result.successful),
            }
            if result
            else None
        ),
        "expected_facts": facts,
        "ended_by_agent": ended_by_agent,
    }
