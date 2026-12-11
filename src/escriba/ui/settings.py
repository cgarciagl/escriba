"""
Escriba — Ventana de Configuración modular por pestañas (IA / Asistente / Acciones / Lanzador / Captura / General).
"""

from __future__ import annotations

import threading
import tkinter as tk
from typing import TYPE_CHECKING

import ttkbootstrap as tb
from ttkbootstrap.constants import BOTH, BOTTOM, LEFT, RIGHT, W, X

from escriba.core.config import tr
from escriba.core.constants import (
    APP_NAME,
    APP_VERSION,
)
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_ACCENT_FG,
    _FM_ACCENT_TEXT,
    _FM_BADGE,
    _FM_BG,
    _FM_BORDER,
    _FM_CARD,
    _FM_HOVER,
    _FM_MUTED,
    _FM_SEP,
    _FM_SUCCESS,
    _FM_TEXT,
    _FM_WARNING,
    MONO_FONT,
    UI_FONT,
    apply_dark_style,
    center_window,
)
from escriba.ui.settings_actions import ActionsTabMixin, _mode_labels, open_in_editor  # noqa: F401
from escriba.ui.settings_ai import AiTabMixin
from escriba.ui.settings_dialogs import LauncherDialogsMixin
from escriba.ui.settings_general import GeneralTabMixin
from escriba.ui.settings_modules import ModuleTabsMixin, resolve_hotkey_conflicts  # noqa: F401

if TYPE_CHECKING:
    from escriba.app import EscribaApp

_WARN = _FM_WARNING


class ConfigWindow(AiTabMixin, ModuleTabsMixin, ActionsTabMixin, LauncherDialogsMixin, GeneralTabMixin):
    """Ventana de configuración organizada por pestañas y por módulo."""

    WIDTH, HEIGHT = 780, 680

    def __init__(self, app: EscribaApp):
        self.app = app
        self.window = None
        self._actions_dirty = False

    # ── Helpers de maquetación ──────────────────────────────
    @staticmethod
    def _title(parent, text: str, pady=(0, 6), bg: str = _FM_BG):
        tk.Label(parent, text=text, font=(UI_FONT, 10, "bold"),
                 bg=bg, fg=_FM_TEXT).pack(anchor=W, pady=pady)

    @staticmethod
    def _hint(parent, text: str, pady=(0, 10), bg: str = _FM_BG, wrap: int = 580) -> tk.Label:
        lbl = tk.Label(parent, text=text, font=(UI_FONT, 8), bg=bg,
                       fg=_FM_MUTED, wraplength=wrap, justify=LEFT)
        lbl.pack(anchor=W, pady=pady)
        return lbl

    def _tab(self, notebook, text: str) -> tk.Frame:
        """Crea una pestaña desplazable para que el contenido sobreviva a ventanas compactas."""
        tab = tk.Frame(notebook, bg=_FM_BG)
        canvas = tk.Canvas(tab, bg=_FM_BG, highlightthickness=0, bd=0, yscrollincrement=18)
        scrollbar = tb.Scrollbar(tab, orient="vertical", command=canvas.yview, bootstyle="secondary-round")
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=RIGHT, fill="y")
        canvas.pack(side=LEFT, fill=BOTH, expand=True)

        content = tk.Frame(canvas, bg=_FM_BG, padx=16, pady=14)
        content_window = canvas.create_window((0, 0), window=content, anchor="nw")

        def _sync_scroll_region(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _sync_content_width(event):
            canvas.itemconfigure(content_window, width=event.width)
            _sync_scroll_region()

        content.bind("<Configure>", _sync_scroll_region)
        canvas.bind("<Configure>", _sync_content_width)
        self._tab_scrollables.append({"tab": tab, "canvas": canvas, "content": content, "scrollbar": scrollbar})
        notebook.add(tab, text=f"  {text}  ")
        return content

    @staticmethod
    def _card(
        parent,
        title: str,
        subtitle: str | None = None,
        with_badge: bool = False,
        pady=(0, 10),
    ):
        """Crea una tarjeta elevada (`_FM_CARD`) con borde sutil y cabecera limpia."""
        card = tk.Frame(
            parent,
            bg=_FM_CARD,
            highlightbackground=_FM_SEP,
            highlightcolor=_FM_SEP,
            highlightthickness=1,
            padx=16,
            pady=12,
        )
        card.pack(fill=X, pady=pady)

        hdr = tk.Frame(card, bg=_FM_CARD)
        hdr.pack(fill=X, pady=(0, 4 if subtitle else 8))
        tk.Label(
            hdr, text=title, font=(UI_FONT, 10, "bold"), bg=_FM_CARD, fg=_FM_TEXT
        ).pack(side=LEFT)

        badge_lbl = None
        if with_badge:
            badge_lbl = tk.Label(
                hdr,
                text="",
                font=(UI_FONT, 8, "bold"),
                bg=_FM_BADGE,
                fg=_FM_SUCCESS,
                padx=8,
                pady=2,
            )
            badge_lbl.pack(side=RIGHT)

        if subtitle:
            tk.Label(
                card,
                text=subtitle,
                font=(UI_FONT, 8),
                bg=_FM_CARD,
                fg=_FM_MUTED,
                wraplength=590,
                justify=LEFT,
            ).pack(anchor=W, pady=(0, 8))

        if with_badge:
            return card, badge_lbl
        return card

    @staticmethod
    def _field_row(parent, label: str, width: int = 18, pady=(0, 8), bg: str = _FM_CARD) -> tk.Frame:
        row = tk.Frame(parent, bg=bg)
        row.pack(fill=X, pady=pady)
        tk.Label(
            row, text=label, width=width, anchor=W,
            font=(UI_FONT, 9), bg=bg, fg=_FM_MUTED,
        ).pack(side=LEFT)
        return row

    @staticmethod
    def _secret_row(parent, var: tk.StringVar, font_size: int = 10, bg: str = _FM_CARD) -> tb.Entry:
        row = tk.Frame(parent, bg=bg)
        row.pack(fill=X, pady=(0, 4))
        entry = tb.Entry(row, textvariable=var, show="•",
                         font=(MONO_FONT, font_size), style="Escriba.TEntry")
        entry.pack(side=LEFT, fill=X, expand=True, ipady=3, padx=(0, 6))

        def toggle():
            showing = entry.cget("show") == ""
            entry.configure(show="•" if showing else "")
            btn.configure(text="👁" if showing else "🙈")

        btn_style = "Card.Escriba.TButton" if bg == _FM_CARD else "Escriba.TButton"
        btn = tb.Button(row, text="👁", style=btn_style, width=3, command=toggle)
        btn.pack(side=LEFT, ipady=1)
        return entry

    # ── Construcción ────────────────────────────────────────
    def show(self, welcome: bool = False):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            self.window.focus_force()
            if welcome:
                self._show_welcome_guide()
            return

        win = tb.Toplevel(self.app.root)
        win.title(tr("config.title", app=APP_NAME))
        win.resizable(True, True)
        win.attributes("-topmost", True)
        apply_dark_style(win)
        center_window(win, self.WIDTH, self.HEIGHT)
        win.minsize(600, 480)
        self.window = win
        self._tab_scrollables = []
        self._settings_dirty = False
        self._settings_tracking_suspended = False
        self._settings_trace_tokens = []

        # Estilos sobre fondo base (_FM_BG) y sobre tarjetas (_FM_CARD)
        style = tb.Style()
        for name in ("warning.TCheckbutton", "warning.TRadiobutton"):
            style.configure(name, background=_FM_BG, foreground=_FM_TEXT, font=(UI_FONT, 9))
            style.map(name, background=[("active", _FM_BG)])
            card_style = f"Card.{name}"
            style.configure(card_style, background=_FM_CARD, foreground=_FM_TEXT, font=(UI_FONT, 9))
            style.map(
                card_style,
                background=[("active", _FM_CARD), ("disabled", _FM_CARD)],
                foreground=[("disabled", _FM_MUTED)],
            )
        style.configure(
            "Card.Escriba.TButton",
            background=_FM_HOVER,
            foreground=_FM_TEXT,
            bordercolor=_FM_BORDER,
            lightcolor=_FM_BORDER,
            darkcolor=_FM_BORDER,
            focuscolor=_FM_BORDER,
            relief="solid",
            borderwidth=1,
            font=(UI_FONT, 9),
            padding=(10, 5),
        )
        style.map(
            "Card.Escriba.TButton",
            background=[("disabled", _FM_CARD), ("pressed", _FM_BG), ("active", _FM_BORDER)],
            foreground=[("disabled", _FM_MUTED), ("active", _FM_TEXT)],
            bordercolor=[("disabled", _FM_SEP), ("active", _FM_ACCENT)],
        )

        frame = tk.Frame(win, bg=_FM_BG, padx=20, pady=16)
        frame.pack(fill=BOTH, expand=True)

        # ── Header ──────────────────────────────────────────
        hdr = tk.Frame(frame, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 12))
        badge = tk.Frame(hdr, bg=_FM_ACCENT, padx=10, pady=7)
        badge.pack(side=LEFT, padx=(0, 12))
        tk.Label(badge, text="⚡︎", font=(UI_FONT, 15, "bold"),
                 bg=_FM_ACCENT, fg=_FM_ACCENT_FG).pack()
        title_col = tk.Frame(hdr, bg=_FM_BG)
        title_col.pack(side=LEFT)
        tk.Label(title_col, text=APP_NAME,
                 font=(UI_FONT, 14, "bold"), bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tk.Label(title_col, text=tr("config.subtitle"),
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)

        ver_pill = tk.Frame(
            hdr, bg=_FM_BADGE, highlightbackground=_FM_SEP, highlightthickness=1, padx=10, pady=4
        )
        ver_pill.pack(side=RIGHT, anchor="center")
        tk.Label(
            ver_pill, text=f"v{APP_VERSION}", font=(MONO_FONT, 8, "bold"),
            bg=_FM_BADGE, fg=_FM_MUTED,
        ).pack()

        # ── Pie: separador + botones (primero para no recortarse) + estado ──
        footer_wrap = tk.Frame(frame, bg=_FM_BG)
        footer_wrap.pack(side=BOTTOM, fill=X, pady=(10, 0))
        tk.Frame(footer_wrap, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 10))
        footer = tk.Frame(footer_wrap, bg=_FM_BG)
        footer.pack(fill=X)

        tb.Button(
            footer, text=tr("config.save_close"), bootstyle="warning",
            width=20, command=self._save,
        ).pack(side=RIGHT)
        tb.Button(
            footer, text=tr("common.cancel"), style="Card.Escriba.TButton",
            command=self._close,
        ).pack(side=RIGHT, padx=(0, 8))

        self.status_var = tk.StringVar()
        self.status_lbl = tk.Label(
            footer, textvariable=self.status_var, font=(UI_FONT, 9),
            wraplength=330, justify=LEFT, bg=_FM_BG, fg=_FM_MUTED,
        )
        self.status_lbl.pack(side=LEFT, fill=X, expand=True, padx=(0, 12))

        # ── Pestañas por módulo ─────────────────────────────
        notebook = tb.Notebook(frame, style="Escriba.TNotebook")
        notebook.pack(fill=BOTH, expand=True)
        self.notebook = notebook

        self._build_ai_tab(self._tab(notebook, tr("config.tab_ai")))
        self._build_assistant_tab(self._tab(notebook, tr("config.tab_assistant")))
        self._build_actions_tab(self._tab(notebook, tr("config.tab_actions")))
        self._build_launcher_tab(self._tab(notebook, tr("config.tab_launcher")))
        self._build_capture_tab(self._tab(notebook, tr("config.tab_capture")))
        self._build_general_tab(self._tab(notebook, tr("config.tab_general")))
        self._track_settings_changes()
        # La rueda se escucha en la ventana (todos sus widgets la heredan por bindtags)
        # para desplazar la pestaña bajo el cursor, sin usar bind_all.
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            win.bind(seq, self._on_settings_wheel, add="+")

        self.key_entry.focus_set()
        if welcome:
            self._status(tr("config.welcome"), _FM_ACCENT_TEXT)
            self._show_welcome_guide()

        def _on_return(event):
            wclass = event.widget.winfo_class() if event and event.widget else ""
            if wclass not in ("TButton", "Button", "TCombobox", "Text"):
                self._save()

        win.bind("<Return>", _on_return)
        win.bind("<Escape>", lambda e: self._close())
        win.protocol("WM_DELETE_WINDOW", self._close)

        if self.api_key_var.get().strip():
            threading.Thread(
                target=self._async_fetch_models,
                args=(self.api_key_var.get().strip(),),
                daemon=True,
            ).start()

    # ── Estado ──────────────────────────────────────────────
    def _track_settings_changes(self):
        """Detecta cambios en las variables editables sin marcar la carga inicial como modificación."""
        seen = set()
        for value in self.__dict__.values():
            if (
                not isinstance(value, tk.Variable)
                or value is self.status_var
                or id(value) in seen
            ):
                continue
            seen.add(id(value))
            token = value.trace_add("write", self._mark_settings_dirty)
            self._settings_trace_tokens.append((value, token))

    # Widgets que ya usan la rueda (listas, texto, combos): no se desplaza la pestaña.
    _WHEEL_OWN_CLASSES = frozenset({
        "Text", "Listbox", "Treeview", "TCombobox", "Spinbox", "TSpinbox", "Scale", "TScale",
    })

    def _on_settings_wheel(self, event):
        """Desplaza con la rueda la pestaña que está bajo el cursor."""
        widget = getattr(event, "widget", None)
        if not isinstance(widget, tk.Misc):
            return None  # p. ej. el desplegable interno de un Combobox
        try:
            if widget.winfo_class() in self._WHEEL_OWN_CLASSES:
                return None
        except tk.TclError:
            return None
        canvases = {str(item["canvas"]): item["canvas"] for item in getattr(self, "_tab_scrollables", [])}
        canvas = None
        current = widget
        while current is not None:
            canvas = canvases.get(str(current))
            if canvas is not None:
                break
            current = getattr(current, "master", None)
        if canvas is None:
            return None
        first, last = canvas.yview()
        if first <= 0.0 and last >= 1.0:
            return None  # todo el contenido cabe: nada que desplazar
        num = getattr(event, "num", None)
        if num == 4:
            steps = -1
        elif num == 5:
            steps = 1
        else:
            delta = int(getattr(event, "delta", 0) or 0)
            if not delta:
                return None
            # Windows: múltiplos de 120 por muesca; macOS: valores pequeños por evento.
            notches = max(1, abs(delta) // 120)
            steps = (-1 if delta > 0 else 1) * (3 * notches if abs(delta) >= 120 else 1)
        canvas.yview_scroll(steps, "units")
        return "break"

    def _mark_settings_dirty(self, *_args):
        if not self._alive() or self._settings_tracking_suspended or self._settings_dirty:
            return
        self._settings_dirty = True
        self._status(tr("config.unsaved_changes"), _WARN)

    def _clear_settings_dirty(self):
        self._settings_dirty = False

    def _status(self, text: str, color: str = _FM_MUTED):
        self.status_var.set(text)
        self.status_lbl.configure(fg=color)

    def _show_welcome_guide(self):
        """Abre una guía breve de configuración que también puede reabrirse desde General."""
        if not self._alive():
            return
        current = getattr(self, "_welcome_window", None)
        if current and current.winfo_exists():
            current.lift()
            current.focus_force()
            return

        guide = tb.Toplevel(self.window)
        guide.title(tr("config.setup_guide_title"))
        guide.transient(self.window)
        guide.resizable(False, False)
        apply_dark_style(guide)
        center_window(guide, 520, 410)
        self._welcome_window = guide

        body = tk.Frame(guide, bg=_FM_BG, padx=24, pady=20)
        body.pack(fill=BOTH, expand=True)
        tk.Label(
            body, text=tr("config.setup_guide_title"),
            font=(UI_FONT, 14, "bold"), bg=_FM_BG, fg=_FM_TEXT,
        ).pack(anchor=W, pady=(0, 6))
        tk.Label(
            body, text=tr("config.setup_guide_intro"),
            font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED,
            wraplength=460, justify=LEFT,
        ).pack(anchor=W, pady=(0, 14))

        for key in (
            "config.setup_guide_step1",
            "config.setup_guide_step2",
            "config.setup_guide_step3",
            "config.setup_guide_step4",
        ):
            tk.Label(
                body, text=tr(key), font=(UI_FONT, 9),
                bg=_FM_CARD, fg=_FM_TEXT, padx=12, pady=9,
                wraplength=440, justify=LEFT,
            ).pack(fill=X, pady=(0, 7))

        tk.Label(
            body, text=tr("config.setup_guide_footer"),
            font=(UI_FONT, 8), bg=_FM_BG, fg=_FM_MUTED,
            wraplength=460, justify=LEFT,
        ).pack(anchor=W, pady=(2, 12))

        actions = tk.Frame(body, bg=_FM_BG)
        actions.pack(fill=X)

        def close_guide():
            if guide.winfo_exists():
                guide.destroy()
            self._welcome_window = None

        def open_ai_settings():
            close_guide()
            if self._alive():
                self.notebook.select(0)
                self.key_entry.focus_set()

        tb.Button(
            actions, text=tr("config.setup_guide_ai"),
            bootstyle="warning", command=open_ai_settings,
        ).pack(side=RIGHT)
        tb.Button(
            actions, text=tr("config.setup_guide_close"),
            style="Card.Escriba.TButton", command=close_guide,
        ).pack(side=RIGHT, padx=(0, 8))
        guide.protocol("WM_DELETE_WINDOW", close_guide)

    def _close_welcome_guide(self):
        guide = getattr(self, "_welcome_window", None)
        if guide and guide.winfo_exists():
            guide.destroy()
        self._welcome_window = None

    def _alive(self) -> bool:
        return bool(self.window and self.window.winfo_exists())

    # ── Guardar ─────────────────────────────────────────────
    def _save(self):
        """Valida y guarda cada pestaña; cada mixin persiste sus propios valores."""
        ok, note = self._validate_ai_settings()
        if not ok:
            return
        actions_note = self._save_pending_actions()
        if actions_note is None:
            return
        note += actions_note

        self._apply_language()
        if not self._save_ai_settings():
            return
        self._save_assistant_settings()
        note += self._save_module_settings()
        if not self._save_general_settings():
            return

        self._clear_settings_dirty()
        if note:
            self._status(tr("config.saved_warn") + note, _WARN)
            return  # se deja abierta para que el aviso se pueda leer
        self._status(tr("config.saved_ok"), _FM_ACCENT_TEXT)
        self.window.after(900, self._close)

    def _close(self):
        if self._alive():
            self.window.destroy()
        self.window = None
