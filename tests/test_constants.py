import os
import re

from escriba.core.constants import (
    AI_ACTIONS,
    AI_ACTIONS_EN,
    APP_NAME,
    APP_VERSION,
    CONFIG_FILE,
    GEMINI_BASE,
    GEMINI_DEFAULT_MODEL,
    GEMINI_FALLBACK_MODELS,
    STARTUP_KEY,
)

_VALID_SECTIONS = {"Texto y Contenido", "Idiomas", "Para desarrolladores", "Redacción"}
_VALID_BOOTSTYLES = {
    "info-outline",
    "warning-outline",
    "danger-outline",
    "secondary-outline",
    "primary",
    "primary-outline",
}


class TestAppConstants:
    def test_app_name(self):
        assert APP_NAME == "Escriba"

    def test_app_version(self):
        assert isinstance(APP_VERSION, str)
        assert len(APP_VERSION) > 0

    def test_config_file_ends_with_json(self):
        assert CONFIG_FILE.endswith("config.json")

    def test_startup_key_is_valid_registry_path(self):
        assert STARTUP_KEY.startswith("Software\\")
        assert "Run" in STARTUP_KEY

    def test_gemini_constants(self):
        assert "googleapis.com" in GEMINI_BASE
        assert GEMINI_DEFAULT_MODEL == "gemini-3.5-flash-lite"
        assert "gemini-3.5-flash-lite" in GEMINI_FALLBACK_MODELS

    def test_resource_dir_uses_meipass_when_frozen(self, monkeypatch):
        import importlib
        import os
        import sys
        from escriba.core import constants as c

        assert c.RESOURCE_DIR == os.path.join(c.BASE_DIR, "assets")
        assert os.path.exists(c.MAIN_SCRIPT)
        assert os.path.exists(os.path.join(c.RESOURCE_DIR, "escriba_logo.png"))
        assert os.path.exists(os.path.join(c.RESOURCE_DIR, "escriba.ico"))

        try:
            monkeypatch.setattr(sys, "frozen", True, raising=False)
            monkeypatch.setattr(sys, "_MEIPASS", "/tmp/fake_meipass", raising=False)
            importlib.reload(c)
            assert c.RESOURCE_DIR == "/tmp/fake_meipass"
            assert c.BASE_DIR == os.path.dirname(sys.executable)
        finally:
            monkeypatch.undo()
            importlib.reload(c)


class TestAIActions:
    def test_total_count(self):
        assert len(AI_ACTIONS) == 13

    def test_every_action_has_required_keys(self):
        for i, action in enumerate(AI_ACTIONS):
            assert "label" in action, f"Action {i} missing 'label'"
            assert "prompt" in action, f"Action {i} missing 'prompt'"
            assert "bootstyle" in action, f"Action {i} missing 'bootstyle'"
            assert "section" in action, f"Action {i} missing 'section'"

    def test_every_action_has_non_empty_prompt(self):
        for action in AI_ACTIONS:
            assert action["prompt"].strip(), (
                f"Action '{action['label']}' has empty prompt"
            )

    def test_every_action_has_non_empty_label(self):
        for action in AI_ACTIONS:
            assert action["label"].strip(), "Action has empty label"

    def test_all_sections_are_known(self):
        for action in AI_ACTIONS:
            assert action["section"] in _VALID_SECTIONS, (
                f"Unknown section '{action['section']}' in '{action['label']}'"
            )

    def test_texto_y_contenido_section_count(self):
        text_actions = [a for a in AI_ACTIONS if a["section"] == "Texto y Contenido"]
        assert len(text_actions) == 5

    def test_idiomas_section_count(self):
        lang_actions = [a for a in AI_ACTIONS if a["section"] == "Idiomas"]
        assert len(lang_actions) == 3

    def test_desarrolladores_section_count(self):
        dev_actions = [a for a in AI_ACTIONS if a["section"] == "Para desarrolladores"]
        assert len(dev_actions) == 3

    def test_redaccion_section_count(self):
        compose_actions = [a for a in AI_ACTIONS if a["section"] == "Redacción"]
        assert len(compose_actions) == 2
        assert all(a.get("mode") == "compose" for a in compose_actions)

    def test_no_duplicate_labels(self):
        labels = [a["label"] for a in AI_ACTIONS]
        assert len(labels) == len(set(labels)), f"Duplicate labels: {labels}"

    def test_every_action_has_valid_shortcut(self):
        from escriba.assistant.actions import shortcut_to_tk

        for action in AI_ACTIONS:
            assert "shortcut" in action, f"Action '{action['label']}' missing 'shortcut'"
            assert shortcut_to_tk(action["shortcut"]), (
                f"Invalid shortcut '{action['shortcut']}' for '{action['label']}'"
            )

    def test_shortcuts_avoid_common_editing_keys(self):
        used = {a["shortcut"] for a in AI_ACTIONS}
        assert not used & {"Ctrl+X", "Ctrl+S", "Ctrl+F", "Ctrl+C", "Ctrl+V", "Ctrl+Z", "Ctrl+A"}

    def test_shortcuts_are_unique(self):
        shortcuts = [a["shortcut"] for a in AI_ACTIONS]
        assert len(shortcuts) == len(set(shortcuts))

    def test_bootstyle_is_valid(self):
        for action in AI_ACTIONS:
            assert action["bootstyle"] in _VALID_BOOTSTYLES, (
                f"Invalid bootstyle '{action['bootstyle']}' in '{action['label']}'"
            )

    def test_rewrite_action(self):
        rewrite = AI_ACTIONS[0]
        assert rewrite["label"] == "✎  Reescribir"
        assert "claridad" in rewrite["prompt"]
        assert rewrite["section"] == "Texto y Contenido"

    def test_fix_sql_action(self):
        fix_sql = [a for a in AI_ACTIONS if "Fix SQL" in a["label"]][0]
        assert fix_sql["section"] == "Para desarrolladores"
        assert "SQL" in fix_sql["prompt"]

    def test_translate_actions_have_correct_prompts(self):
        to_es = [a for a in AI_ACTIONS if "español" in a["label"]][0]
        to_en = [a for a in AI_ACTIONS if "inglés" in a["label"]][0]
        assert "traducir" in to_es["prompt"].lower()
        assert "translate" in to_en["prompt"].lower()

    def test_brazilian_portuguese_action_in_both_languages(self):
        to_pt = [a for a in AI_ACTIONS if "portugués" in a["label"]][0]
        to_pt_en = [a for a in AI_ACTIONS_EN if "Portuguese" in a["label"]][0]
        assert "portugués de Brasil" in to_pt["prompt"]
        assert "Brazilian Portuguese" in to_pt_en["prompt"]
        assert to_pt["shortcut"] == to_pt_en["shortcut"]
        assert to_pt["preserve_target_language"] and to_pt_en["preserve_target_language"]


_SRC_PKG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "escriba")


def _package_modules() -> list[tuple[str, str]]:
    """(nombre de módulo, ruta) de cada archivo del paquete `escriba`, sin `__main__`."""
    out = []
    src_dir = os.path.dirname(_SRC_PKG)
    for base, _dirs, files in os.walk(_SRC_PKG):
        if "__pycache__" in base:
            continue
        for name in files:
            if name.endswith(".py") and name != "__main__.py":
                path = os.path.join(base, name)
                mod = os.path.relpath(path, src_dir)[:-3].replace(os.sep, ".")
                out.append((mod.removesuffix(".__init__"), path))
    return out


class TestPackagingAndI18n:
    def test_spec_hiddenimports_cover_all_modules(self):
        # AGENTS.md: todo módulo nuevo debe figurar en `hiddenimports` de Escriba.spec
        spec_path = os.path.join(os.path.dirname(os.path.dirname(_SRC_PKG)), "Escriba.spec")
        with open(spec_path, encoding="utf-8") as fh:
            listed = set(re.findall(r"'(escriba(?:\.\w+)*)'", fh.read()))
        packages = {m for m, p in _package_modules() if p.endswith("__init__.py")}
        missing = sorted(m for m, _ in _package_modules() if m not in listed and m not in packages)
        assert not missing, f"Faltan en hiddenimports de Escriba.spec: {missing}"

    def test_all_tr_keys_exist_in_both_languages(self):
        from escriba.core.i18n import TRANSLATIONS

        missing = []
        for _mod, path in _package_modules():
            with open(path, encoding="utf-8") as fh:
                for key in re.findall(r'\btr\(\s*["\']([a-z_]+\.[a-z0-9_.]+)["\']', fh.read()):
                    for lang in ("es", "en"):
                        if key not in TRANSLATIONS[lang]:
                            missing.append((lang, key, os.path.relpath(path, _SRC_PKG)))
        assert not missing, missing

    def test_translation_keys_and_placeholders_match_between_es_and_en(self):
        from escriba.core.i18n import TRANSLATIONS

        es, en = TRANSLATIONS["es"], TRANSLATIONS["en"]
        assert set(es) == set(en)
        placeholder_re = re.compile(r"\{([a-zA-Z0-9_]+)\}")
        mismatches = [
            (k, set(placeholder_re.findall(es[k])), set(placeholder_re.findall(en[k])))
            for k in sorted(es)
            if set(placeholder_re.findall(es[k])) != set(placeholder_re.findall(en[k]))
        ]
        assert not mismatches, mismatches

    def test_timezone_city_names_localized_in_english(self, monkeypatch):
        from escriba.core.config import ConfigManager
        from escriba.launcher.calc import _lookup_timezone

        monkeypatch.setattr(ConfigManager, "get_language", classmethod(lambda cls: "en"))
        assert "Tokyo" in _lookup_timezone("tokyo")["subtitle"]
        assert "Rome" in _lookup_timezone("rome")["subtitle"]
        assert "London" in _lookup_timezone("london")["subtitle"]
        assert "Mexico City" in _lookup_timezone("cdmx")["subtitle"]

