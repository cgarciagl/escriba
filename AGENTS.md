# Escriba — Agent Instructions

## Visión general

**Escriba** es una **suite de productividad con IA** multiplataforma (Windows, macOS y Linux X11/Wayland) que vive en la bandeja del sistema y agrupa tres pilares:

1. **Asistente de texto con IA** (`hotkey`, por defecto `Win+Alt+E` / `Ctrl+Cmd+E` / `Ctrl+Alt+E`, más `repeat_hotkey`): transforma texto seleccionado en cualquier aplicación (o redacta desde cero) y sustituye el resultado en el sitio.
2. **Lanzador universal** (`launcher_hotkey`, por defecto `Alt+Space`): búsqueda difusa de apps instaladas y portables, carpetas favoritas, historial de portapapeles (`cb`), calculadora, conversores (unidades, colores, zonas horarias), utilidades (contraseñas, UUID, hash, Base64), comandos del sistema e IA instantánea (`?`, `cmd`, `tr`, `clip`).
3. **Captura y editor de pantalla** (`capture_hotkey`, por defecto `Alt+PrintScreen`): captura de región con barra rápida y editor de anotaciones estilo Greenshot (flechas, figuras, pasos numerados, texto, desenfoque, recorte, copia o guardado), además de poder abrir el editor vacío desde la bandeja.

- **Versión:** `APP_VERSION` en `constants.py` (fuente única de verdad; actualmente `1.5.6`)
- **Plataformas:** Windows (`ctypes.windll`, `winreg`, `RegisterHotKey`), macOS (`pynput`, PyObjC) y Linux X11/Wayland (`pynput`, `xdotool`, `xclip`, respaldo `wtype`/`wl-copy`/`wl-paste`). Todo lo dependiente del sistema pasa por `plataforma.py`.
- **Atajos globales:** Configurables desde Configuración (`hotkey`, `repeat_hotkey`, `launcher_hotkey`, `capture_hotkey`).

---

## Después de cada modificación a cualquier archivo del proyecto

Cada vez que modifiques cualquier archivo del proyecto (`escriba.py`, `Escriba.spec`, módulos, etc.), ejecuta los siguientes pasos **en orden**:

### 1. Cerrar el EXE si está corriendo

```powershell
$proc = Get-Process -Name "Escriba" -ErrorAction SilentlyContinue
if ($proc) {
    Stop-Process -Name "Escriba" -Force
    Start-Sleep -Milliseconds 1500
    Write-Host "Escriba.exe cerrado."
} else {
    Write-Host "Escriba.exe no estaba corriendo."
}
```

### 2. Compilar

```powershell
Set-Location C:\Sistemas\Repos\escriba
pyinstaller Escriba.spec --clean --noconfirm
```

Verifica que el comando terminó con exit code 0 antes de continuar.
Si falla, reporta el error al usuario y **no ejecutes el paso 3**.

### 3. Ejecutar el nuevo EXE

```powershell
Start-Process "C:\Sistemas\Repos\escriba\dist\Escriba.exe"
```

### En macOS (si se trabaja desde un Mac)

```bash
pkill -x Escriba; sleep 1
pyinstaller Escriba.spec --clean --noconfirm && open dist/Escriba.app
```

---

## Arquitectura del proyecto

| Archivo | Responsabilidad |
|---|---|
| `escriba.py` | Punto de entrada (`main()` con guardia de instancia única). Clase `EscribaApp` que orquesta los módulos (`app_modules.py`), aviso Wayland, tray y ventanas. |
| `app_modules.py` | Controladores de ciclo de vida explícito por módulo (`TextAssistantModule`, `LauncherModule`, `CaptureModule`) y `UpdateController`, con activación/desactivación en caliente de hotkeys y tareas en segundo plano. |
| `constants.py` | Constantes globales (`APP_NAME`, `APP_VERSION`, atajos predeterminados, rutas, API URLs, `AI_ACTIONS`/`AI_ACTIONS_EN`; re-exporta `i18n.py`). |
| `i18n.py` | Internacionalización (`DEFAULT_LANGUAGE`, `SUPPORTED_LANGUAGES`, `AI_LANGUAGE_INSTRUCTIONS`, diccionario bilingüe `TRANSLATIONS` y `translate()`). |
| `actions.py` | Carga/valida `actions.json` (soporta `mode`, `apps`, `temperature`, `model`, `strip_markdown`, `auto_replace`), variables `{app}`/`{clipboard}`/`{lang}`/`{date}`/`{time}`/`{datetime}`/`{input:...}`, `add_custom_action`, `action_matches_app`, `strip_code_fences`, `export_actions`/`import_actions`. |
| `history.py` | `History` (últimas respuestas de IA en memoria con persistencia opcional en `history.json` `0600`) y `ClipboardHistory` (historial de portapapeles en memoria para el lanzador). |
| `config.py` | `ConfigManager` — lectura/escritura atómica de `config.json` con cache en memoria; secretos cifrados con DPAPI (Windows) o Llavero (macOS); helper bilingüe `tr()`. |
| `ai_clients.py` | `GeminiClient`, `OpenAICompatibleClient` (streaming, system instruction, temperatura, modelo por acción, historial multi-turno, reintentos) y `generate_text()`. |
| `plataforma.py` | Fachada única de plataforma: `HotkeyManager` (con `hotkey_id`), `send_copy`/`send_paste`, `clipboard_copy`/`clipboard_paste`, `get_foreground_window`/`get_foreground_app_name`/`activate_window`, `StartupManager`, `clipboard_has_non_text`, `is_wayland`, `acquire_single_instance`/`release_single_instance`, `active_hotkey_label`, `tk_shortcut`; re-exporta `platform_clipboard`, `platform_apps` y `platform_screen`. |
| `platform_clipboard.py` | Submódulo de plataforma: conversión `markdown_to_html`, portapapeles enriquecido (`copy_rich_text`, `CF_HTML` Windows) e imágenes (`copy_image_to_clipboard`, `get_clipboard_image`). |
| `platform_apps.py` | Submódulo de plataforma: descubrimiento de apps instaladas (Windows/macOS/Linux), `launch_app`, `open_folder` y `run_system_command`. |
| `platform_screen.py` | Submódulo de plataforma: `virtual_screen_geometry` y `capture_screen` (multi-monitor / Windows / macOS / Linux). |
| `hotkey.py` | (Windows) `HotkeyManager` configurable via `RegisterHotKey` con `hotkey_id`. Helpers `send_ctrl_c`, `send_ctrl_v`. |
| `macos.py` | (macOS) atajo con `pynput`, `⌘C/⌘V` con Quartz, app activa y `get_foreground_app_name` con `NSWorkspace`, `StartupManager` (LaunchAgent) y Llavero (`security -i`). |
| `linux_platform.py` | (Linux X11/Wayland) atajo con `pynput`, `xdotool`, `xclip`, detección Wayland (`is_wayland`/`has_wayland_tools`), portapapeles `wl-copy`/`wl-paste`, foco/app en Hyprland/Sway y respaldo `wtype`, más arranque `.desktop`. |
| `updater.py` | Auto-actualización contra GitHub Releases (`ReleaseInfo` con `release_notes`, verificación SHA-256 obligatoria para auto-instalación, descarga segura y extracción verificada). |
| `ui_windows.py` | Fachada que reexporta las ventanas de la UI (`ui_common`, `ui_menu`, `ui_launcher`, `ui_result`, `ui_config`, `ui_capture`, `ui_editor`). |
| `ui_common.py` | Paleta `_FM_*`, estilos ttk `Escriba.*`, DPI awareness, `TooltipNotification`, `ThinkingWindow`, `SplashBanner`, `AboutWindow`, `UpdateDialog`. |
| `launcher_core.py` | Lógica pura del lanzador universal (sin Tk): comandos del sistema, búsqueda difusa y ranking, calculadora, conversores (unidades, color, zonas horarias), utilidades (contraseñas, UUID, hash, Base64), parsers de IA/web/portapapeles, caché y carpetas favoritas. |
| `capture_engine.py` | Motor gráfico puro sobre Pillow (sin Tk): paleta/herramientas, iconos vectoriales antialiaseados, geometría (`annotation_bbox`, `hit_test_annotation`, `move_annotation`) y render de anotaciones (`render_annotated_image`). |
| `ui_menu.py` | `FloatingMenu`: paleta de acciones de IA con filtrado por `mode`/`apps`, `recent_prompts`, guardado rápido y `{input:...}` (re-exporta `ui_launcher.py` y `launcher_core.py` por compatibilidad). |
| `ui_launcher.py` | `LauncherWindow`: interfaz del lanzador universal (`Alt+Space`) con búsqueda difusa, apps, carpetas favoritas, portapapeles, utilidades offline, comandos del sistema e IA instantánea. |
| `ui_capture.py` | `save_image_dialog`, `ScreenCaptureOverlay` (selección de región) y `CaptureQuickBar` (acciones rápidas post-captura; re-exporta `capture_engine.py` por compatibilidad). |
| `ui_editor.py` | `ImageEditorWindow`: editor de anotaciones estilo Greenshot (flechas, figuras, pasos, texto, desenfoque, recorte, deshacer/rehacer, zoom, copiar/guardar). |
| `ui_result.py` | `run_ai_action`/`start_ai_action` y `ResultWindow` (streaming, diff, Markdown, historial de sesión `◀`/`▶`, contador de palabras y latencia, ajuste multi-turno, encadenamiento `🔗 Encadenar`, pegado HTML con `rich_paste`). |
| `ui_config.py` | `ConfigWindow` (ventana contenedora, pestañas Gemini / Alternativo / General, validación de conflictos `resolve_hotkey_conflicts` y guardado atómico). |
| `ui_config_actions.py` | `ActionsTabMixin`: pestaña y editor visual de acciones de IA (lista, formulario con `apps`, importar/exportar, abrir/restablecer `actions.json`). |
| `ui_config_dialogs.py` | `LauncherDialogsMixin`: diálogos secundarios de gestión de apps portables/personalizadas y carpetas favoritas del lanzador. |
| `tray.py` | `TrayIconManager` — ícono, menú (lanzador, captura, editor de imágenes, historial, configuración) y tooltip dinámico en la bandeja del sistema via `pystray`. |
| `startup.py` | (Windows) `StartupManager` — registro/desregistro en `HKCU\...\Run` para auto-inicio. |
| `Escriba.spec` | Configuración PyInstaller. Windows: `dist\Escriba.exe`, macOS: `dist/Escriba.app`, Linux: `dist/Escriba`. |

### Flujo principal

1. `main()` adquiere el bloqueo de instancia única (`acquire_single_instance()`) y lanza `EscribaApp`.
2. `run()` carga config, inicia el tray icon, muestra `SplashBanner`, arranca los hotkeys configurados (`hotkey`, `repeat_hotkey`, `launcher_hotkey`, `capture_hotkey`), precarga apps del lanzador, inicia el sondeo del historial de portapapeles, avisa si detecta Wayland y programa la comprobación de actualizaciones.
3. **Asistente de texto (`hotkey` / `repeat_hotkey`)**: `_on_hotkey` → `_capture_selected_text` (preserva datos no textuales del portapapeles si no hay texto) → `FloatingMenu` → si la acción tiene `{input:...}`, solicita valores → `start_ai_action` → `ThinkingWindow` → `generate_text` en hilo secundario → `ResultWindow` (streaming, diff, refinar, encadenar, sustituir/insertar en texto plano o HTML).
4. **Lanzador universal (`launcher_hotkey`)**: `_on_launcher_hotkey` → `LauncherWindow` → busca apps, carpetas favoritas, historial de portapapeles, calculadora, conversores, utilidades, comandos del sistema o consultas directas a IA.
5. **Captura y editor (`capture_hotkey` o bandeja)**: `_on_capture_hotkey` → `ScreenCaptureOverlay` → acción post-captura configurada (`CaptureQuickBar`, copiar, guardar o abrir `ImageEditorWindow` para anotar y exportar).

### Clientes de IA

- **Gemini** (`generativelanguage.googleapis.com/v1beta`) y **OpenAI-compatible** (Ollama, OpenAI, OpenRouter…), seleccionables con `provider` en la configuración.
- El prompt de la acción va como *system instruction*; el texto seleccionado (y el historial multi-turno al ajustar), como mensajes de conversación.
- `run_with_retries()` reintenta errores transitorios (429/5xx, red, "modelo ocupado") con backoff exponencial y jitter; con streaming no reintenta tras emitir texto.
- `generate_text()` aplica el fallback al otro proveedor (`fallback_enabled`) solo si el primero no emitió texto (sin propagar el `model` específico del primer proveedor).

---

## Reglas generales del proyecto

- El punto de entrada principal es `escriba.py` (orquestando los módulos existentes en el repositorio). No crear archivos Python adicionales salvo que el usuario lo pida. Si se agrega uno, incluirlo en `hiddenimports` de `Escriba.spec`.
- La compilación siempre usa `Escriba.spec` (no `pyinstaller escriba.py` directo).
- El EXE compilado queda en `dist\Escriba.exe`.
- No modificar `config.json` — es generado en tiempo de ejecución (en `%APPDATA%\\Escriba`).
- Verificar antes de cerrar con `ruff check .` y `python -m pytest -q`.
- Los tests de UI (`tests/test_ui.py`) necesitan Tk real: se omiten sin Tk y corren en la CI de Windows, macOS y Linux (`xvfb-run`).
- La CI (`.github/workflows/tests.yml`) ejecuta `ruff check .`, `pytest`, compila `Escriba.exe`, `Escriba.app` y el binario Linux, comprueba que arrancan y los publica como artefactos.
- Los tests deben poder correr fuera de Windows (`tests/conftest.py` simula `winreg`, `ctypes.windll`, etc.): `python -m pytest -q` y `ruff check .`.
- Stack: `ttkbootstrap`, `pystray`, `Pillow`, `pyperclip`, `ctypes`, `requests`, `keyboard` (solo Windows), `pynput` y `pyobjc-framework-Cocoa/Quartz` (solo macOS, con marcadores en `requirements.txt`). No agregar dependencias sin confirmar con el usuario.
- No usar `ctypes.windll`, `winreg` ni APIs de PyObjC fuera de `hotkey.py`, `startup.py`, `config.py` (DPAPI), `plataforma.py`, `platform_*.py` y `macos.py`: el resto del código debe pasar por `plataforma.py`.
- En macOS, `NSApplication` debe crearse **después** del root de Tk (`init_app()` va tras `tb.Window`) y `pystray` usa `run_detached()` en el hilo principal.
- Fuentes: usar `UI_FONT`, `MONO_FONT`, `EMOJI_FONT` de `ui_common.py` (Segoe UI no existe en macOS).
- La UI usa `ttkbootstrap` con tema "vapor" como base, pero los colores salen de la paleta `_FM_*` de `ui_common.py`. Para botones secundarios, campos, combos, pestañas y scrollbars usar los estilos `Escriba.*` (no `bootstyle="secondary"`/`info`/`danger`, que el tema pinta de rosa/morado/cian). El único `bootstyle` permitido es `warning` (ámbar) para la acción principal y los indicadores de casillas.
- Tamaños en píxeles: pasar por `scaled()`/`center_window()` para respetar el escalado de pantalla.
- Cambios visuales: revisar las capturas de `tools/capturas.py` en ambos idiomas (`--lang es` y `--lang en`, o artefacto "capturas" de la CI) antes de dar el trabajo por terminado para confirmar que ningún texto se recorte, y actualizar `docs/capturas/` + `README.es.md` (español) y `docs/capturas/en/` + `README.md` (inglés) si cambió lo que muestran.
- Los hilos secundarios usan `app.schedule()` para actualizar la UI en el hilo principal de Tk.
- **Soporte bilingüe obligatorio (español e inglés):** los nombres de variables, comentarios y docstrings del código se mantienen en español, pero **toda nueva funcionalidad o modificación visible debe funcionar en ambos idiomas**:
  - Todo texto de la UI, bandeja, menús o notificaciones debe usar `tr(...)` (`config.py`) y agregarse tanto en `TRANSLATIONS["es"]` como en `TRANSLATIONS["en"]` (`i18n.py`) con las mismas claves y placeholders.
  - Si se añaden o modifican acciones predeterminadas, actualizar tanto `AI_ACTIONS` (español) como `AI_ACTIONS_EN` (inglés) en `constants.py` (usando `"preserve_target_language": True` solo en acciones de traducción explícita).
  - Toda invocación a `generate_text()` debe respetar `apply_language` para que la IA responda siempre en el idioma seleccionado por el usuario.
  - Si se documentan nuevas funcionalidades o cambios de uso, actualizar tanto `README.md` (inglés, por defecto) como `README.es.md` (español).

---

## Referencia técnica

### Esquema de `actions.json`
Puedes gestionarlas desde la pestaña **Acciones** en Configuración o editando directamente `actions.json` (`%APPDATA%\Escriba\actions.json` en Windows, `~/Library/Application Support/Escriba/actions.json` en macOS, `~/.config/Escriba/actions.json` en Linux):

```json
[
  {
    "label": "✎  Reescribir",
    "prompt": "Reescribe el siguiente texto para mejorar su claridad y fluidez.",
    "section": "Texto y Contenido",
    "shortcut": "Ctrl+R",
    "auto_replace": false
  }
]
```

* **Variables en prompts:** `{app}`, `{clipboard}`, `{lang}`, `{date}`, `{time}`, `{datetime}` y campos interactivos `{input:Etiqueta}`.
* **`mode`:** `"selection"` (por defecto), `"compose"` (visible sin selección) o `"both"` (ambos).
* **`apps`:** lista opcional de aplicaciones (ej. `["outlook", "code"]`) para mostrar y promover esa acción solo en ellas.
* **`temperature` / `model`:** sobrescribe temperatura (`0.0–2.0`) o modelo para esa acción.
* **`strip_markdown`:** si es `true`, elimina envoltorios ```` ```lang ... ``` ```` de la respuesta.
* **`auto_replace`:** si es `true`, sustituye el texto en la aplicación de origen automáticamente al terminar la generación.

### Claves de `config.json`
Se almacena en `%APPDATA%\Escriba\config.json` (Windows), `~/Library/Application Support/Escriba/config.json` (macOS) o `~/.config/Escriba/config.json` (Linux, con permisos `0600`):

| Clave | Tipo | Descripción |
| --- | --- | --- |
| `api_key_enc` / `api_key_keychain` | string / bool | API Key de Gemini (cifrada con DPAPI en Windows o marcada en Llavero en macOS) |
| `model` | string | Modelo de Gemini seleccionado (por defecto: `gemini-3.5-flash-lite`) |
| `provider` | string | Proveedor principal: `"gemini"` u `"openai"` |
| `fallback_enabled` | boolean | Habilita respaldo automático al proveedor secundario |
| `openai_base_url` / `openai_model` | string | URL base y modelo del proveedor alternativo |
| `openai_api_key_enc` | string | API Key del proveedor alternativo (DPAPI / Llavero) |
| `hotkey` | string | Atajo global principal de texto con IA (p. ej. `"Win+Alt+E"`, `"Ctrl+Alt+K"`) |
| `repeat_hotkey` | string | Atajo secundario para repetir la última acción sin abrir menú |
| `launcher_hotkey` | string | Atajo global del lanzador universal (por defecto: `"Alt+Space"`; `""` desactiva) |
| `capture_hotkey` | string | Atajo global de captura de pantalla (por defecto: `"Alt+PrintScreen"`; `""` desactiva) |
| `capture_after_action` | string | Acción tras capturar región (`"quickbar"`, `"editor"`, `"copy"`, `"save"`) |
| `module_launcher_enabled` | boolean | Activa o desactiva el módulo del lanzador universal (por defecto: `true`) |
| `module_capture_enabled` | boolean | Activa o desactiva el módulo de captura y editor de pantalla (por defecto: `true`) |
| `clipboard_history_enabled` | boolean | Activa o desactiva el sondeo del historial de portapapeles `cb` (por defecto: `true`) |
| `launcher_custom_apps` | array | Aplicaciones portables o personalizadas añadidas al lanzador |
| `launcher_folders` | array | Carpetas favoritas accesibles desde el lanzador |
| `launcher_folder_editor` / `launcher_folder_custom_editor` | string | Modo/editor por defecto para abrir carpetas desde el lanzador |
| `launcher_usage` | object | Contadores de uso para el ranking del lanzador |
| `streaming` | boolean | Mostrar respuesta mientras se genera (por defecto: `true`) |
| `rich_paste` | boolean | Copiar y pegar Markdown convertido a HTML (por defecto: `false`) |
| `persist_history` | boolean | Persistir el historial de respuestas en `history.json` (por defecto: `true`) |
| `autostart` | boolean | Inicio automático al iniciar sesión (por defecto: `false`) |
| `auto_update_check` / `last_update_check` | boolean / number | Comprobación automática de actualizaciones y marca de tiempo |
| `language` | string | Idioma de la UI y respuestas de IA: `"es"` o `"en"` (auto-detectado al inicio) |
| `action_usage` | object | Contadores de uso para promover acciones frecuentes |
| `recent_prompts` | array | Últimas instrucciones libres ejecutadas en el menú |

### Implementación por plataforma

| Aspecto | Windows | macOS | Linux (X11) |
| --- | --- | --- | --- |
| Atajo global por defecto | `Win+Alt+E` | `⌃⌘E` (`Ctrl+Cmd+E`) | `Ctrl+Alt+E` |
| Portapapeles / Pegado | WinAPI + `keyboard` | Quartz (`CGEvent`) | `pynput` + `xclip` (`wtype` en Wayland) |
| Ventana activa | WinAPI (`AttachThreadInput`) | `NSWorkspace` / `NSRunningApplication` | `xdotool` |
| Secretos | DPAPI (`crypt32.dll`) | Llavero (`security -i`) | `config.json` (`chmod 0600`) |
| Inicio automático | Registro `HKCU\...\Run` | `~/Library/LaunchAgents/com.cgarciagl.escriba.plist` | `~/.config/autostart/escriba.desktop` |

### Pruebas, compilación y publicación

#### Requisitos de desarrollo

```bash
pip install -r requirements-dev.txt
```

#### Ejecutar pruebas

```bash
# Tests de lógica (multiplataforma)
python -m pytest -q -rf --ignore=tests/test_ui.py

# Tests de interfaz (requiere Tk real; en Linux sin display usa xvfb-run -a)
python -m pytest -q -rf tests/test_ui.py
```

#### Compilar ejecutable / bundle

```bash
pyinstaller Escriba.spec --clean --noconfirm
```

* En **Windows** genera `dist\Escriba.exe`.
* En **macOS** genera `dist/Escriba.app`.
* En **Linux** genera `dist/Escriba`.

#### Publicar una nueva versión

Al subir un tag con prefijo `v*` (por ejemplo `git tag v0.0.6 && git push origin v0.0.6`), el workflow [`.github/workflows/tests.yml`](.github/workflows/tests.yml) ejecuta todas las pruebas, compila los tres binarios y crea automáticamente la Release en GitHub con `Escriba.exe`, `Escriba-macos.zip` y `Escriba-linux.tar.gz`.

### Estructura del proyecto

```text
escriba/
├── escriba.py          # Orquestador principal: módulos, tray y ciclo de vida
├── app_modules.py      # Controladores de ciclo de vida de módulos y actualizaciones
├── Escriba.spec        # Especificación PyInstaller (Windows .exe, macOS .app, Linux)
├── constants.py        # Versión, rutas base, modelos y acciones predeterminadas
├── i18n.py             # Internacionalización, diccionario bilingüe TRANSLATIONS y translate()
├── config.py           # ConfigManager (thread-safe, escritura atómica, DPAPI/Llavero)
├── actions.py          # Validación, guardado, filtrado y variables de actions.json
├── history.py          # Historial de respuestas IA y de portapapeles en memoria
├── ai_clients.py       # GeminiClient, OpenAICompatibleClient, SSE streaming y reintentos
├── plataforma.py       # Fachada única de plataforma Windows / macOS / Linux
├── platform_clipboard.py # Portapapeles enriquecido (HTML) e imágenes
├── platform_apps.py    # Descubrimiento/lanzamiento de apps, carpetas y comandos
├── platform_screen.py  # Geometría virtual y captura de pantalla multi-monitor
├── hotkey.py           # Windows: RegisterHotKey configurable y helpers de teclado
├── startup.py          # Windows: arranque automático en Registro HKCU
├── macos.py            # macOS: pynput, Quartz, NSWorkspace, LaunchAgent y Llavero
├── linux_platform.py   # Linux (X11/Wayland): pynput, xdotool, wl-clipboard y autostart .desktop
├── updater.py          # Auto-actualización verificada (SHA-256) desde GitHub Releases
├── tray.py             # Ícono y menú dinámico en bandeja / barra de menús
├── ui_windows.py       # Fachada de módulos de interfaz
├── ui_common.py        # Paleta oscura, estilos ttk, DPI awareness y notificaciones
├── launcher_core.py    # Lógica pura del lanzador (scoring, calculadora, conversores, caché)
├── capture_engine.py   # Motor gráfico Pillow: iconos vectoriales, geometría y anotaciones
├── ui_menu.py          # Paleta de comandos IA (FloatingMenu)
├── ui_launcher.py      # Interfaz del lanzador universal (LauncherWindow)
├── ui_capture.py       # Captura de pantalla (ScreenCaptureOverlay) y barra rápida
├── ui_editor.py        # Editor de anotaciones de imágenes (ImageEditorWindow)
├── ui_result.py        # Ventana de resultados: streaming, diff, Markdown y ajuste
├── ui_config.py        # Configuración por pestañas, validación y guardado atómico
├── ui_config_actions.py # Editor visual de acciones IA (ActionsTabMixin)
├── ui_config_dialogs.py # Diálogos de apps portables y carpetas favoritas (LauncherDialogsMixin)
├── tests/              # Suite automatizada con pytest (lógica + Tk)
├── tools/
│   ├── capturas.py     # Generación automática de capturas para documentación
│   └── stats/          # Recolector y dashboard de estadísticas de descargas
└── .github/workflows/  # CI/CD: tests, builds, publicación de Releases y stats
```
