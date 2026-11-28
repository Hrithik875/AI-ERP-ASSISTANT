"""
AI ERP Assistant — TTS Service
================================
Provides synthesize_tts(text) -> bytes  (WAV audio bytes)
using the local Piper TTS provider.

Also exposes clean_for_speech(text) which converts Markdown
(tables, bold, bullets, headings, code) into natural spoken prose
so the voice output sounds human-friendly.
"""

import io
import logging
import re
import wave

logger = logging.getLogger("erp-assistant")


# ── Markdown → spoken text cleaner ──────────────────────────────────────────

def clean_for_speech(text: str) -> str:
    """
    Convert Markdown-formatted text to plain spoken prose suitable for TTS.

    Transformations (in order):
    1. Markdown tables  → "Column1, Column2, Column3."  (one sentence per row)
    2. Heading lines    → plain text (strip # / ## / ###)
    3. Bold/italic      → unwrapped
    4. Inline code      → unwrapped
    5. Bullet lists     → comma-separated items in a natural sentence
    6. Horizontal rules → removed
    7. Emoji shortcuts  → English words  (✅ → Yes, ❌ → No, etc.)
    8. Duplicate spaces / newlines → normalised
    """
    if not text:
        return ""

    lines = text.split("\n")
    output_parts: list[str] = []
    in_table = False
    table_header: list[str] = []
    table_rows: list[list[str]] = []
    bullet_buffer: list[str] = []

    def flush_bullets():
        nonlocal bullet_buffer
        if not bullet_buffer:
            return
        sentence = ", ".join(bullet_buffer) + "."
        output_parts.append(sentence)
        bullet_buffer = []

    def flush_table():
        nonlocal table_header, table_rows, in_table
        if not table_rows:
            table_header = []
            table_rows = []
            in_table = False
            return
        for row in table_rows:
            if table_header:
                pairs = [f"{h}: {v}" for h, v in zip(table_header, row) if h and v]
                output_parts.append(", ".join(pairs) + ".")
            else:
                output_parts.append(", ".join(r for r in row if r) + ".")
        table_header = []
        table_rows = []
        in_table = False

    def parse_table_row(line: str) -> list[str]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        return cells

    def is_separator_row(cells: list[str]) -> bool:
        return all(re.fullmatch(r"[-: ]+", c) for c in cells if c)

    for line in lines:
        stripped = line.strip()

        # ── Table detection ───────────────────────────────────────────────────
        if stripped.startswith("|") and stripped.endswith("|"):
            flush_bullets()
            cells = parse_table_row(stripped)
            if is_separator_row(cells):
                # This is the separator row between header and data
                in_table = True
                continue
            if not in_table and not table_header:
                # First row is the header
                table_header = [_strip_md(c) for c in cells]
                in_table = True
            else:
                table_rows.append([_strip_md(c) for c in cells])
            continue
        elif in_table:
            flush_table()

        # ── Horizontal rules ─────────────────────────────────────────────────
        if re.fullmatch(r"[-*_]{3,}", stripped):
            flush_bullets()
            continue

        # ── Headings (# / ## / ###) ──────────────────────────────────────────
        heading_m = re.match(r"^#{1,6}\s+(.*)", stripped)
        if heading_m:
            flush_bullets()
            output_parts.append(_strip_md(heading_m.group(1)) + ".")
            continue

        # ── Bullet / numbered list items ──────────────────────────────────────
        bullet_m = re.match(r"^[-*+]\s+(.*)", stripped)
        if bullet_m:
            bullet_buffer.append(_strip_md(bullet_m.group(1)))
            continue

        numbered_m = re.match(r"^\d+\.\s+(.*)", stripped)
        if numbered_m:
            bullet_buffer.append(_strip_md(numbered_m.group(1)))
            continue

        # ── Blank line → flush bullets ─────────────────────────────────────
        if not stripped:
            flush_bullets()
            output_parts.append("")
            continue

        # ── Regular prose line ─────────────────────────────────────────────
        flush_bullets()
        output_parts.append(_strip_md(stripped))

    # Flush any pending state
    flush_bullets()
    if in_table:
        flush_table()

    # Join and clean up
    result = "\n".join(output_parts)

    # Emoji → words
    result = _replace_emojis(result)

    # Collapse multiple blank lines
    result = re.sub(r"\n{3,}", "\n\n", result)

    # Collapse multiple spaces
    result = re.sub(r" {2,}", " ", result)

    return result.strip()


def _strip_md(text: str) -> str:
    """Remove inline Markdown from a single string fragment."""
    # Bold+italic
    text = re.sub(r"\*{3}(.+?)\*{3}", r"\1", text)
    # Bold
    text = re.sub(r"\*{2}(.+?)\*{2}", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    # Italic
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"_(.+?)_", r"\1", text)
    # Inline code
    text = re.sub(r"`+(.+?)`+", r"\1", text)
    # Markdown links  [text](url) → text
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Bare URLs → removed (too noisy to speak)
    text = re.sub(r"https?://\S+", "", text)
    return text.strip()


def _replace_emojis(text: str) -> str:
    replacements = {
        "✅": "Yes",
        "❌": "No",
        "⚠️": "Warning",
        "🔴": "",
        "🟢": "",
        "🔵": "",
        "📊": "",
        "📈": "",
        "📉": "",
        "🎓": "",
        "👤": "",
        "📋": "",
        "🏫": "",
        "📚": "",
        "⭐": "",
        "✔": "Yes",
        "✗": "No",
        "→": "",
        "←": "",
        "↑": "",
        "↓": "",
    }
    for emoji, word in replacements.items():
        text = text.replace(emoji, f" {word} " if word else " ")
    return text


# ── Core synthesis function ───────────────────────────────────────────────────

def synthesize_tts(text: str) -> bytes:
    """
    Convert *text* (may contain Markdown) to WAV audio bytes using Piper TTS.

    Returns raw WAV bytes on success.
    Raises RuntimeError on failure.
    """
    clean_text = clean_for_speech(text)
    if not clean_text.strip():
        raise ValueError("TTS received empty text after cleaning")

    # Truncate to avoid very long synthesis times (Piper is synchronous)
    if len(clean_text) > 4000:
        clean_text = clean_text[:4000] + "."

    try:
        from providers.registry import get_tts_provider
        provider = get_tts_provider()

        # Use the existing provider infrastructure but capture WAV bytes
        # instead of writing to a file we then read back.
        # We'll call the internal voice object directly for efficiency.
        voice = provider.voice  # triggers lazy load + model download

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            voice.synthesize_wav(clean_text, wf)

        wav_bytes = buf.getvalue()
        if len(wav_bytes) < 44:  # WAV header is 44 bytes minimum
            raise ValueError("Piper produced an empty or truncated WAV")

        logger.info(
            f"synthesize_tts: {len(clean_text)} chars → {len(wav_bytes)} bytes WAV"
        )
        return wav_bytes

    except Exception as e:
        logger.error(f"synthesize_tts error: {e}")
        raise RuntimeError(f"TTS synthesis failed: {e}") from e
