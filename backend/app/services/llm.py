from google import genai
from google.genai import types

from app.core.config import GEMINI_API_KEY

MODEL_ID = "gemini-2.5-flash"

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if not GEMINI_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set")
    if _client is None:
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


def call_chat_model(
    messages: list[dict],
    max_tokens: int = 512,
    temperature: float = 0.7,
) -> str:
    """Send a chat history to Gemini and return the reply text.

    Each message has a role ("system", "user", or "assistant") and content.
    """
    system_instruction = ""
    chat_history = []
    for m in messages:
        if m["role"] == "system":
            system_instruction += m["content"]
        else:
            role = "model" if m["role"] == "assistant" else "user"
            chat_history.append({"role": role, "parts": [{"text": m["content"]}]})

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        max_output_tokens=max_tokens,
        temperature=temperature,
    )
    response = _get_client().models.generate_content(
        model=MODEL_ID,
        contents=chat_history,
        config=config,
    )
    return response.text or ""
