"""Transcripción local y composición de una secuencia de imágenes."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from PIL import Image, ImageOps

from original import (
    IMAGE_EXTENSIONS, Scene, _split_words_by_image_guides, format_srt_time,
    normalize_phrase, parse_time,
)

ROOT = Path(__file__).resolve().parent
MOTOR = Path(os.environ.get("PASARELA_MOTOR", ROOT / "motor")).resolve()
FFMPEG = MOTOR / "ffmpeg" / "ffmpeg.exe"
WHISPER = MOTOR / "whisper" / "whisper-cli.exe"
MODEL = MOTOR / "models" / "ggml-base-q5_1.bin"
AUDIO_EXTENSIONS = {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav", ".wma"}
FPS = 30
NUMBER = re.compile(r"^\s*(\d+(?:[.,]\d+)?)(?=\s|[-_]|$)")
TIMED_NAME = re.compile(r"^\s*\[([^\]]+?)\s*-\s*([^\]]+?)\]\s*")


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def media_label(path):
    stem = TIMED_NAME.sub("", path.stem)
    number = NUMBER.match(stem)
    return stem[number.end():].strip(" -_") if number else stem.strip()


def media_order(path):
    number = NUMBER.match(TIMED_NAME.sub("", path.stem))
    order = float(number[1].replace(",", ".")) if number else math.inf
    return order, path.name.casefold()


def images_in(folder):
    return sorted(
        (path for path in folder.iterdir() if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS),
        key=media_order,
    )


def subtitles(text):
    cues = []
    for block in re.split(r"\n[ \t]*\n", text.lstrip("\ufeff").replace("\r", "").strip()):
        lines = block.splitlines()
        for index, line in enumerate(lines[:2]):
            if "-->" not in line:
                continue
            first, last = line.split("-->", 1)
            start, end = parse_time(first), parse_time(last.split()[0])
            content = "\n".join(lines[index + 1:]).strip()
            if content and math.isfinite(start) and math.isfinite(end) and 0 <= start < end:
                cues.append(Cue(start, end, content))
            break
    return sorted(cues, key=lambda cue: cue.start)


def read_srt(path):
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        content = raw.decode("utf-16")
    else:
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("cp1252")
    cues = subtitles(content)
    if not cues:
        raise ValueError("El archivo SRT no contiene subtítulos válidos.")
    return cues


def read_timing(path):
    if path.suffix.lower() == ".srt":
        return read_srt(path), []
    content = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        rows = json.loads(content)
        if isinstance(rows, dict):
            rows = rows.get("escenas", rows.get("clips", rows.get("tiempos")))
    else:
        delimiter = ";" if ";" in content.partition("\n")[0] else ","
        rows = list(csv.DictReader(io.StringIO(content), delimiter=delimiter))
    if not isinstance(rows, list) or not rows:
        raise ValueError("El archivo de tiempos no contiene una lista de escenas.")
    cues, intervals = [], []
    for row_number, row in enumerate(rows, 1):
        try:
            start = parse_time(row.get("inicio", row.get("start", "")))
            end = parse_time(row.get("fin", row.get("end", "")))
            if not math.isfinite(start) or not math.isfinite(end) or not 0 <= start < end:
                raise ValueError("intervalo inválido")
            label = str(row.get("imagen", row.get("archivo", row.get("image", ""))) or "").strip()
            text = str(row.get("texto", row.get("text", "")) or "").strip()
        except (ValueError, AttributeError) as error:
            raise ValueError(f"Revisa la escena {row_number} del archivo de tiempos.") from error
        intervals.append((start, end, label))
        if text:
            cues.append(Cue(start, end, text))
    return sorted(cues, key=lambda cue: cue.start), sorted(intervals)


def write_srt(path, cues):
    path.write_text("\n".join(
        f"{i}\n{format_srt_time(cue.start)} --> {format_srt_time(cue.end)}\n{cue.text}\n"
        for i, cue in enumerate(cues, 1)
    ), encoding="utf-8")


def build_scenes(images, cues, duration, use_names=True, manual=()):
    if not images:
        raise ValueError("Selecciona una carpeta con imágenes.")
    if duration <= 0:
        raise ValueError("La canción no contiene audio.")
    if manual:
        by_name = {image.name.casefold(): image for image in images}
        by_name.update({image.stem.casefold(): image for image in images})
        scenes = [make_scene(None, 0, duration)]
        for start, end, label in manual:
            if start >= duration:
                break
            image = by_name.get(Path(label).name.casefold()) if label else None
            if label and image is None:
                raise ValueError(f"No se encontró la imagen de la secuencia: {label}")
            scenes = overlay(scenes, image, start, min(end, duration))
        return scenes
    if not use_names or not cues:
        return distribute(images, 0, duration)

    labels = defaultdict(list)
    instrumentals = []
    explicit = []
    for index, image in enumerate(images):
        timed = TIMED_NAME.match(image.stem)
        if timed:
            start, end = (parse_time(value) for value in timed.groups())
            if not 0 <= start < end:
                raise ValueError(f"Revisa los tiempos del nombre {image.name}.")
            explicit.append((start, min(end, duration), image))
            continue
        label = normalize_phrase(media_label(image))
        if label:
            labels[label].append((index, image))
        elif NUMBER.match(image.stem):
            instrumentals.append((index, image))

    anchors = []
    used = defaultdict(int)
    for cue in visual_cues(cues, labels):
        if cue.start >= duration:
            break
        label = normalize_phrase(cue.text)
        candidates = labels.get(label)
        if candidates:
            index, image = candidates[min(used[label], len(candidates) - 1)]
            used[label] += 1
            anchors.append((cue, index, image))

    scenes = []
    if not anchors:
        usable = [image for image in images if not TIMED_NAME.match(image.stem)]
        if explicit and not usable:
            scenes = [make_scene(None, 0, duration)]
        else:
            scenes = distribute(usable or images, 0, duration)
    else:
        cursor, prior_index = 0.0, -1
        for position, (cue, index, image) in enumerate(anchors):
            following = anchors[position + 1][0].start if position + 1 < len(anchors) else duration
            limit = min(cue.end, following, duration)
            if limit <= cue.start:
                continue
            add_gap(scenes, instrumentals, prior_index, index, cursor, cue.start)
            scenes.append(make_scene(image, cue.start, limit, cue.text))
            cursor, prior_index = limit, index
        add_gap(scenes, instrumentals, prior_index, math.inf, cursor, duration)

    for start, end, image in explicit:
        if start < end:
            scenes = overlay(scenes, image, start, end)
    return scenes


def visual_cues(cues, labels):
    exact = [cue for cue in cues if normalize_phrase(cue.text) in labels]
    if len(exact) == len(cues) or not labels:
        return exact
    ordered = sorted((index, image) for items in labels.values() for index, image in items)
    guides = [(normalize_phrase(media_label(image)).split(), media_label(image)) for _, image in ordered]
    estimated_words = [SimpleNamespace(start=start, end=end, word=word)
                       for start, end, word in estimated_caption_words(cues)]
    recovered = _split_words_by_image_guides(estimated_words, guides, 4.0, fix_stretched_first=False)
    additional = [
        Cue(start, end, text) for start, end, text in recovered
        if normalize_phrase(text) in labels and not any(cue.start < end and start < cue.end for cue in exact)
    ]
    return sorted([*exact, *additional], key=lambda cue: cue.start)


def make_scene(image, start, end, text=""):
    return Scene(image.name if image else "Negro", image, start, end, text)


def distribute(images, start, end):
    step = (end - start) / len(images)
    return [
        make_scene(image, start + i * step, end if i + 1 == len(images) else start + (i + 1) * step)
        for i, image in enumerate(images)
    ]


def add_gap(scenes, instrumentals, prior, following, start, end):
    if end - start <= 0.00001:
        return
    images = [image for index, image in instrumentals if prior < index < following]
    if images:
        scenes.extend(distribute(images, start, end))
    elif scenes and (end - start <= 1.6 or following == math.inf):
        scenes[-1].end = end
    else:
        scenes.append(make_scene(None, start, end))


def overlay(scenes, image, start, end):
    result = []
    for scene in scenes:
        if scene.end <= start or scene.start >= end:
            result.append(scene)
            continue
        if scene.start < start:
            result.append(make_scene(scene.image_path, scene.start, start, scene.text))
        result.append(make_scene(image, max(start, scene.start), min(end, scene.end), scene.text))
        if end < scene.end:
            result.append(make_scene(scene.image_path, end, scene.end, scene.text))
    return result


class Job:
    def __init__(self, report):
        self.report = report
        self.process = None
        self.cancelled = False

    def cancel(self):
        self.cancelled = True
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()

    def run(self, args, cwd=None, monitor=None):
        if self.cancelled:
            raise InterruptedError("Operación cancelada.")
        self.process = subprocess.Popen(
            [str(arg) for arg in args], cwd=cwd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if self.cancelled:
            self.process.terminate()
        output = []
        with self.process.stdout as stream:
            for line in stream:
                output.append(line.rstrip())
                if monitor:
                    monitor(line.strip())
        result = self.process.wait()
        self.process = None
        if self.cancelled:
            raise InterruptedError("Operación cancelada.")
        if result:
            details = "\n".join(output[-12:])
            raise RuntimeError(f"{Path(args[0]).stem} devolvió un error.\n{details}")


def audio_to_wav(job, audio, output, *, speech=False):
    channels, sample_rate = (1, 16000) if speech else (2, 44100)
    job.run((FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-i", audio,
             "-map", "0:a:0", "-vn", "-ac", channels, "-ar", sample_rate,
             "-c:a", "pcm_s16le", output))


def transcribe(job, audio, images, language, output, guide_text=None):
    with tempfile.TemporaryDirectory(prefix="pasarela-whisper-") as folder:
        directory = Path(folder)
        job.report("Preparando la canción para Whisper…", None)
        audio_to_wav(job, audio, directory / "audio.wav", speech=True)
        job.report("Whisper está escuchando la canción…", None)

        def progress(line):
            match = re.search(r"progress\s*=\s*(\d+)%", line)
            if match:
                job.report("Reconociendo la voz y sus tiempos…", int(match[1]))

        threads = min(4, max(1, (os.cpu_count() or 4) - 1))
        model = directory / "modelo.bin"
        try:
            os.link(MODEL, model)
        except OSError:
            shutil.copyfile(MODEL, model)
        job.run((WHISPER, "-m", model.name, "-f", "audio.wav", "-l", language,
                 "-ng", "-t", threads, "-osrt", "-ojf", "-of", "voz", "-pp",
                 "-sow", "-ml", "30"), cwd=directory, monitor=progress)
        cues = read_srt(directory / "voz.srt")
        if guide_text:
            phrases = [line.strip() for line in guide_text.read_text(encoding="utf-8-sig").splitlines()
                       if line.strip() and not line.strip().startswith("[")]
        else:
            phrases = [media_label(image) for image in images
                       if not TIMED_NAME.match(image.stem) and media_label(image)]
        guides = [(normalized.split(), phrase) for phrase in phrases
                  if (normalized := normalize_phrase(phrase))]
        if guides:
            words = whisper_words(directory / "voz.json", cues)
            if words:
                timed_words = [SimpleNamespace(start=start, end=end, word=word)
                               for start, end, word in words]
                aligned = _split_words_by_image_guides(timed_words, guides, 4.0)
                if aligned:
                    cues = [Cue(start, end, text) for start, end, text in aligned if end > start]
        atomic_srt(output, cues)
        return cues


def whisper_words(path, cues):
    segments = json.loads(path.read_text(encoding="utf-8"))["transcription"]
    words = []
    for segment in segments:
        tokens = segment.get("tokens", [])
        offset = segment["offsets"]
        start, end = offset["from"] / 1000, offset["to"] / 1000
        current = None
        for token in tokens:
            text = token["text"]
            if text.startswith("[_"):
                continue
            times = token.get("offsets", {})
            first = times.get("from", offset["from"]) / 1000
            last = times.get("to", offset["to"]) / 1000
            if text[:1].isspace() or current is None:
                if current and normalize_phrase(current[2]):
                    words.append(tuple(current))
                current = [max(start, first), min(end, last), text.strip()]
            else:
                current[1] = min(end, max(current[1], last))
                current[2] += text
        if current and normalize_phrase(current[2]):
            words.append(tuple(current))
    reliable = [(start, end, word) for start, end, word in words if end > start]
    if len(reliable) >= max(1, len(words) * 0.7):
        return reliable
    return estimated_caption_words(cues)


def estimated_caption_words(cues):
    # SRT no guarda datos por palabra. Estima solo dentro del intervalo
    # escrito por el editor y conserva los límites de cada subtítulo.
    result = []
    for index, cue in enumerate(cues):
        parts = cue.text.split()
        end = min(cue.end, cues[index + 1].start) if index + 1 < len(cues) else cue.end
        if end <= cue.start or not parts:
            continue
        step = (end - cue.start) / len(parts)
        result.extend((cue.start + i * step, cue.start + (i + 1) * step, word)
                      for i, word in enumerate(parts))
    return result


def atomic_srt(path, cues):
    temporary = path.with_name(f".{uuid4().hex}.srt")
    try:
        write_srt(temporary, cues)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def frame_picture(image, size):
    frame = Image.new("RGB", size, "black")
    if image is None:
        return frame
    with Image.open(image) as loaded:
        picture = ImageOps.exif_transpose(loaded).convert("RGBA")
        picture.thumbnail(size, Image.Resampling.LANCZOS)
        if picture.width < size[0] and picture.height < size[1]:
            picture = ImageOps.contain(picture, size, Image.Resampling.LANCZOS)
        point = ((size[0] - picture.width) // 2, (size[1] - picture.height) // 2)
        frame.paste(picture, point, picture)
    return frame


def fade_time(scene, effect):
    return min(0.48, scene.duration * 0.19) if effect and scene.image_path else 0


def export_video(job, audio, scenes, cues, output, size, duration, font, font_size,
                 burn, effect, audio_bitrate="192k", quality="Normal"):
    with tempfile.TemporaryDirectory(prefix="pasarela-video-") as folder:
        directory = Path(folder)
        manifest = []
        pictures = {}
        temporary = output.with_name(f".{uuid4().hex}.mp4")
        bitrate = {"Borrador": "3500k", "Normal": "6500k", "Alta": "10000k"}[quality]
        try:
            total_frames = math.ceil(duration * FPS)
            for i, scene in enumerate(scenes):
                first = math.ceil(scene.start * FPS)
                final = total_frames if i + 1 == len(scenes) else math.ceil(scene.end * FPS)
                frames = final - first
                if frames <= 0:
                    continue
                job.report(f"Procesando imagen {i + 1} de {len(scenes)}…", 5 + int(65 * i / len(scenes)))
                picture = pictures.get(scene.image_path)
                if picture is None:
                    picture = f"imagen-{len(pictures):05}.png"
                    frame_picture(scene.image_path, size).save(directory / picture)
                    pictures[scene.image_path] = picture
                clip = f"clip-{i:05}.mp4"
                fade_frames = round(fade_time(scene, effect) * FPS)
                filters = "format=yuv420p"
                if fade_frames > 0:
                    filters += f",fade=in:s=0:n={fade_frames},fade=out:s={frames - fade_frames}:n={fade_frames}"
                job.run((FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-filter_threads", "2",
                         "-loop", "1", "-framerate", FPS, "-i", picture, "-vf", filters,
                         "-frames:v", frames, "-c:v", "libopenh264", "-threads", "2",
                         "-b:v", bitrate, "-g", 60, "-an", clip), cwd=directory)
                manifest.append(f"file '{clip}'\n")
            if not manifest:
                raise ValueError("La secuencia no contiene cuadros de video.")
            (directory / "secuencia.txt").write_text("".join(manifest), encoding="utf-8")
            burn = bool(burn and cues)
            video = ("-c:v", "copy")
            if burn:
                write_srt(directory / "subtitulos.srt", cues)
                safe_font = re.sub(r"[,:'\\\[\]]", "", font).strip() or "Segoe UI"
                style = (
                    f"FontName={safe_font},FontSize={font_size},Outline=1.8,Shadow=0,"
                    "BorderStyle=1,MarginV=28,Alignment=2"
                )
                filter_value = f"subtitles=subtitulos.srt:force_style='{style}'"
                video = ("-vf", filter_value, "-pix_fmt", "yuv420p", "-c:v", "libopenh264",
                         "-threads", "2", "-b:v", bitrate)
            job.report("Uniendo el video, el audio y los subtítulos…", 72)

            def encoding_progress(line):
                if line.startswith("out_time_us="):
                    try:
                        elapsed = int(line.partition("=")[2]) / 1_000_000
                    except ValueError:
                        return
                    job.report("Creando el archivo MP4…", min(99, 72 + int(27 * elapsed / duration)))

            job.run((FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-filter_threads", "2",
                     "-f", "concat", "-safe", "1",
                     "-i", "secuencia.txt", "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
                     *video, "-c:a", "aac", "-b:a", audio_bitrate, "-t", f"{duration:.6f}",
                     "-movflags", "+faststart", "-progress", "pipe:1", temporary),
                    cwd=directory, monitor=encoding_progress)
            os.replace(temporary, output)
        finally:
            temporary.unlink(missing_ok=True)
