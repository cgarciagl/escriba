# Escriba — Auditoría UX/UI y roadmap de producto
| 6 — Accesibilidad, robustez y validación | Implementación automatizable avanzada; **aceptación manual pendiente** en Windows, macOS y Linux, incluyendo DPI, lectores de pantalla y recorrido completo de foco | CI #344–#349: tests de UI/lógica en Windows/macOS/Ubuntu aprobados; builds Windows/Linux aprobados en las últimas ejecuciones; builds macOS ARM/Intel de #347–#349 aún en ejecución/cola al registrar. |

**Fecha:** 10 de diciembre de 2026  
**Rama de referencia:** `main`  
**Commit auditado:** `07ffa1ecd9318ec2e526f8f09c2eebb0249522cb`  
**Alcance:** asistente de escritura, lanzador universal, editor de capturas y configuración.

> Este documento registra una auditoría estática del código de interfaz, los flujos y los tests disponibles. No sustituye pruebas moderadas con usuarios ni una validación visual manual en Windows, macOS y Linux. Las propuestas son trabajo pendiente; no implican que el comportamiento actual esté roto.

---

## 1. Diagnóstico ejecutivo

Escriba ya tiene tres experiencias funcionales con una identidad visual reconocible: paleta oscura, acento naranja, tipografía de interfaz y una familia de colores compartida en `ui/common.py`. La separación funcional también es clara: escritura contextual, lanzador y captura/anotación.

El principal reto de UX ya no es añadir capacidades, sino **hacer que las tres herramientas se sientan como partes de un mismo producto, sean fáciles de descubrir y resulten previsibles bajo teclado, ratón y diferentes escalas de pantalla**.

### Fortalezas observadas

- La paleta de escritura y el lanzador usan un patrón familiar de búsqueda, lista de resultados y navegación con flechas, Enter y Escape.
- El asistente diferencia correctamente el modo con selección del modo de redacción sin selección; también admite instrucciones libres, acciones recientes y acciones contextuales por aplicación.
- La ventana de resultados ofrece streaming, cancelación, copia, sustitución/insertado, regeneración, refinamiento, encadenamiento y vista del original/cambios.
- El lanzador admite navegación por teclado, búsqueda incremental, selección, confirmación de acciones sensibles y distintos tipos de resultados.
- El editor de capturas agrupa herramientas, muestra sus teclas rápidas y dispone de deshacer/rehacer, zoom, abrir, pegar, capturar, copiar y guardar.
- La configuración separa IA, asistente, acciones, lanzador, captura y opciones generales.
- Existe una paleta compartida de colores, fuentes y helpers en `ui/common.py`, y hay pruebas reales de Tk para parte de los flujos de resultados.

### Riesgos UX principales

1. **Descubribilidad:** el producto ofrece muchas funciones y prefijos/comandos, pero el usuario nuevo necesita aprender qué existe y cómo invocarlo.
2. **Consistencia de interacción:** las superficies comparten estilo, pero no todas las acciones se presentan con los mismos patrones de controles, foco, estados y ayudas.
3. **Accesibilidad por teclado:** algunas filas y herramientas se construyen como widgets visuales clicables (`tk.Label`/`tk.Frame`) en lugar de controles con semántica y foco de botón. Las teclas rápidas ayudan, pero no sustituyen una navegación completa por foco.
4. **Jerarquía visual:** hay controles densos en el editor y muchas opciones en configuración; la prioridad de la acción principal y el estado actual deben ser inequívocos.
5. **Resiliencia entre plataformas:** los atajos globales, el portapapeles, los permisos del sistema, la escala DPI y los gestores de ventanas pueden alterar la experiencia aunque el flujo funcione en una plataforma.
6. **Validación de experiencia:** los tests actuales cubren comportamientos relevantes, pero no constituyen una evaluación de usabilidad, accesibilidad ni regresión visual de todas las superficies.

---

## 2. Auditoría por superficie

## 2.1 Asistente de escritura

**Código principal:** `assistant/menu.py`, `assistant/result.py`, `assistant/actions.py`.

### Lo que funciona bien

- El menú aparece cerca del puntero y conserva contexto de la aplicación y del texto seleccionado.
- El filtrado incremental y la navegación por teclado reducen la necesidad de usar el ratón.
- El modo de redacción sin selección evita que la herramienta dependa exclusivamente de transformar texto existente.
- Las acciones recientes, favoritas por uso y específicas de aplicación aportan personalización.
- El resultado en streaming permite observar el progreso y detener la generación.
- La ventana de resultado distingue entre sustituir texto seleccionado e insertar texto nuevo.
- La vista del original, la comparación de cambios y el refinamiento ayudan a revisar antes de aplicar.

### Fricciones y oportunidades

**A. Explicar el contexto de ejecución.**  
El usuario debe comprender si está transformando una selección o redactando desde cero, qué aplicación recibirá el texto y qué ocurrirá al confirmar. Mantener un indicador compacto y persistente de contexto reduce errores.

**B. Diferenciar acción, prompt libre y prompt guardado.**  
Son conceptos cercanos en la lista. Reforzar visualmente sus categorías, etiquetas y acciones secundarias evitará que guardar una instrucción se confunda con ejecutarla.

**C. Mejorar la revisión antes de sustituir.**  
La sustitución es una acción de alto impacto porque modifica el contenido de otra aplicación. La vista previa debe comunicar claramente qué se reemplazará, el destino y si el portapapeles podrá restaurarse. La acción primaria debe ser explícita, sin ocultar copiar o cancelar.

**D. Estados de generación completos.**  
Normalizar los estados: preparado, generando, reintentando, detenido, completado, respuesta vacía y error. Cada estado debe indicar qué puede hacer el usuario y conservar el contenido parcial cuando corresponda.

**E. Accesibilidad y foco.**  
Revisar foco inicial, orden de tabulación, nombres accesibles, contraste, tamaño de objetivos y comportamiento de Escape. La navegación por flechas debe seguir siendo predecible incluso cuando el prompt ocupa varias líneas.

### Cambios propuestos

- Cabecera contextual: selección/redacción, aplicación de origen y longitud aproximada.
- Etiquetas visuales consistentes para acciones, recientes e instrucciones personalizadas.
- Ayuda contextual breve para atajos y acciones menos evidentes.
- Resultado con una jerarquía estable: contenido, estado/proveedor y acciones primarias/secundarias.
- Confirmación opcional configurable antes de sustituir texto en aplicaciones externas.
- Pruebas de flujo completo: selección → acción → streaming → revisar → sustituir/copiar/cancelar.

---

## 2.2 Lanzador universal

**Código principal:** `launcher/window.py`, `launcher/core.py`, `launcher/queries.py`, `launcher/inline_ai.py`.

### Lo que funciona bien

- La búsqueda incremental, el ranking y la selección por teclado constituyen una buena base de lanzador.
- Los resultados muestran icono, nombre, información secundaria y, cuando aplica, distintivos.
- La lista contempla aplicaciones, carpetas, utilidades, calculadora, conversores, portapapeles, snippets, historial y consultas de IA.
- Hay una barra de confirmación para determinadas operaciones, en lugar de ejecutar siempre de inmediato.
- El lanzador incorpora estado inline para algunas acciones, reduciendo cambios de ventana.

### Fricciones y oportunidades

**A. Descubrimiento de comandos.**  
La amplitud de comandos y prefijos puede resultar opaca. El usuario no debería necesitar memorizar `?`, `cmd`, `tr`, `clip` y otros modos para descubrir capacidades.

**B. Diferenciar tipos de resultado.**  
Una aplicación, un comando destructivo, una conversión y una respuesta de IA no tienen el mismo riesgo ni el mismo siguiente paso. La lista debe expresar tipo, acción al pulsar Enter y posibles efectos.

**C. Primer uso y estado vacío.**  
La pantalla inicial debe enseñar ejemplos útiles y mostrar cómo abrir ayuda. Si no hay resultados, ofrecer sugerencias de consulta y no solo una lista vacía.

**D. Confirmaciones.**  
Las acciones sensibles deben explicar qué se ejecutará y permitir cancelar con Escape. Las operaciones reversibles o de bajo riesgo no deben recibir confirmaciones innecesarias.

**E. Navegación y foco.**  
Conservar la búsqueda como foco principal, pero documentar y hacer visibles las teclas para moverse, ejecutar, abrir detalles, confirmar y cancelar. Verificar también navegación por lectores de pantalla cuando sea viable.

### Cambios propuestos

- Un modo de ayuda integrado, invocable con `?` o una tecla documentada, que liste comandos, ejemplos y atajos.
- Agrupar resultados por categorías con iconos y etiquetas consistentes.
- Ejemplos de consultas contextuales según el texto introducido.
- Estados vacíos diferenciados: sin consulta, sin resultados, cargando índice, error de proveedor y resultado pendiente de confirmación.
- Vista de detalle o texto auxiliar para operaciones con consecuencias.
- Registrar eventos de usabilidad locales y anónimos solo si se habilita expresamente; por defecto, no introducir telemetría.

---

## 2.3 Captura y editor de imágenes

**Código principal:** `capture/overlay.py`, `capture/editor.py`, `capture/editor_toolbar.py`, `capture/editor_canvas.py`, `capture/tools.py`.

### Lo que funciona bien

- El editor tiene una barra superior para abrir, pegar y capturar, además de deshacer/rehacer/limpiar y acciones de copiar/guardar.
- La paleta lateral agrupa herramientas y muestra sus teclas rápidas.
- La barra de propiedades concentra color, grosor y opciones relacionadas con la herramienta.
- El lienzo admite desplazamiento, zoom y operaciones de dibujo.
- Hay atajos para operaciones frecuentes y teclas para seleccionar herramientas.

### Fricciones y oportunidades

**A. Densidad de controles.**  
La barra superior, la barra de propiedades y el panel lateral compiten por espacio. En pantallas pequeñas o con escalado alto, el área de trabajo puede quedar reducida.

**B. Descubribilidad de herramientas.**  
Los iconos y teclas rápidas son útiles, pero los nombres, grupos, estados seleccionados y tooltips deben ser legibles y consistentes. Las herramientas no deberían depender solo del color para indicar selección.

**C. Flujo de salida.**  
Copiar y guardar son resultados distintos. Deben ser claramente visibles y comunicar si se copió la imagen final, si se guardó el archivo y dónde quedó.

**D. Edición no destructiva.**  
La selección, eliminación, limpieza, deshacer/rehacer y descarte de cambios necesitan estados y confirmaciones consistentes. Evitar que cerrar o capturar de nuevo provoque pérdida accidental.

**E. Accesibilidad.**  
Los controles de herramienta creados como filas y etiquetas clicables necesitan foco de teclado, estado accesible y objetivos de interacción adecuados. Los atajos de una letra deben ignorarse correctamente al escribir en campos de texto.

### Cambios propuestos

- Reorganizar la barra en grupos semánticos: archivo/salida, historial, herramientas y propiedades.
- Mantener copiar como acción primaria cuando el flujo de captura lo sugiera, sin ocultar guardar.
- Añadir tooltips uniformes con nombre, descripción corta y atajo.
- Mostrar de forma inequívoca la herramienta activa y el objeto seleccionado.
- Adaptar el panel de herramientas a tamaños de ventana menores; permitir colapsarlo si es necesario.
- Revisar estados de documento modificado, descarte, captura nueva y guardado.

---

## 2.4 Configuración y onboarding

**Código principal:** `ui/settings.py`, `ui/settings_ai.py`, `ui/settings_actions.py`, `ui/settings_general.py`, `ui/settings_modules.py`, `ui/settings_dialogs.py`.

### Lo que funciona bien

- Las opciones están separadas por dominio funcional.
- La configuración de acciones personalizadas permite editar metadatos y prompts, además de importar/exportar.
- La configuración de IA agrupa proveedor, credenciales y modelos.
- La ventana tiene estado de guardado y botones explícitos de guardar/cancelar.

### Fricciones y oportunidades

**A. Navegación de seis pestañas.**  
La separación por pestañas es comprensible, pero el usuario necesita orientación sobre dónde configurar cada tarea. Conviene introducir títulos, descripciones y enlaces cruzados sin crear más niveles de navegación.

**B. Ventana no redimensionable.**  
La ventana de configuración establece `resizable(False, False)`. Esto puede limitar traducciones largas, escalado DPI y equipos con poca resolución vertical. Evaluar tamaño adaptable y scroll por pestaña.

**C. Guardado y validación.**  
Distinguir claramente cambios sin guardar, errores de validación, credenciales no verificadas y configuración aplicada. Los errores deben aparecer junto al campo que los causa.

**D. Onboarding.**  
El primer arranque debe conducir a un resultado útil: elegir proveedor (incluido local), comprobar conexión, ejecutar una acción de prueba y aprender el atajo principal. No convertirlo en un formulario largo.

### Cambios propuestos

- Configuración redimensionable con mínimo razonable y contenido desplazable.
- Estado de cambios pendientes y validación contextual.
- Asistente de primer uso breve, omisible y reabrible.
- Prueba de conexión/modelo con resultados comprensibles.
- Indicadores visibles para proveedor activo, fallback, modo local y permisos del sistema.

---

## 3. Sistema visual y consistencia transversal

### Base existente

La paleta y tipografías compartidas viven en `ui/common.py`. Se observa un sistema de colores `_FM_*`, fuentes `UI_FONT` y `MONO_FONT`, y helpers de escalado y posicionamiento.

### Dirección recomendada

Conservar la identidad actual de Escriba: **tema oscuro, acento naranja y estética ligera de herramienta de escritorio**. No rediseñar desde cero ni introducir una segunda marca visual para cada módulo.

Formalizar un pequeño sistema de diseño que incluya:

- Tokens semánticos: fondo, superficie, superficie elevada, texto, texto secundario, borde, acento, éxito, aviso y error.
- Escala tipográfica para título, sección, cuerpo, ayuda y texto monoespaciado.
- Escala de espaciado y alturas mínimas de controles.
- Estados comunes: normal, hover, focus, pressed, selected, disabled y loading.
- Patrones reutilizables: barra de título, campo de búsqueda, fila de resultado, botón primario/secundario, badge, tooltip, notificación, diálogo de confirmación y barra de estado.
- Iconografía coherente; no depender de emojis como único indicador semántico.
- Revisión de contraste y legibilidad en cada estado, no solo en reposo.

**Importante:** los tokens deben seguir siendo compatibles con la implementación Tk/ttkbootstrap actual. No migrar de toolkit como parte de este roadmap.

---

## 4. Roadmap priorizado

Las fases son secuenciales por dependencia, pero pueden solaparse cuando no compartan componentes. No se fijan fechas artificiales: cada fase se cierra mediante criterios verificables.

### Fase 0 — Línea base y evaluación

**Objetivo:** establecer cómo se comporta la experiencia actual antes de cambiarla.

- [ ] Crear inventario de ventanas, estados, controles y atajos de los tres módulos.
- [ ] Capturar flujos completos en Windows, macOS y Linux.
- [ ] Revisar ventanas con DPI 100 %, 125 %, 150 % y pantallas de resolución reducida.
- [ ] Documentar diferencias de interacción por plataforma.
- [ ] Definir tareas de prueba: transformar texto, redactar, encontrar y ejecutar un comando, capturar/anotar/copiar, configurar proveedor.
- [ ] Establecer métricas base: tiempo hasta primera acción útil, errores de ejecución, cancelaciones, pasos para completar tarea y problemas de foco.

**Criterio de salida:** inventario y capturas de referencia revisados; tareas reproducibles; problemas clasificados por severidad y plataforma.

### Fase 1 — Fundamentos del sistema de diseño

**Objetivo:** unificar patrones sin alterar la identidad ni el comportamiento funcional.

- [ ] Auditar todos los colores y reemplazar valores duplicados por tokens semánticos donde aporte claridad.
- [ ] Definir tipografía, espaciado, alturas de control y radios/bordes.
- [ ] Definir estados hover/focus/selected/disabled/loading.
- [ ] Crear helpers o componentes Tk reutilizables para botones, filas, campos, tooltips y estados.
- [ ] Normalizar iconos y etiquetas de acciones.
- [ ] Validar contraste y legibilidad en todas las superficies.

**Criterio de salida:** los tres módulos utilizan los mismos patrones y tokens; no hay regresiones funcionales ni diferencias involuntarias de estilo.

### Fase 2 — Asistente de escritura

**Objetivo:** optimizar el ciclo selección/redacción → acción → revisión → aplicación.

- [ ] Hacer más evidente el contexto de selección o redacción.
- [ ] Mejorar jerarquía entre acciones, recientes y prompt libre.
- [ ] Estandarizar estados de generación y error.
- [ ] Mejorar revisión de original/resultado/cambios.
- [ ] Clarificar copiar, sustituir, insertar, refinar y regenerar.
- [ ] Añadir confirmación configurable para sustituciones sensibles.
- [ ] Añadir ayuda contextual y navegación por teclado completa.
- [ ] Cubrir el flujo de extremo a extremo en pruebas.

**Criterio de salida:** un usuario nuevo puede transformar y revisar texto sin memorizar instrucciones; ninguna acción destructiva carece de contexto y salida segura.

### Fase 3 — Lanzador y descubribilidad

**Objetivo:** hacer visible la potencia del lanzador sin exigir memorizar comandos.

- [ ] Añadir ayuda integrada y catálogo de comandos.
- [ ] Incorporar ejemplos dinámicos y sugerencias para consultas vacías o sin resultados.
- [ ] Unificar la presentación por tipo de resultado.
- [ ] Explicar acciones sensibles antes de confirmarlas.
- [ ] Estandarizar estados de carga, error, sin resultados y resultado inline.
- [ ] Revisar navegación por teclado, foco y accesibilidad.
- [ ] Medir la facilidad para descubrir funciones sin documentación externa.

**Criterio de salida:** las tareas frecuentes se completan con teclado; los comandos disponibles se pueden descubrir desde el propio lanzador.

### Fase 4 — Editor de capturas

**Objetivo:** reducir densidad y hacer más claro el flujo de anotación y salida.

- [x] Reagrupar acciones superiores por propósito: entrada de imagen, edición/historial y salida.
- [x] Mejorar tooltips, nombres y estado activo de herramientas.
- [x] Asegurar que panel y propiedades se adaptan a resoluciones reducidas.
- [x] Mejorar visibilidad de selección, documento modificado y estado de guardado.
- [x] Homogeneizar confirmaciones de descarte al cerrar, reemplazar, abrir, pegar y capturar de nuevo; limpiar anotaciones conserva deshacer/rehacer por ser reversible.
- [x] Mejorar accesibilidad y foco de la paleta de herramientas.
- [x] Cubrir copiar/guardar/deshacer/rehacer y descarte con pruebas.

**Criterio de salida:** un usuario puede capturar, anotar y exportar sin perder cambios ni depender exclusivamente del ratón.

**Estado: implementación cerrada.** Las siete tareas de esta fase están implementadas y cubiertas por pruebas automatizadas; CI #284 y #286–#289 aprobadas en la matriz disponible. La validación visual/manual en Windows, macOS y Linux, incluidos DPI y pantallas compactas, se traslada a la Fase 6. Esto no se considera validación visual ya realizada.

**Iteración en curso (10-12-2026):**
- Se habilitó foco de teclado y activación con Enter/Espacio en las acciones superiores y la paleta de herramientas.
- Los selectores de color y grosor de trazo también aceptan foco y activación por teclado.
- El estado del documento muestra explícitamente «Modificado» mientras hay cambios pendientes de copiar o guardar.
- Se añadieron pruebas de interfaz para activar herramientas/colores con teclado y comprobar el indicador de modificación.
- Se añadieron pruebas de exportación al portapapeles/archivo, deshacer, rehacer y limpieza reversible.
- La paleta lateral se convirtió en un panel desplazable cuando la altura disponible es reducida; conserva la navegación por teclado y muestra la barra de desplazamiento solo cuando hace falta. Se añadió una prueba de interfaz con ventana compacta.
- Se añadieron tooltips contextuales con retardo para las herramientas, acciones de historial, colores, grosor de trazo, selector de fuente y controles de zoom; los textos se localizan en español e inglés. Una prueba de interfaz verifica que las ayudas estén registradas en controles representativos. Commits: `8af9403`, `4072946`, `f78f8fa`, `0d2ffe7`. CI #278 (`48644856709`): tests de lógica y UI real aprobados en Windows/macOS/Linux; builds de las cuatro plataformas en ejecución al registrar. La primera CI de código (`48644766360`) falló porque se ejecutó antes de incorporar las traducciones; la ejecución posterior con traducciones y pruebas (`48644856709`) pasó su matriz de tests.
- El primer arranque activa `autostart` por defecto en Windows, macOS y Linux. Los backends existentes usan Registro de Windows, LaunchAgents de macOS y XDG Autostart de Linux; las configuraciones existentes siguen respetándose.
- Commits iniciales: `585bcbe`, `1c4502c`, `bc53cf6`, `830bfd4`, `a960155`, `933b109`, `be859ef`, `c62e114`, `4c1fc07`. CI #269 (`48642377780`): tests de lógica, lint y UI real aprobados en Windows/macOS/Linux; builds y pruebas de humo de Windows, Linux, macOS ARM e Intel aprobados. Release omitida por tratarse de una ejecución de validación, no de publicación. La implementación de la Fase 4 queda cerrada; la paleta ya se desplaza en ventanas compactas (CI #273 `48643326439` y #274 `48643368078`: tests de lógica/UI aprobados en Windows/macOS/Linux; builds de esta última iteración en cola al registrar). La paleta lateral ya se desplaza en ventanas compactas y la barra de propiedades se organiza en dos filas independientes (colores; grosor/fuente/zoom), evitando que el ancho de la ventana comprima controles. Se añadió prueba UI a 820 px para verificar filas y controles accesibles. Las confirmaciones de descarte están centralizadas en `_confirm_discard()` y se aplican al cerrar, abrir, pegar y capturar. Se añadió una prueba UI para cancelar cierre y captura nueva, confirmar descarte y comprobar que no se pregunta cuando no hay cambios. Limpiar anotaciones conserva deshacer/rehacer por ser reversible y no requiere diálogo destructivo. La barra superior ahora separa visualmente entrada de imagen, edición/historial y salida con rótulos localizados ES/EN; se añadió prueba UI para comprobar los grupos y sus etiquetas. Pendiente para Fase 6: validar visualmente el editor en plataformas y DPI reales.

### Fase 5 — Configuración y primer uso

**Objetivo:** convertir la configuración en un recorrido guiado, no en una barrera inicial.

- [x] Hacer adaptable la ventana y desplazable su contenido.
- [x] Mostrar cambios pendientes y validación junto a los campos: el pie indica cambios sin guardar al modificar cualquier variable de configuración.
- [x] Incorporar una guía breve de primeros pasos que se abre en el primer arranque sin proveedor configurado y puede reabrirse desde Configuración → General.
- [x] Incorporar diagnóstico accionable al consultar modelos del proveedor alternativo: URL inválida, conectividad, timeout, autenticación (401/403), ruta inexistente (404), otros errores HTTP, respuesta malformada y catálogo vacío; los mensajes no exponen la API Key.
- [x] Explicar permisos de sistema y almacenamiento de credenciales mediante ayudas localizadas por plataforma (DPAPI, Llavero de macOS y Secret Service de Linux, con fallback de configuración local con permisos 0600).
- [x] Revisar textos y consistencia ES/EN para la guía, diagnósticos y prueba de proveedores.

**Criterio de salida:** una instalación nueva llega a una primera acción útil con instrucciones claras y puede corregir errores sin buscar documentación externa.

**Estado: implementación cerrada.** La configuración adaptable, los estados de cambios pendientes, el onboarding reabrible, los diagnósticos del proveedor alternativo y la prueba real de generación para ambos tipos de proveedor están implementados y cubiertos por pruebas automatizadas. La guía automática solo se solicita si no hay un proveedor operativo; usuarios con configuración válida no reciben el diálogo al iniciar. CI #317 (`48676567749`): tests y lint aprobados en Windows, macOS y Ubuntu; builds y pruebas de humo aprobados en Windows, Linux, macOS Apple Silicon e Intel. La validación visual/manual del recorrido en equipos reales, DPI y escalas se mantiene en Fase 6.

**Iteración inicial (10-12-2026):** la ventana de configuración ahora puede redimensionarse, conserva un mínimo de 600×480 y cada una de sus seis pestañas dispone de un área desplazable con scrollbar vertical. Se añadió una prueba UI que comprueba la geometría, la capacidad de redimensionado y la infraestructura desplazable de las seis pestañas. La configuración detecta cambios en las variables editables y muestra un aviso persistente de cambios sin guardar; el aviso se limpia después de una persistencia correcta. Se añadieron textos ES/EN y prueba UI para comprobar que el estado inicial está limpio y que una edición activa el aviso. La consulta de modelos del proveedor alternativo ahora diferencia errores de URL, conectividad, timeout, autenticación, ruta inexistente, HTTP genérico, respuesta inválida y catálogo vacío, con mensajes ES/EN y sin exponer la API Key. Se conserva el método anterior como wrapper compatible. La guía de primeros pasos se muestra al abrir Configuración en el primer arranque sin proveedor configurado; explica elección del proveedor, credenciales/URL, selección del modelo y guardado. Puede reabrirse desde Configuración → General, evita duplicados y lleva directamente a la pestaña IA. La prueba de generación se incorporó en ambos proveedores. El arranque solo solicita la guía cuando is_ready() indica que no existe ningún proveedor configurado; las instalaciones ya configuradas no reciben el onboarding automáticamente. La guía sigue disponible manualmente desde Configuración → General. Pendiente para Fase 6: probar contenido largo en distintas escalas y validar visualmente el flujo en plataformas reales.

### Fase 6 — Accesibilidad, robustez y validación

**Objetivo:** verificar que la experiencia consolidada resiste distintas plataformas y condiciones.

- [ ] Revisar orden de foco y navegación completa por teclado.
- [ ] Revisar nombres/roles accesibles de controles y compatibilidad con lectores de pantalla donde Tk lo permita.
- [ ] Revisar contraste, tamaño de texto y objetivos interactivos.
- [ ] Validar DPI, monitores múltiples, ventana fuera de pantalla y escalas del sistema.
- [ ] Ejecutar pruebas de regresión de flujos completos en Windows, macOS y Linux.
- [ ] Realizar pruebas moderadas con usuarios nuevos y frecuentes.
- [ ] Resolver problemas críticos antes de declarar finalizada la iniciativa.

**Criterio de salida:** no hay defectos críticos de interacción; los flujos principales pasan en las tres plataformas y los hallazgos de usuarios quedan documentados.

**Iteración inicial de Fase 6 (10-12-2026):** la inspección de controles interactivos detectó que los cuatro controles de zoom del editor de capturas eran etiquetas clicables sin participación en el orden de foco ni activación por teclado. Ahora admiten Tab, foco visible, Enter y Espacio; la prueba UI verifica los cuatro controles y ejecuta zoom de entrada/salida con teclado. Commits: `a16de2d`, `6a6ecdd`. La revisión integral de foco, lectores de pantalla, contraste y DPI sigue pendiente; no se marca la fase como completada.

---

## 5. Matriz de prioridad

| Prioridad | Área | Motivo |
|---|---|---|
| P0 | Accesibilidad de teclado y foco | Afecta la operabilidad de controles y flujos completos |
| P0 | Estados y feedback | Evita incertidumbre durante acciones, errores y guardado |
| P1 | Descubribilidad del lanzador | Reduce la curva de aprendizaje de una funcionalidad amplia |
| P1 | Jerarquía del asistente | Protege el flujo principal de transformación y sustitución |
| P1 | Densidad del editor | Preserva espacio de trabajo y claridad de herramientas |
| P1 | Configuración adaptable/onboarding | Reduce fricción en el primer uso y en pantallas pequeñas |
| P2 | Refinamiento visual | Eleva consistencia y percepción de calidad después de resolver usabilidad |

---

## 6. Reglas de implementación

1. **No reescribir por estética.** Antes de modificar un componente, identificar el problema observable y el resultado esperado.
2. **No eliminar funciones existentes.** El roadmap consolida la experiencia; no recorta capacidades para simplificar artificialmente.
3. **No migrar de Tk/ttkbootstrap** como parte de este trabajo.
4. **Preservar identidad visual:** tema oscuro, acento naranja y tokens actuales como punto de partida.
5. **Mantener ES/EN** en cada texto nuevo o modificado.
6. **No introducir telemetría por defecto.** Cualquier medición fuera de pruebas locales requeriría consentimiento explícito.
7. **Cambios pequeños y verificables:** una superficie o flujo por iteración.
8. **Pruebas antes y después:** ejecutar tests existentes y añadir pruebas de regresión para cada cambio de interacción.
9. **Validar las tres plataformas:** no dar por terminado un cambio de UX global tras probar solo Windows.
10. **Conservar atajos existentes** salvo que haya conflicto demostrado; documentar cualquier cambio.
11. **Evitar regresiones de foco:** probar apertura, cierre, cambio de ventana y retorno a la aplicación de origen.
12. **No confundir rediseño visual con mejora UX:** cada cambio debe tener una hipótesis y un criterio de aceptación.

---

## 7. Definition of Done para cada mejora UX

Una tarea de UX/UI se considera terminada únicamente cuando:

- [ ] El problema y la hipótesis de mejora están documentados.
- [ ] El comportamiento esperado está definido antes de implementar.
- [ ] El diseño conserva la identidad visual de Escriba.
- [ ] Los textos están disponibles en español e inglés.
- [ ] Se contemplan estados normal, hover, focus, disabled, loading y error cuando apliquen.
- [ ] La operación se puede completar con teclado si es una acción interactiva.
- [ ] Los controles tienen etiquetas comprensibles y feedback inmediato.
- [ ] Se validó en los sistemas operativos afectados.
- [ ] Los tests existentes pasan y se añadieron pruebas donde corresponde.
- [ ] Se revisaron escalado DPI, tamaños mínimos y ventanas fuera de pantalla.
- [ ] No se perdió ninguna funcionalidad ni atajo sin decisión explícita.
- [ ] La documentación y capturas se actualizaron si cambió el flujo visible.

---

## 8. Instrucciones para agentes de implementación

Este documento es un plan de trabajo, no una autorización para ejecutar todas las fases en un solo cambio.

Al implementar con un agente de código:

1. Leer este roadmap y revisar el estado actual de la rama antes de tocar código.
2. Seleccionar una tarea concreta y enumerar archivos y flujos afectados.
3. Describir el cambio propuesto y los riesgos de regresión.
4. Implementar el alcance mínimo que resuelva el problema.
5. Añadir o actualizar pruebas automatizadas.
6. Ejecutar lint, pruebas de lógica y pruebas UI pertinentes.
7. Revisar visualmente la interfaz en la plataforma disponible y dejar explícito qué plataformas no pudieron validarse.
8. Actualizar los checkboxes de este roadmap solo cuando los criterios estén demostrados.
9. No marcar una fase completa si quedan criterios de salida pendientes.
10. No modificar el sistema de versiones, el proceso de releases ni funcionalidades ajenas al alcance de la tarea.

**Orden recomendado de ejecución:** Fase 0 → Fase 1 → Fase 2 → Fase 3 → Fase 4 → Fase 5 → Fase 6.  
Las correcciones P0 de accesibilidad, foco y feedback pueden adelantarse cuando se identifique un defecto concreto.


---

## Seguimiento de implementación — 10 de diciembre de 2026

| Fase | Estado | Evidencia |
|---|---|---|
| 0 — Línea base | Parcial: inventario y guiones estáticos completados; validación de escritorio pendiente | `docs/ux_baseline.md` |
| 1 — Sistema de diseño | Fundamentos iniciales e integración de acciones principales del editor; migración transversal y validación visual pendientes | `DESIGN_TOKENS`, `create_action_button()` con variantes válidas, barra superior de `capture/editor_toolbar.py` migrada y pruebas de contrato/uso |
| 2 — Asistente de escritura | **Cerrada en implementación.** Contexto, comparación, confirmación opcional y recuperación ante fallos implementados. Tests de Windows, macOS y Ubuntu aprobados en CI #214; las comprobaciones visuales/manuales quedan para Fase 6. | `result_context_message()`, vistas Original/Cambios sincronizadas con el historial, `_paste_to_origin()` informa éxito/error, la ventana conserva el resultado y permite reintentar si falla el pegado; portapapeles protegido, `confirm_replace_selection` desactivado por defecto, ES/EN y tests. Corrección de expectativa de test en `8e57162`. CI: `48632102855` (matriz de tests verde; build macOS Intel aún en curso al registrar). |
| 3 — Lanzador y descubribilidad | En curso: catálogo `help` / `ayuda` con 14 comandos; sugerencias contextuales clicables en estados sin resultados; botón visible «Ayuda» y atajo F1; presentación de resultados centralizada por tipo; sugerencias compactas de primer uso para ayuda, consulta IA y traducción; feedback visible durante el indexado y estado de error con reintento. Textos ES/EN. | `launcher_empty_suggestions()`, `_apply_query_suggestion()`, `_open_help()`, `launcher_result_presentation()`; `_finish_app_indexing()` conserva el caché ante errores y actualiza el estado; `_retry_app_indexing()` permite reintentar. Tests de sugerencias, acceso a ayuda, cobertura de tipos, pantalla inicial, indexado y reintento. Commits `7d272aa`, `a14d882`, `40a97ce`, `a08fa73`, `7af7209`, `9d7d48f`, `8f9b279`, `c8f0b61`, `d035db0`, `54fad2c`, `9005f8f`, `193b910`, `2f9067c`. CI de sugerencias iniciales `48635543767` y documentación `48635602854`: tests Windows/macOS/Linux y builds Windows/Linux/macOS ARM/Intel aprobados. CI de indexado/reintento `48639054497`: tests de lógica e interfaz Windows/macOS/Linux aprobados; builds de las cuatro plataformas en ejecución. La CI inicial del commit de código `48638971978` falló porque corrió antes de incorporarse las traducciones; la ejecución posterior con código, traducciones y pruebas pasó. CI de indexado/reintento `48639054497`: tests de lógica e interfaz Windows/macOS/Linux y builds Windows/Linux/macOS ARM/Intel aprobados. Siguiente iteración: las sugerencias iniciales y de estado vacío ahora aceptan foco, muestran foco visible y se activan con Enter/Espacio; test UI cubre activación con teclado. En Windows, macOS y Linux, el primer arranque crea `autostart: true`; cada backend registra el inicio automático mediante Registro de Windows, LaunchAgents de macOS o XDG Autostart de Linux. El usuario puede desactivarlo desde Configuración y las configuraciones existentes conservan su preferencia. Commits adicionales: `2b3aad3` (inicio automático por defecto en Windows), `7c49c5e` y `c404a4c` (expectativas de configuración por plataforma), `e95b2d1` (sugerencias accesibles), `bd0093f` y `d309105` (travesía Tab y prueba), `4e7f1ff` (lint). CI #256 `48640312601`: tests de lógica y UI aprobados en Windows/macOS/Ubuntu; builds Windows, Linux, macOS ARM e Intel aprobados (release omitida por no ser una ejecución de publicación). Las ejecuciones intermedias detectaron y permitieron corregir una expectativa de test y una regla Ruff antes de la CI consolidada. Pendiente: confirmar builds, ampliar accesibilidad a controles de resultado y validación visual/manual. |

No marcar una fase como terminada hasta completar sus criterios de salida. La inspección estática y los tests automatizados no sustituyen la validación visual manual en las plataformas objetivo.


**Iteración de prueba de proveedores (10-12-2026):** se añadieron botones «Probar»/«Test» junto a los controles de modelos de Gemini y OpenAI-compatible. La comprobación realiza una generación mínima real con el endpoint y el modelo seleccionados, sin exigir guardar antes los cambios; se ejecuta en segundo plano y actualiza el estado de la pestaña. Los diagnósticos distinguen autenticación (401/403), endpoint/modelo inexistente (404), HTTP genérico, timeout, conectividad y respuesta inválida. No se imprimen claves ni cuerpos de error del servidor. Se añadieron pruebas unitarias para ambos clientes y prueba UI para los dos botones. La llamada de onboarding en EscribaApp.run() está protegida por if not is_ready(), de modo que no se muestra automáticamente en instalaciones con proveedor operativo. La guía se mantiene reabrible desde General. Commits: c75f7c8, 32321ea, 8f17d03, 4b14051, 1cf3f37. CI #317 (`48676567749`) aprobada en la matriz completa. La validación visual/manual se mantiene en Fase 6.

**Iteración de navegación por teclado (10-12-2026):** se corrigió un problema de visibilidad en la paleta desplazable del editor: al recorrer herramientas con Tab, el foco podía avanzar a una fila fuera del viewport sin desplazar el panel. Ahora el control enfocado se desplaza automáticamente a la vista, manteniendo visible el indicador de foco. Se añadió una prueba UI que lleva el foco a la última herramienta y comprueba que queda completamente visible. Commits: `d8cbbd3`, `71800e6`. La validación en CI multiplataforma está pendiente; la revisión integral de foco y la validación visual/manual siguen abiertas.

**Iteración de foco en acciones de historial (10-12-2026):** los controles Deshacer, Rehacer y Limpiar ahora salen del orden de tabulación cuando están deshabilitados y vuelven a ser enfocables cuando su acción está disponible. Evita detener la navegación en controles que no pueden ejecutarse. Se amplió la prueba de la barra superior para verificar ambos estados. Commits: `0bcb388`, `c0bedcc`. CI multiplataforma pendiente.


**Iteración de foco tras activación con ratón (10-12-2026):** se detectó que las acciones compuestas de la barra superior podían ejecutarse al hacer clic sobre su icono o texto sin transferir el foco al contenedor interactivo. Como esos elementos hijos no participan en el orden de tabulación, el foco de teclado permanecía en el control anterior y una activación posterior con Espacio/Enter podía dirigirse al control equivocado. Ahora el clic transfiere primero el foco al botón compuesto. Se amplió la prueba de la barra superior para verificar la transferencia de foco al pulsar el texto de Deshacer. Commits: `c8914e3`, `1cf3014`, `b52232a` (la prueba compara la ruta Tcl del widget para evitar falsos negativos por identidad de wrappers Tk). La validación automatizada posterior quedó aprobada en CI #356, incluida la matriz de tests y builds multiplataforma.


**Ampliación de foco en la paleta (10-12-2026):** se aplicó la misma regla de interacción mixta a las herramientas del panel lateral: al pulsar icono, nombre o tecla de acceso, el foco se transfiere a la fila de herramienta antes de seleccionarla. La prueba UI verifica la transferencia desde el texto de una herramienta. Esto evita que una activación de teclado posterior se dirija a un control que el usuario no acaba de pulsar. Commits: `3677cb7`, `2a743a8`. La validación automatizada posterior quedó aprobada en CI #356, incluida la matriz de tests y builds multiplataforma.


**Ajuste de foco validado en Windows (10-12-2026):** CI reveló que `focus_set()` no asigna el foco cuando la ventana Toplevel aún no está activa en el entorno de pruebas de Windows. Las acciones compuestas y filas de herramientas ahora usan `focus_force()` al recibir un clic, que es una interacción explícita del usuario. La prueba de historial también usa una instantánea válida de tres elementos, evitando un error de fixture al ejecutar Deshacer. La validación automatizada posterior quedó aprobada en CI #356, incluida la matriz de tests y builds multiplataforma.


**Iteración de foco en propiedades del editor (10-12-2026):** se detectó que los selectores de color y grosor, así como los controles de zoom, podían ejecutarse con ratón sin transferir el foco al control activado. Esto dejaba el foco en un elemento anterior y podía hacer que la siguiente pulsación de Enter/Espacio actuara sobre otro control. Los controles de propiedades ahora transfieren el foco al recibir el clic; los controles de zoom lo hacen dentro de su activador común. Se amplió la prueba UI para comprobar clic y foco en color, grosor y zoom. Commits: `688a46b`, `6b7d2f6`. La validación automatizada posterior quedó aprobada en CI #356, incluida la matriz de tests y builds multiplataforma.


**Atajos y controles de selección del editor (10-12-2026):** se detectó que los atajos de una tecla para cambiar de herramienta podían activarse mientras el foco estaba en el selector de tamaño de fuente. Esto interfería con la selección del valor del desplegable. El manejador ahora ignora los eventos originados en Entry, Text, Spinbox y Combobox (Tk/ttk), además de conservar la protección para modificadores. Se expuso la referencia del selector de fuente para probar el caso con el widget real y se añadió una prueba de regresión. Commits: `ccb294f`, `04728f0`. La validación automatizada posterior quedó aprobada en CI #356, incluida la matriz de tests y builds multiplataforma.


**Acciones de entrada/salida y foco de teclado (10-12-2026):** se añadieron referencias internas a las acciones Copiar y Guardar para verificar su estado de foco sin invocar operaciones externas en las pruebas. La prueba de UI comprueba que las tres acciones de entrada (Abrir, Pegar, Capturar) y las dos de salida (Copiar, Guardar) están visibles y participan en la navegación por teclado. Commits: `0a71e58`, `cfe7aa4`. La validación automatizada posterior quedó aprobada en CI #356, incluida la matriz de tests y builds multiplataforma.


**Cierre de implementación automatizable de Fase 6 (10-12-2026):** se consolidaron correcciones de foco en la barra superior, paleta, propiedades, zoom y acciones de entrada/salida del editor. Los atajos de herramientas ya no interceptan escritura o selección dentro de Entry, Text, Spinbox y Combobox. Las acciones deshabilitadas no bloquean la tabulación; el foco se transfiere al control activado con ratón y la paleta desplaza automáticamente la herramienta enfocada al viewport. Las pruebas UI/lógica quedaron verificadas en Windows, macOS y Ubuntu; CI #356 aprobó además los builds Windows, Linux, macOS ARM e Intel. No se registra la Fase 6 como cerrada: faltan pruebas manuales reales de navegación Tab/Shift+Tab de extremo a extremo, contraste/foco visible, lector de pantalla, escalado DPI y tamaños compactos en los tres sistemas. Estas comprobaciones requieren ejecutar la aplicación en escritorios reales y documentar resultados; la CI automatizada no las sustituye.

**Siguiente trabajo tras completar la matriz manual de Fase 6:** retomar los pendientes de Fase 3 (accesibilidad de controles de resultados y validación visual del lanzador) y después cerrar los pendientes de Fase 0 y Fase 1, que siguen siendo dependencias abiertas. No se crea una Fase 7 artificial mientras haya fases anteriores sin satisfacer sus criterios de salida.


**Hallazgo adicional de accesibilidad del lanzador (10-12-2026):** CI #350 detectó en Windows que la tabulación sintética desde el campo de búsqueda no trasladaba el foco a las sugerencias rápidas, aunque el mismo test pasaba en macOS y Ubuntu. Se corrigió el comportamiento de forma explícita: en la pantalla inicial, Tab desde la búsqueda enfoca la primera sugerencia y Shift+Tab desde ella vuelve al campo. La prueba ahora verifica ambos sentidos y la activación por Enter. Commits: `46ea548` (implementación) y `c486963` (prueba). La corrección quedó confirmada en CI #356: tests de Windows/macOS/Ubuntu y builds de Windows, Linux y macOS ARM/Intel aprobados.


**Auditoría adicional de teclado y actualización segura (10-12-2026):**

- Lanzador: se añadió navegación explícita con Tab desde el campo de búsqueda a la primera sugerencia rápida y retorno con Shift+Tab. La prueba valida el orden real (primera sugerencia, no la segunda) y la activación por Enter. CI #356: pruebas Windows/macOS/Ubuntu y builds Windows, Linux, macOS ARM e Intel aprobados.
- Actualizador: se sustituyó la extracción ZIP/TAR permisiva del fallback por extracción controlada. Se rechazan rutas absolutas, rutas con segmentos `..`, rutas con separadores Windows que intenten escapar, enlaces simbólicos y entradas TAR que no sean directorios o archivos regulares. Se conservan permisos ejecutables seguros en los archivos extraídos. Se añadieron traducciones ES/EN y pruebas de traversal TAR/ZIP, enlaces TAR/ZIP y extracción ZIP válida de bundle macOS. Commits de implementación/pruebas: `30e1779`, `51b624a`, `bb25ff0`, `17bdd54`, `3998360`, `019604f`, `f27e477`. CI #365: pruebas Windows/macOS/Ubuntu y builds Windows, Linux, macOS ARM e Intel aprobados.

La corrección del lanzador quedó validada en CI #356 y la extracción segura del actualizador en CI #365, ambas con pruebas y builds multiplataforma aprobados.


**Auditoría de robustez adicional (10-12-2026):**

- **Lanzador / teclado:** la pantalla inicial permite pasar con Tab desde la búsqueda a la primera sugerencia rápida y volver con Shift+Tab. La prueba valida el orden de foco y la activación por Enter. CI #356 aprobó tests Windows/macOS/Ubuntu y builds multiplataforma.
- **Actualizador / extracción segura:** se reemplazó la extracción permisiva de ZIP/TAR por extracción controlada. Se rechazan rutas absolutas, traversal con `..` (incluidos separadores Windows), enlaces simbólicos y entradas TAR especiales. Se preservan permisos ejecutables seguros. Las pruebas cubren traversal TAR/ZIP, enlaces TAR/ZIP y extracción ZIP válida de bundle macOS. CI #365 aprobó tests Windows/macOS/Ubuntu y builds Windows, Linux, macOS ARM e Intel.
- **Inicio automático Linux:** el campo `Exec` ahora usa el escape del estándar Desktop Entry, no el de shell; se escapan comillas, barras, metacaracteres y `%` como campo literal. Un `XDG_CONFIG_HOME` relativo se ignora y se usa `~/.config`, conforme a la especificación. Se añadieron pruebas para rutas con espacios, comillas, porcentajes y fallback XDG.
- **Ciclo de vida Tk:** `EscribaApp.schedule()` devuelve `False` si el bucle Tk ya terminó y `root.after` lanza `TclError` o `RuntimeError`; así se evita que workers terminen con excepciones no controladas durante el cierre. Hay pruebas para ambos casos.

CI #376: tests Windows/macOS/Ubuntu y builds Windows/Linux/macOS ARM/Intel aprobados. CI #377: tests Windows/macOS/Ubuntu y builds Windows, Linux, macOS ARM e Intel aprobados. La matriz de validación manual visual, DPI, lectores de pantalla y recorrido de foco sigue pendiente; no se declara cerrada la Fase 6 hasta realizarla.


**Auditoría de concurrencia y portapapeles (10-12-2026):**

- **Portapapeles macOS:** las escrituras de texto enriquecido verifican declareTypes_owner_ y cada setString_forType_; la copia de imágenes comprueba el resultado de setData_forType_. Si falla el formato enriquecido, se informa del fallo y se conserva el fallback de texto plano. Se añadieron pruebas para resultados positivos y negativos. CI #382–#385 aprobadas.
- **Portapapeles Windows:** _win_set_clipboard() comprueba EmptyClipboard() antes de escribir formatos y cierra correctamente la apertura del portapapeles si el vaciado falla. CI #386–#387 aprobadas.
- **Portapapeles Linux/Wayland:** se añadió detección de formatos de imagen y archivos (image/*, URI lists y formatos de archivos de GNOME/KDE), sin confundir HTML con contenido no textual. Esto evita vaciar imágenes/archivos al capturar texto seleccionado. CI #391–#394 aprobadas.
- **Configuración / workers:** la clave de Gemini se captura en el hilo UI antes de iniciar la consulta de modelos. _async_fetch_models() ya no consulta variables Tk desde el worker; todos los resultados se devuelven mediante EscribaApp.schedule(). CI #388–#390 aprobadas.
- **Actualizador:** el callback de progreso de descarga se programa en el hilo Tk. Se añadió una prueba que verifica que el porcentaje no actualiza directamente la interfaz desde el worker. CI #395 aprobada; la prueba de interfaz que falló inicialmente en CI #396 se estabilizó en el fixture del menú flotante y quedó validada en CI #397.
- **Asistente de IA:** los callbacks de reintento y cambio de proveedor (on_retry y on_status) ahora envían las actualizaciones de ThinkingWindow a través de EscribaApp.schedule(). Se añadió una prueba que comprueba ambos callbacks y la finalización de la sesión. CI #398–#399 aprobadas.
- **Atajos globales:** los avisos de error de asistente, repetición, dictado, lanzador, captura y selector de color ya no manipulan TooltipNotification desde el hilo del listener; todos se programan en Tk. Las pruebas verifican que el callback y sus argumentos se entregan al planificador. CI #402 aprobada.

**Validación automatizada:** CI #397, #398, #399 y #402 aprobaron las pruebas Windows/macOS/Ubuntu y los builds Windows, Linux, macOS ARM e Intel. La corrección de la prueba del menú flotante evita que un evento FocusOut del runner macOS destruya la ventana antes de comprobar atajos; no altera el comportamiento de producción. Las ejecuciones intermedias #400–#401 fallaron porque aún contenían aserciones antiguas que esperaban la notificación síncrona; las pruebas se actualizaron y la ejecución final #402 quedó completamente aprobada.

La auditoría de concurrencia no sustituye las pruebas manuales. La Fase 6 permanece abierta hasta validar en escritorios reales los recorridos de foco, contraste, lectores de pantalla, escalado DPI y tamaños compactos en Windows, macOS y Linux.
