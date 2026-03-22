"""
app_desktop.py — Interfaz gráfica de escritorio (tkinter)
==========================================================
Punto de entrada principal para Windows/Mac/Linux.
Ejecutar: python app_desktop.py
"""

import csv
import threading
import tkinter as tk
from collections import Counter
from tkinter import filedialog, messagebox, ttk

from src.scraper import extract_comments


class App(tk.Tk):
    # ── Paleta de colores ─────────────────────

    BG = "#1a1a2e"
    BG_SECONDARY = "#16213e"
    FG = "#e0e0e0"
    FG_DIM = "#888888"
    ENTRY_BG = "#0f3460"
    BTN_BG = "#e94560"
    BTN_FG = "#ffffff"
    TREEVIEW_BG = "#16213e"
    TREEVIEW_FG = "#e0e0e0"
    TREEVIEW_SELECTED = "#e94560"
    HEADER_BG = "#0f3460"

    def __init__(self):
        super().__init__()
        self.title("YouTube Comment Scraper")
        self.geometry("820x620")
        self.minsize(650, 480)
        self.configure(bg=self.BG)
        self.resizable(True, True)

        self._sort_reverse = False
        self._current_data: Counter = Counter()
        self._stop_event = threading.Event()

        self._build_styles()
        self._build_ui()

    # ── Estilos ───────────────────────────────

    def _build_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure(".", background=self.BG, foreground=self.FG, fieldbackground=self.ENTRY_BG)
        style.configure("TFrame", background=self.BG)
        style.configure("TLabel", background=self.BG, foreground=self.FG, font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"), foreground=self.BTN_BG)
        style.configure("Status.TLabel", font=("Segoe UI", 9), foreground=self.FG_DIM)

        style.configure("Accent.TButton",
                        background=self.BTN_BG, foreground=self.BTN_FG,
                        font=("Segoe UI", 10, "bold"), padding=(16, 8))
        style.map("Accent.TButton",
                  background=[("active", "#c73750"), ("disabled", "#555555")])

        style.configure("Stop.TButton",
                        background="#c0392b", foreground=self.BTN_FG,
                        font=("Segoe UI", 10, "bold"), padding=(16, 8))
        style.map("Stop.TButton",
                  background=[("active", "#a93226"), ("disabled", "#555555")])

        style.configure("Export.TButton",
                        background=self.HEADER_BG, foreground=self.BTN_FG,
                        font=("Segoe UI", 9), padding=(12, 6))
        style.map("Export.TButton",
                  background=[("active", "#1a5276")])

        style.configure("Treeview",
                        background=self.TREEVIEW_BG,
                        foreground=self.TREEVIEW_FG,
                        fieldbackground=self.TREEVIEW_BG,
                        rowheight=28,
                        font=("Segoe UI", 10))
        style.configure("Treeview.Heading",
                        background=self.HEADER_BG,
                        foreground="#ffffff",
                        font=("Segoe UI", 10, "bold"),
                        padding=6)
        style.map("Treeview",
                  background=[("selected", self.TREEVIEW_SELECTED)],
                  foreground=[("selected", "#ffffff")])
        style.map("Treeview.Heading",
                  background=[("active", "#1a5276")])

        style.configure("Horizontal.TProgressbar",
                        troughcolor=self.BG_SECONDARY,
                        background=self.BTN_BG,
                        thickness=6)

    # ── Widgets ───────────────────────────────

    def _build_ui(self):
        main = ttk.Frame(self, padding=20)
        main.pack(fill=tk.BOTH, expand=True)

        # Título
        ttk.Label(main, text="🎬  YouTube Comment Scraper", style="Title.TLabel").pack(anchor="w")
        ttk.Label(main, text="Analiza los comentarios de un video sin API Key",
                  style="Status.TLabel").pack(anchor="w", pady=(0, 14))

        # Barra de entrada
        input_frame = ttk.Frame(main)
        input_frame.pack(fill=tk.X)

        self.url_var = tk.StringVar()
        self.url_entry = tk.Entry(
            input_frame,
            textvariable=self.url_var,
            font=("Segoe UI", 11),
            bg=self.ENTRY_BG, fg=self.FG,
            insertbackground=self.FG,
            relief="flat", bd=0,
            highlightthickness=2,
            highlightcolor=self.BTN_BG,
            highlightbackground=self.BG_SECONDARY,
        )
        self.url_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=8, padx=(0, 10))
        self.url_entry.bind("<Return>", lambda _: self._on_analyze())

        self._set_placeholder()
        self.url_entry.bind("<FocusIn>", self._clear_placeholder)
        self.url_entry.bind("<FocusOut>", self._restore_placeholder)

        self.btn_analyze = ttk.Button(input_frame, text="▶  Analizar",
                                      style="Accent.TButton", command=self._on_analyze)
        self.btn_analyze.pack(side=tk.RIGHT)

        self.btn_stop = ttk.Button(input_frame, text="⏹  Detener",
                                   style="Stop.TButton", command=self._on_stop)

        # Progress bar
        self.progress = ttk.Progressbar(main, mode="indeterminate", style="Horizontal.TProgressbar")
        self.progress.pack(fill=tk.X, pady=(10, 0))

        # Status
        self.status_var = tk.StringVar(value="Ingresa la URL de un video de YouTube para comenzar.")
        ttk.Label(main, textvariable=self.status_var, style="Status.TLabel").pack(anchor="w", pady=(4, 8))

        # Tabla de resultados
        tree_frame = ttk.Frame(main)
        tree_frame.pack(fill=tk.BOTH, expand=True)

        columns = ("rank", "user", "count")
        self.tree = ttk.Treeview(tree_frame, columns=columns, show="headings", selectmode="browse")

        self.tree.heading("rank", text="#")
        self.tree.heading("user", text="Usuario", command=lambda: self._sort_by("user"))
        self.tree.heading("count", text="Comentarios", command=lambda: self._sort_by("count"))

        self.tree.column("rank", width=50, minwidth=40, anchor="center", stretch=False)
        self.tree.column("user", width=420, minwidth=200, anchor="w")
        self.tree.column("count", width=120, minwidth=80, anchor="center", stretch=False)

        scrollbar = ttk.Scrollbar(tree_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # Botón exportar
        bottom = ttk.Frame(main)
        bottom.pack(fill=tk.X, pady=(10, 0))

        self.btn_export = ttk.Button(bottom, text="📄  Exportar CSV",
                                     style="Export.TButton", command=self._on_export,
                                     state="disabled")
        self.btn_export.pack(side=tk.RIGHT)

    # ── Placeholder ───────────────────────────

    def _set_placeholder(self):
        if not self.url_var.get():
            self.url_entry.insert(0, "https://www.youtube.com/watch?v=...")
            self.url_entry.config(fg=self.FG_DIM)

    def _clear_placeholder(self, _event=None):
        if self.url_entry.get() == "https://www.youtube.com/watch?v=...":
            self.url_entry.delete(0, tk.END)
            self.url_entry.config(fg=self.FG)

    def _restore_placeholder(self, _event=None):
        if not self.url_entry.get().strip():
            self._set_placeholder()

    # ── Acciones ──────────────────────────────

    def _on_analyze(self):
        url = self.url_var.get().strip()
        if not url or url == "https://www.youtube.com/watch?v=...":
            messagebox.showwarning("URL vacía", "Por favor, ingresa la URL de un video de YouTube.")
            return

        for item in self.tree.get_children():
            self.tree.delete(item)

        self._stop_event.clear()
        self.btn_analyze.pack_forget()
        self.btn_stop.pack(side=tk.RIGHT)
        self.btn_export.configure(state="disabled")
        self.progress.start(12)
        self.status_var.set("⏳  Extrayendo comentarios… esto puede tardar unos minutos.")

        thread = threading.Thread(target=self._run_extraction, args=(url,), daemon=True)
        thread.start()

    def _on_stop(self):
        self._stop_event.set()
        self.status_var.set("⏹  Deteniendo extracción…")

    def _update_progress(self, count: int):
        self.after(0, lambda: self.status_var.set(
            f"⏳  Extrayendo comentarios… {count:,} encontrados hasta ahora."))

    def _run_extraction(self, url: str):
        try:
            counter, total = extract_comments(
                url,
                progress_callback=self._update_progress,
                stop_event=self._stop_event,
            )
            self.after(0, self._display_results, counter, total)
        except Exception as e:
            self.after(0, self._display_error, str(e))

    def _display_results(self, counter: Counter, total: int):
        self.progress.stop()
        self._current_data = counter
        self.btn_stop.pack_forget()
        self.btn_analyze.pack(side=tk.RIGHT)

        if not counter:
            self.status_var.set("⚠️  No se encontraron comentarios en este video.")
            self.btn_analyze.configure(state="normal")
            return

        self._populate_table(counter.most_common())

        users = len(counter)
        stopped_msg = " (detenido por el usuario)" if self._stop_event.is_set() else ""
        self.status_var.set(f"✅  {total:,} comentarios de {users:,} usuarios únicos{stopped_msg}.")
        self.btn_analyze.configure(state="normal")
        self.btn_export.configure(state="normal")

    def _display_error(self, error_msg: str):
        self.progress.stop()
        self.btn_stop.pack_forget()
        self.btn_analyze.pack(side=tk.RIGHT)
        self.status_var.set("❌  Error al extraer comentarios.")
        self.btn_analyze.configure(state="normal")
        messagebox.showerror("Error", f"No se pudieron extraer los comentarios:\n\n{error_msg}")

    # ── Tabla ─────────────────────────────────

    def _populate_table(self, items: list[tuple[str, int]]):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for i, (user, count) in enumerate(items, start=1):
            tag = "even" if i % 2 == 0 else "odd"
            self.tree.insert("", tk.END, values=(i, user, count), tags=(tag,))

        self.tree.tag_configure("even", background=self.BG_SECONDARY)
        self.tree.tag_configure("odd", background=self.BG)

    def _sort_by(self, column: str):
        if not self._current_data:
            return
        self._sort_reverse = not self._sort_reverse
        items = list(self._current_data.items())
        if column == "count":
            items.sort(key=lambda x: x[1], reverse=not self._sort_reverse)
        else:
            items.sort(key=lambda x: x[0].lower(), reverse=self._sort_reverse)
        self._populate_table(items)

    # ── Exportar ──────────────────────────────

    def _on_export(self):
        if not self._current_data:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv")],
            title="Guardar resultados como CSV",
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["Usuario", "Comentarios"])
                for user, count in self._current_data.most_common():
                    writer.writerow([user, count])
            messagebox.showinfo("Exportado", f"Resultados guardados en:\n{path}")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el archivo:\n{e}")


if __name__ == "__main__":
    app = App()
    app.mainloop()
