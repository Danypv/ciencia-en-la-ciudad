# La ciencia en la ciudad — cosechador y buscador

Recoge los metadatos de lo que publican las revistas académicas de Medellín y sus alrededores
y arma un buscador estático: alguien escribe un tema y ve qué se ha publicado sobre él en las
revistas de la ciudad, cómo se reparte por año y por institución, y puede citar, reunir y
exportar las referencias con el rigor que pide un trabajo académico.

**Estado: versión 0.9.1, con revisión gráfica DE+Lab.** Repositorio público de DE+Lab.
El índice completo está validado en GitHub con 67.233 publicaciones de 137 revistas y
14 instituciones. El buscador está publicado en [La ciencia en la ciudad](https://somosdemas.com/lab/ciencia-en-la-ciudad/). La primera cosecha
real (29 y 30 de noviembre de 2026, versión 0.4.4) reunió 57 296 registros de 12 instituciones;
la 0.5 corrige lo que esa cosecha mostró, la 0.6 añade la búsqueda avanzada y la imagen de DE+ y
la 0.7 marca las revistas que están en Publindex y en Scopus.

La revisión visual se comprobó en escritorio y móvil. Pasaron las 93 pruebas incluidas
y la ejecución de pruebas en GitHub. El índice completo se construyó en GitHub el
1 de diciembre de 2026, hora de Colombia. Ver `GUIA_PUBLICACION_DEPLUS.md`.

## Repositorio y publicación

El código se conserva en `main` y la cosecha en una rama independiente llamada `datos`.
Los archivos `registros/`, `openalex/` y `estado.json` están en la raíz de esa rama.
Ambas ramas son públicas. La clave de OpenAlex se configura como secreto de GitHub.

Al cambiar el buscador se reconstruye el sitio con los datos guardados, sin volver a cosechar.
El flujo `Publicar buscador` hace esa construcción y publica con GitHub Pages.
El flujo `Actualización semanal` trae novedades los domingos a las 11:17 p. m. de Colombia.
La guía `GUIA_PUBLICACION_DEPLUS.md` describe la configuración de este repositorio.

Novedades de la 0.9.1:

- Identidad visual alineada con DE+Lab. Presentación negra, títulos Montserrat en blanco y
  amarillo, formulario blanco y resultados con bordes suaves. Se conserva el motor de búsqueda.
- Botón Buscar, filtros legibles y controles de al menos 44 píxeles, con adaptación al móvil.
- Citas, selección de referencias, gráficas y página de método con el mismo estilo.
- Guía `GUIA_PUBLICACION_DEPLUS.md` para separar código, cosecha y publicación.

Novedades de la 0.9:

- **Subáreas de Artes y humanidades.** Al elegir el área «Artes y humanidades» aparece el filtro
  «Subárea»: Filosofía, Teología, Historia, Literatura, Música, Artes visuales y escénicas y
  Otras humanidades. El panorama muestra el reparto por subárea y cada resultado dice su área y
  subárea. Salen del subcampo y el tema de OpenAlex (`config/subareas.toml`, que lee
  `cosechador/subareas.py`); los estudios religiosos y algunos temas que OpenAlex pone en
  filosofía, como los estudios agustinianos, van a Teología.
- **Área según la revista para los artículos sin DOI.** Si un artículo no tiene datos de
  OpenAlex, toma el área y la subárea de su revista cuando esta es de un solo tema: *Estudios de
  Filosofía* (UdeA) va a Filosofía, *Cuestiones Teológicas* a Teología. Son 17 revistas en
  `config/subareas.toml`, para revisar. Con la cosecha completa, Filosofía pasa de unos 375
  artículos (solo OpenAlex) a 1 787, y Teología a 835. Cada resultado indica si su área viene de
  OpenAlex o de la revista; el CSV lo trae en la columna `area_segun`.
- `tendencias.json` incluye los conteos por subárea y año, base para una futura página de
  tendencias.

Novedades de la 0.8.1:

- **Búsquedas mucho más rápidas con el índice completo.** Con los 67 000 registros, buscar
  «salud» tardaba unos 9 segundos, «educación» 15 y listar 2020 en adelante 22. La causa: la
  página le pedía a Pagefind la lista de filtros al arrancar y, desde ese momento, Pagefind
  contaba todos los valores de todos los filtros en cada búsqueda. Ahora Pagefind solo busca las
  palabras; filtrar, ordenar y contar se hace en el navegador con `datos/facetas.json`, que ya
  existía para la búsqueda avanzada y ahora incluye la revista. Las mismas búsquedas tardan
  menos de un segundo, con los mismos resultados y los mismos conteos. Hay que rehacer el índice
  (`--indice`) para que `facetas.json` traiga la revista; con un índice anterior, la página
  funciona como antes.

Novedades de la 0.8:

- **Actualización automática cada domingo en la noche.** `python -m cosechador.actualizar` hace
  todo el ciclo (cosecha lo nuevo, completa con OpenAlex, reconstruye el índice y escribe el
  informe de la semana), y `.github/workflows/actualizar.yml` lo corre en GitHub cada domingo a
  las 11:17 p. m., hora de Colombia, y publica la página. Ver «Actualización automática».
- **Índice en minutos.** El cliente de Python de Pagefind esperaba 0,1 s antes de leer cada
  respuesta: casi dos horas para 67 000 registros. Sin esa pausa, el índice completo tarda unos
  minutos (`_sin_pausa_en_pagefind`, en `construir_indice.py`).
- **Identificadores repetidos entre portales.** La UCO y UNAULA usan los mismos identificadores
  OAI (319 registros). Los datos de OpenAlex y la indexación se guardaban por identificador, así
  que un artículo de una podía mostrar las citas, el área o la categoría de uno de la otra. Ahora
  la clave es portal + identificador (`clave_ficha`).
- **Pruebas en GitHub.** `.github/workflows/pruebas.yml` corre las pruebas con cada cambio.

Novedades de la 0.7.1 (después de la cosecha completa con la 0.6, del 30 de noviembre de 2026):

- **Hora de Colombia.** Los informes y el «actualizado el…» de la página usaban la hora UTC, de
  modo que una cosecha terminada a las 9 p. m. del 30 de noviembre salía fechada el 1 de
  diciembre. Ahora van en hora de Colombia (UTC−5); los datos internos siguen en UTC.
- **Revistas vacías.** El informe de cosecha avisa qué revistas anuncia un portal pero no entregan
  ningún artículo por OAI, y el resumen del índice lista las que no aportan nada
  (`revistas_sin_registros`, `revistas_fuera_del_indice`).
- **OpenAlex.** El resumen del índice dice por qué un artículo con DOI quedó sin datos: sin
  registro en OpenAlex, sin consultar u otra obra.

Novedades de la 0.7:

- **Indexación de las revistas.** Cada resultado lleva, si corresponde, la categoría de su
  revista en Publindex (convocatoria 977 de 2026) y su cuartil en Scopus según el SCImago Journal
  Rank 2025, con un filtro «Indexación» y un recuento en el panorama. Como las revistas entran,
  salen y cambian de categoría, cada etiqueta lleva el año de su lista. Para Scopus se usa además
  la cobertura que registra SCImago: un artículo publicado antes de que su revista entrara a
  Scopus no muestra el cuartil sino «Scopus desde 2019», y el filtro «Scopus cuando se publicó»
  deja solo los artículos de años en que su revista ya estaba allí. Se cruza por ISSN
  (`cosechador/indexacion.py`); las listas están en `config/indexacion/` y se actualizan con
  `herramientas/preparar_indexacion.py` (ver «Indexación»).
- **Rehacer solo el índice.** `probar_en_mi_computador.py --indice` reconstruye el índice con lo
  ya cosechado, sin cosechar ni consultar OpenAlex. Es lo que hace falta para pasar a la 0.7.

Novedades de la 0.6:

- **Búsqueda avanzada.** Frases entre comillas, operadores O/OR, Y/AND y NO/NOT (en mayúsculas),
  signo menos para excluir, paréntesis y asterisco para truncar. Pagefind no trae operadores: el
  buscador resuelve cada parte por separado y combina los conjuntos (`sitio/consulta.js` lee la
  consulta; `sitio/booleana.js` la ejecuta). El panorama, el orden y la exportación funcionan
  igual, gracias a `datos/facetas.json`, que el constructor del índice escribe junto a él. Las
  búsquedas sin operadores siguen yendo directo a Pagefind, como antes.
- **Inglés.** La búsqueda ya encontraba títulos, resúmenes y palabras clave en inglés; ahora la
  opción «Ver en: inglés» muestra el título y el resumen en inglés cuando la revista los publicó.
- **Imagen de DE+.** Cabecera, pie, tipografías (Montserrat, Roboto, Roboto Condensed), colores
  y el signo + de somosdemas.com. Fuentes y logos copiados del repositorio del sitio de DE+, sin
  modificarlo (`sitio/fuentes/`, `sitio/marca/`).
- **Fuentes.** Entra Círculo de Humanidades (UNAULA).

Novedades de la 0.5 (lo que corrige de la primera cosecha real):

- **Páginas OAI defectuosas.** 25 revistas se cortaron a mitad de cosecha con «la respuesta no
  es XML». Ahora el cosechador repara los caracteres que XML no admite (controles pegados desde
  Word, entidades de HTML), rescata uno a uno los registros legibles de una página que no se
  puede leer entera, reintenta las páginas anti-bots con esperas más largas y guarda en
  `datos/diagnostico/` lo que respondió el portal cuando nada de eso funciona.
- **Fecha por revista.** Cada revista lleva su propia fecha de última cosecha: una que falló se
  vuelve a pedir completa y las demás solo traen lo nuevo. Antes, un error en una revista hacía
  repetir el portal entero.
- **DOI.** El DOI se toma solo de `dc:identifier`. En el ITM, la IUE y el TdeA, `dc:relation`
  trae las referencias bibliográficas, y el cosechador tomaba como DOI del artículo el de una
  obra citada (por ejemplo, el de Ajzen, 1991). También se limpian los DOI mal escritos.
  Como cambió la lectura de los registros, la próxima cosecha vuelve a pedir todo completo
  (una sola vez).
- **OpenAlex.** Un DOI mal escrito ya no detiene la consulta (antes se detuvo en 3 650 de
  10 260): el lote se parte hasta aislarlo. Y antes de unir los datos se comprueba, por la
  revista o por el título, que la obra de OpenAlex sea el mismo artículo.
- **Índice.** Ya no se pierden los editoriales y las presentaciones de cada número (antes
  quedaba uno por revista, por tener el mismo título); se quitan las páginas de créditos, tablas
  de contenido y números completos.
- **Orden.** Los resultados salen por defecto del más reciente al más antiguo, por fecha de
  publicación.
- **Fuentes.** Entran Ensayos de Economía, HiSTOReLo, Forum y la Revista Colombiana de
  Pensamiento Estético (UNAL), El Ágora USB y el International Journal of Psychological Research
  (USB) y el portal de la Católica del Norte. Sale «teu» (UNAULA), un conjunto sin nombre.

Novedades de la 0.4:

- `herramientas/probar_en_mi_computador.py`, un asistente que hace la prueba real paso a paso.
- `cosechador/openalex.py`, que completa cada artículo con DOI con su área, sus citas, la
  procedencia de sus autores, sus ORCID y el aviso de retractación.
- `sitio/metodo.html`, la página que explica el corpus, la cosecha, los datos, el orden de los
  resultados, los límites, la citación, la privacidad y las licencias.

## Cómo funciona

```
portales OJS ──(OAI-PMH)──▶ cosechador ──▶ datos/registros/*.jsonl.gz ──┐
                                                                         ├──▶ construir_indice ──▶ sitio/
OpenAlex ──(API, por DOI)──▶ openalex ──▶ datos/openalex/*.json.gz ──────┘   (página + índice Pagefind)
```

1. **Cosechar.** `cosechador/cosechar.py` le pide a cada portal OJS sus registros por OAI-PMH,
   el protocolo que los portales traen de fábrica para compartir metadatos. La primera vez trae
   todo; después, solo lo nuevo o modificado.
2. **Completar con OpenAlex** (opcional). `cosechador/openalex.py` busca en OpenAlex los
   artículos que tienen DOI y guarda aparte lo que encuentra. No toca lo cosechado.
3. **Construir el índice.** `cosechador/construir_indice.py` quita duplicados, une los datos de
   OpenAlex si existen y genera el índice de búsqueda (Pagefind) y unos archivos de tendencias.
4. **Buscar.** `sitio/` es una página estática: funciona en cualquier alojamiento, incluido
   GitHub Pages, sin servidor ni base de datos. El navegador descarga solo los pedazos del
   índice que necesita para cada búsqueda.

## Qué hay en cada carpeta

| Ruta | Qué es |
|---|---|
| `config/fuentes.toml` | Los 17 portales, con sus rutas OAI y qué revistas entran o se excluyen. Sale del inventario. |
| `config/proyecto.toml` | Identificación del cosechador (sitio y correo), pausas y reintentos. |
| `config/subareas.toml` | Subáreas de Artes y humanidades y revistas que dan el área a sus artículos sin DOI. |
| `config/indexacion/` | Listas de Publindex y SCImago con que se marcan las revistas, y de dónde sale cada una. |
| `cosechador/oai.py` | Cliente OAI-PMH con las reglas de cortesía. |
| `cosechador/normalizar.py` | Convierte cada registro en una «ficha» común. |
| `cosechador/almacen.py` | Guarda las fichas por portal y recuerda la fecha de la última cosecha. |
| `cosechador/cosechar.py` | Programa principal: diagnóstico y cosecha. Escribe `datos/informe.md`. |
| `cosechador/openalex.py` | Completa los artículos con DOI con datos de OpenAlex (área, citas, procedencia, retractación). |
| `cosechador/subareas.py` | Área y subárea de cada artículo: de OpenAlex o, sin OpenAlex, de su revista. |
| `cosechador/indexacion.py` | Cruza cada artículo, por ISSN, con las listas de Publindex y SCImago. |
| `cosechador/construir_indice.py` | Índice de búsqueda, cifras y tendencias para la página. |
| `cosechador/actualizar.py` | El ciclo completo de cada semana: cosecha, OpenAlex, índice e informe. |
| `.github/workflows/actualizar.yml` | La actualización automática de los domingos y la publicación en GitHub Pages. |
| `.github/workflows/pruebas.yml` | Las pruebas automáticas, con cada cambio del código. |
| `sitio/index.html`, `buscador.js`, `estilo.css` | La página de búsqueda. |
| `sitio/metodo.html`, `metodo.js` | La página de método, con la lista de revistas incluidas. |
| `sitio/citas.js` | Citas con estilo, BibTeX, RIS, CSL-JSON y COinS. |
| `sitio/seleccion.js` | «Mi selección»: las referencias que el investigador va reuniendo. |
| `sitio/vendor/` | citeproc-js y los estilos CSL oficiales, sin modificar (ver «Licencias»). |
| `herramientas/probar_en_mi_computador.py` | Asistente para la prueba con datos reales. |
| `herramientas/derivar_apa_es.py` | Genera la variante de APA en español a partir del estilo oficial. |
| `herramientas/preparar_indexacion.py` | Convierte el PDF de Publindex y el CSV de SCImago en las listas de `config/indexacion/`. |
| `pruebas/` | Portal OAI y OpenAlex simulados, listas de indexación de juguete, pruebas automáticas (73 en Python y 20 en JavaScript) y una demo local. |

## Orden sugerido para revisarlo

1. **`config/fuentes.toml`**: confirma que los portales, las revistas excluidas y las notas
   coinciden con lo que decidimos en el inventario.
2. **`cosechador/oai.py`**, sobre todo el comentario inicial: cómo se presenta el cosechador,
   cómo respeta el robots.txt y cuándo se detiene.
3. **`cosechador/normalizar.py`**: qué campos guarda de cada artículo (la «ficha»).
4. **`sitio/metodo.html`**: es el texto que leerá el público; conviene leerlo con calma.
5. **`sitio/index.html`** y la demo: cómo se ve la búsqueda.
6. El resto (`cosechar.py`, `openalex.py`, `construir_indice.py`, `buscador.js`) es la mecánica.

## Probarlo sin internet

Requiere Python 3.11 o posterior.

```bash
pip install -r requirements.txt

# 73 pruebas: cosecha (páginas OAI, incremental por revista, exclusiones, bloqueos, XML dañado,
# páginas cortadas, DOI de referencias, duplicados, material preliminar), OpenAlex (lotes, lotes
# rechazados, comprobación de la obra, caché, clave equivocada, cupo agotado, procedencia, índice),
# indexación (ISSN, cobertura de Scopus por año, lectura del CSV de SCImago) y la búsqueda
# avanzada contra un índice real de Pagefind (esta última necesita Node.js)
python -m unittest discover -s pruebas -t .

# 17 pruebas de citas, exportaciones y lectura de consultas booleanas (requiere Node.js 18 o posterior)
node --test

# Demo de la página con datos ficticios (incluye OpenAlex simulado) en http://127.0.0.1:8000
python -m pruebas.ver_demo
```

## Probarlo con datos reales, en tu computador

Esta prueba descarga una muestra pequeña de los portales reales y la deja en tu computador.
No publica nada.

**Antes de empezar**

- Python 3.11 o posterior (https://www.python.org/downloads/). El Mac trae Python 3.9, que no
  sirve: hay que instalar uno nuevo. En Mac, al terminar la instalación, abre Aplicaciones ›
  Python 3.x › Install Certificates.command; sin ese paso las conexiones seguras fallan. En
  Windows, al instalarlo, marca la casilla «Add python.exe to PATH».
- Opcional, para el paso de OpenAlex: una clave gratuita. Se crea con una cuenta en
  https://openalex.org/settings/api. Desde febrero de 2026 OpenAlex la exige; la gratuita da un
  cupo diario de 1 dólar, y cada consulta de 50 artículos cuesta una centésima de centavo, así
  que aun un corpus de decenas de miles de artículos cabe holgadamente en el cupo de un día.

**El asistente**

Abre una terminal en la carpeta del proyecto (en Windows, PowerShell; en Mac, Terminal) y escribe:

```bash
python herramientas/probar_en_mi_computador.py      # en Mac o Linux puede ser «python3»
```

El asistente crea un entorno aislado (`.venv`), instala Pagefind, te muestra el sitio y el correo
con los que el cosechador se presenta, hace el diagnóstico de los 17 portales activos, cosecha
hasta 100 artículos de cada portal que responda, los completa con OpenAlex si le das la clave,
construye el índice y abre la página en tu navegador. La clave se pide sin mostrarla y no se
guarda en ningún archivo.

Al terminar queda **`datos/informe-prueba.md`**. Ese es el archivo para revisar juntos: dice qué
portales respondieron, cuáles bloquean, cuántos artículos tienen DOI y cuántos encontró OpenAlex.

Un portal que no responde se descarta solo en uno o dos minutos (en el diagnóstico, cada
portal tiene como máximo cuatro minutos). Si no quieres esperar, Ctrl+C salta el portal en
curso, y Ctrl+C dos veces seguidas detiene el asistente; en ambos casos el informe guarda lo
hecho hasta ese momento.

Opciones útiles: `--solo eafit udem` para probar solo algunos portales, `--limite 20` para una
muestra más pequeña, `--openalex` para completar con OpenAlex lo ya cosechado (sin volver a
cosechar) y `--servir` para volver a abrir la página.

La clave de OpenAlex se comprueba antes de usarla; si OpenAlex no la acepta, el asistente la pide
otra vez. En Mac, otra forma de pasarla sin que se vea: copiarla con el botón «Copy» y escribir
`export OPENALEX_API_KEY="$(pbpaste)"` en la Terminal antes de arrancar el asistente.

**Lo mismo, a mano**

```bash
python -m cosechador.cosechar --diagnostico           # qué portales responden; no descarga artículos
python -m cosechador.cosechar --solo eafit --limite 20
python -m cosechador.openalex --maximo 50             # requiere la variable OPENALEX_API_KEY
python -m cosechador.construir_indice
python -m http.server -d sitio 8000                   # y abrir http://127.0.0.1:8000
```

Para dejar la clave de OpenAlex en la variable de entorno solo mientras dure la terminal:

```bash
export OPENALEX_API_KEY="tu-clave"        # Mac o Linux
$env:OPENALEX_API_KEY = "tu-clave"        # Windows, PowerShell
```

**La cosecha completa**, cuando la prueba salga bien:

```bash
python3 herramientas/probar_en_mi_computador.py --completa
```

Pide la clave de OpenAlex al principio (para no tener que esperar frente a la pantalla), hace el
diagnóstico, cosecha todo lo publicado en los portales que responden, completa con OpenAlex y
construye el índice. Puede tardar varias horas por las pausas de cortesía; en Mac impide que el
computador se duerma mientras trabaja. Las siguientes cosechas son mucho más cortas porque solo
traen lo nuevo.

Para excluir una publicación de un portal, en `config/fuentes.toml` se puede poner en «excluir» su
ruta o su nombre tal como aparece en el informe (el informe muestra ambos: «Nombre [ruta]»).

## Actualización automática

Cada domingo a las 11:17 p. m. (hora de Colombia), GitHub corre `.github/workflows/actualizar.yml`:

1. Trae de la rama `datos` del repositorio lo cosechado hasta ahora: registros, fecha de última
   cosecha de cada revista y respuestas de OpenAlex.
2. Corre `python -m cosechador.actualizar`: cada revista pide solo lo publicado o cambiado desde
   su última cosecha; OpenAlex completa los DOI nuevos y renueva los de más de 30 días; se
   reconstruye el índice.
3. Guarda lo cosechado otra vez en la rama `datos`. Se guarda una sola versión, sin historial,
   para que el repositorio no crezca cada semana.
4. Publica la página en GitHub Pages.

**Cómo saber qué pasó.** En la pestaña *Actions* del repositorio, cada ejecución muestra el informe
de la semana: artículos nuevos, portales que respondieron, OpenAlex y cifras del índice. El mismo
informe queda en `datos/informes/AAAA-MM-DD.md` de la rama `datos`. GitHub escribe al dueño del
repositorio si la ejecución falla.

**Salvaguardas.**

- Un portal que no responde no pierde lo ya cosechado: el índice se construye igual y el portal
  se vuelve a intentar la semana siguiente.
- Si no responde más de la mitad de los portales, la página se publica con lo que hay, pero la
  ejecución termina en rojo para que llegue el aviso por correo. Si se repite, puede ser que los
  portales bloqueen los servidores de GitHub.
- Si después de cosechar hay más de un 10 % menos de registros que antes, la actualización se
  detiene sin publicar ni guardar nada.
- GitHub apaga las tareas programadas de un repositorio público tras 60 días sin cambios en la
  rama principal; el último paso de cada ejecución la vuelve a activar.

**Para ponerla en marcha (una sola vez):**

1. Settings → Pages → Build and deployment → Source: **GitHub Actions**.
2. Settings → Secrets and variables → Actions → **New repository secret**: nombre
   `OPENALEX_API_KEY`, valor: la clave de OpenAlex. Sin ella todo funciona, pero los artículos
   nuevos quedan sin datos de OpenAlex.
3. Subir la primera cosecha a la rama `datos`, desde la carpeta del proyecto donde está la
   carpeta `datos` (así no hay que volver a cosechar todo en GitHub, que tardaría horas):

   ```bash
   export GIT_INDEX_FILE="$(mktemp -u)"
   git --work-tree=datos add -A
   git push origin "$(git commit-tree "$(git write-tree)" -m "Primera cosecha")":refs/heads/datos
   unset GIT_INDEX_FILE
   ```

4. Actions → *Actualización semanal* → **Run workflow**, para la primera publicación.

La misma actualización se puede correr a mano en cualquier computador con
`python -m cosechador.actualizar` (con la clave de OpenAlex en `OPENALEX_API_KEY`).

## OpenAlex

`cosechador/openalex.py` toma los DOI de lo cosechado, los consulta en lotes de 50 y guarda las
respuestas en `datos/openalex/` (separado de lo cosechado, que nunca se modifica). En la siguiente
ejecución solo consulta los DOI nuevos y los que tienen más de 30 días, para renovar las citas.
Si se acaba el cupo del día, guarda lo consultado y sigue al día siguiente.

De cada artículo toma:

| Dato | Para qué |
|---|---|
| Área y tema (taxonomía de OpenAlex, traducida al español en sus 26 campos) | Filtro «Área» y tendencias comparables entre revistas. |
| Instituciones de los autores, con ciudad y país | Filtro «Autores de» (Medellín y alrededores, otras regiones, exterior). |
| ORCID | Enlaces en «Resumen y datos». |
| Citas | Dato en «Resumen y datos» y un orden opcional «Más citadas». |
| Retractación | Aviso visible en el resultado. |

Decisiones tomadas, para revisar:

- Solo se empareja por DOI. Emparejar por título traería más artículos pero con riesgo de
  atribuir datos ajenos.
- La procedencia se calcula con la ciudad de la institución. «Medellín y alrededores» son los
  diez municipios del Valle de Aburrá y Rionegro (lista en `MUNICIPIOS_LOCALES`).
- Las citas nunca ordenan los resultados por defecto. El orden por citas existe para quien lo
  pida, y la página de método explica sus límites.
- Los datos de OpenAlex tienen licencia CC0, así que pueden mostrarse y redistribuirse.

## Indexación

`cosechador/indexacion.py` cruza el ISSN de cada artículo con dos listas guardadas en
`config/indexacion/`:

| Lista | Qué da | De dónde sale |
|---|---|---|
| `publindex.csv` | Categoría A1, A2, B, C o Reconocida | El PDF del listado de revistas indexadas y reconocidas de la convocatoria (Minciencias). Hoy, la 977 de 2026. |
| `scimago.csv` | Mejor cuartil y años de cobertura en Scopus | scimagojr.com → Journal Rankings → Download data. Hoy, el SJR 2025. Se guardan las revistas de Colombia y las de otros países que están en Publindex. |

`indexacion.toml` dice de qué convocatoria y de qué edición es cada lista; esa fecha acompaña
cada etiqueta en la página.

**Para actualizar las listas** (cuando salga una convocatoria de Publindex o un SJR nuevo):

```bash
python3 -m pip install pdfplumber      # solo para leer el PDF de Publindex
python3 herramientas/preparar_indexacion.py --publindex listado.pdf --convocatoria "977 de 2026"
python3 herramientas/preparar_indexacion.py --scimago scimagojr_2025.csv
python3 herramientas/probar_en_mi_computador.py --indice
```

El CSV de SCImago debe usarse tal como se descarga, sin abrirlo y guardarlo en Excel (Excel
cambia los separadores y los ISSN). La herramienta avisa si en el PDF faltan filas o hay
categorías que no reconoce.

Decisiones tomadas, para revisar:

- La categoría de Publindex y el cuartil describen la revista **en la fecha de la lista**, no
  cuando salió cada artículo; las etiquetas llevan ese año y la página de método lo explica.
- Para Scopus sí se sabe si la revista estaba cuando salió el artículo, por la cobertura de
  SCImago. Los artículos posteriores al último año de la lista (de 2026 con el SJR 2025) se
  marcan con la situación de hoy, porque eso todavía no se puede saber.
- El cuartil es el mejor de la revista entre sus categorías temáticas («SJR Best Quartile»).
- Se cruza por ISSN, impreso o electrónico. Si una revista declara en su portal un ISSN distinto
  del de la lista, queda sin marca.
- Las convocatorias anteriores de Publindex y los SJR de años anteriores no están todavía; con
  ellos se podría decir también en qué categoría estaba la revista cuando salió cada artículo.

## Citación y referencias

Cada resultado trae lo que un investigador necesita para citar y verificar:

- **Datos completos de la referencia**: autores, año, título en el idioma de publicación, revista,
  volumen, número, páginas (o número de artículo, como «e1234»), ISSN, DOI y enlace al artículo.
  Volumen, número y páginas se toman del campo «source» que publica cada OJS.
- **Citar** en APA 7.ª (adaptación al español, por defecto, o versión oficial), Vancouver (NLM),
  Chicago 18.ª autor-fecha, IEEE o MLA 9.ª, en español o en inglés, con un botón para copiar
  (conserva las cursivas al pegar en Word o Google Docs). El navegador recuerda el último estilo.
- **Descargar** la referencia para un gestor bibliográfico: RIS (Zotero, Mendeley, EndNote,
  Rayyan), BibTeX (LaTeX, JabRef) o CSL-JSON.
- **Conector de Zotero**: cada resultado lleva una marca COinS, así que el conector de Zotero
  puede guardar los artículos directamente desde la página de resultados.
- **Mi selección**: casillas para ir reuniendo referencias entre búsquedas. La selección se ve como
  bibliografía en el estilo elegido (ordenada como manda el estilo), se copia de una vez y se
  exporta en RIS, BibTeX, CSL-JSON o CSV. Se guarda solo en el navegador de quien la arma.
- **Resumen y datos**: el resumen completo, las palabras clave, el idioma, el ISSN y la licencia;
  y, si el artículo está en OpenAlex, su área, la procedencia de los autores, los ORCID y las citas.
- **Exportar todos los resultados** de una búsqueda (hasta 2.000) en RIS, BibTeX, CSL-JSON o CSV.
- **Registro de la búsqueda** para documentar una revisión: base de datos y versión, cobertura,
  fecha y hora, términos, campos en los que se buscó, filtros, número de resultados y la
  dirección para repetirla.
- **Cómo citar este buscador**, al pie de la página.

Las referencias las arma **citeproc-js**, el motor de Zotero y Mendeley, con los estilos oficiales
del repositorio Citation Style Language. Aun así, la página pide revisar cada referencia contra la
norma exigida, y hay detalles que conviene conocer:

- **APA tiene dos opciones.** La versión oficial une el último autor con «&», también en español.
  La adaptación al español (`apa-es.csl`, la opción por defecto) usa «y» sin coma antes, como
  piden muchas guías universitarias en español: «Gómez, L., Pérez, A. y Vélez, C. (2024)». Es un
  estilo derivado del oficial que solo cambia eso; se regenera con `herramientas/derivar_apa_es.py`
  cuando se actualice el estilo oficial. Dos límites: no cambia «y» por «e» ante un apellido que
  empiece por «i» o «hi» (habría que corregirlo a mano), y si el último autor es una entidad,
  el motor deja una coma antes de la «y».
- Vancouver e IEEE usan el nombre completo de la revista, porque los metadatos no traen la
  abreviatura oficial (ISO 4 / NLM).
- No encontré un estilo ICONTEC (NTC 5613) en el repositorio oficial de CSL. Se podría escribir
  uno propio si hace falta.

## Licencias de lo incluido en `sitio/vendor/`

- **citeproc-js** (Frank Bennett): doble licencia CPAL 1.0 o AGPL 3.0, a elección de quien lo usa.
  Se incluye sin modificar, con su archivo LICENSE, y la página lo acredita al pie. Usado así, en
  principio basta con conservar la licencia y el crédito; no soy abogado, así que si la universidad
  o el sitio tienen reglas propias sobre licencias, conviene revisarlo con ellos.
- **Estilos y archivos de idioma CSL**: licencia Creative Commons BY-SA 3.0; cada archivo conserva
  sus créditos. La página acredita al proyecto CSL al pie.

## Decisiones que conviene revisar

- **Cortesía.** El cosechador se identifica con un User-Agent que incluye el sitio y el correo,
  respeta el robots.txt, espera 2 segundos entre peticiones, obedece cuando un servidor pide
  esperar y no insiste ante un bloqueo.
- **Datos públicos.** En un repositorio público, la rama `datos` también lo es: cualquiera puede
  descargar los metadatos cosechados (los mismos que ya muestra el buscador, con sus resúmenes) y
  las respuestas de OpenAlex (CC0). Si se prefiere no redistribuirlos así, la rama puede vivir en
  un repositorio privado aparte; habría que ajustar los pasos de la rama `datos` del flujo.
- **Solo las revistas marcadas «Sí»** en el inventario. Las marcadas «Revisar» están en `excluir`
  o fuera de `sets`, con una nota. La Cooperativa está desactivada hasta saber qué revistas son
  de Medellín. El Pascual Bravo no está.
- **Duplicados.** Si dos registros tienen el mismo DOI, o la misma revista, título, primer autor,
  fecha, volumen y número, el índice deja uno solo. El «Editorial» de cada número cuenta como un
  texto distinto.
- **Material preliminar.** Créditos, página legal, tabla de contenido, número completo y
  parecidos no entran al índice (lista en `MATERIAL_PRELIMINAR`, en `construir_indice.py`).
  Editoriales, presentaciones y reseñas sí entran.
- **Orden por defecto.** Del más reciente al más antiguo, por fecha de publicación (año, mes y
  día que declara la revista). Pertinencia, más antiguas y más citadas quedan como opciones.
- **Idioma.** Todo se indexa como español, para que un artículo en inglés aparezca en la misma
  búsqueda. Buscar en inglés funciona; lo que se pierde es que el buscador reconozca las
  variantes gramaticales del inglés.
- **Resúmenes.** El índice guarda el resumen completo, para mostrar el extracto y para las
  exportaciones. Se muestran tal como los publicó la revista y con enlace al artículo; no se
  reelaboran (algunas licencias no lo permiten).
- **Sin logos.** La institución aparece como un dato del resultado, en texto.
- **Seguridad.** Todo lo que viene de los portales se trata como texto: la página lo escapa
  antes de mostrarlo y el cosechador rechaza XML con entidades o DOCTYPE.

## Lo que todavía no hace

- **Indexación histórica.** Las etiquetas de Publindex y el cuartil son los de la lista vigente.
  Con los listados de convocatorias anteriores (768/2016, 830/2018, 875/2020, 910/2021) y los SJR
  de cada año se podría mostrar la categoría y el cuartil del año de cada artículo.

- **DOI de las revistas que no los publican por OAI.** Las 57 revistas de la UdeA (más de la
  mitad del corpus) no ponen el DOI en `dc:identifier`, así que quedan sin datos de OpenAlex y
  fuera de las tendencias por área. Una salida sería buscar en OpenAlex las obras de cada revista
  por su ISSN y emparejarlas por título y año; está por decidir, porque es un emparejamiento
  aproximado (ver «Decisiones tomadas» en la sección de OpenAlex).
- **Tipo de documento.** Distinguir artículos de investigación, reseñas y editoriales usando la
  sección de la revista (ya se guarda en la ficha, falta usarla en el índice).
- **Licencia del proyecto.** La página de método la marca «por definir»: falta elegir la licencia
  del código y la de los conteos que produce.
- **Dirección oficial.** `https://somosdemas.com/lab/ciencia-en-la-ciudad/`. La publicación integrada de DE+Lab conserva esa ruta y la dirección para citar. GitHub Pages del repositorio queda como respaldo técnico.

### Editar «Sobre el buscador»

La edición de los textos completos de Ciencia en la ciudad se realiza en el Pages CMS de `Danypv/somosdemas-borradores`, entrada **Ciencia en la ciudad · Sobre el buscador** (`buscador_sobre`). Incluye los 16 apartados y sus editores visuales, además de las opciones de presentación de la tabla de revistas. El archivo editorial es `content/settings/buscador-sobre.json`.

El publicador copia esa fuente completa al repositorio principal `de-mas-aprender-con-proposito`. La construcción integrada la aplica antes de generar la página de método y el buscador global. Los vaciados y eliminaciones se publican sin recuperar textos del repositorio del colector. Las cifras y las filas de revistas siguen siendo automáticas; la recolección del domingo a las 23:17 de Colombia conserva su configuración. El archivo de textos del repositorio del colector solo es una base técnica para su construcción independiente, cuya dirección pública remite a DE+.

## Recuperación complementaria de DOI

Antes de consultar OpenAlex, la actualización semanal revisa hasta 250 fichas
sin DOI. Deja de iniciar fichas a los diez minutos. El límite se ajusta con
`cosecha.maximo_doi` en proyecto.toml. Cero pausa la búsqueda y conserva los resultados.
La cola ordena por fecha de consulta y reparte los empates por una huella del identificador.
Los resultados negativos se revisan tras 90 días y los errores tras dos, según disponibilidad.

El proceso consulta metadatos de la cabecera HTML del portal configurado, respetando
robots.txt. Evita extraer identificadores del cuerpo o la bibliografía. Si no obtiene
un candidato, busca el título en Crossref y examina hasta cinco respuestas. Exige
coincidencia de título normalizado y año, además del apellido inicial y el ISSN
(o nombre de revista cuando falta el ISSN). Los títulos muy cortos se omiten.
Una discrepancia en la cabecera queda para revisión. Las coincidencias son automáticas.
Un resultado vacío no prueba que la publicación carezca de DOI.

El archivo doi_aux.json de la carpeta de datos conserva por portal e ID OAI el resultado,
la fecha de consulta y una huella de la ficha. La fecha no indica cuándo se asignó el DOI.
Al leer, se descartan las coincidencias cuya huella cambió o cuyo DOI se repite.
Los DOI de OAI tienen prioridad. El índice informa cuántos DOI se aplicaron por fuente.
Para comparar con los registros originales use `Almacen(ruta).todos(crudos=True)`.
Conserve por separado el archivo auxiliar de cada corte de investigación.

Para avanzar en el histórico sin desplegar el buscador, ejecute en una copia de los datos
`python -m cosechador.doi RUTA_DE_LA_COPIA --limite 250 --segundos 600`.
Cada ejecución continúa la cola. El comando solo escribe el archivo auxiliar.
