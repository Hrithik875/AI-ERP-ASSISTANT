"""
AI ERP Assistant — TTS API Route
==================================
POST /api/tts   — Accept JSON {"text": "..."}, return WAV audio bytes.

This endpoint is called by the frontend speech-icon button on each
assistant chat message, and auto-played for voice-originated queries.
"""

import logging

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from services.tts_service import synthesize_tts

logger = logging.getLogger("erp-assistant")
router = APIRouter(tags=["tts"])


@router.post("/api/tts")
async def tts_endpoint(payload: dict):
    """
    Convert text to WAV speech using Piper TTS.

    Request body: { "text": "<string to speak>" }
    Response:     audio/wav binary data
    """
    text = payload.get("text", "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text field is required and must not be empty")

    try:
        wav_bytes = synthesize_tts(text)
        return Response(
            content=wav_bytes,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "inline; filename=speech.wav",
                "Cache-Control": "no-store",
            },
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        logger.error(f"TTS endpoint error: {e}")
        raise HTTPException(status_code=500, detail=f"TTS synthesis failed: {str(e)}")
