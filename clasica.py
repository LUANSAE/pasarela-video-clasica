"""Interfaz de la rama clásica, a partir de los fragmentos archivados de 32f7b07."""
from __future__ import annotations

import csv
import json
import os
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

CLASSIC_ROOT = Path(__file__).resolve().parent

from app import PasarelaVideoApp
from original import VIDEO_FORMATS

PANEL = "#22252a"
BACKGROUND = "#17191c"
ACCENT = "#2d76e2"
MUTED = "#a8b0bc"


class ClassicPasarelaVideo(PasarelaVideoApp):
    edition = "Clásica"
    settings_file = Path(os.environ.get("LOCALAPPDATA", CLASSIC_ROOT)) / "Pasarela Video Clásica" / "preferencias.json"

    def style(self):
        super().style()
        self.configure(bg=BACKGROUND)
        style = ttk.Style(self)
        style.configure(".", background=BACKGROUND, foreground="#f4f6fb", font=("Segoe UI", 10))
        style.configure("TFrame", background=BACKGROUND)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BACKGROUND, foreground="#f4f6fb")
        style.configure("Panel.TLabel", background=PANEL, foreground="#f4f6fb")
        style.configure("Hint.TLabel", background=BACKGROUND, foreground=MUTED)
        style.configure("Title.TLabel", background=BACKGROUND, font=("Segoe UI", 22, "bold"))
        style.configure("TButton", background="#363b43", padding=(8, 5))
        style.map("TButton", background=[("active", "#4a5059"), ("disabled", "#282b30")])
        style.configure("Primary.TButton", background=ACCENT)
        style.configure("TCombobox", fieldbackground="#2a2e34", background="#363b43")
        style.map("TCombobox", fieldbackground=[("readonly", "#2a2e34")])
        style.configure("Classic.TCheckbutton", background=PANEL, indicatorcolor="#353a42")
        style.map("Classic.TCheckbutton", background=[("active", PANEL)])
        style.configure("Treeview", fieldbackground=PANEL, background=PANEL, bordercolor="#363b43")
        style.configure("Treeview.Heading", background="#30343a", bordercolor="#30343a")
        style.map("Treeview.Heading", background=[("active", "#3c4149")])
        style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor="#2a2e34")
        style.configure("Horizontal.TScale", background=ACCENT, troughcolor="#2a2e34",
                        bordercolor=PANEL, lightcolor=ACCENT, darkcolor=ACCENT)

    def build(self):
        self.geometry("1250x820")
        self.minsize(900, 660)
        root = ttk.Frame(self, padding=16)
        root.pack(fill="both", expand=True)

        self.title_bar = ttk.Frame(root)
        self.title_bar.pack(fill="x", pady=(0, 9))
        self.title_bar.columnconfigure(0, weight=1)
        ttk.Label(self.title_bar, text="Pasarela Video", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        self.full_text = tk.StringVar(value="Pantalla completa")
        ttk.Button(self.title_bar, textvariable=self.full_text, command=self.toggle_full).grid(row=0, column=1)
        ttk.Label(self.title_bar, text=f"Une imágenes y música siguiendo una línea de tiempo.  ·  {self.version}",
                  style="Hint.TLabel").grid(row=1, column=0, sticky="w")

        self.work_bar = ttk.Frame(root)
        self.work_bar.pack(fill="x", pady=(0, 10))
        self.work_bar.columnconfigure(0, weight=1)
        self.status = ttk.Label(self.work_bar, text="Selecciona los archivos del proyecto.", style="Hint.TLabel")
        self.status.grid(row=0, column=0, sticky="w")
        cancel_slot = ttk.Frame(self.work_bar)
        cancel_slot.grid(row=0, column=1, sticky="e")
        self.cancel_button = ttk.Button(cancel_slot, text="Cancelar", command=self.cancel)
        self.progress = ttk.Progressbar(self.work_bar, maximum=100)
        self.progress.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(5, 0))

        self.main_area = ttk.Frame(root)
        self.main_area.pack(fill="both", expand=True)
        self.main_area.columnconfigure(0, minsize=420)
        self.main_area.columnconfigure(1, weight=1)
        self.main_area.rowconfigure(0, weight=1)

        self.controls = ttk.Frame(self.main_area)
        self.controls.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.build_controls()
        self.build_preview()

        self.bind("<F11>", lambda _: self.toggle_full())
        self.bind("<Escape>", lambda _: self.toggle_full() if self.full else None)
        self.bind("<Control-o>", lambda _: self.open_project())
        self.bind("<Control-s>", lambda _: self.save_project())
        self.update_sources()

    def build_controls(self):
        inputs = ttk.Frame(self.controls, style="Panel.TFrame", padding=12)
        inputs.pack(fill="x")
        inputs.columnconfigure(1, weight=1)
        self.labels = {}
        for row, (key, title) in enumerate((
            ("folder", "Carpeta de imágenes"), ("audio", "Canción"), ("srt", "Archivo de tiempos"),
        )):
            ttk.Label(inputs, text=title, style="Panel.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=4)
            self.labels[key] = ttk.Label(inputs, text="Sin cargar", style="Panel.TLabel", width=17)
            self.labels[key].grid(row=row, column=1, sticky="ew", padx=(0, 6), pady=4)
            ttk.Button(inputs, text="Elegir…", command=lambda kind=key: self.pick(kind)).grid(
                row=row, column=2, sticky="e", pady=4)

        actions = ttk.Frame(inputs, style="Panel.TFrame")
        actions.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(7, 5))
        actions.columnconfigure((0, 1), weight=1)
        ttk.Button(actions, text="Cargar", command=lambda: self.load_sequence(True)).grid(
            row=0, column=0, sticky="ew", padx=(0, 4), pady=2)
        ttk.Button(actions, text="Sin tiempos", command=lambda: self.load_sequence(False)).grid(
            row=0, column=1, sticky="ew", padx=(4, 0), pady=2)
        ttk.Button(actions, text="CSV ejemplo", command=self.example_csv).grid(
            row=1, column=0, sticky="ew", padx=(0, 4), pady=2)
        ttk.Button(actions, text="Guardar timeline", command=self.save_timeline).grid(
            row=1, column=1, sticky="ew", padx=(4, 0), pady=2)

        settings = ttk.Frame(inputs, style="Panel.TFrame")
        settings.grid(row=4, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        settings.columnconfigure(1, weight=1)
        options = (
            ("Formato", self.format, tuple(VIDEO_FORMATS)),
            ("Calidad de video", self.quality, ("Borrador", "Normal", "Alta")),
            ("Audio", self.bitrate, ("128k", "192k", "256k", "320k")),
        )
        for row, (title, variable, values) in enumerate(options):
            ttk.Label(settings, text=title, style="Panel.TLabel").grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            selector = ttk.Combobox(settings, textvariable=variable, values=values, state="readonly", width=26)
            selector.grid(row=row, column=1, sticky="ew", pady=3)
            selector.bind("<<ComboboxSelected>>", lambda _: self.adjust_preview())
        ttk.Checkbutton(settings, text="Subtítulos en MP4", style="Classic.TCheckbutton", variable=self.burn,
                        command=self.save_settings).grid(row=3, column=0, sticky="w", pady=4)
        ttk.Checkbutton(settings, text="Transiciones", style="Classic.TCheckbutton", variable=self.effect,
                        command=self.adjust_preview).grid(row=3, column=1, sticky="w", pady=4)
        ttk.Button(settings, text="Más ajustes…", command=self.options).grid(row=4, column=0, sticky="ew", pady=4)
        self.export_button = ttk.Button(settings, text="Generar MP4", style="Primary.TButton", command=self.make_video)
        self.export_button.grid(row=4, column=1, sticky="ew", padx=(6, 0), pady=4)

        srt_panel = ttk.Frame(self.controls, style="Panel.TFrame", padding=12)
        srt_panel.pack(fill="x", pady=(10, 0))
        srt_panel.columnconfigure(1, weight=1)
        ttk.Label(srt_panel, text="Subtítulos SRT desde la canción", style="Panel.TLabel",
                  font=("Segoe UI", 11, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 7))
        ttk.Label(srt_panel, text="Idioma", style="Panel.TLabel").grid(row=1, column=0, sticky="w")
        ttk.Combobox(srt_panel, textvariable=self.language, values=("Español", "Automático", "Inglés"),
                     state="readonly", width=15).grid(row=1, column=1, sticky="w", padx=8)
        self.transcribe_button = ttk.Button(srt_panel, text="Crear SRT", command=self.make_srt)
        self.transcribe_button.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        ttk.Button(srt_panel, text="Letra TXT…", command=lambda: self.pick("lyrics")).grid(
            row=2, column=1, sticky="w", pady=(8, 0), padx=8)
        ttk.Button(srt_panel, text="Guardar una copia del SRT…", command=self.save_srt).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(7, 0))

    def build_preview(self):
        self.preview_panel = ttk.Frame(self.main_area, style="Panel.TFrame", padding=12)
        self.preview_panel.grid(row=0, column=1, sticky="nsew")
        self.preview_panel.columnconfigure(0, weight=1)
        self.preview_panel.rowconfigure(1, weight=1)

        self.preview_title = ttk.Frame(self.preview_panel, style="Panel.TFrame")
        self.preview_title.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(self.preview_title, text="Monitor de preview", style="Panel.TLabel",
                  font=("Segoe UI", 12, "bold")).pack(side="left")
        self.preview_full = tk.StringVar(value="Ampliar vista")
        ttk.Button(self.preview_title, textvariable=self.preview_full, command=self.toggle_full).pack(side="right")
        self.canvas = tk.Canvas(self.preview_panel, bg="#111214", highlightthickness=0, height=380)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        self.canvas.bind("<Configure>", self.resized)
        self.canvas.bind("<Double-Button-1>", lambda _: self.toggle_full())

        transport = ttk.Frame(self.preview_panel, style="Panel.TFrame")
        transport.grid(row=2, column=0, sticky="ew", pady=(7, 5))
        self.play_text = tk.StringVar(value="Play")
        ttk.Button(transport, textvariable=self.play_text, command=self.play_pause).pack(side="left")
        ttk.Button(transport, text="Stop", command=self.stop).pack(side="left", padx=6)
        self.clock = ttk.Label(transport, text="00:00.00 / 00:00.00", style="Panel.TLabel")
        self.clock.pack(side="right")
        self.seek = ttk.Scale(transport, from_=0, to=1)
        self.seek.pack(side="left", fill="x", expand=True, padx=6)
        for event in ("<Button-1>", "<B1-Motion>", "<ButtonRelease-1>"):
            self.seek.bind(event, self.seek_event)
        ttk.Checkbutton(self.preview_panel, text="Ver subtítulos", variable=self.show_subs,
                        style="Classic.TCheckbutton", command=self.draw).grid(row=3, column=0, sticky="w", pady=(0, 5))
        self.sequence = ttk.Frame(self.preview_panel, style="Panel.TFrame")
        self.sequence.grid(row=4, column=0, sticky="ew")
        self.sequence.columnconfigure(0, weight=1)
        self.table = ttk.Treeview(self.sequence, columns=("start", "end", "image", "text"), show="headings", height=7)
        for key, title, width in (("start", "Inicio", 69), ("end", "Fin", 69),
                                  ("image", "Imagen", 200), ("text", "Subtítulo", 248)):
            self.table.heading(key, text=title)
            self.table.column(key, width=width, stretch=key in {"image", "text"})
        scrollbar = ttk.Scrollbar(self.sequence, command=self.table.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.grid(row=0, column=0, sticky="ew")
        self.table.bind("<Double-Button-1>", self.table_seek)

    def adjust_preview(self):
        self.save_settings()
        self.image_cache.clear()
        self.draw()

    def load_sequence(self, timed):
        self.ignore_manual_times = not timed
        self.use_names.set(timed)
        self.prepare()

    def example_csv(self):
        filename = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="ejemplo_tiempos.csv",
                                               filetypes=[("Archivo de tiempos CSV", "*.csv")])
        if filename:
            with Path(filename).open("w", newline="", encoding="utf-8-sig") as stream:
                writer = csv.writer(stream)
                writer.writerow(("imagen", "inicio", "fin", "texto"))
                writer.writerows((("01.png", 0, 3, "Primera frase"), ("02.png", 3, 6, "Segunda frase")))
            self.status.configure(text="CSV de ejemplo guardado.")

    def save_timeline(self):
        if not self.scenes:
            self.status.configure(text="Carga una secuencia primero.")
            return
        filename = filedialog.asksaveasfilename(defaultextension=".json", initialfile="tiempos.json",
                                               filetypes=[("Archivo de tiempos JSON", "*.json")])
        if filename:
            rows = [{"imagen": scene.image_path.name if scene.image_path else "",
                     "inicio": round(scene.start, 3), "fin": round(scene.end, 3), "texto": scene.text}
                    for scene in self.scenes]
            Path(filename).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
            self.status.configure(text="Línea de tiempo guardada.")

    def toggle_full(self):
        self.full = not self.full
        if self.full:
            self.controls.grid_remove()
            self.sequence.grid_remove()
            self.title_bar.pack_forget()
            self.work_bar.pack_forget()
            self.preview_panel.grid_configure(column=0, columnspan=2)
            self.preview_full.set("Salir de vista amplia")
            self.attributes("-fullscreen", True)
        else:
            self.attributes("-fullscreen", False)
            self.preview_panel.grid_configure(column=1, columnspan=1)
            self.controls.grid()
            self.sequence.grid()
            self.title_bar.pack(fill="x", pady=(0, 9), before=self.main_area)
            self.work_bar.pack(fill="x", pady=(0, 10), before=self.main_area)
            self.preview_full.set("Ampliar vista")


if __name__ == "__main__":
    ClassicPasarelaVideo().mainloop()
