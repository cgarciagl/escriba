"""
Escriba — Diálogos secundarios de configuración del lanzador (apps portables y carpetas).
"""

from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog

import ttkbootstrap as tb
from ttkbootstrap.constants import BOTH, BOTTOM, LEFT, RIGHT, W, X, Y

from escriba.core.config import ConfigManager, tr
from escriba.core.constants import APP_NAME
from escriba.ui.common import (
    _FM_ACCENT,
    _FM_ACCENT_FG,
    _FM_ACCENT_TEXT,
    _FM_BG,
    _FM_BORDER,
    _FM_CARD,
    _FM_MUTED,
    _FM_TEXT,
    MONO_FONT,
    UI_FONT,
    apply_dark_style,
    center_window,
    scaled,
)


class LauncherDialogsMixin:
    """Mixin con los diálogos de apps personalizadas y carpetas favoritas."""

    def _open_custom_apps_dialog(self):
        dlg = tb.Toplevel(self.window or self.app.root)
        dlg.title(tr("launcher.custom_title", app=APP_NAME))
        dlg.resizable(False, False)
        dlg.attributes("-topmost", True)
        apply_dark_style(dlg)
        center_window(dlg, 520, 500)

        frame = tk.Frame(dlg, bg=_FM_BG, padx=18, pady=14)
        frame.pack(fill=BOTH, expand=True)

        tk.Label(
            frame, text=tr("launcher.custom_hint"), font=(UI_FONT, 8),
            bg=_FM_BG, fg=_FM_MUTED, wraplength=scaled(dlg, 470), justify=LEFT,
        ).pack(anchor=W, pady=(0, 10))

        raw = ConfigManager.get("launcher_custom_apps", []) or []
        items: list[dict] = [dict(a) for a in raw if isinstance(a, dict) and a.get("name") and a.get("target")]

        list_frame = tk.Frame(frame, bg=_FM_BG)
        listbox = tk.Listbox(
            list_frame, height=5, bg=_FM_CARD, fg=_FM_TEXT, selectbackground=_FM_ACCENT,
            selectforeground=_FM_ACCENT_FG, font=(UI_FONT, 9), relief="flat",
            highlightthickness=1, highlightbackground=_FM_BORDER, activestyle="none",
        )
        listbox.pack(side=LEFT, fill=BOTH, expand=True)
        sb = tb.Scrollbar(list_frame, orient="vertical", command=listbox.yview,
                          style="Escriba.Vertical.TScrollbar")
        sb.pack(side=RIGHT, fill=Y)
        listbox.configure(yscrollcommand=sb.set)

        name_var = tk.StringVar()
        path_var = tk.StringVar()
        args_var = tk.StringVar()
        status_var = tk.StringVar()

        def _refresh_list():
            listbox.delete(0, tk.END)
            for it in items:
                listbox.insert(tk.END, f"◆  {it['name']}  —  {it['target']}")

        def _persist():
            ConfigManager.set("launcher_custom_apps", items)

        def _browse():
            ftypes = [
                (tr("launcher.custom_executables"), "*.exe *.bat *.cmd *.lnk *.app"),
                (tr("config.all_files"), "*.*"),
            ]
            chosen = filedialog.askopenfilename(
                parent=dlg,
                title=tr("launcher.custom_browse_title"),
                filetypes=ftypes,
            )
            if not chosen:
                return
            path_var.set(chosen)
            if not name_var.get().strip():
                stem = os.path.splitext(os.path.basename(chosen))[0]
                name_var.set(stem)

        def _add():
            name = name_var.get().strip()
            target = path_var.get().strip().strip('"')
            args = args_var.get().strip()
            if not name or not target:
                status_var.set(tr("launcher.custom_need_fields"))
                return
            entry = {"name": name, "target": target}
            if args:
                entry["args"] = args
            items[:] = [it for it in items if it["name"].lower() != name.lower()]
            items.append(entry)
            _persist()
            _refresh_list()
            name_var.set("")
            path_var.set("")
            args_var.set("")
            status_var.set(tr("launcher.custom_added", name=name))

        def _remove():
            sel = listbox.curselection()
            if not sel:
                return
            idx = sel[0]
            if 0 <= idx < len(items):
                items.pop(idx)
                _persist()
                _refresh_list()
                status_var.set(tr("launcher.custom_removed"))

        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(side=BOTTOM, fill=X)
        tb.Button(btns, text=tr("launcher.custom_remove"), style="Escriba.TButton",
                  command=_remove).pack(side=LEFT)
        tb.Button(btns, text=tr("common.close"), style="Escriba.TButton",
                  command=dlg.destroy).pack(side=RIGHT, padx=(6, 0))
        tb.Button(btns, text=tr("launcher.custom_add"), bootstyle="warning",
                  command=_add).pack(side=RIGHT)

        tk.Label(frame, textvariable=status_var, font=(UI_FONT, 8),
                 bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=BOTTOM, anchor=W, pady=(0, 6))

        form = tk.Frame(frame, bg=_FM_BG)
        form.pack(side=BOTTOM, fill=X, pady=(0, 8))

        tk.Label(form, text=tr("launcher.custom_name"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tb.Entry(form, textvariable=name_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, ipady=2, pady=(2, 6))

        tk.Label(form, text=tr("launcher.custom_path"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        path_row = tk.Frame(form, bg=_FM_BG)
        path_row.pack(fill=X, pady=(2, 6))
        tb.Entry(path_row, textvariable=path_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(side=LEFT, fill=X, expand=True, ipady=2, padx=(0, 6))
        tb.Button(path_row, text=tr("launcher.custom_browse"), style="Escriba.TButton",
                  command=_browse).pack(side=RIGHT, ipady=1)

        tk.Label(form, text=tr("launcher.custom_args"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)
        tb.Entry(form, textvariable=args_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, ipady=2, pady=(2, 6))

        list_frame.pack(fill=BOTH, expand=True, pady=(0, 10))

        _refresh_list()
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        dlg.grab_set()

    # ── Carpetas favoritas del lanzador ─────────────────────
    def _open_folders_dialog(self):
        dlg = tb.Toplevel(self.window or self.app.root)
        dlg.title(tr("launcher.folder_title", app=APP_NAME))
        dlg.resizable(False, False)
        dlg.attributes("-topmost", True)
        apply_dark_style(dlg)
        center_window(dlg, 560, 580)

        frame = tk.Frame(dlg, bg=_FM_BG, padx=18, pady=14)
        frame.pack(fill=BOTH, expand=True)

        tk.Label(
            frame, text=tr("launcher.folder_hint"), font=(UI_FONT, 8),
            bg=_FM_BG, fg=_FM_MUTED, wraplength=scaled(dlg, 510), justify=LEFT,
        ).pack(anchor=W, pady=(0, 10))

        mode_options = [
            ("explorer", tr("launcher.folder_opt_explorer")),
            ("terminal", tr("launcher.folder_opt_terminal")),
            ("vscode", tr("launcher.folder_opt_vscode")),
            ("zed", tr("launcher.folder_opt_zed")),
            ("custom", tr("launcher.folder_opt_custom")),
        ]
        editor_options = [
            ("vscode", tr("launcher.folder_opt_vscode")),
            ("zed", tr("launcher.folder_opt_zed")),
            ("custom", tr("launcher.folder_opt_custom")),
        ]
        id_to_lbl = dict(mode_options)
        lbl_to_id = {v: k for k, v in mode_options}

        raw = ConfigManager.get("launcher_folders", []) or []
        items: list[dict] = [
            dict(f) for f in raw if isinstance(f, dict) and f.get("name") and f.get("path")
        ]

        list_frame = tk.Frame(frame, bg=_FM_BG)
        listbox = tk.Listbox(
            list_frame, height=5, bg=_FM_CARD, fg=_FM_TEXT, selectbackground=_FM_ACCENT,
            selectforeground=_FM_ACCENT_FG, font=(UI_FONT, 9), relief="flat",
            highlightthickness=1, highlightbackground=_FM_BORDER, activestyle="none",
        )
        listbox.pack(side=LEFT, fill=BOTH, expand=True)
        sb = tb.Scrollbar(list_frame, orient="vertical", command=listbox.yview,
                          style="Escriba.Vertical.TScrollbar")
        sb.pack(side=RIGHT, fill=Y)
        listbox.configure(yscrollcommand=sb.set)

        name_var = tk.StringVar()
        path_var = tk.StringVar()
        open_with_var = tk.StringVar(value=id_to_lbl["explorer"])
        cur_editor = str(ConfigManager.get("launcher_folder_editor", "vscode") or "vscode")
        editor_var = tk.StringVar(value=id_to_lbl.get(cur_editor, id_to_lbl["vscode"]))
        custom_editor_var = tk.StringVar(
            value=str(ConfigManager.get("launcher_folder_custom_editor", "") or "")
        )
        status_var = tk.StringVar()

        def _refresh_list():
            listbox.delete(0, tk.END)
            for it in items:
                m_lbl = id_to_lbl.get(it.get("open_with", "explorer"), id_to_lbl["explorer"])
                listbox.insert(tk.END, f"▣  {it['name']}  [{m_lbl}]  —  {it['path']}")

        def _persist():
            ConfigManager.set("launcher_folders", items)
            ConfigManager.set("launcher_folder_editor", lbl_to_id.get(editor_var.get(), "vscode"))
            ConfigManager.set("launcher_folder_custom_editor", custom_editor_var.get().strip())

        def _browse_folder():
            chosen = filedialog.askdirectory(
                parent=dlg,
                title=tr("launcher.folder_browse_title"),
            )
            if not chosen:
                return
            path_var.set(os.path.normpath(chosen))
            if not name_var.get().strip():
                base = os.path.basename(os.path.normpath(chosen))
                if base:
                    name_var.set(base)

        def _browse_editor():
            ftypes = [
                (tr("launcher.custom_executables"), "*.exe *.bat *.cmd *.lnk *.app"),
                (tr("config.all_files"), "*.*"),
            ]
            chosen = filedialog.askopenfilename(
                parent=dlg,
                title=tr("launcher.custom_browse_title"),
                filetypes=ftypes,
            )
            if chosen:
                custom_editor_var.set(chosen)
                _persist()

        def _add():
            name = name_var.get().strip()
            path = path_var.get().strip().strip('"')
            if not name or not path:
                status_var.set(tr("launcher.folder_need_fields"))
                return
            mode_id = lbl_to_id.get(open_with_var.get(), "explorer")
            entry = {"name": name, "path": path, "open_with": mode_id}
            if mode_id == "custom" and custom_editor_var.get().strip():
                entry["custom_cmd"] = custom_editor_var.get().strip()
            items[:] = [it for it in items if it["name"].lower() != name.lower()]
            items.append(entry)
            _persist()
            _refresh_list()
            name_var.set("")
            path_var.set("")
            status_var.set(tr("launcher.folder_added", name=name))

        def _remove():
            sel = listbox.curselection()
            if not sel:
                return
            idx = sel[0]
            if 0 <= idx < len(items):
                items.pop(idx)
                _persist()
                _refresh_list()
                status_var.set(tr("launcher.folder_removed"))

        def _close():
            _persist()
            dlg.destroy()

        btns = tk.Frame(frame, bg=_FM_BG)
        btns.pack(side=BOTTOM, fill=X)
        tb.Button(btns, text=tr("launcher.custom_remove"), style="Escriba.TButton",
                  command=_remove).pack(side=LEFT)
        tb.Button(btns, text=tr("common.close"), style="Escriba.TButton",
                  command=_close).pack(side=RIGHT, padx=(6, 0))
        tb.Button(btns, text=tr("launcher.custom_add"), bootstyle="warning",
                  command=_add).pack(side=RIGHT)

        tk.Label(frame, textvariable=status_var, font=(UI_FONT, 8),
                 bg=_FM_BG, fg=_FM_ACCENT_TEXT).pack(side=BOTTOM, anchor=W, pady=(0, 6))

        form = tk.Frame(frame, bg=_FM_BG)
        form.pack(side=BOTTOM, fill=X, pady=(0, 8))

        tk.Label(form, text=tr("launcher.folder_name"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tb.Entry(form, textvariable=name_var, font=(UI_FONT, 9),
                 style="Escriba.TEntry").pack(fill=X, ipady=2, pady=(2, 6))

        tk.Label(form, text=tr("launcher.folder_path"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        path_row = tk.Frame(form, bg=_FM_BG)
        path_row.pack(fill=X, pady=(2, 6))
        tb.Entry(path_row, textvariable=path_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(side=LEFT, fill=X, expand=True, ipady=2, padx=(0, 6))
        tb.Button(path_row, text=tr("launcher.custom_browse"), style="Escriba.TButton",
                  command=_browse_folder).pack(side=RIGHT, ipady=1)

        opts_row = tk.Frame(form, bg=_FM_BG)
        opts_row.pack(fill=X, pady=(2, 6))
        left_col = tk.Frame(opts_row, bg=_FM_BG)
        left_col.pack(side=LEFT, fill=X, expand=True, padx=(0, 8))
        tk.Label(left_col, text=tr("launcher.folder_open_with"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        tb.Combobox(
            left_col, textvariable=open_with_var,
            values=[lbl for _, lbl in mode_options],
            state="readonly", style="Escriba.TCombobox", font=(UI_FONT, 9),
        ).pack(fill=X, pady=(2, 0))

        right_col = tk.Frame(opts_row, bg=_FM_BG)
        right_col.pack(side=RIGHT, fill=X, expand=True)
        tk.Label(right_col, text=tr("launcher.folder_editor_label"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_TEXT).pack(anchor=W)
        ed_combo = tb.Combobox(
            right_col, textvariable=editor_var,
            values=[lbl for _, lbl in editor_options],
            state="readonly", style="Escriba.TCombobox", font=(UI_FONT, 9),
        )
        ed_combo.pack(fill=X, pady=(2, 0))
        ed_combo.bind("<<ComboboxSelected>>", lambda e: _persist())

        tk.Label(form, text=tr("launcher.folder_custom_editor"), font=(UI_FONT, 8, "bold"),
                 bg=_FM_BG, fg=_FM_MUTED).pack(anchor=W)
        ed_row = tk.Frame(form, bg=_FM_BG)
        ed_row.pack(fill=X, pady=(2, 4))
        tb.Entry(ed_row, textvariable=custom_editor_var, font=(MONO_FONT, 9),
                 style="Escriba.TEntry").pack(side=LEFT, fill=X, expand=True, ipady=2, padx=(0, 6))
        tb.Button(ed_row, text=tr("launcher.custom_browse"), style="Escriba.TButton",
                  command=_browse_editor).pack(side=RIGHT, ipady=1)

        list_frame.pack(fill=BOTH, expand=True, pady=(0, 10))

        _refresh_list()
        dlg.bind("<Escape>", lambda e: _close())
        dlg.protocol("WM_DELETE_WINDOW", _close)
        dlg.grab_set()

    # ── Actualizaciones ─────────────────────────────────────
