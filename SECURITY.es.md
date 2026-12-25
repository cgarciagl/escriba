# Política de seguridad

[Read in English](SECURITY.md)

Escriba trabaja en segundo plano, lee el texto que seleccionas y tu portapapeles, y guarda las claves de API de tus proveedores de IA, así que los reportes de seguridad se toman muy en serio. Gracias por dedicar tiempo a reportar vulnerabilidades de forma responsable.

## Versiones soportadas

Las correcciones de seguridad se aplican en la rama `main` y en la **última versión estable publicada**. No se hace backport a líneas menores anteriores, así que se recomienda actualizar siempre a la versión más reciente (Escriba puede actualizarse solo desde GitHub Releases).

| Versión | Soportada |
| :--- | :--- |
| `1.7.x` (última estable) | ✅ Sí |
| `< 1.7.0` | ❌ No |

## Cómo reportar una vulnerabilidad

1. **No** abras un issue, una discusión ni un pull request público que describa la vulnerabilidad o incluya código de explotación.
2. Repórtala en privado con el **reporte privado de vulnerabilidades de GitHub**: ve a la pestaña **Security** del repositorio y elige **Report a vulnerability** (enlace directo: <https://github.com/cgarciagl/escriba/security/advisories/new>).
3. Si esa opción no está disponible, abre un issue público que solo pida un canal de contacto privado, **sin ningún detalle** de la vulnerabilidad, y el mantenedor se pondrá en contacto.

Incluye en tu reporte:

- Una descripción clara de la vulnerabilidad y del vector de ataque.
- Los pasos detallados para reproducirla.
- La versión de Escriba, si usas el ejecutable publicado o el código fuente, y tu sistema operativo (Windows, macOS o Linux, y X11 o Wayland en Linux).
- El proveedor de IA involucrado (Google Gemini o uno compatible con OpenAI como Ollama, LM Studio, OpenAI u OpenRouter), si aplica.
- El impacto estimado sobre la confidencialidad o la integridad de tus datos.

## Proceso de respuesta

Estos plazos son objetivos de mejor esfuerzo del mantenedor:

- **Acuse de recibo:** una primera respuesta en un plazo de **48 horas**.
- **Evaluación y corrección:** análisis de severidad y una corrección preparada en una rama privada o en un aviso de seguridad privado.
- **Divulgación coordinada:** una ventana acordada con quien reporta (normalmente al publicarse la versión corregida, o hasta 30 días después del reporte).
- **Reconocimiento:** mención opcional en las notas de la versión y en el aviso de seguridad.

## Alcance

Dentro del alcance:

- Cómo Escriba guarda y maneja los secretos (claves de API) y sus archivos de configuración.
- El manejo del portapapeles, incluido el historial y la detección de contenido privado.
- El actualizador automático (descarga, verificación de integridad y reemplazo del ejecutable).
- El lanzador rápido, la captura de pantalla y cualquier código que ejecute comandos o abra archivos.
- Los ejecutables publicados en las GitHub Releases de este repositorio.

Fuera del alcance:

- Cómo procesa o guarda cada proveedor de IA el texto que le envías: depende del proveedor que elijas y de sus propias políticas.
- Vulnerabilidades de dependencias de terceros, salvo que Escriba las use de forma insegura.
- Ataques que requieren que el atacante ya controle tu cuenta de usuario o tu equipo.
- El aviso de Gatekeeper en macOS: el `Escriba.app` publicado no está notarizado, como explica el README.

## Principios de diseño de seguridad

Como referencia al revisar el código:

- **Secretos protegidos:** las claves de API se cifran con DPAPI en Windows, se guardan en el Llavero en macOS y en el llavero de la sesión (Secret Service mediante `secret-tool`) en Linux. Si el llavero de Linux no está disponible, se guardan en `config.json` con permisos `0600`.
- **Actualizaciones verificadas:** el actualizador solo instala una versión automáticamente cuando GitHub publica el SHA-256 del binario, y comprueba el tamaño y el hash de la descarga antes de reemplazar la app. Si el reemplazo falla, se conserva o restaura la versión anterior.
- **Contenido privado del portapapeles:** en Windows y Linux, el contenido que los gestores de contraseñas marcan como privado queda fuera del historial del portapapeles. macOS no inspecciona el portapapeles (ver `AGENTS.md`).
- **Registro de errores privado:** `escriba.log` guarda tipos de excepción y puntos del código, nunca mensajes de excepción, textos del usuario, respuestas de la IA ni claves.
- **Opciones locales:** con Ollama o LM Studio, el texto nunca sale de tu equipo.
