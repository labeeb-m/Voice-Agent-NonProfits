import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from app.core.config import GEMINI_API_KEY

MODEL_ID = "gemini-2.5-flash"

_client: genai.Client | None = None


@dataclass
class ToolCall:
    """A tool call requested by the language model."""

    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass
class ModelResponse:
    """One model output: text, tool calls, and the raw content to send back."""

    text: str
    tool_calls: list[ToolCall]
    content: types.Content | None


def _get_client() -> genai.Client:
    global _client
    if not GEMINI_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set")
    if _client is None:
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


def _generate(
    contents: list[types.Content],
    config: types.GenerateContentConfig,
) -> types.GenerateContentResponse:
    for attempt in range(2):
        try:
            return _get_client().models.generate_content(
                model=MODEL_ID,
                contents=contents,
                config=config,
            )
        except genai_errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in (429, 503) and attempt == 0:
                time.sleep(1.5)
                continue
            raise
    raise RuntimeError("The language model request failed.")


def _parse_response(response: types.GenerateContentResponse) -> ModelResponse:
    candidates = response.candidates or []
    content = candidates[0].content if candidates else None
    if content is None:
        text = response.text
        return ModelResponse(text=(text or "").strip(), tool_calls=[], content=None)

    texts: list[str] = []
    tool_calls: list[ToolCall] = []
    for part in content.parts or []:
        if part.function_call:
            call = part.function_call
            tool_calls.append(
                ToolCall(name=call.name or "", args=dict(call.args or {}))
            )
        elif part.text and not part.thought:
            texts.append(part.text)
    return ModelResponse(
        text="".join(texts).strip(),
        tool_calls=tool_calls,
        content=content,
    )


def _json_safe(value: Any) -> dict[str, Any]:
    """Tool results must be JSON objects for Gemini function responses."""
    if not isinstance(value, dict):
        value = {"result": value}
    return json.loads(json.dumps(value, default=str))


def run_tool_turn(
    system_instruction: str,
    history: list[dict[str, str]],
    tool_declarations: list[dict[str, Any]],
    execute_tool: Callable[[ToolCall], dict[str, Any]],
    *,
    max_rounds: int = 6,
    max_tokens: int = 700,
    temperature: float = 0.3,
) -> str:
    """Run one agent turn with backend-defined tools.

    The model decides what to say and which tools to call. This function runs
    each requested tool with execute_tool, sends the results back to the model,
    and repeats until the model returns a text reply. Tool validation and
    database access happen in execute_tool, not in the model.
    """
    contents: list[types.Content] = []
    for line in history:
        role = "model" if line.get("role") == "assistant" else "user"
        contents.append(
            types.Content(
                role=role,
                parts=[types.Part.from_text(text=str(line.get("content", "")))],
            )
        )

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        max_output_tokens=max_tokens,
        temperature=temperature,
        tools=[types.Tool(function_declarations=tool_declarations)],
        thinking_config=types.ThinkingConfig(thinking_budget=0),
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    for _ in range(max_rounds):
        response = _generate(contents, config)
        parsed = _parse_response(response)
        if not parsed.tool_calls:
            if not parsed.text:
                raise RuntimeError("The language model returned an empty reply.")
            return parsed.text

        if parsed.content is not None:
            contents.append(parsed.content)

        response_parts: list[types.Part] = []
        for tool_call in parsed.tool_calls:
            result = execute_tool(tool_call)
            response_parts.append(
                types.Part.from_function_response(
                    name=tool_call.name,
                    response=_json_safe(result),
                )
            )
        contents.append(types.Content(role="user", parts=response_parts))

    raise RuntimeError("The language model used too many tool calls.")
