"""
Escriba — Editor de imágenes: construcción de la ventana, barras de herramientas y propiedades
(herramienta activa, color, grosor y tamaño de fuente).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser

import ttkbootstrap as tb
from PIL import ImageTk
from ttkbootstrap.constants import BOTH, BOTTOM, LEFT, RIGHT, TOP, W, X, Y

from escriba.capture.engine import (
    EDITOR_COLORS,
    FONT_SIZES,
    STROKE_WIDTHS,
    _TOOL_BY_ID,
    _TOOL_GROUPS,
    _TOOLS,
    _render_color_swatch,
    _render_editor_icon,
    _render_stroke_dot,
)
from escriba.core.config import tr
from escriba.core.constants import APP_NAME
from escriba.plataforma import IS_MAC, tk_shortcut
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_ACCENT_PRESSED,
    _FM_DISABLED,
    _FM_ACCENT_FG,
    _FM_BADGE,
    _FM_BG,
    _FM_BORDER,
    _FM_CARD,
    _FM_HOVER,
    _FM_MUTED,
    _FM_SEP,
    _FM_TEXT,
    MONO_FONT,
    UI_FONT,
    apply_dark_style,
    center_window,
    create_action_button,
    scaled,
)


class EditorToolbarMixin:
    """Ventana, barras y controles de `ImageEditorWindow` (requiere el estado definido en su `__init__`)."""

    _KEYCAP_ACTIVE_BG = _FM_ACCENT_PRESSED
    _DISABLED_FG = _FM_DISABLED

    def _icon(self, name: str, color: str, size: int = 16) -> ImageTk.PhotoImage:
        px = scaled(self.window, size) if self._alive() else size
        key = ("icon", name, color, px)
        img = self._icon_cache.get(key)
        if img is None:
            pil_img = _render_editor_icon(name, color, size=px)
            img = ImageTk.PhotoImage(pil_img, master=self.window)
            self._icon_cache[key] = img
        return img

    def _swatch_photo(self, hex_col: str, selected: bool, size: int = 22) -> ImageTk.PhotoImage:
        px = scaled(self.window, size) if self._alive() else size
        key = ("swatch", hex_col.lower(), selected, px)
        img = self._icon_cache.get(key)
        if img is None:
            pil_img = _render_color_swatch(hex_col, selected=selected, bg_hex=_FM_BG, size=px)
            img = ImageTk.PhotoImage(pil_img, master=self.window)
            self._icon_cache[key] = img
        return img

    def _stroke_photo(self, width_px: int, active: bool, size: int = 16) -> ImageTk.PhotoImage:
        px = scaled(self.window, size) if self._alive() else size
        dot_map = {2: 4, 4: 6, 6: 9, 10: 12}
        diameter = dot_map.get(width_px, max(4, min(12, width_px)))
        color = _FM_ACCENT_FG if active else _FM_TEXT
        key = ("dot", diameter, color, px)
        img = self._icon_cache.get(key)
        if img is None:
            pil_img = _render_stroke_dot(diameter, color, size=px)
            img = ImageTk.PhotoImage(pil_img, master=self.window)
            self._icon_cache[key] = img
        return img

    def _bind_keyboard_action(self, widget: tk.Widget, command, normal_bg: str):
        """Da foco de teclado y activación uniforme a un control visual."""
        widget.configure(
            takefocus=True,
            highlightthickness=1,
            highlightbackground=normal_bg,
            highlightcolor=_FM_ACCENT,
        )

        def activate(_event=None):
            command()
            return "break"

        widget.bind("<Return>", activate)
        widget.bind("<KP_Enter>", activate)
        widget.bind("<space>", activate)
        # Los controles de propiedades también deben recibir el foco al
        # activarse con ratón; de otro modo Enter/Espacio podría actuar sobre
        # el control que conservaba el foco antes del clic.
        widget.bind("<Button-1>", lambda _e: widget.focus_force(), add="+")
        widget.bind("<FocusIn>", lambda _e: widget.configure(highlightbackground=_FM_ACCENT))
        widget.bind("<FocusOut>", lambda _e: widget.configure(highlightbackground=normal_bg))

    def _set_tooltip(self, widget: tk.Widget, text: str, delay_ms: int = 650):
        """Muestra una ayuda breve al mantener el puntero sobre un control."""
        state = {"after_id": None, "window": None}

        def hide(_event=None):
            after_id = state["after_id"]
            if after_id is not None:
                try:
                    widget.after_cancel(after_id)
                except tk.TclError:
                    pass
                state["after_id"] = None
            tip = state["window"]
            if tip is not None:
                try:
                    if tip.winfo_exists():
                        tip.destroy()
                except tk.TclError:
                    pass
                state["window"] = None

        def show():
            state["after_id"] = None
            try:
                if not widget.winfo_exists() or not widget.winfo_ismapped():
                    return
                tip = tk.Toplevel(self.window)
                tip.wm_overrideredirect(True)
                tip.configure(bg=_FM_BORDER)
                label = tk.Label(
                    tip, text=text, justify=LEFT, font=(UI_FONT, 8),
                    bg=_FM_BADGE, fg=_FM_TEXT, padx=9, pady=5,
                    wraplength=scaled(self.window, 260),
                )
                label.pack(padx=1, pady=1)
                tip.update_idletasks()
                x = widget.winfo_rootx() + min(widget.winfo_width(), scaled(self.window, 24))
                y = widget.winfo_rooty() + widget.winfo_height() + scaled(self.window, 6)
                tip.geometry(f"+{x}+{y}")
                state["window"] = tip
            except tk.TclError:
                state["window"] = None

        widget._escriba_tooltip_text = text
        widget.bind(
            "<Enter>",
            lambda _event: state.update(
                after_id=widget.after(delay_ms, show)
            ),
            add="+",
        )
        widget.bind("<Leave>", hide, add="+")
        widget.bind("<ButtonPress>", hide, add="+")
        widget.bind("<Destroy>", hide, add="+")

    # ── Helpers de construcción de controles ────────────────
    def _make_flat_action(
        self,
        parent: tk.Widget,
        icon_name: str,
        label: str,
        command,
        icon_size: int = 15,
    ) -> dict:
        """Crea un botón plano con icono vectorial PIL y hover suave."""
        frame = tk.Frame(
            parent, bg=_FM_CARD, padx=9, pady=5, cursor="hand2",
            takefocus=True, highlightthickness=1, highlightbackground=_FM_CARD,
            highlightcolor=_FM_ACCENT,
        )
        ico = tk.Label(
            frame, image=self._icon(icon_name, _FM_MUTED, icon_size),
            bg=_FM_CARD, bd=0, cursor="hand2",
        )
        ico.pack(side=LEFT, padx=(0, 6))
        lbl = tk.Label(
            frame, text=label, font=(UI_FONT, 9), bg=_FM_CARD, fg=_FM_TEXT, cursor="hand2",
        )
        lbl.pack(side=LEFT)

        info = {
            "frame": frame,
            "ico": ico,
            "lbl": lbl,
            "icon_name": icon_name,
            "icon_size": icon_size,
            "enabled": True,
            "command": command,
        }

        def _set_bg(bg: str, border: str, ico_color: str, fg: str):
            frame.configure(bg=bg, highlightbackground=border)
            ico.configure(bg=bg, image=self._icon(icon_name, ico_color, icon_size))
            lbl.configure(bg=bg, fg=fg)

        def _on_enter(_e):
            if info["enabled"]:
                _set_bg(_FM_HOVER, _FM_BORDER, _FM_TEXT, _FM_TEXT)

        def _on_leave(_e):
            if info["enabled"]:
                _set_bg(_FM_CARD, _FM_CARD, _FM_MUTED, _FM_TEXT)

        def _on_click(_e):
            if info["enabled"]:
                # Las etiquetas hijas no reciben foco por defecto; al hacer
                # clic deben transferirlo al botón compuesto para que la
                # siguiente acción de teclado corresponda al control pulsado.
                frame.focus_force()
                command()

        for w in (frame, ico, lbl):
            w.bind("<Enter>", _on_enter)
            w.bind("<Leave>", _on_leave)
            w.bind("<Button-1>", _on_click)

        def _activate(_event=None):
            if info["enabled"]:
                command()
            return "break"

        frame.bind("<Return>", _activate)
        frame.bind("<KP_Enter>", _activate)
        frame.bind("<space>", _activate)
        frame.bind("<FocusIn>", lambda _e: _set_bg(_FM_HOVER, _FM_ACCENT, _FM_TEXT, _FM_TEXT))
        frame.bind("<FocusOut>", lambda _e: _set_bg(_FM_CARD, _FM_CARD, _FM_MUTED, _FM_TEXT))
        return info

    def _set_flat_action_enabled(self, info: dict, enabled: bool):
        info["enabled"] = enabled
        info["frame"].configure(takefocus=enabled)
        cursor = "hand2" if enabled else "arrow"
        ico_col = _FM_MUTED if enabled else self._DISABLED_FG
        fg = _FM_TEXT if enabled else self._DISABLED_FG
        info["frame"].configure(bg=_FM_CARD, highlightbackground=_FM_CARD, cursor=cursor)
        info["ico"].configure(
            bg=_FM_CARD,
            image=self._icon(info["icon_name"], ico_col, info["icon_size"]),
            cursor=cursor,
        )
        info["lbl"].configure(bg=_FM_CARD, fg=fg, cursor=cursor)

    def _update_history_buttons(self):
        if not self._history_buttons:
            return
        self._set_flat_action_enabled(self._history_buttons["undo"], bool(self._undo_stack))
        self._set_flat_action_enabled(self._history_buttons["redo"], bool(self._redo_stack))
        self._set_flat_action_enabled(self._history_buttons["clear"], bool(self._annotations))

    # ── Construcción de la ventana ──────────────────────────
    def _build_window(self):
        win = tb.Toplevel(self.app.root)
        self.window = win
        win.title(tr("editor.title", app=APP_NAME))
        win.minsize(scaled(win, 820), scaled(win, 540))
        apply_dark_style(win)
        center_window(win, self.WIDTH, self.HEIGHT)
        win.protocol("WM_DELETE_WINDOW", self._close)

        self._build_top_bar(win)
        self._build_prop_bar(win)
        self._build_status_bar(win)

        # ── Área principal: Paleta lateral + Lienzo con scroll ─
        main = tk.Frame(win, bg=_FM_BG)
        main.pack(fill=BOTH, expand=True)

        self._build_tool_panel(main)
        self._build_canvas_area(main)
        self._bind_shortcuts(win)

        self._select_tool(self._tool)

    def _build_top_bar(self, win: tk.Toplevel):
        """Barra superior agrupada por flujo: entrada, edición e intercambio."""
        top_bar = tk.Frame(win, bg=_FM_CARD, padx=12, pady=6)
        top_bar.pack(side=TOP, fill=X)

        self._top_groups = {}

        def make_group(parent, key, title, side=LEFT):
            group = tk.Frame(parent, bg=_FM_CARD)
            group.pack(side=side, padx=(0, 10) if side == LEFT else (0, 0))
            caption = tk.Label(
                group, text=tr(title), font=(UI_FONT, 7, "bold"),
                bg=_FM_CARD, fg=_FM_MUTED, anchor=W,
            )
            caption.pack(side=TOP, anchor=W, padx=(2, 0), pady=(0, 2))
            actions = tk.Frame(group, bg=_FM_CARD)
            actions.pack(side=TOP, fill=X)
            self._top_groups[key] = {"frame": group, "label": caption, "actions": actions}
            return actions

        input_actions = make_group(top_bar, "input", "editor.group_input")
        for icon_name, tr_key, cmd in (
            ("open", "editor.btn_open", self._open_file),
            ("paste", "editor.btn_paste", self._paste_clipboard),
            ("capture", "editor.btn_capture", self._capture_new),
        ):
            item = self._make_flat_action(input_actions, icon_name, tr(tr_key), cmd)
            item["frame"].pack(side=LEFT, padx=(0, 3))
            self._set_tooltip(item["frame"], tr(tr_key))

        tk.Frame(top_bar, bg=_FM_SEP, width=1, height=30).pack(side=LEFT, padx=(0, 10), pady=(8, 0))

        history_actions = make_group(top_bar, "history", "editor.group_history")
        self._history_buttons.clear()
        for key, icon_name, tr_key, cmd in (
            ("undo", "undo", "editor.btn_undo", self._undo),
            ("redo", "redo", "editor.btn_redo", self._redo),
            ("clear", "clear", "editor.btn_clear", self._clear_annotations),
        ):
            item = self._make_flat_action(history_actions, icon_name, tr(tr_key), cmd)
            item["frame"].pack(side=LEFT, padx=(0, 3))
            self._set_tooltip(item["frame"], tr(tr_key))
            self._history_buttons[key] = item

        output_actions = make_group(top_bar, "output", "editor.group_output", side=RIGHT)
        self._output_buttons = {
            "copy": create_action_button(
                output_actions,
                text=f" {tr('editor.btn_copy')}",
                image=self._icon("copy", _FM_ACCENT_FG, 15),
                compound=LEFT,
                variant="primary",
                command=self._copy_to_clipboard,
            ),
            "save": create_action_button(
                output_actions,
                text=f" {tr('editor.btn_save')}",
                image=self._icon("save", _FM_TEXT, 15),
                compound=LEFT,
                variant="secondary",
                command=self._save_file,
            ),
        }
        self._output_buttons["copy"].pack(side=LEFT, padx=(0, 5), ipady=2)
        self._output_buttons["save"].pack(side=LEFT, ipady=2)

        tk.Frame(win, bg=_FM_SEP, height=1).pack(side=TOP, fill=X)

    def _build_prop_bar(self, win: tk.Toplevel):
        """Barra de propiedades en dos filas para conservar controles en ventanas estrechas."""
        prop_bar = tk.Frame(win, bg=_FM_BG, padx=12, pady=5)
        prop_bar.pack(side=TOP, fill=X)

        color_row = tk.Frame(prop_bar, bg=_FM_BG)
        color_row.pack(side=TOP, fill=X, pady=(0, 3))
        options_row = tk.Frame(prop_bar, bg=_FM_BG)
        options_row.pack(side=TOP, fill=X)

        tk.Label(
            color_row, text=tr("editor.color_label"), font=(UI_FONT, 7, "bold"),
            bg=_FM_BG, fg=_FM_MUTED,
        ).pack(side=LEFT, padx=(0, 8))

        self._color_buttons.clear()
        for hex_col in EDITOR_COLORS:
            sw_lbl = tk.Label(
                color_row,
                image=self._swatch_photo(hex_col, hex_col == self._color),
                bg=_FM_BG, bd=0, cursor="hand2",
            )
            sw_lbl.pack(side=LEFT, padx=2)
            sw_lbl.bind("<Button-1>", lambda _e, c=hex_col: self._set_color(c))
            self._bind_keyboard_action(sw_lbl, lambda c=hex_col: self._set_color(c), _FM_BG)
            self._set_tooltip(sw_lbl, f"{tr('editor.color_label')}: {hex_col}")
            self._color_buttons[hex_col] = sw_lbl

        self._custom_color_btn = tk.Label(
            color_row, image=self._icon("palette", _FM_MUTED, 16),
            bg=_FM_CARD, bd=0, padx=5, pady=3, cursor="hand2",
            highlightthickness=1, highlightbackground=_FM_BORDER,
        )
        self._custom_color_btn.pack(side=LEFT, padx=(6, 0))
        self._custom_color_btn.bind("<Button-1>", lambda _e: self._pick_custom_color())
        self._bind_keyboard_action(self._custom_color_btn, self._pick_custom_color, _FM_CARD)
        self._set_tooltip(self._custom_color_btn, tr("editor.custom_color"))
        self._custom_color_btn.bind(
            "<Enter>",
            lambda _e: self._custom_color_btn.configure(bg=_FM_HOVER, highlightbackground=_FM_ACCENT),
        )
        self._custom_color_btn.bind(
            "<Leave>",
            lambda _e: self._custom_color_btn.configure(
                bg=_FM_CARD,
                highlightbackground=_FM_ACCENT if self._color not in EDITOR_COLORS else _FM_BORDER,
            ),
        )

        tk.Label(
            options_row, text=tr("editor.width_label"), font=(UI_FONT, 7, "bold"),
            bg=_FM_BG, fg=_FM_MUTED,
        ).pack(side=LEFT, padx=(0, 8))
        self._width_var = tk.StringVar(value=f"{self._stroke_width} px")
        stroke_pill = tk.Frame(
            options_row, bg=_FM_CARD, highlightthickness=1, highlightbackground=_FM_BORDER,
            padx=2, pady=2,
        )
        stroke_pill.pack(side=LEFT)
        self._stroke_buttons.clear()
        for w_val in STROKE_WIDTHS:
            cell = tk.Label(
                stroke_pill, image=self._stroke_photo(w_val, w_val == self._stroke_width),
                bg=_FM_ACCENT if w_val == self._stroke_width else _FM_CARD,
                padx=5, pady=2, bd=0, cursor="hand2",
            )
            cell.pack(side=LEFT, padx=1)
            cell.bind("<Button-1>", lambda _e, v=w_val: self._set_stroke_width(v))
            self._bind_keyboard_action(
                cell, lambda v=w_val: self._set_stroke_width(v),
                _FM_ACCENT if w_val == self._stroke_width else _FM_CARD,
            )
            cell.bind(
                "<Enter>",
                lambda _e, v=w_val, c=cell: c.configure(bg=_FM_HOVER) if v != self._stroke_width else None,
            )
            cell.bind(
                "<Leave>",
                lambda _e, v=w_val, c=cell: c.configure(bg=_FM_CARD) if v != self._stroke_width else None,
            )
            self._set_tooltip(cell, f"{tr('editor.width_label')}: {w_val} px")
            self._stroke_buttons[w_val] = {"widget": cell}

        tk.Frame(options_row, bg=_FM_SEP, width=1, height=20).pack(side=LEFT, padx=12)
        tk.Label(
            options_row, text=tr("editor.font_label"), font=(UI_FONT, 7, "bold"),
            bg=_FM_BG, fg=_FM_MUTED,
        ).pack(side=LEFT, padx=(0, 7))
        self._font_var = tk.StringVar(value=f"{self._font_size} pt")
        f_combo = tb.Combobox(
            options_row, textvariable=self._font_var,
            values=[f"{size} pt" for size in FONT_SIZES],
            state="readonly", style="Escriba.TCombobox", width=6, font=(MONO_FONT, 9),
        )
        f_combo.pack(side=LEFT)
        self._font_combo = f_combo
        f_combo.bind("<<ComboboxSelected>>", self._on_font_changed)
        self._set_tooltip(f_combo, tr("editor.font_label"))

        self._build_zoom_controls(options_row)
        self._prop_color_row = color_row
        self._prop_options_row = options_row
        tk.Frame(win, bg=_FM_SEP, height=1).pack(side=TOP, fill=X)

    def _build_zoom_controls(self, prop_bar: tk.Frame):
        """Cápsula de zoom (−, porcentaje, +, ajustar) alineada a la derecha de la barra de propiedades."""
        zoom_wrap = tk.Frame(
            prop_bar, bg=_FM_CARD, highlightthickness=1, highlightbackground=_FM_BORDER,
            padx=2, pady=2,
        )
        zoom_wrap.pack(side=RIGHT)

        self._zoom_controls = []

        def _make_zoom_btn(parent, text, cmd, width=None, textvariable=None):
            lbl = tk.Label(
                parent,
                text=text if textvariable is None else None,
                textvariable=textvariable,
                font=(MONO_FONT if textvariable or text in ("−", "+") else UI_FONT, 9),
                bg=_FM_CARD, fg=_FM_TEXT, padx=7, pady=2, cursor="hand2",
                width=width if width else 0,
                takefocus=True, highlightthickness=1,
                highlightbackground=_FM_CARD, highlightcolor=_FM_ACCENT,
            )
            lbl.pack(side=LEFT)
            focused = False

            def activate(_event=None):
                lbl.focus_force()
                cmd()
                return "break"

            def set_visual(bg):
                lbl.configure(
                    bg=bg,
                    highlightbackground=_FM_ACCENT if focused else _FM_CARD,
                )

            def on_focus_in(_event):
                nonlocal focused
                focused = True
                set_visual(_FM_HOVER)

            def on_focus_out(_event):
                nonlocal focused
                focused = False
                set_visual(_FM_CARD)

            lbl.bind("<Button-1>", activate)
            lbl.bind("<Return>", activate)
            lbl.bind("<KP_Enter>", activate)
            lbl.bind("<space>", activate)
            lbl.bind("<FocusIn>", on_focus_in)
            lbl.bind("<FocusOut>", on_focus_out)
            lbl.bind("<Enter>", lambda _e: set_visual(_FM_HOVER))
            lbl.bind("<Leave>", lambda _e: set_visual(_FM_HOVER if focused else _FM_CARD))
            tooltip_key = (
                "editor.zoom_out" if text == "−"
                else "editor.zoom_in" if text == "+"
                else "editor.zoom_reset" if textvariable is not None
                else "editor.zoom_fit"
            )
            self._set_tooltip(lbl, tr(tooltip_key))
            self._zoom_controls.append(lbl)
            return lbl

        self._zoom_var = tk.StringVar(value="100%")
        _make_zoom_btn(zoom_wrap, "−", lambda: self._adjust_zoom(1 / 1.2))
        tk.Frame(zoom_wrap, bg=_FM_SEP, width=1, height=16).pack(side=LEFT)
        _make_zoom_btn(zoom_wrap, "", lambda: self._set_zoom(1.0), width=5, textvariable=self._zoom_var)
        tk.Frame(zoom_wrap, bg=_FM_SEP, width=1, height=16).pack(side=LEFT)
        _make_zoom_btn(zoom_wrap, "+", lambda: self._adjust_zoom(1.2))
        tk.Frame(zoom_wrap, bg=_FM_SEP, width=1, height=16).pack(side=LEFT)
        _make_zoom_btn(zoom_wrap, tr("editor.zoom_fit"), self._fit_and_refresh)

    def _build_status_bar(self, win: tk.Toplevel):
        """Barra de estado inferior con el mensaje actual y las pistas de teclado."""
        tk.Frame(win, bg=_FM_SEP, height=1).pack(side=BOTTOM, fill=X)
        status_bar = tk.Frame(win, bg=_FM_BADGE, padx=12, pady=5)
        status_bar.pack(side=BOTTOM, fill=X)
        self._status_var = tk.StringVar(value=tr("editor.status_empty"))
        tk.Label(
            status_bar, textvariable=self._status_var, font=(UI_FONT, 8),
            bg=_FM_BADGE, fg=_FM_TEXT, anchor=W,
        ).pack(side=LEFT, fill=X, expand=True)
        tk.Label(
            status_bar, text=tr("editor.status_hints"), font=(UI_FONT, 8),
            bg=_FM_BADGE, fg=_FM_MUTED, anchor="e",
        ).pack(side=RIGHT)

    def _build_tool_panel(self, main: tk.Frame):
        """Paleta lateral desplazable, con foco, nombre y tecla rápida por herramienta."""
        win = self.window
        panel_wrap = tk.Frame(main, bg=_FM_CARD, width=scaled(win, 196))
        panel_wrap.pack(side=LEFT, fill=Y)
        panel_wrap.pack_propagate(False)

        tool_canvas = tk.Canvas(
            panel_wrap, bg=_FM_CARD, bd=0, highlightthickness=0,
            width=scaled(win, 180),
        )
        scrollbar = tb.Scrollbar(
            panel_wrap, orient="vertical", command=tool_canvas.yview,
            style="Escriba.Vertical.TScrollbar",
        )
        tool_canvas.configure(yscrollcommand=scrollbar.set)
        tool_canvas.pack(side=LEFT, fill=BOTH, expand=True)
        self._tool_panel_canvas = tool_canvas
        self._tool_panel_scrollbar = scrollbar

        left_panel = tk.Frame(tool_canvas, bg=_FM_CARD, padx=10, pady=10)
        panel_window = tool_canvas.create_window((0, 0), window=left_panel, anchor="nw")

        def _sync_panel(_event=None):
            tool_canvas.configure(scrollregion=tool_canvas.bbox("all"))
            bounds = tool_canvas.bbox("all")
            needs_scroll = bool(
                bounds and bounds[3] - bounds[1] > tool_canvas.winfo_height() + 2
            )
            if needs_scroll and not scrollbar.winfo_ismapped():
                scrollbar.pack(side=RIGHT, fill=Y)
            elif not needs_scroll and scrollbar.winfo_ismapped():
                scrollbar.pack_forget()

        left_panel.bind("<Configure>", _sync_panel)
        tool_canvas.bind(
            "<Configure>",
            lambda event: (
                tool_canvas.itemconfigure(panel_window, width=event.width),
                _sync_panel(),
            ),
        )

        def _scroll_tools(event):
            if getattr(event, "num", None) == 4:
                direction = -1
            elif getattr(event, "num", None) == 5:
                direction = 1
            else:
                direction = -1 if getattr(event, "delta", 0) > 0 else 1
            tool_canvas.yview_scroll(direction, "units")
            return "break"

        self._tool_buttons.clear()
        self._hovered_tool = None
        for g_idx, (group_key, tool_ids) in enumerate(_TOOL_GROUPS):
            if g_idx > 0:
                separator = tk.Frame(left_panel, bg=_FM_SEP, height=1)
                separator.pack(fill=X, pady=(8, 6))
            group_label = tk.Label(
                left_panel, text=tr(group_key), font=(UI_FONT, 7, "bold"),
                bg=_FM_CARD, fg=_FM_MUTED, anchor=W, padx=6,
            )
            group_label.pack(fill=X, pady=(0, 4))
            group_label.bind("<MouseWheel>", _scroll_tools)
            group_label.bind("<Button-4>", _scroll_tools)
            group_label.bind("<Button-5>", _scroll_tools)

            for tool_id in tool_ids:
                label_key, shortcut = _TOOL_BY_ID[tool_id]
                row = tk.Frame(
                    left_panel, bg=_FM_CARD, padx=6, pady=5, cursor="hand2",
                    takefocus=True, highlightthickness=1,
                    highlightbackground=_FM_CARD, highlightcolor=_FM_ACCENT,
                )
                row.pack(fill=X, pady=1)

                ico_box = tk.Frame(
                    row, bg=_FM_CARD, width=scaled(win, 22), height=scaled(win, 18), cursor="hand2"
                )
                ico_box.pack(side=LEFT, padx=(2, 8))
                ico_box.pack_propagate(False)

                ico_lbl = tk.Label(
                    ico_box, image=self._icon(tool_id, _FM_MUTED, 15),
                    bg=_FM_CARD, bd=0, cursor="hand2",
                )
                ico_lbl.pack(expand=True)

                text_lbl = tk.Label(
                    row, text=tr(label_key), font=(UI_FONT, 9),
                    bg=_FM_CARD, fg=_FM_TEXT, anchor=W, cursor="hand2",
                )
                text_lbl.pack(side=LEFT, fill=X, expand=True)

                keycap = tk.Label(
                    row, text=shortcut.upper(), font=(MONO_FONT, 8, "bold"),
                    bg=_FM_BADGE, fg=_FM_MUTED, width=2, pady=1, cursor="hand2",
                )
                keycap.pack(side=RIGHT, padx=(4, 0))

                self._tool_buttons[tool_id] = {
                    "row": row,
                    "ico_box": ico_box,
                    "ico_lbl": ico_lbl,
                    "text_lbl": text_lbl,
                    "keycap": keycap,
                }

                def _click_tool(_event=None, selected=tool_id, target=row):
                    target.focus_force()
                    self._select_tool(selected)

                for widget in (row, ico_box, ico_lbl, text_lbl, keycap):
                    widget.bind("<Button-1>", _click_tool)
                    widget.bind("<Enter>", lambda _e, t=tool_id: self._on_tool_hover(t, True))
                    widget.bind("<Leave>", lambda _e, t=tool_id: self._on_tool_hover(t, False))
                    widget.bind("<MouseWheel>", _scroll_tools)
                    widget.bind("<Button-4>", _scroll_tools)
                    widget.bind("<Button-5>", _scroll_tools)

                def _activate_tool(_event=None, selected=tool_id):
                    self._select_tool(selected)
                    return "break"

                row.bind("<Return>", _activate_tool)
                row.bind("<KP_Enter>", _activate_tool)
                row.bind("<space>", _activate_tool)
                row.bind(
                    "<FocusIn>",
                    lambda _e, selected=tool_id: self._on_tool_focus(selected, True),
                )
                row.bind(
                    "<FocusOut>",
                    lambda _e, selected=tool_id: self._on_tool_focus(selected, False),
                )
                tooltip_text = f"{tr(label_key)} · {shortcut.upper()}"
                for control in (row, ico_box, ico_lbl, text_lbl, keycap):
                    self._set_tooltip(control, tooltip_text)

        self._update_tool_buttons()
        self._update_history_buttons()
        _sync_panel()

    def _build_canvas_area(self, main: tk.Frame):
        """Lienzo con barras de desplazamiento y eventos de dibujo, rueda y zoom."""
        tk.Frame(main, bg=_FM_SEP, width=1).pack(side=LEFT, fill=Y)

        canvas_wrap = tk.Frame(main, bg=self._CANVAS_BG)
        canvas_wrap.pack(side=LEFT, fill=BOTH, expand=True)

        self.v_scroll = tb.Scrollbar(canvas_wrap, orient="vertical", style="Escriba.Vertical.TScrollbar")
        self.h_scroll = tb.Scrollbar(canvas_wrap, orient="horizontal", style="Escriba.Horizontal.TScrollbar")
        self.canvas = tk.Canvas(
            canvas_wrap, bg=self._CANVAS_BG, highlightthickness=0, bd=0,
            xscrollcommand=self.h_scroll.set, yscrollcommand=self.v_scroll.set,
        )
        self.v_scroll.configure(command=self.canvas.yview)
        self.h_scroll.configure(command=self.canvas.xview)
        self.v_scroll.pack(side=RIGHT, fill=Y)
        self.h_scroll.pack(side=BOTTOM, fill=X)
        self.canvas.pack(side=LEFT, fill=BOTH, expand=True)

        # Eventos de dibujo y redimensionado en el lienzo
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<ButtonPress-1>", self._on_canvas_press)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
        # Linux (X11) emite Button-4/5 en lugar de MouseWheel
        self.canvas.bind("<Button-4>", lambda e: self._on_mouse_wheel(e, 1))
        self.canvas.bind("<Button-5>", lambda e: self._on_mouse_wheel(e, -1))
        self.canvas.bind("<Control-Button-4>", lambda e: self._on_ctrl_wheel(e, 1))
        self.canvas.bind("<Control-Button-5>", lambda e: self._on_ctrl_wheel(e, -1))

    def _bind_shortcuts(self, win: tk.Toplevel):
        """Atajos de teclado de la ventana y teclas de una letra para cada herramienta."""
        win.bind(tk_shortcut("c"), lambda e: self._copy_to_clipboard())
        win.bind(tk_shortcut("s"), lambda e: self._save_file())
        win.bind(tk_shortcut("o"), lambda e: self._open_file())
        win.bind(tk_shortcut("v"), lambda e: self._paste_clipboard())
        win.bind(tk_shortcut("z"), lambda e: self._undo())
        win.bind(tk_shortcut("y"), lambda e: self._redo())
        win.bind(tk_shortcut("plus"), lambda e: self._adjust_zoom(1.2))
        win.bind(tk_shortcut("equal"), lambda e: self._adjust_zoom(1.2))
        win.bind(tk_shortcut("minus"), lambda e: self._adjust_zoom(1 / 1.2))
        win.bind(tk_shortcut("0"), lambda e: self._fit_and_refresh())
        win.bind("<Delete>", lambda e: self._delete_selected())
        win.bind("<BackSpace>", lambda e: self._delete_selected())
        win.bind("<Escape>", self._on_escape)

        for tool_id, _lbl, key in _TOOLS:
            win.bind(key, lambda e, t=tool_id: self._on_tool_key(e, t))
            win.bind(key.upper(), lambda e, t=tool_id: self._on_tool_key(e, t))

    # ── Selección de herramienta y propiedades ──────────────
    def _on_tool_key(self, event, tool_id: str):
        # Ignorar si hay modificadores (Ctrl+C, Ctrl+V, etc.) o el foco
        # está en un control que consume teclas para texto/selección.
        if event.state & (0x0004 | 0x0008 | 0x0010 if IS_MAC else 0x0004):
            return
        widget_class = event.widget.winfo_class()
        if widget_class in {"Entry", "TEntry", "Text", "Spinbox", "TSpinbox", "TCombobox"}:
            return
        self._select_tool(tool_id)

    def _on_tool_focus(self, tool_id: str, focused: bool):
        parts = self._tool_buttons.get(tool_id)
        if not parts:
            return
        parts["focused"] = focused
        parts["row"].configure(
            highlightbackground=_FM_ACCENT if focused else (
                _FM_ACCENT if tool_id == self._tool else _FM_CARD
            )
        )
        if focused:
            self._scroll_tool_into_view(parts["row"])

    def _scroll_tool_into_view(self, row: tk.Widget):
        """Mantiene visible la herramienta que recibe foco durante la tabulación."""
        canvas = self._tool_panel_canvas
        if canvas is None or not canvas.winfo_exists():
            return
        canvas.update_idletasks()
        bounds = canvas.bbox("all")
        if not bounds:
            return

        content_top, _, _, content_bottom = bounds
        content_height = max(1, content_bottom - content_top)
        row_top = row.winfo_y()
        row_bottom = row_top + row.winfo_height()
        view_top = canvas.canvasy(0)
        view_bottom = view_top + canvas.winfo_height()

        if row_top < view_top:
            canvas.yview_moveto(max(0.0, (row_top - content_top) / content_height))
        elif row_bottom > view_bottom:
            target_top = row_bottom - canvas.winfo_height()
            canvas.yview_moveto(max(0.0, (target_top - content_top) / content_height))

    def _on_tool_hover(self, tool_id: str, entering: bool):
        if entering:
            self._hovered_tool = tool_id
        elif self._hovered_tool == tool_id:
            self._hovered_tool = None
        self._style_tool_row(tool_id)

    def _style_tool_row(self, tool_id: str):
        parts = self._tool_buttons.get(tool_id)
        if not parts:
            return
        active = tool_id == self._tool
        hovered = tool_id == self._hovered_tool and not active
        if active:
            row_bg = _FM_ACCENT
            ico_col = _FM_ACCENT_FG
            txt_fg = _FM_ACCENT_FG
            txt_weight = "bold"
            cap_bg = self._KEYCAP_ACTIVE_BG
            cap_fg = _FM_ACCENT_FG
        elif hovered:
            row_bg = _FM_HOVER
            ico_col = _FM_TEXT
            txt_fg = _FM_TEXT
            txt_weight = "normal"
            cap_bg = _FM_BG
            cap_fg = _FM_TEXT
        else:
            row_bg = _FM_CARD
            ico_col = _FM_MUTED
            txt_fg = _FM_TEXT
            txt_weight = "normal"
            cap_bg = _FM_BADGE
            cap_fg = _FM_MUTED

        parts["row"].configure(
            bg=row_bg,
            highlightbackground=_FM_ACCENT if active or parts.get("focused") else _FM_CARD,
        )
        parts["ico_box"].configure(bg=row_bg)
        parts["ico_lbl"].configure(bg=row_bg, image=self._icon(tool_id, ico_col, 15))
        parts["text_lbl"].configure(bg=row_bg, fg=txt_fg, font=(UI_FONT, 9, txt_weight))
        parts["keycap"].configure(bg=cap_bg, fg=cap_fg)

    def _select_tool(self, tool_id: str):
        self._tool = tool_id
        if tool_id != "select":
            self._selected_idx = None
        self._update_tool_buttons()
        if hasattr(self, "canvas"):
            cursor = "fleur" if tool_id == "select" else "xterm" if tool_id == "text" else "crosshair"
            self.canvas.configure(cursor=cursor)
            self._refresh_canvas()

    def _update_tool_buttons(self):
        for tid in self._tool_buttons:
            self._style_tool_row(tid)

    def _set_color(self, hex_col: str):
        self._color = hex_col
        for col, lbl in self._color_buttons.items():
            lbl.configure(image=self._swatch_photo(col, col == hex_col))
        if hasattr(self, "_custom_color_btn"):
            is_custom = hex_col not in EDITOR_COLORS
            self._custom_color_btn.configure(
                highlightbackground=_FM_ACCENT if is_custom else _FM_BORDER,
                image=self._swatch_photo(hex_col, True, size=18) if is_custom else self._icon("palette", _FM_MUTED, 16),
            )
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            self._push_undo()
            self._annotations[self._selected_idx]["color"] = hex_col
            self._refresh_canvas()

    def _pick_custom_color(self):
        _, hex_col = colorchooser.askcolor(color=self._color, parent=self.window)
        if hex_col:
            self._set_color(hex_col)

    def _set_stroke_width(self, width_px: int):
        self._stroke_width = int(width_px)
        if hasattr(self, "_width_var"):
            self._width_var.set(f"{self._stroke_width} px")
        for w_val, info in self._stroke_buttons.items():
            active = w_val == self._stroke_width
            info["widget"].configure(
                bg=_FM_ACCENT if active else _FM_CARD,
                image=self._stroke_photo(w_val, active),
            )
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            self._push_undo()
            self._annotations[self._selected_idx]["width"] = self._stroke_width
            self._refresh_canvas()

    def _on_width_changed(self, _event=None):
        try:
            self._set_stroke_width(int(self._width_var.get().split()[0]))
        except Exception:
            pass

    def _on_font_changed(self, _event=None):
        try:
            self._font_size = int(self._font_var.get().split()[0])
        except Exception:
            pass
        if self._selected_idx is not None and 0 <= self._selected_idx < len(self._annotations):
            self._push_undo()
            self._annotations[self._selected_idx]["font_size"] = self._font_size
            self._refresh_canvas()
