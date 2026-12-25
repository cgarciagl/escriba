"""
Escriba — Acciones de IA: pestaña de Configuración y editor visual en ventana propia.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import ttkbootstrap as tb
from ttkbootstrap.constants import BOTH, BOTTOM, LEFT, RIGHT, W, X, Y

from escriba.assistant.actions import (
    action_name,
    expand_prompt_vars,
    export_actions,
    extract_prompt_inputs,
    filter_actions,
    import_actions,
    is_translation_action,
    load_actions,
    save_actions,
    strip_code_fences,
    write_defaults,
)
from escriba.assistant.ai_clients import CancelledByUser, generate_text, is_incomplete
from escriba.core.config import tr
from escriba.core.constants import APP_NAME
from escriba.core.log import log_exception
from escriba.plataforma import PRIMARY_MODIFIER_TK
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_ACCENT_FG,
    _FM_ACCENT_TEXT,
    _FM_BG,
    _FM_BORDER,
    _FM_CARD,
    _FM_DANGER,
    _FM_MUTED,
    _FM_SEP,
    _FM_TEXT,
    _FM_WARNING,
    MONO_FONT,
    UI_FONT,
    apply_dark_style,
    center_window,
    scaled,
)

_WARN = _FM_WARNING


def _mode_labels() -> dict[str, str]:
    return {
        "selection": tr("config.mode_selection"),
        "compose": tr("config.mode_compose"),
        "both": tr("config.mode_both"),
    }


def open_in_editor(path: str):
    """Abre un archivo con la aplicación predeterminada del sistema."""
    if hasattr(os, "startfile"):
        os.startfile(path)  # Windows
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def group_actions(actions: list[dict]) -> list[list[dict]]:
    """Agrupa las acciones por sección, en el mismo orden en que las muestra el menú."""
    groups: dict[str, list[dict]] = {}
    for action in actions:
        groups.setdefault(action.get("section", ""), []).append(action)
    return list(groups.values())


def move_action(actions: list[dict], idx: int, delta: int) -> int:
    """Mueve una acción un puesto dentro de su sección; en el borde, mueve la sección entera.

    Modifica `actions` y devuelve la nueva posición (la misma si no hay a dónde moverla).
    """
    if not (0 <= idx < len(actions)):
        return idx
    action = actions[idx]
    groups = group_actions(actions)
    g = next(i for i, group in enumerate(groups) if any(a is action for a in group))
    group = groups[g]
    pos = next(i for i, a in enumerate(group) if a is action)
    if 0 <= pos + delta < len(group):
        group[pos], group[pos + delta] = group[pos + delta], group[pos]
    elif 0 <= g + delta < len(groups):
        groups[g], groups[g + delta] = groups[g + delta], groups[g]
    else:
        return idx
    actions[:] = [a for grp in groups for a in grp]
    return next(i for i, a in enumerate(actions) if a is action)


class ActionsTabMixin:
    """Mixin con la pestaña Acciones de ConfigWindow: resumen y acceso al editor."""

    def _build_actions_tab(self, tab):
        self._actions_editor: ActionsEditorWindow | None = None
        card = self._card(tab, tr("config.menu_actions"), subtitle=tr("config.menu_actions_hint"))
        self._actions_summary = tk.Label(
            card, font=(UI_FONT, 9), bg=_FM_CARD, fg=_FM_TEXT, justify=LEFT, anchor=W,
            wraplength=scaled(self.window, 640),
        )
        self._actions_summary.pack(fill=X, pady=(0, 12))
        tb.Button(
            card, text=tr("config.act_open_editor"), bootstyle="warning",
            command=self._open_actions_editor,
        ).pack(anchor=W, ipady=3)

        file_card = self._card(tab, tr("config.act_file"), subtitle=tr("config.act_file_hint"), pady=(0, 0))
        row = tk.Frame(file_card, bg=_FM_CARD)
        row.pack(fill=X)
        tb.Button(
            row, text=tr("config.open_actions"), style="Card.Escriba.TButton",
            command=self._edit_actions,
        ).pack(side=LEFT, expand=True, fill=X, padx=(0, 8), ipady=3)
        tb.Button(
            row, text=tr("config.reset_actions"), style="Card.Escriba.TButton",
            command=self._reset_actions,
        ).pack(side=LEFT, expand=True, fill=X, ipady=3)
        self._refresh_actions_summary()

    def _refresh_actions_summary(self):
        if not self._alive():
            return
        actions, _ = load_actions()
        self._actions_summary.configure(text="\n".join(
            f"{group[0].get('section', '')}:  {', '.join(action_name(a) for a in group)}"
            for group in group_actions(actions)
        ))

    def _open_actions_editor(self):
        editor = self._actions_editor
        if editor is None or not editor.alive():
            editor = self._actions_editor = ActionsEditorWindow(self.app, on_saved=self._refresh_actions_summary)
        editor.show()

    def _close_actions_editor(self) -> bool:
        """Cierra el editor si está abierto. `False` si el usuario prefiere seguir editando."""
        editor = getattr(self, "_actions_editor", None)
        return editor is None or not editor.alive() or editor.close()

    def _edit_actions(self):
        if not self._close_actions_editor():
            return
        try:
            path = write_defaults()
            open_in_editor(path)
            self._status(tr("config.editing_actions", path=path), _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.open_actions_err", error=e), _FM_DANGER)

    def _reset_actions(self):
        if not self._close_actions_editor():
            return
        if not messagebox.askyesno(
            APP_NAME, tr("config.reset_confirm"), parent=self.window):
            return
        try:
            write_defaults(overwrite=True)
            self._refresh_actions_summary()
            self._status(tr("config.reset_ok"), _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.reset_err", error=e), _FM_DANGER)


class ActionsEditorWindow:
    """Editor de acciones: lista por secciones, prompt amplio y prueba sin guardar."""

    WIDTH, HEIGHT = 900, 680
    PROMPT_VARS = ("{app}", "{clipboard}", "{lang}", "{date}")

    def __init__(self, app, on_saved=None):
        self.app = app
        self.on_saved = on_saved
        self.window: tk.Toplevel | None = None
        self._actions: list[dict] = []
        self._idx = -1
        self._rows: list[int | None] = []  # fila de la lista -> índice de acción (None = sección)
        self._dirty = False
        self._loaded_form: tuple = ()
        self._advanced_open = False
        self._test_cancel: threading.Event | None = None

    def alive(self) -> bool:
        return bool(self.window and self.window.winfo_exists())

    def show(self):
        if self.alive():
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
            return
        win = tb.Toplevel(self.app.root)
        win.title(tr("actions_editor.title", app=APP_NAME))
        win.resizable(True, True)
        win.attributes("-topmost", True)
        apply_dark_style(win)
        # En pantallas bajas se reduce para que los botones del pie sigan a la vista.
        max_h = int((win.winfo_screenheight() - scaled(win, 90)) / max(scaled(win, 100) / 100, 0.1))
        center_window(win, self.WIDTH, min(self.HEIGHT, max_h))
        win.minsize(scaled(win, 720), scaled(win, 520))
        self.window = win

        frame = tk.Frame(win, bg=_FM_BG, padx=18, pady=16)
        frame.pack(fill=BOTH, expand=True)
        self._build_footer(frame)
        cols = tk.Frame(frame, bg=_FM_BG)
        cols.pack(fill=BOTH, expand=True)
        self._build_list(cols)
        self._build_form(cols)

        win.bind("<Escape>", lambda e: self.close())
        for key in ("s", "S"):
            win.bind(f"<{PRIMARY_MODIFIER_TK}-{key}>", lambda e: (self.save(), "break")[1])
        win.protocol("WM_DELETE_WINDOW", self.close)

        self._actions, warnings = load_actions()
        self._dirty = False
        self._select(0)
        if warnings:
            self._status(f"⚠️ {warnings[0]}", _WARN)
        win.focus_force()
        self._prompt.focus_set()

    # ── Construcción ────────────────────────────────────────
    @staticmethod
    def _label(parent, text: str, pady=(0, 3)) -> tk.Label:
        lbl = tk.Label(parent, text=text, font=(UI_FONT, 9, "bold"), bg=_FM_BG, fg=_FM_TEXT)
        lbl.pack(anchor=W, pady=pady)
        return lbl

    def _field(self, parent, text: str, var: tk.StringVar, width: int, expand: bool = False, values=None,
               readonly: bool = False, mono: bool = False):
        """Campo con su etiqueta encima; con `values` es un combo."""
        col = tk.Frame(parent, bg=_FM_BG)
        col.pack(side=LEFT, fill=X, expand=expand, padx=(0, 8), anchor="n")
        self._label(col, text)
        font = (MONO_FONT if mono else UI_FONT, 9)
        if values is None:
            widget = tb.Entry(col, textvariable=var, width=width, font=font, style="Escriba.TEntry")
        else:
            widget = tb.Combobox(col, textvariable=var, width=width, font=font, values=values,
                                 state="readonly" if readonly else "normal", style="Escriba.TCombobox")
        widget.pack(fill=X)
        return widget

    @staticmethod
    def _text(parent, height: int) -> tk.Text:
        return tk.Text(
            parent, height=height, wrap=tk.WORD, font=(UI_FONT, 10), bg=_FM_CARD, fg=_FM_TEXT,
            insertbackground=_FM_ACCENT, relief="flat", highlightthickness=1,
            highlightbackground=_FM_BORDER, highlightcolor=_FM_ACCENT, padx=10, pady=8, undo=True,
        )

    def _build_footer(self, frame):
        wrap = tk.Frame(frame, bg=_FM_BG)
        wrap.pack(side=BOTTOM, fill=X, pady=(12, 0))
        tk.Frame(wrap, bg=_FM_SEP, height=1).pack(fill=X, pady=(0, 10))
        self._status_lbl = tk.Label(wrap, font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_MUTED, anchor=W,
                                    justify=LEFT, wraplength=scaled(frame, 840))
        self._status_lbl.pack(fill=X, pady=(0, 8))
        btns = tk.Frame(wrap, bg=_FM_BG)
        btns.pack(fill=X)
        tb.Button(btns, text=tr("config.act_import"), style="Escriba.TButton",
                  command=self._import).pack(side=LEFT, padx=(0, 6))
        tb.Button(btns, text=tr("config.act_export"), style="Escriba.TButton",
                  command=self._export).pack(side=LEFT)
        tb.Button(btns, text=tr("config.act_save"), bootstyle="warning", width=14,
                  command=self.save).pack(side=RIGHT)
        tb.Button(btns, text=tr("common.cancel"), style="Escriba.TButton",
                  command=self.close).pack(side=RIGHT, padx=(0, 8))

    def _build_list(self, cols):
        left = tk.Frame(cols, bg=_FM_BG, width=scaled(cols, 230))
        left.pack(side=LEFT, fill=Y, padx=(0, 16))
        left.pack_propagate(False)
        self._label(left, tr("actions_editor.search"))
        self._search_var = tk.StringVar()
        tb.Entry(left, textvariable=self._search_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, pady=(0, 8))
        self._search_var.trace_add("write", lambda *_a: self._refresh_list())

        btns = tk.Frame(left, bg=_FM_BG)
        btns.pack(side=BOTTOM, fill=X, pady=(8, 0))
        tb.Button(btns, text=tr("actions_editor.new"), style="Escriba.TButton",
                  command=self._add).pack(side=LEFT, expand=True, fill=X)
        for txt, cmd in (("▲", lambda: self._move(-1)), ("▼", lambda: self._move(1)), ("🗑", self._delete)):
            tb.Button(btns, text=txt, style="Escriba.TButton", width=2,
                      command=cmd).pack(side=LEFT, padx=(4, 0))

        box = tk.Frame(left, bg=_FM_BG)
        box.pack(fill=BOTH, expand=True)
        self._listbox = tk.Listbox(
            box, bg=_FM_CARD, fg=_FM_TEXT, selectbackground=_FM_ACCENT, selectforeground=_FM_ACCENT_FG,
            relief="flat", highlightthickness=1, highlightbackground=_FM_BORDER, font=(UI_FONT, 10),
            exportselection=False, activestyle="none",
        )
        scroll = tb.Scrollbar(box, orient="vertical", command=self._listbox.yview,
                              style="Escriba.Vertical.TScrollbar")
        scroll.pack(side=RIGHT, fill=Y)
        self._listbox.pack(side=LEFT, fill=BOTH, expand=True)
        self._listbox.configure(yscrollcommand=scroll.set)
        self._listbox.bind("<<ListboxSelect>>", self._on_select)

    def _build_form(self, cols):
        right = tk.Frame(cols, bg=_FM_BG)
        right.pack(side=LEFT, fill=BOTH, expand=True)
        self._label_var = tk.StringVar()
        self._section_var = tk.StringVar()
        self._shortcut_var = tk.StringVar()
        self._mode_var = tk.StringVar()
        self._temp_var = tk.StringVar()
        self._model_var = tk.StringVar()
        self._apps_var = tk.StringVar()
        self._auto_var = tk.BooleanVar()
        self._strip_md_var = tk.BooleanVar()

        top = tk.Frame(right, bg=_FM_BG)
        top.pack(fill=X, pady=(0, 10))
        self._field(top, tr("config.act_label"), self._label_var, 20, expand=True)
        self._section_box = self._field(top, tr("config.act_section"), self._section_var, 18, values=[])
        self._field(top, tr("config.act_shortcut"), self._shortcut_var, 9, mono=True)

        # Lo de abajo se empaqueta antes: al cambiar el alto, el prompt absorbe la diferencia.
        self._build_test(right)
        options = tk.Frame(right, bg=_FM_BG)
        options.pack(side=BOTTOM, fill=X, pady=(8, 0))
        self._advanced_btn = tk.Label(
            options, font=(UI_FONT, 9), bg=_FM_BG, fg=_FM_ACCENT_TEXT, cursor="hand2", anchor=W,
            takefocus=True, highlightthickness=1, highlightbackground=_FM_BG, highlightcolor=_FM_ACCENT,
        )
        self._advanced_btn.pack(fill=X)
        for seq in ("<Button-1>", "<Return>", "<space>"):
            self._advanced_btn.bind(seq, lambda e: (self._toggle_advanced(), "break")[1])
        self._advanced = tk.Frame(options, bg=_FM_BG)
        row = tk.Frame(self._advanced, bg=_FM_BG)
        row.pack(fill=X, pady=(6, 8))
        self._field(row, tr("config.act_mode"), self._mode_var, 15, values=list(_mode_labels().values()),
                    readonly=True)
        self._field(row, tr("config.act_temp"), self._temp_var, 6, mono=True)
        self._field(row, tr("config.act_model"), self._model_var, 14, expand=True, mono=True)
        self._field(row, tr("config.act_apps"), self._apps_var, 14, expand=True, mono=True)
        tb.Checkbutton(self._advanced, text=tr("config.act_strip_md"), variable=self._strip_md_var,
                       bootstyle="warning").pack(anchor=W)

        tb.Checkbutton(right, text=tr("config.act_auto"), variable=self._auto_var,
                       bootstyle="warning").pack(side=BOTTOM, anchor=W, pady=(10, 0))

        chips = tk.Frame(right, bg=_FM_BG)
        chips.pack(side=BOTTOM, fill=X, pady=(6, 0))
        tk.Label(chips, text=tr("actions_editor.insert"), font=(UI_FONT, 8), bg=_FM_BG,
                 fg=_FM_MUTED).pack(side=LEFT, padx=(0, 6))
        for var in (*self.PROMPT_VARS, tr("actions_editor.input_var")):
            tb.Button(chips, text=var, style="Escriba.TButton", padding=(6, 2),
                      command=lambda v=var: self._insert_var(v)).pack(side=LEFT, padx=(0, 4))

        self._label(right, tr("config.act_prompt"))
        self._prompt = self._text(right, 4)
        self._prompt.pack(fill=BOTH, expand=True)

    def _build_test(self, right):
        box = tk.Frame(right, bg=_FM_BG)
        box.pack(side=BOTTOM, fill=X, pady=(12, 0))
        self._label(box, tr("actions_editor.test_title"))
        row = tk.Frame(box, bg=_FM_BG)
        row.pack(fill=X)
        self._sample_var = tk.StringVar(value=tr("actions_editor.sample"))
        self._test_btn = tb.Button(row, text=tr("actions_editor.test"), style="Escriba.TButton", width=11,
                                   command=self._toggle_test)
        self._test_btn.pack(side=RIGHT, padx=(8, 0))
        entry = tb.Entry(row, textvariable=self._sample_var, font=(UI_FONT, 9), style="Escriba.TEntry")
        entry.pack(side=LEFT, fill=X, expand=True)
        entry.bind("<Return>", lambda e: (self._toggle_test(), "break")[1])
        self._test_out = self._text(box, 4)
        self._test_out.configure(state="disabled", undo=False)

    # ── Estado ──────────────────────────────────────────────
    def _status(self, text: str, color: str = _FM_MUTED):
        self._status_lbl.configure(text=text, fg=color)

    def _form(self) -> tuple:
        return (
            self._label_var.get(), self._section_var.get(), self._shortcut_var.get(), self._mode_var.get(),
            self._temp_var.get(), self._model_var.get(), self._apps_var.get(), self._auto_var.get(),
            self._strip_md_var.get(), self._prompt.get("1.0", "end-1c"),
        )

    def has_changes(self) -> bool:
        return self._dirty or self._form() != self._loaded_form

    def _sync_advanced(self):
        self._advanced_btn.configure(
            text=f"{'▾' if self._advanced_open else '▸'}  {tr('actions_editor.advanced')}"
        )
        if self._advanced_open:
            self._advanced.pack(fill=X)
        else:
            self._advanced.pack_forget()

    def _is_short(self) -> bool:
        """En ventanas bajas no caben a la vez las opciones y la prueba sin aplastar el prompt."""
        return self.window.winfo_height() < scaled(self.window, 620)

    def _toggle_advanced(self):
        self._advanced_open = not self._advanced_open
        if self._advanced_open and self._is_short() and self._test_cancel is None:
            self._show_test_output("")
        self._sync_advanced()

    def _insert_var(self, var: str):
        self._prompt.insert("insert", var)
        self._prompt.focus_set()

    # ── Lista ───────────────────────────────────────────────
    def _refresh_list(self):
        visible = filter_actions(self._actions, self._search_var.get())
        index = {id(a): i for i, a in enumerate(self._actions)}
        self._rows = []
        self._listbox.delete(0, tk.END)
        for group in group_actions(visible):
            self._listbox.insert(tk.END, f" {group[0].get('section', '').upper()}")
            self._listbox.itemconfigure(tk.END, foreground=_FM_MUTED, selectforeground=_FM_MUTED,
                                        selectbackground=_FM_CARD)
            self._rows.append(None)
            for action in group:
                self._listbox.insert(tk.END, f"   {action['label']}")
                self._rows.append(index[id(action)])
        self._section_box.configure(values=[g[0].get("section", "") for g in group_actions(self._actions)])
        self._mark_selected()

    def _mark_selected(self):
        self._listbox.selection_clear(0, tk.END)
        if self._idx in self._rows:
            row = self._rows.index(self._idx)
            self._listbox.selection_set(row)
            self._listbox.activate(row)
            self._listbox.see(row)

    def _on_select(self, _event=None):
        sel = self._listbox.curselection()
        if not sel:
            return
        row = sel[0]
        if self._rows[row] is None:
            # Las secciones no se eligen: con las flechas se salta a la acción contigua.
            current = self._rows.index(self._idx) if self._idx in self._rows else -1
            row += -1 if row < current else 1
            if not (0 <= row < len(self._rows)) or self._rows[row] is None:
                self._mark_selected()
                return
        if self._rows[row] == self._idx:
            self._mark_selected()
            return
        self._commit()
        self._select(self._rows[row])

    def _select(self, idx: int):
        """Carga la acción `idx` en el formulario (los cambios anteriores ya deben estar confirmados)."""
        self._cancel_test()
        self._idx = idx if 0 <= idx < len(self._actions) else -1
        a = self._actions[self._idx] if self._idx >= 0 else {}
        modes = _mode_labels()
        self._label_var.set(a.get("label", ""))
        self._section_var.set(a.get("section", ""))
        self._shortcut_var.set(a.get("shortcut", ""))
        self._mode_var.set(modes.get(a.get("mode") or "selection", modes["selection"]))
        temp = a.get("temperature")
        self._temp_var.set("" if temp is None else str(temp))
        self._model_var.set(a.get("model", ""))
        self._apps_var.set(", ".join(a.get("apps", [])))
        self._auto_var.set(bool(a.get("auto_replace")))
        self._strip_md_var.set(bool(a.get("strip_markdown")))
        self._prompt.delete("1.0", tk.END)
        self._prompt.insert("1.0", a.get("prompt", ""))
        self._prompt.edit_reset()
        self._loaded_form = self._form()
        # Se despliegan solas si la acción ya usa alguna, para que no queden escondidas.
        self._advanced_open = any(
            a.get(k) not in (None, "", []) for k in ("mode", "temperature", "model", "apps", "strip_markdown")
        )
        self._sync_advanced()
        self._show_test_output("")
        self._refresh_list()

    def _read_form(self) -> dict:
        """Acción actual con los valores del formulario (sin modificar la original)."""
        cur = dict(self._actions[self._idx])
        cur["label"] = self._label_var.get().strip() or cur["label"]
        cur["section"] = self._section_var.get().strip() or tr("actions.default_section")
        cur["shortcut"] = self._shortcut_var.get().strip()
        cur["prompt"] = self._prompt.get("1.0", "end-1c").strip() or cur["prompt"]
        mode = {v: k for k, v in _mode_labels().items()}.get(self._mode_var.get(), "selection")
        raw_temp = self._temp_var.get().strip().replace(",", ".")
        try:
            temp = round(float(raw_temp), 2) if raw_temp else None
        except ValueError:
            temp = raw_temp  # save_actions() avisa del valor inválido
        optional = {
            "mode": "" if mode == "selection" else mode,
            "temperature": temp,
            "model": self._model_var.get().strip(),
            "apps": [p.strip().lower() for p in self._apps_var.get().split(",") if p.strip()],
            "auto_replace": bool(self._auto_var.get()),
            "strip_markdown": bool(self._strip_md_var.get()),
        }
        for key, value in optional.items():
            if value in (None, "", []) or value is False:
                cur.pop(key, None)
            else:
                cur[key] = value
        return cur

    def _commit(self):
        """Pasa el formulario a la acción actual, solo si se editó."""
        if self._idx < 0 or self._form() == self._loaded_form:
            return
        self._actions[self._idx] = self._read_form()
        self._loaded_form = self._form()
        self._dirty = True

    def _add(self):
        self._commit()
        self._search_var.set("")
        self._actions.append({
            "label": tr("config.act_new_label"),
            "prompt": tr("config.act_new_prompt"),
            "section": tr("actions.custom_section"),
            "bootstyle": "info-outline",
            "shortcut": "",
        })
        self._dirty = True
        self._select(len(self._actions) - 1)

    def _move(self, delta: int):
        if self._idx < 0:
            return
        self._commit()
        new_idx = move_action(self._actions, self._idx, delta)
        if new_idx != self._idx:
            self._dirty = True
            self._idx = new_idx
        self._search_var.set("")
        self._refresh_list()

    def _delete(self):
        if len(self._actions) <= 1:
            self._status(tr("config.act_min_one"), _WARN)
            return
        if self._idx < 0:
            return
        name = action_name(self._actions[self._idx])
        if not messagebox.askyesno(APP_NAME, tr("actions_editor.delete_confirm", name=name), parent=self.window):
            return
        self._actions.pop(self._idx)
        self._dirty = True
        self._select(min(self._idx, len(self._actions) - 1))

    # ── Importar / exportar / guardar ───────────────────────
    def _import(self):
        path = filedialog.askopenfilename(
            parent=self.window,
            title=tr("config.act_import_title"),
            filetypes=[("JSON", "*.json"), (tr("config.all_files"), "*.*")],
        )
        if not path:
            return
        try:
            imported, warnings = import_actions(path)
        except Exception as e:
            log_exception()
            self._status(tr("config.act_import_err", error=e), _FM_DANGER)
            return
        self._actions = imported
        self._dirty = True
        self._search_var.set("")
        self._select(0)
        msg = tr("config.act_imported", count=len(imported))
        self._status(msg if not warnings else f"⚠️ {msg} ({warnings[0]})", _WARN if warnings else _FM_ACCENT_TEXT)

    def _export(self):
        self._commit()
        path = filedialog.asksaveasfilename(
            parent=self.window,
            title=tr("config.act_export_title"),
            defaultextension=".json",
            initialfile="escriba-acciones.json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        try:
            export_actions(path, self._actions)
            self._status(tr("config.act_exported", file=os.path.basename(path)), _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.act_export_err", error=e), _FM_DANGER)

    def save(self) -> bool:
        """Guarda y cierra; con avisos o errores la ventana sigue abierta para leerlos."""
        self._commit()
        try:
            warnings = save_actions(self._actions)
        except Exception as e:
            log_exception()
            self._status(tr("config.act_save_err", error=e), _FM_DANGER)
            return False
        self._dirty = False
        if self.on_saved:
            self.on_saved()
        if warnings:
            idx = self._idx
            self._actions, _ = load_actions()
            self._select(min(idx, len(self._actions) - 1))
            self._status(tr("config.act_saved_warn", warning=warnings[0]), _WARN)
            return False
        self._destroy()
        self.app.tooltip.show(tr("config.act_saved"), "success", 2200)
        return True

    def close(self) -> bool:
        """Cierra preguntando si hay cambios sin guardar. `False` si la ventana sigue abierta."""
        if not self.alive():
            return True
        if self.has_changes():
            answer = messagebox.askyesnocancel(APP_NAME, tr("actions_editor.unsaved"), parent=self.window)
            if answer is None:
                return False
            if answer:
                return self.save()
        self._destroy()
        return True

    def _destroy(self):
        self._cancel_test()
        self.window.destroy()
        self.window = None

    # ── Probar ──────────────────────────────────────────────
    def _show_test_output(self, text: str, color: str = _FM_TEXT):
        self._test_out.configure(state="normal", fg=color)
        self._test_out.delete("1.0", tk.END)
        self._test_out.insert("1.0", text)
        self._test_out.configure(state="disabled")
        if text:
            if self._advanced_open and self._is_short():
                self._advanced_open = False
                self._sync_advanced()
            self._test_out.pack(fill=X, pady=(8, 0))
        else:
            self._test_out.pack_forget()

    def _cancel_test(self):
        if self._test_cancel is not None:
            self._test_cancel.set()
            self._test_cancel = None
            self._test_btn.configure(text=tr("actions_editor.test"))

    def _toggle_test(self):
        if self._test_cancel is not None:
            self._cancel_test()
            self._show_test_output("")
            return
        self._run_test()

    def _run_test(self):
        """Ejecuta el prompt tal como está en el formulario, sin guardarlo ni añadirlo al historial."""
        if self._idx < 0:
            return
        action = self._read_form()
        sample = self._sample_var.get().strip()
        if not sample and action.get("mode") not in ("compose", "both"):
            self._show_test_output(tr("actions_editor.test_no_text"), _WARN)
            return
        temp = action.get("temperature")
        if temp is not None and not (isinstance(temp, float) and 0.0 <= temp <= 2.0):
            self._show_test_output(tr("actions_editor.test_bad_temp"), _WARN)
            return
        extra = {"app": APP_NAME}
        inputs = extract_prompt_inputs(action["prompt"])
        if inputs:
            values = self.app.floating_menu._ask_prompt_inputs(action_name(action), inputs)
            if values is None or not self.alive():
                return
            extra.update(values)
        prompt = expand_prompt_vars(action["prompt"], extra_vars=extra)
        kwargs = {"apply_language": not is_translation_action(action)}
        if action.get("model"):
            kwargs["model"] = action["model"]
        if temp is not None:
            kwargs["temperature"] = temp

        cancel = self._test_cancel = threading.Event()
        self._test_btn.configure(text=tr("actions_editor.test_stop"))
        self._show_test_output(tr("result.generating"), _FM_MUTED)

        def done(text: str, color: str):
            if self._test_cancel is not cancel or not self.alive():
                return
            self._test_cancel = None
            self._test_btn.configure(text=tr("actions_editor.test"))
            self._show_test_output(text, color)

        def task():
            try:
                result, _provider = generate_text(prompt, sample, cancel_event=cancel, **kwargs)
                incomplete = is_incomplete(result)  # antes de transformar el texto
                if action.get("strip_markdown"):
                    result = strip_code_fences(result)
                if not result.strip():
                    text, color = tr("actions_editor.test_empty"), _WARN
                elif incomplete:
                    text, color = f"{tr('result.incomplete_notice')}\n\n{result}", _WARN
                else:
                    text, color = result, _FM_TEXT
            except CancelledByUser:
                return
            except Exception as exc:
                log_exception()
                text, color = str(exc), _FM_DANGER
            self.app.schedule(done, text, color)

        threading.Thread(target=task, daemon=True).start()
