from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from app.services import speech

router = APIRouter(prefix="/api/voice", tags=["voice"])

MAX_AUDIO_BYTES = 15 * 1024 * 1024

# Audio types the transcription model accepts. Map aliases to one name.
AUDIO_TYPES = {
    "audio/wav": "audio/wav",
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/vnd.wave": "audio/wav",
    "audio/mpeg": "audio/mp3",
    "audio/mp3": "audio/mp3",
    "audio/ogg": "audio/ogg",
    "audio/flac": "audio/flac",
    "audio/aac": "audio/aac",
    "audio/aiff": "audio/aiff",
}


class TranscribeOut(BaseModel):
    text: str


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=speech.MAX_SPEECH_CHARS)

    @field_validator("text")
    @classmethod
    def _text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Text is empty")
        return value


def _speech_http_error(exc: speech.SpeechError) -> HTTPException:
    if "OPENROUTER_API_KEY" in str(exc):
        return HTTPException(
            status_code=503,
            detail="Speech recognition is not configured. Set OPENROUTER_API_KEY.",
        )
    return HTTPException(status_code=502, detail=str(exc))


@router.post("/transcribe", response_model=TranscribeOut)
async def transcribe(file: UploadFile = File(...)):
    """Turn one recorded contact audio clip into text."""
    audio = await file.read(MAX_AUDIO_BYTES + 1)
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="The audio file is too large.")
    if not audio:
        raise HTTPException(status_code=422, detail="The audio file is empty.")

    content_type = (file.content_type or "audio/wav").split(";")[0].strip().lower()
    mime_type = AUDIO_TYPES.get(content_type)
    if mime_type is None:
        raise HTTPException(
            status_code=415,
            detail="Unsupported audio type. Use WAV, MP3, OGG, FLAC, AAC, or AIFF.",
        )

    try:
        text = await run_in_threadpool(speech.transcribe_audio, audio, mime_type)
    except speech.SpeechError as exc:
        raise _speech_http_error(exc)
    return TranscribeOut(text=text)


@router.post("/speak")
def speak(payload: SpeakIn):
    """Turn an agent reply into MP3 audio for the browser speaker."""
    try:
        audio = speech.synthesize_speech(payload.text)
    except speech.SpeechError as exc:
        raise _speech_http_error(exc)
    return Response(content=audio, media_type="audio/mpeg")
