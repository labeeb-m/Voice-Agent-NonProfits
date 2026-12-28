"""Speech-to-text and text-to-speech for browser voice calls.

The agent logic does not change. The frontend turns microphone audio into text
with /api/voice/transcribe, sends that text to the same /api/calls/{id}/messages
endpoint used by typed messages, and plays the agent reply with /api/voice/speak.
"""
import asyncio

import edge_tts
from google.genai import types

from app.services import llm

TRANSCRIBE_MODEL_ID = "gemini-2.5-flash"
TTS_VOICE = "en-US-AriaNeural"
MAX_SPEECH_CHARS = 4000


class SpeechError(Exception):
    """Speech-to-text or text-to-speech failed."""


async def _synthesize_async(text: str) -> bytes:
    communicate = edge_tts.Communicate(text, TTS_VOICE)
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            chunks.append(chunk["data"])
    return b"".join(chunks)


def transcribe_audio(audio: bytes, mime_type: str) -> str:
    """Turn recorded contact speech into text. Returns an empty string on silence."""
    if not audio:
        raise SpeechError("The audio file is empty.")
    try:
        response = llm.get_client().models.generate_content(
            model=TRANSCRIBE_MODEL_ID,
            contents=[
                types.Part.from_bytes(data=audio, mime_type=mime_type),
                types.Part.from_text(
                    text=(
                        "Transcribe the speech in this audio file word for word. "
                        "Return only the transcribed words, with no notes. "
                        "If there is no speech, return an empty string."
                    )
                ),
            ],
            config=types.GenerateContentConfig(
                temperature=0,
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
    except RuntimeError as exc:
        raise SpeechError(str(exc)) from exc
    except Exception as exc:
        raise SpeechError("Could not transcribe the audio.") from exc
    return (response.text or "").strip()


def synthesize_speech(text: str) -> bytes:
    """Turn an agent reply into MP3 audio."""
    text = text.strip()
    if not text:
        raise SpeechError("The text to speak is empty.")
    if len(text) > MAX_SPEECH_CHARS:
        text = text[:MAX_SPEECH_CHARS]
    try:
        audio = asyncio.run(_synthesize_async(text))
    except Exception as exc:
        raise SpeechError("Could not make the agent audio.") from exc
    if not audio:
        raise SpeechError("The speech service returned no audio.")
    return audio
