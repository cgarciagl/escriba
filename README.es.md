<div align="center">

# ⚡ Escriba

**Suite de productividad con IA para Windows, macOS y Linux: texto con IA, lanzador universal y capturas de pantalla en un solo lugar.**

[![Tests & Build](https://github.com/cgarciagl/escriba/actions/workflows/tests.yml/badge.svg)](https://github.com/cgarciagl/escriba/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/cgarciagl/escriba?color=f59e0b&label=Release)](https://github.com/cgarciagl/escriba/releases/latest)
![Plataformas](https://img.shields.io/badge/Plataformas-Windows%20%7C%20macOS%20%7C%20Linux-1e2436?labelColor=0f1320)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)

[Descargar última versión](https://github.com/cgarciagl/escriba/releases/latest) · [Capturas](#-capturas) · [Cómo usar](#%EF%B8%8F-cómo-usar) · [Configuración](#%EF%B8%8F-configuración-y-proveedores) · [Desarrollo](#%EF%B8%8F-desarrollo) · [English](README.md)

</div>

---

## ✨ ¿Qué es Escriba?

**Escriba es una suite de productividad con IA que vive en tu bandeja del sistema.** Combina tres herramientas cotidianas en una sola aplicación ligera y multiplataforma: transformación de texto con IA en el sitio, un lanzador universal con utilidades integradas y un capturador de pantalla con editor de anotaciones.

Se ejecuta en silencio en la bandeja del sistema (barra de menús en macOS) y funciona sobre cualquier aplicación — correo, navegador, IDE, chats, suite ofimática — sin plugins ni integraciones por aplicación.

| 🖊️ **Transformar** | 🚀 **Lanzar** | 📸 **Capturar** |
| :--- | :--- | :--- |
| Reescribe, traduce, resume, formatea SQL, refactoriza código o ejecuta tus propios prompts sobre el texto seleccionado, o redacta desde cero sin selección. | Un lanzador universal (`Alt+Space`): apps, carpetas, historial de portapapeles, calculadora, conversores, comandos del sistema y respuestas de IA al instante. | Captura de pantalla y editor de anotaciones estilo Greenshot (`Alt+ImprPant`): flechas, pasos, desenfoque, recorte, copiar o guardar. |

### ¿Por qué Escriba?

* **Funciona en cualquier lugar, en el sitio**: atajo global y *sustitución* automática en la app de origen.
* **Tus modelos, tus reglas**: Google Gemini o cualquier servidor compatible con OpenAI (**Ollama**, LM Studio, OpenAI, OpenRouter…) con respaldo automático; puedes usarlo 100 % local.
* **Totalmente personalizable**: acciones propias ilimitadas con variables (`{app}`, `{clipboard}`, `{input:…}`), acciones por aplicación, modelo y temperatura por acción.
* **Privado por diseño**: las API Keys se cifran (DPAPI en Windows, Llavero en macOS, llavero de la sesión en Linux); nada se envía salvo al proveedor que *tú* configures.
* **Multiplataforma y bilingüe**: Windows, macOS y Linux; interfaz y respuestas de IA en español e inglés.

### Cómo funciona

```text
 Selecciona texto ──▶ Win+Alt+E ──▶ Elige una acción ──▶ Vista previa en streaming ──▶ Sustituye en el sitio
 (cualquier app)      Ctrl+Alt+E    o escribe un prompt    diff · ajustar · encadenar    (Ctrl+Enter)
```

---

## 📸 Capturas

### ✍️ Transforma texto con IA

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/menu.png" alt="Paleta de comandos con acciones agrupadas por sección y atajos" width="360"><br>
      <sub><b>Paleta de comandos</b>: se abre junto al cursor con secciones, búsqueda y atajos</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/menu-redaccion.png" alt="Menú en modo redacción sin selección" width="360"><br>
      <sub><b>Modo redacción</b>: ¿sin selección? Redacta desde cero en tu cursor</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/menu-filtrado.png" alt="Menú filtrado al escribir trad" width="360"><br>
      <sub><b>Filtrado instantáneo</b>: sin importar acentos ni mayúsculas</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/menu-instruccion.png" alt="Menú usando el texto escrito como instrucción libre" width="360"><br>
      <sub><b>Instrucción libre</b>: cualquier texto se ejecuta como prompt</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/resultado-streaming.png" alt="Ventana de resultado generando texto con botón Detener" width="400"><br>
      <sub><b>Streaming en vivo</b>: detén cuando quieras y conserva lo generado</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/resultado.png" alt="Ventana de resultado terminada con Sustituir texto como acción principal" width="400"><br>
      <sub><b>Ventana de resultado</b>: sustituir, copiar, ajustar, regenerar o encadenar</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/resultado-cambios.png" alt="Vista Cambios con palabras quitadas tachadas en rojo y añadidas en verde" width="400"><br>
      <sub><b>Vista de cambios</b>: palabras quitadas y añadidas, marcadas en su sitio</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/error.png" alt="Aviso de error con botón Abrir configuración" width="360"><br>
      <sub><b>Errores accionables</b>: abre la configuración o reintenta</sub>
    </td>
  </tr>
</table>

### 🚀 Lanzador rápido (`Alt+Space`)

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador.png" alt="Lanzador con apps frecuentes, portables y comandos del sistema" width="380"><br>
      <sub><b>Apps, portables y comandos del sistema</b> con búsqueda difusa y ranking por uso</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-ia.png" alt="Lanzador generando un comando de terminal con IA" width="380"><br>
      <sub><b>IA integrada</b>: <code>?</code> respuestas, <code>cmd</code> comandos, <code>tr</code> traducir, <code>clip</code> portapapeles</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-calculadora.png" alt="Calculadora del lanzador evaluando 200 + 15%" width="380"><br>
      <sub><b>Calculadora</b> con porcentajes y funciones</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-conversor.png" alt="Conversor de unidades 10 km to mi" width="380"><br>
      <sub><b>Conversor de unidades</b>: <code>10 km to mi</code>, <code>75 kg to lb</code>…</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-color.png" alt="Conversor de color con muestra" width="380"><br>
      <sub><b>Conversor de color</b>: HEX ↔ RGB ↔ HSL con muestra en vivo</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-utilidades.png" alt="Lanzador generando un UUID" width="380"><br>
      <sub><b>Utilerías offline</b>: <code>uuid</code>, <code>pass</code>, <code>b64</code>, <code>sha256</code>, <code>json</code>…</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-portapapeles.png" alt="Historial de portapapeles del lanzador" width="380"><br>
      <sub><b>Historial de portapapeles</b>: <code>cb</code> para explorar, copiar o enviar a la IA</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-carpetas.png" alt="Carpetas favoritas del lanzador" width="380"><br>
      <sub><b>Carpetas favoritas</b>: abre en Explorador, terminal o tu editor</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-snippets.png" alt="Snippets en el lanzador" width="380"><br>
      <sub><b>Snippets</b>: <code>;nombre</code> pega tu plantilla donde estabas</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-historial.png" alt="Historial de respuestas de IA" width="380"><br>
      <sub><b>Historial de IA</b>: <code>hist</code> busca y reabre respuestas anteriores</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/lanzador-diccionario.png" alt="Diccionario con IA" width="380"><br>
      <sub><b>Diccionario</b>: <code>def</code> y <code>syn</code> en línea</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/snippets.png" alt="Gestor de snippets" width="380"><br>
      <sub><b>Gestor de snippets</b> con variables <code>{date}</code>, <code>{clipboard}</code>, <code>{input:…}</code></sub>
    </td>
  </tr>
</table>

### 📸 Captura de pantalla y editor de imágenes (`Alt+ImprPant`)

<div align="center">
  <img src="docs/capturas/editor-imagen.png" alt="Editor de imágenes con herramientas de anotación: flechas, rectángulos, pasos y texto" width="720"><br>
  <sub><b>Editor de anotaciones</b>: flechas, formas, resaltado, texto, pasos numerados, desenfoque, lápiz y recorte; luego copia o guarda</sub>
  <br><br>
  <img src="docs/capturas/captura-barra.png" alt="Barra rápida tras capturar" width="420"><br>
  <sub><b>Barra rápida</b>: cada captura ya está en tu portapapeles; edita, guarda, extrae el texto, pregunta a la IA o fíjala con un clic</sub>
  <br><br>
  <img src="docs/capturas/captura-fijada.png" alt="Captura fijada en pantalla" width="360">&nbsp;&nbsp;
  <img src="docs/capturas/dictado.png" alt="Indicador de dictado por voz" width="300"><br>
  <sub><b>Captura fijada</b> siempre visible y <b>dictado por voz</b> (atajos opcionales en Configuración)</sub>
</div>

### ⚙️ Configuración

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/configuracion.png" alt="Pestaña de proveedores de IA" width="360"><br>
      <sub><b>IA</b>: Google Gemini, proveedor compatible con OpenAI y respaldo automático</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/configuracion-alternativo.png" alt="Pestaña del módulo Lanzador" width="360"><br>
      <sub><b>Lanzador</b>: activar/desactivar módulo, atajo, portables, carpetas y portapapeles</sub>
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/configuracion-acciones.png" alt="Editor visual de acciones" width="360"><br>
      <sub><b>Editor de acciones</b>: crea, ordena y prueba acciones antes de guardar</sub>
    </td>
    <td align="center" valign="top" width="50%">
      <img src="docs/capturas/configuracion-general.png" alt="Pestaña General" width="360"><br>
      <sub><b>General</b>: idioma, inicio automático y actualizaciones</sub>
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
* 🔠 **Transformaciones instantáneas sin IA**: con texto seleccionado, escribe en el menú `mayus`, `snake`, `camel`, `slug`, `ordenar`, `duplicadas`, `unir líneas`, `contar`… (o `sin ia` para verlas todas). Se aplican al momento, sin conexión y sin gastar API.
* 🎤 **Dictado por voz**: escribe `dictar` en el lanzador (o usa *🎤 Dictar* en la bandeja), habla y pulsa `Enter`: la IA transcribe, limpia muletillas y puntuación y pega el texto donde estabas. Puedes asignarle un atajo global en *Configuración → Asistente* (al pulsarlo otra vez se detiene y transcribe). En Windows usa el micrófono del sistema; en Linux necesita `arecord`, `pw-record` o `parecord`, y en macOS `ffmpeg`.

### Lanzador rápido (`Alt+Space`)
* 🚀 **Abre cualquier programa instalado**: escanea Menú Inicio, `App Paths` del Registro y apps UWP/Microsoft Store en Windows (además de `.app` en macOS y `.desktop` en Linux) con búsqueda difusa, acrónimos (`vsc` → *Visual Studio Code*) y orden por frecuencia de uso. Pulsa **`Ctrl+Shift+Enter`** en Windows para **Ejecutar como Administrador** (UAC).
* 💾 **Índice rápido en disco**: guarda el índice en `launcher_cache.json` por 24 h para arrancar al instante, con el comando **Recargar aplicaciones** (`recargar` / `refresh`) cuando instales algo nuevo.
* ◆ **Programas portables y personalizados**: agrega cualquier `.exe`, `.bat`, `.cmd` o `.lnk` desde **Configuración → General → Portables…** con argumentos opcionales y directorio de trabajo (`cwd`) automático.
* 📁 **Carpetas favoritas**: agrega carpetas frecuentes desde **Configuración → General → Carpetas…** y ábrelas desde el lanzador con **`Enter`** (acción por defecto: Explorador, Terminal, VS Code, Zed o programa personalizado), **`Shift+Enter`** (Terminal) o **`Ctrl+Shift+Enter`** (editor configurado).
* 📋 **Historial de portapapeles buscable**: escribe `cb` (o `cb <filtro>`) para buscar tus últimos textos copiados — pulsa `Enter` para copiarlo de nuevo o `Shift+Enter` para pasarlo directo al menú de IA. En Windows y Linux no se guarda lo que los gestores de contraseñas marcan como privado (1Password, Bitwarden, KeePass/KeePassXC…).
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
  * `def <palabra>` / `syn <palabra>`: diccionario y sinónimos con IA en línea.
  * `sum <url>`: descarga una página web y la resume en la ventana de resultados.
* ✂ **Snippets (plantillas de texto)**: escribe `;` para ver tus snippets y `;firma` + `Enter` para pegarlo en la app donde estabas (`Shift+Enter` solo lo copia). Admiten `{date}`, `{time}`, `{clipboard}`, `{app}` e `{input:Campo}`. Copia un texto y escribe `;+nombre` para guardarlo como snippet, o gestiónalos en *Configuración → Lanzador → Snippets…*.
* 🕘 **Historial de respuestas de IA**: `hist` (o `hist <filtro>`) busca en tus respuestas anteriores (`Enter` reabre, `Shift+Enter` copia).
* 🗒 **Notas rápidas**: `note <texto>` añade una nota con fecha a `notes.md`; el comando **Abrir notas rápidas** (`notas`) abre el archivo.
* 🎨 **Cuentagotas de color**: el comando `cuentagotas` (o *🎨 Cuentagotas de color* en la bandeja) congela la pantalla con lupa y copia el color HEX del píxel que elijas; puedes asignarle un atajo global en *Configuración → Captura*.

<details>
<summary><b>Referencia completa de comandos y atajos del Lanzador</b></summary>

| Categoría | Comando / Sintaxis | Descripción |
| :--- | :--- | :--- |
| **Apps y Portables** | `<nombre>` | Abre apps instaladas o portables (`Enter` abrir, `Ctrl+Shift+Enter` Ejecutar como Admin en Windows) |
| **Carpetas favoritas** | `<carpeta>` / `carpeta` / `dir` | Abre carpetas favoritas (`Enter` app por defecto, `Shift+Enter` Terminal, `Ctrl+Shift+Enter` VS Code / Zed / otro) |
| **Portapapeles** | `cb` / `cb <filtro>` | Historial de los últimos 30 textos copiados (`Enter` copiar, `Shift+Enter` enviar al menú de IA) |
| **Pregunta IA** | `? <pregunta>` · `ai <pregunta>` | Respuesta en streaming inline (`Enter` copiar, `Tab` / `Shift+Enter` ventana completa) |
| **Comando Terminal** | `cmd <tarea>` · `> <tarea>` | Genera el comando exacto de terminal listo para copiar |
| **Traducción IA** | `tr <texto>` · `tr en\|es\|fr\|de\|pt\|it <texto>` | Traducción instantánea (ES ↔ EN por defecto o idioma indicado; `pt` es portugués de Brasil) |
| **Portapapeles IA** | `clip <instrucción>` | Ejecuta una instrucción de IA sobre el texto actual del portapapeles |
| **Acciones IA** | `/<acción>` | Ejecuta acciones de redacción definidas en `actions.json` |
| **Diccionario IA** | `def <palabra>` · `syn <palabra>` | Definición o sinónimos y antónimos en línea |
| **Resumir web** | `sum <url>` | Descarga la página y la resume con IA |
| **Snippets** | `;` · `;<nombre>` · `;+<nombre>` | Pega un snippet en la app de origen (`Shift+Enter` copiar) o guarda el portapapeles como snippet |
| **Historial IA** | `hist` · `hist <filtro>` | Busca en las respuestas anteriores de la IA (`Enter` reabrir, `Shift+Enter` copiar) |
| **Notas** | `note <texto>` · `notas` | Añade una nota con fecha a `notes.md` o abre el archivo |
| **Herramientas** | `cuentagotas` · `dictar` · `snippets` | Cuentagotas de color, dictado por voz y gestor de snippets |
| **Calculadora y %** | `200 + 15%` · `500 - 20%` · `15% de 200` · `sqrt(144)` · `2^10` | Aritmética, porcentajes directos, funciones (`abs`, `round`, `sqrt`, `sin`, `cos`, `tan`, `log`, `log10`, `pow`, `floor`, `ceil`, `pi`, `e`) y módulo (`10 % 3`) |
| **Unidades** | `10 km a mi` · `75 kg a lb` · `30 c a f` · `2048 mb a gb` | Longitud, masa, temperatura, datos digitales, velocidad y tiempo (`a` / `en` / `to` / `in`) |
| **Colores** | `#ff5c16` · `#f50` · `rgb(255, 92, 22)` | Conversión HEX ↔ RGB ↔ HSL con muestra visual del color |
| **Utilerías Dev** | `uuid` · `pass [8-64]` · `b64 <txt>` · `b64d <txt>` · `sha256 <txt>` · `md5 <txt>` · `url <txt>` · `urld <txt>` | Generadores, codificadores y hashes 100 % offline |
| **Formatear JSON** | `json` · `json min` | Formatea (indentado) o minifica el JSON del portapapeles y lo copia |
| **Hora y Zonas** | `ts` · `ts 1700000000` · `hora <ciudad>` | Timestamp Unix ↔ fecha y reloj mundial (`hora tokio`, `hora madrid`, `hora ny`, …) |
| **Web y URLs** | `g <q>` · `yt <q>` · `gh <q>` · `w <q>` · `github.com` · `localhost:3000` | Buscar en Google, YouTube, GitHub, Wikipedia o abrir URLs directamente |
| **Sistema** | `apagar` · `reiniciar` · `suspender` · `bloquear` · `cerrar sesión` · `recargar` | Comandos de energía/sesión (con confirmación en acciones críticas) y reindexado de apps |

</details>

### Captura de pantalla y Editor de imágenes (`Alt+ImprPant`)
* 📷 **Captura de región multi-monitor**: pulsa **`Alt+ImprPant`** (`Ctrl+Shift+4` en macOS, configurable en *Configuración → General*) para congelar la pantalla, arrastrar y seleccionar cualquier región con dimensiones en vivo (`W × H px`, `Shift` para proporción 1:1, `Enter` pantalla completa, `Esc` cancelar) y copiarla al instante al portapapeles (`CF_DIB` + `PNG`).
* ⚡ **Barra rápida post-captura**: ofrece al momento **Editar** (`E`/`Enter`), **Guardar…** (`S`), **Texto** (`T`, extrae el texto de la imagen con IA), **Preguntar** (`A`, pregúntale a la IA lo que quieras sobre la captura) y **Fijar** (`P`, deja la captura flotando encima de todo como referencia: arrástrala, usa la rueda para el zoom, clic derecho para copiar, editar u opacidad y doble clic para cerrarla) junto a tu selección; desde *Configuración → General → Al capturar región* también puedes elegir solo copiar (con aviso y botón *Editar*) o abrir siempre el editor.
* 🎨 **Editor vectorial de anotaciones**: ábrelo desde la barra rápida o el menú de la bandeja (*Editor de imágenes*), carga cualquier imagen del portapapeles (`Ctrl+V`), abre un archivo (`Ctrl+O`) o realiza una nueva captura desde el propio editor.
* ✏️ **Herramientas de anotación**: **Mover/Seleccionar** (`V`), **Flecha** (`A`), **Recuadro** (`R`), **Elipse** (`E`), **Línea** (`L`), **Resaltador** (`H`), **Texto / Etiqueta** (`T`, con fondo sólido de contraste automático), **Pasos numerados** (`N`: `①`, `②`, `③`…), **Difuminar / Pixelar** (`B` para ocultar datos sensibles), **Lápiz libre** (`P`) y **Recortar** (`C`).
* 🛠️ **Controles completos**: paleta de colores + selector personalizado, grosor de trazo, tamaño de fuente, zoom (`Ctrl+rueda`, Ajustar, `100%`), **Deshacer/Rehacer** (`Ctrl+Z`/`Ctrl+Y`), **Copiar** (`Ctrl+C`) y **Guardar** (`Ctrl+S` en PNG, JPEG, WebP o BMP).
* ⌨️ **Consejos del editor**: mantén `Shift` al dibujar para ajustar líneas/flechas a 45° o mantener las formas 1:1. Al abrirlo desde la bandeja inicia vacío (pulsa `Ctrl+V` para pegar del portapapeles) y pregunta antes de cerrar si hay anotaciones sin copiar ni guardar.
* 🪟 **Nota para Windows (Herramienta de recortes)**: se usa `Alt+ImprPant` por defecto para evitar conflictos con la *Herramienta de recortes* de Windows 11 en `ImprPant`. Si prefieres usar `ImprPant` sola, desactiva *Configuración → Accesibilidad → Teclado → "Usar el botón Impr Pant para abrir la captura de pantalla"* y selecciona `PrintScreen` en *Configuración → General*.

### Ventana de resultados
* 📡 **Respuesta en tiempo real**, con botón **Detener** que conserva lo generado hasta ese momento.
* ⚠️ **Detección de respuestas cortadas**: si el modelo se detiene antes de terminar, Escriba te avisa, pregunta antes de sustituir tu texto y nunca lo reemplaza de forma automática.
* 🔍 **Tres vistas**: **Resultado** (editable), **Original** y **Cambios** (diferencias palabra por palabra), con contador de palabras y tiempo de generación.
* ✨ **Ajuste iterativo**: pide cambios sobre el resultado ("más breve", "más formal"…) y vuelve a versiones anteriores con `◀`/`▶`.
* 🔗 **Encadenar acciones**: pasa el resultado a otra acción (por ejemplo, *Resumir → Traducir al inglés*).
* 📋 **Pegado con formato (opcional)**: conserva negritas, listas y encabezados al pegar en correos o documentos.
* 🕘 **Historial**: tus últimas 10 respuestas, accesibles desde el ícono de la bandeja (y, si quieres, guardadas entre sesiones).

### IA y privacidad
* 🤖 **Google Gemini** con la lista de modelos disponibles en tu cuenta.
* 🔀 **Cualquier proveedor compatible con OpenAI**: **Ollama** (local, sin clave), **LM Studio**, **OpenAI**, **OpenRouter**…, como principal o como **respaldo automático** si el otro falla.
* 🔄 **Reintentos automáticos** cuando el servicio está saturado.
* 🔒 **Claves protegidas**: cifradas con tu cuenta de Windows, guardadas en el Llavero en macOS y en el llavero de la sesión en Linux (Secret Service con `secret-tool`; si no está disponible, en un archivo privado). Escriba también respeta lo que tengas en el portapapeles.
* 🩺 **Registro de errores privado**: `escriba.log`, junto a `config.json`, solo anota fallos técnicos, nunca tus textos, respuestas de la IA ni claves. *Configuración → General → Copiar diagnóstico* lo copia listo para pegarlo en un reporte.
* 🧩 **Editor de acciones**: crea, ordena, prueba, importa y exporta tus propias acciones desde *Configuración → Acciones → Abrir el editor de acciones*.

---

## 📦 Descarga e Instalación

### Opción 1: Ejecutable listo para usar (recomendado)

Descarga la última versión desde [GitHub Releases](https://github.com/cgarciagl/escriba/releases/latest):

* **Windows:** `Escriba.exe` (ejecutable autónomo sin consola ni instalación previa de Python).
* **macOS:** `Escriba-macos.zip` (Apple Silicon) o `Escriba-macos-intel.zip` (Intel); contiene `Escriba.app` para barra de menús.
* **Linux (X11):** `Escriba-linux.tar.gz` (extrae con `tar -xzf Escriba-linux.tar.gz && ./Escriba`; requiere `xclip` y `xdotool`).

### Opción 2: Desde código fuente

```bash
git clone https://github.com/cgarciagl/escriba.git
cd escriba
pip install -r requirements.txt
python src/escriba
```

El código fuente vive en el paquete `escriba` dentro de `src/` (`core`, `plataforma`, `assistant`, `launcher`, `capture`, `ui`); los íconos están en `assets/`.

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
| | ◒ Traducir al portugués (Brasil) | `Ctrl+5` | Traducción fiel al portugués de Brasil sin comentarios |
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
| **Encadenar** | Menú **Más ▾** | Pasa el resultado actual a otra acción |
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
En *Configuración → Acciones → Abrir el editor de acciones* puedes crear, editar, reordenar, importar y exportar acciones, y probar el prompt con un texto de ejemplo con **Probar** antes de guardar. Para cada una eliges su prompt, sección, atajo, si funciona con selección, sin ella o en ambos casos, en qué aplicaciones aparece y si debe sustituir el texto automáticamente.

Los prompts admiten variables que se rellenan al ejecutarlos: `{app}` (aplicación activa), `{clipboard}`, `{lang}`, `{date}`, `{time}`, `{datetime}` y `{input:Etiqueta}` (te pide un valor antes de ejecutar). Si prefieres editar el archivo a mano, usa **Abrir actions.json** en la pestaña **Acciones**.

---

## 🍎 macOS y 🐧 Linux (experimental)

Escriba funciona en **macOS 11+** (Apple Silicon e Intel) y **Linux (X11)**.

* **macOS:**
  * **Aviso de app no verificada (Gatekeeper):** el bundle `Escriba.app` de las releases no está notarizado con una cuenta de Apple Developer. Si macOS bloquea la apertura (*«no se puede verificar el desarrollador»* o *«está dañada»*), quita la marca de cuarentena desde la Terminal:
    ```bash
    xattr -cr /Applications/Escriba.app
    ```
    o ve a **Ajustes del Sistema → Privacidad y seguridad** y pulsa **Abrir de todos modos** (en versiones anteriores de macOS, clic derecho sobre `Escriba.app` → **Abrir**).
  * **Permisos:** la primera vez pedirá permisos en **Ajustes del Sistema → Privacidad y seguridad** (**Accesibilidad** y **Monitorización de entrada**).
* **Linux:** necesita una sesión **X11** para el atajo global y el cambio de ventanas (en **Wayland** muestra un aviso y funciona de forma limitada) y los paquetes `xclip` y `xdotool` (en Debian/Ubuntu: `sudo apt install xclip xdotool python3-tk`).

---

### 🌊 Fondo animado (experimental)

Anima el fondo que tu sistema ya está mostrando, detrás de los iconos del escritorio. Nunca sustituye tu imagen: cuando el sistema la cambia (una presentación o tú), la animación hace un fundido a la nueva. Se pausa cuando una ventana maximizada o a pantalla completa tapa el monitor y se queda quieta con batería.

Elige el efecto en **Configuración → General** o desde el menú de la bandeja: **Agua**, **Lluvia**, **Profundidad** o **Luciérnagas**. Arranca con Escriba y se detiene al salir. También puedes ejecutarlo por separado; `--siempre` lo mantiene en movimiento en ambos casos:

```powershell
Escriba.exe --fondo agua          # también: lluvia, profundidad, luciernagas
Escriba.exe --fondo detener       # detener
```

| Sistema | Estado |
|---|---|
| Windows 10/11 | ✅ |
| macOS | ✅ Con imágenes fijas y fondos dinámicos. ❌ Con fondos de vídeo (aéreos) |
| Linux con X11: GNOME, Cinnamon y gestores de ventanas cuyo fondo pone `feh`, `nitrogen` o similar | ✅ |
| Linux con X11: Xfce | ✅ Solo con los iconos del escritorio desactivados |
| Linux con X11: KDE Plasma, MATE | ❌ Dibujan el fondo y los iconos en la misma ventana |
| Linux con Wayland | ❌ Las aplicaciones no pueden dibujar detrás de los iconos. Inicia sesión con X11 para usarlo |

## 🛠️ Desarrollo

¿Quieres compilar, ejecutar las pruebas o contribuir? La arquitectura, los comandos de prueba y compilación, el proceso de publicación y las convenciones del proyecto están en [`AGENTS.md`](AGENTS.md).

---

## 🔒 Seguridad

No reportes vulnerabilidades en issues públicos. Consulta [SECURITY.es.md](SECURITY.es.md) para saber cómo reportarlas en privado.

---

## 📄 Créditos

Creado por **Carlos García Trujillo**.

Proyecto independiente multiplataforma (Windows, macOS y Linux) desarrollado con Python, [`ttkbootstrap`](https://ttkbootstrap.readthedocs.io/), [`pystray`](https://pystray.readthedocs.io/), [`Pillow`](https://python-pillow.org/) y las APIs de Google Gemini / OpenAI-compatible.

---

## 📄 Licencia

Escriba se distribuye bajo la **licencia MIT**. Consulta [LICENSE](LICENSE).
