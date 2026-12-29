"""Structured call results for the admin results view.

Reads the saved call, verification result, and stored profile. It never changes
the stored non-profit profile. Each field shows the value on file, the value
heard on the call, the status, and the quote from the call that backs it.
"""
from typing import Any

from sqlalchemy.orm import Session

from app.models import Call, Nonprofit, VerificationResult
from app.services import agent, llm

FIELD_LABELS: dict[str, str] = {
    "operational_status": "Operational status",
    "location": "Location",
    "needs": "Needs",
    "storage_capacity": "Storage capacity",
    "receiving_hours": "Receiving hours",
}

OUTCOME_LABELS: dict[str, str] = {
    "completed": "Conversation completed",
    "wrong_person": "Wrong person",
    "callback_requested": "Callback requested",
    "voicemail": "Voicemail",
    "refused": "Refused",
    "failed": "Call failed",
}

UNCONFIRMED = "unconfirmed"


def _format_needs_on_file(needs: Any) -> str:
    items: list[str] = []
    for item in needs or []:
        if isinstance(item, dict):
            need_type = str(item.get("type") or "").strip()
            description = str(item.get("description") or "").strip()
            if need_type and description:
                items.append(f"{need_type}: {description}")
            elif need_type or description:
                items.append(need_type or description)
        elif item:
            items.append(str(item).strip())
    return "; ".join(item for item in items if item)


def _format_needs_heard(value: Any) -> str | None:
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
        return "; ".join(items) or None
    if value is None:
        return None
    return str(value).strip() or None


def _format_on_file(field: str, nonprofit: Nonprofit) -> str | None:
    value = getattr(nonprofit, field, None)
    if field == "operational_status":
        if value is None:
            return None
        return "Operating" if value else "Not operating"
    if field == "needs":
        return _format_needs_on_file(value) or None
    if value is None:
        return None
    return str(value).strip() or None


def _format_heard(field: str, status: str, collected: dict[str, Any]) -> str:
    if status == "unknown":
        return "Unknown"
    if status != "confirmed":
        return "Not confirmed"
    value = collected.get(field)
    if field == "operational_status":
        if isinstance(value, bool):
            return "Operating" if value else "Not operating"
        return str(value) if value is not None else "Not recorded"
    if field == "needs":
        return _format_needs_heard(value) or "Not recorded"
    if value in (None, ""):
        return "Not recorded"
    return str(value).strip()


def _norm(value: Any) -> str:
    text = str(value or "").lower()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in text).split())


def build_call_result(
    call: Call,
    nonprofit: Nonprofit,
    result: VerificationResult | None,
) -> dict[str, Any]:
    """Return the full structured result for one call."""
    state = call.agent_state or agent.initial_state()
    field_status = state.get("field_status", {})
    collected = state.get("collected_data", {})
    state_evidence = state.get("evidence") or {}
    result_evidence = (result.field_evidence or {}) if result else {}
    transcript = list(call.transcript or [])

    counts = {"confirmed": 0, "changed": 0, "unknown": 0, "unconfirmed": 0}
    fields: list[dict[str, Any]] = []
    for field in agent.VERIFICATION_FIELDS:
        status = field_status.get(field, UNCONFIRMED)
        if status not in ("confirmed", "unknown"):
            status = UNCONFIRMED
        on_file = _format_on_file(field, nonprofit)
        heard = _format_heard(field, status, collected)
        changed = status == "confirmed" and _norm(heard) != _norm(on_file)
        if status == "confirmed":
            display_status = "Changed" if changed else "Confirmed"
        elif status == "unknown":
            display_status = "Unknown"
        else:
            display_status = "Not confirmed"
        count_key = {
            "Confirmed": "confirmed",
            "Changed": "changed",
            "Unknown": "unknown",
            "Not confirmed": "unconfirmed",
        }[display_status]
        counts[count_key] += 1

        entry = result_evidence.get(field)
        quote = entry.get("quote") if isinstance(entry, dict) else None
        if not quote:
            quote = state_evidence.get(field)
        if not quote and status != UNCONFIRMED:
            quote = agent.find_quote_from_transcript(
                field, status, collected.get(field), transcript
            )

        fields.append(
            {
                "field": field,
                "label": FIELD_LABELS.get(field, field),
                "status": status,
                "display_status": display_status,
                "on_file": on_file,
                "heard": heard,
                "changed": changed,
                "quote": quote,
            }
        )

    stored = (
        result.collected_data
        if result and isinstance(result.collected_data, dict)
        else {}
    )
    findings = state.get("high_impact_findings") or stored.get(
        "high_impact_findings"
    ) or []
    requires_review = any(
        isinstance(item, dict) and item.get("requires_human_review")
        for item in findings
    )
    terminal_reason = state.get("terminal_reason") or stored.get("terminal_reason")
    if terminal_reason == "permanently_closed":
        requires_review = True
    summaries = [
        str(item.get("summary")).strip()
        for item in findings
        if isinstance(item, dict) and item.get("summary")
    ]
    review_note = " ".join(summaries) or None
    if requires_review:
        review_note = (
            f"{review_note} The stored non-profit profile has not been modified."
            if review_note
            else "This call has a finding that needs a person to review it. "
            "The stored non-profit profile has not been modified."
        )

    outcome = (
        call.outcome.value
        if call.outcome
        else (result.outcome if result else None)
    )
    status_value = call.status.value if call.status else "unknown"
    outcome_label = OUTCOME_LABELS.get(
        outcome or "", "In progress" if status_value == "in_progress" else "No outcome"
    )
    successful = (
        bool(result.successful)
        if result
        else agent.is_successful(state, call.outcome)
    )
    return {
        "call_id": call.id,
        "nonprofit_id": call.nonprofit_id,
        "nonprofit_name": nonprofit.name,
        "status": status_value,
        "outcome": outcome,
        "outcome_label": outcome_label,
        "successful": successful,
        "started_at": call.started_at,
        "ended_at": call.ended_at,
        "requires_human_review": requires_review,
        "review_note": review_note,
        "profile_modified": False,
        "fields": fields,
        "counts": counts,
        "cost": llm.cost_summary(call.token_usage),
        "transcript": transcript,
    }


def list_call_summaries(db: Session, limit: int = 20) -> list[dict[str, Any]]:
    """Return recent calls with a compact result summary, newest first."""
    calls = (
        db.query(Call)
        .order_by(Call.started_at.desc().nullslast(), Call.id.desc())
        .limit(limit)
        .all()
    )
    summaries: list[dict[str, Any]] = []
    for call in calls:
        if call.nonprofit is None:
            continue
        detail = build_call_result(call, call.nonprofit, call.verification_result)
        summaries.append(
            {
                "call_id": call.id,
                "nonprofit_id": call.nonprofit_id,
                "nonprofit_name": call.nonprofit.name,
                "status": detail["status"],
                "outcome": detail["outcome"],
                "outcome_label": detail["outcome_label"],
                "successful": detail["successful"],
                "started_at": call.started_at,
                "ended_at": call.ended_at,
                "requires_human_review": detail["requires_human_review"],
                "counts": detail["counts"],
                "cost": detail["cost"],
            }
        )
    return summaries
