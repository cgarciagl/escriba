<div align="center">

# ⚡ Escriba

**AI productivity suite for Windows, macOS, and Linux: in-place AI text tools, universal launcher, and screen capture in one app.**

[![Tests & Build](https://github.com/cgarciagl/escriba/actions/workflows/tests.yml/badge.svg)](https://github.com/cgarciagl/escriba/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/cgarciagl/escriba?color=f59e0b&label=Release)](https://github.com/cgarciagl/escriba/releases/latest)
![Platforms](https://img.shields.io/badge/Platforms-Windows%20%7C%20macOS%20%7C%20Linux-1e2436?labelColor=0f1320)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)

[Download latest release](https://github.com/cgarciagl/escriba/releases/latest) · [Screenshots](#-screenshots) · [How to use](#%EF%B8%8F-how-to-use) · [Settings & Providers](#%EF%B8%8F-settings--providers) · [Development](#%EF%B8%8F-development) · [Español](README.es.md)

</div>

---

## ✨ What is Escriba?

**Escriba is an AI productivity suite that lives in your system tray.** It brings together three everyday tools in a single lightweight cross-platform app: in-place AI text transformations, a universal launcher with built-in utilities, and a screen capture tool with an annotation editor.

It runs quietly in the system tray (menu bar on macOS) and works across any application — email, browser, IDE, chat apps, office suite — with no plugins or per-app integrations.

| 🖊️ **Transform** | 🚀 **Launch** | 📸 **Capture** |
| :--- | :--- | :--- |
| Rewrite, translate, summarize, fix SQL, refactor code or run your own prompts on the selected text — or draft from scratch with no selection. | A universal launcher (`Alt+Space`): apps, folders, clipboard history, calculator, converters, system commands and instant AI answers. | A Greenshot-style screen capture and annotation editor (`Alt+PrintScreen`): arrows, steps, blur, crop, copy or save. |

### Why Escriba?

* **Works everywhere, in place**: global shortcut + automatic *replace* in the source app.
* **Your models, your rules**: Google Gemini or any OpenAI-compatible server (**Ollama**, LM Studio, OpenAI, OpenRouter…) with automatic fallback — run it 100% local if you prefer.
* **Fully customizable**: unlimited custom actions with variables (`{app}`, `{clipboard}`, `{input:…}`), per-app actions, per-action model and temperature.
* **Private by design**: API keys are encrypted (DPAPI on Windows, Keychain on macOS, the session keyring on Linux); nothing is sent anywhere except to the provider *you* configure.
* **Cross-platform & bilingual**: Windows, macOS and Linux; English and Spanish UI and AI responses.

### How it works

```text
 Select text ──▶ Win+Alt+E ──▶ Pick an action ──▶ Live streaming preview ──▶ Replace in place
 (any app)       Ctrl+Alt+E     or type a prompt    diff · refine · chain       (Ctrl+Enter)
```

---

## 📸 Screenshots

### ✍️ Transform text with AI

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/menu.png" alt="Command palette with actions grouped by section and shortcuts" width="360"><br>
      <sub><b>Command palette</b>: opens near your cursor with sections, search and shortcuts</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/menu-compose.png" alt="Compose mode menu with no selection" width="360"><br>
      <sub><b>Compose mode</b>: no selection? Draft from scratch right at your cursor</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/menu-filtered.png" alt="Menu filtered by typing trans" width="360"><br>
      <sub><b>Instant filtering</b>: accent- and case-insensitive</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/menu-custom.png" alt="Menu using typed text as a free-form instruction" width="360"><br>
      <sub><b>Free-form instruction</b>: any typed text runs as a prompt</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/result-streaming.png" alt="Result window streaming text with a Stop button" width="400"><br>
      <sub><b>Live streaming</b>: stop anytime and keep what was generated</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/result.png" alt="Finished result window with Replace text as primary action" width="400"><br>
      <sub><b>Result window</b>: replace, copy, refine, regenerate or chain actions</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/result-diff.png" alt="Changes view with removed words struck through in red and added words in green" width="400"><br>
      <sub><b>Changes view</b>: words removed and added, marked in place</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/error.png" alt="Error notification with an Open settings button" width="360"><br>
      <sub><b>Actionable errors</b>: jump straight to settings or retry</sub>
    </td>
  </tr>
</table>

### 🚀 Quick Launcher (`Alt+Space`)

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher.png" alt="Quick Launcher with frequent apps, portable apps and system commands" width="380"><br>
      <sub><b>Apps, portables &amp; system commands</b> with fuzzy search and frequency ranking</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-ai.png" alt="Launcher generating a terminal command with AI" width="380"><br>
      <sub><b>Inline AI</b>: <code>?</code> answers, <code>cmd</code> terminal commands, <code>tr</code> translate, <code>clip</code> clipboard</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-calculator.png" alt="Launcher calculator evaluating 200 + 15%" width="380"><br>
      <sub><b>Calculator</b> with percentages and functions</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-converter.png" alt="Launcher unit converter 10 km to mi" width="380"><br>
      <sub><b>Unit converter</b>: <code>10 km to mi</code>, <code>75 kg to lb</code>…</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-color.png" alt="Launcher color converter with swatch" width="380"><br>
      <sub><b>Color converter</b>: HEX ↔ RGB ↔ HSL with live swatch</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-utils.png" alt="Launcher generating a UUID" width="380"><br>
      <sub><b>Offline utilities</b>: <code>uuid</code>, <code>pass</code>, <code>b64</code>, <code>sha256</code>, <code>json</code>…</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-clipboard.png" alt="Launcher clipboard history" width="380"><br>
      <sub><b>Clipboard history</b>: <code>cb</code> to browse, copy back or send to AI</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-folders.png" alt="Launcher favorite folders" width="380"><br>
      <sub><b>Favorite folders</b>: open in Explorer, terminal or your editor</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-snippets.png" alt="Launcher snippets" width="380"><br>
      <sub><b>Snippets</b>: <code>;name</code> pastes your template where you were</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-history.png" alt="AI response history" width="380"><br>
      <sub><b>AI history</b>: <code>hist</code> searches and reopens previous responses</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/launcher-dictionary.png" alt="AI dictionary" width="380"><br>
      <sub><b>Dictionary</b>: inline <code>def</code> and <code>syn</code></sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/snippets.png" alt="Snippet manager" width="380"><br>
      <sub><b>Snippet manager</b> with <code>{date}</code>, <code>{clipboard}</code>, <code>{input:…}</code> variables</sub>
    </td>
  </tr>
</table>

### 📸 Screen capture &amp; image editor (`Alt+PrintScreen`)

<div align="center">
  <img src="docs/capturas/en/editor.png" alt="Image editor with annotation tools: arrows, rectangles, steps and text" width="720"><br>
  <sub><b>Annotation editor</b>: arrows, shapes, highlight, text, numbered steps, blur, pen and crop — then copy or save</sub>
  <br><br>
  <img src="docs/capturas/en/capture-bar.png" alt="Post-capture quick bar" width="420"><br>
  <sub><b>Quick bar</b>: every capture is already in your clipboard — edit, save, extract its text, ask the AI or pin it in one click</sub>
  <br><br>
  <img src="docs/capturas/en/capture-pinned.png" alt="Capture pinned on screen" width="360">&nbsp;&nbsp;
  <img src="docs/capturas/en/dictation.png" alt="Voice dictation indicator" width="300"><br>
  <sub><b>Pinned capture</b> always on top and <b>voice dictation</b> (optional hotkeys in Settings)</sub>
</div>

### ⚙️ Settings

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/settings.png" alt="AI providers settings tab" width="360"><br>
      <sub><b>AI</b>: Google Gemini, OpenAI-compatible providers and automatic fallback</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/settings-alternative.png" alt="Launcher module settings tab" width="360"><br>
      <sub><b>Launcher</b>: enable/disable module, shortcut, portables, folders & clipboard</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/settings-actions.png" alt="Visual action editor" width="360"><br>
      <sub><b>Action editor</b>: create, reorder and test actions before saving</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/en/settings-general.png" alt="General settings tab" width="360"><br>
      <sub><b>General</b>: language, autostart and automatic updates</sub>
    </td>
  </tr>
</table>

---

## 🎯 Key Features

### Writing workflow
* 🌐 **Bilingual (English / Spanish)**: auto-detects OS language on first run, switchable in **Settings → General**; AI responses always follow your chosen language.
* ⌨️ **Configurable global shortcut**: `Win+Alt+E` (Windows), `⌃⌘E` (macOS), or `Ctrl+Alt+E` (Linux), plus an optional secondary shortcut to **repeat the last action** without opening the menu.
* ✍️ **With selection or from scratch**: if text is selected, Escriba transforms it; if not, it enters **compose mode** to draft emails, task lists, or anything you ask, pasting right at the cursor.
* 🧩 **Adapts to the active app**: assign actions to specific apps (e.g. Outlook or VS Code) so they automatically promote to the top there.
* ★ **Favorites first**: frequently used actions rise to the top, recent custom prompts are remembered, and you can save any prompt with **★ Save** (`Ctrl+S`/`⌘S`).
* 🔎 **Instant search & free-form prompts**: accent- and case-insensitive filtering, or type any instruction (`Shift+Enter` for multiline).
* ⚡ **Auto-replace**: actions with `auto_replace` enabled paste the result directly without opening the result window.
* 🔠 **Instant transforms, no AI**: with text selected, type `upper`, `snake`, `camel`, `slug`, `sort`, `duplicate`, `join lines`, `word count`… in the menu (or `no ai` to list them all). They apply instantly, offline and without using your API.
* 🎤 **Voice dictation**: type `dictate` in the launcher (or use *🎤 Dictate* in the tray), speak and press `Enter`: the AI transcribes it, cleans up filler words and punctuation, and pastes the text where you were. You can give it a global hotkey in *Settings → Assistant* (pressing it again stops and transcribes). On Windows it uses the system microphone; Linux needs `arecord`, `pw-record` or `parecord`, and macOS needs `ffmpeg`.

### Quick Launcher (`Alt+Space`)
* 🚀 **Launch any installed program**: scans Windows Start Menu, Registry `App Paths`, and UWP/Microsoft Store apps (plus `.app` bundles on macOS and `.desktop` entries on Linux) with fuzzy/acronym matching (`vsc` → *Visual Studio Code*) and frequency ranking. Press **`Ctrl+Shift+Enter`** on Windows to **Run as Administrator** (UAC).
* 💾 **Fast disk cache**: caches the app index in `launcher_cache.json` for 24 h so startup is instant, with a **Refresh applications** (`refresh` / `recargar`) command whenever you install something new.
* ◆ **Portable & custom programs**: add any `.exe`, `.bat`, `.cmd`, or `.lnk` via **Settings → General → Portable…** with optional arguments and automatic working directory (`cwd`).
* 📁 **Favorite folders**: add frequent folders via **Settings → General → Folders…** and open them from the launcher with **`Enter`** (default action: Explorer, Terminal, VS Code, Zed, or custom program), **`Shift+Enter`** (Terminal), or **`Ctrl+Shift+Enter`** (configured editor).
* 📋 **Searchable clipboard history**: type `cb` (or `cb <filter>`) to browse recent copied texts — press `Enter` to copy back or `Shift+Enter` to send directly to AI actions. On Windows and Linux, content that password managers mark as private (1Password, Bitwarden, KeePass/KeePassXC…) is not recorded.
* 🌐 **Web search & direct URLs**: search instantly with `g <query>` (Google), `yt <query>` (YouTube), `gh <query>` (GitHub), `w <query>` (Wikipedia), or type any URL (`github.com`, `localhost:3000`) to open it in your default browser.
* 🧮 **Built-in calculator & percentages**: evaluate expressions like `200 + 15%`, `500 - 20%`, `15% of 200`, `(45 + 15) / 3`, `2^10`, or `sqrt(144)` and press `Enter` to copy the result straight to the clipboard.
* ✦ **Offline quick utilities**: unit converter (`10 km to mi`, `75 kg to lb`, `30 c to f`, `2048 mb to gb`), color converter (`#ff5c16` ↔ `rgb(255, 92, 22)` ↔ HSL with live color swatch), `uuid`, `pass` / `pass 20`, `b64` / `b64d`, `sha256` / `md5`, `url` / `urld`, `json` / `json min` (format/minify clipboard JSON), `ts` / `ts 1700000000`, and `time <city>` (`time tokyo`, `time madrid`).
* ⏻ **System commands (bilingual)**: run **Shut down** (`shutdown` / `apagar`), **Restart** (`restart` / `reboot` / `reiniciar`), **Sleep** (`sleep` / `suspender`), **Lock** (`lock` / `bloquear`), or **Sign out** (`sign out` / `cerrar sesión`), with an inline confirmation bar (`Enter` to confirm, `Esc` to cancel) for destructive actions.
* ⚡ **Built-in AI commands**:
  * `? <question>` / `ai <question>` (or any unmatched query): streams a concise answer **inline** inside the launcher (`Enter` copies, `Tab` expands to the full Result window, `Shift+Enter` opens the full window directly).
  * `cmd <task>` / `> <task>`: generates the exact terminal command (PowerShell/CMD/Git on Windows, zsh on macOS, bash on Linux) ready to copy.
  * `tr [lang] <text>`: instant translation (`tr hola mundo`, `tr fr good morning`).
  * `clip <instruction>`: processes whatever is currently in your clipboard with AI.
  * `/<filter>`: launches your compose actions from `actions.json` directly.
  * `def <word>` / `syn <word>`: inline AI dictionary and synonyms.
  * `sum <url>`: downloads a web page and summarizes it in the result window.
* ✂ **Snippets (text templates)**: type `;` to list your snippets and `;signature` + `Enter` to paste it into the app you were in (`Shift+Enter` only copies it). They support `{date}`, `{time}`, `{clipboard}`, `{app}` and `{input:Field}`. Copy some text and type `;+name` to save it as a snippet, or manage them in *Settings → Launcher → Snippets…*.
* 🕘 **AI response history**: `hist` (or `hist <filter>`) searches your previous responses (`Enter` reopens, `Shift+Enter` copies).
* 🗒 **Quick notes**: `note <text>` appends a timestamped note to `notes.md`; the **Open quick notes** command (`notes`) opens the file.
* 🎨 **Color picker**: the `color picker` command (or *🎨 Color picker* in the tray) freezes the screen with a magnifier and copies the HEX color of the pixel you click; you can give it a global hotkey in *Settings → Capture*.

<details>
<summary><b>Complete Quick Launcher command & shortcut reference</b></summary>

| Category | Command / Syntax | Description |
| :--- | :--- | :--- |
| **Apps & Portables** | `<app name>` | Search installed or portable apps (`Enter` open, `Ctrl+Shift+Enter` Run as Admin on Windows) |
| **Favorite Folders** | `<folder>` / `folder` / `dir` | Open favorite folders (`Enter` default app, `Shift+Enter` Terminal, `Ctrl+Shift+Enter` VS Code / Zed / custom) |
| **Clipboard History** | `cb` / `cb <filter>` | Browse last 30 copied texts (`Enter` copy, `Shift+Enter` send to AI menu) |
| **AI Quick Answer** | `? <question>` · `ai <question>` | Inline AI streaming (`Enter` copy, `Tab` / `Shift+Enter` full window) |
| **AI Terminal Cmd** | `cmd <task>` · `> <task>` | Generate shell command ready to copy |
| **AI Translation** | `tr <text>` · `tr en\|es\|fr\|de\|pt\|it <text>` | Instant translation (ES ↔ EN by default or explicit target language; `pt` is Brazilian Portuguese) |
| **AI Clipboard** | `clip <instruction>` | Run an AI instruction over the current clipboard text |
| **AI Actions** | `/<action>` | Launch compose actions from `actions.json` |
| **AI Dictionary** | `def <word>` · `syn <word>` | Inline definition or synonyms and antonyms |
| **Summarize web** | `sum <url>` | Downloads the page and summarizes it with AI |
| **Snippets** | `;` · `;<name>` · `;+<name>` | Pastes a snippet into the source app (`Shift+Enter` copies) or saves the clipboard as a snippet |
| **AI History** | `hist` · `hist <filter>` | Searches previous AI responses (`Enter` reopen, `Shift+Enter` copy) |
| **Notes** | `note <text>` · `notes` | Appends a timestamped note to `notes.md` or opens the file |
| **Tools** | `color picker` · `dictate` · `snippets` | Color picker, voice dictation and snippet manager |
| **Calculator & %** | `200 + 15%` · `500 - 20%` · `15% of 200` · `sqrt(144)` · `2^10` | Arithmetic, percentages, functions (`abs`, `round`, `sqrt`, `sin`, `cos`, `tan`, `log`, `log10`, `pow`, `floor`, `ceil`, `pi`, `e`) and modulo (`10 % 3`) |
| **Unit Converter** | `10 km to mi` · `75 kg to lb` · `30 c to f` · `2048 mb to gb` | Length, mass, temperature, digital data, speed, and time (`to` / `in` / `a` / `en`) |
| **Color Converter** | `#ff5c16` · `#f50` · `rgb(255, 92, 22)` | HEX ↔ RGB ↔ HSL with live color swatch |
| **Dev Utilities** | `uuid` · `pass [8-64]` · `b64 <txt>` · `b64d <txt>` · `sha256 <txt>` · `md5 <txt>` · `url <txt>` · `urld <txt>` | 100% offline generators, encoders, and hashes |
| **JSON Formatter** | `json` · `json min` | Pretty-print or minify clipboard JSON and copy it back |
| **Time & Zones** | `ts` · `ts 1700000000` · `time <city>` | Unix timestamp ↔ date and world clocks (`time tokyo`, `time madrid`, `time ny`, …) |
| **Web & URLs** | `g <q>` · `yt <q>` · `gh <q>` · `w <q>` · `github.com` · `localhost:3000` | Search Google, YouTube, GitHub, Wikipedia, or open URLs directly |
| **System** | `shutdown` · `restart` · `sleep` · `lock` · `sign out` · `refresh` | System power/session actions (with confirmation on destructive commands) and app reindex |

</details>

### Screen Capture & Image Editor (`Alt+PrintScreen`)
* 📷 **Multi-monitor region capture**: press **`Alt+PrintScreen`** (`Ctrl+Shift+4` on macOS, customizable in *Settings → General*) to freeze the screen, drag to select any region with live `W × H px` dimensions (`Shift` for 1:1 square, `Enter` for full screen, `Esc` to cancel), and copy it straight to the clipboard (`CF_DIB` + `PNG`).
* ⚡ **Post-capture quick bar**: immediately offers **Edit** (`E`/`Enter`), **Save…** (`S`), **Text** (`T`, extracts the text in the image with AI), **Ask** (`A`, ask the AI anything about the capture) and **Pin** (`P`, keeps the capture floating on top as a reference: drag it, scroll to zoom, right-click to copy, edit or change opacity, double-click to close) right next to your selection — or configure *Settings → General → After capturing* to copy only (with an *Edit* toast) or always open the editor.
* 🎨 **Vector image annotation editor**: open from the quick bar or tray menu (*Image editor*), paste from the clipboard (`Ctrl+V`), open a file (`Ctrl+O`), or capture a new region from inside the editor.
* ✏️ **Annotation tools**: **Move/Select** (`V`), **Arrow** (`A`), **Rectangle** (`R`), **Ellipse** (`E`), **Line** (`L`), **Highlighter** (`H`), **Text callout** (`T`, with auto-contrast solid pill option), **Numbered steps** (`N`: `①`, `②`, `③`…), **Blur / Pixelate** (`B` to obfuscate sensitive info), **Freehand pen** (`P`), and **Crop** (`C`).
* 🛠️ **Full editing controls**: color palette + custom color picker, stroke width, font size, zoom (`Ctrl+wheel`, Fit, `100%`), **Undo/Redo** (`Ctrl+Z`/`Ctrl+Y`), **Copy** (`Ctrl+C`), and **Save** (`Ctrl+S` as PNG, JPEG, WebP, or BMP).
* ⌨️ **Editor tips**: hold `Shift` while drawing to snap lines/arrows to 45° or keep shapes 1:1. When opened from the tray menu, the editor starts empty (press `Ctrl+V` to paste from the clipboard) and asks before closing with uncopied/unsaved annotations.
* 🪟 **Windows note (Snipping Tool)**: `Alt+PrintScreen` is used by default to avoid conflicting with the Windows 11 *Snipping Tool* on `PrintScreen`. If you prefer standalone `PrintScreen`, disable *Settings → Accessibility → Keyboard → "Use the Print screen button to open screen capture"* and select `PrintScreen` in *Settings → General*.

### Result window
* 📡 **Real-time streaming**, with a **Stop** button that keeps everything generated so far.
* ⚠️ **Cut-off detection**: if the model stops before finishing, Escriba tells you, asks before replacing your text and never auto-replaces it.
* 🔍 **Three views**: **Result** (editable), **Original**, and **Changes** (word-by-word diff), with word count and generation latency.
* ✨ **Iterative refinement**: ask for adjustments on the result ("shorter", "more formal"…) and step back through previous versions with `◀`/`▶`.
* 🔗 **Chain actions**: pass the current result directly into another action (e.g. *Summarize → Translate to Spanish*).
* 📋 **Rich-text paste (optional)**: preserves bold, lists, and headings as HTML when pasting into emails or documents.
* 🕘 **History**: your last 10 responses accessible from the tray icon (optionally persisted across sessions).

### AI & privacy
* 🤖 **Google Gemini** with live model discovery from your account.
* 🔀 **Any OpenAI-compatible provider**: **Ollama** (local, no key required), **LM Studio**, **OpenAI**, **OpenRouter**…, as primary or **automatic fallback**.
* 🔄 **Automatic retries** with exponential backoff when a service is busy.
* 🔒 **Protected secrets**: encrypted with Windows DPAPI, stored in macOS Keychain, or in the Linux session keyring (Secret Service via `secret-tool`, falling back to `config.json` with `0600` permissions when it is unavailable). Escriba also preserves non-text clipboard contents.
* 🩺 **Private error log**: `escriba.log`, next to `config.json`, records technical failures only, never your texts, AI responses or keys. *Settings → General → Copy diagnostics* copies it, ready to paste into a bug report.
* 🧩 **Action editor**: create, reorder, test, import, and export custom actions from *Settings → Actions → Open the action editor*.

---

## 📦 Download & Installation

### Option 1: Ready-to-use executable (recommended)

Download the latest release from [GitHub Releases](https://github.com/cgarciagl/escriba/releases/latest):

* **Windows:** `Escriba.exe` (standalone executable, no console window or Python installation required).
* **macOS:** `Escriba-macos.zip` (Apple Silicon) or `Escriba-macos-intel.zip` (Intel); contains `Escriba.app` for the menu bar.
* **Linux (X11):** `Escriba-linux.tar.gz` (extract with `tar -xzf Escriba-linux.tar.gz && ./Escriba`; requires `xclip` and `xdotool`).

### Option 2: From source

```bash
git clone https://github.com/cgarciagl/escriba.git
cd escriba
pip install -r requirements.txt
python src/escriba
```

The source code lives in the `escriba` package under `src/` (`core`, `plataforma`, `assistant`, `launcher`, `capture`, `ui`); icons are in `assets/`.

On first launch, Escriba creates its config directory, displays the welcome banner, and opens **Settings** if no AI provider is configured yet.

---

## ⌨️ How to Use

1. **Select text** in any application (or place the cursor where you want to draft from scratch).
2. **Press** `Win+Alt+E` (Windows), `⌃⌘E` (macOS), or `Ctrl+Alt+E` (Linux).
3. **Pick an action** by typing to filter, navigating with `↑`/`↓`, or pressing its direct shortcut:

| Section | Action | Shortcut | Description |
| --- | --- | --- | --- |
| **Text & Content** | ✎ Rewrite | `Ctrl+R` | Improves clarity and flow while preserving meaning |
| | ◉ Explain | `Ctrl+E` | Detailed, clear, and structured explanation |
| | ⇲ Expand | `Ctrl+L` | Elaborates coherently without inventing facts |
| | ≡ Summarize | `Ctrl+B` | Executive summary highlighting key points |
| | ✉ Improve Email | `Ctrl+M` | Polishes tone, professionalism, and clarity |
| **Writing** *(no selection)* | ✉ Draft Email | `Ctrl+3` | Writes a full email from a brief idea |
| | ☑ Task List | `Ctrl+4` | Creates an actionable bullet-point list from a goal |
| **Languages** | ◐ Translate to Spanish | `Ctrl+1` | Faithful Spanish translation without commentary |
| | ◑ Translate to English | `Ctrl+2` | Faithful English translation without commentary |
| | ◒ Translate to Portuguese (Brazil) | `Ctrl+5` | Faithful Brazilian Portuguese translation without commentary |
| **For Developers** | ▤ Fix SQL | `Ctrl+D` | Formats SQL queries cleanly and compactly |
| | ✦ Refactor Code | `Ctrl+K` | Applies Clean Code principles without altering behavior |
| | ⊙ Explain Code | `Ctrl+P` | Step-by-step code walkthrough |

> On macOS, menu shortcuts use `⌘` instead of `Ctrl`. Shortcuts avoid `Ctrl+X/S/F/C/V/Z/A` to preserve standard system bindings.

4. **Act on the result:**

| Action | Shortcut (Win·Linux / Mac) | Description |
| --- | --- | --- |
| **⬅️ Replace text** | `Ctrl+Enter` / `⌘↩` | Pastes the result into the source window and restores the clipboard |
| **📋 Copy** | `Ctrl+Shift+C` / `⌘⇧C` | Copies the text (or HTML if `rich_paste` is enabled) |
| **🔄 Regenerate** | `Ctrl+R` / `⌘R` | Generates a new response with the same prompt |
| **Chain** | **More ▾** menu | Sends the current result into another action |
| **Switch view** | `Ctrl+O` / `⌘O` | Cycles between *Result*, *Original*, and *Changes (diff)* |
| **✨ Refine** | `Enter` in bottom bar | Sends a follow-up refinement instruction |
| **Close** | `Esc` | Closes the window (and cancels active streaming) |

---

## ⚙️ Settings & Providers

Open **Settings** from the tray icon (left-click, or right-click → **Settings**).

### Google Gemini
1. Get a free API Key at [Google AI Studio](https://aistudio.google.com/apikey).
2. Paste it in the **Gemini** tab (toggle visibility with `👁`).
3. Click **🔄 Refresh** to fetch models available on your account.

### Alternative provider (OpenAI-compatible)
Configure any server exposing `/chat/completions`:

| Provider | Base URL | API Key |
| --- | --- | --- |
| **Ollama (local)** | `http://localhost:11434/v1` | Optional |
| **LM Studio** | `http://localhost:1234/v1` | Optional |
| **OpenAI** | `https://api.openai.com/v1` | Required |
| **OpenRouter** | `https://openrouter.ai/api/v1` | Required |

Enable **"If primary provider fails, fall back to the other"** for automatic fallback (triggers only if the primary fails before streaming text).

### Custom actions
In *Settings → Actions → Open the action editor* you can create, edit, reorder, import, and export actions, and try the prompt on sample text with **Test** before saving. For each one you can configure its prompt, section, shortcut, mode (selection, compose, or both), target apps, temperature, model, and auto-replace behavior.

Prompts support dynamic variables resolved at runtime: `{app}` (active application), `{clipboard}`, `{lang}`, `{date}`, `{time}`, `{datetime}`, and `{input:Label}` (prompts you for a value before running). If you prefer editing the JSON file directly, click **Open actions.json** in the **Actions** tab.

---

## 🍎 macOS & 🐧 Linux (experimental)

Escriba runs on **macOS 11+** (Apple Silicon & Intel) and **Linux (X11)**.

* **macOS:**
  * **Unverified developer / Gatekeeper warning:** the prebuilt `Escriba.app` is not notarized with an Apple Developer ID. If macOS blocks it (*"cannot be verified"* or *"is damaged"*), either remove the quarantine flag in Terminal:
    ```bash
    xattr -cr /Applications/Escriba.app
    ```
    or go to **System Settings → Privacy & Security** and click **Open Anyway** (on older macOS versions, right-click `Escriba.app` → **Open**).
  * **Permissions:** on first launch, grant **Accessibility** and **Input Monitoring** permissions under **System Settings → Privacy & Security**.
* **Linux:** requires an **X11** session for global shortcuts and window switching (on **Wayland** a notice is shown with limited support) plus `xclip` and `xdotool` (Debian/Ubuntu: `sudo apt install xclip xdotool python3-tk`).

---

### 🌊 Animated wallpaper (experimental)

Animates the wallpaper your system is already showing, behind your desktop icons. It never replaces your image: when the system changes it (a slideshow or you), the animation fades to the new one. It pauses when a maximized or full-screen window covers the monitor, and holds still on battery.

Choose the effect in **Settings → General** or from the tray menu: **Water**, **Rain**, **Depth** or **Fireflies**. It starts with Escriba and stops when you quit. You can also run it on its own; `--siempre` keeps it moving in both cases:

```powershell
Escriba.exe --fondo agua          # water; also: lluvia (rain), profundidad (depth), luciernagas (fireflies)
Escriba.exe --fondo detener       # stop
```

| System | Status |
|---|---|
| Windows 10/11 | ✅ |
| macOS | ✅ With still images and dynamic wallpapers. ❌ With video wallpapers (aerials) |
| Linux, X11: GNOME, Cinnamon, and window managers whose wallpaper is set by `feh`, `nitrogen` or similar | ✅ |
| Linux, X11: Xfce | ✅ Only with desktop icons turned off |
| Linux, X11: KDE Plasma, MATE | ❌ They draw the wallpaper and the icons in the same window |
| Linux, Wayland | ❌ Apps cannot draw behind the icons. Sign in with X11 to use it |

## 🛠️ Development

Want to build, run tests, or contribute? Architecture details, test/build commands, release workflow, and project conventions are documented in [`AGENTS.md`](AGENTS.md).

---

## 🔒 Security

Please do not report vulnerabilities in public issues. See [SECURITY.md](SECURITY.md) for how to report them privately.

---

## 📄 Credits

Created by **Carlos García Trujillo**.

Independent cross-platform project (Windows, macOS, and Linux) built with Python, [`ttkbootstrap`](https://ttkbootstrap.readthedocs.io/), [`pystray`](https://pystray.readthedocs.io/), [`Pillow`](https://python-pillow.org/), and the Google Gemini / OpenAI-compatible APIs.

---

## 📄 License

Escriba is distributed under the **MIT License**. See [LICENSE](LICENSE).
