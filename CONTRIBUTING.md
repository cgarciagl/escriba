# Contributing to Escriba

> 🇪🇸 [Leer en español](CONTRIBUTING.es.md)

Thanks for helping improve **Escriba**, the AI productivity suite for Windows, macOS and Linux that lives in the system tray: text assistant, universal launcher and screen capture editor. This guide covers how to report problems, set up the project and send changes that pass review and CI. The full architecture is in [`AGENTS.md`](AGENTS.md).

---

## 💬 Bugs and ideas

- **Bugs:** open an issue at <https://github.com/cgarciagl/escriba/issues> and include:
  - Escriba version (shown in the About window) and how you run it (`Escriba.exe`, `Escriba.app`, Linux binary or from source).
  - Operating system and, on Linux, whether the session is X11 or Wayland.
  - AI provider (Gemini or an OpenAI-compatible one such as Ollama or OpenRouter) and model, if the problem involves AI.
  - Steps to reproduce, what you expected and what happened.
  - For a native crash, run Escriba with `ESCRIBA_FAULTHANDLER=1` and attach the stack it prints.
- **Ideas:** open an issue describing the use case and which pillar it belongs to (assistant, launcher or capture).

Never paste API keys, your `config.json` or private clipboard content in an issue.

---

## 🛠️ Local setup

Requirements: **Python 3.11+** (CI uses 3.12). On Linux you also need `python3-tk`, `xclip` and `xdotool`, plus `xvfb` to run the UI tests without a display.

```bash
git clone https://github.com/YOUR_USER/escriba.git
cd escriba
pip install -r requirements-dev.txt   # app dependencies + pyinstaller, pytest and ruff
python src/escriba                    # run from source
```

To build the executable, always use the spec file:

```bash
pyinstaller Escriba.spec --clean --noconfirm
# Windows: dist\Escriba.exe · macOS: dist/Escriba.app · Linux: dist/Escriba
```

### Code layout

All the code lives in the `escriba` package under `src/`:

| Subpackage | Responsibility |
| :-- | :-- |
| `core/` | Core without UI: constants, i18n, config, history, updater. |
| `plataforma/` | Everything that depends on the operating system. |
| `assistant/` | Pillar 1: AI text assistant. |
| `launcher/` | Pillar 2: universal launcher. |
| `capture/` | Pillar 3: screen capture and annotation editor. |
| `ui/` | Shared UI: styles, settings window, tray. |

---

## 📏 Project rules

These come from [`AGENTS.md`](AGENTS.md). A pull request that breaks them will be asked for changes.

### Code

- Internal imports are always absolute (`from escriba.core.config import tr`). `patch`/`monkeypatch` targets use the full path (`"escriba.assistant.ai_clients.requests.post"`).
- Variable names, comments and docstrings are written **in Spanish**, like the rest of the code.
- `ctypes.windll`, `winreg` and PyObjC APIs are only used inside `escriba/plataforma/` (and DPAPI in `escriba/core/config.py`). Everything else goes through `escriba.plataforma`.
- If you add a Python module, put it in the right subpackage and add it to `hiddenimports` in `Escriba.spec` with its full name (for example `escriba.core.new_module`).
- Don't add dependencies without discussing it in an issue first. Platform-only packages go in `requirements.txt` with markers.
- Background threads update the UI through `app.schedule()`, on Tk's main thread.
- Don't commit `config.json`: it is generated at runtime.

### Bilingual support (Spanish and English)

Every visible feature or change must work in both languages:

- All UI, tray, menu and notification text goes through `tr(...)` and is added to both `TRANSLATIONS["es"]` and `TRANSLATIONS["en"]` (`escriba/core/i18n.py`), with the same keys and placeholders.
- Default AI actions are updated in both `AI_ACTIONS` and `AI_ACTIONS_EN` (`escriba/core/constants.py`).
- Every call to `generate_text()` respects `apply_language`, so the AI answers in the user's language.
- User documentation is updated in both `README.md` (English) and `README.es.md` (Spanish).

### Interface

- The UI uses `ttkbootstrap` with the colors of the `_FM_*` palette and the `Escriba.*` styles from `escriba/ui/common.py`. The only `bootstyle` allowed is `warning`, for the main action and checkbox indicators.
- Fonts: use `UI_FONT`, `MONO_FONT` and `EMOJI_FONT`. Pixel sizes go through `scaled()` / `center_window()`.
- For visual changes, review the screenshots from `python tools/capturas.py --lang es` and `--lang en` (or the `capturas` CI artifact) to confirm no text is cut off. If what they show changed, update `docs/capturas/` and the READMEs.

---

## 🧪 Tests and lint

Run these before opening a pull request:

```bash
ruff check .
python -m pytest -q -rf --ignore=tests/test_ui.py   # logic tests (any OS)
python -m pytest -q -rf tests/test_ui.py            # UI tests, need a real Tk
# Linux without a display: xvfb-run -a python -m pytest -q -rf tests/test_ui.py
```

- Tests must run outside Windows: `tests/conftest.py` simulates `winreg`, `ctypes.windll` and other system APIs.
- Add a test for each fix. The history usually pairs a `fix(...)` commit with a `test(...)` commit that covers it.

### What CI checks

The `Tests` workflow (`.github/workflows/tests.yml`) runs on every pull request:

- `ruff check .`, logic tests and UI tests on Windows, macOS and Ubuntu 22.04.
- Builds `Escriba.exe`, `Escriba.app` (Apple Silicon and Intel) and the Linux binary, and checks that each one starts and stays alive.
- Interface screenshots in Spanish and English (`capturas` artifact).

---

## 🔄 Pull request workflow

1. Fork the repository and create a branch from `main`:
   ```bash
   git checkout -b fix/short-description   # or feature/short-description
   ```
2. Make your change with its tests, in both languages if it is visible.
3. Run `ruff check .` and the tests.
4. Write commits in the [Conventional Commits](https://www.conventionalcommits.org/) style the history uses, with a scope:
   ```text
   fix(settings): align autostart display with runtime preference
   test(config): verify corrupt config backup permissions
   ```
5. Push your branch and open a pull request against `main`. Say what changes, which operating systems you tested on, and link the issue if there is one (`Fixes #123`).

### Releases (maintainers)

A tag `v*` that matches `APP_VERSION` in `src/escriba/core/constants.py` builds the three binaries and publishes the GitHub release. Release notes go in `docs/RELEASE_NOTES_X.Y.Z.md`, written **in English**. Preview them with `node scripts/release-notes.mjs vX.Y.Z`.
