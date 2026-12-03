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
| 8 | Portapapeles por eventos/seguro y secretos en Linux | Alta | Alto | Alto (seguridad + SO) |
| 9 | Reorganizar en paquetes (`core/`, `ui/`, `platform/`) | Alta | Alto | Alto (largo plazo) |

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

## Fase 8 — Portapapeles seguro/por eventos y secretos en Linux

**Complejidad:** Alta · **Riesgo:** Alto (específico por SO)

### Qué hacer
1. **Historial de portapapeles más seguro y eficiente**:
   - En **Windows**: evaluar `AddClipboardFormatListener` (mensajes `WM_CLIPBOARDUPDATE`) para eliminar el polling cada 1,5 s y respetar formatos estándar de gestores de contraseñas (`ExcludeClipboardContentFromMonitorProcessing`, `CanIncludeInClipboardHistory`).
   - En **macOS**: si se vuelve a implementar detección de contenido sensible (`org.nspasteboard.ConcealedType` / `TransientType`), hacerlo con pruebas explícitas en CI de macOS y sin inicializar `NSPasteboard` en hilos secundarios ni antes de Tk/AppKit.
   - En **Linux**: ofrecer opción clara de desactivar el historial de portapapeles desde Configuración.
2. **Secretos en Linux**:
   - Evaluar soporte opcional de Secret Service / `libsecret` (sin romper el fallback actual a `config.json` con `chmod 0600` en entornos headless/CI).

---

## Fase 9 (Opcional) — Migrar a estructura de paquetes

**Complejidad:** Alta · **Riesgo:** Alto

Solo recomendable una vez completadas las fases 1–6, cuando los límites entre módulos ya estén validados en producción:

```text
escriba/
├── escriba.py              # Punto de entrada mínimo
├── core/                   # constants, i18n, config, actions, history, ai_clients, updater, launcher_core, capture_engine
├── platform/               # facade, clipboard, apps, screen, win_hotkey, win_startup, macos, linux
├── ui/                     # common, menu, launcher, result, config, capture, editor, tray
├── tests/
└── docs/
```

### Consideraciones
- Exige actualizar todos los imports, `Escriba.spec` (`hiddenimports` / `collect_submodules`), `tools/capturas.py` y `AGENTS.md`.
- Conviene hacerlo en una rama dedicada con pruebas completas en los 3 sistemas operativos de la CI.

---

## Orden recomendado de ejecución

Si quieres el mayor beneficio con el menor esfuerzo inmediato, ejecuta **Fases 1 → 2 → 3 → 4** primero. Con solo esas cuatro fases (todas de riesgo bajo y sin cambiar comportamiento observable), eliminas los dos mayores monolitos del repositorio (`ui_menu.py` y `ui_capture.py`) y dejas `constants.py` limpio.
