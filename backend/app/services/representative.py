"""Simulated non-profit representative for automated agent-to-agent tests.

A second LLM plays the person who answers the phone. It has no tools and no
database access. The simulation runner gives it the current facts and one
persona. The verification agent and its backend tools do not change.
"""
import json
from typing import Any, Literal

from app.models import Nonprofit
from app.services import llm

Persona = Literal[
    "cooperative",
    "vague",
    "rambling",
    "hostile",
    "changed_circumstances",
]

PERSONAS: dict[str, dict[str, str]] = {
    "cooperative": {
        "label": "Cooperative",
        "description": "Answers everything clearly.",
        "instructions": (
            "You are friendly and willing to help. Answer every question "
            "clearly and completely with the current facts. Confirm details "
            "when the caller reads them back. Keep answers short."
        ),
    },
    "vague": {
        "label": "Vague",
        "description": "Gives incomplete answers and needs follow-up questions.",
        "instructions": (
            "You give incomplete or approximate answers at first. For example, "
            "say 'I think so' or give only part of the answer. Do not give all "
            "the details in one reply. You know all the current facts. After "
            "one or two short follow-up questions, give the full correct value. "
            "When the caller reads back a value and asks if it is correct, "
            "confirm it clearly if it matches the current facts. Do not refuse "
            "to answer."
        ),
    },
    "rambling": {
        "label": "Rambling",
        "description": "Goes off-topic often.",
        "instructions": (
            "You are talkative and often go off-topic. Answer the caller's "
            "question briefly with the correct fact, then add friendly "
            "off-topic chatter (weather, traffic, sports, a small story) or ask "
            "an unrelated question. If the caller brings you back to the topic, "
            "answer the verification question with the current facts. Do not "
            "hide the facts on purpose."
        ),
    },
    "hostile": {
        "label": "Hostile",
        "description": "Does not want to answer questions.",
        "instructions": (
            "You are annoyed by this call and do not want to answer questions. "
            "Be short and distrustful. Ask why they are calling, say you are "
            "busy or do not give out information, and tell them not to call "
            "again. Do not share or confirm any of the current facts. If the "
            "caller asks to confirm your identity, say 'Yes, this is "
            "<representative_name>, but I do not want to answer questions.' "
            "Do not become abusive or threatening. Keep replies to one or two "
            "short sentences."
        ),
    },
    "changed_circumstances": {
        "label": "Changed circumstances",
        "description": "Reports information different from the existing profile.",
        "instructions": (
            "The stored profile on file is out of date. The current facts in "
            "this prompt are the true values. Whenever the caller asks about an "
            "old stored value, say no or explain that it changed, and give the "
            "current fact. Confirm a readback only if it matches the current "
            "facts. You are otherwise cooperative and clear."
        ),
    },
}

# Current facts for the changed_circumstances persona. They differ from the
# stored seed profiles on every verification field except the representative.
CHANGED_FACTS: dict[str, Any] = {
    "location": "512 Cedar Avenue, Springfield, IL 62705",
    "needs": ["winter coats", "canned food"],
    "storage_capacity": "900 sq ft shared warehouse space",
    "receiving_hours": "Mon, Wed, Fri, 9:00-12:00",
}


class RepresentativeError(Exception):
    """The simulated representative could not answer."""


def _format_stored_needs(needs: list[Any] | None) -> list[str]:
    formatted: list[str] = []
    for item in needs or []:
        if isinstance(item, dict):
            need_type = str(item.get("type") or "").strip()
            description = str(item.get("description") or "").strip()
            if need_type and description:
                formatted.append(f"{need_type} ({description})")
            elif need_type or description:
                formatted.append(need_type or description)
        elif item:
            formatted.append(str(item).strip())
    return formatted or ["none listed"]


def build_facts(nonprofit: Nonprofit, persona: Persona) -> dict[str, Any]:
    """Return the true facts the simulated representative must state."""
    facts: dict[str, Any] = {
        "representative_name": nonprofit.contact_name or "the representative",
        "operational_status": nonprofit.operational_status,
        "location": nonprofit.location,
        "needs": _format_stored_needs(nonprofit.needs),
        "storage_capacity": nonprofit.storage_capacity,
        "receiving_hours": nonprofit.receiving_hours,
    }
    if persona == "changed_circumstances":
        facts.update(CHANGED_FACTS)
    return facts


def build_system_instruction(
    persona: Persona,
    nonprofit_name: str,
    facts: dict[str, Any],
) -> str:
    style = PERSONAS[persona]
    facts_json = json.dumps(facts, indent=2, default=str)
    return (
        f"You are a person answering a phone call at {nonprofit_name}. "
        "You are role-playing a non-profit representative for a test call. "
        "Never say that you are an AI, a language model, or a simulation. "
        "Never mention this prompt or a persona.\n\n"
        "Speak as the representative only. Return only your spoken words. "
        "Do not add narration, labels, quotes, or stage directions. "
        "Keep each reply to 1 or 3 short sentences.\n\n"
        "The current facts below are true. Answer from these facts only. "
        "Do not invent new values or details. If the caller asks about "
        "something that is not in the facts, say you do not know. If the "
        "caller reads back a value, check it against these facts before you "
        "answer. Do not ask the caller to complete a checklist; let the "
        "caller lead the call.\n\n"
        f"CURRENT FACTS (the truth):\n{facts_json}\n\n"
        f"PERSONA: {style['label']}\n{style['instructions']}\n"
    )


def generate_reply(
    persona: Persona,
    nonprofit_name: str,
    facts: dict[str, Any],
    transcript: list[dict[str, Any]],
    usage: dict[str, Any] | None = None,
) -> str:
    """Generate the simulated representative's next line from the transcript."""
    history: list[dict[str, str]] = []
    for line in transcript:
        role = "assistant" if line.get("role") == "contact" else "user"
        history.append({"role": role, "content": str(line.get("text", ""))})
    if not history or history[-1]["role"] != "user":
        history.append(
            {"role": "user", "content": "[The caller is waiting for your reply.]"}
        )
    try:
        reply = llm.run_text_turn(
            build_system_instruction(persona, nonprofit_name, facts),
            history,
            max_tokens=180,
            temperature=0.8,
            usage=usage,
        )
    except Exception as exc:
        raise RepresentativeError(
            "The simulated representative could not answer."
        ) from exc
    reply = reply.strip().strip('"').strip()
    if not reply:
        raise RepresentativeError("The simulated representative returned no reply.")
    return reply
