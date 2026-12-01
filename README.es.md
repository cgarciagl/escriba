<div align="center">

# ⚡ Escriba

**Asistente de texto con IA para Windows, macOS y Linux, integrado en tu flujo de escritura.**

[![Tests & Build](https://github.com/cgarciagl/escriba/actions/workflows/tests.yml/badge.svg)](https://github.com/cgarciagl/escriba/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/cgarciagl/escriba?color=f59e0b&label=Release)](https://github.com/cgarciagl/escriba/releases/latest)
![Plataformas](https://img.shields.io/badge/Plataformas-Windows%20%7C%20macOS%20%7C%20Linux-1e2436?labelColor=0f1320)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)

[Descargar última versión](https://github.com/cgarciagl/escriba/releases/latest) · [Capturas](#-capturas) · [Cómo usar](#%EF%B8%8F-cómo-usar) · [Configuración](#%EF%B8%8F-configuración-y-proveedores) · [Desarrollo](#%EF%B8%8F-desarrollo) · [English](README.md)

</div>

---

**Escriba** se ejecuta de forma silenciosa en la bandeja del sistema (o barra de menús en macOS) y se activa desde cualquier aplicación mediante un atajo global (`Win+Alt+E` en Windows, `⌃⌘E` en macOS, `Ctrl+Alt+E` en Linux, configurable), además de incluir un **lanzador rápido universal** (`Alt+Space`) para abrir programas instalados o portables, carpetas favoritas, historial de portapapeles, utilerías offline, comandos del sistema e IA al instante, y una herramienta de **captura de pantalla y editor de imágenes estilo Greenshot** (`ImprPant`).

Selecciona un texto para transformarlo con acciones predefinidas o instrucciones libres —o invócalo **sin selección** para redactar desde cero—, previsualiza la respuesta en *streaming*, compara los cambios línea a línea, refínala con ajustes iterativos y sustituye el texto original con un solo atajo.

Compatible de forma nativa con **Google Gemini** (`gemini-3.5-flash-lite`, `2.5-flash`, `2.5-pro`, etc.) y con cualquier servidor compatible con la API de **OpenAI** (**Ollama** en local, LM Studio, OpenAI, OpenRouter…), incluyendo respaldo automático entre proveedores.

---

## 📸 Capturas

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/menu.png" alt="Menú flotante con todas las acciones agrupadas por sección y sus atajos" width="360"><br>
      <sub><b>Paleta de comandos</b>: aparece junto al cursor, con scroll, buscador y atajos</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/menu-filtrado.png" alt="Menú filtrado al escribir trad: solo aparecen las acciones de traducción" width="360"><br>
      <sub><b>Filtrado instantáneo</b>: insensible a acentos y mayúsculas</sub><br><br>
      <img src="docs/capturas/menu-instruccion.png" alt="Menú usando el texto escrito como instrucción libre" width="360"><br>
      <sub><b>Instrucción libre</b>: cualquier texto se ejecuta como prompt</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top">
      <img src="docs/capturas/lanzador.png" alt="Lanzador rápido abierto con Alt+Space mostrando apps frecuentes, portables y comandos del sistema" width="380"><br>
      <sub><b>Lanzador rápido (<code>Alt+Space</code>)</b>: abre programas instalados o portables, calcula y ejecuta comandos del sistema</sub>
    </td>
    <td align="center" valign="top">
      <img src="docs/capturas/lanzador-ia.png" alt="Lanzador rápido generando un comando de PowerShell inline con Gemini" width="380"><br>
      <sub><b>IA inline en el lanzador</b>: <code>?</code> preguntas, <code>cmd</code> comandos de terminal, <code>tr</code> traducir, <code>clip</code> portapapeles, <code>/</code> acciones</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top">
      <img src="docs/capturas/resultado-streaming.png" alt="Ventana de resultado mientras el texto se genera, con botón Detener" width="400"><br>
      <sub><b>Streaming en vivo</b>: con botón para detener y conservar lo generado</sub>
    </td>
    <td align="center" valign="top">
      <img src="docs/capturas/resultado.png" alt="Ventana de resultado terminada con el botón Sustituir texto como acción principal" width="400"><br>
      <sub><b>Ventana de resultado</b>: sustituir, comparar cambios (diff), ajustar o copiar</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top">
      <img src="docs/capturas/menu-redaccion.png" alt="Menú en modo redacción, sin texto seleccionado, con acciones Redactar correo y Lista de tareas" width="360"><br>
      <sub><b>Modo redacción</b>: sin selección, genera contenido desde cero y lo pega en el cursor</sub>
    </td>
    <td align="center" valign="top">
      <img src="docs/capturas/resultado-cambios.png" alt="Vista Cambios con las líneas eliminadas en rojo y las añadidas en verde" width="400"><br>
      <sub><b>Vista Cambios</b>: diff línea a línea entre el original y el resultado</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top">
      <img src="docs/capturas/configuracion.png" alt="Ventana de configuración con mensaje de bienvenida en el primer arranque" width="360"><br>
      <sub><b>Primer arranque</b>: configuración guiada de Gemini</sub>
    </td>
    <td align="center" valign="top">
      <img src="docs/capturas/configuracion-alternativo.png" alt="Pestaña de proveedor alternativo compatible con OpenAI" width="360"><br>
      <sub><b>Proveedor alternativo</b>: Ollama, OpenAI, OpenRouter, LM Studio…</sub><br><br>
      <img src="docs/capturas/error.png" alt="Aviso de error con botón Abrir configuración" width="360"><br>
      <sub><b>Errores accionables</b>: botón directo para configurar o reintentar</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top">
      <img src="docs/capturas/configuracion-acciones.png" alt="Editor visual de acciones con lista, campos de etiqueta, atajo, modo, apps y prompt" width="360"><br>
      <sub><b>Editor de acciones</b>: crea, reordena, importa y exporta acciones con modo, apps, temperatura y modelo</sub>
    </td>
    <td align="center" valign="top">
      <img src="docs/capturas/configuracion-general.png" alt="Pestaña General con idioma, atajos, lanzador y portables, streaming, pegado enriquecido, historial y actualizaciones" width="360"><br>
      <sub><b>Ajustes generales</b>: idioma, atajos, lanzador y portables, pegado enriquecido, historial persistente y actualizaciones</sub>
    </td>
  </tr>
</table>

---

## 🎯 Características principales

### Flujo de escritura
* ⌨️ **Atajo global configurable**: `Win+Alt+E` (Windows), `⌃⌘E` (macOS) o `Ctrl+Alt+E` (Linux), más un segundo atajo opcional para **repetir la última acción** sin abrir el menú.
* ✍️ **Con selección o desde cero**: si seleccionas texto, Escriba lo transforma; si no, entra en **modo redacción** para escribir correos, listas de tareas o lo que le pidas, y lo pega donde está el cursor.
* 🧩 **Se adapta a la app activa**: puedes tener acciones que solo aparecen (y suben al principio) en ciertas aplicaciones, como Outlook o VS Code.
* ★ **Tus acciones favoritas primero**: las más usadas suben arriba, recuerda tus últimas instrucciones libres y puedes guardarlas como acción con **★ Guardar** (`Ctrl+S`/`⌘S`).
* 🔎 **Búsqueda instantánea e instrucción libre**: filtra sin importar acentos ni mayúsculas, o escribe cualquier instrucción (`Shift+Enter` para varias líneas).
* ⚡ **Sustitución automática**: las acciones que lo tengan activado pegan el resultado directamente, sin ventana intermedia.

### Lanzador rápido (`Alt+Space`)
* 🚀 **Abre cualquier programa instalado**: escanea Menú Inicio, `App Paths` del Registro y apps UWP/Microsoft Store en Windows (además de `.app` en macOS y `.desktop` en Linux) con búsqueda difusa, acrónimos (`vsc` → *Visual Studio Code*) y orden por frecuencia de uso. Pulsa **`Ctrl+Shift+Enter`** en Windows para **Ejecutar como Administrador** (UAC).
* 💾 **Índice rápido en disco**: guarda el índice en `launcher_cache.json` por 24 h para arrancar al instante, con el comando **Recargar aplicaciones** (`recargar` / `refresh`) cuando instales algo nuevo.
* ◆ **Programas portables y personalizados**: agrega cualquier `.exe`, `.bat`, `.cmd` o `.lnk` desde **Configuración → General → Portables…** con argumentos opcionales y directorio de trabajo (`cwd`) automático.
* 📁 **Carpetas favoritas**: agrega carpetas frecuentes desde **Configuración → General → Carpetas…** y ábrelas desde el lanzador con **`Enter`** (acción por defecto: Explorador, Terminal, VS Code, Zed o programa personalizado), **`Shift+Enter`** (Terminal) o **`Ctrl+Shift+Enter`** (editor configurado).
* 📋 **Historial de portapapeles buscable**: escribe `cb` (o `cb <filtro>`) para buscar tus últimos textos copiados — pulsa `Enter` para copiarlo de nuevo o `Shift+Enter` para pasarlo directo al menú de IA.
* 🌐 **Búsquedas web y URLs directas**: busca al instante con `g <texto>` (Google), `yt <texto>` (YouTube), `gh <texto>` (GitHub), `w <texto>` (Wikipedia) o escribe cualquier URL (`github.com`, `localhost:3000`) para abrirla en el navegador.
* 🧮 **Calculadora y porcentajes integrados**: evalúa operaciones como `200 + 15%`, `500 - 20%`, `15% de 200`, `(45 + 15) / 3`, `2^10` o `sqrt(144)` y pulsa `Enter` para copiar el resultado directo al portapapeles.
* ✦ **Utilerías rápidas 100 % offline**: conversor de unidades (`10 km a mi`, `75 kg a lb`, `30 c a f`, `2048 mb a gb`), conversor de colores (`#ff5c16` ↔ `rgb(255, 92, 22)` ↔ HSL con muestra visual), `uuid`, `pass` / `pass 20`, `b64` / `b64d`, `sha256` / `md5`, `url` / `urld`, `json` / `json min` (formatea/minifica el JSON del portapapeles), `ts` / `ts 1700000000` y `hora <ciudad>` (`hora tokio`, `hora madrid`).
* ⏻ **Comandos del sistema (bilingües)**: ejecuta **Apagar equipo** (`apagar` / `shutdown`), **Reiniciar equipo** (`reiniciar` / `restart` / `reboot`), **Suspender** (`suspender` / `sleep`), **Bloquear pantalla** (`bloquear` / `lock`) o **Cerrar sesión** (`cerrar sesión` / `sign out`), con confirmación integrada (`Enter` confirmar, `Esc` cancelar) en acciones críticas.
* ⚡ **Comandos de IA integrados**:
  * `? <pregunta>` / `ai <pregunta>` (o cualquier consulta sin coincidencias): responde en **streaming inline** dentro del mismo lanzador (`Enter` copia, `Tab` abre en la ventana de resultados, `Shift+Enter` abre directo en ventana completa).
  * `cmd <tarea>` / `> <tarea>`: genera el comando exacto para tu terminal (PowerShell/CMD/Git en Windows, zsh en macOS, bash en Linux) listo para copiar.
  * `tr [idioma] <texto>`: traducción rápida al vuelo (`tr hola mundo`, `tr fr buenos días`).
  * `clip <instrucción>`: procesa con IA el texto que ya tienes en el portapapeles.
  * `/<filtro>`: ejecuta tus acciones de redacción de `actions.json` directamente.

<details>
<summary><b>Referencia completa de comandos y atajos del Lanzador</b></summary>

| Categoría | Comando / Sintaxis | Descripción |
| :--- | :--- | :--- |
| **Apps y Portables** | `<nombre>` | Abre apps instaladas o portables (`Enter` abrir, `Ctrl+Shift+Enter` Ejecutar como Admin en Windows) |
| **Carpetas favoritas** | `<carpeta>` / `carpeta` / `dir` | Abre carpetas favoritas (`Enter` app por defecto, `Shift+Enter` Terminal, `Ctrl+Shift+Enter` VS Code / Zed / otro) |
| **Portapapeles** | `cb` / `cb <filtro>` | Historial de los últimos 30 textos copiados (`Enter` copiar, `Shift+Enter` enviar al menú de IA) |
| **Pregunta IA** | `? <pregunta>` · `ai <pregunta>` | Respuesta en streaming inline (`Enter` copiar, `Tab` / `Shift+Enter` ventana completa) |
| **Comando Terminal** | `cmd <tarea>` · `> <tarea>` | Genera el comando exacto de terminal listo para copiar |
| **Traducción IA** | `tr <texto>` · `tr en\|es\|fr\|de\|pt\|it <texto>` | Traducción instantánea (ES ↔ EN por defecto o idioma indicado) |
| **Portapapeles IA** | `clip <instrucción>` | Ejecuta una instrucción de IA sobre el texto actual del portapapeles |
| **Acciones IA** | `/<acción>` | Ejecuta acciones de redacción definidas en `actions.json` |
| **Calculadora y %** | `200 + 15%` · `500 - 20%` · `15% de 200` · `sqrt(144)` · `2^10` | Aritmética, porcentajes directos, funciones (`abs`, `round`, `sqrt`, `sin`, `cos`, `tan`, `log`, `log10`, `pow`, `floor`, `ceil`, `pi`, `e`) y módulo (`10 % 3`) |
| **Unidades** | `10 km a mi` · `75 kg a lb` · `30 c a f` · `2048 mb a gb` | Longitud, masa, temperatura, datos digitales, velocidad y tiempo (`a` / `en` / `to` / `in`) |
| **Colores** | `#ff5c16` · `#f50` · `rgb(255, 92, 22)` | Conversión HEX ↔ RGB ↔ HSL con muestra visual del color |
| **Utilerías Dev** | `uuid` · `pass [8-64]` · `b64 <txt>` · `b64d <txt>` · `sha256 <txt>` · `md5 <txt>` · `url <txt>` · `urld <txt>` | Generadores, codificadores y hashes 100 % offline |
| **Formatear JSON** | `json` · `json min` | Formatea (indentado) o minifica el JSON del portapapeles y lo copia |
| **Hora y Zonas** | `ts` · `ts 1700000000` · `hora <ciudad>` | Timestamp Unix ↔ fecha y reloj mundial (`hora tokio`, `hora madrid`, `hora ny`, …) |
| **Web y URLs** | `g <q>` · `yt <q>` · `gh <q>` · `w <q>` · `github.com` · `localhost:3000` | Buscar en Google, YouTube, GitHub, Wikipedia o abrir URLs directamente |
| **Sistema** | `apagar` · `reiniciar` · `suspender` · `bloquear` · `cerrar sesión` · `recargar` | Comandos de energía/sesión (con confirmación en acciones críticas) y reindexado de apps |

</details>

### Captura de pantalla y Editor de imágenes (`ImprPant`)
* 📷 **Captura de región multi-monitor**: pulsa **`ImprPant`** (`Ctrl+Shift+4` en macOS, configurable en *Configuración → General*) para congelar la pantalla, arrastrar y seleccionar cualquier región con dimensiones en vivo (`W × H px`, `Shift` para proporción 1:1, `Enter` pantalla completa, `Esc` cancelar) y copiarla al instante al portapapeles (`CF_DIB` + `PNG`).
* ⚡ **Barra rápida post-captura**: ofrece al momento **Editar** (`E`/`Enter`) y **Guardar…** (`S`) junto a tu selección; desde *Configuración → General → Al capturar región* también puedes elegir solo copiar (con aviso y botón *Editar*) o abrir siempre el editor.
* 🎨 **Editor vectorial de anotaciones**: ábrelo desde la barra rápida o el menú de la bandeja (*Editor de imágenes*), carga cualquier imagen del portapapeles (`Ctrl+V`), abre un archivo (`Ctrl+O`) o realiza una nueva captura desde el propio editor.
* ✏️ **Herramientas de anotación**: **Mover/Seleccionar** (`V`), **Flecha** (`A`), **Recuadro** (`R`), **Elipse** (`E`), **Línea** (`L`), **Resaltador** (`H`), **Texto / Etiqueta** (`T`, con fondo sólido de contraste automático), **Pasos numerados** (`N`: `①`, `②`, `③`…), **Difuminar / Pixelar** (`B` para ocultar datos sensibles), **Lápiz libre** (`P`) y **Recortar** (`C`).
* 🛠️ **Controles completos**: paleta de colores + selector personalizado, grosor de trazo, tamaño de fuente, zoom (`Ctrl+rueda`, Ajustar, `100%`), **Deshacer/Rehacer** (`Ctrl+Z`/`Ctrl+Y`), **Copiar** (`Ctrl+C`) y **Guardar** (`Ctrl+S` en PNG, JPEG, WebP o BMP).

### Ventana de resultados
* 📡 **Respuesta en tiempo real**, con botón **Detener** que conserva lo generado hasta ese momento.
* 🔍 **Tres vistas**: **Resultado** (editable), **Original** y **Cambios** (diferencias línea a línea), con contador de palabras y tiempo de generación.
* ✨ **Ajuste iterativo**: pide cambios sobre el resultado ("más breve", "más formal"…) y vuelve a versiones anteriores con `◀`/`▶`.
* 🔗 **Encadenar acciones**: pasa el resultado a otra acción (por ejemplo, *Resumir → Traducir al inglés*).
* 📋 **Pegado con formato (opcional)**: conserva negritas, listas y encabezados al pegar en correos o documentos.
* 🕘 **Historial**: tus últimas 10 respuestas, accesibles desde el ícono de la bandeja (y, si quieres, guardadas entre sesiones).

### IA y privacidad
* 🤖 **Google Gemini** con la lista de modelos disponibles en tu cuenta.
* 🔀 **Cualquier proveedor compatible con OpenAI**: **Ollama** (local, sin clave), **LM Studio**, **OpenAI**, **OpenRouter**…, como principal o como **respaldo automático** si el otro falla.
* 🔄 **Reintentos automáticos** cuando el servicio está saturado.
* 🔒 **Claves protegidas**: cifradas con tu cuenta de Windows, guardadas en el Llavero en macOS y en un archivo privado en Linux. Escriba también respeta lo que tengas en el portapapeles.
* 🧩 **Editor de acciones**: crea, ordena, importa y exporta tus propias acciones desde *Configuración → Acciones*.

---

## 📦 Descarga e Instalación

### Opción 1: Ejecutable listo para usar (recomendado)

Descarga la última versión desde [GitHub Releases](https://github.com/cgarciagl/escriba/releases/latest):

* **Windows:** `Escriba.exe` (ejecutable autónomo sin consola ni instalación previa de Python).
* **macOS:** `Escriba-macos.zip` (contiene `Escriba.app` para barra de menús).
* **Linux (X11):** `Escriba-linux.tar.gz` (extrae con `tar -xzf Escriba-linux.tar.gz && ./Escriba`; requiere `xclip` y `xdotool`).

### Opción 2: Desde código fuente

```bash
git clone https://github.com/cgarciagl/escriba.git
cd escriba
pip install -r requirements.txt
python escriba.py
```

En el primer arranque, Escriba crea su carpeta de configuración, muestra el banner de bienvenida y abre **Configuración** si aún no hay ningún proveedor listo.

---

## ⌨️ Cómo usar

1. **Selecciona texto** en cualquier aplicación (o sitúa el cursor donde quieras redactar desde cero).
2. **Pulsa** `Win+Alt+E` (Windows), `⌃⌘E` (macOS) o `Ctrl+Alt+E` (Linux).
3. **Elige una acción** escribiendo para filtrar, moviéndote con `↑`/`↓` o usando su atajo directo:

| Sección | Acción | Atajo | Descripción |
| --- | --- | --- | --- |
| **Texto y Contenido** | ✎ Reescribir | `Ctrl+R` | Mejora claridad y fluidez conservando el sentido |
| | ◉ Explicar | `Ctrl+E` | Explicación detallada, clara y estructurada |
| | ⇲ Extender | `Ctrl+L` | Amplía el texto con coherencia sin inventar datos |
| | ≡ Resumir | `Ctrl+B` | Resumen ejecutivo con puntos clave |
| | ✉ Mejorar Correo | `Ctrl+M` | Optimiza tono profesional, cortesía y claridad |
| **Redacción** *(sin selección)* | ✉ Redactar correo | `Ctrl+3` | Redacta un correo completo desde una idea breve |
| | ☑ Lista de tareas | `Ctrl+4` | Crea una lista de pasos claros desde un objetivo |
| **Idiomas** | ◐ Traducir al español | `Ctrl+1` | Traducción fiel al español sin comentarios |
| | ◑ Traducir al inglés | `Ctrl+2` | Traducción fiel al inglés sin comentarios |
| **Para Desarrolladores** | ▤ Fix SQL | `Ctrl+D` | Formatea consultas SQL con estructura compacta |
| | ✦ Refactorizar Código | `Ctrl+K` | Aplica Clean Code sin alterar la lógica |
| | ⊙ Explicar Código | `Ctrl+P` | Análisis paso a paso del código |

> En macOS, los atajos del menú usan `⌘` en lugar de `Ctrl`. Los atajos evitan `Ctrl+X/S/F/C/V/Z/A` por su significado habitual en el sistema.

4. **Interactúa con el resultado:**

| Acción | Atajo (Win·Linux / Mac) | Descripción |
| --- | --- | --- |
| **⬅️ Sustituir texto** | `Ctrl+Enter` / `⌘↩` | Pega el resultado en la ventana de origen y restaura el portapapeles |
| **📋 Copiar** | `Ctrl+Shift+C` / `⌘⇧C` | Copia el texto preservando indentación (o en HTML si `rich_paste` está activo) |
| **🔄 Regenerar** | `Ctrl+R` / `⌘R` | Vuelve a generar con el mismo prompt |
| **🔗 Encadenar** | Botón **Encadenar** | Pasa el resultado actual a otra acción |
| **Alternar vista** | `Ctrl+O` / `⌘O` | Alterna entre *Resultado*, *Original* y *Cambios (diff)* |
| **✨ Ajustar** | `Enter` en la barra inferior | Envía una instrucción de refinamiento sobre el resultado actual |
| **Cerrar** | `Esc` | Cierra la ventana (y cancela si estaba en *streaming*) |

---

## ⚙️ Configuración y Proveedores

Abre **Configuración** desde el ícono de la bandeja (clic izquierdo, o clic derecho → **Configuración**).

### Google Gemini
1. Obtén una API Key gratuita en [Google AI Studio](https://aistudio.google.com/apikey).
2. Pégala en la pestaña **Gemini** (puedes verificarla con el botón `👁`).
3. Usa **🔄 Actualizar** para consultar los modelos disponibles en tu cuenta.

### Proveedor alternativo (compatible con OpenAI)
Configura cualquier servidor con `/chat/completions`:

| Proveedor | URL base | API Key |
| --- | --- | --- |
| **Ollama (local)** | `http://localhost:11434/v1` | Opcional |
| **LM Studio** | `http://localhost:1234/v1` | Opcional |
| **OpenAI** | `https://api.openai.com/v1` | Sí |
| **OpenRouter** | `https://openrouter.ai/api/v1` | Sí |

Activa **"Si el proveedor principal falla, usar el otro"** para habilitar el *fallback* automático (solo se activa si el primero falla antes de emitir texto).

### Acciones personalizadas
En la pestaña **Acciones** puedes crear, editar, reordenar, importar y exportar acciones. Para cada una eliges su prompt, sección, atajo, si funciona con selección, sin ella o en ambos casos, en qué aplicaciones aparece y si debe sustituir el texto automáticamente.

Los prompts admiten variables que se rellenan al ejecutarlos: `{app}` (aplicación activa), `{clipboard}`, `{lang}`, `{date}`, `{time}`, `{datetime}` y `{input:Etiqueta}` (te pide un valor antes de ejecutar). Si prefieres editar el archivo a mano, usa **Abrir actions.json** en la pestaña **General**.

---

## 🍎 macOS y 🐧 Linux (experimental)

Escriba funciona en **macOS 11+** (Apple Silicon e Intel) y **Linux (X11)**.

* **macOS:** la primera vez pedirá permisos en **Ajustes del Sistema → Privacidad y seguridad** (**Accesibilidad** y **Monitorización de entrada**).
* **Linux:** necesita una sesión **X11** para el atajo global y el cambio de ventanas (en **Wayland** muestra un aviso y funciona de forma limitada) y los paquetes `xclip` y `xdotool` (en Debian/Ubuntu: `sudo apt install xclip xdotool python3-tk`).

---

## 🛠️ Desarrollo

¿Quieres compilar, ejecutar las pruebas o contribuir? La arquitectura, los comandos de prueba y compilación, el proceso de publicación y las convenciones del proyecto están en [`AGENTS.md`](AGENTS.md).

---

## 📄 Créditos

Creado por **Carlos García Trujillo**.

Proyecto independiente multiplataforma (Windows, macOS y Linux) desarrollado con Python, [`ttkbootstrap`](https://ttkbootstrap.readthedocs.io/), [`pystray`](https://pystray.readthedocs.io/), [`Pillow`](https://python-pillow.org/) y las APIs de Google Gemini / OpenAI-compatible.
