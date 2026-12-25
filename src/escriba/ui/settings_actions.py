"""
Escriba — Pestaña del editor visual de acciones de IA para ConfigWindow.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import ttkbootstrap as tb
from ttkbootstrap.constants import BOTH, LEFT, RIGHT, W, X, Y

from escriba.assistant.actions import export_actions, import_actions, load_actions, save_actions, write_defaults
from escriba.core.config import tr
from escriba.core.constants import APP_NAME
from escriba.core.log import log_exception
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_ACCENT_FG,
    _FM_ACCENT_TEXT,
    _FM_BG,
    _FM_BORDER,
    _FM_CARD,
    _FM_DANGER,
    _FM_TEXT,
    _FM_WARNING,
    MONO_FONT,
    UI_FONT,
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


class ActionsTabMixin:
    """Mixin con la pestaña y el editor visual de acciones IA de ConfigWindow."""

    def _build_actions_tab(self, tab):
        self._edited_actions, _ = load_actions()
        self._selected_action_idx = 0 if self._edited_actions else -1
        self._actions_dirty = False

        cols = tk.Frame(tab, bg=_FM_BG)
        cols.pack(fill=BOTH, expand=True)

        left = tk.Frame(cols, bg=_FM_BG, width=180)
        left.pack(side=LEFT, fill=Y, padx=(0, 12))
        left.pack_propagate(False)

        self._act_listbox = tk.Listbox(
            left, bg=_FM_CARD, fg=_FM_TEXT, selectbackground=_FM_ACCENT,
            selectforeground=_FM_ACCENT_FG, relief="flat", highlightthickness=1,
            highlightbackground=_FM_BORDER, font=(UI_FONT, 9), exportselection=False,
        )
        self._act_listbox.pack(fill=BOTH, expand=True, pady=(0, 6))
        self._act_listbox.bind("<<ListboxSelect>>", self._on_action_select)

        lbtns = tk.Frame(left, bg=_FM_BG)
        lbtns.pack(fill=X)
        for txt, cmd in (("+", self._act_add), ("▲", lambda: self._act_move(-1)),
                         ("▼", lambda: self._act_move(1)), ("🗑", self._act_delete)):
            tb.Button(lbtns, text=txt, style="Escriba.TButton", width=2,
                      command=cmd).pack(side=LEFT, expand=True, fill=X, padx=1)

        right = tk.Frame(cols, bg=_FM_BG)
        right.pack(side=LEFT, fill=BOTH, expand=True)

        mode_labels = _mode_labels()
        self._act_label_var = tk.StringVar()
        self._act_section_var = tk.StringVar()
        self._act_shortcut_var = tk.StringVar()
        self._act_mode_var = tk.StringVar(value=mode_labels["selection"])
        self._act_temp_var = tk.StringVar()
        self._act_model_var = tk.StringVar()
        self._act_apps_var = tk.StringVar()
        self._act_auto_var = tk.BooleanVar()
        self._act_strip_md_var = tk.BooleanVar()

        self._title(right, tr("config.act_label"), pady=(0, 2))
        tb.Entry(right, textvariable=self._act_label_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, pady=(0, 6))

        meta = tk.Frame(right, bg=_FM_BG)
        meta.pack(fill=X, pady=(0, 6))
        c1 = tk.Frame(meta, bg=_FM_BG)
        c1.pack(side=LEFT, fill=X, expand=True, padx=(0, 6))
        self._title(c1, tr("config.act_section"), pady=(0, 2))
        tb.Entry(c1, textvariable=self._act_section_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry", width=14).pack(fill=X)
        c2 = tk.Frame(meta, bg=_FM_BG)
        c2.pack(side=LEFT, fill=X, expand=True)
        self._title(c2, tr("config.act_shortcut"), pady=(0, 2))
        tb.Entry(c2, textvariable=self._act_shortcut_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry", width=12).pack(fill=X)

        adv = tk.Frame(right, bg=_FM_BG)
        adv.pack(fill=X, pady=(0, 6))
        a1 = tk.Frame(adv, bg=_FM_BG)
        a1.pack(side=LEFT, fill=X, expand=True, padx=(0, 6))
        self._title(a1, tr("config.act_mode"), pady=(0, 2))
        tb.Combobox(
            a1, textvariable=self._act_mode_var, values=list(mode_labels.values()),
            state="readonly", style="Escriba.TCombobox", font=(UI_FONT, 8), width=14,
        ).pack(fill=X)
        a2 = tk.Frame(adv, bg=_FM_BG)
        a2.pack(side=LEFT, padx=(0, 6))
        self._title(a2, tr("config.act_temp"), pady=(0, 2))
        tb.Entry(a2, textvariable=self._act_temp_var, font=(MONO_FONT, 8),
                 style="Escriba.TEntry", width=6).pack(fill=X)
        a3 = tk.Frame(adv, bg=_FM_BG)
        a3.pack(side=LEFT, fill=X, expand=True)
        self._title(a3, tr("config.act_model"), pady=(0, 2))
        tb.Entry(a3, textvariable=self._act_model_var, font=(MONO_FONT, 8),
                 style="Escriba.TEntry").pack(fill=X)

        self._title(right, tr("config.act_apps"), pady=(0, 2))
        tb.Entry(right, textvariable=self._act_apps_var, font=(MONO_FONT, 8),
                 style="Escriba.TEntry").pack(fill=X, pady=(0, 6))

        tb.Checkbutton(right, text=tr("config.act_auto"),
                       variable=self._act_auto_var, bootstyle="warning").pack(anchor=W, pady=(0, 3))
        tb.Checkbutton(right, text=tr("config.act_strip_md"),
                       variable=self._act_strip_md_var, bootstyle="warning").pack(anchor=W, pady=(0, 6))

        self._title(right, tr("config.act_prompt"), pady=(0, 2))
        self._act_prompt_txt = tk.Text(
            right, height=3, wrap=tk.WORD, font=(UI_FONT, 9),
            bg=_FM_CARD, fg=_FM_TEXT, insertbackground=_FM_ACCENT,
            relief="flat", highlightthickness=1, highlightbackground=_FM_BORDER, padx=6, pady=6,
        )
        self._act_prompt_txt.pack(fill=BOTH, expand=True, pady=(0, 8))

        act_btns = tk.Frame(right, bg=_FM_BG)
        act_btns.pack(fill=X)
        tb.Button(act_btns, text=tr("config.act_import"), style="Escriba.TButton",
                  command=self._import_actions).pack(side=LEFT, padx=(0, 4))
        tb.Button(act_btns, text=tr("config.act_export"), style="Escriba.TButton",
                  command=self._export_actions).pack(side=LEFT)
        tb.Button(act_btns, text=tr("config.act_save"), style="Escriba.TButton",
                  command=self._save_visual_actions).pack(side=RIGHT)

        self._refresh_actions_listbox()

    def _refresh_actions_listbox(self):
        self._act_listbox.delete(0, tk.END)
        for a in self._edited_actions:
            self._act_listbox.insert(tk.END, a["label"])
        if 0 <= self._selected_action_idx < len(self._edited_actions):
            self._act_listbox.selection_set(self._selected_action_idx)
            self._load_action_fields(self._selected_action_idx)

    def _load_action_fields(self, idx: int):
        if not (0 <= idx < len(self._edited_actions)):
            return
        a = self._edited_actions[idx]
        mode_labels = _mode_labels()
        self._act_label_var.set(a.get("label", ""))
        self._act_section_var.set(a.get("section", ""))
        self._act_shortcut_var.set(a.get("shortcut", ""))
        mode_key = a.get("mode", "selection") or "selection"
        self._act_mode_var.set(mode_labels.get(mode_key, mode_labels["selection"]))
        temp = a.get("temperature")
        self._act_temp_var.set("" if temp is None else str(temp))
        self._act_model_var.set(a.get("model", ""))
        self._act_apps_var.set(", ".join(a.get("apps", [])))
        self._act_auto_var.set(bool(a.get("auto_replace", False)))
        self._act_strip_md_var.set(bool(a.get("strip_markdown", False)))
        self._act_prompt_txt.delete("1.0", tk.END)
        self._act_prompt_txt.insert("1.0", a.get("prompt", ""))

    def _commit_current_action(self) -> bool:
        idx = self._selected_action_idx
        if not (0 <= idx < len(self._edited_actions)):
            return False
        cur = self._edited_actions[idx]
        before = dict(cur)

        cur["label"] = self._act_label_var.get().strip() or cur["label"]
        cur["section"] = self._act_section_var.get().strip() or tr("actions.default_section")
        cur["shortcut"] = self._act_shortcut_var.get().strip()
        if self._act_auto_var.get():
            cur["auto_replace"] = True
        else:
            cur.pop("auto_replace", None)
        if self._act_strip_md_var.get():
            cur["strip_markdown"] = True
        else:
            cur.pop("strip_markdown", None)
        cur["prompt"] = self._act_prompt_txt.get("1.0", "end-1c").strip() or cur["prompt"]

        label_to_mode = {v: k for k, v in _mode_labels().items()}
        mode = label_to_mode.get(self._act_mode_var.get(), "selection")
        if mode == "selection":
            cur.pop("mode", None)
        else:
            cur["mode"] = mode

        raw_temp = self._act_temp_var.get().strip()
        if raw_temp:
            try:
                cur["temperature"] = round(float(raw_temp), 2)
            except ValueError:
                cur["temperature"] = raw_temp
        else:
            cur.pop("temperature", None)

        model = self._act_model_var.get().strip()
        if model:
            cur["model"] = model
        else:
            cur.pop("model", None)

        apps = [p.strip().lower() for p in self._act_apps_var.get().split(",") if p.strip()]
        if apps:
            cur["apps"] = apps
        else:
            cur.pop("apps", None)

        changed = cur != before
        if changed:
            self._actions_dirty = True
        return changed

    def _on_action_select(self, event):
        sel = self._act_listbox.curselection()
        if not sel:
            return
        self._commit_current_action()
        self._selected_action_idx = sel[0]
        self._load_action_fields(self._selected_action_idx)

    def _act_add(self):
        self._commit_current_action()
        self._edited_actions.append({
            "label": tr("config.act_new_label"),
            "prompt": tr("config.act_new_prompt"),
            "section": tr("actions.custom_section"),
            "bootstyle": "info-outline",
            "shortcut": "",
            "auto_replace": False,
        })
        self._actions_dirty = True
        self._selected_action_idx = len(self._edited_actions) - 1
        self._refresh_actions_listbox()

    def _act_move(self, delta: int):
        idx = self._selected_action_idx
        new_idx = idx + delta
        if not (0 <= idx < len(self._edited_actions) and 0 <= new_idx < len(self._edited_actions)):
            return
        self._commit_current_action()
        self._edited_actions[idx], self._edited_actions[new_idx] = (
            self._edited_actions[new_idx], self._edited_actions[idx]
        )
        self._actions_dirty = True
        self._selected_action_idx = new_idx
        self._refresh_actions_listbox()

    def _act_delete(self):
        if len(self._edited_actions) <= 1:
            self._status(tr("config.act_min_one"), _WARN)
            return
        idx = self._selected_action_idx
        if 0 <= idx < len(self._edited_actions):
            self._edited_actions.pop(idx)
            self._actions_dirty = True
            self._selected_action_idx = min(idx, len(self._edited_actions) - 1)
            self._refresh_actions_listbox()

    def _import_actions(self):
        path = filedialog.askopenfilename(
            parent=self.window,
            title=tr("config.act_import_title"),
            filetypes=[("JSON", "*.json"), (tr("config.all_files"), "*.*")],
        )
        if not path:
            return
        try:
            imported, warnings = import_actions(path)
            self._edited_actions = imported
            self._selected_action_idx = 0
            self._actions_dirty = True
            self._refresh_actions_listbox()
            msg = tr("config.act_imported", count=len(imported))
            self._status(msg if not warnings else f"⚠️ {msg} ({warnings[0]})",
                         _WARN if warnings else _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.act_import_err", error=e), _FM_DANGER)

    def _export_actions(self):
        self._commit_current_action()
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
            export_actions(path, self._edited_actions)
            self._status(tr("config.act_exported", file=os.path.basename(path)), _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.act_export_err", error=e), _FM_DANGER)

    def _save_visual_actions(self):
        self._commit_current_action()
        try:
            warnings = save_actions(self._edited_actions)
            self._edited_actions, _ = load_actions()
            self._actions_dirty = False
            self._refresh_actions_listbox()
            if warnings:
                self._status(tr("config.act_saved_warn", warning=warnings[0]), _WARN)
            else:
                self._status(tr("config.act_saved"), _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.act_save_err", error=e), _FM_DANGER)


    def _edit_actions(self):
        try:
            path = write_defaults()
            open_in_editor(path)
            self._status(tr("config.editing_actions", path=path), _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.open_actions_err", error=e), _FM_DANGER)

    def _reset_actions(self):
        if not messagebox.askyesno(
            APP_NAME, tr("config.reset_confirm"), parent=self.window):
            return
        try:
            write_defaults(overwrite=True)
            self._edited_actions, _ = load_actions()
            self._actions_dirty = False
            self._selected_action_idx = 0 if self._edited_actions else -1
            self._refresh_actions_listbox()
            self._status(tr("config.reset_ok"), _FM_ACCENT_TEXT)
        except Exception as e:
            log_exception()
            self._status(tr("config.reset_err", error=e), _FM_DANGER)

    # ── Programas portables / personalizados del lanzador ───

    def _save_pending_actions(self) -> str | None:
        """Guarda las acciones editadas si hay cambios.

        Devuelve el aviso a mostrar (vacío si no hay), o `None` si falló el guardado.
        """
        if not (self._commit_current_action() or self._actions_dirty):
            return ""
        try:
            warnings = save_actions(self._edited_actions)
            self._edited_actions, _ = load_actions()
            self._actions_dirty = False
            if self._alive():
                self._refresh_actions_listbox()
        except Exception as e:
            log_exception()
            self._status(tr("config.act_save_err", error=e), _FM_DANGER)
            return None
        return tr("config.actions_warn", warning=warnings[0]) if warnings else ""
