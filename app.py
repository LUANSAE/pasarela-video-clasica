from __future__ import annotations

import ctypes
import hashlib
import json
import math
import os
import queue
import tempfile
import threading
import tkinter as tk
import wave
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

from PIL import Image, ImageEnhance, ImageTk

from motor_video import (
    AUDIO_EXTENSIONS, ROOT, Cue, Job, audio_to_wav, atomic_srt, build_scenes,
    export_video, fade_time, frame_picture, images_in, read_timing, transcribe,
)
from original import APP_TITLE, VIDEO_FORMATS, format_time

SETTINGS = Path(os.environ.get("LOCALAPPDATA", ROOT)) / "Pasarela Video" / "preferencias.json"
PREFERRED_FONTS = ("Adobe Clean", "Adobe Clean Display", "Adobe Clean Black")
LANGUAGES = {"Español": "es", "Automático": "auto", "Inglés": "en"}
BACKGROUND = "#171d25"
PANEL = "#212a35"
TEXT = "#eef3f9"
MUTED = "#a8b6c7"


def build_version(extra_sources=(), settings_file=SETTINGS):
    fingerprint = hashlib.sha256()
    for file in [*sorted(ROOT.glob("*.py")), *extra_sources]:
        fingerprint.update(file.name.encode())
        fingerprint.update(file.read_bytes())
    revision = fingerprint.hexdigest()[:9]
    state = settings_file.with_name("version.json")
    try:
        previous = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    serial = int(previous.get("build", 0))
    if previous.get("revision") != revision:
        serial += 1
        state.parent.mkdir(parents=True, exist_ok=True)
        draft = state.with_suffix(f".{os.getpid()}.tmp")
        draft.write_text(json.dumps({"build": serial, "revision": revision}), encoding="utf-8")
        os.replace(draft, state)
    return f"1.0.{serial} ({revision})"


def read_settings(path=SETTINGS):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


class WindowsAudio:
    def __init__(self):
        self.commands = ctypes.windll.winmm
        self.opened = False

    def call(self, command):
        answer = ctypes.create_unicode_buffer(512)
        error = self.commands.mciSendStringW(command, answer, len(answer), None)
        if error:
            self.commands.mciGetErrorStringW(error, answer, len(answer))
            raise RuntimeError(answer.value)
        return answer.value

    def open(self, file):
        self.close()
        self.call(f'open "{file}" type waveaudio alias pasarela')
        self.opened = True
        self.call("set pasarela time format milliseconds")

    def close(self):
        if self.opened:
            self.call("close pasarela")
            self.opened = False


class PasarelaVideoApp(tk.Tk):
    edition = "Clásica"
    settings_file = SETTINGS
    extra_sources = ()

    def __init__(self):
        super().__init__()
        self.report_callback_exception = self.report_unexpected_error
        self.version = build_version(self.extra_sources, self.settings_file)
        self.title(f"{APP_TITLE} — {self.edition} · {self.version}")
        self.geometry("1175x780")
        self.minsize(820, 560)
        self.configure(bg=BACKGROUND)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.settings = read_settings(self.settings_file)
        self.family = tk.StringVar(value=self.settings.get("font", "Segoe UI"))
        self.font_size = tk.IntVar(value=self.settings.get("font_size", 20))
        self.format = tk.StringVar(value=next(iter(VIDEO_FORMATS)))
        self.language = tk.StringVar(value=self.settings.get("language", "Español"))
        self.quality = tk.StringVar(value=self.settings.get("quality", "Normal"))
        self.bitrate = tk.StringVar(value=self.settings.get("bitrate", "192k"))
        self.subtitle_offset = tk.StringVar(value=self.settings.get("subtitle_offset", "0.00"))
        self.offset_seconds = float(self.subtitle_offset.get())
        self.effect = tk.BooleanVar(value=bool(self.settings.get("effect", False)))
        self.burn = tk.BooleanVar(value=bool(self.settings.get("burn", True)))
        self.full_on_maximize = tk.BooleanVar(value=bool(self.settings.get("full_on_maximize", True)))
        self.show_subs = tk.BooleanVar(value=True)
        self.use_names = tk.BooleanVar(value=True)
        self.folder = self.audio = self.srt = self.lyrics = None
        self.project = None
        self.cues = []
        self.playback_cues = []
        self.manual_times = []
        self.ignore_manual_times = False
        self.scenes = []
        self.duration = self.position = 0.0
        self.player = WindowsAudio()
        self.playing = False
        self.full = False
        self.messages = queue.Queue()
        self.worker = None
        self.job = None
        self.closing = False
        self.after_finish = None
        self.preview_folder = tempfile.TemporaryDirectory(prefix="pasarela-previa-")
        self.preview_audio = Path(self.preview_folder.name) / "audio.wav"
        self.image_cache = {}
        self.photo = None
        self.last_draw = None
        self.paint_events = None
        self.maximizing = False
        self.maximize_task = None
        self.style()
        self.build()
        self.bind("<Configure>", self.on_window_resize)
        self.poll_task = self.after(40, self.poll)

    def style(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=BACKGROUND, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("TFrame", background=BACKGROUND)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BACKGROUND, foreground=TEXT)
        style.configure("Panel.TLabel", background=PANEL, foreground=TEXT)
        style.configure("Hint.TLabel", background=BACKGROUND, foreground=MUTED)
        style.configure("Title.TLabel", background=BACKGROUND, foreground=TEXT, font=("Segoe UI", 19, "bold"))
        style.configure("TButton", background="#303c4c", foreground=TEXT, padding=(10, 7), borderwidth=0)
        style.map("TButton", background=[("active", "#485b72"), ("disabled", "#242c37")],
                  foreground=[("disabled", "#8492a4")])
        style.configure("Primary.TButton", background="#2165bd", foreground="white")
        style.map("Primary.TButton", background=[("active", "#2f78d4"), ("disabled", "#242c37")])
        style.configure("TCheckbutton", background=BACKGROUND, foreground=TEXT, indicatorcolor="#49617c")
        style.map("TCheckbutton", background=[("active", BACKGROUND)])
        style.configure("TCombobox", background="#303c4c", fieldbackground=PANEL, foreground=TEXT,
                        arrowcolor=TEXT, selectbackground=PANEL, selectforeground=TEXT)
        style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)],
                  selectbackground=[("readonly", PANEL)])
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                        rowheight=25, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
        style.configure("Treeview.Heading", background="#33465b", foreground=TEXT,
                        bordercolor="#33465b", lightcolor="#33465b", darkcolor="#33465b")
        style.map("Treeview.Heading", background=[("active", "#405771")])
        style.map("Treeview", background=[("selected", "#285899")], foreground=[("selected", TEXT)])
        style.configure("Horizontal.TScale", background="#67a9ff", troughcolor="#303c4c",
                        bordercolor=BACKGROUND, lightcolor="#67a9ff", darkcolor="#3267a6")
        style.configure("Vertical.TScrollbar", background="#405771", troughcolor=PANEL,
                        arrowcolor=TEXT, bordercolor=PANEL, lightcolor="#405771", darkcolor="#405771")
        style.configure("Horizontal.TProgressbar", background="#67a9ff", troughcolor=PANEL)

    def build(self):
        raise NotImplementedError

    def available_fonts(self):
        system = sorted({f for f in font.families(self) if f and not f.startswith("@")}, key=str.casefold)
        priority = [f for f in PREFERRED_FONTS if f in system]
        return priority + [f for f in system if f not in priority]

    def options(self):
        dialog = tk.Toplevel(self)
        dialog.title("Opciones de Pasarela Video")
        dialog.configure(bg=BACKGROUND)
        dialog.resizable(False, False)
        dialog.transient(self)
        values = (
            ("Formato de video", self.format, tuple(VIDEO_FORMATS)),
            ("Idioma para Whisper", self.language, tuple(LANGUAGES)),
            ("Fuente de subtítulos", self.family, self.available_fonts()),
            ("Tamaño de subtítulo", self.font_size, (12, 14, 16, 18, 20, 22, 24, 28, 32, 36, 42)),
            ("Calidad de video", self.quality, ("Borrador", "Normal", "Alta")),
            ("Calidad de audio", self.bitrate, ("128k", "192k", "256k", "320k")),
        )
        for row, (label, variable, choices) in enumerate(values):
            ttk.Label(dialog, text=label).grid(row=row, column=0, sticky="w", padx=(16, 12), pady=(8, 0))
            ttk.Combobox(dialog, values=choices, textvariable=variable, width=32, state="readonly").grid(
                row=row, column=1, sticky="ew", padx=(0, 16), pady=(8, 0))
        ttk.Label(dialog, text="Ajuste karaoke (segundos)").grid(row=6, column=0, sticky="w", padx=16, pady=(8, 0))
        ttk.Entry(dialog, textvariable=self.subtitle_offset, width=12).grid(row=6, column=1, sticky="w", pady=(8, 0))
        ttk.Checkbutton(dialog, text="Fundidos adaptados a la duración de cada imagen",
                        variable=self.effect).grid(row=7, column=0, columnspan=2, sticky="w", padx=16, pady=(12, 0))
        ttk.Checkbutton(dialog, text="Sincronizar imágenes según sus nombres",
                        variable=self.use_names).grid(row=8, column=0, columnspan=2, sticky="w", padx=16, pady=(5, 0))
        ttk.Checkbutton(dialog, text="Abrir vista completa al maximizar",
                        variable=self.full_on_maximize).grid(row=9, column=0, columnspan=2, sticky="w", padx=16, pady=(5, 0))
        ttk.Button(dialog, text="Aceptar", style="Primary.TButton", command=lambda: self.finish_options(dialog)).grid(
            row=10, column=1, sticky="e", padx=16, pady=14)
        dialog.protocol("WM_DELETE_WINDOW", lambda: self.finish_options(dialog))
        dialog.grab_set()

    def finish_options(self, dialog):
        try:
            offset = float(self.subtitle_offset.get().replace(",", "."))
            if not math.isfinite(offset) or not -2 <= offset <= 2:
                raise ValueError
        except ValueError:
            messagebox.showerror(APP_TITLE, "El ajuste karaoke debe estar entre -2 y 2 segundos.", parent=dialog)
            return
        self.offset_seconds = offset
        self.subtitle_offset.set(f"{offset:.2f}")
        self.save_settings()
        self.image_cache.clear()
        self.rebuild_scenes()
        dialog.destroy()

    def save_settings(self):
        self.settings_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {key: getattr(self, key).get()
                   for key in ("family", "font_size", "language", "quality", "bitrate",
                               "effect", "burn", "full_on_maximize")}
        payload["subtitle_offset"] = f"{self.offset_seconds:.2f}"
        payload["font"] = payload.pop("family")
        draft = self.settings_file.with_suffix(f".{os.getpid()}.tmp")
        draft.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        os.replace(draft, self.settings_file)

    def update_sources(self):
        for key, label in self.labels.items():
            path = getattr(self, key)
            label.configure(text=path.name if path else "Sin cargar")
        self.transcribe_button.configure(state="normal" if self.audio and self.job is None else "disabled")
        self.export_button.configure(state="normal" if self.audio and self.folder and self.job is None else "disabled")

    def pick(self, key):
        if self.job:
            return
        start = str(self.folder or Path.home())
        if key == "folder":
            selection = filedialog.askdirectory(title="Carpeta de imágenes", initialdir=start)
        else:
            file_types = {
                "audio": [("Audio", " ".join(f"*{ext}" for ext in sorted(AUDIO_EXTENSIONS))), ("Todos", "*.*")],
                "srt": [("Tiempos y subtítulos", "*.srt *.csv *.json")],
                "lyrics": [("Letra en TXT", "*.txt")],
            }
            selection = filedialog.askopenfilename(filetypes=file_types[key], initialdir=start)
        if not selection:
            return
        path = Path(selection)
        if key == "folder":
            self.folder = path
            tracks = sorted((p for p in path.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS),
                            key=lambda p: p.name.casefold())
            if len(tracks) == 1:
                self.set_audio(tracks[0])
            elif len(tracks) > 1:
                self.status.configure(text="Hay varias canciones en la carpeta. Elige la que quieres usar.")
            if self.audio and self.audio.with_suffix(".srt").is_file():
                self.set_subtitles(self.audio.with_suffix(".srt"))
            elif self.audio and self.audio.parent == path:
                candidates = [item for item in path.iterdir() if item.is_file() and item.suffix.lower() == ".srt"]
                if len(candidates) == 1:
                    self.set_subtitles(candidates[0])
        elif key == "audio":
            self.set_audio(path)
            if self.srt is None and path.with_suffix(".srt").is_file():
                self.set_subtitles(path.with_suffix(".srt"))
        elif key == "srt":
            self.set_subtitles(path)
        else:
            self.lyrics = path
            self.status.configure(text=f"Letra de referencia cargada · {path.name}")
        self.update_sources()
        self.rebuild_scenes()

    def set_audio(self, path):
        if path != self.audio:
            self.stop()
            self.player.close()
            self.audio, self.duration = path, 0
            self.srt, self.cues = None, []
            self.playback_cues = []
            self.manual_times = []
            self.scenes = []
            self.seek.configure(to=1)
            self.table.delete(*self.table.get_children())
            self.refresh_position()

    def set_subtitles(self, path):
        cues, manual = read_timing(path)
        self.srt, self.cues, self.manual_times = path, cues, manual
        self.ignore_manual_times = False

    def save_srt(self):
        if not self.cues:
            self.status.configure(text="Carga un SRT o genera los subtítulos con IA.")
            return
        target = filedialog.asksaveasfilename(defaultextension=".srt", filetypes=[("Subtítulos SRT", "*.srt")],
                                              initialfile=self.srt.with_suffix(".srt").name if self.srt else "subtitulos.srt")
        if target:
            atomic_srt(Path(target), self.cues)
            self.status.configure(text=f"SRT guardado · {target}")

    def save_project(self):
        if self.job:
            return
        target = self.project
        if target is None:
            target = filedialog.asksaveasfilename(defaultextension=".pasarela",
                                                  filetypes=[("Proyecto Pasarela", "*.pasarela")])
        if not target:
            return
        self.project = Path(target)
        payload = {key: str(getattr(self, key) or "") for key in ("folder", "audio", "srt", "lyrics")}
        payload.update({"format": self.format.get(), "sync_names": self.use_names.get()})
        temporary = self.project.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, self.project)
        self.status.configure(text=f"Proyecto guardado · {self.project.name}")

    def open_project(self):
        if self.job:
            return
        filename = filedialog.askopenfilename(filetypes=[("Proyecto Pasarela", "*.pasarela"), ("Todos", "*.*")])
        if not filename:
            return
        project = Path(filename)
        payload = json.loads(project.read_text(encoding="utf-8"))
        sources = {}
        for key in ("folder", "audio", "srt", "lyrics"):
            value = payload.get(key)
            source = Path(value) if value else None
            if source and not source.exists():
                raise ValueError(f"No se encuentra {source}. Vuelve a seleccionar ese archivo.")
            sources[key] = source
        project_cues, manual = read_timing(sources["srt"]) if sources["srt"] else ([], [])
        self.set_audio(sources["audio"])
        self.cues = project_cues
        self.manual_times = manual
        self.ignore_manual_times = False
        for key, source in sources.items():
            setattr(self, key, source)
        if payload.get("format") in VIDEO_FORMATS:
            self.format.set(payload["format"])
        self.use_names.set(payload.get("sync_names", True))
        self.project = project
        self.update_sources()
        self.prepare()

    def launch_job(self, task, handler):
        if self.job:
            return
        self.stop()
        self.job = Job(lambda message, progress: self.messages.put(("progress", (message, progress))))
        active = self.job
        self.after_finish = handler
        self.cancel_button.pack(side="right", padx=6)
        self.update_sources()

        def run():
            try:
                result = task(active)
            except Exception as error:
                self.messages.put(("error", error))
            else:
                self.messages.put(("done", result))

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def poll(self):
        self.poll_task = self.after(50, self.poll)
        while True:
            try:
                kind, value = self.messages.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                message, amount = value
                self.status.configure(text=message)
                if amount is None and self.progress["mode"] != "indeterminate":
                    self.progress.configure(mode="indeterminate")
                    self.progress.start(16)
                elif amount is not None:
                    self.progress.stop()
                    self.progress.configure(mode="determinate", value=amount)
                continue
            self.job = None
            self.cancel_button.pack_forget()
            self.progress.stop()
            self.progress.configure(mode="determinate", value=100 if kind == "done" else 0)
            self.update_sources()
            if kind == "done":
                if not self.closing:
                    self.after_finish(value)
            elif isinstance(value, InterruptedError):
                self.status.configure(text=str(value))
            elif not self.closing:
                self.status.configure(text="No se pudo completar la operación.")
                messagebox.showerror(APP_TITLE, str(value), parent=self)
        if self.closing and self.job is None:
            self.shutdown()
            return
        if self.playing:
            milliseconds = int(self.player.call("status pasarela position") or 0)
            self.position = min(self.duration, milliseconds / 1000)
            self.refresh_position()
            if self.player.call("status pasarela mode") != "playing":
                self.playing = False
                self.play_text.set("Reproducir")

    def cancel(self):
        if self.job:
            self.job.cancel()

    def make_srt(self):
        if self.job or not self.audio:
            return
        audio = self.audio
        pictures = images_in(self.folder) if self.folder else []
        language = LANGUAGES[self.language.get()]
        reference = self.lyrics
        target = filedialog.asksaveasfilename(defaultextension=".srt", filetypes=[("Subtítulos SRT", "*.srt")],
                                              initialdir=str(audio.parent), initialfile=audio.with_suffix(".srt").name)
        if not target:
            return
        output = Path(target)

        def ready(cues):
            self.srt, self.cues = output, cues
            self.manual_times = []
            self.update_sources()
            self.rebuild_scenes()
            self.status.configure(text=f"SRT guardado · {len(cues)} subtítulos · {output.name}")

        self.launch_job(lambda job: transcribe(job, audio, pictures, language, output, reference), ready)

    def prepare(self, then=None):
        if self.job or not self.audio:
            return
        if self.duration:
            self.rebuild_scenes()
            if then:
                then()
            return
        self.player.close()
        audio = self.audio
        preview = self.preview_audio

        def task(job):
            job.report("Preparando el audio de la vista previa…", None)
            audio_to_wav(job, audio, preview)
            with wave.open(str(preview), "rb") as wav:
                return wav.getnframes() / wav.getframerate()

        def ready(duration):
            self.player.open(preview)
            self.duration = duration
            self.seek.configure(to=duration)
            self.rebuild_scenes()
            if then:
                then()

        self.launch_job(task, ready)

    def rebuild_scenes(self):
        if not self.duration:
            self.draw()
            return
        pictures = images_in(self.folder) if self.folder else []
        offset = self.offset_seconds
        self.playback_cues = [
            Cue(max(0, cue.start + offset), min(self.duration, cue.end + offset), cue.text)
            for cue in self.cues
            if max(0, cue.start + offset) < min(self.duration, cue.end + offset)
        ]
        self.scenes = build_scenes(pictures, self.playback_cues, self.duration, self.use_names.get(),
                                   [] if self.ignore_manual_times else self.manual_times) if pictures else []
        self.table.delete(*self.table.get_children())
        for index, scene in enumerate(self.scenes):
            self.table.insert("", "end", iid=str(index), values=(
                format_time(scene.start), format_time(scene.end), scene.image_name, scene.text.replace("\n", " ")))
        if not pictures:
            for index, cue in enumerate(self.playback_cues):
                self.table.insert("", "end", iid=str(index), values=(
                    format_time(cue.start), format_time(cue.end), "", cue.text.replace("\n", " ")))
        if pictures:
            timing = f"{self.srt.suffix[1:].upper()} · {self.srt.name}" if self.srt else "Imágenes en orden"
            self.status.configure(text=f"{timing} · {len(self.scenes)} tramos · {format_time(self.duration)}")
        self.refresh_position()

    def make_video(self):
        if self.job or not self.folder or not self.audio:
            return
        if not self.duration:
            self.prepare(self.make_video)
            return
        if not self.scenes:
            raise ValueError("Selecciona una carpeta con imágenes compatibles.")
        if self.burn.get() and not self.cues:
            self.status.configure(text="Carga o genera un SRT, o desactiva los subtítulos del MP4.")
            return
        filename = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("Video MP4", "*.mp4")],
                                               initialdir=str(self.audio.parent), initialfile=f"{self.audio.stem}_video.mp4")
        if not filename:
            return
        output = Path(filename)
        inputs = (self.audio, self.scenes, self.playback_cues, output, VIDEO_FORMATS[self.format.get()], self.duration,
                  self.family.get(), self.font_size.get(), self.burn.get(), self.effect.get(),
                  self.bitrate.get(), self.quality.get())
        self.launch_job(lambda job: export_video(job, *inputs),
                        lambda _: self.status.configure(text=f"MP4 guardado · {output}"))

    def play_pause(self):
        if self.job or not self.audio:
            return
        if not self.duration:
            self.prepare(self.play_pause)
            return
        if self.playing:
            self.player.call("pause pasarela")
            self.playing = False
            self.play_text.set("Reproducir")
        else:
            if self.position >= self.duration - 0.03:
                self.position = 0
            self.player.call(f"play pasarela from {round(self.position * 1000)}")
            self.playing = True
            self.play_text.set("Pausar")

    def stop(self):
        if self.player.opened:
            self.player.call("stop pasarela")
            self.player.call("seek pasarela to start")
        self.playing = False
        self.position = 0
        self.play_text.set("Reproducir")
        self.refresh_position()

    def jump(self, position):
        if not self.duration or self.job:
            return
        self.position = min(self.duration, max(0, position))
        if self.playing:
            if self.position >= self.duration:
                self.player.call("stop pasarela")
                self.playing = False
                self.play_text.set("Reproducir")
            else:
                self.player.call(f"play pasarela from {round(self.position * 1000)}")
        self.refresh_position()

    def seek_event(self, event):
        self.jump((event.x - 10) / max(1, self.seek.winfo_width() - 20) * self.duration)
        return "break"

    def table_seek(self, event):
        row = self.table.identify_row(event.y)
        if row:
            self.jump((self.scenes or self.playback_cues)[int(row)].start)

    def refresh_position(self):
        self.seek.set(self.position)
        self.clock.configure(text=f"{format_time(self.position)} / {format_time(self.duration)}")
        self.draw()

    def resized(self, _):
        if self.paint_events:
            self.after_cancel(self.paint_events)
        self.paint_events = self.after(35, self.draw_after_resize)

    def draw_after_resize(self):
        self.paint_events = None
        self.draw()

    def draw(self):
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width <= 4 or height <= 4:
            return
        timestamp = min(self.position, max(0, self.duration - 0.0001))
        scene = next((s for s in self.scenes if s.start <= timestamp < s.end), None)
        cue = next((s for s in self.playback_cues if s.start <= timestamp < s.end), None) if self.show_subs.get() else None
        chosen = VIDEO_FORMATS[self.format.get()]
        ratio = min(width / chosen[0], height / chosen[1])
        frame_size = (max(1, round(chosen[0] * ratio)), max(1, round(chosen[1] * ratio)))
        fade = fade_time(scene, self.effect.get()) if scene else 0
        brightness = max(0.0, min(1.0, (timestamp - scene.start) / fade, (scene.end - timestamp) / fade)) if fade else 1.0
        image = scene.image_path if scene else None
        signature = (width, height, frame_size, image, round(brightness, 2), cue,
                     self.family.get(), self.font_size.get(), bool(self.duration))
        if signature == self.last_draw:
            return
        self.last_draw = signature
        self.canvas.delete("all")
        if not self.duration:
            self.canvas.create_text(width // 2, height // 2, fill=MUTED,
                                    font=("Segoe UI", 13), text="Carga la secuencia para ver el video")
            return
        key = (image, frame_size)
        if key not in self.image_cache:
            if len(self.image_cache) >= 9:
                self.image_cache.pop(next(iter(self.image_cache)))
            try:
                self.image_cache[key] = frame_picture(image, frame_size)
            except OSError:
                self.image_cache[key] = Image.new("RGB", frame_size, "black")
                self.status.configure(text=f"No se pudo leer la imagen · {image.name}")
        frame = self.image_cache[key]
        if brightness < 1:
            frame = ImageEnhance.Brightness(frame).enhance(brightness)
        self.photo = ImageTk.PhotoImage(frame, master=self)
        self.canvas.create_image(width // 2, height // 2, image=self.photo)
        if cue:
            y = (height + frame_size[1]) // 2 - round(frame_size[1] * 0.055)
            x = width // 2
            size = max(11, round(self.font_size.get() * frame_size[1] / 288))
            attrs = {"anchor": "s", "text": cue.text, "font": (self.family.get(), -size),
                     "width": round(frame_size[0] * 0.92), "justify": "center"}
            for dx, dy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                self.canvas.create_text(x + dx, y + dy, fill="black", **attrs)
            self.canvas.create_text(x, y, fill="white", **attrs)

    def toggle_full(self):
        raise NotImplementedError

    def on_window_resize(self, event):
        if (event.widget is self and self.full_on_maximize.get() and not self.full
                and not self.maximizing and self.state() == "zoomed"):
            self.maximizing = True
            self.maximize_task = self.after_idle(self.enter_maximized_preview)

    def enter_maximized_preview(self):
        self.maximize_task = None
        self.state("normal")
        if not self.full:
            self.toggle_full()
        self.maximizing = False

    def close(self):
        self.closing = True
        if self.job:
            self.cancel()
        else:
            self.shutdown()

    def shutdown(self):
        for pending in (self.poll_task, self.paint_events, self.maximize_task):
            if pending is not None:
                self.after_cancel(pending)
        self.player.close()
        self.preview_folder.cleanup()
        self.destroy()

    def report_unexpected_error(self, error_type, error, traceback):
        self.status.configure(text="Revisa los archivos y las opciones seleccionadas.")
        messagebox.showerror(APP_TITLE, str(error), parent=self)
