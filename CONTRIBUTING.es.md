# Cómo contribuir a Escriba

> 🇬🇧 [Read in English](CONTRIBUTING.md)

Gracias por ayudar a mejorar **Escriba**, la suite de productividad con IA para Windows, macOS y Linux que vive en la bandeja del sistema: asistente de texto, lanzador universal y editor de capturas. Esta guía explica cómo reportar problemas, preparar el proyecto y enviar cambios que pasen la revisión y la CI. La arquitectura completa está en [`AGENTS.md`](AGENTS.md).

---

## 💬 Errores e ideas

- **Errores:** abre un issue en <https://github.com/cgarciagl/escriba/issues> e incluye:
  - Versión de Escriba (aparece en la ventana Acerca de) y cómo la ejecutas (`Escriba.exe`, `Escriba.app`, binario de Linux o desde el código fuente).
  - Sistema operativo y, en Linux, si la sesión es X11 o Wayland.
  - Proveedor de IA (Gemini o uno compatible con OpenAI, como Ollama u OpenRouter) y modelo, si el problema tiene que ver con la IA.
  - Pasos para reproducirlo, qué esperabas y qué pasó.
  - Si la app se cierra de golpe, ejecútala con `ESCRIBA_FAULTHANDLER=1` y adjunta la pila que imprime.
- **Ideas:** abre un issue que describa el caso de uso y a qué pilar pertenece (asistente, lanzador o captura).

Nunca pegues claves de API, tu `config.json` ni contenido privado del portapapeles en un issue.

---

## 🛠️ Preparar el proyecto

Requisitos: **Python 3.11+** (la CI usa 3.12). En Linux también necesitas `python3-tk`, `xclip` y `xdotool`, y `xvfb` para correr las pruebas de interfaz sin pantalla.

```bash
git clone https://github.com/TU_USUARIO/escriba.git
cd escriba
pip install -r requirements-dev.txt   # dependencias de la app + pyinstaller, pytest y ruff
python src/escriba                    # ejecutar desde el código fuente
```

Para compilar el ejecutable, usa siempre el archivo spec:

```bash
pyinstaller Escriba.spec --clean --noconfirm
# Windows: dist\Escriba.exe · macOS: dist/Escriba.app · Linux: dist/Escriba
```

### Organización del código

Todo el código vive en el paquete `escriba`, dentro de `src/`:

| Subpaquete | Responsabilidad |
| :-- | :-- |
| `core/` | Núcleo sin interfaz: constantes, i18n, configuración, historial, actualizaciones. |
| `plataforma/` | Todo lo que depende del sistema operativo. |
| `assistant/` | Pilar 1: asistente de texto con IA. |
| `launcher/` | Pilar 2: lanzador universal. |
| `capture/` | Pilar 3: captura de pantalla y editor de anotaciones. |
| `ui/` | Interfaz compartida: estilos, ventana de Configuración, bandeja. |

---

## 📏 Reglas del proyecto

Salen de [`AGENTS.md`](AGENTS.md). A un pull request que no las cumpla se le pedirán cambios.

### Código

- Los imports internos son siempre absolutos (`from escriba.core.config import tr`). Los objetivos de `patch`/`monkeypatch` usan la ruta completa (`"escriba.assistant.ai_clients.requests.post"`).
- Los nombres de variables, comentarios y docstrings se escriben **en español**, como el resto del código.
- `ctypes.windll`, `winreg` y las APIs de PyObjC solo se usan dentro de `escriba/plataforma/` (y DPAPI en `escriba/core/config.py`). Todo lo demás pasa por `escriba.plataforma`.
- Si agregas un módulo de Python, ponlo en el subpaquete que corresponda y agrégalo a `hiddenimports` en `Escriba.spec` con su nombre completo (por ejemplo `escriba.core.nuevo`).
- No agregues dependencias sin comentarlo antes en un issue. Los paquetes que solo aplican a un sistema van en `requirements.txt` con marcadores.
- Los hilos secundarios actualizan la interfaz con `app.schedule()`, en el hilo principal de Tk.
- No subas `config.json`: se genera al ejecutar la app.

### Soporte bilingüe (español e inglés)

Toda funcionalidad o cambio visible debe funcionar en los dos idiomas:

- Todo texto de la interfaz, bandeja, menús o notificaciones pasa por `tr(...)` y se agrega tanto en `TRANSLATIONS["es"]` como en `TRANSLATIONS["en"]` (`escriba/core/i18n.py`), con las mismas claves y placeholders.
- Las acciones de IA predeterminadas se actualizan en `AI_ACTIONS` y en `AI_ACTIONS_EN` (`escriba/core/constants.py`).
- Toda llamada a `generate_text()` respeta `apply_language`, para que la IA responda en el idioma del usuario.
- La documentación de uso se actualiza en `README.md` (inglés) y en `README.es.md` (español).

### Interfaz

- La interfaz usa `ttkbootstrap` con los colores de la paleta `_FM_*` y los estilos `Escriba.*` de `escriba/ui/common.py`. El único `bootstyle` permitido es `warning`, para la acción principal y los indicadores de casillas.
- Fuentes: usa `UI_FONT`, `MONO_FONT` y `EMOJI_FONT`. Los tamaños en píxeles pasan por `scaled()` / `center_window()`.
- En cambios visuales, revisa las capturas de `python tools/capturas.py --lang es` y `--lang en` (o el artefacto `capturas` de la CI) para confirmar que ningún texto se recorte. Si cambió lo que muestran, actualiza `docs/capturas/` y los README.

---

## 🧪 Pruebas y lint

Córrelas antes de abrir un pull request:

```bash
ruff check .
python -m pytest -q -rf --ignore=tests/test_ui.py   # pruebas de lógica (cualquier sistema)
python -m pytest -q -rf tests/test_ui.py            # pruebas de interfaz, necesitan Tk real
# Linux sin pantalla: xvfb-run -a python -m pytest -q -rf tests/test_ui.py
```

- Las pruebas deben correr fuera de Windows: `tests/conftest.py` simula `winreg`, `ctypes.windll` y otras APIs del sistema.
- Agrega una prueba por cada corrección. El historial suele acompañar cada commit `fix(...)` con un commit `test(...)` que lo cubre.

### Qué revisa la CI

El workflow `Tests` (`.github/workflows/tests.yml`) corre en cada pull request:

- `ruff check .`, pruebas de lógica y pruebas de interfaz en Windows, macOS y Ubuntu 22.04.
- Compila `Escriba.exe`, `Escriba.app` (Apple Silicon e Intel) y el binario de Linux, y comprueba que cada uno arranca y sigue vivo.
- Capturas de la interfaz en español e inglés (artefacto `capturas`).

---

## 🔄 Flujo de un pull request

1. Haz un fork del repositorio y crea una rama desde `main`:
   ```bash
   git checkout -b fix/descripcion-corta   # o feature/descripcion-corta
   ```
2. Haz tu cambio con sus pruebas, en los dos idiomas si es visible.
3. Corre `ruff check .` y las pruebas.
4. Escribe los commits al estilo [Conventional Commits](https://www.conventionalcommits.org/es/) que usa el historial, con un ámbito:
   ```text
   fix(settings): desplazar las pestañas de Configuración con la rueda del ratón
   test(config): verify corrupt config backup permissions
   ```
5. Sube tu rama y abre un pull request hacia `main`. Explica qué cambia, en qué sistemas lo probaste, y enlaza el issue si existe (`Fixes #123`).

### Publicar versiones (mantenedores)

Un tag `v*` que coincida con `APP_VERSION` en `src/escriba/core/constants.py` compila los tres binarios y publica la release en GitHub. Las notas van en `docs/RELEASE_NOTES_X.Y.Z.md`, escritas **en inglés**. Revísalas con `node scripts/release-notes.mjs vX.Y.Z`.
