"""SonaWave narration API: turns a meditation script into spoken audio via ElevenLabs."""

import os
import re
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

ELEVEN_TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
DEFAULT_MODEL_ID = "eleven_multilingual_v2"
# Fallback voice if DEFAULT_VOICE_ID is not set. Pick your own voice in the ElevenLabs dashboard.
FALLBACK_VOICE_ID = "21m00Tcm4TlvDq8ikWAM"
MAX_CHARS_PER_REQUEST = 2500
MAX_TOTAL_CHARS = 20000

app = FastAPI(title="SonaWave Narration API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class NarrateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TOTAL_CHARS)
    voice_id: Optional[str] = None
    model_id: str = DEFAULT_MODEL_ID
    # Calm, steady delivery suits meditation: higher stability, slightly slower pace.
    stability: float = Field(0.7, ge=0, le=1)
    similarity_boost: float = Field(0.75, ge=0, le=1)
    speed: float = Field(0.9, ge=0.7, le=1.2)


class UpstreamError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail


def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    """Protects the endpoint when SONAWAVE_API_KEY is set (it spends ElevenLabs credits)."""
    expected = os.getenv("SONAWAVE_API_KEY")
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


def _split_long(paragraph: str, limit: int) -> list[str]:
    if len(paragraph) <= limit:
        return [paragraph]
    pieces, current = [], ""
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
        while len(sentence) > limit:  # a single oversized sentence: hard split
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:limit])
            sentence = sentence[limit:]
        if current and len(current) + len(sentence) + 1 > limit:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def chunk_text(text: str, limit: int = MAX_CHARS_PER_REQUEST) -> list[str]:
    """Split a script on paragraph boundaries into chunks under the per-request limit."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, current = [], ""
    for paragraph in paragraphs:
        for piece in _split_long(paragraph, limit):
            if current and len(current) + len(piece) + 2 > limit:
                chunks.append(current)
                current = piece
            else:
                current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


async def synthesize_chunk(
    client: httpx.AsyncClient,
    text: str,
    voice_id: str,
    model_id: str,
    api_key: str,
    stability: float,
    similarity_boost: float,
    speed: float,
) -> bytes:
    response = await client.post(
        ELEVEN_TTS_URL.format(voice_id=voice_id),
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": api_key, "Accept": "audio/mpeg"},
        json={
            "text": text,
            "model_id": model_id,
            "voice_settings": {
                "stability": stability,
                "similarity_boost": similarity_boost,
                "speed": speed,
            },
        },
    )
    if response.status_code != 200:
        raise UpstreamError(response.status_code, response.text[:300])
    return response.content


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/narrate", dependencies=[Depends(require_api_key)])
async def narrate(req: NarrateRequest) -> Response:
    """Return MP3 narration for a script. Use <break time="2.0s" /> in the text for pauses."""
    api_key = os.getenv("ELEVENLABS_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Server is missing ELEVENLABS_API_KEY")

    voice_id = req.voice_id or os.getenv("DEFAULT_VOICE_ID", FALLBACK_VOICE_ID)
    chunks = chunk_text(req.text)
    if not chunks:
        raise HTTPException(status_code=422, detail="Text contains no speakable content")

    audio_parts: list[bytes] = []
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            # Sequential on purpose: keeps the audio in script order.
            for chunk in chunks:
                audio_parts.append(
                    await synthesize_chunk(
                        client, chunk, voice_id, req.model_id, api_key,
                        req.stability, req.similarity_boost, req.speed,
                    )
                )
    except UpstreamError as err:
        raise HTTPException(status_code=502, detail=f"ElevenLabs error {err.status_code}: {err.detail}")
    except httpx.HTTPError as err:
        raise HTTPException(status_code=504, detail=f"Could not reach ElevenLabs: {err.__class__.__name__}")

    return Response(
        content=b"".join(audio_parts),
        media_type="audio/mpeg",
        headers={"X-Chunks": str(len(chunks))},
    )
