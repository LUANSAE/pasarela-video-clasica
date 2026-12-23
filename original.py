"""Funciones de Pasarela Video recuperadas del chat de Codex del 15 de junio de 2026."""


from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta
from difflib import SequenceMatcher
from pathlib import Path
from unicodedata import normalize as unicode_normalize


APP_TITLE = "Pasarela Video"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_FORMATS = {
    "Horizontal 16:9 (1920x1080)": (1920, 1080),
    "Vertical 9:16 (1080x1920)": (1080, 1920),
    "Cuadrado 1:1 (1080x1080)": (1080, 1080),
}


@dataclass
class Scene:
    image_name: str
    image_path: Path | None
    start: float
    end: float
    text: str = ""

    @property
    def duration(self) -> float:
        return self.end - self.start


def parse_time(value: object) -> float:
    text = str(value).strip()
    if not text:
        raise ValueError("Hay un tiempo vacío.")
    if ":" not in text:
        return float(text.replace(",", "."))

    parts = text.split(":")
    if len(parts) == 2:
        minutes, seconds = parts
        return float(minutes) * 60 + float(seconds.replace(",", "."))
    if len(parts) == 3:
        hours, minutes, seconds = parts
        return (
            float(hours) * 3600
            + float(minutes) * 60
            + float(seconds.replace(",", "."))
        )
    raise ValueError(f"Tiempo no reconocido: {text}")


def format_time(seconds: float) -> str:
    minutes = int(seconds // 60)
    remainder = seconds - minutes * 60
    return f"{minutes:02d}:{remainder:05.2f}"


def format_srt_time(seconds: float) -> str:
    seconds = max(0, float(seconds))
    whole = int(seconds)
    milliseconds = int(round((seconds - whole) * 1000))
    if milliseconds == 1000:
        whole += 1
        milliseconds = 0
    td = timedelta(seconds=whole)
    hours, remainder = divmod(int(td.total_seconds()), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{milliseconds:03d}"


def normalize_phrase(text: str) -> str:
    text = unicode_normalize("NFKD", text)
    text = "".join(ch for ch in text if not ord(ch) > 127 or ch.isalnum())
    text = text.lower()
    text = re.sub(r"[_\-]+", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def phrase_from_image_name(path: Path) -> str:
    name = path.stem
    name = re.sub(r"^\s*\d+\s*[-_. ]+\s*", "", name)
    name = re.sub(r"^\s*\[[^\]]+\]\s*", "", name)
    return normalize_phrase(name)


def display_phrase_from_image_name(path: Path) -> str:
    name = path.stem
    name = re.sub(r"^\s*\d+\s*[-_. ]+\s*", "", name)
    name = re.sub(r"^\s*\[[^\]]+\]\s*", "", name)
    return name.strip()


def explicit_time_from_image_name(path: Path) -> tuple[float, float] | None:
    match = re.match(r"^\s*\[([^\]-]+)\s*-\s*([^\]]+)\]", path.stem)
    if not match:
        return None
    start = parse_time(match.group(1).strip().replace(",", "."))
    end = parse_time(match.group(2).strip().replace(",", "."))
    if end <= start:
        return None
    return start, end


def _split_words_by_image_guides(
    words,
    guides: list[tuple[list[str], str]],
    block_duration: float,
    fix_stretched_first: bool = True,
) -> list[tuple[float, float, str]]:
    normalized_words = [
        normalize_phrase(str(getattr(word, "word", "")).strip())
        for word in words
    ]
    blocks: list[tuple[float, float, str]] = []
    cursor = 0

    def make_block(start_index: int, end_index: int, text: str | None = None) -> None:
        selected = words[start_index:end_index]
        if not selected:
            return
        start = float(getattr(selected[0], "start", 0) or 0)
        end = float(getattr(selected[-1], "end", start) or start)
        if fix_stretched_first and text and len(selected) > 1:
            first_duration = selected[0].end - start
            second_start = selected[1].start
            if first_duration > 0.75 and start < second_start < end - 0.08:
                start = min(end - 0.05, second_start + 0.03)
        actual_text = text or " ".join(
            str(getattr(word, "word", "")).strip() for word in selected
        ).strip()
        if actual_text and end > start:
            blocks.append((start, end, actual_text))

    def flush_unmatched(start_index: int, end_index: int) -> None:
        chunk_start = start_index
        while chunk_start < end_index:
            chunk_end = chunk_start + 1
            start = float(getattr(words[chunk_start], "start", 0) or 0)
            while chunk_end < end_index:
                end = float(getattr(words[chunk_end], "end", start) or start)
                gap = words[chunk_end].start - words[chunk_end - 1].end
                tentative_text = " ".join(
                    str(getattr(word, "word", "")).strip()
                    for word in words[chunk_start : chunk_end + 1]
                )
                if end - start > block_duration or len(tentative_text) > 54 or gap > 0.85:
                    break
                chunk_end += 1
            make_block(chunk_start, chunk_end)
            chunk_start = chunk_end

    def best_span(guide_words):
        """Puntúa el texto dentro de un tramo cercano, como en la revisión histórica."""
        guide = " ".join(guide_words)
        guide_tokens = set(guide_words)
        length = len(guide_words)
        best = (0.0, cursor, cursor)
        search_end = min(len(words), cursor + max(18, length * 5))
        for first in range(cursor, search_end):
            for last in range(first + max(1, length - 2), min(len(words), first + length + 2) + 1):
                spoken = normalized_words[first:last]
                overlap = len(guide_tokens.intersection(spoken)) / len(guide_tokens)
                similarity = SequenceMatcher(None, guide, " ".join(spoken), autojunk=False).ratio()
                score = similarity * 0.72 + overlap * 0.28
                if spoken[0] != guide_words[0]:
                    score -= 0.04
                if any(words[i].start - words[i - 1].end > 1.4 for i in range(first + 1, last)):
                    score -= 0.12
                if score > best[0]:
                    best = (score, first, last)
                if score >= 1:
                    return best
        return best

    for guide_words, guide_text in guides:
        if not guide_words:
            continue
        score, found_at, end_at = best_span(guide_words)
        minimum = 1.0 if len(guide_words) == 1 else 0.73
        if score < minimum:
            continue
        if found_at > cursor:
            flush_unmatched(cursor, found_at)
        make_block(found_at, end_at, guide_text)
        cursor = end_at

    if cursor < len(words):
        flush_unmatched(cursor, len(words))
    return blocks
