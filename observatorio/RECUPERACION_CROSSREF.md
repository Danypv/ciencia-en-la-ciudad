# Piloto de recuperación bibliográfica

Fases 1 y 2, diciembre de 2026. Rama de prueba `mejoras-cosecha-doi`.

- OAI sigue siendo la fuente principal. Se admite gzip con límite de tamaño tanto comprimido como descomprimido. Si no se pueden comprobar las reglas robots.txt (salvo ausencia explícita 404), se detiene la consulta. No se desactiva TLS. Si un portal falla, el informe muestra sus registros históricos y no cambia la fecha de la última cosecha correcta.
- La exploración complementaria consulta Crossref por ISSN conocido e inequívoco en el corpus, con máximo 12 revistas, 50 resultados por revista y ventana de 90 días; reparte las revistas entre portales. Excluye DOI y títulos ya registrados. El resultado es una muestra de candidatos, no un recuento de cobertura ni un conjunto validado para incorporación. Requiere revisar correspondencia editorial, alcance geográfico, duplicados y enlaces antes de importar. No sustituye artículos históricos sin DOI ni los elimina.
- El piloto DOI procesa hasta 1000 registros en 2400 segundos (en vez de 250 en 600). Mantiene pausas por dominio y criterios bibliográficos de aceptación; guarda la caché cada 25 evaluaciones. Ante suspensión de Crossref, no marca como errores todos los pendientes restantes. Los DOI auxiliares siguen separados de los metadatos originales.
- El workflow de piloto tiene permisos de lectura, utiliza una copia de la rama `datos` y entrega únicamente artefactos. No despliega Pages. Se registra el SHA del corpus utilizado. Se conserva la programación dominical.
- Antes de integrar: revisar resultados del piloto, medir precisión de los DOI recuperados con verificación independiente y decidir si el presupuesto semanal es sostenible. La propuesta de aumentar el lote semanal queda en esta rama hasta la revisión.
