"""
Escriba — Pestañas de los pilares en ConfigWindow: «Asistente», «Lanzador» y «Captura»
(atajos, comportamiento y activación de cada módulo con su indicador de estado).
"""

from __future__ import annotations

import tkinter as tk

import ttkbootstrap as tb
from ttkbootstrap.constants import LEFT, W, X

from escriba.core.config import ConfigManager, tr
from escriba.core.constants import (
    CAPTURE_HOTKEY_PRESETS,
    DEFAULT_CAPTURE_ACTION,
    DEFAULT_CAPTURE_HOTKEY,
    DEFAULT_DICTATE_HOTKEY,
    DEFAULT_HOTKEY,
    DEFAULT_LAUNCHER_HOTKEY,
    DEFAULT_PICKER_HOTKEY,
    DEFAULT_REPEAT_HOTKEY,
    DICTATE_HOTKEY_PRESETS,
    HISTORY_FILE,
    HOTKEY_PRESETS,
    LAUNCHER_HOTKEY_PRESETS,
    PICKER_HOTKEY_PRESETS,
    REPEAT_HOTKEY_PRESETS,
)
from escriba.ui.settings_dialogs import open_snippets_dialog
from escriba.ui.common import (
    _FM_CARD,
    _FM_MUTED,
    _FM_SUCCESS,
    MONO_FONT,
    UI_FONT,
)


def resolve_hotkey_conflicts(
    new_hotkey: str,
    new_repeat: str,
    new_launcher: str,
    new_capture: str,
    *,
    launcher_enabled: bool = True,
    capture_enabled: bool = True,
) -> tuple[str, str, str, str, str]:
    """Normaliza los 4 atajos y desactiva los secundarios que entren en conflicto.

    Devuelve `(hotkey, repeat, launcher, capture, note)`.
    """
    hotkey = (new_hotkey or "").strip() or DEFAULT_HOTKEY
    repeat = (new_repeat or "").strip()
    launcher = (new_launcher or "").strip()
    capture = (new_capture or "").strip()
    note = ""

    used = {hotkey.lower()}
    if repeat and repeat.lower() in used:
        repeat = ""
        note += tr("config.repeat_conflict")
    elif repeat:
        used.add(repeat.lower())

    if launcher_enabled:
        if launcher and launcher.lower() in used:
            launcher = ""
            note += tr("config.launcher_conflict")
        elif launcher:
            used.add(launcher.lower())

    if capture_enabled:
        if capture and capture.lower() in used:
            capture = ""
            note += tr("config.capture_conflict")

    return hotkey, repeat, launcher, capture, note


def resolve_tool_hotkeys(
    used: list[str], picker: str, dictate: str, *, picker_enabled: bool = True,
) -> tuple[str, str, str]:
    """Normaliza los atajos opcionales (cuentagotas y dictado) y omite los que choquen.

    `used` son los atajos ya asignados. Devuelve `(picker, dictate, note)`.
    """
    taken = {u.strip().lower() for u in used if u and u.strip()}
    picker = (picker or "").strip()
    dictate = (dictate or "").strip()
    note = ""
    if picker and picker_enabled:
        if picker.lower() in taken:
            picker = ""
            note += tr("config.picker_conflict")
        else:
            taken.add(picker.lower())
    if dictate and dictate.lower() in taken:
        dictate = ""
        note += tr("config.dictate_conflict")
    return picker, dictate, note


class ModuleTabsMixin:
    """Pestañas Asistente / Lanzador / Captura de `ConfigWindow` y sincronización de módulos activos."""

    # ── Pestaña 2: Asistente de texto ───────────────────────
    def _build_assistant_tab(self, tab):
        hk_card = self._card(
            tab,
            tr("config.assistant_shortcuts_card"),
            subtitle=tr("config.assistant_shortcuts_hint"),
        )
        current_hk = ConfigManager.get("hotkey") or DEFAULT_HOTKEY
        self.hotkey_var = tk.StringVar(value=current_hk)
        presets = list(HOTKEY_PRESETS)
        if current_hk not in presets:
            presets.insert(0, current_hk)
        hk_row = self._field_row(hk_card, tr("config.hotkey"), width=18, pady=(0, 8))
        tb.Combobox(
            hk_row, textvariable=self.hotkey_var, values=presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        ).pack(side=LEFT)

        current_rep = ConfigManager.get("repeat_hotkey", DEFAULT_REPEAT_HOTKEY) or ""
        self.repeat_hotkey_var = tk.StringVar(value=current_rep)
        rep_presets = list(REPEAT_HOTKEY_PRESETS)
        if current_rep not in rep_presets:
            rep_presets.insert(0, current_rep)
        rep_row = self._field_row(hk_card, tr("config.repeat_hotkey"), width=18, pady=(0, 8))
        tb.Combobox(
            rep_row, textvariable=self.repeat_hotkey_var, values=rep_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        ).pack(side=LEFT)

        # Sin font= propio: otra fuente más en esta ventana tumba Tk/X11 de Ubuntu 22.04
        # (segfault en Tk_AllocFontFromObj al abrir la bienvenida). Ver AGENTS.md.
        current_dic = self._saved_hotkey("dictate_hotkey", DEFAULT_DICTATE_HOTKEY)
        self.dictate_hotkey_var = tk.StringVar(value=current_dic)
        dic_presets = list(DICTATE_HOTKEY_PRESETS)
        if current_dic not in dic_presets:
            dic_presets.insert(0, current_dic)
        dic_row = self._field_row(hk_card, tr("config.dictate_hotkey"), width=18, pady=(0, 0))
        tb.Combobox(
            dic_row, textvariable=self.dictate_hotkey_var, values=dic_presets,
            style="Escriba.TCombobox", width=22,
        ).pack(side=LEFT)

        beh_card = self._card(tab, tr("config.assistant_behavior_card"))
        self.streaming_var = tk.BooleanVar(value=bool(ConfigManager.get("streaming", True)))
        tb.Checkbutton(
            beh_card, text=tr("config.streaming"),
            variable=self.streaming_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W, pady=(0, 8))

        self.rich_paste_var = tk.BooleanVar(value=bool(ConfigManager.get("rich_paste", False)))
        tb.Checkbutton(
            beh_card, text=tr("config.rich_paste"),
            variable=self.rich_paste_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W, pady=(0, 8))

        self.persist_history_var = tk.BooleanVar(value=bool(ConfigManager.get("persist_history", True)))
        tb.Checkbutton(
            beh_card, text=tr("config.persist_history"),
            variable=self.persist_history_var, style="Card.warning.TCheckbutton",
        ).pack(anchor=W)

        act_card = self._card(
            tab, tr("config.menu_actions"), subtitle=tr("config.menu_actions_hint"), pady=(0, 0)
        )
        act_row = tk.Frame(act_card, bg=_FM_CARD)
        act_row.pack(fill=X)
        tb.Button(
            act_row, text=tr("config.open_actions"), style="Card.Escriba.TButton",
            command=self._edit_actions,
        ).pack(side=LEFT, expand=True, fill=X, padx=(0, 8), ipady=3)
        tb.Button(
            act_row, text=tr("config.reset_actions"), style="Card.Escriba.TButton",
            command=self._reset_actions,
        ).pack(side=LEFT, expand=True, fill=X, ipady=3)

    # ── Pestaña 4: Lanzador universal ───────────────────────
    def _build_launcher_tab(self, tab):
        mod_card, self._launcher_badge = self._card(
            tab,
            tr("config.launcher_module_card"),
            subtitle=tr("config.launcher_module_hint"),
            with_badge=True,
        )
        self.module_launcher_var = tk.BooleanVar(
            value=self._module_flag("module_launcher_enabled")
        )
        tb.Checkbutton(
            mod_card, text=tr("config.launcher_enable_chk"),
            variable=self.module_launcher_var, style="Card.warning.TCheckbutton",
            command=self._sync_module_controls,
        ).pack(anchor=W)

        cfg_card = self._card(tab, tr("config.launcher_config_card"))
        current_lhk = self._saved_hotkey("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY)
        self.launcher_hotkey_var = tk.StringVar(value=current_lhk)
        lhk_presets = list(LAUNCHER_HOTKEY_PRESETS)
        if current_lhk not in lhk_presets:
            lhk_presets.insert(0, current_lhk)
        lhk_row = self._field_row(cfg_card, tr("config.launcher_hotkey"), width=18, pady=(0, 10))
        self._launcher_hotkey_cb = tb.Combobox(
            lhk_row, textvariable=self.launcher_hotkey_var, values=lhk_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        )
        self._launcher_hotkey_cb.pack(side=LEFT)

        btn_row = tk.Frame(cfg_card, bg=_FM_CARD)
        btn_row.pack(fill=X)
        self._launcher_custom_btn = tb.Button(
            btn_row, text=tr("config.launcher_custom_btn"), style="Card.Escriba.TButton",
            command=self._open_custom_apps_dialog,
        )
        self._launcher_custom_btn.pack(side=LEFT, expand=True, fill=X, padx=(0, 8), ipady=3)
        self._launcher_folders_btn = tb.Button(
            btn_row, text=tr("config.launcher_folders_btn"), style="Card.Escriba.TButton",
            command=self._open_folders_dialog,
        )
        self._launcher_folders_btn.pack(side=LEFT, expand=True, fill=X, ipady=3)
        self._launcher_snippets_btn = tb.Button(
            cfg_card, text=tr("config.launcher_snippets_btn"), style="Card.Escriba.TButton",
            command=lambda: open_snippets_dialog(self.window or self.app.root),
        )
        self._launcher_snippets_btn.pack(fill=X, pady=(8, 0), ipady=3)

        cb_card, self._clipboard_badge = self._card(
            tab,
            tr("config.launcher_clipboard_card"),
            subtitle=tr("config.launcher_clipboard_hint"),
            with_badge=True,
            pady=(0, 0),
        )
        self.clipboard_history_var = tk.BooleanVar(
            value=self._module_flag("clipboard_history_enabled")
        )
        self._clipboard_hist_chk = tb.Checkbutton(
            cb_card, text=tr("config.launcher_clipboard_chk"),
            variable=self.clipboard_history_var, style="Card.warning.TCheckbutton",
            command=self._sync_module_controls,
        )
        self._clipboard_hist_chk.pack(anchor=W)

    # ── Pestaña 5: Captura y editor de pantalla ─────────────
    def _build_capture_tab(self, tab):
        mod_card, self._capture_badge = self._card(
            tab,
            tr("config.capture_module_card"),
            subtitle=tr("config.capture_module_hint"),
            with_badge=True,
        )
        self.module_capture_var = tk.BooleanVar(
            value=self._module_flag("module_capture_enabled")
        )
        tb.Checkbutton(
            mod_card, text=tr("config.capture_enable_chk"),
            variable=self.module_capture_var, style="Card.warning.TCheckbutton",
            command=self._sync_module_controls,
        ).pack(anchor=W)

        cfg_card = self._card(tab, tr("config.capture_config_card"), pady=(0, 0))
        current_chk = self._saved_hotkey("capture_hotkey", DEFAULT_CAPTURE_HOTKEY)
        self.capture_hotkey_var = tk.StringVar(value=current_chk)
        chk_presets = list(CAPTURE_HOTKEY_PRESETS)
        if current_chk not in chk_presets:
            chk_presets.insert(0, current_chk)
        chk_row = self._field_row(cfg_card, tr("config.capture_hotkey"), width=18, pady=(0, 10))
        self._capture_hotkey_cb = tb.Combobox(
            chk_row, textvariable=self.capture_hotkey_var, values=chk_presets,
            style="Escriba.TCombobox", font=(MONO_FONT, 9), width=22,
        )
        self._capture_hotkey_cb.pack(side=LEFT)

        current_pick = self._saved_hotkey("picker_hotkey", DEFAULT_PICKER_HOTKEY)
        self.picker_hotkey_var = tk.StringVar(value=current_pick)
        pick_presets = list(PICKER_HOTKEY_PRESETS)
        if current_pick not in pick_presets:
            pick_presets.insert(0, current_pick)
        pick_row = self._field_row(cfg_card, tr("config.picker_hotkey"), width=18, pady=(0, 10))
        self._picker_hotkey_cb = tb.Combobox(
            pick_row, textvariable=self.picker_hotkey_var, values=pick_presets,
            style="Escriba.TCombobox", width=22,
        )
        self._picker_hotkey_cb.pack(side=LEFT)

        self._capture_after_map = [
            ("menu", tr("config.capture_after_menu")),
            ("copy", tr("config.capture_after_copy")),
            ("editor", tr("config.capture_after_editor")),
        ]
        cur_after = str(ConfigManager.get("capture_after_action", DEFAULT_CAPTURE_ACTION) or "menu")
        cur_after_lbl = dict(self._capture_after_map).get(cur_after, self._capture_after_map[0][1])
        self.capture_after_var = tk.StringVar(value=cur_after_lbl)
        after_row = self._field_row(cfg_card, tr("config.capture_after"), width=18, pady=(0, 0))
        self._capture_after_cb = tb.Combobox(
            after_row,
            textvariable=self.capture_after_var,
            values=[lbl for _, lbl in self._capture_after_map],
            state="readonly",
            style="Escriba.TCombobox",
            font=(UI_FONT, 9),
            width=36,
        )
        self._capture_after_cb.pack(side=LEFT)

        self._sync_module_controls()

    @staticmethod
    def _module_flag(key: str, default: bool = True) -> bool:
        val = ConfigManager.get(key, default)
        return default if val is None else bool(val)

    @staticmethod
    def _set_badge(label: tk.Label | None, active: bool):
        if not label:
            return
        label.configure(
            text=tr("config.status_active") if active else tr("config.status_inactive"),
            fg=_FM_SUCCESS if active else _FM_MUTED,
        )

    def _sync_module_controls(self):
        """Habilita o atenúa los controles y actualiza los indicadores de estado de cada módulo."""
        launcher_on = bool(self.module_launcher_var.get())
        l_state = "normal" if launcher_on else "disabled"
        self._launcher_hotkey_cb.configure(state=l_state)
        self._launcher_custom_btn.configure(state=l_state)
        self._launcher_folders_btn.configure(state=l_state)
        self._launcher_snippets_btn.configure(state=l_state)
        self._clipboard_hist_chk.configure(state=l_state)
        self._set_badge(getattr(self, "_launcher_badge", None), launcher_on)
        self._set_badge(
            getattr(self, "_clipboard_badge", None),
            launcher_on and bool(self.clipboard_history_var.get()),
        )

        cap_on = bool(self.module_capture_var.get())
        self._capture_hotkey_cb.configure(state="normal" if cap_on else "disabled")
        self._picker_hotkey_cb.configure(state="normal" if cap_on else "disabled")
        self._capture_after_cb.configure(state="readonly" if cap_on else "disabled")
        self._set_badge(getattr(self, "_capture_badge", None), cap_on)

    # ── Guardar (pestañas Asistente / Lanzador / Captura) ───
    def _save_assistant_settings(self):
        """Persiste el comportamiento del asistente y aplica el cambio de historial persistente."""
        ConfigManager.set("streaming", bool(self.streaming_var.get()))
        ConfigManager.set("rich_paste", bool(self.rich_paste_var.get()))
        persist_hist = bool(self.persist_history_var.get())
        ConfigManager.set("persist_history", persist_hist)
        if hasattr(self.app, "history") and hasattr(self.app.history, "set_storage_path"):
            self.app.history.set_storage_path(HISTORY_FILE if persist_hist else None, clear_disk=not persist_hist)

    @staticmethod
    def _saved_hotkey(key: str, default: str) -> str:
        """Atajo guardado de un módulo (`None` equivale al predeterminado; `""` lo desactiva)."""
        value = ConfigManager.get(key, default)
        return default if value is None else str(value).strip()

    def _save_module_settings(self) -> str:
        """Persiste módulos activos, atajos y acción tras capturar, y recarga lo que haya cambiado.

        Devuelve el aviso de conflictos de atajos (vacío si no hubo).
        """
        prev_modules = (
            self._module_flag("module_launcher_enabled"),
            self._module_flag("module_capture_enabled"),
            self._module_flag("clipboard_history_enabled"),
        )
        new_launcher_en = bool(self.module_launcher_var.get())
        new_capture_en = bool(self.module_capture_var.get())
        new_clipboard_en = bool(self.clipboard_history_var.get())

        prev_hotkeys = (
            ConfigManager.get("hotkey") or DEFAULT_HOTKEY,
            ConfigManager.get("repeat_hotkey", DEFAULT_REPEAT_HOTKEY) or "",
            self._saved_hotkey("launcher_hotkey", DEFAULT_LAUNCHER_HOTKEY),
            self._saved_hotkey("capture_hotkey", DEFAULT_CAPTURE_HOTKEY),
            self._saved_hotkey("picker_hotkey", DEFAULT_PICKER_HOTKEY),
            self._saved_hotkey("dictate_hotkey", DEFAULT_DICTATE_HOTKEY),
        )
        new_hotkey, new_repeat, new_launcher, new_capture, conflict_note = resolve_hotkey_conflicts(
            self.hotkey_var.get(),
            self.repeat_hotkey_var.get(),
            self.launcher_hotkey_var.get(),
            self.capture_hotkey_var.get(),
            launcher_enabled=new_launcher_en,
            capture_enabled=new_capture_en,
        )
        new_picker, new_dictate, tool_note = resolve_tool_hotkeys(
            [new_hotkey, new_repeat, new_launcher if new_launcher_en else "",
             new_capture if new_capture_en else ""],
            self.picker_hotkey_var.get(),
            self.dictate_hotkey_var.get(),
            picker_enabled=new_capture_en,
        )
        conflict_note += tool_note
        after_lbl_to_id = {lbl: cid for cid, lbl in self._capture_after_map}
        new_capture_after = after_lbl_to_id.get(self.capture_after_var.get(), DEFAULT_CAPTURE_ACTION)

        ConfigManager.set("module_launcher_enabled", new_launcher_en)
        ConfigManager.set("module_capture_enabled", new_capture_en)
        ConfigManager.set("clipboard_history_enabled", new_clipboard_en)
        ConfigManager.set("hotkey", new_hotkey)
        ConfigManager.set("repeat_hotkey", new_repeat)
        ConfigManager.set("launcher_hotkey", new_launcher)
        ConfigManager.set("capture_hotkey", new_capture)
        ConfigManager.set("capture_after_action", new_capture_after)
        ConfigManager.set("picker_hotkey", new_picker)
        ConfigManager.set("dictate_hotkey", new_dictate)

        hotkeys = (new_hotkey, new_repeat, new_launcher, new_capture)
        tool_hotkeys = {"picker_hotkey": new_picker, "dictate_hotkey": new_dictate}
        modules_changed = (new_launcher_en, new_capture_en, new_clipboard_en) != prev_modules
        hotkeys_changed = (*hotkeys, new_picker, new_dictate) != prev_hotkeys
        if modules_changed and hasattr(self.app, "reload_modules"):
            self.app.reload_modules(*hotkeys, **tool_hotkeys)
        elif (hotkeys_changed or modules_changed) and hasattr(self.app, "reload_hotkey"):
            self.app.reload_hotkey(*hotkeys, **tool_hotkeys)
        return conflict_note
