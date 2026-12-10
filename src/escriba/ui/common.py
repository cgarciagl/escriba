"""
Escriba — Elementos comunes de la interfaz.

Paleta de colores, helpers de ventana y las ventanas pequeñas:
TooltipNotification, ThinkingWindow y SplashBanner.
"""

from __future__ import annotations

import tkinter as tk

import ttkbootstrap as tb
from ttkbootstrap.constants import *

import os
from types import MappingProxyType
from escriba.core.config import tr
from escriba.core.constants import APP_NAME, APP_VERSION, BASE_DIR, GITHUB_REPO, RESOURCE_DIR
from escriba.plataforma import IS_LINUX, IS_MAC, active_hotkey_label, clamp_to_area, monitor_workarea

# Fuentes del sistema (Segoe UI no existe en macOS ni en Linux)
if IS_MAC:
    UI_FONT, EMOJI_FONT, MONO_FONT = "Helvetica Neue", "Apple Color Emoji", "Menlo"
elif IS_LINUX:
    UI_FONT, EMOJI_FONT, MONO_FONT = "DejaVu Sans", "Noto Color Emoji", "DejaVu Sans Mono"
else:
    UI_FONT, EMOJI_FONT, MONO_FONT = "Segoe UI", "Segoe UI Emoji", "Consolas"


# ─────────────────────────────────────────────────────────────
# Paleta "Forja" (PyroStudio — grafito oscuro con acento de fuego)
# ─────────────────────────────────────────────────────────────
_FM_BG           = "#1b1e24"   # superficie principal (--pyro-surface)
_FM_CARD         = "#21252c"   # fondo botón/card (--pyro-raised)
_FM_HOVER        = "#272b34"   # hover de botón/fila (--pyro-hover)
_FM_ACCENT       = "#ff5c16"   # naranja fuego acento (--pyro-accent)
_FM_ACCENT_HOVER = "#ff7433"   # hover de acento (--pyro-accent-hover)
_FM_ACCENT_FG    = "#ffffff"   # texto sobre fondo acento (--pyro-accent-fg)
_FM_ACCENT_TEXT  = "#ff8a4c"   # acento legible en texto/enlaces (--pyro-accent-text)
_FM_TEXT         = "#e2e5ea"   # texto principal (--pyro-fg)
_FM_MUTED        = "#aab1bd"   # texto secundario (--pyro-fg-muted)
_FM_BADGE        = "#16181d"   # fondo profundo/badge (--pyro-canvas)
_FM_SEP          = "#2e333d"   # línea separadora (--pyro-line)
_FM_BORDER       = "#3c424e"   # borde de ventanas y controles (--pyro-line-strong)
_FM_DANGER       = "#f43f5e"   # peligro/error (--pyro-danger)
_FM_SUCCESS      = "#34d399"   # éxito (--pyro-success)
_FM_WARNING      = "#fbbf24"   # aviso (--pyro-warning)
_FM_INFO         = "#38bdf8"   # informativo (--pyro-info)
_FM_ACCENT_PRESSED = "#c84108" # acento presionado
_FM_DISABLED    = "#6b7280"   # texto y controles deshabilitados
_FM_DISABLED_BG = "#1b1e24"   # superficie deshabilitada

_STYLE_COLORS = {
    "info": _FM_INFO,
    "warning": _FM_WARNING,
    "danger": _FM_DANGER,
    "success": _FM_SUCCESS,
}


# ─────────────────────────────────────────────────────────────
# Sistema de diseño: tokens semánticos y escalas
# ─────────────────────────────────────────────────────────────
# Los nombres semánticos son la API nueva. Los alias _FM_* se mantienen
# para no romper los módulos que todavía están migrando gradualmente.
DESIGN_TOKENS = MappingProxyType({
    "color": MappingProxyType({
        "background": _FM_BG,
        "surface": _FM_CARD,
        "surface_hover": _FM_HOVER,
        "surface_deep": _FM_BADGE,
        "text": _FM_TEXT,
        "text_muted": _FM_MUTED,
        "text_disabled": _FM_DISABLED,
        "border": _FM_BORDER,
        "separator": _FM_SEP,
        "accent": _FM_ACCENT,
        "accent_hover": _FM_ACCENT_HOVER,
        "accent_pressed": _FM_ACCENT_PRESSED,
        "accent_text": _FM_ACCENT_FG,
        "accent_link": _FM_ACCENT_TEXT,
        "success": _FM_SUCCESS,
        "warning": _FM_WARNING,
        "danger": _FM_DANGER,
        "info": _FM_INFO,
        "disabled_surface": _FM_DISABLED_BG,
    }),
    "spacing": MappingProxyType({
        "none": 0, "xxs": 2, "xs": 4, "sm": 6, "md": 8,
        "lg": 12, "xl": 16, "2xl": 20, "3xl": 24, "4xl": 32,
    }),
    "typography": MappingProxyType({
        "caption": 8, "body": 9, "body_large": 10,
        "section": 11, "title": 14, "display": 16,
    }),
    "control": MappingProxyType({
        "compact_height": 28, "default_height": 34, "large_height": 40,
        "border_width": 1, "focus_border_width": 2,
    }),
})


def design_token(group: str, name: str):
    """Obtiene un token semántico; KeyError señala nombres inválidos."""
    return DESIGN_TOKENS[group][name]


def create_action_button(
    parent,
    text: str,
    command,
    variant: str = "secondary",
    **kwargs,
):
    """Crea un botón ttk con estilo compartido y foco de teclado habilitado."""
    if variant not in ("primary", "secondary"):
        raise ValueError(f"Variante de botón no soportada: {variant}")
    kwargs.setdefault("takefocus", True)
    if variant == "primary":
        # ttkbootstrap ya proporciona el estilo warning; no dependemos de un
        # estilo Escriba.Primary.TButton que no está registrado globalmente.
        kwargs.setdefault("bootstyle", "warning")
    else:
        kwargs.setdefault("style", "Escriba.TButton")
    return tb.Button(parent, text=text, command=command, **kwargs)


def create_section_label(parent, text: str, **kwargs):
    """Crea una etiqueta de sección con la jerarquía tipográfica común."""
    kwargs.setdefault("takefocus", False)
    return tb.Label(parent, text=text, style="Escriba.Section.TLabel", **kwargs)


def create_status_label(parent, text: str, state: str = "info", **kwargs):
    """Crea una etiqueta de estado semántica (info/success/warning/danger)."""
    styles = {
        "info": "Escriba.Status.Info.TLabel",
        "success": "Escriba.Status.Success.TLabel",
        "warning": "Escriba.Status.Warning.TLabel",
        "danger": "Escriba.Status.Danger.TLabel",
    }
    try:
        style = styles[state]
    except KeyError as exc:
        raise ValueError(f"Estado de interfaz no soportado: {state}") from exc
    kwargs.setdefault("takefocus", False)
    return tb.Label(parent, text=text, style=style, **kwargs)


# ─────────────────────────────────────────────────────────────
# Helpers de UI
# ─────────────────────────────────────────────────────────────
def fade_window(window, target: float, step: float, interval: int = 18, on_done=None):
    """Anima alpha de una ventana hacia target."""
    if not window or not window.winfo_exists():
        return
    try:
        current = float(window.attributes("-alpha"))
        if step > 0:
            new_alpha = min(current + step, target)
        else:
            new_alpha = max(current + step, target)
        window.attributes("-alpha", new_alpha)
        if (step > 0 and new_alpha < target) or (step < 0 and new_alpha > target):
            window.after(interval, fade_window, window, target, step, interval, on_done)
        elif on_done:
            on_done()
    except Exception:
        pass


def position_bottom_right(window, margin_x=22, margin_y=110):
    """Posiciona la ventana en la esquina inferior derecha (DRY)."""
    window.update_idletasks()
    sw = window.winfo_screenwidth()
    sh = window.winfo_screenheight()
    w = window.winfo_reqwidth()
    h = window.winfo_reqheight()
    window.geometry(f"+{sw - w - margin_x}+{sh - h - margin_y}")


def apply_dark_style(window):
    """Fondo y colores por defecto de las ventanas con la paleta _FM_*."""
    window.configure(bg=_FM_BG)
    window.option_add('*Label.foreground', _FM_TEXT, 'userDefault')
    window.option_add('*Label.background', _FM_BG, 'userDefault')
    window.option_add('*Frame.background', _FM_BG, 'userDefault')
    if hasattr(window, "iconbitmap"):
        search_dirs = (RESOURCE_DIR,) if RESOURCE_DIR == BASE_DIR else (RESOURCE_DIR, BASE_DIR)
        for directory in search_dirs:
            ico_path = os.path.join(directory, "escriba.ico")
            if os.path.exists(ico_path):
                try:
                    window.iconbitmap(ico_path)
                    break
                except Exception:
                    pass


def scale_factor(widget) -> float:
    """Factor de escala de la pantalla (1.0 = 96 ppp; 1.5 con escalado al 150 %)."""
    try:
        return max(1.0, float(widget.winfo_fpixels("1i")) / 96.0)
    except Exception:
        return 1.0


def scaled(widget, pixels: int) -> int:
    """Convierte píxeles de diseño (a 96 ppp) a píxeles reales de la pantalla."""
    return int(round(pixels * scale_factor(widget)))


def center_window(window, width: int, height: int):
    """Fija el tamaño de la ventana (escalado por DPI) y la centra en la pantalla."""
    window.update_idletasks()
    width, height = scaled(window, width), scaled(window, height)
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    window.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 2}")


def place_near_pointer(window, offset: int = 14):
    """Coloca la ventana junto al puntero, sin salirse del monitor donde está."""
    window.update_idletasks()
    px, py = window.winfo_pointerx(), window.winfo_pointery()
    w, h = window.winfo_reqwidth(), window.winfo_reqheight()
    area = monitor_workarea(px, py) or (
        0, 0, window.winfo_screenwidth(), window.winfo_screenheight() - scaled(window, 40)
    )
    x, y = clamp_to_area(px + offset, py + offset, w, h, area)
    window.geometry(f"+{x}+{y}")


# ─────────────────────────────────────────────────────────────
# Tooltip / Notificación flotante
# ─────────────────────────────────────────────────────────────
class TooltipNotification:
    """Notificación flotante en la esquina inferior derecha.

    - Los avisos informativos desaparecen solos.
    - Los errores (style="danger") se quedan hasta que el usuario los cierra.
    - `action=("Texto del botón", callback)` añade un botón que lleva al arreglo.
    """

    def __init__(self, root: tb.Window):
        self.root   = root
        self.window = None

    def show(self, message: str, style: str = "info", duration: int | None = 3500,
             action: tuple[str, callable] | None = None):
        self.hide()
        if style == "danger":
            duration = None  # los errores no desaparecen solos

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.0)
        apply_dark_style(win)
        self.window = win

        color = _STYLE_COLORS.get(style, _FM_ACCENT)
        outer = tk.Frame(win, bg=color, padx=2, pady=2)
        outer.pack(fill=BOTH, expand=True)
        inner = tk.Frame(outer, bg=_FM_BG, padx=14, pady=10)
        inner.pack(fill=BOTH, expand=True)

        row = tk.Frame(inner, bg=_FM_BG)
        row.pack(fill=X)
        tk.Label(row, text=message, font=(UI_FONT, 10), bg=_FM_BG, fg=_FM_TEXT,
                 wraplength=scaled(win, 360), justify=LEFT).pack(side=LEFT, anchor=NW)
        close = tk.Label(row, text="✕", font=(UI_FONT, 10), bg=_FM_BG, fg=_FM_MUTED, cursor="hand2")
        close.pack(side=RIGHT, anchor=NE, padx=(10, 0))
        close.bind("<Button-1>", lambda e: self.hide())

        if action:
            label, callback = action

            def run_action():
                self.hide()
                callback()

            tb.Button(inner, text=label, bootstyle="warning-outline",
                      command=run_action).pack(anchor=E, pady=(10, 0))

        win.update_idletasks()
        position_bottom_right(win, margin_y=scaled(win, 110))
        fade_window(win, 0.97, 0.15)
        if duration:
            win.after(duration, lambda: fade_window(win, 0.0, -0.10, on_done=self.hide))

    def hide(self):
        if self.window and self.window.winfo_exists():
            self.window.destroy()
        self.window = None


# ─────────────────────────────────────────────────────────────
# Ventana de "Pensando…" con barra animada
# ─────────────────────────────────────────────────────────────
class ThinkingWindow:
    """Indicador de progreso mientras la IA trabaja, con botón para cancelar."""

    def __init__(self, root: tb.Window, label: str, on_cancel=None):
        self.root   = root
        self.window = None
        self._bar   = None
        self._label = None
        self._on_cancel = on_cancel
        self.root.after(0, self._show, label)

    def _show(self, label: str):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.0)
        apply_dark_style(win)
        self.window = win

        outer = tk.Frame(win, bg=_FM_ACCENT, padx=2, pady=2)
        outer.pack(fill=BOTH, expand=True)
        inner = tk.Frame(outer, bg=_FM_BG, padx=16, pady=12)
        inner.pack(fill=BOTH, expand=True)

        hdr = tk.Frame(inner, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 6))
        badge = tk.Frame(hdr, bg=_FM_ACCENT, padx=6, pady=4)
        badge.pack(side=LEFT, padx=(0, 8))
        tk.Label(badge, text="⚡︎", font=(UI_FONT, 10, "bold"),
                 bg=_FM_ACCENT, fg=_FM_ACCENT_FG).pack()
        tk.Label(hdr, text=APP_NAME, font=(UI_FONT, 10, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(side=LEFT)
        if self._on_cancel:
            cancel = tk.Label(hdr, text=tr("common.cancel"), font=(UI_FONT, 9, "underline"),
                              bg=_FM_BG, fg=_FM_MUTED, cursor="hand2")
            cancel.pack(side=RIGHT)
            cancel.bind("<Button-1>", lambda e: self.cancel())

        self._label = tk.Label(inner, text=label, font=(UI_FONT, 9),
                               bg=_FM_BG, fg=_FM_MUTED)
        self._label.pack(anchor=W, pady=(0, 10))

        bar = tb.Progressbar(inner, mode="indeterminate",
                             bootstyle="warning-striped", length=scaled(win, 260))
        bar.pack(fill=X)
        bar.start(10)
        self._bar = bar

        position_bottom_right(win)
        fade_window(win, 0.95, 0.15)

    def update_status(self, text: str):
        """Actualiza el texto descriptivo del progreso en el hilo principal."""
        def _update():
            if self._label and self.window and self.window.winfo_exists():
                self._label.config(text=text)
        self.root.after(0, _update)

    def cancel(self):
        if self._label and self.window and self.window.winfo_exists():
            self._label.config(text=tr("common.cancelling"))
        if self._on_cancel:
            self._on_cancel()

    def close(self):
        if self.window and self.window.winfo_exists():
            if self._bar:
                try:
                    self._bar.stop()
                except Exception:
                    pass
            self.window.destroy()
        self.window = None



# ─────────────────────────────────────────────────────────────
# Banner de bienvenida
# ─────────────────────────────────────────────────────────────
class SplashBanner:
    """Banner de bienvenida en la esquina inferior-derecha."""
    _HOLD_MS = 2800

    def __init__(self, root: tb.Window):
        self.root   = root
        self.window = None
        self.root.after(300, self._show)

    def _show(self):
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-alpha", 0.0)
        apply_dark_style(win)
        self.window = win

        outer = tk.Frame(win, bg=_FM_ACCENT, padx=2, pady=2)
        outer.pack(fill=BOTH, expand=True)
        inner = tk.Frame(outer, bg=_FM_BG, padx=18, pady=14)
        inner.pack(fill=BOTH, expand=True)

        hdr = tk.Frame(inner, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 10))
        badge = tk.Frame(hdr, bg=_FM_ACCENT, padx=12, pady=10)
        badge.pack(side=LEFT, padx=(0, 12))
        tk.Label(badge, text="⚡", font=(EMOJI_FONT, 18),
                 bg=_FM_ACCENT, fg=_FM_ACCENT_FG).pack()
        title_col = tk.Frame(hdr, bg=_FM_BG)
        title_col.pack(side=LEFT)
        tk.Label(title_col, text=APP_NAME,
                 font=(UI_FONT, 16, "bold"), bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tk.Label(title_col, text=tr("app.subtitle"),
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)

        tk.Frame(inner, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 10))

        hint_row = tk.Frame(inner, bg=_FM_BG)
        hint_row.pack(fill=X)
        tk.Label(hint_row, text=tr("common.shortcut_label"), font=(UI_FONT, 9),
                 bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        tk.Label(hint_row, text=active_hotkey_label(),
                 font=(MONO_FONT, 9, "bold"), bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=LEFT)

        position_bottom_right(win)
        fade_window(win, 0.95, 0.12)
        win.after(self._HOLD_MS, lambda: fade_window(win, 0.0, -0.07,
                  on_done=lambda: win.destroy() if win.winfo_exists() else None))


class AboutWindow:
    """Ventana "Acerca de": versión, atajo y enlace al repositorio."""

    WIDTH, HEIGHT = 380, 325
    REPO_URL = f"https://github.com/{GITHUB_REPO}"

    def __init__(self, root):
        self.root = root
        self.window = None

    def show(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            self.window.focus_force()
            return

        win = tb.Toplevel(self.root)
        win.title(tr("about.title", app=APP_NAME))
        win.resizable(False, False)
        win.attributes("-topmost", True)
        apply_dark_style(win)
        center_window(win, self.WIDTH, self.HEIGHT)
        self.window = win

        frame = tk.Frame(win, bg=_FM_BG, padx=24, pady=20)
        frame.pack(fill=BOTH, expand=True)

        hdr = tk.Frame(frame, bg=_FM_BG)
        hdr.pack(fill=X, pady=(0, 12))
        badge = tk.Frame(hdr, bg=_FM_ACCENT, padx=12, pady=10)
        badge.pack(side=LEFT, padx=(0, 14))
        tk.Label(badge, text="⚡︎", font=(UI_FONT, 18, "bold"),
                 bg=_FM_ACCENT, fg=_FM_ACCENT_FG).pack()
        title_col = tk.Frame(hdr, bg=_FM_BG)
        title_col.pack(side=LEFT)
        tk.Label(title_col, text=APP_NAME, font=(UI_FONT, 16, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tk.Label(title_col, text=tr("about.version", version=APP_VERSION), font=(UI_FONT, 9),
                 bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)

        tk.Frame(frame, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 12))

        tk.Label(frame, text=tr("about.desc"),
                 font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_TEXT,
                 wraplength=scaled(win, 320), justify=LEFT).pack(anchor=W, pady=(0, 10))

        author = tk.Frame(frame, bg=_FM_BG)
        author.pack(anchor=W, pady=(0, 6))
        tk.Label(author, text=tr("about.author"), font=(UI_FONT, 9),
                 bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        tk.Label(author, text="Carlos García Trujillo", font=(UI_FONT, 9, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(side=LEFT)

        row = tk.Frame(frame, bg=_FM_BG)
        row.pack(anchor=W, pady=(0, 6))
        tk.Label(row, text=tr("common.shortcut_label"), font=(UI_FONT, 9),
                 bg=_FM_BG, fg=_FM_MUTED).pack(side=LEFT)
        tk.Label(row, text=active_hotkey_label(), font=(MONO_FONT, 9, "bold"),
                 bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=LEFT)

        link = tk.Label(frame, text=self.REPO_URL, font=(UI_FONT, 9, "underline"),
                        bg=_FM_BG, fg=_FM_ACCENT_TEXT, cursor="hand2")
        link.pack(anchor=W)
        link.bind("<Button-1>", lambda e: self._open_repo())

        tb.Button(frame, text=tr("common.close"), style="Escriba.TButton",
                  command=win.destroy).pack(side=BOTTOM, anchor=E)
        win.bind("<Escape>", lambda e: win.destroy())
        win.focus_force()

    def _open_repo(self):
        import webbrowser
        webbrowser.open(self.REPO_URL)


class UpdateDialog:
    """Diálogo con notas de la versión nueva antes de descargar o abrir GitHub."""

    WIDTH, HEIGHT = 460, 360

    def __init__(self, root, info, on_confirm=None, can_install: bool = True):
        self.root = root
        self.info = info
        self.on_confirm = on_confirm
        self.can_install = can_install
        self.window = None

    def show(self):
        import webbrowser

        win = tb.Toplevel(self.root)
        win.title(tr("update.dialog_title", app=APP_NAME, version=self.info.version))
        win.resizable(False, False)
        win.attributes("-topmost", True)
        apply_dark_style(win)
        center_window(win, self.WIDTH, self.HEIGHT)
        self.window = win

        frame = tk.Frame(win, bg=_FM_BG, padx=20, pady=16)
        frame.pack(fill=BOTH, expand=True)

        tk.Label(
            frame,
            text=tr("update.dialog_header", app=APP_NAME, version=self.info.version),
            font=(UI_FONT, 13, "bold"), bg=_FM_BG, fg=_FM_TEXT,
        ).pack(anchor=W)
        tk.Label(
            frame,
            text=tr("update.installed_version", version=APP_VERSION),
            font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED,
        ).pack(anchor=W, pady=(2, 10))

        notes_box = tk.Frame(frame, bg=_FM_CARD, highlightthickness=1, highlightbackground=_FM_BORDER)
        notes_box.pack(fill=BOTH, expand=True, pady=(0, 12))
        txt = tk.Text(
            notes_box, wrap=tk.WORD, font=(UI_FONT, 9), relief="flat",
            bg=_FM_CARD, fg=_FM_TEXT, padx=10, pady=8,
        )
        txt.insert("1.0", self.info.release_notes or tr("update.no_notes"))
        txt.configure(state="disabled")
        scroll = tb.Scrollbar(notes_box, orient="vertical", command=txt.yview,
                              style="Escriba.Vertical.TScrollbar")
        txt.configure(yscrollcommand=scroll.set)
        scroll.pack(side=RIGHT, fill=Y)
        txt.pack(side=LEFT, fill=BOTH, expand=True)

        if not (self.can_install and self.on_confirm):
            tk.Label(
                frame,
                text=tr("update.cannot_install" if getattr(self.info, "asset_sha256", "") else "update.unverified",
                        app=APP_NAME),
                font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED,
                wraplength=scaled(win, self.WIDTH - 40), justify=LEFT,
            ).pack(anchor=W, pady=(0, 8))

        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(fill=X)

        def _install():
            win.destroy()
            if self.on_confirm:
                self.on_confirm()

        def _open_web():
            win.destroy()
            webbrowser.open(self.info.html_url)

        tb.Button(btns, text=tr("update.later"), style="Escriba.TButton",
                  command=win.destroy).pack(side=LEFT)
        tb.Button(btns, text=tr("update.view_github"), style="Escriba.TButton",
                  command=_open_web).pack(side=LEFT, padx=(6, 0))
        if self.can_install and self.on_confirm:
            tb.Button(btns, text=tr("update.install_restart"), bootstyle="warning",
                      command=_install).pack(side=RIGHT, ipady=2)

        win.bind("<Escape>", lambda e: win.destroy())
        win.focus_force()


# ─────────────────────────────────────────────────────────────
# Estilos ttk con la paleta "Forja" (PyroStudio)
# ─────────────────────────────────────────────────────────────
_FORJA_THEME_COLORS = {
    "primary": _FM_ACCENT,
    "secondary": _FM_BORDER,
    "success": _FM_SUCCESS,
    "info": _FM_INFO,
    "warning": _FM_ACCENT,
    "danger": _FM_DANGER,
    "light": _FM_TEXT,
    "dark": _FM_BADGE,
    "bg": _FM_BG,
    "fg": _FM_TEXT,
    "selectbg": _FM_BORDER,
    "selectfg": _FM_ACCENT_FG,
    "border": _FM_BORDER,
    "inputfg": _FM_TEXT,
    "inputbg": _FM_CARD,
    "active": _FM_HOVER,
}


def configure_styles(root):
    """Registra el tema 'forja' y los estilos 'Escriba.*'. Llamar una vez tras crear la raíz."""
    from ttkbootstrap.style import Bootstyle, ThemeDefinition

    # ttkbootstrap (>=1.20) sobrescribe bg/fg en widgets tk.* clásicos (Frame, Label, Text…)
    # justo después de __init__, borrando los colores explícitos de nuestra paleta _FM_*.
    # Los widgets ttk (Escriba.* y bootstyle="warning") siguen usando el tema 'forja'.
    Bootstyle.update_tk_widget_style = staticmethod(lambda _widget: None)

    style = tb.Style()
    if "forja" not in style.theme_names():
        style.register_theme(ThemeDefinition("forja", _FORJA_THEME_COLORS, "dark"))
    style.theme_use("forja")
    root.configure(bg=_FM_BG)

    flat = dict(bordercolor=_FM_BORDER, darkcolor=_FM_CARD, lightcolor=_FM_CARD, relief="flat")

    # Botón secundario
    style.configure("Escriba.TButton", background=_FM_CARD, foreground=_FM_TEXT,
                    focuscolor=_FM_ACCENT, padding=(10, 5), font=(UI_FONT, 9), **flat)
    style.map("Escriba.TButton",
              background=[("disabled", _FM_BG), ("pressed", _FM_HOVER), ("active", _FM_HOVER)],
              foreground=[("disabled", _FM_DISABLED)],
              bordercolor=[("disabled", _FM_SEP), ("active", _FM_ACCENT), ("focus", _FM_ACCENT)])

    # Acciones primarias y jerarquía tipográfica común
    style.configure("Escriba.Primary.TButton", background=_FM_ACCENT, foreground=_FM_ACCENT_FG,
                    focuscolor=_FM_ACCENT, padding=(12, 6), font=(UI_FONT, 9, "bold"),
                    bordercolor=_FM_ACCENT, darkcolor=_FM_ACCENT, lightcolor=_FM_ACCENT, relief="flat")
    style.map("Escriba.Primary.TButton",
              background=[("disabled", _FM_BG), ("pressed", _FM_ACCENT_PRESSED),
                          ("active", _FM_ACCENT_HOVER)],
              foreground=[("disabled", _FM_DISABLED)],
              bordercolor=[("disabled", _FM_SEP), ("focus", _FM_ACCENT_FG)])

    style.configure("Escriba.Section.TLabel", background=_FM_BG, foreground=_FM_TEXT,
                    font=(UI_FONT, 11, "bold"), padding=(0, 2))

    for state_name, state_color in _STYLE_COLORS.items():
        style.configure(f"Escriba.Status.{state_name.title()}.TLabel",
                        background=_FM_CARD, foreground=state_color,
                        font=(UI_FONT, 9), padding=(6, 3))

    # Selector segmentado (Resultado / Original)
    style.configure("Escriba.Toolbutton", background=_FM_CARD, foreground=_FM_MUTED,
                    padding=(12, 4), font=(UI_FONT, 9), **flat)
    style.map("Escriba.Toolbutton",
              background=[("selected", _FM_ACCENT), ("active", _FM_HOVER)],
              foreground=[("selected", _FM_ACCENT_FG), ("active", _FM_TEXT)])

    # Campos de texto y listas desplegables
    style.configure("Escriba.TEntry", fieldbackground=_FM_CARD, foreground=_FM_TEXT,
                    insertcolor=_FM_ACCENT, padding=6, bordercolor=_FM_BORDER,
                    lightcolor=_FM_BORDER, darkcolor=_FM_BORDER)
    style.map("Escriba.TEntry", bordercolor=[("focus", _FM_ACCENT)], lightcolor=[("focus", _FM_ACCENT)])
    style.configure("Escriba.TCombobox", fieldbackground=_FM_CARD, foreground=_FM_TEXT,
                    background=_FM_CARD, arrowcolor=_FM_MUTED, padding=5, insertcolor=_FM_ACCENT,
                    bordercolor=_FM_BORDER, lightcolor=_FM_BORDER, darkcolor=_FM_BORDER)
    style.map("Escriba.TCombobox",
              fieldbackground=[("readonly", _FM_CARD)], foreground=[("readonly", _FM_TEXT)],
              selectbackground=[("readonly", _FM_CARD)], selectforeground=[("readonly", _FM_TEXT)],
              bordercolor=[("focus", _FM_ACCENT)], lightcolor=[("focus", _FM_ACCENT)])
    root.option_add("*TCombobox*Listbox.background", _FM_CARD)
    root.option_add("*TCombobox*Listbox.foreground", _FM_TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", _FM_HOVER)
    root.option_add("*TCombobox*Listbox.selectForeground", _FM_ACCENT_TEXT)

    # Pestañas
    style.configure("Escriba.TNotebook", background=_FM_BG, bordercolor=_FM_BORDER,
                    lightcolor=_FM_BG, darkcolor=_FM_BG, tabmargins=(0, 0, 0, 0))
    style.configure("Escriba.TNotebook.Tab", background=_FM_BG, foreground=_FM_MUTED,
                    bordercolor=_FM_BORDER, lightcolor=_FM_BG, darkcolor=_FM_BG,
                    padding=(14, 6), font=(UI_FONT, 9))
    style.map("Escriba.TNotebook.Tab",
              background=[("selected", _FM_CARD), ("active", _FM_HOVER)],
              foreground=[("selected", _FM_ACCENT_TEXT), ("active", _FM_TEXT)])

    # Barra de desplazamiento
    style.configure("Escriba.Vertical.TScrollbar", troughcolor=_FM_CARD, background=_FM_BORDER,
                    bordercolor=_FM_CARD, lightcolor=_FM_BORDER, darkcolor=_FM_BORDER,
                    arrowcolor=_FM_MUTED, gripcount=0, relief="flat")
    style.map("Escriba.Vertical.TScrollbar", background=[("active", _FM_ACCENT)])
    style.configure("Escriba.Horizontal.TScrollbar", troughcolor=_FM_CARD, background=_FM_BORDER,
                    bordercolor=_FM_CARD, lightcolor=_FM_BORDER, darkcolor=_FM_BORDER,
                    arrowcolor=_FM_MUTED, gripcount=0, relief="flat")
    style.map("Escriba.Horizontal.TScrollbar", background=[("active", _FM_ACCENT)])

    # Casillas y opciones sobre el fondo de Escriba
    style.configure("Escriba.TRadiobutton", background=_FM_BG, foreground=_FM_TEXT,
                    indicatorcolor=_FM_CARD, font=(UI_FONT, 9))
    style.map("Escriba.TRadiobutton", indicatorcolor=[("selected", _FM_ACCENT)],
              background=[("active", _FM_BG)])
    style.configure("Escriba.TCheckbutton", background=_FM_BG, foreground=_FM_TEXT,
                    indicatorcolor=_FM_CARD, font=(UI_FONT, 9))
    style.map("Escriba.TCheckbutton", indicatorcolor=[("selected", _FM_ACCENT)],
              background=[("active", _FM_BG)])
