# Escriba — Línea base UX/UI (Fase 0)

**Fecha de levantamiento:** 10 de diciembre de 2026  
**Rama:** `main`  
**Commit de referencia:** `c74ff79cad33d1f6593be21aadd4d58425772b6d`  
**Método:** inspección estática del código, configuración de CI y pruebas automatizadas existentes.

> Este documento es una línea base técnica reproducible, no una certificación visual multiplataforma. No se ejecutó la aplicación de escritorio en Windows, macOS o Linux durante este levantamiento; tampoco se tomaron capturas ni se midieron tiempos con usuarios. Esas comprobaciones permanecen pendientes y no se deben presentar como superadas.

## 1. Inventario de superficies

| Superficie | Entradas y ventana principal | Controles y estados observados | Navegación/atajos observados |
|---|---|---|---|
| Asistente de escritura | Menú flotante contextual cerca del puntero; ventana de resultado separada | Búsqueda/entrada de prompt, lista agrupada por sección, acciones, recientes, prompt libre; resultado con streaming, cancelación, original/cambios, copiar, sustituir/insertar, refinar y regenerar | Filtrado incremental; ↑/↓, Enter y Escape; Shift+Enter inserta salto de línea; atajos específicos por acción (definidos en catálogo) |
| Lanzador | Ventana flotante de búsqueda | Campo de búsqueda, lista de resultados heterogéneos, contador, estados inline, confirmación de acciones sensibles y navegación por selección | Búsqueda incremental, ↑/↓, Enter, Escape y combinaciones adicionales para acciones contextuales; comandos/prefijos gestionados por el parser |
| Captura/editor | Overlay de selección y ventana de edición | Lienzo, barras de archivo/historial, paleta de herramientas, propiedades de color/grosor/fuente, selección, zoom, scroll, copiar y guardar | Ctrl/⌘+C, S, O, V, Z, Y; Ctrl/⌘+Plus/Equal/Minus/0; Delete/Backspace; Escape; teclas de una letra por herramienta |
| Configuración | Diálogo principal con seis áreas | IA, Asistente, Acciones, Lanzador, Captura y General; controles de proveedor/credenciales, preferencias, acciones personalizadas y opciones por módulo | Navegación por pestañas; Guardar/Cancelar; ventana actualmente no redimensionable en la implementación inspeccionada |

### 1.1 Referencias de código

- `src/escriba/assistant/menu.py`: construcción de elementos, filtrado, agrupación, atajos y menú contextual.
- `src/escriba/assistant/result.py`: resultado de IA, streaming, cancelación, comparación y aplicación del texto.
- `src/escriba/launcher/window.py`: ventana, búsqueda, resultados, selección y confirmaciones.
- `src/escriba/launcher/core.py` y `queries.py`: catálogo y parseo de consultas/comandos.
- `src/escriba/capture/overlay.py`: selección/captura inicial.
- `src/escriba/capture/editor.py`, `editor_toolbar.py`, `editor_canvas.py`: editor y controles.
- `src/escriba/ui/settings.py` y `settings_*.py`: configuración modular.
- `src/escriba/ui/common.py`: paleta, tipografía, escalado DPI, helpers y estilos ttk.

## 2. Flujos reproducibles para validación manual

Estos escenarios se definen como guiones de prueba. La existencia del código que los soporta no equivale a una ejecución manual completada.

### A. Asistente — transformar texto seleccionado

1. En una aplicación de texto, seleccionar un párrafo.
2. Invocar el atajo global del asistente.
3. Confirmar que el menú identifica correctamente el contexto de selección.
4. Filtrar una acción existente con teclado y ejecutarla.
5. Esperar el resultado en streaming; cancelar una ejecución de prueba.
6. Abrir la vista de original/cambios y comparar.
7. Probar copiar, sustituir y cancelar por separado.
8. Repetir con el proveedor desconectado y documentar el feedback de error.

### B. Asistente — redactar desde cero

1. Invocar el asistente sin selección.
2. Introducir una instrucción de redacción.
3. Ejecutar y esperar el resultado.
4. Copiar/insertar el resultado en una aplicación destino.
5. Verificar que Escape cierra el menú sin enviar texto accidentalmente.

### C. Lanzador — descubrir y ejecutar

1. Abrir el lanzador con el atajo configurado.
2. Ejecutar una búsqueda de aplicación y otra de carpeta.
3. Probar un comando/utilidad y una consulta que no produzca resultados.
4. Probar una operación que requiera confirmación y cancelarla con Escape.
5. Verificar estado de indexación, resultados vacíos y errores de servicios/proveedores.
6. Repetir el flujo completo sin ratón.

### D. Captura — anotar y exportar

1. Invocar el atajo de captura y seleccionar una región.
2. Abrir una imagen existente y pegar una imagen desde el portapapeles.
3. Seleccionar herramientas distintas y cambiar color/grosor.
4. Dibujar, seleccionar, mover/eliminar un objeto y probar deshacer/rehacer.
5. Copiar la imagen final y guardarla en un archivo diferente.
6. Verificar el comportamiento de Escape y de captura nueva ante cambios no guardados.

### E. Configuración — preparar proveedor

1. Abrir Configuración y recorrer las seis pestañas.
2. Cambiar un ajuste reversible y cancelar.
3. Cambiarlo de nuevo, guardar y reabrir para comprobar persistencia.
4. Probar validación con credencial ausente/incorrecta y proveedor local.
5. Verificar textos largos, navegación por teclado y controles a DPI elevado.

## 3. Matriz de plataforma y escalado

| Plataforma | CI configurada | Validación visual manual | Escalas DPI objetivo | Pendientes específicos |
|---|---|---|---|---|
| Windows | Tests Tk reales y build/arranque; artefacto de capturas ES/EN | Pendiente | 100 %, 125 %, 150 % | Revisar foco/orden de tabulación, portapapeles, escalado y capturas |
| macOS | Tests Tk y build/arranque para Apple Silicon e Intel | Pendiente | Escala nativa y monitor externo | Revisar permisos, CGEventTap/atajos, menús nativos, Retina y portapapeles |
| Linux | Tests Tk bajo Xvfb y build/arranque | Pendiente | 100 %, 125 %, 150 % cuando el compositor lo permita | Probar X11/Wayland según soporte, xclip, gestores de ventanas y escalado |

La CI ejecuta Python 3.12 y tiene jobs Windows, macOS y Ubuntu 22.04. El job de tests de lógica excluye `tests/test_ui.py`; la suite UI se ejecuta en proceso separado y en Linux bajo Xvfb. La CI aporta señal automatizada importante, pero Xvfb no valida renderizado, foco real ni ergonomía de escritorio.

## 4. Métricas: definición y estado inicial

No hay telemetría de producto ni se propone incorporarla. Las métricas se deben obtener mediante sesiones locales observadas y registro manual, con consentimiento de las personas participantes.

| Métrica | Cómo medirla | Estado al levantar la línea base |
|---|---|---|
| Tiempo hasta primera acción útil | Segundos desde invocar la superficie hasta ejecutar una acción válida | No medido |
| Tasa de éxito por tarea | Tareas completadas sin ayuda / tareas intentadas | No medida |
| Errores de ejecución | Acciones fallidas o resultado no esperado por tarea | No medidos |
| Cancelaciones | Cancelaciones voluntarias / operaciones iniciadas | No medidas |
| Pasos para completar tarea | Interacciones discretas desde entrada hasta salida | No medidos |
| Problemas de foco | Pérdida de foco, tabulación incorrecta o teclado que no llega al control | No medidos |
| Recuperación | Capacidad de volver al estado previo tras cancelar/error | No medida |

### Plantilla de registro por sesión

| Campo | Valor |
|---|---|
| Plataforma / versión / DPI | |
| Superficie y tarea | |
| Perfil (nuevo/frecuente) | |
| Tiempo hasta primera acción útil | |
| ¿Completó sin ayuda? | |
| Errores / bloqueos | |
| Cancelaciones | |
| Pasos | |
| Problemas de foco/teclado | |
| Observaciones y severidad | |

## 5. Hallazgos iniciales priorizados

| ID | Severidad | Superficie | Hallazgo verificable en código | Validación pendiente |
|---|---|---|---|---|
| F0-01 | P1 | Transversal | Existe una paleta común, pero conviven alias privados `_FM_*`, estilos ttk y colores locales en módulos. | Inventario exhaustivo de literales y consistencia en pantallas reales |
| F0-02 | P1 | Captura | La paleta de herramientas se construye con Frame/Label clicables y eventos de ratón; no es un conjunto de botones ttk con foco nativo. | Probar navegación por teclado y lector de pantalla |
| F0-03 | P1 | Configuración | La ventana principal usa `resizable(False, False)`. | Medir recorte en resoluciones pequeñas y DPI 125/150 % |
| F0-04 | P1 | Lanzador/asistente | Las superficies ofrecen muchos modos y tipos de resultado; la ayuda contextual y los estados deben evaluarse con usuarios. | Medir descubribilidad y tasa de éxito |
| F0-05 | P2 | Transversal | Los estilos ttk se registran en `configure_styles`, mientras varios controles Tk clásicos reciben colores directamente. | Comparación visual de estados hover/focus/disabled por SO |

## 6. Estado de cierre de Fase 0

**Completado en esta entrega:** inventario estático de superficies y controles principales; mapa de archivos; definición de cinco flujos reproducibles; matriz de plataformas/escala; definición de métricas y hallazgos iniciales.

**Pendiente para cerrar la fase:** capturas y ejecución manual real en Windows/macOS/Linux; validación de 100/125/150 %; observación de usuarios; clasificación final de hallazgos por plataforma. No se marcará la fase completa hasta completar esas comprobaciones.

## 7. Criterios de aceptación para la siguiente iteración

- Ejecutar cada guion A–E al menos una vez en cada plataforma soportada.
- Registrar capturas en estado inicial, interacción principal, error/cancelación y resultado.
- Registrar plataforma, versión, DPI, resolución y método de escalado.
- Repetir con un perfil nuevo y uno frecuente cuando sea posible.
- No recoger ni persistir texto privado, prompts o contenido del portapapeles durante pruebas de usabilidad.
- Convertir hallazgos P0/P1 en tareas concretas antes de modificar cada superficie.
