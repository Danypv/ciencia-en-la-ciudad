# Evaluación de Conocimiento conectado

El máximo es 15 conexiones y el mínimo es cero. No se fuerza la recuperación.
El DOI, año e indexación no intervienen en la puntuación de afinidad.
El método actual es léxico, no neuronal ni de citaciones.

## Calibración
Comparar umbrales 0.10, 0.15, 0.20, 0.25 y 0.30 con la misma muestra por grupo.
Registrar cobertura, número de conexiones, tiempo y ausencia de resultados.
Los grupos históricos, sin DOI y con metadatos escasos pueden solaparse.
La cobertura no equivale a pertinencia.

## Revisión humana propuesta
Evaluar cada pareja consultando títulos, resúmenes y texto original cuando sea necesario.
Ocultar puntuación y umbral al evaluador. Usar dos evaluadores independientes cuando sea posible.
Escala: 0 sin relación, 1 débil, 2 significativa, 3 directa; NA evidencia insuficiente.
No interpretar afinidad como citación, influencia o acuerdo.
Registrar discrepancias, acuerdo ponderado y proporción de relaciones con grado >=2.
Informar casos NA por separado y cobertura por grupo.
La muestra inicial de cinco resultados al umbral 0.20 es exploratoria; no permite
comparar por sí sola la precisión de los cinco umbrales ni estimar exhaustividad.
Para seleccionar el umbral, ampliar la muestra a candidatos de todos los niveles,
incluidos resultados de posiciones 6 a 15, y reservar una muestra independiente de validación.
No modificar el umbral de producción solo para aumentar el número de conexiones.
