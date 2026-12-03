# Plan de refactorización de Escriba

Plan progresivo para ordenar la arquitectura de **Escriba** como suite de productividad con IA, ordenado **de lo más sencillo y seguro a lo más complejo y estructural**.

---

## Diagnóstico actual

El proyecto cuenta con ~18.200 líneas de Python (~5.100 de ellas en `tests/`), pero concentra demasiado código en pocos archivos planos en la raíz:

| Archivo | Líneas aprox. | Problema principal |
| --- | ---: | --- |
| `ui_menu.py` | 2.708 | Mezcla dos ventanas (`FloatingMenu` y `LauncherWindow`) con toda la lógica pura del lanzador (calculadora, conversores, búsqueda difusa, utilidades, caché). |
| `ui_capture.py` | 2.046 | Mezcla renderizado vectorial/anotaciones en Pillow con el overlay de captura, la barra rápida y el editor completo. |
| `ui_config.py` | 1.250 | Una sola clase (`ConfigWindow`) concentra 4 pestañas y un editor visual completo de acciones. |
| `plataforma.py` | 1.249 | Mezcla portapapeles/HTML/imágenes, descubrimiento de apps, comandos del sistema, captura de pantalla y utilidades de ventana. |
| `constants.py` | 1.107 | Mezcla constantes de aplicación con todo el diccionario bilingüe `TRANSLATIONS` (~760 líneas). |

---

## Reglas transversales para todas las fases

Antes de empezar cualquier fase:

1. **Un paso = un PR pequeño**: no mezclar refactorización con nuevas funcionalidades.
2. **Compatibilidad hacia atrás con tests**: al mover funciones o clases, re-exportarlas temporalmente desde el módulo original para no romper imports ni `monkeypatch` en `tests/`.
3. **Actualizar `Escriba.spec`**: todo módulo o paquete nuevo debe añadirse a `COMMON_IMPORTS` (o `PLATFORM_IMPORTS`) en `Escriba.spec`.
4. **Verificación obligatoria por fase**:
   - `ruff check .`
   - `python -m pytest -q -rf --ignore=tests/test_ui.py`
   - `python -m pytest -q -rf tests/test_ui.py` (en entorno con Tk / `xvfb-run` / CI)
   - Comprobar build en CI (`Escriba.exe`, `Escriba.app`, binario Linux).

---

## Resumen de fases

| Fase | Objetivo | Complejidad | Riesgo | Impacto en mantenibilidad |
| :---: | --- | :---: | :---: | :---: |
| 1 ✅ | Separar traducciones de `constants.py` → `i18n.py` | Muy baja | Muy bajo | Medio |
| 2 ✅ | Extraer lógica pura del lanzador de `ui_menu.py` → `launcher_core.py` | Baja | Bajo | Muy alto |
| 3 ✅ | Separar `FloatingMenu` y `LauncherWindow` → `ui_launcher.py` | Baja | Bajo | Alto |
| 4 ✅ | Separar motor de anotaciones y editor en `ui_capture.py` → `capture_engine.py` + `ui_editor.py` | Media | Bajo-Medio | Alto |
| 5 ✅ | Dividir pestañas y editor de acciones en `ui_config.py` → `ui_config_actions.py` + `ui_config_dialogs.py` | Media | Medio | Medio-Alto |
| 6 ✅ | Modularizar `plataforma.py` por dominio → `platform_clipboard.py` + `platform_apps.py` + `platform_screen.py` | Media-Alta | Medio | Alto |
| 7 ✅ | Hacer activables/desactivables los módulos de la suite → `app_modules.py` | Alta | Medio-Alto | Alto (producto + rendimiento) |
| 8 ✅ | Portapapeles seguro y secretos en Linux (Windows y Linux; macOS excluido) | Alta | Alto | Alto (seguridad + SO) |
| 9 ✅ | Reorganizar en el paquete `src/escriba/` (`core/`, `plataforma/`, `assistant/`, `launcher/`, `capture/`, `ui/`) | Alta | Alto | Alto (largo plazo) |
| 10 | Dividir los archivos grandes que quedan (`launcher/core.py`, `capture/editor.py`, `launcher/window.py`, `ui/settings.py`) | Media | Bajo-Medio | Alto |

---

## Fase 1 ✅ — Separar traducciones de `constants.py` *(Completada)*

**Complejidad:** Muy baja · **Riesgo:** Muy bajo · **Estado:** Terminada

### Qué hacer
- [x] Crear `i18n.py` y mover `DEFAULT_LANGUAGE`, `SUPPORTED_LANGUAGES`, `LANGUAGE_LABELS`, `AI_LANGUAGE_INSTRUCTIONS`, `TRANSLATIONS` y `translate()` desde `constants.py` (~760 líneas).
- [x] En `constants.py`, re-exportar los símbolos desde `i18n.py` para mantener 100 % de compatibilidad con `config.py` y `tests/`.
- [x] Añadir `i18n` a `COMMON_IMPORTS` en `Escriba.spec`.

### Resultado obtenido
- `constants.py` pasó de ~1.108 líneas a 338 líneas (`i18n.py`: 781 líneas).
- Editar o añadir idiomas ya no ensucia el archivo de constantes del sistema.

---

## Fase 2 ✅ — Extraer la lógica pura del lanzador fuera de `ui_menu.py` *(Completada)*

**Complejidad:** Baja · **Riesgo:** Bajo · **Estado:** Terminada

### Qué hacer
- [x] Mover todas las funciones **sin dependencia de Tkinter** de `ui_menu.py` a `launcher_core.py`:
  - Comandos del sistema: `get_system_commands`.
  - Búsqueda difusa y ranking: `_is_subsequence`, `score_launcher_item`, `filter_launcher_items`.
  - Calculadora: `_rewrite_percentages`, `evaluate_math_expression`.
  - Parsers de consulta: `parse_launcher_ai_query`, `parse_launcher_web_query`, `parse_launcher_utility_query`, `parse_launcher_clipboard_query`.
  - Utilidades y conversores: `_generate_secure_password`, `_convert_units`, `_convert_color`, `_lookup_timezone`.
  - Caché y datos: `load_favorite_folders`, `load_launcher_cache`, `save_launcher_cache`, `load_custom_launcher_apps`.
- [x] Mantener re-exportaciones en `ui_menu.py` para compatibilidad con tests y añadir `launcher_core` a `Escriba.spec`.

### Resultado obtenido
- `ui_menu.py` pasó de 2.708 líneas a ~1.582 líneas (`launcher_core.py`: 1.163 líneas).
- Toda la lógica del lanzador quedó desacoplada de Tkinter y verificable sin entorno gráfico.

---

## Fase 3 ✅ — Separar `FloatingMenu` y `LauncherWindow` *(Completada)*

**Complejidad:** Baja · **Riesgo:** Bajo · **Estado:** Terminada

### Qué hacer
- [x] Dejar en `ui_menu.py` únicamente la paleta de acciones de IA (`FloatingMenu` y sus helpers: `group_by_section`, `button_text`, `build_items`, `_with_frequent_first`), re-exportando `LauncherWindow` y `launcher_core` por compatibilidad.
- [x] Mover `LauncherWindow` a `ui_launcher.py`.
- [x] Actualizar `ui_windows.py` para importar `LauncherWindow` desde `ui_launcher.py` y actualizar los `patch("ui_menu....")` de `TestLauncherWindow` en `tests/test_ui.py` hacia `ui_launcher`.
- [x] Añadir `ui_launcher` a `COMMON_IMPORTS` en `Escriba.spec`.

### Resultado obtenido
- `ui_menu.py` (~643 líneas) y `ui_launcher.py` (~996 líneas) tienen responsabilidades claras e independientes.

---

## Fase 4 ✅ — Separar motor de render/anotaciones y editor en `ui_capture.py` *(Completada)*

**Complejidad:** Media · **Riesgo:** Bajo-Medio · **Estado:** Terminada

### Qué hacer
Dividir `ui_capture.py` (2.046 líneas) en tres piezas limpias:

1. - [x] **`capture_engine.py`** (lógica pura de Pillow, sin Tk ni ttkbootstrap — 518 líneas):
   - Paleta, grosores y definición de herramientas del editor.
   - Renderizado de iconos vectoriales y swatches (`_render_editor_icon`, `_render_color_swatch`, `_render_stroke_dot`).
   - Geometría y render de anotaciones (`_draw_arrow`, `annotation_bbox`, `hit_test_annotation`, `move_annotation`, `render_annotated_image`, `_load_font`, `_contrast_fg`).
2. - [x] **`ui_capture.py`** (flujo de captura — 401 líneas):
   - `save_image_dialog`, `ScreenCaptureOverlay` y `CaptureQuickBar`, re-exportando `capture_engine` por compatibilidad.
3. - [x] **`ui_editor.py`** (editor completo — 1.212 líneas):
   - `ImageEditorWindow`, importando el motor desde `capture_engine.py` y el overlay/diálogo desde `ui_capture.py`.
- [x] Actualizar `ui_windows.py`, `tools/capturas.py`, `tests/test_capture.py` y `Escriba.spec`.

### Resultado obtenido
- El motor gráfico (`capture_engine.py`) es 100 % independiente de Tk y verificable solo con Pillow.
- `ui_capture.py` pasó de 2.046 líneas a 401 líneas, y `ImageEditorWindow` vive aislado en `ui_editor.py` sin imports circulares.

---

## Fase 5 ✅ — Descomponer `ui_config.py` *(Completada)*

**Complejidad:** Media · **Riesgo:** Medio · **Estado:** Terminada

### Qué hacer
- [x] Extraer el **editor visual de acciones** (lista, formulario con `apps`, importar/exportar, abrir/restablecer `actions.json`) a `ui_config_actions.py` (`ActionsTabMixin`).
- [x] Extraer los **diálogos secundarios del lanzador** (apps portables/personalizadas y carpetas favoritas) a `ui_config_dialogs.py` (`LauncherDialogsMixin`).
- [x] Extraer la validación de conflictos de atajos a una función pura testeable sin Tk (`resolve_hotkey_conflicts`) y usarla en `ConfigWindow._save()`.
- [x] Añadir `ui_config_actions` y `ui_config_dialogs` a `COMMON_IMPORTS` en `Escriba.spec`.

### Resultado obtenido
- `ui_config.py` bajó de 1.251 líneas a ~620 líneas, centrado en la ventana contenedora, proveedores, General y guardado atómico (`ui_config_actions.py`: 363 líneas, `ui_config_dialogs.py`: 366 líneas).
- 100 % compatible con los tests existentes (`cw._act_label_var`, `patch("ui_config.save_actions")`, `StartupManager`).

---

## Fase 6 ✅ — Modularizar `plataforma.py` por dominio *(Completada)*

**Complejidad:** Media-Alta · **Riesgo:** Medio · **Estado:** Terminada

### Qué hacer
`plataforma.py` (1.250 líneas) se dividió manteniendo `plataforma.py` como **fachada pública única**, delegando internamente en tres submódulos cohesivos:

- [x] `platform_clipboard.py` (331 líneas): `markdown_to_html`, `_build_win_cf_html`, `_win_clipboard_api`, `_win_set_clipboard`, `copy_rich_text`, `copy_image_to_clipboard`, `get_clipboard_image`.
- [x] `platform_apps.py` (531 líneas): descubrimiento de apps (Windows Start Menu / UWP / App Paths, macOS `.app`, Linux `.desktop`), `launch_app`, `open_folder`, `run_system_command`.
- [x] `platform_screen.py` (97 líneas): `virtual_screen_geometry`, `capture_screen`.
- [x] `plataforma.py` (383 líneas): hotkeys, foco de ventana, instancia única, utilidades de atajos y re-exportación de los tres módulos anteriores.
- [x] Compatibilidad garantizada con `monkeypatch.setattr(plataforma, ...)` y `patch("plataforma....")` en `tests/test_plataforma.py` mediante resolución dinámica vía `sys.modules["plataforma"]`.
- [x] Añadidos `platform_apps`, `platform_clipboard` y `platform_screen` a `COMMON_IMPORTS` en `Escriba.spec`.

---

## Fase 7 ✅ — Módulos activables/desactivables en la suite *(Completada)*

**Complejidad:** Alta · **Riesgo:** Medio-Alto · **Estado:** Terminada

### Qué hacer
Tratar los tres pilares como módulos con ciclo de vida explícito en `EscribaApp` (`escriba.py`):

- [x] Configuración explícita (además de dejar el atajo vacío `""`):
  - `module_launcher_enabled` (por defecto `True`)
  - `module_capture_enabled` (por defecto `True`)
  - `clipboard_history_enabled` (por defecto `True`)
- [x] Si un módulo está desactivado:
  - No registra su hotkey global.
  - No ejecuta trabajo en segundo plano (`preload_apps`, `_poll_clipboard`) y cancela temporizadores/limpia historial de portapapeles al desactivar en caliente.
  - Oculta sus entradas en `TrayIconManager` (`tray.py`) y atenúa los controles dependientes en Configuración (`ui_config.py`).
- [x] Extraer el ciclo de vida de cada módulo (`TextAssistantModule`, `LauncherModule`, `CaptureModule`) y `UpdateController` a `app_modules.py` para mantener `EscribaApp` ligero.
- [x] Añadir `app_modules` a `COMMON_IMPORTS` en `Escriba.spec`.

### Resultado obtenido
- `escriba.py` bajó de 545 líneas a 367 líneas (`app_modules.py`: 521 líneas), actuando como orquestador ligero (<400 líneas).
- Quien solo quiera el asistente de texto puede desactivar Lanzador, Captura y/o Portapapeles (`cb`) desde **Configuración → General** sin registrar sus atajos ni ejecutar tareas en segundo plano.

---

## Fase 8 ✅ — Portapapeles seguro y secretos en Linux *(Completada en Windows y Linux; macOS excluido a propósito)*

**Complejidad:** Alta · **Riesgo:** Alto (específico por SO)

### Alcance decidido
- **Windows y Linux:** sí. **macOS:** no se toca el portapapeles (ver «Por qué macOS queda fuera»).
- **Escucha por eventos en Windows** (`AddClipboardFormatListener` / `WM_CLIPBOARDUPDATE`): se pospone. Requiere una ventana oculta con su propio bucle de mensajes en otro hilo; es el cambio de más riesgo y el de menor beneficio, porque el sondeo cada 1,5 s ya es barato.

### Qué se hizo
- [x] `clipboard_is_sensitive()` en la fachada `escriba.plataforma`; el historial `cb` no guarda lo que los gestores de contraseñas marcan como privado:
  - **Windows:** formatos `ExcludeClipboardContentFromMonitorProcessing`, `Clipboard Viewer Ignore` y `CanIncludeInClipboardHistory = 0` (1Password, Bitwarden, KeePass…).
  - **Linux:** tipo `x-kde-passwordManagerHint` (KeePassXC y otros), listado con `wl-paste --list-types` (Wayland) o `xclip -t TARGETS` (X11).
  - **macOS:** devuelve siempre `False` sin llamar a ninguna API del sistema.
- [x] El sondeo solo comprueba la marca cuando cambia el texto copiado (evita lanzar un proceso cada 1,5 s en Linux).
- [x] **Linux — opción de desactivar el historial:** ya existía desde la fase 7 (`clipboard_history_enabled`, pestaña Lanzador).
- [x] **Secretos en Linux con Secret Service** mediante `secret-tool` (libsecret), sin dependencias de Python nuevas, con la marca `name_secret_service` en `config.json`. Si `secret-tool` no está instalado, no hay bus de sesión D-Bus (headless / CI) o el llavero falla, se mantiene el respaldo en `config.json` con `chmod 0600`.

### Por qué macOS queda fuera
El primer intento (`d28e9f6`, 2026-12-02) leía los tipos `org.nspasteboard.ConcealedType` / `TransientType` / `AutoGeneratedType` con `NSPasteboard`. La prueba de humo de macOS en la CI empezó a morir de forma intermitente unos 3-4 s después de arrancar (`Trace/BPT trap: 5`). Datos reunidos:
- `73ec27f` leyó los tipos **fuera de proceso** (`osascript -l JavaScript`) y la app **siguió muriendo** en `main`.
- La bisección en ramas `ci/bisect-*` (8 arranques por commit, de `f6ff64e` a `73ec27f`) dio **0/8 caídas en todos los commits**, incluidos `d28e9f6` y `73ec27f`: no se reprodujo.
- Los tres commits anteriores en `main` (`46c4786`, `3cbe37a`, `a374033`) **nunca ejecutaron** la prueba de humo de macOS (el job de tests fallaba antes por el test del símbolo `⌥`), así que no está demostrado que la caída la introdujera la detección.
- Tras revertirlo (`ea43ed2`) la prueba de humo de macOS ha pasado en todas las ejecuciones.

Con una causa sin identificar y un fallo no reproducible, se decidió no volver a tocar el portapapeles en macOS. Para retomarlo haría falta reproducir antes la caída (por ejemplo, con muchos arranques bajo `lldb` en la CI de macOS) y añadir la detección detrás de una prueba de humo con varios arranques.

---

## Fase 9 ✅ — Migrar a estructura de paquetes *(Completada)*

**Complejidad:** Alta · **Riesgo:** Alto · **Estado:** Terminada (pendiente de validar en la CI de macOS y Linux)

### Propuesta original
```text
escriba/
├── escriba.py              # Punto de entrada mínimo
├── core/                   # constants, i18n, config, actions, history, ai_clients, updater, launcher_core, capture_engine
├── platform/               # facade, clipboard, apps, screen, win_hotkey, win_startup, macos, linux
├── ui/                     # common, menu, launcher, result, config, capture, editor, tray
├── tests/
└── docs/
```

### Estructura aplicada (*src layout* + paquete `escriba` organizado por pilares)
```text
escriba/
├── src/escriba/
│   ├── __main__.py          # Punto de entrada (PyInstaller y `python src/escriba`)
│   ├── app.py               # EscribaApp + main() (antes escriba.py)
│   ├── app_modules.py       # Ciclo de vida de los módulos (fase 7)
│   ├── core/                # constants, i18n, config, history, updater
│   ├── plataforma/          # __init__ (fachada), apps, clipboard, screen, hotkey, startup, macos, linux
│   ├── assistant/           # Pilar 1: actions, ai_clients, menu, result
│   ├── launcher/            # Pilar 2: core (lógica pura), window (Tk)
│   ├── capture/             # Pilar 3: engine (Pillow puro), overlay, editor
│   └── ui/                  # Compartido: common, windows (fachada), settings*, tray
├── assets/                  # escriba.ico, escriba_logo.png
├── tests/  tools/  docs/
```

### Por qué se apartó de la propuesta original
- **Un único paquete raíz `escriba` en `src/`** en lugar de `core/`, `ui/` y `platform/` en la raíz: `platform` choca con el módulo `platform` de la biblioteca estándar, y nombres genéricos como `core` o `ui` en el nivel superior de `sys.path` pueden chocar con otras dependencias. El *src layout* obliga además a que tests, `tools/` y PyInstaller importen el paquete igual que en producción.
- **Organizado por pilares (`assistant`, `launcher`, `capture`)** en lugar de por capas (`core` frente a `ui`): coincide con los módulos activables de la fase 7 (`TextAssistantModule`, `LauncherModule`, `CaptureModule`), de modo que cada pilar y su código viven juntos. La separación entre lógica pura y Tk que lograron las fases 2 y 4 se mantiene *dentro* de cada pilar (`launcher/core.py` frente a `launcher/window.py`, `capture/engine.py` frente a `overlay.py`/`editor.py`).
- **`plataforma/`** conserva el nombre de la fachada existente (sin choque con la stdlib) y la convierte en `__init__.py` del paquete, así `from escriba.plataforma import ...` sigue siendo la única puerta al SO.
- **Sin re-exportaciones de compatibilidad** con los nombres antiguos (excepción a la regla transversal 2): la migración se hizo de una sola vez actualizando todos los imports y los objetivos de `patch`/`monkeypatch` de `tests/`; dejar módulos sueltos en la raíz habría anulado la reorganización.

### Qué se hizo
- [x] Mover los 30 módulos con `git mv` (se conserva el historial) y reescribir todos los imports como absolutos (`from escriba.core.config import tr`).
- [x] Actualizar los objetivos de `patch`/`monkeypatch` en `tests/` (`"escriba.assistant.ai_clients.requests.post"`, etc.) y las resoluciones dinámicas (`sys.modules["escriba.plataforma"]`, `sys.modules.get("escriba.app")`).
- [x] `Escriba.spec`: script `src/escriba/__main__.py`, `pathex=[src]`, `hiddenimports` con nombres completos y recursos desde `assets/`.
- [x] `constants.py`: `BASE_DIR` (raíz del repo en desarrollo), `RESOURCE_DIR` (`assets/` en desarrollo, `_MEIPASS` en el EXE) y `MAIN_SCRIPT` para el inicio automático en desarrollo (Windows, macOS y Linux).
- [x] `pyproject.toml` (`pythonpath = ["src"]`), `tests/conftest.py`, `tools/capturas.py`, `.vscode/settings.json`, `AGENTS.md` y ambos README.
- [x] Verificado en Windows: `ruff check .`, `pytest` completo (incluido `tests/test_ui.py`) y `dist\Escriba.exe` compilado y arrancando.
- [x] Validar `Escriba.app` y el binario Linux en la CI (tests y builds en verde en Windows, macOS y Ubuntu).

### Resultado obtenido
- La raíz del repositorio pasa de 30 archivos `.py` sueltos a ninguno: todo el código vive en `src/escriba/` agrupado por responsabilidad.
- Se ejecuta en desarrollo con `python src/escriba`; los scripts `build_exe.bat`/`build_exe.ps1` y los workflows de GitHub no necesitaron cambios porque siguen usando `Escriba.spec`.

---

## Fase 10 — Dividir los archivos grandes que quedan

**Complejidad:** Media · **Riesgo:** Bajo-Medio · **Estado:** ✅ Completada (10.1 ✅, 10.2 ✅, 10.3 ✅, 10.4 ✅)

Tras la fase 9 siguen cuatro archivos con más de 900 líneas o clases de más de 750. Se abordan de menor a mayor riesgo, una subfase por PR, manteniendo las re-exportaciones del módulo original para no romper imports ni `patch`/`monkeypatch`:

| Archivo | Líneas | Problema principal |
| --- | ---: | --- |
| `launcher/core.py` | 1.163 | Lógica pura pero heterogénea: calculadora y conversores, parsers de IA/web/portapapeles, ranking y persistencia (`parse_launcher_utility_query`: 183 líneas). |
| `capture/editor.py` | 1.212 | `ImageEditorWindow` de 1.146 líneas (`_build_window`: 300; ratón y lienzo: ~230). |
| `launcher/window.py` | 990 | `LauncherWindow` de 925 líneas (`_execute_item`: 167, cadena de casos por tipo; `_run_inline_ai`: 99). |
| `ui/settings.py` | 904 | `ConfigWindow` de 794 líneas con las pestañas de IA y General dentro (`_save`: 116). |

No se dividen (tamaño justificado): `core/i18n.py` (casi todo es el diccionario `TRANSLATIONS`), `assistant/ai_clients.py`, `plataforma/apps.py`, `app_modules.py` y `capture/engine.py`.

### 10.1 ✅ — Separar `launcher/core.py` por dominio *(Completada)*
- [x] `launcher/calc.py` (575 líneas): calculadora, unidades, colores, zonas horarias, contraseñas y `parse_launcher_utility_query`.
- [x] `launcher/queries.py` (281 líneas): parsers de consultas de IA, web y portapapeles.
- [x] `launcher/search.py` (213 líneas): comandos del sistema, puntuación difusa y `filter_launcher_items`.
- [x] `launcher/storage.py` (144 líneas): caché de apps, carpetas favoritas y apps personalizadas.
- [x] `launcher/text.py` (10 líneas, no previsto inicialmente): `_truncate`, compartido por `queries`, `calc` y `storage`; así ningún submódulo depende de otro solo por ese helper y no hay ciclos de import.
- [x] `launcher/core.py` queda como fachada de 45 líneas que re-exporta todo (sin romper `assistant/menu.py`, `launcher/window.py` ni tests).
- [x] Añadir los módulos nuevos a `COMMON_IMPORTS` en `Escriba.spec` y actualizar `AGENTS.md`.

**Resultado:** las 1.026 líneas de código del original se repartieron sin cambios (verificado línea a línea); `ruff`, `pytest` (lógica + UI) y `dist\Escriba.exe` correctos. `calc.py` sigue siendo el más grande del lanzador: si crece, los conversores (unidades/colores/zonas horarias) pueden pasar a `launcher/converters.py`.

### 10.2 ✅ — Separar `capture/editor.py` *(Completada)*
- [x] `capture/editor_toolbar.py` (`EditorToolbarMixin`): `_build_window`, barra de herramientas, colores, grosor y fuente.
- [x] `capture/editor_canvas.py` (`EditorCanvasMixin`): eventos del ratón, zoom, conversión de coordenadas, `_refresh_canvas` y diálogo de texto.
- [x] `capture/editor.py`: `ImageEditorWindow(EditorToolbarMixin, EditorCanvasMixin)` con estado, ciclo de vida, deshacer/rehacer y archivo/portapapeles.
- [x] Extra: `_build_window` (300 líneas) dividido en `_build_top_bar`, `_build_prop_bar`, `_build_zoom_controls`, `_build_status_bar`, `_build_tool_panel`, `_build_canvas_area` y `_bind_shortcuts`; ahora tiene 22 líneas y conserva el orden de construcción y `pack`.
- [x] `tests/test_capture.py` revisa las claves `tr()` también en los dos archivos nuevos; `Escriba.spec` y `AGENTS.md` actualizados.

**Resultado:** `editor.py` pasa de 1.212 a 269 líneas (`editor_toolbar.py`: 599, `editor_canvas.py`: 431). Los 55 miembros de la clase original quedaron idénticos (verificado por AST) antes de dividir `_build_window`; `ruff`, `pytest` (lógica + UI), la captura `tools/capturas.py` del editor y `dist\Escriba.exe` correctos.

### 10.3 ✅ — Simplificar `launcher/window.py` *(Completada)*
- [x] `_execute_item` (167 líneas) pasa a 3 líneas que consultan la tabla `_ITEM_HANDLERS` (tipo → método) y delegan en 12 manejadores `_exec_*` con docstring (`_exec_ai_query`, `_exec_ai_clip`, `_exec_ai_action`, `_exec_clipboard_entry`, `_exec_util_json`, `_exec_folder`, `_exec_web`, `_exec_copy_value`, `_exec_system`, `_exec_app`…); el aviso «IA sin configurar», repetido 4 veces, queda en `_warn_not_configured()`.
- [x] `launcher/inline_ai.py`: `build_ai_request()` como función pura (antes método sin estado) y `LauncherInlineAIMixin` con `_run_inline_ai`, `_dismiss_inline`, `_set_inline_text` y `_expand_inline_to_window`.
- [x] `_run_inline_ai` ya no repite la comprobación de `is_ready()`: su único llamador (`_exec_ai_query`) la hace justo antes.
- [x] Test nuevo `test_launcher_execute_item_dispatch_table` (todos los tipos apuntan a un manejador existente, lo desconocido se lanza como app, `json` válido/ inválido y calculadora). Parches de `generate_text`/`threading.Thread` movidos a `escriba.launcher.inline_ai` en `tests/test_ui.py` y `tools/capturas.py`.
- [x] Corregido de paso un fallo previo de `tools/capturas.py`: el `generate_text` simulado devolvía 3 valores en lugar de 2, y la captura `lanzador-ia.png` mostraba «Error de IA: too many values to unpack».

**Resultado:** `window.py` pasa de 990 a 840 líneas (`inline_ai.py`: 196). Métodos movidos idénticos por AST salvo los dos cambios indicados; `ruff`, `pytest` (336 lógica + 50 UI), capturas y `dist\Escriba.exe` correctos. `docs/capturas/lanzador-ia.png` y `docs/capturas/en/launcher-ai.png` regeneradas desde el artefacto «capturas» de la CI, que ahora sale en ES y EN.

### 10.4 — Separar pestañas de `ui/settings.py`
- [x] `ui/settings_ai.py` → `AiTabMixin`: pestaña «IA» (proveedor principal y respaldo, Gemini y proveedor alternativo; en la UI actual son una sola pestaña) y la carga de modelos en segundo plano.
- [x] `ui/settings_general.py` → `GeneralTabMixin`: idioma, inicio automático y comprobación manual de actualizaciones.
- [x] `ui/settings_modules.py` → `ModuleTabsMixin` (no previsto en el plan): pestañas Asistente / Lanzador / Captura, `_sync_module_controls` y `resolve_hotkey_conflicts` (reexportado desde `ui.settings`). Sin él, `settings.py` habría seguido rondando las 600 líneas.
- [x] `_save` (116 líneas) pasa a ~20 que orquestan: `_validate_ai_settings`, `_save_pending_actions` (en `settings_actions.py`), `_apply_language`, `_save_ai_settings`, `_save_assistant_settings`, `_save_module_settings` (devuelve el aviso de conflictos) y `_save_general_settings` (devuelve `False` si falla el arranque automático). El helper `_saved_hotkey` sustituye las cuatro copias de «`None` → atajo predeterminado».
- [x] Parches de tests y `tools/capturas.py` movidos: `StartupManager` → `escriba.ui.settings_general`, `save_actions` → `escriba.ui.settings_actions`, `ConfigManager.*` → `escriba.core.config`.

**Resultado:** `settings.py` pasa de 904 a 319 líneas (`settings_ai.py`: 212, `settings_modules.py`: 349, `settings_general.py`: 122). Comparación diferencial de `_save` contra el original con Tk real (120 combinaciones de proveedor, claves, módulos, atajos en conflicto, idioma y errores de acciones/arranque): mismos efectos (`ConfigManager.set`, recargas, `StartupManager`, mensaje de estado). Lo único que cambia es el orden de algunos `ConfigManager.set`, y eso no se nota en el comportamiento. `ruff`, `pytest`, capturas y `dist\Escriba.exe` correctos.

---

## Orden recomendado de ejecución

Si quieres el mayor beneficio con el menor esfuerzo inmediato, ejecuta **Fases 1 → 2 → 3 → 4** primero. Con solo esas cuatro fases (todas de riesgo bajo y sin cambiar comportamiento observable), eliminas los dos mayores monolitos del repositorio (`ui_menu.py` y `ui_capture.py`) y dejas `constants.py` limpio.
