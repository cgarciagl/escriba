# Escriba — Agent Instructions

## Visión general

**Escriba** es una **suite de productividad con IA** multiplataforma (Windows, macOS y Linux X11/Wayland) que vive en la bandeja del sistema y agrupa tres pilares:

1. **Asistente de texto con IA** (`hotkey`, por defecto `Win+Alt+E` / `Ctrl+Cmd+E` / `Ctrl+Alt+E`, más `repeat_hotkey`): transforma texto seleccionado en cualquier aplicación (o redacta desde cero) y sustituye el resultado en el sitio.
2. **Lanzador universal** (`launcher_hotkey`, por defecto `Alt+Space`): búsqueda difusa de apps instaladas y portables, carpetas favoritas, historial de portapapeles (`cb`), snippets (`;`), notas (`note`), historial de IA (`hist`), calculadora, conversores (unidades, colores, zonas horarias), utilidades (contraseñas, UUID, hash, Base64), comandos del sistema, cuentagotas, dictado e IA instantánea (`?`, `cmd`, `tr`, `clip`, `def`, `syn`, `sum`).
3. **Captura y editor de pantalla** (`capture_hotkey`, por defecto `Alt+PrintScreen`): captura de región con barra rápida y editor de anotaciones estilo Greenshot (flechas, figuras, pasos numerados, texto, desenfoque, recorte, copia o guardado), además de poder abrir el editor vacío desde la bandeja.

- **Versión:** `APP_VERSION` en `src/escriba/core/constants.py` (fuente única de verdad; actualmente `1.7.4`)
- **Plataformas:** Windows (`ctypes.windll`, `winreg`, `RegisterHotKey`), macOS (`pynput`, PyObjC) y Linux X11/Wayland (`pynput`, `xdotool`, `xclip`, respaldo `wtype`/`wl-copy`/`wl-paste`). Todo lo dependiente del sistema pasa por el paquete `escriba.plataforma`.
- **Atajos globales:** Configurables desde Configuración (`hotkey`, `repeat_hotkey`, `launcher_hotkey`, `capture_hotkey` y los opcionales `picker_hotkey` / `dictate_hotkey`).

---

## Después de cada modificación a cualquier archivo del proyecto

Cada vez que modifiques cualquier archivo del proyecto (`src/escriba/**`, `Escriba.spec`, etc.), ejecuta los siguientes pasos **en orden**:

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
| `src/escriba/__main__.py` | Punto de entrada (script de PyInstaller y `python src/escriba`): ajusta `sys.path` si se ejecuta como script y llama a `escriba.app.main()`. |
| `src/escriba/app.py` | `main()` con guardia de instancia única y clase `EscribaApp` que orquesta los módulos (`app_modules.py`), aviso Wayland, tray y ventanas. |
| `src/escriba/app_modules.py` | Controladores de ciclo de vida explícito por módulo (`TextAssistantModule`, `LauncherModule`, `CaptureModule`, `WallpaperModule`) y `UpdateController`, con activación/desactivación en caliente de hotkeys y tareas en segundo plano. |
| **`core/`** | **Núcleo sin UI** |
| `src/escriba/core/constants.py` | Constantes globales (`APP_NAME`, `APP_VERSION`, atajos predeterminados, rutas `BASE_DIR`/`RESOURCE_DIR`/`MAIN_SCRIPT`, API URLs, `AI_ACTIONS`/`AI_ACTIONS_EN`; re-exporta `i18n`). |
| `src/escriba/core/i18n.py` | Internacionalización (`DEFAULT_LANGUAGE`, `SUPPORTED_LANGUAGES`, `AI_LANGUAGE_INSTRUCTIONS`, diccionario bilingüe `TRANSLATIONS` y `translate()`). |
| `src/escriba/core/config.py` | `ConfigManager` — lectura/escritura atómica de `config.json` con cache en memoria; secretos cifrados con DPAPI (Windows), Llavero (macOS) o Secret Service (Linux, con caché en memoria y respaldo en texto plano `0600`); helper bilingüe `tr()`. |
| `src/escriba/core/history.py` | `History` (últimas respuestas de IA en memoria con persistencia opcional en `history.json` `0600`) y `ClipboardHistory` (historial de portapapeles en memoria para el lanzador). |
| `src/escriba/core/log.py` | Registro de errores `escriba.log` (rotatorio, `0600`), `crash.log` para caídas nativas en macOS/Linux, captura de errores no controlados (hilos y Tk) y `diagnostic_report()`. Nunca escribe mensajes de excepción que puedan citar textos o claves. |
| `src/escriba/core/updater.py` | Auto-actualización contra GitHub Releases (`ReleaseInfo` con `release_notes`, verificación SHA-256 obligatoria para auto-instalación, descarga segura y extracción verificada). |
| **`plataforma/`** | **Todo lo dependiente del sistema operativo** |
| `src/escriba/plataforma/__init__.py` | Fachada única de plataforma: `HotkeyManager` (con `hotkey_id`), `send_copy`/`send_paste`, `clipboard_copy`/`clipboard_paste`, `get_foreground_window`/`get_foreground_app_name`/`activate_window`, `StartupManager`, `clipboard_has_non_text`, `clipboard_is_sensitive` (Windows/Linux; en macOS siempre `False`, ver «Decisiones y limitaciones conocidas»), `is_wayland`, `acquire_single_instance`/`release_single_instance`, `active_hotkey_label`, `tk_shortcut`; re-exporta `clipboard`, `apps` y `screen`. |
| `src/escriba/plataforma/clipboard.py` | Submódulo de plataforma: conversión `markdown_to_html`, portapapeles enriquecido (`copy_rich_text`, `CF_HTML` Windows) e imágenes (`copy_image_to_clipboard`, `get_clipboard_image`). |
| `src/escriba/plataforma/apps.py` | Submódulo de plataforma: descubrimiento de apps instaladas (Windows/macOS/Linux), `launch_app`, `open_folder` y `run_system_command`. |
| `src/escriba/plataforma/screen.py` | Submódulo de plataforma: `virtual_screen_geometry` y `capture_screen` (multi-monitor / Windows / macOS / Linux). |
| `src/escriba/plataforma/audio.py` | Submódulo de plataforma: `AudioRecorder` (WAV mono 16 kHz para el dictado) con MCI de `winmm` en Windows, `arecord`/`pw-record`/`parecord`/`ffmpeg` en Linux y `ffmpeg`/`rec` en macOS; `AudioUnavailableError` si no hay forma de grabar. |
| `src/escriba/plataforma/wallpaper.py` | Fondo de escritorio animado (experimental; Configuración → General, bandeja o `--fondo <efecto\|detener>`): efectos en el subconjunto común de GLSL/HLSL (`SHADER_EFECTOS`), `encuadrar()`, `Ondas` del puntero, bucle común (`ejecutar()`), `motivo_sin_soporte()` (dónde no se ofrece y por qué), `ProcesoFondo` (arranque y parada desde la app) y la línea de comandos. Cada sistema aporta `preparar()`, `detener()`, `Control` y `Motor`; `Motor` lanza `SinSoporte` si el escritorio no lo permite. Nunca cambia el fondo del usuario. |
| `src/escriba/plataforma/wallpaper_win.py` | (Windows) Motor del fondo animado: `FondoWindows` (lee `IDesktopWallpaper`, nunca escribe), `Dispositivo`/`Lienzo` (Direct3D 11 con `ctypes`) y `Escritorio` (ventana detrás de los iconos, jerarquía clásica y elevada de 24H2). Corre en un proceso aparte. `tools/fondo_prueba.py` lo prueba en el escritorio de la CI. |
| `src/escriba/plataforma/wallpaper_gl.py` | (Linux/macOS) Parte común del fondo animado: `LienzoGL` (OpenGL 3.3 con `ctypes`) e instancia única con archivo bloqueado y SIGTERM. |
| `src/escriba/plataforma/wallpaper_x11.py` | (Linux X11) Motor con Xlib/GLX por `ctypes`. Lee el fondo de GSettings (GNOME, Cinnamon) o de `_XROOTPMAP_ID` (feh y similares). La ventana es de tipo escritorio y **sin** `_NET_WM_STATE_BELOW`: Mutter pondría esa capa sobre los iconos. `tools/fondo_prueba_posix.py` lo prueba en la CI con Openbox. |
| `src/escriba/plataforma/wallpaper_mac.py` | (macOS) Motor con AppKit/NSOpenGL e ImageIO por PyObjC; ventana un nivel por encima del fondo del sistema y por debajo del Finder. `tools/fondo_prueba_posix.py` lo prueba en la CI. |
| `src/escriba/plataforma/hotkey.py` | (Windows) `HotkeyManager` configurable via `RegisterHotKey` con `hotkey_id`. Helpers `send_ctrl_c`, `send_ctrl_v`. |
| `src/escriba/plataforma/startup.py` | (Windows) `StartupManager` — registro/desregistro en `HKCU\...\Run` para auto-inicio. |
| `src/escriba/plataforma/macos.py` | (macOS) atajo con `pynput`, `⌘C/⌘V` con Quartz, app activa y `get_foreground_app_name` con `NSWorkspace`, `StartupManager` (LaunchAgent) y Llavero (`security -i`). |
| `src/escriba/plataforma/linux.py` | (Linux X11/Wayland) atajo con `pynput`, `xdotool`, `xclip`, detección Wayland (`is_wayland`/`has_wayland_tools`), portapapeles `wl-copy`/`wl-paste`, foco/app en Hyprland/Sway y respaldo `wtype`, detección de contenido privado (`x-kde-passwordManagerHint`), secretos con `secret-tool` y arranque `.desktop`. |
| **`assistant/`** | **Pilar 1: asistente de texto con IA** |
| `src/escriba/assistant/actions.py` | Carga/valida `actions.json` (soporta `mode`, `apps`, `temperature`, `model`, `strip_markdown`, `auto_replace`), variables `{app}`/`{clipboard}`/`{lang}`/`{date}`/`{time}`/`{datetime}`/`{input:...}`, `add_custom_action`, `action_matches_app`, `strip_code_fences`, `export_actions`/`import_actions`. |
| `src/escriba/assistant/ai_clients.py` | `GeminiClient`, `OpenAICompatibleClient` (streaming, system instruction, temperatura, modelo por acción, historial multi-turno, adjuntos de imagen/audio, reintentos), `make_attachment`/`image_attachment` y `generate_text()`. |
| `src/escriba/assistant/transforms.py` | Transformaciones locales sin IA (mayúsculas, `snake_case`/`camelCase`, slug, unir/ordenar/deduplicar líneas, estadísticas) y `local_actions()`, que el menú muestra como pseudoacciones (`"local": id`) al filtrar con texto seleccionado. |
| `src/escriba/assistant/dictation.py` | `DictationWindow`: indicador «Grabando…», graba con `AudioRecorder` y envía el audio como adjunto a `start_ai_action` (pega en la ventana de origen con `auto_replace`). |
| `src/escriba/assistant/menu.py` | `FloatingMenu`: paleta de acciones de IA con filtrado por `mode`/`apps`, `recent_prompts`, guardado rápido y `{input:...}` (re-exporta `launcher.window` y `launcher.core` por compatibilidad). |
| `src/escriba/assistant/result.py` | `run_ai_action`/`start_ai_action` y `ResultWindow` (streaming, diff por palabra con `word_diff()`, Markdown, historial de sesión `◀`/`▶`, contador de palabras y latencia, ajuste multi-turno, menú **Más** con encadenamiento, pegado HTML con `rich_paste`). |
| **`launcher/`** | **Pilar 2: lanzador universal** |
| `src/escriba/launcher/core.py` | Fachada de la lógica pura del lanzador universal (sin Tk): re-exporta `text`, `queries`, `calc`, `search` y `storage` para mantener los imports existentes. |
| `src/escriba/launcher/queries.py` | Consultas con prefijo: IA (`?`, `ai`, `cmd`/`>`, `clip`, `tr`, `def`, `syn`, `sum <url>`, `/acción`), web (`g`, `yt`, `gh`, `w`, URLs directas), historial de portapapeles (`cb`) y herramientas (`parse_launcher_tools_query`: snippets `;`/`;+nombre`, notas `note`, historial de IA `hist`). |
| `src/escriba/launcher/web.py` | `fetch_page_text()` y `html_to_text()` (stdlib `html.parser`) para `sum <url>`, con `SUMMARIZE_URL_PROMPT`. |
| `src/escriba/launcher/calc.py` | Calculadora segura sobre AST (porcentajes naturales), utilidades offline (`uuid`, `pass`, `b64`/`b64d`, `sha256`/`md5`, `url`/`urld`, `ts`, `json`) y conversores de unidades, colores y zonas horarias. |
| `src/escriba/launcher/search.py` | Comandos del sistema, puntuación difusa (`score_launcher_item`) y `filter_launcher_items` (orden de prioridad de las consultas y ranking por uso). |
| `src/escriba/launcher/storage.py` | Caché de apps en disco (`launcher_cache.json`, TTL 24 h), apps portables/personalizadas, carpetas favoritas, snippets (`load_snippets`/`save_snippet`/`delete_snippet`) y notas rápidas (`notes_path`/`append_note`). |
| `src/escriba/launcher/text.py` | Helper `_truncate` compartido por los submódulos del lanzador. |
| `src/escriba/launcher/window.py` | `LauncherWindow`: interfaz del lanzador universal (`Alt+Space`) con búsqueda difusa, apps, carpetas favoritas, portapapeles, utilidades offline, comandos del sistema e IA instantánea. Ejecuta cada resultado con la tabla `_ITEM_HANDLERS` (tipo → método `_exec_*`); el pie muestra las teclas de `_KEY_HINTS`, que hay que ampliar al añadir un tipo. |
| `src/escriba/launcher/inline_ai.py` | `build_ai_request()` (prompt, texto, etiqueta y opciones de `?`/`cmd`/`tr`) y `LauncherInlineAIMixin`: respuesta de IA en línea dentro del lanzador (streaming, cancelación, error y paso a `ResultWindow`). |
| **`capture/`** | **Pilar 3: captura y editor de pantalla** |
| `src/escriba/capture/engine.py` | Motor gráfico puro sobre Pillow (sin Tk): paleta/herramientas, iconos vectoriales antialiaseados, geometría (`annotation_bbox`, `hit_test_annotation`, `move_annotation`) y render de anotaciones (`render_annotated_image`). |
| `src/escriba/capture/overlay.py` | `save_image_dialog`, `ScreenCaptureOverlay` (selección de región) y `CaptureQuickBar` (acciones rápidas post-captura; re-exporta `capture.engine` por compatibilidad). |
| `src/escriba/capture/tools.py` | `PinnedImageWindow` (captura fijada siempre encima: arrastrar, zoom con rueda, menú contextual) y `ColorPickerOverlay` (cuentagotas con lupa), más helpers puros `pixel_color`/`rgb_to_hex`/`magnify`. |
| `src/escriba/capture/editor.py` | `ImageEditorWindow`: editor de anotaciones estilo Greenshot (flechas, figuras, pasos, texto, desenfoque, recorte, deshacer/rehacer, zoom, copiar/guardar). |
| `src/escriba/capture/editor_toolbar.py` | `EditorToolbarMixin`: construcción de la ventana del editor (`_build_window` y sus partes: barra superior, propiedades, zoom, estado, paleta de herramientas, lienzo y atajos), iconos cacheados y selección de herramienta, color, grosor y fuente. |
| `src/escriba/capture/editor_canvas.py` | `EditorCanvasMixin`: zoom y render en el lienzo, conversión de coordenadas, interacción con el ratón (selección, dibujo con vista previa, Shift para restringir, recorte) y diálogo de texto. |
| **`ui/`** | **UI compartida** |
| `src/escriba/ui/windows.py` | Fachada que reexporta las ventanas de la UI (`ui.common`, `ui.settings`, `assistant.menu`, `assistant.result`, `launcher.window`, `capture.overlay`, `capture.editor`). |
| `src/escriba/ui/common.py` | Paleta `_FM_*`, estilos ttk `Escriba.*`, DPI awareness, `TooltipNotification`, `ThinkingWindow`, `SplashBanner`, `AboutWindow`, `UpdateDialog`. |
| `src/escriba/ui/settings.py` | `ConfigWindow`: ventana contenedora (cabecera, pie, cuaderno de pestañas), helpers de maquetación (`_card`, `_field_row`, `_secret_row`…) y `_save`, que orquesta el guardado de cada pestaña; reexporta `resolve_hotkey_conflicts`. |
| `src/escriba/ui/settings_ai.py` | `AiTabMixin`: pestaña IA (proveedor principal y respaldo, Gemini, proveedor alternativo OpenAI-compatible), carga de modelos y validación/guardado de esos valores. |
| `src/escriba/ui/settings_modules.py` | `ModuleTabsMixin`: pestañas Asistente / Lanzador / Captura, activación de módulos (`_sync_module_controls`), `resolve_hotkey_conflicts` y guardado de atajos con recarga en caliente. |
| `src/escriba/ui/settings_general.py` | `GeneralTabMixin`: pestaña General (idioma, inicio automático, actualizaciones) y su guardado. |
| `src/escriba/ui/settings_actions.py` | `ActionsTabMixin`: pestaña Acciones (resumen, abrir/restablecer `actions.json`) y `ActionsEditorWindow`: editor en ventana propia (lista por secciones, prompt, opciones avanzadas, **Probar** sin guardar, importar/exportar; pregunta al cerrar con cambios). |
| `src/escriba/ui/settings_dialogs.py` | `LauncherDialogsMixin`: diálogos secundarios de gestión de apps portables/personalizadas y carpetas favoritas del lanzador, y `open_snippets_dialog()` (gestor de snippets). |
| `src/escriba/ui/tray.py` | `TrayIconManager` — ícono, menú (lanzador, captura, editor de imágenes, historial, configuración) y tooltip dinámico en la bandeja del sistema via `pystray`. |
| `assets/` | Recursos gráficos (`escriba.ico`, `escriba_logo.png`); PyInstaller los copia a la raíz del bundle (`RESOURCE_DIR`). |
| `Escriba.spec` | Configuración PyInstaller. Windows: `dist\Escriba.exe`, macOS: `dist/Escriba.app`, Linux: `dist/Escriba`. |

### Flujo principal

1. `main()` adquiere el bloqueo de instancia única (`acquire_single_instance()`) y lanza `EscribaApp`.
2. `run()` carga config, inicia el tray icon, muestra `SplashBanner`, arranca los hotkeys configurados (`hotkey`, `repeat_hotkey`, `launcher_hotkey`, `capture_hotkey`), precarga apps del lanzador, inicia el sondeo del historial de portapapeles, avisa si detecta Wayland y programa la comprobación de actualizaciones.
3. **Asistente de texto (`hotkey` / `repeat_hotkey`)**: `_on_hotkey` → `_capture_selected_text` (preserva datos no textuales del portapapeles si no hay texto) → `FloatingMenu` → si la acción tiene `{input:...}`, solicita valores → `start_ai_action` → `ThinkingWindow` → `generate_text` en hilo secundario → `ResultWindow` (streaming, diff, refinar, encadenar, sustituir/insertar en texto plano o HTML).
4. **Lanzador universal (`launcher_hotkey`)**: `_on_launcher_hotkey` → `LauncherWindow` → busca apps, carpetas favoritas, historial de portapapeles, calculadora, conversores, utilidades, comandos del sistema o consultas directas a IA.
5. **Captura y editor (`capture_hotkey` o bandeja)**: `_on_capture_hotkey` → `ScreenCaptureOverlay` → acción post-captura configurada (`CaptureQuickBar`, copiar, guardar o abrir `ImageEditorWindow` para anotar y exportar). La barra rápida también ofrece **Texto** (OCR: `CaptureModule.extract_text`), **Preguntar** (`ask_about_image`) y **Fijar** (`pin_image`); la imagen viaja como adjunto (`attachments`) por `start_ai_action` → `generate_text`.
6. **Herramientas extra**: cuentagotas (`start_color_picker`, `picker_hotkey` con `hotkey_id=5`, comando `cuentagotas` del lanzador o bandeja) y dictado (`start_dictation`, `dictate_hotkey` con `hotkey_id=6`, comando `dictar` o bandeja) se abren desde `EscribaApp`; los comandos del lanzador que abren herramientas propias van en `LauncherWindow._APP_COMMANDS` y llevan `"extra": True` para no salir en la lista inicial.

### Clientes de IA

- **Gemini** (`generativelanguage.googleapis.com/v1beta`) y **OpenAI-compatible** (Ollama, OpenAI, OpenRouter…), seleccionables con `provider` en la configuración.
- El prompt de la acción va como *system instruction*; el texto seleccionado (y el historial multi-turno al ajustar), como mensajes de conversación.
- Adjuntos (`attachments=[{"mime", "data" base64}]`): van en el **primer** mensaje del usuario (`inline_data` en Gemini; `image_url` / `input_audio` en OpenAI-compatible) y se conservan al regenerar o ajustar. Solo se pasan a `generate()` si hay alguno.
- `run_with_retries()` reintenta errores transitorios (429/5xx, red, "modelo ocupado") con backoff exponencial y jitter; con streaming no reintenta tras emitir texto.
- Si el proveedor corta la respuesta (`finishReason`/`finish_reason` distinto de un fin normal), el resultado es un `IncompleteText` (`str`): hay que consultar `is_incomplete()` **antes** de `strip()` u otra transformación. `ResultWindow` avisa y pide confirmación al sustituir, y `auto_replace` abre la ventana en lugar de pegar.
- `generate_text()` aplica el fallback al otro proveedor (`fallback_enabled`) solo si el primero no emitió texto (sin propagar el `model` específico del primer proveedor).

---

## Reglas generales del proyecto

- Todo el código de la app vive en el paquete `escriba` dentro de `src/`, organizado por subpaquetes (`core`, `plataforma`, `assistant`, `launcher`, `capture`, `ui`). El punto de entrada es `src/escriba/__main__.py` (que llama a `escriba.app.main()`); en desarrollo se ejecuta con `python src/escriba`.
- Los imports internos son siempre absolutos (`from escriba.core.config import tr`), nunca relativos ni por nombre suelto. Los tests y `tools/` añaden `src` a `sys.path` (también `pythonpath = ["src"]` en `pyproject.toml`), y los objetivos de `patch`/`monkeypatch` usan la ruta completa (`"escriba.assistant.ai_clients.requests.post"`).
- No crear archivos Python adicionales salvo que el usuario lo pida. Si se agrega uno, ubicarlo en el subpaquete que corresponda e incluirlo en `hiddenimports` de `Escriba.spec` (con su nombre completo, p. ej. `escriba.core.nuevo`).
- Los recursos gráficos (`escriba.ico`, `escriba_logo.png`) viven en `assets/`.
- La compilación siempre usa `Escriba.spec` (no `pyinstaller src/escriba/__main__.py` directo: el spec fija `pathex`, `hiddenimports` y `assets/`).
- El EXE compilado queda en `dist\Escriba.exe`.
- No modificar `config.json` — es generado en tiempo de ejecución (en `%APPDATA%\\Escriba`).
- Verificar antes de cerrar con `ruff check .` y `python -m pytest -q`.
- Los tests de UI (`tests/test_ui.py`) necesitan Tk real: se omiten sin Tk y corren en la CI de Windows, macOS y Linux (`xvfb-run`).
- La CI (`.github/workflows/tests.yml`) ejecuta `ruff check .`, `pytest`, compila `Escriba.exe`, `Escriba.app` y el binario Linux, comprueba que arrancan y los publica como artefactos.
- Los tests deben poder correr fuera de Windows (`tests/conftest.py` simula `winreg`, `ctypes.windll`, etc.): `python -m pytest -q` y `ruff check .`.
- Stack: `ttkbootstrap`, `pystray`, `Pillow`, `pyperclip`, `ctypes`, `requests`, `keyboard` (solo Windows), `pynput` y `pyobjc-framework-Cocoa/Quartz` (solo macOS, con marcadores en `requirements.txt`). No agregar dependencias sin confirmar con el usuario.
- Un `except Exception` que oculte un fallo real debe llamar a `log_exception()` (`escriba/core/log.py`), salvo en limpiezas triviales. Nunca pasar textos del usuario, respuestas de la IA, claves ni rutas a `log_event()`.
- No usar `ctypes.windll`, `winreg` ni APIs de PyObjC fuera del paquete `escriba/plataforma/` y de `escriba/core/config.py` (DPAPI): el resto del código debe pasar por `escriba.plataforma`.
- En macOS, `NSApplication` debe crearse **después** del root de Tk (`init_app()` va tras `tb.Window`) y `pystray` usa `run_detached()` en el hilo principal.
- Fuentes: usar `UI_FONT`, `MONO_FONT`, `EMOJI_FONT` de `escriba/ui/common.py` (Segoe UI no existe en macOS).
- La UI usa `ttkbootstrap` con tema "vapor" como base, pero los colores salen de la paleta `_FM_*` de `escriba/ui/common.py`. Para botones secundarios, campos, combos, pestañas y scrollbars usar los estilos `Escriba.*` (no `bootstyle="secondary"`/`info`/`danger`, que el tema pinta de rosa/morado/cian). El único `bootstyle` permitido es `warning` (ámbar) para la acción principal y los indicadores de casillas.
- Tamaños en píxeles: pasar por `scaled()`/`center_window()` para respetar el escalado de pantalla.
- Cambios visuales: revisar las capturas de `tools/capturas.py` en ambos idiomas (`--lang es` y `--lang en`, o artefacto "capturas" de la CI, con las carpetas `es/` y `en/`) antes de dar el trabajo por terminado para confirmar que ningún texto se recorte, y actualizar `docs/capturas/` + `README.es.md` (español) y `docs/capturas/en/` + `README.md` (inglés) si cambió lo que muestran.
- Los hilos secundarios usan `app.schedule()` para actualizar la UI en el hilo principal de Tk.
- **Soporte bilingüe obligatorio (español e inglés):** los nombres de variables, comentarios y docstrings del código se mantienen en español, pero **toda nueva funcionalidad o modificación visible debe funcionar en ambos idiomas**:
  - Todo texto de la UI, bandeja, menús o notificaciones debe usar `tr(...)` (`escriba/core/config.py`) y agregarse tanto en `TRANSLATIONS["es"]` como en `TRANSLATIONS["en"]` (`escriba/core/i18n.py`) con las mismas claves y placeholders.
  - Si se añaden o modifican acciones predeterminadas, actualizar tanto `AI_ACTIONS` (español) como `AI_ACTIONS_EN` (inglés) en `escriba/core/constants.py` (usando `"preserve_target_language": True` solo en acciones de traducción explícita).
  - Toda invocación a `generate_text()` debe respetar `apply_language` para que la IA responda siempre en el idioma seleccionado por el usuario.
  - Si se documentan nuevas funcionalidades o cambios de uso, actualizar tanto `README.md` (inglés, por defecto) como `README.es.md` (español).

---

## Referencia técnica

### Esquema de `actions.json`
Puedes gestionarlas desde el editor de acciones (*Configuración → Acciones*) o editando directamente `actions.json` (`%APPDATA%\Escriba\actions.json` en Windows, `~/Library/Application Support/Escriba/actions.json` en macOS, `~/.config/Escriba/actions.json` en Linux):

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
| `api_key_enc` / `api_key_keychain` / `api_key_secret_service` | string / bool | API Key de Gemini (cifrada con DPAPI en Windows, o marcada en Llavero en macOS / Secret Service en Linux) |
| `model` | string | Modelo de Gemini seleccionado (por defecto: `gemini-3.5-flash-lite`) |
| `provider` | string | Proveedor principal: `"gemini"` u `"openai"` |
| `fallback_enabled` | boolean | Habilita respaldo automático al proveedor secundario |
| `openai_base_url` / `openai_model` | string | URL base y modelo del proveedor alternativo |
| `openai_api_key_enc` | string | API Key del proveedor alternativo (DPAPI / Llavero / Secret Service) |
| `hotkey` | string | Atajo global principal de texto con IA (p. ej. `"Win+Alt+E"`, `"Ctrl+Alt+K"`) |
| `repeat_hotkey` | string | Atajo secundario para repetir la última acción sin abrir menú |
| `launcher_hotkey` | string | Atajo global del lanzador universal (por defecto: `"Alt+Space"`; `""` desactiva) |
| `capture_hotkey` | string | Atajo global de captura de pantalla (por defecto: `"Alt+PrintScreen"`; `""` desactiva) |
| `picker_hotkey` / `dictate_hotkey` | string | Atajos opcionales del cuentagotas (pestaña Captura, solo con el módulo activo) y del dictado (pestaña Asistente; pulsarlo mientras graba detiene y transcribe). Por defecto `""` (desactivados); los conflictos se omiten con `resolve_tool_hotkeys` |
| `capture_after_action` | string | Acción tras capturar región: `"menu"` (barra rápida, por defecto), `"editor"` o `"copy"` |
| `module_launcher_enabled` | boolean | Activa o desactiva el módulo del lanzador universal (por defecto: `true`) |
| `module_capture_enabled` | boolean | Activa o desactiva el módulo de captura y editor de pantalla (por defecto: `true`) |
| `clipboard_history_enabled` | boolean | Activa o desactiva el sondeo del historial de portapapeles `cb` (por defecto: `true`; en Windows y Linux omite lo marcado como privado por los gestores de contraseñas) |
| `launcher_custom_apps` | array | Aplicaciones portables o personalizadas añadidas al lanzador |
| `launcher_folders` | array | Carpetas favoritas accesibles desde el lanzador |
| `launcher_folder_editor` / `launcher_folder_custom_editor` | string | Modo/editor por defecto para abrir carpetas desde el lanzador |
| `launcher_usage` | object | Contadores de uso para el ranking del lanzador |
| `streaming` | boolean | Mostrar respuesta mientras se genera (por defecto: `true`) |
| `rich_paste` | boolean | Copiar y pegar Markdown convertido a HTML (por defecto: `false`) |
| `persist_history` | boolean | Persistir el historial de respuestas en `history.json` (por defecto: `true`) |
| `wallpaper_effect` | string | Efecto del fondo animado: `"agua"`, `"lluvia"`, `"profundidad"`, `"luciernagas"` o `""` (desactivado, por defecto). Lo aplica `WallpaperModule` |
| `autostart` | boolean | Inicio automático al iniciar sesión (por defecto: `false`) |
| `auto_update_check` / `last_update_check` | boolean / number | Comprobación automática de actualizaciones y marca de tiempo |
| `language` | string | Idioma de la UI y respuestas de IA: `"es"` o `"en"` (auto-detectado al inicio) |
| `action_usage` | object | Contadores de uso para promover acciones frecuentes |
| `recent_prompts` | array | Últimas instrucciones libres ejecutadas en el menú |
| `snippets` | array | Snippets del lanzador (`{"name", "text"}`; el texto admite las variables de los prompts) |
| `notes_file` | string | Ruta opcional del archivo de notas rápidas (por defecto `notes.md` junto a `config.json`) |

### Implementación por plataforma

| Aspecto | Windows | macOS | Linux (X11) |
| --- | --- | --- | --- |
| Atajo global por defecto | `Win+Alt+E` | `⌃⌘E` (`Ctrl+Cmd+E`) | `Ctrl+Alt+E` |
| Portapapeles / Pegado | WinAPI + `keyboard` | Quartz (`CGEvent`) | `pynput` + `xclip` (`wtype` en Wayland) |
| Ventana activa | WinAPI (`AttachThreadInput`) | `NSWorkspace` / `NSRunningApplication` | `xdotool` |
| Secretos | DPAPI (`crypt32.dll`) | Llavero (`security -i`) | Secret Service (`secret-tool`) o `config.json` (`chmod 0600`) |
| Contenido privado en el historial `cb` | `ExcludeClipboardContentFromMonitorProcessing`, `Clipboard Viewer Ignore`, `CanIncludeInClipboardHistory = 0` | No se inspecciona (ver abajo) | `x-kde-passwordManagerHint` (`wl-paste --list-types` / `xclip -t TARGETS`) |
| Inicio automático | Registro `HKCU\...\Run` | `~/Library/LaunchAgents/com.cgarciagl.escriba.plist` | `~/.config/autostart/escriba.desktop` |

### Decisiones y limitaciones conocidas

- **macOS no inspecciona el portapapeles** (`clipboard_is_sensitive()` devuelve siempre `False`). El primer intento (`d28e9f6`, 2026-12-02) leía los tipos `org.nspasteboard.ConcealedType` / `TransientType` / `AutoGeneratedType` con `NSPasteboard`, y la prueba de humo de macOS en la CI empezó a morir de forma intermitente unos 3-4 s tras arrancar (`Trace/BPT trap: 5`). Lo que se sabe:
  - `73ec27f` leyó los tipos fuera de proceso (`osascript -l JavaScript`) y la app siguió muriendo en `main`.
  - La bisección en ramas `ci/bisect-*` (8 arranques por commit, de `f6ff64e` a `73ec27f`) dio 0/8 caídas en todos los commits: no se reprodujo.
  - Los commits anteriores en `main` (`46c4786`, `3cbe37a`, `a374033`) nunca ejecutaron la prueba de humo de macOS (fallaba antes el job de tests), así que no está demostrado que la caída la causara la detección.
  - Causa raíz identificada: `pynput.keyboard.GlobalHotKeys` ejecutaba listeners en hilos secundarios y llamaba a APIs de HIToolbox (`TISGetInputSourceProperty` / `TSMCurrentAsciiCapableKeyboardLayoutInputSourceRefCreate`) fuera del hilo principal tras inicializar Tk/AppKit, lo que disparaba `dispatch_assert_queue` (`SIGTRAP` / `Trace/BPT trap: 5`), especialmente en macOS Monterey y de forma intermitente en versiones posteriores. Reemplazado por un único `Quartz.CGEventTapCreate` integrado en `CFRunLoopGetMain()` (sin `pynput` ni hilos secundarios en macOS).
- **Linux (Ubuntu 22.04) y fuentes en la ventana de opciones**: al añadir los combos de atajo del cuentagotas y del dictado con `font=(MONO_FONT, 9)` (`8c5db68`), la prueba de humo de Linux empezó a caer siempre con segfault al abrir la bienvenida (`Tk_AllocFontFromObj` → `Tk_MeasureChars` → `XSync`, en libtk/libX11 empaquetadas de 22.04; en 24.04 no pasa). Quitar `font=` de esos dos combos lo arregló. No se encontró la causa exacta (no es `XFT_MAX_UNREF_FONTS`); si vuelve a caer al añadir widgets a `ConfigWindow`, probar primero sin fuente propia. Con `ESCRIBA_FAULTHANDLER=1` la app vuelca la pila nativa.
- **Historial de portapapeles por sondeo** (cada 1,5 s, `LauncherModule.poll_clipboard`). La marca de contenido privado solo se comprueba cuando cambia el texto copiado. Escuchar eventos en Windows (`AddClipboardFormatListener` / `WM_CLIPBOARDUPDATE`) quedó pospuesto: exige una ventana oculta con bucle de mensajes propio en otro hilo y el beneficio es pequeño.
- **Secretos en Linux:** se leen de Secret Service una vez y se cachean en memoria (`ConfigManager._secret_service_cache`); si `secret-tool` no está, no hay `DBUS_SESSION_BUS_ADDRESS` o el llavero falla, se guardan en `config.json` (`0600`) para no perder la clave.
- **Migración de secretos en texto plano:** si proteger una clave falla, no se reintenta en esa sesión (`ConfigManager._migration_failed`); si no, cada lectura lanzaría `secret-tool`/`security`.
- **`config.json` ilegible:** se renombra a `config.json.corrupt-<fecha>` antes de recrearlo con valores por defecto, para poder recuperar claves y ajustes a mano.
- **Actualizador en macOS/Linux:** el script de sustitución aparta el `.app` actual como `*.escriba-old` (macOS) o copia el binario nuevo a `*.escriba-new` y lo renombra encima (Linux); si algo falla, se conserva o restaura la versión anterior y se relanza igualmente. Los tests (`TestReplacerScripts`) ejecutan los scripts reales con `sh`.
- **`__main__.py` no toca `sys.path` en el ejecutable congelado:** ahí `__file__` apunta a `_MEIPASS`, y quitarlo rompe el import de `escriba` («No module named 'escriba'»). Al comprobar el EXE, no basta con que el proceso siga vivo: el diálogo de excepción no controlada de PyInstaller lo mantiene abierto.
- **Al mover código entre módulos:** mantener las fachadas que reexportan (`launcher/core.py`, `plataforma/__init__.py`, `ui/windows.py`, `assistant/menu.py`, `ui/settings.py`) y mover también los objetivos de `patch` en `tests/` y `tools/capturas.py` al módulo donde se busca el nombre. `tests/test_constants.py` falla si un módulo no está en `hiddenimports` o si falta una clave `tr()` en algún idioma.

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

Antes de crearla, el job `release` comprueba que el tag coincide con `APP_VERSION` y toma el texto de la release con [`scripts/release-notes.mjs`](scripts/release-notes.mjs), que busca en este orden:

1. `docs/RELEASE_NOTES_X.Y.Z.md`
2. `docs/RELEASE_NOTES_X.Y.md` (solo para versiones `X.Y.0`)
3. La sección `## [X.Y.Z]` de `CHANGELOG.md` (formato Keep a Changelog), si existe
4. Si no encuentra nada, la Release usa las notas que genera GitHub.

El título `# …` inicial del archivo se quita (la Release ya lleva el suyo). Las notas se escriben en inglés; para comprobarlas en local: `node scripts/release-notes.mjs v1.7.0`.

### Estructura del proyecto

```text
escriba/
├── src/escriba/                 # Paquete principal de la app
│   ├── __main__.py              # Punto de entrada (PyInstaller y `python src/escriba`)
│   ├── app.py                   # EscribaApp + main(): módulos, tray y ciclo de vida
│   ├── app_modules.py           # Controladores de ciclo de vida de módulos y actualizaciones
│   ├── core/                    # Núcleo sin UI
│   │   ├── constants.py         # Versión, rutas base, modelos y acciones predeterminadas
│   │   ├── i18n.py              # Diccionario bilingüe TRANSLATIONS y translate()
│   │   ├── config.py            # ConfigManager (thread-safe, escritura atómica, DPAPI/Llavero/Secret Service)
│   │   ├── history.py           # Historial de respuestas IA y de portapapeles
│   │   └── updater.py           # Auto-actualización verificada (SHA-256) desde GitHub Releases
│   ├── plataforma/              # Capa de sistema operativo
│   │   ├── __init__.py          # Fachada única Windows / macOS / Linux
│   │   ├── clipboard.py         # Portapapeles enriquecido (HTML) e imágenes
│   │   ├── apps.py              # Descubrimiento/lanzamiento de apps, carpetas y comandos
│   │   ├── screen.py            # Geometría virtual y captura multi-monitor
│   │   ├── audio.py             # Grabación de micrófono para el dictado
│   │   ├── hotkey.py            # Windows: RegisterHotKey y helpers de teclado
│   │   ├── startup.py           # Windows: arranque automático en Registro HKCU
│   │   ├── macos.py             # macOS: pynput, Quartz, NSWorkspace, LaunchAgent y Llavero
│   │   └── linux.py             # Linux (X11/Wayland): pynput, xdotool, wl-clipboard, .desktop
│   ├── assistant/               # Pilar 1: asistente de texto con IA
│   │   ├── actions.py           # Validación, guardado, filtrado y variables de actions.json
│   │   ├── ai_clients.py        # GeminiClient, OpenAICompatibleClient, streaming y reintentos
│   │   ├── menu.py              # Paleta de comandos IA (FloatingMenu)
│   │   ├── result.py            # Ventana de resultados: streaming, diff, Markdown y ajuste
│   │   ├── transforms.py        # Transformaciones locales de texto sin IA
│   │   └── dictation.py         # Dictado por voz (grabar → transcribir → pegar)
│   ├── launcher/                # Pilar 2: lanzador universal
│   │   ├── core.py              # Fachada de la lógica pura (re-exporta los siguientes)
│   │   ├── queries.py           # Consultas con prefijo: IA, web y portapapeles
│   │   ├── calc.py              # Calculadora, utilidades offline y conversores
│   │   ├── search.py            # Comandos del sistema, puntuación y filtrado
│   │   ├── storage.py           # Caché de apps, apps personalizadas y carpetas favoritas
│   │   ├── text.py              # Helper _truncate compartido
│   │   ├── window.py            # Interfaz Tk (LauncherWindow) y despacho por tipo de resultado
│   │   ├── inline_ai.py         # IA en línea del lanzador (mixin) y build_ai_request
│   │   └── web.py               # Descarga y extracción de texto de páginas (sum <url>)
│   ├── capture/                 # Pilar 3: captura y editor de pantalla
│   │   ├── engine.py            # Motor Pillow: iconos vectoriales, geometría y anotaciones
│   │   ├── overlay.py           # Selección de región (ScreenCaptureOverlay) y barra rápida
│   │   ├── editor.py            # Editor de anotaciones (ImageEditorWindow): estado, deshacer y archivo
│   │   ├── editor_toolbar.py    # Mixin: ventana, barras y controles del editor
│   │   ├── editor_canvas.py     # Mixin: lienzo, zoom e interacción con el ratón
│   │   └── tools.py             # Captura fijada y cuentagotas de color
│   └── ui/                      # UI compartida
│       ├── windows.py           # Fachada de ventanas
│       ├── common.py            # Paleta oscura, estilos ttk, DPI awareness y notificaciones
│       ├── settings.py          # Ventana de configuración y orquestación del guardado
│       ├── settings_ai.py       # Pestaña IA: proveedores, claves y modelos (AiTabMixin)
│       ├── settings_modules.py  # Pestañas Asistente / Lanzador / Captura (ModuleTabsMixin)
│       ├── settings_general.py  # Pestaña General: idioma, arranque y actualizaciones
│       ├── settings_actions.py  # Editor visual de acciones IA (ActionsTabMixin)
│       ├── settings_dialogs.py  # Diálogos de apps portables y carpetas (LauncherDialogsMixin)
│       └── tray.py              # Ícono y menú dinámico en bandeja / barra de menús
├── assets/                      # escriba.ico y escriba_logo.png
├── Escriba.spec                 # Especificación PyInstaller (Windows .exe, macOS .app, Linux)
├── build_exe.bat / build_exe.ps1 # Compilación local en Windows (cierra, compila y lanza el EXE)
├── pyproject.toml               # Configuración de ruff y pytest (pythonpath = src)
├── tests/                       # Suite automatizada con pytest (lógica + Tk)
├── scripts/release-notes.mjs    # Notas de la Release a partir de docs/RELEASE_NOTES_*.md o CHANGELOG.md
├── docs/RELEASE_NOTES_*.md      # Notas de cada versión, en inglés (las usa la Release)
├── tools/
│   ├── capturas.py              # Generación automática de capturas para documentación
│   └── stats/                   # Recolector y dashboard de estadísticas de descargas
└── .github/workflows/           # CI/CD: tests, builds, publicación de Releases y stats
```
