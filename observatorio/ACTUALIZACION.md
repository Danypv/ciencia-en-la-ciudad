# Actualización transversal del observatorio

La actualización semanal conserva el horario del domingo a las 23:17 de Colombia.
Todos los componentes derivan de una misma selección editorial y versión documental:
buscador, facetas, series históricas, instituciones editoras, campos y subáreas,
comparaciones temáticas, redes de palabras clave, afiliaciones y conexiones documentales.

## Contrato de publicación

- Generar en un directorio temporal, nunca modificar el sitio publicado durante el cálculo.
- Registrar versión del corpus, código, configuración y método de cada componente.
- Validar esquemas, totales, referencias internas y coincidencia de versiones antes de publicar.
- Publicar conjuntamente los componentes validados. Si falla un componente obligatorio,
  conservar la última versión pública completa; no mezclar resultados de versiones distintas.
- Un fallo de un portal no impide cosechar los restantes; conservar sus registros previos
  e informar la fecha de última cosecha exitosa.
- Si falla un componente opcional, publicar el corpus actualizado solo si dicho componente
  se declara no disponible para esa versión, sin presentar datos anteriores como actuales.
- El motor de conexiones es opcional hasta validar coste, pertinencia y almacenamiento.
- No exigir DOI ni indexación para incluir documentos.
- Registrar cobertura, errores y duración por componente. No conservar artefactos grandes
  indefinidamente ni contratar servicios adicionales sin autorización.
- La rama observatorio-v2 no publica en producción ni escribe en la rama datos.

## Pendientes de implementación y validación

Integrar el precálculo de conexiones, comprobar el contrato de versiones en todos los
JSON generados, incorporar validaciones de publicación y ensayar fallos simulados.
La aprobación de este contrato no equivale a que esas tareas estén terminadas.
