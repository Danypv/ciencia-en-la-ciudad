# Publicación de La ciencia en la ciudad

El repositorio `Danypv/ciencia-en-la-ciudad` es público y usa GitHub Free.
El código está en `main` y la cosecha en una rama independiente llamada `datos`.
GitHub Pages publica la carpeta `sitio/` construida a partir de esa cosecha.

La cosecha recibida contiene 68.301 registros brutos de 14 portales. Las reglas del buscador
dejan 67.233 publicaciones de 137 revistas y 14 instituciones. Se excluyen registros
borrados, duplicados y material preliminar. Los textos completos permanecen en las revistas.

## Importación inicial

La importación inicial transfirió el archivo de la UdeA por fragmentos debido al límite de
tamaño de la conexión. `herramientas/restaurar_cosecha.py` ya los unió y verificó los 19
archivos originales con SHA-256. La rama `datos` conserva la cosecha completa, sin fragmentos
ni manifiesto temporal. Las siguientes ejecuciones leen los archivos originales.

## Primera publicación

El flujo `Publicar buscador` reconstruye el índice al cambiar el código en `main`.
Usa los datos guardados, sin volver a consultar los portales ni OpenAlex. Conserva durante
un día el artefacto necesario y lo despliega en Pages. En Settings → Pages → Source debe
estar seleccionado GitHub Actions. La dirección pública oficial es
`https://somosdemas.com/lab/ciencia-en-la-ciudad/`. El repositorio principal de DE+
integra el sitio completo y comprueba cada hora los cambios en código y cosecha.
La tarjeta de DE+Lab enlaza a esa ruta. GitHub Pages del repositorio del buscador
se conserva como respaldo técnico; no se usa como dirección pública de la marca.

## Actualización de los domingos

El flujo `Actualización semanal` está programado para los domingos a las 11:17 p. m.,
hora de Colombia. Lee la rama `datos`, cosecha novedades, completa los DOI con OpenAlex,
reconstruye el índice, actualiza la instantánea de la cosecha y publica el sitio.

`OPENALEX_API_KEY` se configura en Settings → Secrets and variables → Actions.
No se incluye ninguna clave en el código. La primera publicación puede usar los datos
ya guardados de OpenAlex; para consultar novedades hay que configurar la clave propia.

La rama `datos` conserva una instantánea actual sin historial. Mantener también el ZIP
completo como copia independiente. Los artefactos temporales de Actions no sustituyen
la cosecha guardada en la rama `datos`.

## Validación

En la entrega gráfica pasaron 73 pruebas de Python y 20 de JavaScript. Las pruebas también
pasaron en GitHub. Se comprobó la interfaz de escritorio y móvil con una muestra real y
se validó la construcción del índice completo en el ejecutor estándar de GitHub.

La construcción terminó con 67.233 publicaciones de 137 revistas y 14 instituciones.
OpenAlex aporta datos a 11.313 de los 11.396 artículos con DOI. El paquete web generado
ocupa 179.862.450 bytes y su artefacto temporal se conserva durante un día.

La publicación inicial está completada en [La ciencia en la ciudad](https://somosdemas.com/lab/ciencia-en-la-ciudad/).
Se comprobó la búsqueda real de la frase «salud mental», que devolvió 444 publicaciones,
y la generación de una referencia APA. La portada muestra el corpus completo de 67.233
publicaciones de 137 revistas y 14 instituciones.

El origen de Pages está configurado en GitHub Actions. El flujo de los domingos conserva
su programación de las 11:17 p. m., hora de Colombia.

## Visibilidad futura

Con GitHub Pro se puede valorar pasar el repositorio a privado y mantener Pages.
Las copias que terceros ya hayan descargado del repositorio público pueden seguir existiendo.

## Construcción local

Con Python 3.11 o posterior, colocar la cosecha en `datos/` y ejecutar:

```bash
python3 -m pip install -r requirements.txt
python3 -m cosechador.construir_indice
```

El resultado se escribe en `sitio/pagefind/` y `sitio/datos/`. Se sirve `sitio/` por HTTP;
no basta con abrir `index.html` mediante doble clic.

## Editar «Sobre el buscador» desde Pages CMS

Abre `Danypv/somosdemas-borradores` en Pages CMS y entra en **Ciencia en la ciudad · Sobre el buscador**. El formulario permite cambiar el nombre de los enlaces, el título, la etiqueta, la introducción, la nota al pie y los apartados de la página. Los textos admiten formato sin escribir HTML.

Cada apartado permite editar su subtítulo y texto, reordenarlo, ocultarlo o eliminarlo. El índice de navegación se construye con esos mismos subtítulos. Al retirar un apartado también se retiran los enlaces internos que apuntaban a él. Vaciar un texto lo elimina sin recuperar una versión anterior. Las cifras, la tabla de revistas, la versión y la referencia para citar el buscador siguen proviniendo de los datos automáticos; se pueden ocultar retirando su apartado. El correo de contacto se administra en la configuración general.

Guarda los cambios para iniciar la construcción. La integración con somosdemas.com comprueba las novedades cada hora; la publicación y el buscador global se regeneran juntos. El cambio no es instantáneo. Se conservan la dirección oficial, el diseño y la recolección de los domingos a las 23:17 de Colombia.

La fuente editorial de estos textos es `content/settings/buscador-sobre.json` en el Pages de DE+. La publicación integrada la copia a `config/sobre.json` antes de construir. Los archivos en `plantillas/` contienen la estructura y los bloques automáticos. La construcción genera las páginas antes de indexarlas; no edites los textos en copias HTML por separado.

### Textos y presentación de «Revistas incluidas»

En **Apartados de la página**, abre **Revistas incluidas**. Puedes editar el subtítulo, escribir antes de la tabla y reeditar o borrar el texto posterior, incluidos los enlaces de descarga. Los enlaces existentes se muestran en el editor visual. Si vacías ese texto, no reaparecerá en la siguiente actualización.

En **Revistas incluidas · Presentación de los datos** puedes cambiar los encabezados de las columnas y mostrar u ocultar el resumen numérico y la tabla por separado. Si prefieres una explicación propia, oculta el resumen numérico y escribe el texto en el apartado. La tabla seguirá actualizándose. El control **Mostrar el bloque de datos automáticos** permite ocultar el bloque completo de un apartado conservando sus textos.

Estos controles afectan a la página de presentación. Para incluir o retirar revistas o artículos de la colección completa, usa **Buscador · Textos y selección**; esas reglas se aplican al índice, los filtros, los conteos y las descargas. Ocultar una tabla no retira sus revistas de la colección.
