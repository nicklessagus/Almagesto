# Mediciones — qué se midió, con qué número, y qué cambió por eso

> El **contrato** (`docs/contrato.md`) dice qué promete el framework; este archivo dice **sobre qué
> evidencia**. Existe porque una medición que vive sólo en el chat de la sesión se pierde, y sin ella
> los mismos errores se vuelven a cometer y las mismas reglas se vuelven a descubrir.
>
> Regla de la casa: **lo medido y lo derivado van separados**, y una salvedad que invalida un número
> se escribe al lado del número, no en otro lado (regla de método #5).

## AUD-544 · las mediciones de las convenciones del `.txt` (#29, #44, #205)

Salieron de `.claude/skills/verify-citations/reference/convenciones-fulltext.md`, que el juez del
fan-out lee (vía `reference/juez.md`) y por eso lleva sólo la regla y su porqué (#540):

- **#29 · form feeds.** 532/535 `.txt` del corpus traían un `\x0c` por página; con `splitlines()`,
  en un paper de 12 páginas la última cita quedaba ~10 líneas afuera.
- **#44 · entrelazado de columnas.** 472/644 `.txt` del corpus (73 %) multi-columna; buscar la
  oración completa no encontró 9/24 pares (~38 %), y con fragmentos cortos se localizaron 24/24.
- **#205 · lo que el `.txt` pierde.** El radical, la prima y el subíndice son los del paper de 2005
  de § *2026-08-28 · `.txt` vs PDF como fuente de extracción*.

## #498 · el tier 2 estaba rojo en toda instancia que no fuera la semilla (2026-09-20)

`pytest.ini` declara el tier 2 como **«gate del deploy»**, y corrido por primera vez contra
`Almagesto-Tesis`: **6 failed / 73 passed**. El gate estaba roto desde antes y nadie lo vio, porque
se venía corriendo `-m poblada` **sin** la env var, o sea con el tier 2 **nunca invocado** — el modo
de falla que el propio `pytest.ini` nombra dos líneas más abajo.

| clase | qué | cómo se cerró |
|---|---|---|
| **A** | los hermanos `.verif.md` (#344) entraban como notas de paper: el archivo enumeraba con `cfg.PAPERS.glob("*.md")` en 9 lugares | los 9 pasan por `cfg.note_paths` |
| **B** | el ratchet nombraba una categoría del lint que ya no existe | eran **dos** títulos vencidos, no uno; y el drift se caza ahora en **tier 0**, sin bóveda, cruzando todos los `titulo:` contra lo que `lint.py` emite |
| **C** | dos tests asertaban sobre hechos de la bóveda **semilla** | el `xfail` de `ds_tuc` se mudó a **categoría del lint** (`gt_sin_ficha`, el espejo inverso de #70, que viaja y se mide donde esté); la idempotencia **skipea declarando** que la instancia ya está migrada (D-43) |

**Y dos que el issue no listaba, que aparecieron al correrlo:** un **tercer** `xfail(strict=True)`
con la misma enfermedad (*«la instancia sigue en v1.11.0, con `topics`»* — ya migrada, XPASS →
rojo), y **`BLOQUEANTE_TITULOS` sin «No evaluado»**, que sí cuenta para el exit (D-43): con un lint
rc 1 por esa vía el recálculo daba 0 y el test fallaba acusando a la lista. Es la misma deriva
título↔lista que rompía el ratchet, en la otra mitad del mismo test.

⛔ **El techo de una categoría de BACKLOG es un hecho de UNA bóveda, y el ratchet viaja.** Medido:
`citas_no_verificables` daba **12 contra techo 1**, y de esos 12 **sólo 3** venían de que la
categoría cambió de definición (ganó `ficha/`); los otros **9** son deuda legítima de otra bóveda.
Subir el techo habría tapado los 9. Hoy el ratchet **afirma sobre las bloqueantes** —eso sí es
invariante en toda instancia— y **avisa con sus números** sobre el backlog; el `-W error::UserWarning`
que su encabezado ya receta lo vuelve a convertir en falla para quien cuide esa bóveda.

⚠ **Lo que NO se hizo, medido:** extender `carriers.py` a `tests/` —la otra salida que el issue
ofrece para que la regla «todo enumerador pasa por `note_paths`» tenga portadores enumerables— da
**319 hallazgos de golpe**, o sea un gate que nadie cierra; y apagado no protege ninguna de las 73
reglas que hoy sí protege. En su lugar entró la red chica que cubre esa regla: un test **por AST**
(no por regex: la mención en un docstring no es una llamada) que falla si un test enumera notas con
el glob crudo, con las 5 excepciones declaradas una por una con su motivo.

**Resultado sobre la instancia real: 6 failed / 73 passed → 13 passed / 1 skipped.** El skip declara
por qué no aplica, que es lo que lo distingue de un verde.

⛔ **Y la exención lleva su guarda, devuelta por el validador:** una entrada de `_GLOB_CRUDO_EXENTO`
cuyo archivo ya migró a `note_paths` es un **permiso muerto** —autoriza algo que nadie hace, y el
día que alguien vuelva a escribir el glob ahí la red lo deja pasar sin que nadie haya decidido
nada—. Es la misma doctrina que el repo le aplica a un flag retirado: la exención se chequea en las
dos direcciones.

## #494 · cerrar `_paginacion` releyendo el PDF: la operación que faltaba (2026-09-20)

**El caso.** Tras #492/#493 la bóveda quedó con **75 localizadores MAL** (de 455). 391 se
relocalizaron en las notas; **64 de los 75 restantes viven en los bloques de salvedades que
`harvest_views` estampa desde el JSON** y no se pueden corregir en la nota. La deuda de fondo es
`_paginacion`: **68 extracciones, 1653 valores `linea`** apuntando al documento anterior.

**La regla, decidida por el usuario el 2026-09-20:** `_paginacion` se cierra **releyendo el PDF**,
no con la página que `quote_page_verdict` deduce del `.txt`. La página del `.txt` es la **guía de
dónde abrir** (ubica la cita en segundos), no la respuesta: el `.txt` es índice degradado (#205) y
la extracción es una lectura del PDF (#311). Vale para cualquier corrección de un `linea` en
`raw/extraccion/`.

**Cómo se impone, por FORMA y no pidiéndolo.** Es la parte que el issue pedía explícitamente («que
no sea sólo prosa del prompt»), y son cinco cosas independientes:

| # | mecanismo | qué cierra |
|---|---|---|
| 1 | el paquete (`guia`) y el resultado (`pagina` + `evidencia`) son **schemas distintos**, validados contra `RESULT_SCHEMA` | devolver el paquete **rebota** |
| 2 | `--apply` **no lee el paquete**: recomputa los ítems desde la extracción | no existe camino de código de `guia` a `linea` (el test lo prueba **borrando** el paquete)  Desde AUD-496 (v1.357.0) el paquete lleva además `localizadores_sha` (hash de `(id, linea)`), el resultado lo devuelve y `--apply` rehúsa el archivo si no coincide: sigue sin leer el paquete. |
| 3 | cada página confirmada viaja con `evidencia` —palabras de esa hoja— que el escritor cruza contra el `.txt` partido por página | quien copió la guía sin abrir no tiene qué poner ahí; quien abrió la hoja equivocada se contradice con el índice |
| 4 | `pdf_sha` del resultado == disco == el de la marca | se leyó el documento que hay, no un tercero |
| 5 | `pagina: null` → `no hallado (relectura …)`, **nunca** la guía | el hueco se declara |

⚠ **El límite honesto, dicho en el docstring:** que un LLM abrió el PDF es **infalsificable desde
afuera** — la misma naturaleza que `verify-citations` (#205). Lo garantizado es que la guía no se
puede escribir por ningún camino automático y que la respuesta lleva un testigo local a la hoja.

**Medido sobre la bóveda real, antes de pushear** (12 extracciones de `Almagesto-Tesis` copiadas a
un árbol de scratch con la deuda RE-ABIERTA; la instancia no se tocó): **329 localizadores** en 12
fuentes, de 5 a 45 por fuente. ⚠ **Y la guía cubre poco, que es un hecho de los datos y no un
defecto:** 8 de 45, 3 de 27, 3 de 5. La razón es estructural — el `valor` de una fila de
`ground_truth` es una **paráfrasis del extractor** (castellano, o LaTeX: `$M_\star = 0.31 M_\odot$`)
que el `.txt` no puede ubicar por construcción; medido, **26 de 33 filas** de una fuente no traen
nada buscable. Se mejoró lo que se podía —la guía busca primero la «cita» que el valor lleve
adentro, 5 → 8 y 2 → 3— y el resto **se declara con su motivo** (D-43). La guía es una comodidad;
el mecanismo es la relectura.

**Las dos preguntas que una marca contestaba a la vez.** `extraction_depaginated` (#437/#495) dice
si la **transcripción** describe un documento que ya no está —y **sobrevive** al cierre—;
`extraction_pagination_open` dice si los **localizadores** siguen sin releerse —y deja de ser cierta
cuando se releen—. El lint contaba deuda con el mismo campo con el que `contrast` eximía una cita;
hoy `PAGINATION_OPEN_MARKS` (`_paginacion`, `_repaginado_parcial`) responde la primera y
`REPLACED_DOC_MARKS` la segunda.

⛔ **Devuelto por la repaginación real de la instancia, antes de que nadie mirara el código
(v1.298.0).** La bóveda cerró la deuda entera a mano el mismo día —**43 extracciones, 2214
localizadores**, 2179 escritos, 35 no aplicables, 0 pendientes— y ahí se vio lo que el fixture no
mostraba: **`--restamp-salvedades` rehúsa por diseño justo en esta población.** Cambiar el
localizador dentro de una salvedad **es** reescribir prosa ya escrita, y esa es exactamente la
regla de #453 (cuarta vuelta: *«agregar pasa; reescribirla y borrarla se rehúsan»*). O sea que la
operación **no podía cerrar su propio último paso**: escribía el JSON y dejaba la nota vieja. La
instancia lo resolvió por fuera, sustituyendo el texto viejo EXACTO con `apply_fixes` — **90
salvedades en 35 notas, 18 salteadas** por no estar exactamente una vez.

⛔ **Devuelto por SEGUNDA vez, y el arreglo anterior cubría sólo media identidad: el `stem` no
identifica al archivo.** El mismo paper leído bajo dos sujetos vive bajo dos slugs (`gj_581/` y
`hd_40307/`, **16 pares** en la bóveda real), y con el directorio de salida en `out_dir / stem` los
dos paquetes caían en el mismo lugar: **68 emitidos, 52 en disco, 1641 de 2032**. ⛔ **Y peor que
perderlos: NO CONVERGÍA.** El escritor dejaba el último del glob y el aplicador tomaba el primero,
así que el resultado del paquete que sobrevivía rebotaba siempre por los `id` (7 contra 30) y
re-emitirlo reproducía la colisión — esos **391 localizadores no se cerraban con ninguna secuencia
de comandos**. Con la versión anterior (`abiertas[0]` en las dos puntas) las dos coincidían y la
población cerraba en dos pasadas: el arreglo de la lente había roto la convergencia mientras
arreglaba la cobertura. Hoy la identidad es **`<slug>/<stem>`** (`file_id`), la declaran el paquete
y el resultado, y `--apply` elige por ella. ⚠ Mi copia de scratch **no podía verlo**: 64 archivos
sobre 49 fuentes, sin dos archivos del mismo stem — la medición que lo encontró es la de la bóveda
entera.

⛔ **La primera mitad, devuelta antes: el paquete se indexaba por BIBCODE y la deuda vive en el
ARCHIVO.** Una fuente con una segunda lectura bajo otra lente (`<bib>__<lente>.json`,
#371/#308) entregaba **sólo la primera** —medido: **1542 de 2032 localizadores** en una pasada— y
la extracción por lente **no se podía nombrar** desde la línea de comandos. La identidad de una
extracción es el `bibcode` de adentro (#374) y su **archivo** es la unidad de trabajo: las dos cosas
a la vez, que es justo lo que `extraction_identity` existe para no confundir. Hoy `--out` emite un
paquete por archivo abierto, el paquete y el resultado declaran `lente`, y `--apply` elige por
`(bibcode, lente)` en vez de por orden de glob.

⛔ **Y el segundo defecto devuelto, que es el más caro de los dos:** el escritor pisaba el campo
`linea` **entero** y con él el **calificador** — `p. 4 (Tabla 2)` quedaba en `p. 491`, `p. 2056
(nota al pie de la Tabla 1)` en `p. 2062`. La instancia lo midió en **143 de 563** sobre su propia
implementación y lo arregló antes de commitear; la mía tenía exactamente el mismo bug. El
calificador dice **dónde de la página** está el dato y no se re-deriva de ningún lado. Hoy se
reemplaza **sólo el localizador** y el resto del campo queda; y el caso **colapsado** —el viejo
nombraba varias páginas y el lector ubicó una— se **cuenta y se declara** (134 y 138 en las dos
corridas reales), porque el resto del string sigue nombrando las otras.

Eso entró como `restamp_exact_text`, con la exactitud como guarda (una aparición o no se toca), y
las dos pasadas quedaron **separadas por tipo de ítem**: la fila de `ground_truth` vive en una
celda y se ancla en la cita de al lado; la salvedad la nota la publica **verbatim** y se sustituye
entera. Mandarlas por el mismo camino hacía que se pisaran sobre el mismo bullet. Y el `motivo` del
hueco **viaja al texto** (`no hallado (relectura …: <motivo>)`): es lo que distingue «no lo
encontré» de «no aplica al documento nuevo», que fueron **35 de 2214**.

**La columna *Localizador* de la `## Vista`.** Se re-estampa **acotada**
(`restamp_view_locators`), con la doctrina de #453: sólo el token adyacente a la cita que la máquina
copió del JSON (#454), y **sólo si sigue siendo el que el paquete leyó** —la celda corregida a mano
se lista y no se toca—. Las otras dos opciones eran peores: `--force` **re-fecha la lectura** (#395)
y no tocarla deja el JSON bien y la tabla apuntando al documento reemplazado, o sea ~1653 celdas a
mano, que es lo que esta operación existe para no hacer.

## #497 · la cuarta clase de salvedad: la que predica sobre la BÓVEDA (2026-09-20)

`SALVEDAD_TIPOS` eran tres —`txt_pierde`, `pdf_paginas`, `pdf_leido`— y las tres predican sobre el
**PDF o el `.txt`**. Faltaba el cuarto artefacto sobre el que un extractor escribe salvedades: **la
nota misma**. Es la **más decidible de todas** —el archivo está a un `grep`— y era la única que
**ningún chequeo miraba**: `verify-citations` la saltea por construcción (no lleva `[[bibcode]]`),
el gate de citas también (no es una cita de la fuente) y `check_salvedad` sólo evaluaba los tres
estructurados. Caía en el bloque *«⚠ NO VERIFICADAS — juicio del extractor»* y ahí se quedaba.

⛔ **Y envejece por construcción, que es lo que la distingue de las otras tres.** El extractor anota
*«la nota todavía publica X»* **porque** X está mal; la operación siguiente lo arregla; y la
extracción es **inmutable y versionada** (#311) — así que la nota sigue estampando para siempre una
afirmación falsa **sobre sí misma**. Las otras tres describen un archivo que normalmente no cambia;
ésta describe justo lo que se va a cambiar.

| población (`Almagesto-Tesis`, re-contada al implementar) | resultado |
|---|---|
| 2104 salvedades | **1497 en prosa** |
| de ésas, las que predican sobre la NOTA (`\bla nota\b`, `` `## … `` ) | **149** |

⚠ **El caso nominado existió y la instancia lo sacó entre el reporte y el fix** —`fc32452`, 11:02:
`salvedades` 8 → 7—, así que al medir yo el `salvedades[7]` ya no estaba. ⛔ **Lo digo porque mi
primera lectura fue «el issue no reproduce», y eso era una conclusión falsa sobre un reporte
correcto:** `git log -S` sobre el JSON muestra el texto literal que el issue cita. La regla, que es
la de siempre: *antes de decir que algo no reproduce, mirar si alguien lo arregló* — un vault vivo
se mueve entre el reporte y el fix, igual que las 4 → 5 citas de #495.

El caso de la clase que sigue en pie es **`2012Naik` `salvedades[4]`** —*«la nota conserva su
`_(no disponible)_` — no es un hueco de adquisición, es que la fuente no lo tiene»*— y hoy es
**verdadera** (la nota publica ese literal y declara `sin_abstract_motivo`). Corrido contra la
bóveda real, el chequeo nuevo la resuelve `True`, resuelve `False` su negación, y resuelve `False`
la afirmación que el issue cita sobre el bloque de pendiente.

⚠ **Lo que motiva el fix no es el volumen sino el agujero estructural y su asimetría** — la única
clase de salvedad sobre un artefacto que nadie chequea, siendo la más barata de chequear.

**Por qué ESTRUCTURADA y no un detector, con evidencia propia.** El detector de prosa escrito para
**medir** la población —tres reglas decidibles— devolvió **4 hallazgos y 3 falsos positivos**: los
tres matchearon el **disclaimer de capa-LLM de la propia nota** (*«`## Abstract` (copia verbatim del
catálogo)…»*), no una afirmación del extractor. Misma precisión que midió #449 (0/5) y misma
conclusión que sacó #452: **emitirla estructurada, no adivinar de qué habla la oración.**

**Lo que entró.** `nota_estado` + `literal` + `presente: bool`, que `check_salvedad` resuelve con un
`grep` sobre la nota del bibcode igual que `txt_pierde` resuelve sobre el `.txt`: la **falsa no se
publica** y el cosechador la grita con su archivo; la que no se pudo evaluar sale *no evaluable con
su motivo* (D-43). ⛔ **Y el grep recorta el bloque de salvedades antes de mirar**: ese bloque se
estampa **dentro de la nota de la que habla**, así que sobre el archivo entero el literal aparecería
en el bullet de la propia salvedad —o en su `evidencia`— y **toda afirmación saldría verdadera: el
chequeo se aprobaría solo**. El recorte es estructural (las marcas de `SALVEDAD_MARCAS_LEIDAS`), no
una heurística sobre la prosa.

## #496 · la página impresa no siempre es un entero (2026-09-20)

**Cómo apareció.** Cerrando la relectura de #494 en `Almagesto-Tesis` (285 notas, 6339
localizadores). La página que **imprime la hoja** es `L43`–`L47` en A&A Letters, `L24` en ApJL,
`L1` en MNRAS Letters, y `PAGE_LOC_RE` exigía dígitos pegados al `p.`: ese localizador **no se
podía escribir de forma que ninguna capa lo leyera**.

`2007A&A...469L..43U` es la única copia de *Letters* de la bóveda que es la del **editor**
(`pdf_source: publisher`, `pdf_reemplazo` del 09-12), y ahí aparecieron las dos mitades:

| dirección | qué pasaba |
|---|---|
| **de ida** | `page_locators_after` no matchea `p. L45`, así que el par **nunca llega** a `quote_page_verdict`: sus **57 localizadores caen FUERA DE ALCANCE**. No son `mal`: son **invisibles**, y la categoría no los cuenta en ninguna de sus cinco clases |
| **de vuelta** | `printed_pages` devuelve `[None] * 5`: `page_number_evidence` y `page_number_candidates` cosechaban **enteros** y el pie dice `L45`, así que tampoco se podía juzgar la forma con dígitos |

El escritor de la relectura rechazó el paquete entero: **57 de 57** ítems inválidos, porque validaba
con `page_locators`. O sea que la bóveda elegía entre **escribir la verdad y perder el chequeo** o
**escribir un número que el paper no muestra y conservarlo** — y la segunda **pasa en verde**.

⚠ **Lo que NO era el defecto** (verificado antes de reportar): las otras cuatro fuentes de *Letters*
—`2005A&A...443L..15B`, `2011A&A...528L...5T`, `2014ApJ...793L..24R`, `2016ApJ...821L..19N`— se
citan `p. 1`…`p. 5` y **está bien**: las cuatro son `pdf_source: eprint` y el manuscrito imprime 1,
2, 3 en su propia cabecera. No hay una segunda convención silenciosa; el problema aparece **sólo**
cuando la copia en disco es la publicada.

**Lo que entró.** Una página es su **etiqueta** (`"45"`, `"L45"`) y la aritmética —rango,
consecutividad, offset— corre sobre el número **dentro de un mismo prefijo**: `page_parts` /
`page_label` / `page_span`, `printed_page_offset` devolviendo `(prefijo, offset)` y `printed_pages`
etiquetas. ⛔ **El prefijo no se pliega**: `page_span("12", "L14")` no es un rango, y `p. 45` sobre
la página que imprime `L45` **no** es `impresa` — plegarlo habría convertido el chequeo en un
aprobador de la convención equivocada, que es el defecto que #492 existe para terminar. El descarte
del **año** de #493 queda acotado al entero pelado: `L1998` es una página, no un año.

**Y los DOS frenos que la medición sobre la bóveda real agregó, antes de pushear.** La primera
versión —prefijo alfabético a secas— se midió sobre las 255 fuentes de `Almagesto-Tesis`
comparando `printed_pages` antes y después, y **perdía 34 páginas impresas y leía 2 mal**:

| freno | qué pasaba sin él |
|---|---|
| el prefijo es **MAYÚSCULA** (decidido en **un** lugar, `page_parts`) | en minúscula es una variable de la matemática: `= E { s1 s2 }` en el pie de una fórmula hacía que las páginas 3 y 4 de un libro se leyeran **`S1`/`S2`** (`2012Naik`, el caso de #493) y que `2004Stone` perdiera 9 |
| entre dos candidatos consecutivos gana el de la **numeración del documento** (el prefijo del offset) | el par `J1`/`J2` de una fórmula volvía **ambigua** la página que la cabecera imprime al lado: `2010ComonJutten` perdía 4 y `2001HyvarinenKarhunenOja` 2. Sin numeración dominante la ambigüedad **no se adivina** (D-43) |

Con los dos, el barrido sobre las mismas 255 fuentes da **0 páginas perdidas** y **18 ganadas**, en
las únicas dos fuentes que de verdad paginan con prefijo: `2007A&A...469L..43U` (`L43`–`L47`) y
`2006Vrabie` (GEOPHYSICS, `V133`–`V143` — una segunda familia que el issue no había visto).

**El efecto en el chequeo** (`contrast --validar`, misma bóveda, mismas notas):

| | antes | después |
|---|---|---|
| localizadores juzgados | 6339 | **6340** |
| en la página impresa | 3096 | 3096 |
| en el índice del PDF sin decirlo | 598 | **599** |
| MAL | 68 | **70** |
| no evaluables | 2573 | **2571** |

Los **3 hallazgos nuevos** son los de la fuente de Letters, que antes no era auditable: dos `p. 4`
donde la hoja imprime `L45` y un `p. 2` donde imprime `L44`. **Ninguna categoría perdió nada.**

## #495 · la exención de #437 se apagaba al cerrar bien la deuda de paginación (2026-09-20)

**Cómo apareció.** Cerrando la deuda de `_paginacion` en `Almagesto-Tesis` (285 notas, 10493 citas):
repaginar por relectura las 68 extracciones marcadas y pasarlas a `_repaginado` llevó
`contrast.py --validar` de **0 citas alteradas a 4** (rc 0 → **rc 1**), en 3 notas de concepto,
**sin que ninguna de esas notas ni ninguna de esas citas cambiara** (verificado con `git log -S`
sobre las notas y `git diff` sobre los JSON: las cadenas no se tocaron desde `5395ecc`).

| nota | fuente | dice la nota (y el `.txt` del documento EN DISCO) | dice la extracción |
|---|---|---|---|
| `concepts/instruments/harps-drs.md:681` | `2007A&A...468.1115L` | «falls **within** the gap» | «falls **in** the gap» |
| `concepts/methods/icasso.md:688` y `:782` | `2019AJ....158..161D` | «one of the **drivers**» | «one of the **driver**» |
| `concepts/methods/rv-doppler.md:129` | `2002A&A...388..632P` | «**a** precision on the fitted» | «**an** precision on the fitted» |

Los cuatro son copyedición preprint→publicado, o sea **la población exacta que #437 existe para no
acusar** (medida entonces en 23 pares), bloqueando a la nota correcta.

**El mecanismo.** `lib_quotes.extraction_depaginated` es la única puerta de la exención y preguntaba
**sólo por `_paginacion`**. El error de modelo: **repaginar actualiza los LOCALIZADORES, no la
transcripción.** La extracción es versionada y no regenerable (#311), así que después del repaginado
sigue describiendo el documento reemplazado exactamente como antes —su prosa es la que leyó del
preprint— pero la marca que lo decía se fue. La exención se apagaba justo cuando la deuda se cerraba
bien.

⚠ **Re-medido el 2026-09-20 sobre el vault de ese día**, con el fix del template contra la bóveda
real: **5** citas, no 4 (la bóveda siguió andando entre el reporte y el fix), y `contrast
--validar` pasa de **rc 1 a rc 0** con las 285 notas sin tocar.

**Lo que entró.** `REPLACED_DOC_MARKS = ("_paginacion", "_repaginado", "_repaginado_parcial")` y la
puerta mirando la familia. ⛔ **La marca de apertura sigue sola donde la pregunta es otra:** la
categoría de backlog del lint **cuenta la deuda**, y ahí `_paginacion` es lo correcto —repaginar la
cierra—; `replace_pdf` la **estampa**. Los dos leían el mismo campo para decidir cosas distintas, y
ésa es la razón de que la familia se declare en un solo lugar (entrada 495 de `portadores.yaml`).
La red es el par de tests de `test_lib_quotes.py`: con la marca nueva el veredicto sigue siendo
`extraccion_vieja` (hoy cae con la puerta vieja), y el control simétrico —el `.txt` del documento en
disco trayendo el arranque y siguiendo distinto— sigue devolviendo `alterada`, para que la familia
no sea un apagador.

## #492 · el localizador de página: la mitad más decidible del par, y nadie la miraba (2026-09-19)

**Cómo apareció.** Escribiendo un informe desde la bóveda (`Almagesto-Tesis#8`): la taxonomía de
Kairov 2017 estaba localizada en «p. 3» en `icasso.md` y el pasaje arranca en la p. 2. O sea, se
detectó **aguas abajo de todas las capas**: la ficha había pasado `audit-note` dos días antes,
`lint --cierre` rc 0, `contrast --validar` rc 0 y **239/239** pares `soportada`.

**Cómo se midió.** Cada cita `«…»` seguida de `(p. N)` se busca en el `.txt` de su fuente **partido
por form feed** (`extract_fulltext` deja uno por página, AUD-165) y el número impreso se deriva del
entero de cabecera/pie que crece de a uno.

| población | resultado |
|---|---|
| `icasso.md`, 190 localizadores con cita (revisado a mano) | **12 mal** (6 %) · **44** (23 %) en el ÍNDICE del PDF en vez de la impresa |
| toda la bóveda, 9 notas de entidad, 893 localizadores | 714 OK · **104** apuntan al documento REEMPLAZADO (`_paginacion`, 50 bibcodes: el 12 % del total) · 13 «mal» sin esa causa · 43 en libros (el offset no se deriva) · 19 no evaluables (matemática dentro de la cita) |

⚠ **Sólo `icasso` está revisado a mano.** Los 13 «mal» del resto pueden tener falsos positivos del
script de scratch —atribución del bibcode en bloques con varias citas: en `icasso`, ~la mitad de los
flags de la primera pasada eran eso—. Por eso la categoría **no mueve el rc**: `--validar` es
paso de cierre obligatorio (#323) y su población es la más grande de la bóveda.

**Las 44 no son un error de hecho.** Son **otra convención** —índice del PDF, no página impresa— y
eran **consistentes por extracción e inconsistentes por bóveda**: sólo tres papers (Meinecke 2002,
Remes 2011, Du 2014), o sea que cada extractor eligió una y el campo nunca dijo cuál. El número es
el que el consumidor **copia** a su `\citep[p.~N]`, así que citaría una página que el paper no
muestra.

⚠ **Este párrafo y el que sigue quedaron RETIRADOS por #500 (1.303.0, abajo):** el consumidor que
copia el número a su `\citep[p.~N]` no existe en el campo de la bóveda, así que la convención se
eligió para un uso que no ocurre. Se conservan porque son el razonamiento que hubo que medir para
desarmarlo.

**Lo que entró (1.289.0).** `cfg.quote_page_verdict` con cuatro estados y los dos que no son
hallazgo con su motivo (D-43) · `REGLA_LOCALIZADOR` fija la convención —página **impresa**, y el
índice se **declara** cuando el documento no tiene número— y viaja al prompt y al stub · el escritor
del hermano avisa cuando la página de la *Evidencia* difiere de la del cuerpo (el caso 1209/1210,
que estaba a la vista y no lo cruzaba nadie) · y `_LOC_PAGINA`, la segunda lectura de «qué es un
localizador», pasó a llamar a la única (#409: `tools/portadores.yaml`, entrada 492).

⛔ **El empate no se desempata.** Si dos offsets candidatos se repiten lo mismo, `printed_page_offset`
devuelve `None`: elegir sería inventar la convención que el chequeo existe para auditar, y sin
numeración derivable acertarle al índice puede ser coincidencia.

**Devuelto por el validador (2026-09-20, sobre el vault pre-fix `55c07ea`):** global 6335
localizadores · 819 índice sin decirlo · 678 MAL · 2502 no evaluables · 366 MAL nombrando
`_paginacion`. Los «12 de `icasso` como MAL» **no se reproducen: da 5** — seis de los 12 no tienen
cita textual (entre ellos el caso de `#8` que motivó todo) y quedan **fuera de alcance por
construcción**; de los 6 con cita: 4 detectados, 1 no evaluable correcto, 1 bajo `QUOTE_MIN`, 1
falso positivo. Y dos defectos con mecanismo leído en el código, ambos cerrados en **1.290.0**:

| | defecto | medido | salida |
|---|---|---|---|
| A | `page_locator_after` se quedaba con el **primero** de `(p. 9 y p. 6)`, y `pp. 179 y 190` ni era rango | 132 + 143 formas así → MAL sobre localizadores correctos | `page_locators_after` devuelve **todos**; la cita vale si está en cualquiera |
| B | **un solo offset** por `.txt`; en Comon–Jutten el desfasaje cambia por capítulo | +1 derivado → **94 MAL, los 94 falsos** (14 % de la categoría) | `printed_pages`: el número impreso se lee **donde cae la cita**, desambiguado por consecutividad con la vecina; el offset global es respaldo y se descarta si una página lo contradice |

Y la población fuera de alcance se **declara** en la línea de población («FUERA DE ALCANCE: sin
cita textual adyacente con la que ubicarlos»): un «0 MAL» no se lee como «todo mirado» (INV-40).

**Cierre del validador (v1.290.0 sobre el vault real):** `icasso` 4 MAL, los 4 verdaderos ·
Comon–Jutten **94 → 3** (dos plausibles para leer, uno un *título citado* y no una cita: falso por
clase) · global MAL 678 → **470**, impresa 2332 → 2620, fuera de alcance declarado 12008 · y **7
localizadores mal que la revisión a mano no había visto**, 6 corregidos. El séptimo es **#493**
(1.291.0): `2012Naik` «p. 10» → la p. 8 del PDF lleva «10» en la cabecera, las vecinas el título
corrido sin número —la consecutividad no confirma— y el offset global era `0` por coincidencia de
enteros que no son páginas. Dos salidas, sin adivinar: el número declarado **impreso como número de
página en la página hallada** gana a todo y se mira primero; y el offset global exige **secuencia**
(dos vecinas que lo den). ⚠ La primera versión (working tree, no commiteada) aceptaba **cualquier
entero del borde** y el validador la devolvió medida: 470 → 451 MAL, **19 flipeados a «impresa», 18
falsos** —el total del artículo en el pie de A&A (`A2, page 22 of 23`: 8 casos con «p. 23»/«p. 22»),
una fecha del pie (Cambiaso 2024, tapando 4 que 1.290 reportaba bien), un `4` suelto (Mayor 2009)—.
La regla que entró (`page_number_evidence`): la X de «page X of Y» · la línea que es **sólo** un
entero (el `'10'` de Naik) · el entero dentro de otra línea sólo por secuencia con la vecina · los
años, fuera. Naik entra; los 18 vuelven a MAL. ⚠ Y la secuencia **no rescata** el offset de Naik
—lo sostienen números de ecuación en páginas vecinas—: es la primera salida la que lo decide.

## 2026-08-25 · Extracción de τ Ceti (79 papers) — el fan-out con prompt escrito a mano

**Qué era.** Ingest completo de τ Ceti con `ingest-star`: 79 fulltexts, un subagente por paper. El
prompt de cada subagente lo escribió el agente orquestador **a mano**, que es lo que el skill
permitía en ese momento.

**Cómo re-medirlo.** Los 79 JSON de extracción quedaron fuera del repo (scratch). Lo reproducible es
el detector de maqueta (`measure_layout.py`, borrado en #629) y el conteo de campos sobre las notas de paper.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Valores extraídos en total | 1367 sobre 79 papers | — |
| Valores marcados **segunda mano** | 400 (29 %) | el mecanismo de error nº 1 de #103 (HD 40307: 3 casos), cazado en el origen |
| `.txt` que son **preprint** de arXiv | 71/79 (89 %) | el caveat de #57 es la **norma** del corpus, no la excepción |
| Extractores que redescubrieron solos el entrelazado de columnas (#44) | 54/79 (68 %) | auto-reportado; el detector marca 62/79 (78 %) |
| Extractores que redescubrieron el problema de grafía del sujeto | 23/79 (29 %) | el paper escribe «tau Cet» o sólo «HD 10700»; medido en un caso: `grep "Ceti"` da 1 de 11 hits |
| `.txt` con OCR o texto degradado | 25/79 (31 %) | — |
| Extracciones que declararon una discrepancia **interna** de la fuente | 13/79 (16 %) | el paper se contradice consigo mismo |
| Extracciones que declararon riesgo de fila/sujeto equivocado | 10/79 (12 %) | tablas multi-objeto |

**Qué cambió.** Las dos primeras filas de redescubrimiento son la evidencia de **INV-100**: las
reglas vivían en el skill y no en el prompt, y se caían en silencio en esa frontera. El prompt ahora
se genera (`scripts/extraction_prompt.py`).

⚠ **Esta corrida NO es una prueba del framework.** Prueba el framework *tal como lo recuerda el
agente*, que es otra cosa. Cualquier número de arriba mide la paráfrasis, no el skill.

## 2026-08-25 · ¿Los números de línea declarados apuntan a donde dicen?

**Cómo.** Para cada valor con nº de línea y con un token numérico distintivo, se busca ese token en
una ventana de ±2 líneas del `.txt`. Decidible sin ground truth.

| Celda | papers | valores chequeables | línea correcta |
|---|---:|---:|---:|
| A · prompt a mano, Opus | 8 | 52 | 42 (**80 %**) |
| B · prompt generado, Opus | 8 | 4 | 4 (100 %) |
| C · prompt generado, Haiku | 7 | 14 | 14 (100 %) |

⛔ **B y C no comparan con A.** La muestra (stride determinista sobre los 79) cayó casi entera en
papers instrumentales donde τ Ceti es estrella de calibración y casi no hay números propios: 4 y 14
valores chequeables contra 52. Con esa n no se distingue nada. Para que el A/B signifique algo hay
que re-correrlo sobre los papers con 15-25 valores.

⚠ **El primer medidor daba 36 % y estaba mal**: usaba `splitlines()`, que parte también en los form
feeds que `pdftotext` mete por página, así que sus números no eran los de `grep -n`. Es **la regla
que el propio prompt generado exige** («de `grep -n`, nunca de `splitlines()`»), violada en el código
que iba a juzgar si los demás la cumplían. Corregido a `split("\n")`: 36 % → 80 %.

## 2026-08-25 · A/B del prompt: ¿abre el PDF cuando el texto no alcanza?

El prompt generado dice «mirá las TABLAS, no sólo el texto» y «un `grep` vacío no prueba ausencia».
Eso es decidible: ¿el extractor abrió el PDF, o declaró el dato no verificable y siguió?

| Celda | papers | abrió el PDF / la imagen | declaró algo no verificable **sin** abrirlo |
|---|---:|---:|---:|
| A · a mano, Opus | 8 | 1 | 5 |
| B · generado, Opus | 8 | 2 | 2 |
| C · generado, Haiku | 7 | 0 | 0 |

**n = 8: es dirección, no significancia.** Lo que sí es concreto es la instancia: sobre
`1992PASP..104.1152B` (escaneo de ADS, OCR que perdió columnas de tabla), la celda A declaró
explícitamente que no se podía saber de qué referencia sale la Teff adoptada ni a qué estrella
corresponden los bloques de la Tabla 3; la celda B renderizó las páginas con `pdftoppm`, resolvió
**las dos** cosas, y encontró además un error de OCR material (el `.txt` dice «β Peg» donde el
impreso dice «ε Peg» — dos estrellas distintas de la misma tabla).

C no abrió ningún PDF y tampoco declaró nada como no verificable: no es que resolviera, es que no se
lo planteó.

## 2026-08-25 · Haiku en el fan-out de **extracción**

| | Opus | Haiku |
|---|---|---|
| Tiempo por paper | ~200–600 s | ~55–85 s |
| Salida | 5–25 valores, `regimen` largo, salvedades detalladas | 2–7 valores, `regimen` de una línea |
| Abrió PDFs cuando el texto falló | 2/8 | 0/7 |

⛔ **No hay ground truth para extracción**, así que esto NO dice quién tiene razón: sólo que Haiku
extrae menos y más corto. Un error de atribución concreto encontrado a mano: sobre
`2011A&A...525A.140D`, Haiku marcó los parámetros estelares de τ Ceti como «medido de asterosismología
HARPS» cuando el propio paper los atribuye a Sousa et al. (2008) — o sea, perdió la marca de segunda
mano que es el mecanismo de error nº 1 de #103.

**Pendiente y distinto:** Haiku en el fan-out de **`verify-citations`**, que sí tiene gate
(`bench_verify`: siembra citas falsas y mide el recall contra el 80 % medido con el modelo actual).
Ese experimento es decidible; éste no.

## 2026-08-25 · Quién encontró los bugs de esta tanda

Cuatro bugs de framework, **ninguno lo encontró la suite**:

| Bug | Lo encontró |
|---|---|
| El prompt del fan-out no era artefacto (INV-100) | medir la corrida de τ Ceti |
| El parser del contrato topaba en dos dígitos | el canario de trazabilidad, al agregar INV-100 |
| `mutar.py --diff` no ve archivos nuevos (INV-101) | leer la salida del gate y preguntar **sobre qué corrió** |
| Los patrones de tema perdían las siglas | ejercitar el camino `--theme`, que nadie usaba |

Más dos que salieron de correr contra el corpus real y no contra dobles (regla de método #1):
`Cet` matcheaba «Prin**cet**on» (verificado: la frontera saca el falso positivo y conserva los dos
hits buenos), y `tools/` estaba fuera del mapa de trazabilidad, así que una marca `@inv` en el propio
gate de mutación era invisible.

## 2026-08-25 · ¿Se puede cribar barato antes de extraer? — 2 modelos × 2 reglas

**Idea probada.** La extracción cuesta ~110k tokens por paper y 27 de 79 (τ Ceti) terminaron en
`no_sintetizado`. ¿Un agente barato, con sólo título, abstract y las líneas donde aparece el sujeto,
puede decidir cuáles no vale la pena leer entero?

**Etiqueta.** `no_sintetizado` en la nota del paper, escrita al cerrar cada ficha. Población: 96
papers extraídos (τ Ceti + HD 40307); 94 en el subconjunto común a las tres celdas.

| celda | caza tangenciales | **tira buenos** | acuerdo |
|---|---:|---:|---:|
| Haiku · «¿de qué trata el paper?» | 19/30 | 14/64 (21 %) | 73 % |
| Sonnet · «¿de qué trata el paper?» | 24/30 | **28/64 (43 %)** | 63 % |
| Haiku · «¿le atribuye algún valor medido?» | 12/30 | **1/64 (1 %)** | 79 % |

**Veredicto: no se adopta.** La versión segura (1 % de error caro) sólo caza 12 de 30 tangenciales,
o sea manda 81 de 94 al extractor igual, y los que ahorra son los papers más cortos — el ahorro real
es menor que el 14 % de conteo. No paga el riesgo de un paso que puede descartar una fuente **en
silencio**.

**El hallazgo que sí vale, y es transferible.** La regla pesa más que el modelo, y **el modelo más
capaz amplificó el error de la instrucción**: Sonnet aplicó la regla mala con más rigor que Haiku
—cazó más tangenciales— y por eso mismo descartó el doble de papers útiles (43 % contra 21 %). La
regla decía «si el sujeto es banco de prueba de un instrumento, es al pasar», y la premisa era falsa:
Coffinet 2019 usa τ Ceti para calibrar HARPS **y en el camino le mide diez señales**. Ser banco de
prueba y aportar dato propio no son excluyentes.

**Consecuencia operativa:** cuando un fan-out falla, la primera pregunta es si la regla está bien
planteada, no si el modelo alcanza. Subir de modelo con la pregunta equivocada empeora el resultado.

*Cobertura declarada:* tres agentes murieron por límite de gasto (Sonnet lote 00, regla B lotes 08 y
09) y no se relanzaron; los conteos salen del subconjunto común de 94, así que la comparación entre
celdas es pareja.

## 2026-08-25 (b) · Modelo chico como EXTRACTOR — 27 papers tangenciales de tau Ceti

**Idea probada.** La prueba pendiente n.º 1 de este mismo documento: que el modelo barato **extraiga**
los papers tangenciales en vez de decidir si se leen. Se corrió Haiku con el prompt canónico
(`extraction_prompt.py`, o sea reproducible) sobre los 27 papers con `no_sintetizado` de tau Ceti, y un
juez Sonnet por paper comparó contra la extracción Opus ya existente, arbitrando cada valor contra el
`.txt`.

| | Haiku vs Opus, 27 papers |
|---|---|
| Cobertura de valores | **108 / 344 = 31 %** |
| Suficiencia por paper | 2 suficiente · 15 parcial · **10 insuficiente** |
| Pérdidas juzgadas materiales | **85** |
| Valores que Haiku trajo y Opus no | 5 reales · **6 falsos** |
| Errores de anotación | 64 (9 línea, 9 segunda mano, 4 columna cruzada, 4 valor erróneo) |

**Veredicto: no se adopta, y la premisa que lo justificaba era falsa.** La prueba se anotó diciendo que
«el riesgo queda acotado por construcción, porque si extrae de menos en un paper tangencial es que
había poco que extraer». No: extrajo el 31 % y 85 de las pérdidas son materiales. **«Tangencial a la
estrella» no es «pobre»** — casi todos estos papers son `fundacional` de un método, y ahí vive su
aporte. Haiku conserva el dato trivial sobre la estrella y tira el método entero (`role: []`,
`methods: []`, ecuaciones, umbrales, régimen de validez).

**Y fabrica.** Seis valores falsos verificados contra la fuente: atribuyó a tau Ceti una propiedad de
HD 166620, inventó un jitter de 2,3 m/s multiplicando por un factor que el paper **divide**, inventó
barras de error que la tabla no trae, y llamó «α enhancement» a la microturbulencia. Para una bóveda
bibliográfica eso es peor que perder: un valor falso **con línea citada** pasa el lint.

*A favor, y medido:* en 5 casos Haiku fue **mejor** que Opus (decimales de una figura que Opus
redondeó, un rango de S/N que Opus leyó mal). El modelo chico no es ciego: es incompleto y a veces
inventivo.

### Lo que sí paga: Sonnet como extractor

Mismo prompt canónico, mismos papers, brazo de control Opus corrido en paralelo para separar el efecto
del modelo del efecto del prompt (el baseline viejo de tau Ceti es anterior a INV-100, o sea una
paráfrasis).

| | valores | 2.ª mano marcada | tokens | ×precio | **costo rel.** | wall-clock |
|---|---:|---:|---:|---:|---:|---:|
| Haiku | 18 (**33 %**) | 9 / 16 | 55 % | ÷5 | **11 %** | 19 % |
| **Sonnet** | 42 (**78 %**) | **16 / 16** | 88 % | ÷2,5 | **35 %** | 76 % |
| Opus (ref.) | 54 | 16 | 100 % | — | 100 % | 100 % |

Subconjunto común de 5 papers. Sonnet recupera **16 de 16** atribuciones de segunda mano, el mismo
número que Opus — la anotación que más caro sale perder, porque distingue «este paper lo midió» de
«lo copió de otro». En el paper más denso del lote (Jofré 2015, 4947 líneas) Sonnet sacó **27 valores
contra los 31 de Opus**; Haiku, 5, dos de ellos con columnas cruzadas.

**Los tokens no bajan** (88 % de los de Opus): el `.txt` a leer es el mismo. El ahorro es precio
unitario, no menos trabajo. En **tiempo** el ahorro es chico (76 %): si el cuello es la espera, la
palanca es paralelizar (#104), no cambiar de modelo.

*Cobertura declarada:* n = 5 papers, una sola corrida por celda, todos de una misma estrella. Alcanza
para decidir probar, no para publicar el número.

## 2026-08-25 (c) · A/B de prompts: las reglas de anotación de #103 no mueven la aguja

**Idea probada.** La prueba pendiente n.º 4: el prompt canónico contra el mismo **sin los cuatro
bullets de #103** (n.º de línea, régimen, tiempo verbal literal, segunda mano). El schema JSON queda
**idéntico** en las dos ramas, así que mide exactamente lo que #103 agregó sobre lo que el schema ya
nombra. 2 modelos × 2 prompts × 5 papers, esta vez sobre los papers **con contenido** (14-31 valores),
que es el recorte que la prueba n.º 4 pedía.

| celda | valores | c/línea | c/régimen | c/2.ª mano |
|---|---:|---:|---:|---:|
| Haiku · canónico | 15 | 100 % | 100 % | 20 % |
| Haiku · sin reglas | 15 | 100 % | 100 % | 7 % |
| Sonnet · canónico | 49 | 100 % | 100 % | 49 % |
| Sonnet · sin reglas | 46 | 100 % | 98 % | 54 % |

**Veredicto: nulo — no se toca `extraction_prompt.py`.** Sacar los cuatro bullets no cambió línea ni
régimen (100 % en las cuatro celdas, salvo un 98 % en una), **porque el schema ya nombra esos campos y
eso alcanza**. La única diferencia es segunda mano (Haiku 20 % → 7 %), pero **Sonnet fue en la
dirección contraria** (49 % → 54 %): es ruido, no señal. El caso más nítido es el paper más denso
(Jofré, 4947 líneas): Sonnet sacó **27 valores con las reglas y 27 sin ellas** — idéntico.

**La consecuencia es de método:** para una anotación que el schema puede nombrar como campo, más prosa
en el prompt no agrega nada. La palanca es la misma que ya funciona para línea y régimen — **hacer el
campo obligatorio y chequearlo**, o sea un detector, no una instrucción. Coincide con lo ya medido
(RSOS 2025): pedir precisión en el prompt no mejora, y a veces empeora.

*Cobertura declarada:* grilla **completa**, 5 papers × 4 celdas, una sola corrida por celda. La columna
Opus de esa tabla existe sólo para Jofré (el brazo de control se corrió sobre otros 6 papers, y Jofré es
el único solapado): ahí Opus sacó 31, Sonnet 27 (**87 %**) y Haiku 5 (**16 %**). No comparar el total de
49 de Sonnet contra ese 31 — son poblaciones distintas.

## 2026-08-28 · `.txt` vs PDF como fuente de extracción (#205)

**Qué era.** Dos papers extraídos dos veces por subagentes independientes, uno leyendo sólo el
`.txt` y el otro sólo el PDF (`Read` lo rasteriza). Decidió retirar la rama "leer el `.txt` y
escalar al PDF si un detector lo dice" y hacer del PDF la única fuente de lectura.

| paper | vía | tokens | tiempo | tools |
|---|---|---|---|---|
| `1998Cichocki` (17 pg, capa rota) | `.txt` | 107.459 | 187 s | 8 |
| | **PDF** | **98.415** | **125 s** | **3** |
| `2005Hyvarinen` (11 pg, capa limpia) | `.txt` | 96.967 | 146 s | 6 |
| | **PDF** | **94.574** | **92 s** | **2** |

El PDF gana en los cuatro ejes en los dos casos — el costo lo domina el razonamiento y la salida,
no el input. Y el paper "limpio" tampoco estaba limpio: con los tres chequeos de calidad en verde,
su `.txt` había perdido el radical `√` (sale como una `r` suelta), la prima de `p′` (como `p0`),
superíndices de transpuesta y un subíndice que hace leer una autocovarianza como una inversa (#194).

⚠ **n = 2, y los dos densos en matemática.** Lo defendible en costo es *«comparable, no 10× más
caro»*; lo grande y consistente es el **tiempo** (−34 % y −37 %). Consecuencias: #205 (la fuente es
el PDF, el `.txt` es el índice), retiro de `symbols_lost`/`fulltext_layout` (#193/#194 — los
detectores no discriminaban), y la regla de modalidad: un modelo chico leyendo el PDF recupera lo
mismo que uno grande leyendo el `.txt` roto — es cuestión de **modalidad, no de modelo**.

## 2026-08-27/28 · El dato que vive en una imagen (#195) y el `|` que parte la fila (#240)

Dos mediciones sobre el mismo tema real (65 vistas), las dos movieron reglas — más una tercera
(#281, 2026-08-30) sobre otra bóveda, que extiende la primera:

- **29 de 65 vistas (45 %)** declaran datos que existen sólo en figuras o tablas-imagen: casi la
  mitad del corpus tiene información que ninguna búsqueda sobre el `.txt` puede encontrar. La regla
  dura cubría sólo ecuaciones → desde 1.71.0 `extraction_prompt._media_note` trata los tres casos
  (tabla extraída como texto / tabla-imagen / figura como lectura de gráfico con `≈`, figura y
  página).
- **Tres lecturas «irreconciliables» eran tres contornos de la MISMA figura (#281).** La Fig. H.2
  de `2023A&A...680A..64D` es un mapa de contornos de probabilidad de detección (0 / 10 / 50 / 68 /
  90 / 100 %); la banda de 30-50 M_J se leyó como 2-3 UA, 1,8-4 UA y 3,5-6 UA — los contornos del
  **10, 50 y 90 %**. #195 asume que una figura es una **curva**, donde «el valor a x» está
  definido; en un **campo** (contornos, mapa de color, densidad) no lo está sin nombrar el nivel, y
  dos lectores honestos devuelven números distintos sin que ninguno se equivoque. El costo no fue
  un número mal copiado: fue **declarar un hueco que no existía** — la ficha dijo «el corpus no
  puede responder esto» y el corpus sí podía, con más precisión que la que la ficha pedía. La regla
  (extensión de #195, no reemplazo) vive en `extraction_prompt._media_note` —el nivel es parte del
  localizador (`Fig. N, p. M, contorno del X %`) y dos lecturas que no reconcilian apuntan **primero
  a figura subespecificada**, no a dato ilegible— y en el frente 1 de `audit-note`, donde la
  bifurcación *omisión de la síntesis / hueco real* pasó a tener tres ramas.
- **19 filas en 13 notas** tenían un `|` crudo en la prosa que va a una celda: la fila se parte, las
  celdas de más no se renderizan y una afirmación citada **y verificada** queda invisible mientras
  el lint sigue contando su fila. La regla (INV-99) existía y vivía sólo en el skill
  `verify-citations`, para la otra tabla → hoy escapa `lib_config.escape_cell` en el cosechador
  (único punto de escritura): `\|` fuera de la matemática, `\vert` adentro — escapar a ciegas
  convierte 19 filas invisibles en 19 fórmulas equivocadas, que es peor (la fila invisible se nota,
  la fórmula alterada no).

## Próximas pruebas (anotadas, no corridas)

Salen de lo medido arriba y están ordenadas por lo que cuestan. Las pruebas 1 y 4 de la lista anterior
**ya se corrieron** el 2026-08-25 (ver los bloques (b) y (c)); las dos dieron negativo, y lo que salió
a favor —Sonnet como extractor— quedó medido pero con n = 5.

1. **`verify-citations` acotado sobre τ Ceti.** La ficha tiene 145 pares en 52 fuentes; las 6 fuentes
   que sostienen las disputas y el inventario concentran 61 pares — ~1/8 del fan-out completo. Es lo
   único que le falta a τ Ceti para cerrar (`lint --cierre` está en 1 sólo por eso).
2. **Haiku en el fan-out de `verify-citations`.** Éste **sí** tiene gate: `bench_verify seed` +
   `score` siembra citas falsas deterministas y mide el recall contra el 80 % medido con el modelo
   actual. Es el único experimento de modelo de esta lista que es decidible sin juez.
3. **Confirmar Sonnet como extractor sin pagar otro barrido.** El bloque (b) mide n = 5 sobre una sola
   estrella. El gate barato **no** es repetir el experimento: es correr el **próximo ingest real** con
   Sonnet en el paso 3 y comparar su salida de `lint` y de `verify-citations` contra los números ya
   pagados de HD 40307 (72 pares / 16 fuentes → 70 soportada, 2 no-soportada, 0 contradice). Si el
   perfil de fallas no se mueve, el cambio se sostiene; si aparecen no-soportadas nuevas, se revierte.
   Costo incremental: cero — ese ingest hay que correrlo igual.
4. **Dos pasadas sobre el paper denso.** Idea del usuario, sin medir: si el modo de falla de Sonnet es
   cobertura y no invención (que es lo que mostró el bloque (b): 0 valores falsos en los papers donde
   hubo juez), entonces en un `.txt` grande dos corridas de Sonnet podrían cubrir más que una de Opus
   y seguir costando menos (2 × 35 % = 70 %). **No probado**, y con un supuesto fuerte: que las dos
   corridas se pierdan cosas **distintas**. Si se pierden las mismas, la segunda pasada no compra nada.
5. **Auditoría adversaria del diff de esta sesión.** Toca dos redes del propio framework (el gate de
   mutación y el mapa de trazabilidad), o sea código que después juzga a todo lo demás.

### Deuda declarada, no resuelta

- ⛔ **Falso negativo del `grep` que genera `extraction_prompt.py`.** El patrón `\bCet` **no matchea
  `tauCet` pegado**, que es como los PDFs escriben el nombre en las filas de tabla — no hay borde de
  palabra entre `tau` y `Cet`. Medido en Jofré 2015: las 21 filas de τ Cet de las Tablas A.1-A.10 y
  B.1-B.10 son invisibles a los siete patrones que el contrato manda correr, y ahí vive **todo** el
  contenido cuantitativo del paper. Lo detectaron por su cuenta dos extractores (Opus y Sonnet)
  re-corriendo el grep sin `\b`. Es un defecto de `_anclado()` y aplica a cualquier estrella cuyo
  nombre se pegue al prefijo en una tabla. La frontera existe por INV-100 (sin ella `Cet` matchea
  «Princeton»), así que el arreglo no es sacarla: es emitir **las dos** variantes, anclada y pegada.
- **`tools/mutar.py` nunca se muta a sí mismo**: `archivos_del_diff` filtra por `scripts/`. El código
  que decide qué se muta es el único que no se muta.
- ~~**La población del ratchet de mutación son 338 medidas + 5 contadas sin barrer**: el `--todo` no
  se re-corrió.~~ **Saldada**: `tools/mutacion-ratchet.yaml` declara hoy `medido_en: 2026-08-27`,
  alcance *«TODO `scripts/` — 416 funciones, barrido completo (`--todo --ratchet`)»* y `techo: 3`.
  ⚠ Lo que **no** se puede re-medir es si 338+5 y 416 son el mismo universo contado distinto o dos
  universos: son mediciones de árboles distintos y la regla es declarar la discrepancia (método #5).
  ⚠ Y desde el 2026-08-27 el gate **no corre solo** (ver la cadencia en `CLAUDE.md`), así que el
  ratchet envejece por decisión declarada, no por olvido.
- **La corrida de τ Ceti no prueba el framework** sino la paráfrasis que el agente hizo de él. Desde
  INV-100 el paso 3 es reproducible; antes no lo era, así que no hay línea de base con la que
  comparar. Los bloques (b) y (c) del 2026-08-25 **sí** usan el prompt canónico en las dos ramas, así
  que esa deuda queda saldada para esas dos mediciones y sigue abierta para el baseline Opus original.

## Recorte de `CLAUDE.md`, pasada 2 (2026-08-30) — el postmortem que salió de la sección de curación

Movido acá al aplicar la regla de escritura del ratchet (`tools/doc-size-ratchet.yaml`): la regla y
su ancla quedan en `CLAUDE.md`; el caso medido vive donde se lo puede consultar.

- **#217 / #215 — por qué `drop_core` re-apunta `pdf:`/`fulltext:` él mismo.** Antes de #215 el
  drift ficha↔disco se curaba solo en el próximo `make_notes`. El fix de #215 filtra los dropeados
  **antes** de escribir notas —correcto: no queremos resucitar el dropeado— así que esas notas ya no
  vuelven a pasar por el re-estampado y el drift pasó de transitorio a **permanente**. No es un
  argumento contra #215: la limpieza la tiene que hacer quien borró, que es el único que sabe qué
  borró. La categoría *«vista fechada sin fuente en disco»* existe porque ninguna otra red lo ve: el
  ancla de fuente (D-20) no se entera —el archivo no cambió, **desapareció**— y `## Citas no
  verificables` mira los bibcodes citados desde conceptos/queries, no los pares ya verificados de
  una ficha. Es agudo en la rama «la nota se conserva porque el paper pertenece a **otro sujeto**»,
  donde el paper sí puede estar citado en la ficha de esa entidad.
  ⚠ Hasta 1.73.0 `CLAUDE.md` decía sólo *«la nota no se borra sola»*, que describe **una** de las
  dos ramas: la doc callaba un borrado irreversible.
- **#266 — el `via` equivocado en la doc.** Hasta 1.103.x `CLAUDE.md` enunciaba **un solo**
  vocabulario debajo de una tabla que muestra los dos, así que mandaba escribir
  `via: descubrimiento` en `extra_core` — que el loader rechaza duro. Es exactamente el defecto que
  #162 cerró en el `help=` de la CLI, sobreviviendo en la fuente que un agente lee **antes** de
  editar `stars.yaml` a mano.
- **#206 — por qué `via` en `sources:` es binario.** Hasta 1.72.0 existió `reporte` para el caso de
  la lista de papers traída por el usuario, y partir esa categoría hacía que el campo dejara de
  contestar su propia pregunta: había que **sumar dos casilleros** para saber cuántos papers
  entraron por decisión humana.
- **#111 — el cuadrante mudo, medido.** Sobre una bóveda real: los 40 papers que tenía y una bóveda
  nueva no, **entraron los 40 a mano**, y su config no permitía saber cuáles había pedido el
  usuario. Y sin la salida hacia la ingesta (`triage --accept-source`) el descubrimiento se cortaba
  en el hallazgo: proponía el paper y bajarlo quedaba como trabajo manual — que es exactamente por
  qué una bóveda con búsqueda peor puede terminar con más papers que una con búsqueda mejor.

## 2026-08-30 · Descubrimiento de un tema de método que cruza disciplinas (#290/#293/#294)

**Qué era.** Primera cascada de un tema nuevo (`ica-ruido`: ICA ruidosa + blanqueo heterocedástico)
en una bóveda real, contra un **gold standard de 25 papers** curados a mano en otra bóveda.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Recuperación de la cascada con `topic:` escalar y 8 `seed_terms` | **15/25** | 1141 registros tras dedup |
| De los 15 recuperados, por backend | openalex 11 · arxiv 2 · ads 2 | consistente con el 8/8 de #104 |
| De los 10 perdidos, misma familia (blanqueo heterocedástico) | **6** | repartida en **5 topics** de OpenAlex |
| Perdidos **sólo** por el techo de 200 del slice | **2** | están en OpenAlex, con el topic correcto, fuera del top 200 por citas |
| `heteropca` / `heteroskedastic` / `dyson` / `alpcah` en los 1242 registros | **0 hits** | no es ranking ni truncamiento: no entran al universo |

**El eje que decide.** El valor del filtro por topic **escala con la ambigüedad del término**: en
`meta.count` sin filtro, `HeteroPCA` tiene **9** works en todo OpenAlex (∩ topic: 4), `heteroskedastic
PCA` **79** (8), `quasi-whitening` **103** (15) — ahí el filtro sólo puede sacar señal —, mientras
`matrix denoising` tiene **4823**, `weighted PCA` **6790** y `gaussian moments` **13.396**, donde es
lo que hace usable el ranking. De ahí que se **mida por término** en vez de aplicarlo a ciegas.

⚠ **Salvedad de la primera fila:** el mismo trabajo cae en topics distintos según sea preprint o
publicado, así que «5 topics para una familia» describe la taxonomía tal como está, no un error de
declaración.

**Qué cambió.** `topic:` acepta lista (OR); el slice pagina hasta `rows_por_termino`, que pasa a ser
campo del tema y flag; el filtro por término se decide con el conteo y se declara; `--topics`
distingue su vacío de su fallo.

## 2026-08-30 · Tanda del carril de lente y schema (#289/#291/#292/#295/#296/#297)

| Qué se midió | Número | Salvedad |
|---|---|---|
| Universo de la query de un tema de método, con y sin `fq=database:astronomy` | **306 → 6946** (22,7×) | `title:"noisy ICA"` da **0** con el fq y 12 sin él (#295) |
| Gold standard del tema alcanzable por la mitad ADS, con fq / sin fq | **4/10 → 10/10** | verificado término por término: no es problema de la query |
| No-core del probe de un tema, por motivo | **261** sin la faceta propia · **32** pasan la faceta y mueren en la puerta · 10 doctype | los dos primeros piden acciones **opuestas** (#289) |
| Papers que el tema existía para capturar, dentro de esos 32 | **2** | `2012PASP..124.1015B`, `2015MNRAS.446.3545D` |
| Alternativas de la faceta de un tema real | **27**, una con población **cero** y una duplicada | `non-?gaussianity matrix`: 0 archivos con la frase, **29** con `non-gaussianity` (#291) |
| `#N` del repo contrastados contra los issues de GitHub | **247** distintas, **1** colgada | la colisión de #288 ocurrió **en vivo** (#292) |
| `pdf_source` sobre las notas de paper de una bóveda | 85 `eprint` · 50 ausente · 1 `ads` · **2 con prosa** | el `eprint` es la exención que apaga el chequeo de cita textual (#296) ⚠ corregido 2026-09-03 (#363): la MEDICIÓN sigue valiendo, su justificación no — la exención se retiró en 1.111.0 (#275) y #296 la re-afirmó el mismo día |
| Notas `eprint` y pasadas de red registradas | **85/138 (62 %)** · `_red.yaml` **no existe** | ninguna de las seis caducidades estaba chequeada (#297) |

⚠ **Salvedad transversal:** todas salen de **una** bóveda (`Almagesto-Tesis`, 2026-08-30) y de un
solo tema de método. Lo que sostienen es que el modo de falla **existe y es alcanzable**, no una
frecuencia poblacional.

## 2026-08-30 · Segunda tanda de la auditoría (#298–#304)

| Qué se midió | Número | Salvedad |
|---|---|---|
| Población real del detector de versiones | **3 de 138 notas** (2 %) | 79 tienen `arxiv_id`; sólo 3 tienen bibcode **de eprint**, que es su filtro correcto por contrato (D-19 es sobre identidad) |
| Notas con `pdf_source: eprint` | 85 de 138 (62 %) | de ésas, **82 con bibcode publicado**: leen el preprint sin problema de identidad, o sea invisibles para D-19 |
| Fuentes off-ADS con `pdf:` repuntado tras una ingesta real | **0 de 8** | la conducta (proponer y parar) es correcta; la doc prometía lo contrario en dos lugares |
| PDFs rescatados a mano que quedaron linkeados en la nota | **0 de 4** | `pdf:` se escribía sólo al crear el stub; el lint imprimía la ruta exacta y ningún comando la aplicaba |
| Core de un tema **sin puerta registrada** | **12 de 15** | 8 con `via: manual` (hardcodeado) y 4 con `via: usuario` (de la config), reparto decidido por si ADS devolvió el bibcode |
| Roll-up de un concepto cerrado: promesa vs síntesis | **89 papers · 30 citados** | 32 con vista fechada → **57 reclamados y sin leer**, indistinguibles entre sí sin la columna `Estado` |
| Aristas del grafo que salen de `index.md` + `log.md` | **7 %** (65 de ~1000) | 50 de las 54 del índice apuntan a papers, y su sentido es «está en el top 50 por citas» |
| `STATUS.md` de una bóveda real | **537 líneas**, 12 encabezados fechados, **4** listas de próximos pasos | una de las cuatro contradice un estado posterior del mismo archivo |

⚠ **Salvedad transversal:** todo sale de la misma bóveda (`Almagesto-Tesis`, 2026-08-30). Sostienen
que el modo de falla existe y es alcanzable, no una frecuencia poblacional.

## 2026-08-30 · Tercera tanda: la lente de lectura y las dos resoluciones (#305–#308)

| Qué se midió | Número | Salvedad |
|---|---|---|
| Papers de un tema con el PDF **sólo bajo otro slug** | **7 de 31** | el prompt mandaba `fuente: abstract` sobre los 7; son el núcleo fundacional del tema y dos libros de 500+ páginas |
| Cosechas donde `merge_frontmatter_list` rechazó una lista flow **multilínea** | **1 de 31** | lo perdido fue `weighted PCA`, alias del tema: el único `methods` con destino en el roll-up |
| Ejes globales contestados en un tema de método (32 extracciones) | `method` 32 · `ml` 30 · `simulation` 28 · `detection` 16 · `rv`/`activity`/`planet`/`discovery` **7** | los mismos 7: las únicas fuentes astro del corpus |
| Ejes que el tema necesitaba y se preguntaron | **0** | aparecieron igual en `aporte`, desordenados y sin clave con la que compararlos |

⚠ Dos de los 7 del primer caso los detectaron **subagentes que desobedecieron el prompt** y fueron a
buscar el PDF igual, verificándolo con las funciones del propio framework. Que acertaran es suerte,
no red: un extractor obediente habría entregado 7 vistas `fuente: abstract` sobre papers con el PDF
en disco, y ninguna capa aguas abajo lo habría marcado.

## 2026-08-30 · El ciclo de la lente, medido sobre una ingesta completa (#310)

**Qué era.** Ingesta del tema `ica-ruido` (ICA con ruido + blanqueo heterocedástico) en
`Almagesto-Tesis`: 32 extracciones, corpus mixto estadística/signal-processing con minoría astro.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Alias pegados a la lente de sujeto en la primera pasada | **14** | amplia para que entren las dos mitades del campo, enfocada para que ninguna vista sea un resumen |
| Papers que **no mencionan ICA ni una vez** | **10 de 32** | las dos mitades del tema no se citan entre sí: el puente lo hace el lector, así que toda afirmación que lo cruce es `inferencia` |
| Ejes producidos por el contraste cross-paper | **6 ejes · 43 filas** | **ninguno** declarado antes de leer |
| Posturas incompatibles sobre el supuesto más básico del modelo | **4** | Σ conocida / desconocida-se-evita / desconocida-se-estima / conocida por dato |
| Objetos distintos nombrados por el mismo término del tema | **5** | por muestra, por coordenada, por dato, doble, y ARCH en el tiempo |
| Ejes globales que 25 de 32 papers no podían contestar | **4 de 8** | `rv`, `activity`, `planet`, `discovery`: poblados sólo en los 7 papers astro |

**Los dos hallazgos que la lente libre habilitó** —y que con ejes declarados de antemano se habrían
perdido, porque las celdas habrían vuelto contestadas—: (a) que las dos mitades del campo no se
citan entre sí; (b) que la *«heteroscedasticity»* de uno de los papers es varianza condicional
**ARCH en el tiempo**, no ruido entre canales — polisemia **dentro** del propio tema.

**Qué cambió.** Los ejes pasan a ser del tema (#307), la segunda lectura se puede pedir (#308), y el
ciclo completo queda escrito con su invariante de procedencia (INV-146): toda vista declara los ejes
vigentes al leerla, así que cambiar los ejes produce un **diff computable** y no una
re-interpretación silenciosa.

## 2026-08-30 · Los dos artefactos que el framework declaraba descartables (#311, #312)

| Qué se midió | Número | Salvedad |
|---|---|---|
| Extracciones de un tema, en `build/` | **33** · 988 KB · ~680 valores con localizador | costaron ~**4,9 M tokens** de subagente leyendo PDFs |
| De ésas, versionadas (`git ls-files build/`) | **0** | `build/` es scratch por `.gitignore`: no viajaban a ninguna otra máquina |
| Libros cuyo `alcance` se amplió en `themes.yaml` | **2** | la nota siguió declarando el alcance viejo: ningún backfill lo re-estampa |
| Valores nuevos que la re-lectura extrajo de capítulos «fuera de alcance» | **37** | la nota los publicaba en su vista mientras afirmaba que no entraban |

**Qué cambió.** Las extracciones pasan a `vault/raw/extraccion/<slug>/` (versionadas, con migrador y
detector bloqueante); `alcance`/`unidad_cita` se re-estampan desde la config
(`--restamp-alcance`) y el lint reporta el desfasaje. ⚠ Lo que **no** se hizo, anotado en #312: que
`vistas[]` registre bajo qué **alcance** se leyó, que es lo que haría computable el delta *«esta
vista es incompleta respecto del alcance vigente»* — hoy `lente` guarda los ejes y no el alcance.

## 2026-08-30 · La cascada de adquisición sin arXiv (#313)

| Qué se midió | Número | Salvedad |
|---|---|---|
| Fuentes `pending: paywall` de la bóveda | **2** | es la **población entera** de pendientes, no una muestra |
| De ésas, obtenibles | **2 de 2** | una en la biblioteca del usuario; la otra en arXiv (`2303.16535v2`, mismo título y mismos tres autores, verificado abriendo el PDF) |
| `grep -ci arxiv` sobre `resolve_pdf` | **0** | en un repo con `search_arxiv.py`, `fetch_arxiv.py`, y `fetch_pdf` probando `EPRINT_PDF` **primero** en el carril ADS |

⚠ **n=2 es chico y el 2 de 2 no es estadística**: lo que sostiene es que el modo de falla es
**sistemático** —hay un depósito entero que la cascada no miraba— y que el motivo escrito en el
registro (*«OpenAlex/Unpaywall no resolvió copia libre»*) era cierto y engañoso a la vez: describía
lo que se consultó, no lo que hay.

**Qué cambió.** Tercera rama (arXiv por **título exacto**, nunca aproximado), la procedencia en el
motivo —un eprint no es la versión publicada, y eso decide cómo se citan sus números (#57)— y el
mensaje de cierre enumerando lo consultado. Se mantiene la doctrina: **propone y para**.

## 2026-08-30 · El paso sin herramienta, y contra qué se decide una cita (#314–#317)

**Qué era.** Síntesis del concepto de un tema de 32 papers, escrita desde un digest ad-hoc de las
extracciones (`valor[:200]`, `regimen[:150]`), y su verificación posterior.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Pares verificados | 139 | `soportada` 115 · `contradice` 12 · `no-soportada` 8 · sobregeneraliza 40 |
| **Citas fabricadas** | **2** | las dos en el **carácter exacto** donde el digest cortó; los JSON tenían la frase entera (354 y 326 caracteres) |
| **Atribuciones colectivas falsas** | **6** | de agrupar varios bibcodes bajo una glosa compartida |
| Filas del inventario con cita, y con ≥2 bibcodes | 61 · 8 | contra 11 · 0 en el hub escrito paper por paper |
| Señal del chequeo de cita verbatim contra el `.txt` | **2 de 17** (11 %) en un concepto · **0 de 35** en otro | los otros son citas correctas que el `.txt` degradado no contiene |
| De los 35 del hub, por causa | 21 `.txt` degradado · **12 atribución por bloque** · 2 limpias | las 12 en **cuatro líneas** que atribuyen bien en prosa |
| Control: nota escrita paper por paper | **0 defectos reales** sobre 35 citas re-verificadas contra el PDF | |

⚠ **El defecto vivía sólo en la nota del concepto**: el PDF, el JSON de extracción y las 32 notas de
paper estaban bien. Es decir, falló **el único eslabón de la cadena sin herramienta**.

**Qué cambió.** `scripts/contrast.py` (nunca trunca una cita, agrupa por campo, arrastra la
procedencia, una fila = una fuente, y `--validar` cruza la nota contra las extracciones); el chequeo
del lint decide contra la extracción antes que contra el `.txt` y prueba cada cita contra **su**
fuente; y la regla queda escrita: *la cita se copia entera o se parafrasea sin comillas*.

## 2026-08-30 · Revisión de cierre de la propia tanda (#318–#320)

La otra instancia auditó el commit `789a49c` (v1.130.0) y encontró tres cosas **en el trabajo recién
hecho**, que es exactamente para lo que sirve una revisión de cierre:

| hallazgo | qué era |
|---|---|
| **#318** | el **gate** que #315 §2 y #317 §6 pedían con las mismas palabras quedó sin implementar: la categoría limpia seguía en backlog, así que una operación que fabricó una cita textual cerraba en verde |
| **#319** | `s[:12] if len(s) <= 12 else s` — las dos ramas dan lo mismo: una regla a medio escribir que **ningún test podía matar**, porque no decidía nada |
| **#320** | `extraction_texts` sin memoizar, en un chequeo que corre **por cita**: la misma asimetría que #275 arregló en la función de al lado, agravada porque esta tanda movió `_sources_for` al loop |

⚠ Los tres son de la clase que el barrido de mutación **no** ve: un gate que falta, una expresión
que no decide, y un costo. Ninguno rompe un test — y por eso hacía falta que alguien leyera el
commit.

## 2026-08-30 · El gate de #318, aplicado a una bóveda real (#321)

Corrida de v1.132.0 sobre `Almagesto-Tesis` tras `--migrate-extracciones`: 122 extracciones, 135
citas con fuente chequeable, **32 hits** de `cita_inventada`. Clasificados volviendo a la nota (no al
reporte):

| clase | n | veredicto |
|---|---|---|
| la frase está verbatim en la extracción de **otro** bibcode | **6** | verdadero — error de atribución |
| coincide el arranque y **diverge la cola** | **6** | verdadero — el patrón de #314 |
| no está en ninguna extracción | **20** | **mezclado**: paráfrasis entrecomilladas (verdadero) y citas legítimas leídas del PDF (falso) |

⛔ Entre los 20 estaba una cita que **#315 usa como ejemplo de cita correcta**, confirmada verbatim
contra el PDF por el fan-out. La premisa del gate —*«si no está en el JSON, la fabricó el
sintetizador»*— sólo valdría si la extracción contuviera toda frase citable del paper, y es una
transcripción **selectiva y lenteada** (#188) sobre un corpus que se cita **del PDF** (#205).

⚠ **Nota de método**: el reporte trunca el extracto a 70 caracteres (#226), así que clasificar desde
el reporte da un resultado falso — la primera pasada de esta medición se equivocó por eso.

**Qué cambió.** El gate bloquea sólo con **evidencia positiva** (la frase bajo otro bibcode, o el
prefijo largo con la cola divergente); el silencio de la extracción baja a backlog con su propio
mensaje. Doctrina: **evidencia positiva bloquea, el silencio se declara** (D-43).

## 2026-08-30 · Las 12 verdaderas eran de COPIADO, y el control no tenía momento (#322/#323)

Misma corrida que arriba, releída por su **causa** en vez de por su clase. Los 12 verdaderos
positivos se reparten en dos, y las dos son la misma operación:

| causa | n | qué pasó materialmente |
|---|---|---|
| atribución movida | 6 | la frase de un paper quedó bajo el `[[bibcode]]` de otro |
| cola alterada | 6 | el arranque coincide y el final no: se completó al re-escribir |

⛔ **Ninguno es un error de comprensión.** Los 12 son errores de **mover una cadena de un archivo a
otro** — la clase de tarea que un script hace perfecto y un LLM mal. El paso que los produce estaba
en el propio diseño: `--filas` emitía un **esqueleto** y el sintetizador tipeaba la cita adentro.
**Qué cambió (#322):** la fila sale con la cita ya adentro (cadena del JSON, su `[[bibcode]]`, su
localizador, escapada con `escape_cell`); el sintetizador escribe **la glosa** y elige qué filas
entran.

**Y el control existía sin momento (#323).** `--validar` hacía exactamente la comparación decisiva,
pero tomaba una nota por vez y **ningún skill lo nombraba**: la nota que produjo toda esta serie
cerró con `verify-citations` completo y `lint --cierre` en 0 **con las 12 citas adentro**. La
comparación que las cazaba en segundos estaba escrita y no se corrió, porque nada decía que había
que correrla — *una capacidad sin momento de ejecución no es un control*. Hoy hay barrido
(`--validar`, con población declarada, no-evaluables declarados y exit ≠ 0) y los cuatro skills
que escriben prosa citada lo corren **antes** del fan-out: el `grep` cuesta segundos y el verify son
N subagentes leyendo PDFs (#315).

## 2026-08-30 · La misma regla, dos implementaciones, y ya divergían (#324)

Verificación de #321–#323 sobre `Almagesto-Tesis` (v1.134.0, 163 notas, 2232 citas). El fix de #321
queda confirmado: **32 → 12 hallazgos**, y los 12 coinciden con la clasificación independiente. Lo
que apareció es que `lint.collect` y `contrast.validar` decidían lo mismo con código separado y
daban **12 y 13** sobre el mismo corpus el mismo día.

El de más era un falso positivo:

```
hd_40307 L602: «only available in electronic form at the CDS» está verbatim en la extracción de
2009A&A...497..563N, no en la de 2016A&A...585A.134D: atribuida a la fuente equivocada
```

| | en su `.txt` | en su extracción |
|---|---|---|
| `2016A&A...585A.134D` (el que la nota cita) | **True** | False |
| `2009A&A...497..563N` (el que `contrast` proponía) | False | True |

**La cita es correcta**: está verbatim en el `.txt` del paper que la nota cita. Lo que pasa es que la
extracción —selectiva y lenteada (#188)— no la transcribió, y la frase es *boilerplate* de A&A que
aparece en varios papers del corpus. El lint no la marcaba porque prueba contra el `.txt` de la
fuente citada **primero**; `contrast` iba derecho a comparar extracciones.

⛔ Es **la misma forma de error que #321 acababa de arreglar** —juzgar contra un artefacto que no
contiene lo que se le pregunta— desplazada del lint a la herramienta, y pega más fuerte ahí: desde
#323 `--validar` es paso de cierre obligatorio con exit ≠ 0, así que un falso positivo **frena
operaciones**. El boilerplate compartido (CDS, agradecimientos, descripción de instrumento) es
justo donde más iba a pasar.

**Qué cambió.** Una sola implementación (`lib_quotes.quote_verdict`) con el orden explícito —el
`.txt` de su fuente, la extracción, el `.txt` que parte la cita, la evidencia positiva— y un solo
`CITA_PREFIJO`. El número estaba duplicado con un comentario que **declaraba** que tenían que
coincidir y nada que lo chequeara (`grep CITA_PREFIJO tests/` no devolvía nada): regla de método
nº 2, y el test de paridad compara **las dos salidas sobre el mismo insumo**, no las dos constantes
—comparar constantes no habría cazado esta divergencia, que era de **orden**—.

⚠ Dos guardas del código nuevo salieron **redundantes** en la mutación de guardas (`fuentes and …`
implicado por el `any(...)` de al lado): se sacaron en el momento, que es la regla de #319.

## 2026-08-31 · El dueño de la cita, y la matemática que se pegaba (#325/#326)

Corrigiendo los 12 hallazgos de `cita_inventada` en `Almagesto-Tesis` con v1.135.0: **6 son defectos
reales** y **6 son artefactos de `quote_owner`**.

### #325 · la adyacencia estaba documentada y no exigida

El docstring declaraba la convención `«…» [[bibcode]]`; el código tomaba el primer link posterior a
**cualquier** distancia:

| nota | dueño asignado | distancia al link |
|---|---|---|
| `ica-ruido` L282 | `2013Voss` | **131** caracteres |
| `ica-ruido` L362 | `1998Cichocki` | 12 |
| `ica` L163 | `2024MNRAS.535.2562C` | **247** |
| `hd_40307` L274 | `2016A&A...585A.134D` | **436** |
| `hd_40307` L315 | `2017MNRAS.468.4772S` | **100** |
| `hd_40307` L368 | `2015MNRAS.452.2745S` | **657** |

El caso claro es una fila cuya celda *Fuente* es `[[2015Voss]]` y cuya celda de prosa termina
*«…atribuyendo ese paso a [[2013Voss]]»*: la nota atribuye **bien**, y la mención 131 caracteres
después ganaba. Es el defecto que #316 se abrió para arreglar —*«un párrafo que contrasta dos
fuentes queda marcado por decir la verdad»*— sobreviviendo dentro del mecanismo que lo arregló, y
ahora con más peso: la categoría bloquea `--cierre` (#318) y `--validar` es paso obligatorio de
cuatro skills (#323). ⚠ Y el arreglo aparente —reatribuir la cita al bibcode que el reporte nombra—
**rompe la nota**: en L282 movería la cita al revés de lo que dice la fuente.

Las otras 6 son alteraciones reales, cada una distinta (un régimen comido *«in the noiseless case»*,
un *«do not become orthogonal and»* → *«that are not orthogonal»* que **invierte el sentido**, un
*«a priori»*, un enumerador, una cola continuada 90 caracteres). O sea: el detector de #321
**funciona**; lo que fallaba era a quién le preguntaba.

### #326 · la matemática se borraba y las mitades se pegaban

`quote_fragments` parte en la elipsis con un argumento explícito —«A … B» no está verbatim en
ninguna parte, así que se chequea por piezas—. El `$…$` recibía el trato **opuesto**:

```
cita:      «Reaching such a high $S/N_{cont}$ is not achievable for any star and telescope …»
fragmento: 'reaching such a high is not achievable for any star and telescope …'   ← UNA pieza
```

Esa cadena no está en ningún `.txt`, porque el archivo tiene `s/ncont` en el medio — y no puede
estarlo nunca. **412 de 3036 citas** de una bóveda real llevan `$…$` (14 %), y no por estilo:
`CLAUDE.md` **manda** esa notación en `vault/wiki/`. Consecuencia: el paso 1 de `quote_verdict`
(*¿está en el `.txt` de su fuente?*) **nunca** podía dar True para esas citas, así que caían siempre
a la comparación contra la extracción y podían salir `alterada`.

⚠ **Nota de método:** este bug es **invisible mientras la cita esté mal** —el hallazgo se explica por
el defecto real— y **sólo aparece al corregirla**, porque el detector no se apaga. Un gate
verificado únicamente sobre corpus defectuoso no lo caza: hay que verificar también el camino de
salida.

## 2026-08-31 · El re-estampado que no podía escribir, y las propuestas sin superficie (#327/#328)

### #327 · 5 de 5, o sea el 100 % de la población

`stamp_scope.upsert` reemplazaba **la primera línea** de la clave. El valor real es un escalar
multilínea:

```yaml
alcance: caps. 2-3 (formulacion del problema y metodos de separacion); 161 paginas,
  el resto es aplicacion a audio y no entra      ← queda huérfana bajo la clave siguiente
```

El frontmatter dejaba de parsear y la guarda de #244 —bien— rehusaba escribir. Medido: **5 notas
tienen `alcance` y las 5 son multilínea**, y no por accidente de formato: un `alcance` dice qué
capítulos de un libro entran, así que es largo **por definición**. O sea, #312 no funcionaba en
ningún caso real, y lo que #312 arregla no es un hueco sino una **afirmación falsa** — la nota seguía
declarando que ese material no entra mientras la vista lo publicaba.

⚠ **Nota de método:** el gate de #312 no lo cazó porque sus tests usan un `alcance` **corto**, que
cabe en una línea. La forma que hace fallar a la función es justamente la que la función existe para
manejar — un caso de test que no representa a su población.

**Auditoría de los otros re-estampadores** (lo pedía el issue): `stamp_keywords` es **add-only**, así
que cuando llega a reemplazar el campo está vacío (una línea); `_set_campo` sólo escribe `bibcode` y
`bibstem`, que son cortos; `stamp_fulltext`/`restamp_pdf_links` escriben rutas, que no se envuelven
porque no pasan por el serializador. **Ninguno tenía defecto vivo**: se les pasó la definición
compartida por #222/#324, no porque estuvieran rotos.

### #328 · las propuestas eran cinco lugares que nadie miraba junto

| propuesta | dónde vivía | quién la veía |
|---|---|---|
| ampliar el `alcance` de una fuente larga | `hueco` del JSON de extracción | nadie |
| `refuta:` (#212) | `vistas[].refuta` + backlog del lint | el lint, mezclado |
| eje descubierto en 3b (#307/#310) | la conversación | nadie |
| celda vacía del inventario (#310) | la nota | quien la lea |

`scripts/proposals.py` junta las tres que están en disco, con el motivo **textual** de quien las
escribió, y **declara** la que no puede barrer. La distinción que hace falta y el lint no puede
hacer: la deuda se **agenda** y persiste en el reporte hasta cerrarse; la propuesta necesita que
alguien **firme** y, si nadie la lee cuando aparece, **se pierde**.


## 2026-08-31 · El cuarto consumidor de la curación, otra vez (#329)

`contrast.extracciones` juntaba el material del **paso 3b** con un `glob` sobre
`vault/raw/extraccion/<slug>/*.json` y nunca lo cruzaba contra `lib_config.dropped_from_subject`.
Mismo molde que #215: la comprensión de *«qué papers son de este sujeto»* vive en **una** función y
el cuarto consumidor no recibió copia.

| consumidor | ¿cruza `dropped_from_subject`? |
|---|---|
| `make_notes.papers_universe` · `concept_rollup_rows` · `write_paper_notes` | ✅ |
| `query_ads.excluidos_del_sujeto` | ✅ |
| `contrast.extracciones` (paso 3b) | ⛔ **no** |

**Medición** (bóveda `Almagesto-Tesis`, 2026-08-31, framework v1.137.0):

| tema | extracciones en disco | dropeados | extracciones de dropeados servidas al 3b |
|---|---|---|---|
| `ica` | 51 | 21 | **13 (25 %)** |
| `ica-ruido` | 32 | 0 | 0 |
| `hd_40307` | 47 | 0 | 0 |

Los trece no son ruido neutro: son **falsos positivos de polisemia declarados**, y las propias
extracciones lo dicen —*«homonimia de vocabulario, no del dominio de la bóveda»*
(`1982MNRAS.200..361B`, cuyas *independent components* son $\sigma_r$ y $\sigma_\theta$ de un
tensor)—. Servirlos al paso que **produce los ejes** es ofrecerle al agente exactamente el material
que fabrica un eje falso. El contraste que lo vuelve inequívoco: en la misma bóveda
`make_notes.py ica --theme` imprime *«21 paper(s) excluidos del sujeto por `--drop-core`»* y estampa
`Estado: excluido a mano` — la curación era visible en **todas** las superficies menos en la del 3b.

**Los dos carriles no se tratan igual.** El de LECTURA (`--campo`/`--eje`/`--filas`/`--grep`/
`--paper`) filtra; el de VALIDACIÓN (`--validar`, `--validar`) **no**: un paper dropeado sigue
siendo testigo válido de a quién pertenece una frase, y filtrarlo bajaría la población del detector
de #323 fabricando falsos *«mal atribuido»* — la clase de falso positivo que #324/#325 acababan de
sacar de un paso de cierre que **bloquea**. El test que lo fija muere con el arreglo equivocado: al
filtrar el carril de validación, un hallazgo bloqueante real pasa a *«no evaluable»* y el barrido
devuelve `0 ✅`.

Y se **marca**, no se borra en silencio (INV-40/D-43): la línea de población declara cuántas excluyó
—incluido el cero, porque sin ella *«no hay dropeados»* y *«este comando no mira la curación»* salen
idénticos por pantalla— y `--incluir-dropeados` las muestra, cada una detrás de su banner con el
**motivo** del descarte.


## 2026-08-31 · El script ponía las comillas que el extractor no puso (#330)

`--filas` (#322) envolvía **todo** `ground_truth[].valor` en guillemets, y cerraba con un banner que
afirmaba *«la cadena entre «» ya es correcta por construcción: no la re-tipees»*. El campo `valor`
**no** es «la cita»: es lo que escribió el extractor, y llega en tres formas.

**Medición** (bóveda `Almagesto-Tesis`, 2026-08-31, v1.137.0 · 1948 valores no vacíos):

| forma | n | % | qué producía `--filas` |
|---|---:|---:|---|
| **A** · el valor ya abre con `«` | 686 | 35 % | `««…»»` |
| **B** · glosa del extractor **con** la cita adentro | 315 | 16 % | la prosa del LLM publicada como palabras del paper |
| **C** · valor pelado, sin comillas | 947 | 49 % | un dato de tabla presentado como cita |

**1262 de 1948 (65 %)** salían presentando como verbatim algo que no lo era. La clase B es la grave:
*«promedio de las dos líneas»*, *«límite superior; Li no detectado»* no están en el paper — las
escribió el extractor, y con los guillemets del script la nota afirmaba que sí. O sea que **seguir el
procedimiento documentado al pie de la letra inyectaba el defecto**, y lo que inyectaba en la clase B
es exactamente el mecanismo que #322 existe para impedir.

**Y la clase A tocaba el gate de cierre.** `_QUOTE_RE` (`«([^»]+)»`) sobre `««X»»` captura `«X`, con
un guillemet colgado que no existe en ninguna fuente: la cita pasa de verificada contra el `.txt` a
**no evaluable** y el barrido sigue diciendo `0 ✅` — el molde de **#275**, población efectiva que
cae sin que el veredicto lo diga. Medido punta a punta sobre una fuente con `.txt` y sin extracción:

```
cita simple  → 0 alteración · 0 no evaluable · 1 mirada  ✅
cita ««…»»   → 0 alteración · 1 NO EVALUABLE · 1 mirada  ✅
```

En esa bóveda ya hay **2850 de 2984 citas no evaluables (95,5 %)**: margen para perder más no había.
Y no era deuda vieja —hoy tiene **0** ocurrencias de `««`, porque los inventarios vigentes se
escribieron antes de que `--filas` existiera—: lo que estaba por entrar eran 402 filas dobladas en
`ica`, 232 en `ica-ruido` y 52 en `hd_40307`.

**El arreglo es lo decidible sobre el string, y nada más.** El script **no puede saber** si un
`valor` es verbatim —eso lo sabe el extractor—, así que ya no agrega ni un guillemet: la celda sale
tal cual, `contrast.quote_form` clasifica las tres formas y el banner declara **cuántas de cada una
emitió la corrida**, con la instrucción que faltaba: *lo que sale sin comillas no se entrecomilla al
pegarlo*.

⚠ **Lo que NO se hizo, y por qué se declara acá:** la mitad estructural —que el extractor emita un
campo `cita` separado de `valor`, la única forma de que el script sepa qué parte es verbatim— cambia
el schema de la extracción, y #311 dice que una extracción no se regenera sin volver a pagar el PDF.
Queda como propuesta con su evidencia, no aplicada.

## 2026-08-31 · #331 · el «próximo paso» que dos scripts imprimen no corría en un tema

**Qué era.** `triage.py --sintesis` y `harvest_views` cierran nombrando el paso siguiente con el
slug interpolado y **sin `--theme`**. En un tema, ese comando muere con un `KeyError` sin manejar
(rc 1) **después** de imprimir «Generando notas para …», y el mensaje manda definir en
`stars.yaml` un slug que está bien definido en `themes.yaml`: un operador que sigue la instrucción
agrega una estrella falsa a la config.

**Cómo re-medirlo.** Sobre una bóveda con temas declarados:

```bash
python -c "import sys;sys.path.insert(0,'scripts');import lib_config as c;\
print({k: c.subject_kinds(k) for k in list(c.load_themes()) + [m['slug'] for m in c.load_stars().values()]})"
```

Cada slug que responde `('theme',)` era un sujeto en el que los dos mensajes proponían un comando
que aborta.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Sujetos de `Almagesto-Tesis` (2026-08-31, framework v1.137.0) | 3 (`HD 40307`, `ica`, `ica-ruido`) | — |
| Sujetos donde el remedio impreso **no corre** | **2 de 3** | los dos temas; la estrella nunca vio el defecto |
| Sitios del framework que interpolan el slug sin resolver el flag | 4 | `triage.main`, `harvest_views.harvest` (arreglados); `lint.collect` (el remedio de la cabecera desfasada de un CONCEPTO) y `extraction_prompt.main`, fuera del alcance de #331 |

**Por qué duele más que un mensaje feo.** `triage.py --sintesis` es el **único** canal de la tercera
fecha de la cabecera (INV-82): el detector del lint existía y el hallazgo sólo se podía cerrar si el
operador sabía agregar el flag a mano — el mismo modo de falla que el propio comentario del código
cita como motivo de que ese canal exista.

**Qué cambió.** Una sola implementación de «¿este slug es estrella o tema?»
(`lib_config.subject_kinds`, con su constructor de comando `make_notes_cmd`), usada por los tres
puntos: copiarla habría sido el molde de #215/#324, donde la misma regla escrita dos veces ya había
divergido. `subject_kinds` devuelve una **tupla** y no un ganador: con las dos configs definiendo el
slug no hay precedencia que inventar, y el que pregunta pregunta por la clase que necesita. Y
`subject_refusal` rehúsa **antes** de la línea de arranque, nombrando las **dos** configs
y —cuando el slug está en la otra— el comando que sí corre (D-43: un paso que no puede correr se
declara; no degrada ni revienta).

⚠ **Lo que NO se hizo, y es medible:** el `--theme` no se adivina por el operador. Generar un
concepto es otra operación, no un flag olvidado.


## 2026-08-31 · #334 · la cola de #331: los otros dos sitios

**Qué era.** #331 arregló **2 de 4** sitios que interpolan el slug pelado en un «próximo paso». Los
otros dos son `lint.collect` (el remedio de la categoría *«cabecera `> _Estado — …_` desfasada»*) y
`extraction_prompt.main` (el aviso *«no hay nada que leer»*). El helper que los cierra ya existía:
`lib_config.make_notes_cmd` (INV-141, v1.140.0).

**Cómo re-medirlo.** Sobre una bóveda con conceptos, el slug que el lint le adjudica a cada nota:

```bash
python -c "import sys;sys.path.insert(0,'scripts');import lint;from pathlib import Path;\
print({p.name: lint._entity_slug(str(p)) for p in sorted(Path('vault/wiki/concepts').rglob('*.md'))})"
```

| Qué se midió | Número | Salvedad |
|---|---|---|
| Notas de `concepts/` cuyo `_entity_slug` es el slug de un **tema** | 100 % | por construcción: `_entity_slug` resuelve un concepto **a través de `themes.yaml`**, lo dice su propio docstring. Confirmado en `Almagesto-Tesis` (2026-08-31): `ica.md → 'ica'`, `ica-ruido.md → 'ica-ruido'` |
| Población de la categoría en esa bóveda, hoy | 0 | un remedio roto **esperando su primer caso**, no un daño en curso |
| Sitios que interpolan el slug sin resolver el flag, tras #334 | 0 de 4 | `grep -nE 'make_notes\.py \{' scripts/*.py` deja 7 líneas, y ninguna es un «próximo paso» sin resolver: 5 son el literal `{slug}` de las secciones estampadas de `make_notes` (texto de la nota, no un comando; el del roll-up de tema ya trae `--theme`) y 2 son remedios del lint cuyos loops recorren **sólo `load_stars()`** |

**Qué NO cambió, y por qué importa.** La primera mitad del aviso de `extraction_prompt` —
`fetch_pdf.py <slug>`— es correcta: `fetch_pdf` toma el slug pelado y **no tiene** `--theme`.
Arreglar «a ojo» las dos mitades de la misma línea es exactamente cómo se rompe; hoy hay un assert
propio que lo fija.


## 2026-08-31 · #335 · `mutar.py --guardas` daba el mismo mensaje para dos causas opuestas

**Qué era.** Un `--solo` sin nada que mutar salía siempre como *«no tienen guardas en `<mod>` (o no
existen)»*. Las dos causas piden acciones **opuestas**: si la función está en `EXENTAS` hay que
**mover el condicional a una función propia** (es lo único que hace que alguna red lo mire); si el
símbolo no existe hay que **corregir el nombre**. Es el D-43 que el propio módulo predica dos líneas
más abajo (*«cero mutaciones no es murieron todas»*), aplicado al conteo de mutaciones y **no** a la
resolución de símbolos.

**Cómo re-medirlo.**

```bash
grep -c '^\s*if ' scripts/triage.py                                          # 56
python tools/mutar.py --guardas scripts/triage.py --solo main                # existe, EXENTA
python tools/mutar.py --guardas scripts/lib_config.py --solo make_notes_cmd  # existe, sin condicionales
python tools/mutar.py --guardas scripts/triage.py --solo no_existe_jamas     # typo
```

| Qué se midió | Número | Salvedad |
|---|---|---|
| `if` de `scripts/triage.py` (2026-08-31, v1.141.0) | **56** | `triage.main` los tiene, y el modo contestaba «no tienen guardas» |
| Mensajes distintos que producían los tres casos, **antes** | **1** | texto idéntico salvo el nombre pedido |
| Mensajes distintos, **después** | **3**, uno por estado | los tres siguen siendo `no evaluado` (rc 2): nada se midió, y eso no cambia |

**Consecuencia medida, en vivo.** Al implementar #331 el guard nuevo vivía dentro de `main`, así que
**ninguna red de mutación lo miraba**. El implementador lo movió a una función propia
(`subject_refusal`) *«porque `main` está en `EXENTAS`»* — criterio suyo, no algo que la herramienta
le dijera; el mensaje que sí recibió no distinguía «tu función está exenta» de «te equivocaste de
nombre».

⚠ **Lo que quedó afuera, y es el mismo defecto:** `--dirigida` conflaciona los **dos** casos con un
texto **peor** —`⛔ no existen en triage.py: ['main']`, que afirma algo falso sobre una función que
sí existe—. Reproducible con `python tools/mutar.py --dirigida --solo main scripts/triage.py`.

## 2026-08-31 · El `✅` que se apoyaba en un solo testigo (#341, parte 1)

`contrast.py --validar` / `--validar` cerraba con `0 cita(s) con evidencia POSITIVA de
alteración ✅` sobre **toda** la población que había mirado, sin distinguir que dentro de las que
aprobó hay un subconjunto cuyo respaldo es **una sola lectura del PDF**: la del LLM que hizo la
extracción. Es el paso 2 de `lib_quotes.quote_verdict` (`txt_degradado`) — la cita está en la
extracción de su fuente y **no** en el `.txt` de esa misma fuente.

⛔ **La discrepancia no es «PDF vs `.txt`»**: el PDF es la fuente y siempre tiene razón. Lo que
cambia es **quién lo leyó** — `pdftotext` (determinista, pero pierde fórmulas, tablas-imagen y
columnas) contra un LLM (ve todo, a veces transcribe mal). Aprobar por el segundo es **el veredicto
correcto** (#205 declara al `.txt` índice degradado, no mal testigo), y aun así es un testigo solo.

**Medido el 2026-08-31 sobre `Almagesto-Tesis`** (163 notas, 3099 citas textuales): **2857 no
evaluables** y, de las **242** restantes que el comando aprobaba, **45 se apoyan en un solo
testigo** — el 19 % de lo aprobado, invisible detrás del `0 ✅`. (El issue reportaba 40 de 169 sobre
un corte anterior de la misma bóveda; el orden de magnitud y la proporción se sostienen.)

La parte 1 no agrega mecanismo: cuenta el veredicto que `quote_verdict` ya emitía y lo nombra en la
línea de población (INV-40), en los **dos** modos. ⛔ **El rc no se mueve** — si lo moviera, el paso
de cierre obligatorio de #323 se frenaría en 45 citas correctas, que es exactamente cómo un gate se
vuelve ruido que se deja de mirar.

⚠ **Lo que NO entra acá:** la parte 2 del issue (emitir la marca `⚠verificar en el PDF` cuando la
cola diverge) sigue **bloqueada por #332 y #336** — medido, sus 6 candidatos de hoy son 6 artefactos
del cortador de columnas, así que emitiría 6 marcas falsas. *(Re-medido con el cortador arreglado en
la entrada de abajo: la señal pasó de **0 de 6** a **3 de 3**.)*

## 2026-08-31 · RE-MEDICIÓN con el cortador arreglado: el `.txt` puede acusar (#333)

**Por qué se re-midió.** Los números de #333 y de #341 parte 2 se tomaron con `deinterleave_columns`
partiendo un párrafo continuo (#332) y con el `$…$` borrado del texto FUENTE (#336). Los dos están
cerrados (1.143.0 / 1.144.0), así que el conteo anterior estaba contaminado por construcción — y su
propio issue lo declaraba.

**Cómo.** Mismo procedimiento y misma bóveda (`Almagesto-Tesis`, 163 notas), corriendo
`lib_quotes.quote_verdict` de esta versión sobre cada cita `«…»` de ≥ 40 caracteres y clasificando
la población que el paso 2 aprueba (`txt_degradado`, el único testigo). Reproducible con
`python scripts/contrast.py --validar` desde la raíz de esa bóveda.

| Población | Antes (#332 sin cerrar) | Hoy |
|---|---|---|
| Citas miradas | 3099 | 3321 |
| Aprobadas con **un solo testigo** | 45 | **25** |
| ⛔ cola divergente en prosa → *el `.txt` acusa* | 6 | **3** |
| ~ divergencia sobre `$…$` → *el `.txt` no opina* | 0 | 3 |
| · ausencia limpia → no evaluable | 80 | 11 (+ 8 elididas, cortas o sin `.txt`) |
| **Verdaderos positivos entre las acusaciones** | **0 de 6** | **3 de 3** |

Las 20 citas que salieron de «un solo testigo» las recuperó el cortador: hoy están en el `.txt` y las
absuelve el paso 1. Los 3 verdaderos positivos, abiertos uno por uno contra el `.txt` de su fuente:

- `2026A&A...705A.234O` (dos veces en `ica.md`) — la fuente dice «real-world systematics **that are
  not orthogonal** might become entangled» y la extracción transcribió «**do not become orthogonal
  and** might become entangled»: **invierte el sentido**, y es la misma frase que #220 usa de
  ejemplo. La nota copió la extracción, fielmente, y el gate daba `0 ✅` porque su juez **es** la
  extracción;
- `2017MNRAS.468.4772S` (`hd_40307.md`) — la fuente dice «an effective temperature of 4800 K» y la
  extracción le agregó un **«about»** adentro de una cita textual.

**El discriminador, y es el hallazgo de método.** La regla del issue (prefijo largo + cola divergente
en prosa sin matemática) daba **7** candidatas, con 4 falsas. Las 4 divergen **dentro de una
palabra** y las 3 verdaderas en un **borde de palabra**:

| Candidata | Dónde corta el prefijo común | Qué era |
|---|---|---|
| `2017PhRvE..96d2114K` | `…breaks th` + «ereby overcomes» | empalme del `.txt` |
| `2018IEEEA...625336F` | `…implies non` + « identifiability» | guión de corte sin guión |
| `2011Naik` | `…simple and ef` + «ﬁcient» | **ligadura** `ﬁ` (U+FB01) |
| `1998Cardoso` | `…convolutive mix` + « tures» | palabra partida por un espacio pelado |

Es la asimetría que el issue nombra, afilada: **`pdftotext` rompe PALABRAS; un LLM que transcribe mal
cambia PALABRAS.** Con esa guarda la señal es 3/3 y sin ella 3/7 — o sea que el detector nacería con
4 falsos positivos en un gate que desde #323 frena operaciones.

**Qué cambió.** `lib_quotes.txt_accuses` + el veredicto `txt_acusa`, **no bloqueante**, reportado por
`contrast --validar` y por el lint (`cita_txt_discrepa`, backlog).

**Y con eso desbloqueada, la parte 2 de #341: la marca.** Cuando la divergencia es decidible,
`contrast --validar` **emite** `⚠verificar en el PDF (<las dos colas>, <fecha>)` lista para pegar —la
cuarta de las cinco marcas en línea, que ya existía— y **no la aplica**: cuál de las dos lecturas gana
lo decide quien abra la página. No hacía falta mecanismo nuevo; lo que faltaba era que alguna
herramienta pudiera producirla. El string pasó de `lint.py` a `lib_config.VERIFICAR_PDF_MARK`, y el
test que cierra el circuito pega la marca emitida en una nota y comprueba que la **levanta el lint**:
con dos copias, una herramienta podía proponer una marca que ningún detector levanta.

⚠ **Nota de método sobre esta medición.** El primer barrido de mutación ad-hoc dio dos falsos rojos
al restaurar los archivos: `cp` deja el `.pyc` y el fuente **dentro del mismo segundo**, y la
invalidación de bytecode de CPython compara mtimes con granularidad de segundo, así que el intérprete
siguió corriendo el módulo **mutado** después de restaurarlo. `tools/mutar.py` no tiene el problema
(copia el repo entero a un directorio nuevo). Los números de arriba son los de la re-corrida con
`__pycache__` borrado entre pasos.

⚠ **Salvedades del número.** (a) La bóveda se editó entre las dos mediciones —el caso de `ica.md` que
originó el issue ya está corregido allá—, así que las dos columnas no son un A/B congelado: miden la
bóveda de su día. (b) 3047 de las 3321 citas salen `no_evaluable` porque su bloque **no tiene ningún
`[[bibcode]]`** — son las `«…»` del cuerpo de las notas de paper, donde el bibcode del sujeto vive en
el nombre del archivo y nunca como wikilink: la población efectiva del gate es **272 de 3321
(8,2 %)**, y eso no lo declara nadie (backlog, no arreglado acá).

sí existe—. Reproducible con `python tools/mutar.py --dirigida scripts/triage.py --solo main`.
**Cerrado en #339**, junto con el tercer sitio (`--trazabilidad`) que esta medición no había mirado.


## 2026-08-31 · #339 · la conflación de #335 vivía en tres sitios, y `tools/` no recibía sus redes

**Qué era.** Cuatro defectos del mismo barrido, los cuatro en `tools/`.

**1 · La regla en tres copias, otra vez.** `_report_unmutable` se escribió en #335 (v1.142.0) y quedó
cableado en **un solo** modo. Los otros dos seguían con el texto fusionado, y en `--dirigida` sin
siquiera el hedge que `--guardas` sí tenía: el mensaje **afirma algo falso**.

| Comando | Antes | Qué es en realidad |
|---|---|---|
| `--dirigida --solo main scripts/triage.py` | `⛔ no existen en triage.py: ['main']` | `triage.main` existe y tiene **56** `if`; está en `EXENTAS` |
| `--trazabilidad --solo INV-126` | `⛔ no existen (o no tienen las dos marcas): INV-126` | fila viva y P0 de `docs/contrato.md`, cuyo propio texto dice *«hay código sin marcar»* — el remedio es **agregar el `@inv`** |
| `--trazabilidad --solo INV-999-NOPE` | idéntico, byte a byte | typo: el remedio es corregir el argumento |

Es el molde de #215/#324/#335: **la misma regla en varios lugares ya divergió tres veces en este
repo.** Desde v1.147.0 los tres modos cierran por `tools/mutar.py::report_states`, que imprime **una
línea por estado no vacío** y **revienta** si un estado con nombres no tiene texto — un salteo en
silencio sería el mensaje fusionado otra vez, sólo que invisible.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Sitios con la conflación, tras #335 | **2 de 3** | `--guardas` era el único cableado |
| Implementaciones del reporte de tres estados, después | **1** (`report_states`) | los estados los clasifica cada dominio (`unmutable_reasons` para símbolos, `unmarked_reasons` para invariantes); lo que estaba duplicado —y es lo que divergía— era el **impreso** |
| Estados de `--trazabilidad --solo`, antes → después | **1 → 3** | `no_existe` · `retirado` · `sin_marcas`; los tres siguen siendo rc 2 |

⛔ Y `--trazabilidad` ahora rehúsa **en cuanto uno** de los pedidos no se puede auditar, aunque el
resto sí: antes sólo rehusaba si **ninguno** quedaba en pie, así que `--solo INV-01,INV-BOGUS`
auditaba uno y publicaba su veredicto como si fueran dos. Se pidieron N y se midieron M < N: es el
falso limpio que D-43 nombra.

**2 · `tools/` está fuera de las redes 1 y 4 — y el mensaje que lo decía MENTÍA.**
`test_file_for` exige `parent.name == "scripts"`, así que apuntar cualquiera de los dos modos a
`tools/mutar.py` contestaba *«⛔ no hay tests/test_mutar.py»* **con ese archivo en el árbol**: la
herramienta que corre la red de mutación daba un motivo **falso** para no recibirla, y el
implementador de #335 tuvo que escribir un driver aparte sin que nada se lo dijera.

⚠ **El alcance NO se tocó**: `CLAUDE.md` acotaba la red a *«toda función nueva de `scripts/`»* y eso
era una decisión declarada. Lo que cambió acá es el mensaje — vive en `tools/mutar.py::scope_refusal`,
que separa *«fuera de alcance»* (nada que escribir; hace falta un driver propio) de *«no hay
`tests/test_<mod>.py`»* (hueco real: escribí el archivo). Las dos acciones son opuestas.

⛔ **Superado el 2026-08-31 por #345**, que es la otra mitad: el usuario decidió meter `tools/` en
las redes 1 y 4, así que hoy `python tools/mutar.py --dirigida tools/mutar.py` **corre** y el driver
aparte ya no hace falta. Ver la entrada de #345 al final de este documento.

**3 y 4 · Ningún flag de `tools/` se validaba, y el barrido atribuía mal.** El universo de
`tests/test_docs_ejecutables.py` se armaba con `scripts/*.py` sola, así que los siete flags de
`tools/mutar.py` estaban en `FLAGS_AJENOS` — que los **exime**, no los chequea: un typo en
`--guardas` dentro de cualquier doc no lo cazaba nadie, y la lista se leía como si estuvieran
validados. Y el patrón ``scripts/(\w+)\.py([^\n`]*)`` se llevaba **todo lo que siguiera a cualquier
ruta hasta el fin de la línea**:

```
python tools/mutar.py --guardas scripts/triage.py --solo main
→ antes: «scripts/triage.py `--solo`»   (un flag de mutar, atribuido a triage)
```

Un mapa que atribuye mal es peor que uno vacío (regla de método nº 4), y acá el mapa decide si un
flag que la doc promete existe. Se había **esquivado reordenando** los comandos de este mismo
documento (el flag antes de la ruta); con `comandos_de_la_linea` el orden natural volvió a las dos
recetas de #335, que es la prueba en vivo.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Pares `(script, flag)` que el barrido chequeaba, antes → después | **74 → 80** | ninguno perdido; los 6 nuevos son los de `tools/mutar.py` |
| Flags de `tools/` exentos en `FLAGS_AJENOS`, antes → después | **7 → 0** | el test exige además que **ningún** flag declarado por un argparse esté en la lista de exentos |
| Rutas `.py` que el barrido trata como comando en `python tools/mutar.py --guardas scripts/triage.py --solo main` | **2 → 1** | `scripts/triage.py` es un **argumento**; una ruta encabeza comando propio sólo si abre el tramo o viene detrás de `python` |

**Cómo re-medirlo.**

```bash
python tools/mutar.py --dirigida scripts/triage.py --solo main   # existe, EXENTA — no «no existe»
python tools/mutar.py --dirigida tools/mutar.py                  # fuera de alcance — no «no hay tests»
python tools/mutar.py --trazabilidad --solo INV-102,INV-126,INV-999-NOPE   # tres líneas, tres estados
python -m pytest tests/test_docs_ejecutables.py tests/test_mutar.py -q
```

**Lo que el driver midió, y lo que queda abierto.** Como `tools/` está fuera del alcance, la
mutación de `tools/mutar.py` se corrió con un driver que mueve `ALCANCE` para la corrida
(`tests/test_mutar.py` es su archivo de tests: el mapeo ya resolvía).

| Qué se midió | Número | Salvedad |
|---|---|---|
| Funciones nuevas de #339 que mueren en `tests/test_mutar.py` | **5 de 5** | `report_states`, `scope_refusal`, `unmarked_reasons`, `_contract_rows`, `_report_unmutable` — `_contract_rows` sobrevivió a la primera corrida y por eso tiene test propio |
| Guardas de los módulos tocados que mueren | **22 de 27** | los 5 sobrevivientes son **anteriores** a #339 |
| Sobrevivientes, uno por uno | `_directed::if sobreviven` · `_trazabilidad::if not pares` · `if fn is None` · `if vivo` · `if falsas` | ramas de **reporte** de `tools/`, que ninguna red mira porque el alcance las excluye. **No** se tocaron acá: bajar deuda vieja dentro del issue que arregla el mensaje mezclaría dos cosas |


## 2026-08-31 · #343 · la otra cola de #331: los dos scripts que seguían reventando

**Qué era.** #331 (v1.140.0) le dio a `make_notes.py` una negativa limpia cuando el slug es un tema
y falta `--theme`, y #334 cerró los dos sitios que **imprimían** el comando mal armado. Quedaba una
población distinta y sin tocar: los scripts que **resuelven el sujeto ellos mismos** y por lo tanto
morían con el `KeyError` crudo. Medido en vivo sobre la bóveda real, corriendo
`extraction_prompt.py ica <bib>` para leer los papers que cierran los huecos declarados de `ica`:

```
$ python scripts/extraction_prompt.py ica 1995BellSejnowski
KeyError: "slug desconocido: 'ica'. Definilo en vault/config/stars.yaml"

$ python scripts/fetch_ground_truth.py ica
KeyError: "slug desconocido: 'ica'. Definilo en vault/config/stars.yaml"
```

| Qué se midió | Número | Salvedad |
|---|---|---|
| Scripts con `subject_refusal` antes de #343 | **1** | `grep -l subject_refusal scripts/*.py` → sólo `make_notes.py` |
| Scripts que reventaban con el `KeyError` crudo | **2** | `extraction_prompt.py`, `fetch_ground_truth.py` |
| Scripts con la misma forma que **no** estaban rotos | **3** | `harvest_views.py` rechaza por la guarda add-only (correcto); `query_ads.py` y `triage.py` dan error de `argparse`, no traceback |

**Por qué el `KeyError` es peor que feo.** No dice sólo «no sé qué es esto»: **manda definir en
`stars.yaml` un slug que está bien definido en `themes.yaml`**. El operador que sigue la instrucción
agrega una estrella falsa a la config — el error de operador se convierte en corrupción de la
curación.

**Qué cambió.** `subject_refusal` subió a `lib_config` y la usan los **tres**. Copiarla habría sido
el molde de #215/#324/#335, la misma regla escrita dos veces y ya divergida tres veces en este repo.
Lo que cada llamador aporta es sólo lo que él sabe: la **consecuencia** y el **remedio**.

⛔ **Y el remedio NO es el mismo, que es el punto que un copy-paste habría perdido:** en
`extraction_prompt` lo que falta es el flag, y el comando va **completo con el bibcode**
(`extraction_prompt.py <slug> <bib> --theme`) porque un remedio que no se copia y pega no es un
remedio. En `fetch_ground_truth` **no hay flag que ofrecer**: NEA y SIMBAD son autoridades sobre
**objetos, no sobre conceptos**, así que un tema no tiene ground-truth y el script ni siquiera tiene
`--theme` — un «te faltó `--theme`» mandaría a correr algo que no existe.

⚠ **Lo que sigue afuera, y es el hallazgo de #334 otra vez:** las dos negativas viven en `main`,
que está en `EXENTAS` de `mutar.py`, así que **ninguna red de mutación mira el call site**. Lo que
sí se mutó es la regla (`lib_config.subject_refusal`: dirigida ✅, las 2 guardas ✅); el call site lo
cubren los tests de integración, vistos morir con el `KeyError` exacto de arriba.

## 2026-08-31 · Los seis huecos falsos, cazados de casualidad (#342)

**Qué era.** Una afirmación **negativa** de una ficha o de un concepto —*«nadie da un criterio para
elegir $n$»*, *«ICASSO no aparece en ninguna fuente»*— **no tiene fuente que la respalde por
construcción**, así que ninguna capa de la bóveda la mira: `verify-citations` chequea claim ↔ **su
propia** fuente y `find-contradictions` claim ↔ claim **entre** fuentes, y las dos parten de un
`[[bibcode]]`.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Huecos falsos en `ica` | **2** | afirmaban que la bóveda no puede responder algo que sí responde |
| Huecos falsos en `ica-ruido` | **4** | ídem |
| De esos seis, cuántos los cazó un detector | **0** | los seis salieron de verificadores que **contradijeron la afirmación desde su propia fuente** sin habérselo propuesto |
| Cuántos habrían sido correctos con el alcance declarado | **2 de 2** en `ica` | *«no lo dice ninguno de los N papers de este tema, a esta fecha»* en vez de *«no existe en la literatura»* |

**Por qué pasó, y no fue descuido.** Los seis salieron de **agregar los campos `hueco` de las
extracciones**. Un `hueco` de extracción es **por lente** —lo que *esa* fuente no da— y agregarlos lo
convierte en una afirmación universal. Es una operación que parece correcta y no lo es.

**Qué cambió (1.148.0).** El `## Huecos` con bullets declara su **alcance**, el mismo blockquote que
las hipótesis ya llevaban (D-34), **dentro de la sección**; el lint lo cruza contra el disco con la
misma escalera (`lint.scope_state`, una sola implementación para los dos consumidores: sin declarar ·
sin slugs · sin `· N papers` · slug fantasma · quedó corto). El blockquote de **nivel de nota** de
una hipótesis no cuenta: declara el alcance del *veredicto*, que es otra afirmación.

⚠ **Lo que NO entra acá, declarado:** verificar la negativa de verdad —preguntarle a cada fuente del
alcance *«¿tu paper dice algo de X?»*— es un **fan-out por hueco** y queda como issue aparte. Esto es
la red barata: **declarar el alcance y chequearlo contra el disco**, que es lo que convierte una
universal falsa en una acotada verdadera.

## 2026-08-31 · La canaleta era de la línea y no de la página (#332)

**Qué era.** `lib_quotes.deinterleave_columns` partía **cada línea** por cada run de ≥ 8 espacios y
mandaba el segmento `i` al stream `i`. En una página real ese índice **deriva renglón a renglón**
—una ecuación con su número, una canaleta que se angosta a 7 espacios, un enunciado a todo el
ancho—, así que una oración continua de **una** columna física caía en dos lecturas distintas y
`source_texts` no podía encontrar una cita que **sí está verbatim en el `.txt`**. El paso 1 de
`quote_verdict` (`en_su_txt`, #324) es justamente el que evita el falso «mal atribuido», y desde
#323 ese gate frena operaciones.

**Corpus.** Bóveda `Almagesto-Tesis`, 2026-08-31: **155 `.txt`** bajo `vault/raw/fulltext/` y
**251 pares únicos (cita, bibcode con `.txt` en disco)** — los que arma `contrast.validar`
(`split_blocks` + `quotes_in` + `quote_owner`), quedándose con el primer candidato que tiene `.txt` y
resolviendo el bibcode duplicado entre slugs como lo hace `fulltext_readings` (`sorted(...)[0]`).
⚠ **Es un A/B congelado**: la misma población, medida contra las dos versiones del módulo en la
misma corrida (`git show a243977:scripts/lib_config.py` contra `HEAD`), porque la bóveda es una
instancia viva y se estaba editando mientras se medía — dos corridas separadas no habrían sido
comparables.

| | antes (a243977) | después |
|---|---:|---:|
| `.txt` que devuelven **más de 2** lecturas | **148 / 155** (95 %), máximo **19** | **0 / 155** |
| lecturas por `.txt` | 2 a 19 | **2 en los 155** |
| citas encontradas por `source_texts` | 176 / 251 (70,1 %) | **196 / 251 (78,1 %)** |
| de ésas, las que perdía **el corte de columnas** (están en el texto aplanado y en ninguna lectura) | 6 | **0** |

Delta por par: **+25 recuperadas, −5**.

⚠ **Discrepancia declarada (regla de método #5).** El issue #332 reportó *«5 de 318»* y *«168
encontradas»*: contó **toda** cita ≥ 40 caracteres cuya fuente tenga `.txt`, sin resolver dueño y
sin deduplicar el par. Los dos números miden poblaciones distintas y **no se mezclan**; las cuatro
filas de arriba salen todas de la misma, antes y después.

**Cómo se arregló, y por qué NO aplanando.** El texto aplanado contiene el empalme
columna1→columna2, o sea frases que no escribió nadie (#46/#275): sirve como **cota superior de lo
recuperable**, nunca como fuente. La canaleta pasa a ser de la **página**: se parte por `\f`, cada
página elige **un** borde (`_column_boundary` — el fin de canaleta más votado por sus líneas, que es
donde arranca la columna derecha) y cada línea se corta ahí, en su propia canaleta más cercana, o
queda entera a la izquierda si cruza el ancho.

**El umbral que sí decide** (`BOUNDARY_SPACES_MIN`): cuántos espacios alcanzan para leer el borde de
la página en una línea sin canaleta propia. Sobre los mismos 251 pares — **1**: 189 · **2**: 198 ·
**3**: 198 · **4**: 196 · **8**: 187. Con 1 se acepta la separación normal entre palabras y se corta
por el medio una línea a todo el ancho; de 2 en adelante no. La guarda decide; su valor exacto por
encima de 2, no.

**Las 5 que el corte nuevo pierde y el viejo encontraba** son la clase opuesta, y son legítimas
(#205): un fragmento corto e indentado —un exponente, un `−2`, el `1 1` de dos superíndices— que
pertenece **de verdad** a esa columna y que el cortador viejo mandaba por accidente al stream de al
lado, dejando la prosa limpia. Hoy quedan donde están, la cita cae al paso 2 de `quote_verdict` (la
extracción) y el `.txt` queda declarado como lo que es: un índice degradado.

## 2026-08-31 · Los otros tres agujeros de la misma lectura del `.txt` (#336)

Hermanos de #332 (que es el cuarto), con la misma consecuencia: una cita **verbatim en la fuente**
sale como «no está», y lo que eso cuesta es el paso 1 de `quote_verdict` (`en_su_txt`, #324) — el que
evita el falso `alterada`, y desde #323 un gate que frena operaciones. Mismo corpus congelado que
#332: `Almagesto-Tesis`, 2026-08-31, **155 `.txt`**, **251 pares únicos** (cita, bibcode con `.txt`).

### 1 · el borrado de `$…$` se aplicaba al TEXTO FUENTE

`normalize_source_text` delegaba entero en `normalize_quote`, cuya `_QUOTE_MARKUP_RE` borra
`\$[^$]*\$`. Eso es correcto **sobre la cita** —la nota re-marcó una fórmula que el `.txt` no puede
tener igual (#287/#326)— y no sobre el `.txt`, donde el `$` es un carácter del documento: dos `$`
literales borran **todo lo que hay en el medio**.

| `.txt` | qué se comía | de una columna de |
|---|---:|---:|
| `1998Cichocki` (copyright de Elsevier `0925-2312/98/$ — see front matter`, más otro `$`) | 16 434 caracteres (**37,9 %**) | 43 401 |
| `2011ApJ...730...95B` | 8 457 (**26,1 %**) | 32 441 |
| `2010ApJ...718..543M` | 6 961 (**22,5 %**) | 30 935 |

Población: **10 de 155** `.txt` (6 %) perdían texto. ⚠ El issue reportó **9** y un peor caso de
36 %: la diferencia es que acá se mide sobre las columnas que produce el cortador de #332 y sobre la
bóveda del día, con `1998Cichocki` presente bajo dos slugs. Se declara en vez de elegir uno (regla de
método #5).

**El arreglo es una regex, no una excepción:** `_SOURCE_MARKUP_RE` es `_QUOTE_MARKUP_RE` **menos** el
span de matemática, y lo compartido (sustituciones tipográficas, guión, espacios, `casefold`) vive en
**una** función, `_normalize_text` — una diferencia entre los dos lados que nadie decidió es un match
que nadie decidió (regla de método #2).

### 2 · el join del guión de corte no absorbía la sangría

`t.replace("-\n", "")`. En un `.txt` de `pdftotext -layout` la continuación viene **indentada**
—es la columna física—, así que `homoscedas-\n     tic` quedaba `homoscedas tic` y la palabra
partida no volvía a unirse nunca. Medido: **141 de 155** archivos y **4232** ocurrencias de
`[A-Za-z]-\n[ \t]+[a-z]` sobre el `.txt` crudo (**140 / 3126** sobre las columnas ya cortadas, que es
donde el join corre de verdad). ⚠ El issue reportó 102 / 1860 sobre la bóveda de ese momento; misma
salvedad que arriba. Hoy el join es `_HYPHEN_BREAK_RE = -\n[ \t]*`.

### 3 · los fragmentos de una cita elidida en lecturas distintas — **desapareció solo con #332**

`quote_found` exige todos los fragmentos de una cita elidida en la **misma** lectura. El caso del
issue (`2010ComonJutten`, la coherencia espacial, líneas 813-816 del `.txt`) fallaba porque el
cortador viejo mandaba dos líneas **consecutivas de la misma columna** a lecturas distintas. Con la
canaleta de página los dos fragmentos vuelven a la lectura 0 y `quote_found` devuelve `True`:

```
variante «$G$» borrada:      ['if the noise spatial coherence is known' → []      , 'one can build an unbiased estimate…' → [0]]
variante «$G$» desenvuelta:  ['if the noise spatial coherence g is known' → [0]   , 'one can build an unbiased estimate…' → [0]]
variante «$G$» como elisión: ['if the noise spatial coherence' → [0]              , 'one can build an unbiased estimate…' → [0]]
```

**Se confirmó antes de tocar nada y `quote_found` NO se tocó.** Aflojar ahí habría sido exactamente
lo contrario de lo que hace falta: exigir los fragmentos en la misma lectura es lo que impide que una
cita se arme cruzando la canaleta (#46/#275).

### El efecto de 1 y 2, sobre la misma población

Citas encontradas: **196 / 251 con #332 → 198 / 251 con #332 + #336** (+2 sobre las +25 de #332).
El número es chico porque los dos defectos golpean donde ya golpeaba el corte de columnas; lo que
cambia es que dejan de golpear **en silencio**, y el 37,9 % de una columna que el borrado de `$…$`
se comía era una porción del índice de búsqueda que simplemente no existía para nadie.

### Cómo se movió la población de `quote_verdict` (#332 + #336, mismo corpus)

Ninguno de los dos issues toca `quote_verdict`, pero los dos cambian **su insumo**, así que la
población de cada paso se mide antes y después. Sobre los **3082 casos únicos** `(cita, fuentes,
nota)` de la bóveda —el universo completo, no sólo los que tienen `.txt`—:

| veredicto | antes | después | qué significa |
|---|---:|---:|---|
| `no_evaluable` | 2825 | 2825 | sin `.txt` ni extracción — el fix no puede tocarlo (D-43) |
| **`en_su_txt`** (paso 1) | 195 | **218** | la cadena está en el `.txt` de SU fuente: nada que decir |
| `txt_degradado` (paso 2) | 42 | 24 | ya no hace falta la extracción para rescatarlas |
| `no_verbatim` (paso 5, backlog) | 19 | 12 | — |
| `txt_parte` (paso 3, #288) | 1 | 2 | — |
| **`alterada`** (paso 4, BLOQUEA) | 0 | **1** | ⚠ ver abajo |

⛔ **El `alterada` que aparece es un VERDADERO positivo, y su historia es el argumento entero de
#332.** La nota cita *«Reaching such a high $S/N_{cont}$ is not achievable for any star and
telescope that put strong constraints on the observational **method**»* y el paper
([[2022A&A...659A..68C]], p. 13, columna derecha) dice *«…constraints on the observational
**strategies needed to correct for stellar activity with the present** method»*. La cita se comió 63
caracteres del medio y pegó las dos puntas.

Lo decisivo es **por qué nadie lo veía**: con el cortador viejo la línea del medio caía en otra
«columna», así que el `.txt` **parecía** decir «observational method» seguido — la adyacencia
fabricada que #46/#275 existe para impedir— y el paso 1 devolvía `en_su_txt`. Peor: el `log.md` de
esa bóveda registra una corrección previa que **recortó la nota hacia esa cadena inventada**
(*«la fuente cierra en “constraints on the observational method” y la nota continuaba 90 caracteres
inventados»*), y la cola falsa se propagó a la columna *Evidencia* del bloque de verificación. O sea:
el cortador roto no sólo escondió un defecto, **dictó una corrección equivocada y la dejó en verde**.

El caso simétrico —una cita que el corte viejo encontraba y el nuevo no (`en_su_txt` →
`no_verbatim`, 1 caso)— es el `.txt` que intercala un superíndice en medio de la prosa
(`…which are simply inverse` / `−2` / `variances wij = σij`): el corte viejo mandaba ese fragmento a
otro stream **por accidente** y dejaba la prosa limpia. Es la misma mecánica que fabricó el falso
`en_su_txt` de arriba, así que se va con ella; cae en `no_verbatim`, que es **backlog** y nunca
bloquea.

## 2026-08-31 · El mismo error de forma, tercera copia: el slug de un tema es la CLAVE (#346)

**Qué era.** El detector `extraccion_no_declarada` de `lint.py` (INV-83) barre estrellas **y** temas y le pedía
`meta.get("slug")` al mapa de los dos. En `stars.yaml` el slug es un **campo** de la entrada; en
`themes.yaml` es la **clave del YAML** (lo dice el docstring de `cfg.theme_by_slug`). Para todo
tema salía `None` y el loop hacía `continue`: el detector del recorte de lectura silencioso —lo que
D-13/D-15 existen para cazar— estaba **apagado para todos los temas**.

| Qué se midió | Antes | Después |
|---|---|---|
| «Recorte de lectura sin declarar» sobre la bóveda de `Almagesto-Prueba` | **(0)** | **(1)** — `ica`, 26 core sin extraer y sin criterio declarado |
| Hallazgos bloqueantes en la misma corrida | 154 | 154 (sin cambio: la categoría es backlog) |
| Sujetos que el detector miraba | 2 de 3 (las estrellas) | 3 de 3 |

**Por qué importa el `(0)`.** El reporte imprime la categoría siempre, con su conteo, y un `(0)` que
nadie midió se lee como veredicto — es el falso limpio que D-43 persigue, acá producido no por un
chequeo que no pudo correr sino por uno que se saltea la mitad de su población **en silencio**.

**Por qué es la misma clase que #338.** #338 encontró exactamente este `None` en el detector de
roll-up y lo resolvió **en línea**, construyendo su lista de sujetos a mano. La regla quedó escrita
dos veces en el mismo archivo y la segunda copia estaba mal: es el molde de #215/#324/#331/#335/#339.
El arreglo no es corregir la segunda copia sino que haya **una**: `cfg.all_subjects()` devuelve
`(kind, slug, name, meta)` y la usan los dos detectores.

⚠ **Lo que sigue afuera, declarado:** los dos call sites viven en `lint.main`, que está en `EXENTAS`
de `mutar.py`, así que ninguna red de mutación los mira — es el hallazgo de #334/#343 otra vez. Lo
que sí se muta es la regla extraída (`cfg.all_subjects`: dirigida ✅, las 3 guardas ✅); el call site
lo cubre `test_recorte_sin_declarar_de_un_TEMA_tambien_se_reporta`, visto morir con `assert 0 == 1`
al devolverle el `meta.get("slug")` a la rama del tema.

## 2026-08-31 · El comentario que prometía delegar, y no delegaba (#347)

**Qué era.** `make_notes._papers_del_sujeto` decía, en su propio comentario, que la pertenencia de un
paper a un tema es *«la misma unión que `concept_rollup_rows` (D-24), y por eso se delega ahí: dos
predicados de pertenencia distintos para el mismo tema es cómo la tabla y el roll-up terminan
discrepando»* — y **no delegaba**: comparaba `methods` y `thesis_links` por **string exacto**
mientras `concept_rollup_rows` usaba `cfg.method_matches` (clave normalizada, #243). Es el defecto
que #243 arregló, vivo en el camino hermano, bajo un comentario que afirmaba lo contrario.

| Qué se midió | Resultado |
|---|---|
| Repro (tema `pca`, paper con `methods: [PCA]`) | `papers_universe('pca','theme')` → `set()` · `concept_rollup_rows('pca')` → el paper |
| Reporte del lint sobre `Almagesto-Prueba` (201 notas de paper) | **sin cambio** — los 90 papers de `ica` escriben el concepto igual, así que ahí las dos formas coincidían |
| Grafías que colapsan bajo `method_key` en ese corpus | 2 de 702 claves (`log-rhk`/`log_rhk`, `s-index`/`s_index`) — ninguna es un tema declarado |
| Ídem en `Almagesto-RV` (908 notas de paper) | 3 de 139 claves; esa instancia no declara temas |

⚠ **Declarado, porque el número es incómodo:** en las dos bóvedas que se pudieron medir el arreglo
**no mueve el reporte**. Lo que cierra es un defecto **latente**, y la población donde muerde ya está
medida: es la de #243 —un concepto `pca` alcanzando **21 papers de 24** y no diciendo nada de los 3
que escribieron `PCA`—. Lo que cambió desde entonces es que ese universo dejó de ser sólo cosmético:
desde #338 el detector de tabla desactualizada compara el `## Papers` estilo ficha de un concepto
**contra él**, así que un falso negativo del predicado se volvía un falso limpio del lint.

**Qué cambió (1.157.0).** El predicado es **uno**: `mn.theme_membership(concept, fm)` devuelve
`(por methods, por thesis_links)` y lo usan los dos. Devuelve el **par** y no un `bool` porque el
roll-up publica por cuál llave entró el paper (`Entró por`, D-24) y colapsarlo le sacaría esa columna
a la única función que puede calcularla. El comentario de `_papers_del_sujeto` ahora describe lo que
el código hace — regla de método 4: un comentario que afirma una cobertura que el código no da es
peor que no tenerlo.

## 2026-08-31 · Tres veces más #243 por string crudo, y una de ellas BLOQUEA (#348)

**Qué era.** Derivado de #347: la pregunta *«¿este nombre denota un concepto/tema declarado?»* estaba
re-implementada **por string crudo** tres veces en `lint.py`, mientras `make_notes.theme_membership`
—desde #347— la contesta por clave normalizada (#243). Las tres, con su repro en bóveda de juguete
(tema `pca`, `concept: pca`, nota `concepts/methods/pca.md`):

| # | Detector | Con `PCA` | Con `pca` | Severidad |
|---|---|---|---|---|
| G1 | `thesis_links` sin página destino | **1 hallazgo** (falso) | 0 | ⛔ **bloqueante** |
| G2 | `sin_extraer_por_sujeto` → «Recorte de lectura sin declarar» | 0 | 1 | backlog |
| G3 | `reclamo_sin_vista` («reclamado y nunca leído») | 0 | 1 | backlog |

G1 es el peor porque **bloquea**: obligaba a "arreglar" trabajo correcto, y desde #347 el framework se
contradecía —el roll-up acumulaba el paper en el concepto y el lint decía que el destino no existe—.
G2 traía además la regla de método 4: su comentario afirmaba *«mismo predicado que
`make_notes._papers_del_sujeto`»* y era falso por **dos** ejes (indexaba crudo, y no miraba
`methods`).

**Población latente en las bóvedas reales** (4 medidas, `method_key` contra el valor crudo):

| Bóveda | Papers | Temas | G1 | G2 | G3 |
|---|---|---|---|---|---|
| `Almagesto-Prueba` | 201 | 3 | 0 | 0 | 0 |
| `Almagesto-RV` | 908 | 0 | 0 | 0 | 0 |
| `Almagesto-Tesis` | 157 | 2 | 0 | 0 | **1** (`ICA` ↔ tema `ica`) |
| `Almagesto-Actividad` | 26 | 0 | 0 | 0 | 0 |

**Diff del reporte del lint, medido antes de dar el arreglo por bueno:**

| Corrida | Bloqueantes antes → después | Qué se movió |
|---|---|---|
| `Almagesto-Prueba` (tal cual) | 154 → 154 | reporte **byte-idéntico** |
| `Almagesto-Tesis` (tal cual) | 1 → 1 | *«Reclamado por un sujeto y nunca leído desde ahí»* **1 → 6**: cinco papers cuyo `methods: [ICA]` reclama el tema declarado `ica` y sólo tienen vista de `ica-ruido` (verificado paper por paper: `2000Ikeda`, `2009Bonhomme`, `2017PhRvE..96d2114K`, `2018IEEEA...625336F`, `2019Pfister`) |
| `Almagesto-Prueba` con G1 forzado (`2025sklearn`: `thesis_links: ica` → `ICA`) | **155 → 154** | desaparece el único hallazgo `ICA → sin página destino`; `methods` sin destino queda en 698, igual |

⚠ **Ningún hallazgo desaparece que no fuera falso positivo**: el único que se va es el G1 forzado.
Lo que aparece —los 5 de `Almagesto-Tesis`— es la subdeclaración que #348 describe, no ruido nuevo.
⛔ **No evaluable, declarado:** `Almagesto-RV` no llega a producir reporte —su `extra_core` está en el
schema pre-D-58 y el loader **rehúsa operar**—, así que ahí sólo se midió la población latente.

**Qué cambió (1.160.0).** Una sola implementación: `cfg.name_index(nombres)` construye el universo
declarado indexado por `method_key` y `cfg.declared_name(nombre, index)` lo consulta —`method_target`
pasa a delegar en ella—. En `lint.py`, `_is_dangling` es **un** predicado para las dos categorías
colgantes (difieren en severidad, nunca en qué cuenta como destino), el índice de sujetos sin extraer
se llena y se consulta por clave, y el reclamo por `methods` entra al set con el **nombre declarado
del tema**, no con la grafía del extractor. Los comentarios quedaron descriptivos: el de G2 dice
ahora que `methods` no se recorre **porque la rama exige `not fm.get("methods")`** —recorrerlo sería
un condicional que no decide nada (red 8)—, en vez de prometer una equivalencia que no existía.


## 2026-08-31 · El `fq` que un tema de método hereda en silencio (#351)

Un tema que declara **`facet:` propia** es, por D-26, un tema de **método**. Si además no declara
`search_fq`, hereda el del objetivo —`database:astronomy` en una bóveda astro—, que acota el
universo **server-side, antes de traer nada**, y ninguna `facet:` puede recuperar lo que ese `fq`
dejó afuera: la faceta clasifica lo ya traído.

**Medido sobre `ica`** (misma query, misma faceta, `fundacional_min_citas: 2000` declarado):

| `search_fq` | universo | core | **por la puerta FUNDACIONAL** |
|---|---:|---:|---|
| `database:astronomy` (el heredado) | 947 | 30 | **0** |
| `database:(astronomy OR physics OR general)` | 2000 | 27 | 1 |
| **`null`** | 2000 | **31** | **2 — incluido `1994SigPr..36..287C`** (Comon 1994, 2297 citas) |

⛔ Con el `fq` heredado la puerta 2 **no abre nunca**: el tema tiene el umbral puesto y la puerta
cerrada por otro lado, sin decirlo. ⚠ Y ensancharlo no alcanza: la literatura de ICA vive en *Signal
Processing*, *Neural Networks* e *IEEE TNN*, que no están en `astronomy OR physics OR general`.

**El costo, ya pagado:** `ica` se ingestó, se sintetizó y se **cerró** sin su canon; los 8
fundacionales entraron a mano después y obligaron a **re-sintetizar el tema entero** al día
siguiente. Nada en el reporte decía que faltaran — el tema traía 900 papers de aplicación astro y la
síntesis se leía completa.

**Qué cambió (1.166.0).** Un **aviso**, no un default nuevo: los tres estados de `search_fq` quedan
intactos (sin declarar → hereda · con valor → ése · `null` → no acota). `query_ads.py <slug>
--theme --probe` lo emite **antes del corte** —la pantalla donde la decisión se toma antes de pagar
descargas (#208)— y el lint lo reporta como **backlog** con su población (`temas`). La cascada de
tres estados se movió a `lib_config` (`ASTRO_FQ`, `fq_value`, `objective_search_fq`) porque el lint
la necesita y no puede importar `query_ads` (arrastraría `requests`): dos implementaciones de esta
regla es cómo un `null` termina significando cosas distintas según quién lo lea.
`cfg.theme_inherited_fq` calla en los **tres** casos que no son hallazgo: sin `facet:` propia,
con `search_fq` declarado —**`null` incluido**, que es una decisión— y con un objetivo que ya no
acota nada (nombrar una exclusión inexistente sería la atribución falsa de la regla de método nº 4).

## 2026-08-31 · La herramienta que ejecuta las redes era la única que no las recibía (#345)

**Qué era.** `CLAUDE.md` acotaba las redes 1 (mutación) y 4 (cobertura) a *«toda función nueva de
`scripts/`»*. Eso dejaba a `tools/mutar.py` —782 líneas, 23 funciones, 70 guardas— **auditando a
todo `scripts/` sin que nadie lo auditara a él**, y a `tests/poblada/test_cobertura.py` corriendo
`coverage run --source=scripts`, o sea sin contar una sola función de `tools/` como ejecutada. #339
había arreglado el **mensaje** (decir «fuera de alcance» en vez de negar un `tests/test_mutar.py`
que existe) y dejó la decisión a la vista; la decisión la tomó el usuario.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Guardas de `tools/mutar.py` sin un test que las distinga (antes) | **5 de 70** | `_directed::if sobreviven`, `_trazabilidad::if not pares` / `if fn is None` / `if vivo` / `if falsas`. Medidas con un driver aparte que movía `ALCANCE`, porque el modo rehusaba. |
| Ídem, después (`--guardas tools/mutar.py`, con la herramienta misma) | **0 de 70** | las cinco se cerraron con test, no con techo |
| Guardas que el splice parsea (`test_toda_guarda_del_ALCANCE_…`) | **2204** = 2134 (`scripts/`) + 70 (`tools/`) | el 1503 anterior se midió sobre `scripts/` solo y un corpus más chico: dos poblaciones, se declara el cambio (regla de método 5) |
| Guardas de `tools/mutar.py` sin test, **medidas sobre las 70** | **9**, no 5 | el conteo del issue era PARCIAL (lo hizo un driver que movía `ALCANCE`): además de las 5, `funciones::if@L102` + 3 cláusulas, `mutar_archivo::if vivo and subset` + 2 cláusulas + `if verbose`, y `_traceability_pairs::or[0]` |
| Población del barrido `--todo`, antes → después | **631 → 655** | +24 (`tools/mutar.py`); `tools/refresh_issues.py` sale por exención declarada |
| Costo del barrido `--todo`, antes → después | **1737 s (28,9 min) → 1951 s (32,5 min)** | +214 s = **+12,3 %**; misma máquina, mismo día, árbol quieto |
| Sobrevivientes del barrido, antes → después | **6 → los mismos 6** | `tools/` no aporta ninguno |
| Funciones sin ejecutar (red 4), al ampliar el alcance | **3 → 4 → 3** | apareció `mutar.py::_copia_del_repo` y se **cerró con test**, no con techo |

⛔ **La exención se DECLARA, no queda por omisión del alcance.** `tools/refresh_issues.py` (59
líneas) es un cliente HTTP contra la API de GitHub, y la **regla de método 1** dice que un cliente
de red se prueba **contra el servicio real**: un test con la red falseada validaría que el cliente
funciona, no que el contrato se cumpla, así que mutarlo sólo mediría si el doble está bien escrito.
Vive en `tools/mutar.py::EXENTOS_MODULO`, con su motivo textual, y de ahí la leen **las dos** redes
—la 4 importa `mutar.ALCANCE` y `mutar.module_exemption` en vez de repetirlos, que es el molde de
#215/#324/#335: la misma regla en dos copias ya divergió tres veces acá—.

El estado nuevo se ve desde afuera: `scope_refusal` tiene hoy **tres** estados con tres acciones
opuestas —*fuera de alcance* (`docs/`, la raíz: nada que escribir) · *exento* (leé el motivo y
decidí si sigue valiendo) · *sin `tests/test_<mod>.py`* (hueco real: escribí el archivo)—, el
barrido **nombra** al exento con su motivo antes de sacarlo de la población, y una selección **toda**
exenta sale *no evaluado* (rc 2): un 0 sobre cero mutantes comparado contra el techo del ratchet
sería el falso limpio adentro del detector de falsos limpios.

⚠ **Se muerde la cola y no pasa nada, por construcción.** `mutar` copia el repo a un tmpdir y muta
**el gemelo**; el proceso que decide corre desde el árbol real, sin mutar. Lo que la mutación de
`tools/mutar.py` afecta es sólo lo que los tests de la copia importen —`tests/test_mutar.py` hace
`sys.path.insert(0, .../tools)` relativo a su propio archivo, así que importa la copia mutada—. O
sea: el auditor es el árbol real y el auditado es la copia, y la herramienta se audita a sí misma
sin ninguna capa nueva.

⛔ **Lo que el barrido dejó a la vista y NO es de este issue: el gate de mutación ya salía rojo en
`main`.** La corrida «antes» —sobre `scripts/` solo, sin una línea de este cambio— midió **6
sobrevivientes contra un techo de 3**. Tres son las fronteras de red conocidas y declaradas; los
otros tres entraron en tandas anteriores sin que nadie corriera el barrido:
`fetch_web.py::content_type`, `lint.py::_alias_idx_cached`, `make_notes.py::_celda_idx`. El techo
**no se movió** —subirlo para poner verde un rojo es lo que `tools/mutacion-ratchet.yaml` prohíbe
explícitamente—, así que queda declarado y con dueño: se cierra con test, en su propia tanda.

⚠ **Y el costo documentado estaba vencido**: 11,3 min / 464 funciones (2026-08-28) contra 28,9 min /
631 hoy sobre el mismo `scripts/`. Lo que cambió no es la herramienta sino la suite — el tier 0 pasó
a **63 s** y cada sobreviviente de la etapa 1 la paga entera. Se declaran las tres mediciones en vez
de elegir una (regla de método 5).

⛔ **La red 4 se angostaba sin ponerse roja.** Mutando `--source={','.join(mutar.ALCANCE)}` de vuelta
a `--source=scripts`, `tests/poblada/test_cobertura.py` seguía **en verde**: el conteo bajaba y el
ratchet pasaba igual, así que la red podía perder `tools/` entero sin que nada avisara. Es INV-40
adentro de la red que mide cobertura. Se cerró haciendo que `_sin_ejecutar` **declare su población**
—si un directorio de `ALCANCE` no aparece en el reporte de `coverage`, aborta con D-43 en vez de
publicar un cero sobre una población más chica—.
## 2026-08-31 · El detector de párrafo duplicado marcaba lo que estampa el framework (#349)

**Qué era.** *«Forma del artefacto: marcador sin cerrar o párrafo duplicado»* comparaba el arranque
de cada párrafo contra **toda la nota**. En una nota de paper con varias vistas (#239), cada vista
estampa su propia línea estructural —el bloque `**Ejes:**` con los ejes que la lente preguntó y la
fuente calló, y las salvedades chequeadas de #213—, y esas líneas son idénticas **por
construcción**.

**Medido** sobre `Almagesto-Tesis` (2026-08-31, 165 notas), con el `lint.py` de 1.164.0 corrido
contra esa bóveda:

| Nota | Vistas | Hallazgos | Qué línea |
|---|---|---|---|
| `2001HyvarinenKarhunenOja` | 3 | 2 | `- ⚙ verificada: el PDF tiene 503 página(s)…` · `- **rv:** _(sin datos)_` |
| `2010ComonJutten` | 4 | 4 | `- **rv:** _(sin datos)_` ×3 · `- ⚙ verificada: … 824 página(s)` |
| `2026A&A...705A.234O` | 2 | 1 | `- PREPRINT: el PDF lleva la marca de agua 'arXiv:…v1'` |

**7 hallazgos, los 7 falsos positivos** — el 100 % de la categoría en esa bóveda.

**Por qué el corte es por ámbito y no por prefijo exento.** El issue ofrecía las dos vías. La lista
de prefijos que proponía (`- **<eje>:**` y `- ⚙ verificada:`) **ya estaba incompleta sobre el corpus
que la motivó**: el hallazgo de `2026A&A...705A.234O` es `- PREPRINT: …`, una salvedad no
estructurada que no matchea ninguno de los dos. Una lista de excepciones hay que mantenerla y falla
en silencio cuando el estampador gana una forma nueva; el ámbito no.

**Diff medido, `Almagesto-Tesis`:**

| Categoría | Antes (1.164.0) | Después (1.167.0) |
|---|---|---|
| Forma del artefacto: marcador sin cerrar o párrafo duplicado | 7 | **0** |

⚠ **Precisión antes/después:** 0/7 accionables → 0 hallazgos. No se perdió ningún verdadero
positivo porque en esa bóveda no había ninguno; lo que la red prueba es que el caso real sobrevive
—el párrafo repetido **dentro** de la misma vista sigue reportándose, y el ámbito de la prosa normal
no cambió—.

**Qué cambió (1.167.0).** `cfg.duplicate_paragraphs` indexa por `(ámbito, arranque)`: el ámbito es
`""` para el cuerpo de la nota, la línea del `## Vista — <sujeto>` dentro de una vista, y
`vista + ### Lente — <énfasis>` dentro de una segunda lectura (#239). El `###` sólo corta **dentro**
de una vista: fuera, es prosa normal y no parte nada.

## 2026-08-31 · «Segunda mano sin marca» preguntaba por el PAPER, no por el valor (#350)

**Qué era.** El aviso se emitía por par (bloque citante, bibcode) cuando **la vista de ese bibcode
tenía ALGÚN valor de segunda mano**, en cualquier parte. O sea que contestaba *«¿este paper tiene
alguna segunda mano?»* en vez de *«¿el valor que ESTA línea toma es una de ellas?»*. Con la mayoría
de las fuentes fundacionales llenas de atribuciones a terceros —lo normal en un survey o un
handbook—, casi toda línea que citara una de ellas disparaba.

**Medido** sobre `Almagesto-Tesis` (2026-08-31), con el `lint.py` de 1.164.0:

```
hallazgos                : 399        (el issue midió 398; el corpus creció en una nota)
líneas distintas de prosa: 307
bibcodes distintos       :  82
por nota                 : ica-ruido 155 · ica 137 · hd_40307 107
pares (afirmación, bibcode) en esas 3 notas: 463   → 86 % de disparo
```

**Diff medido, misma bóveda, mismos pares:**

| | 1.164.0 | 1.168.0 |
|---|---|---|
| Hallazgos | **399** | **16** |
| Tasa de disparo sobre los 463 pares | 86 % | 3,5 % |
| Población declarada | «sobre 8 notas de entidad» | «sobre **399 pares** (bloque citante, bibcode)» |

**Precisión antes/después, clasificada a mano abriendo la nota y la vista** (es juicio, y se declara
como tal): de los 7 hallazgos que el issue revisó, **1 accionable** (≈14 %); de los 16 de hoy,
**≈10 accionables** (≈63 %) —el `⚠verificar` que faltaba en una edad tomada de Bonfanti, un $T_{eff}$
de PASTEL, la zona habitable calculada con las recetas de Selsis, tres apariciones del período de
Tuomi, el $\log R'_{HK}$ de Noyes—, **4 falsos** (colisión numérica: el mismo número significando
otra cosa en las dos puntas) y **2 dudosos**.

**Qué se descartó y por qué, todo medido sobre el mismo corpus:**

| Recorte | Hallazgos | Motivo |
|---|---|---|
| cruce crudo de cifras | 110 | los años de cita (`2009`, `2013`) cruzan con cualquier bloque |
| sin años | 78 | quedan las referencias `[27]`, los tags `(6.18)` y los localizadores `Sect. 2.3` |
| sin referencias/tags/localizadores | 47 | queda `Gl 725` — una designación de catálogo es un **nombre** |
| sin designaciones | 26 | quedan las cifras de una o dos significativas (`0,1`, `4,5`) |
| + una específica **o** dos de la misma fila | **16** | lo que se publica |

⛔ **Y el decimal castellano vive DENTRO de la matemática:** la bóveda escribe `$P = 4{,}3115$` —las
llaves son lo que evita que LaTeX espacie la coma—, así que leído crudo son dos números y **ningún
valor de una ficha real cruzaba**. Es la cuarta forma de la ceguera al markdown que persigue la
regla de método 4 (#168/#276/#283/#309); deshacerla es lo que hizo aparecer los hallazgos reales
(26 contra 11 sin ella).

**Qué cambió (1.168.0).** `lib_blocks.second_hand_lifted(bloque, filas, atribuido=…)` devuelve las
filas cuyo **valor** el bloque parece levantar, con el literal que cruzó; `quantities` limpia lo que
no es una cantidad afirmada y `cited_names` extrae apellidos **en posición de cita** (anclados a un
año o a un «et al.», para no necesitar una lista de palabras capitalizadas). El lint pasa además los
primeros autores de los `[[bibcode]]` que el bloque cita: la prosa que dice *«reclamadas por
[[2013A&A...549A..48T]]»* nombra a Tuomi sin escribirlo. La categoría declara su población en
**pares**.

## 2026-08-31 · El gate de mutación salía rojo en `main` y nadie leía el resultado (#352)

**Qué era.** La corrida «antes» de #345 —sobre `scripts/` solo, con el cambio stasheado— midió **6
sobrevivientes contra un techo de 3**. Tres son las fronteras de red declaradas; **tres eran nuevos
y de tandas anteriores**: `fetch_web.py::content_type`, `lint.py::_alias_idx_cached`,
`make_notes.py::_celda_idx`. O sea tres funciones que se podían **vaciar enteras** sin que ningún
test muriera. El ratchet hacía su trabajo —el rojo era real desde hacía varias tandas— y el defecto
no era el techo sino que **nadie corría el barrido**: la misma forma que el tier `poblada`, *una red
que nadie corre no es una red*.

**Las tres sobrevivían por motivos DISTINTOS, y conviene no mezclarlos** (regla de método 5):

| Función | Por qué ningún test la mataba | Qué la mata ahora |
|---|---|---|
| `fetch_web.content_type` | los **dos** tests de #242 la **monkeypatchean** (`lambda url: "application/pdf"`), así que la suite nunca la ejecutó: entraba en la población de la red 1 sin estar de veras en la de la red 4 | `test_content_type_normaliza_lo_que_anuncia_el_servidor` + 2: `urlopen` falso que anuncia `Application/PDF; charset=binary `, y se exige `application/pdf`, el método `HEAD` y el `""` de «no se sabe» |
| `lint._alias_idx_cached` | **la mutación no cambia el veredicto del lint**: `method_target(nombre, None)` re-construye el índice solo, así que vaciarla deja el reporte idéntico —sólo más lento—. Lo único que la función promete es lo que ningún assert miraba | `test_el_indice_de_alias_se_construye_una_sola_vez_por_corrida` + `test_el_indice_vacio_igual_se_cachea`: cuentan las construcciones |
| `make_notes._celda_idx` | nada en la suite miraba `index_tables`/`_index_stars`: `restamp_index` se ejerce de refilón en un test de `lint` que no lee las celdas | `test_la_celda_del_indice_marca_el_valor_ausente` + 2 (incluye la fila estampada entera) |

⛔ **La del medio es la que enseña algo, y es la que el issue avisó de antemano: dos garantías, y la
mutación mata una sola.** `_alias_idx_cached` promete (a) devolver el índice bueno y (b)
construirlo **una** vez por corrida. Un test que hubiera chequeado sólo el veredicto —el reflejo
natural— habría quedado **verde con el cuerpo vaciado**: exactamente el test que pasa por
construcción que esta red existe para cazar. El assert que hace al test significar algo es el
**conteo**.

| Qué se midió | Número | Salvedad |
|---|---|---|
| Construcciones de `concept_alias_index` en una corrida de `lint.collect()`, con caché → vaciada | **1 → 9** | corpus sembrado: 3 fichas × 3 `activity_indicators_expected`. El 9 es 3×3: escala con la bóveda, no es constante |
| Ídem con la bóveda **sin un solo concepto** (el centinela `or {"__vacio__": ""}`) | **1 → 9** | sin el centinela, `not _alias_idx` sigue siendo verdadero para siempre: la caché no cachea **nunca** justo en la bóveda joven |
| Guardas de las tres funciones sin test que las distinga (`--guardas`) | **0 de 1** | `_celda_idx` y `content_type` salen **no evaluado** (rc 2): no tienen condicional mutable, y eso NO es un verde (D-43) |
| Sobrevivientes del barrido completo, antes → después | **6 → 3** | = el techo. Los 3 que quedan son las fronteras de red conocidas y declaradas: `citation_index._fetch_ads_default`, `_fetch_oa_default`, `fetch_web.fetch` |
| Población del barrido, `alcance` declarado → real | **464 → 672** | 648 (`scripts/`) + 24 (`tools/`), exento declarado aparte. El campo `alcance` del ratchet estaba vencido desde el 2026-08-28: **AUD-35 por tercera vez, en el archivo que lo documenta** |
| Costo del barrido `--todo`, 2026-08-28 → hoy | **11,3 min / 464 → 29,9 min / 672** | = 1,47 → **2,67 s por mutante**. No comparables: cambió la población **y** el costo unitario (el tier 0 pasó a ~63 s y cada sobreviviente de la etapa 1 la paga entera). ⚠ La máquina no estuvo ociosa (el tier `poblada`, 203 s, compartió CPU): 1794 s es un **techo** del costo limpio |

⚠ **Las tres se vieron morir por su propia línea antes de contarlas** (regla de método 3), con el
mensaje del fallo a la vista: `AssertionError: el índice se re-construyó 9 veces: la caché no está
cacheando` · `assert None == '—'` · `assert None == 'application/pdf'`. `tools/mutar.py --dirigida`
sobre los tres módulos confirma después: *«murieron todas en su propio test»*.

⛔ **Lo que este issue NO cerró y queda declarado: la cadencia.** `CLAUDE.md` dice *«a pedido, y
recomendado al cerrar una tanda»*, y en la práctica *a pedido* fue *nunca* durante varias tandas —
que es cómo se acumularon estos tres. El techo no era el problema: el problema es que ningún momento
del flujo **obliga** a mirar el resultado. Sigue siendo decisión abierta.

⚠ **Y el `alcance` del ratchet no lo chequea nada.** El número vive en un string de prosa
(`alcance: "TODO scripts/ — 464 funciones…"`) mientras `mutar.funciones` sabe contar la población
real; nada cruza los dos, así que la única forma de detectar el desfasaje es que alguien lo lea. Es
el mismo hueco que AUD-35 y el que #345 volvió a encontrar. No se cerró acá (sería otro frente):
queda anotado con su mecanismo.

## 2026-09-03 · Bajar el ruido de la acusación del `.txt` mide RUIDO, no sensibilidad (#364/#388)

Los tres filtros deterministas de 1.179.0 —empalme de columnas, comillas TeX, ligaduras— se
midieron sobre `Almagesto-Tesis`:

| | avisos del carril `.txt` |
|---|---|
| antes | 231 |
| después | **155** |

y `icasso.md`, la nota donde los cuatro casos se habían verificado abriendo el PDF, pasa de **4 a
0**.

⛔ **Lo que esa medición NO mide, y hay que decirlo:** el **verdadero positivo** de #364 —«power line
interferences» donde el PDF dice «artifact»— ya se había corregido en la nota y en el JSON el
2026-08-31, así que **no está en el corpus**. Sobre esta bóveda se mide *cuánto ruido se saca*, y la
*sensibilidad* la sostiene sólo el test unitario que reconstruye ese caso
(`tests/test_lib_quotes.py::test_el_borde_de_palabra_sigue_acusando_lo_que_DEBE`). Un lector que
tome el 231 → 155 como evidencia de que el detector sigue cazando lo que debe estaría leyendo de
más.

Lo señaló quien validó la migración en la instancia. Es la regla de método nº 5 aplicada a una
medición propia: cuando el corpus no puede contestar la mitad de la pregunta, se declara cuál mitad.

⚠ Los **155** restantes siguen **sin clasificar**: que bajen no los vuelve falsos. Junto con las
**129** citas de extracción que el cruce de #359 acusa, son deuda de `maintain` y piden abrir PDFs
de a uno.

## 2026-09-11 · El detector de SEGUNDA MANO no podía llegar a cero (#433)

**Cómo se midió.** En la instancia `Almagesto-Tesis` (2026-09-09) se cerró la categoría entera
leyendo **los 66 hallazgos uno por uno, con un agente por nota** (`rv-doppler` 21, `hd_40307` 15,
`gj_581` 13, `harps-drs` 10, `ica-ruido` 6, `ica` 1). Lo que había detrás:

| clase | n | qué es |
|---|---|---|
| **real** | 20 | la ficha daba como del paper citante un valor que es de otro; se arregló nombrando al dueño |
| **ya atribuido** | 6 | el bloque ya decía de quién es, en una forma que el detector no acreditaba |
| **coincidencia** | 40 | el número cruzó por casualidad (6,3 de $\eta_\oplus$ contra 6,3 pc de distancia; 4000 K de $T_{eff}$ contra 4000 líneas del CCD) |

Los 20 reales valieron la pasada: entre ellos, dos períodos presentados bajo Dawson & Fabrycky que
son de Howard 2010 y McArthur 2004, y un estimador presentado como de Beckmann 2004 que es el PPCA
de Tipping & Bishop 1999.

**El número que motivó el fix:** después de arreglar los 20, **48 de 66 seguían listados**. 40 son
coincidencias —el bloque no toma ese valor de nadie, así que **no hay nada que escribir** que las
saque— y 8 son atribuciones cuyo dueño no es «apellido + año»: una compilación (`PASTEL`), un
documento (`HARPS detector final design review (ESO)`), personas citadas sin año (`Dean, Kowalski y
Pell`). Para esas tres formas `cited_names` devuelve el conjunto vacío, o sea que la rama de crédito
era **inalcanzable por construcción**.

**Qué cambió (1.256.0).** Dos mitades, cada una contra una de las dos clases: `attribution_terms`
acredita por apellido, `[[bibcode]]` linkeado, nombre propio o sigla (cierra las 8), y
`segunda_mano_revisada: [{ref, que, motivo}]` firma lo que el detector no puede decidir (cierra las
40). Identidad `(ref, que)` y no el ancla: un ancla hashea el bloque, así que la firma se vencería
en el próximo reflow por una revisión que sigue valiendo.

⛔ **Lo que NO se hizo, y por qué:** acreditar por una **forma genérica** («promedio de literatura»).
La celda que no nombra a nadie no tiene término distintivo que buscar, así que el crédito sería por
la palabra — y el bloque que levanta un valor en silencio también habla de la literatura. Esa clase
la cierra la escotilla, que es juicio firmado y no heurística.

⚠ **Lo que esta medición no dice:** cuántos de los 48 eran coincidencia se sabe porque alguien los
leyó. La tasa de disparo del detector **sobre un corpus nuevo** no se re-midió acá.

## 2026-09-11 · `--resolver` direccionaba por ANCLA, y un ancla es un bloque (#434)

**Cómo se midió.** Cerrando una **ronda ciega completa** de `harps-drs` en la instancia
(2026-09-10): 158 pares, 22 fuentes.

| | n |
|---|---|
| filas del hermano | 158 |
| `acota` de la ronda | 20 |
| resolubles con la herramienta | 15 |
| **irresolubles** (ancla compartido con una `contextualiza`) | **5**, sobre 4 anclas |

El caso: el bloque «Post-procesado en vez de re-reducción: dónde se engancha» cita
`2023A&A...678A...2C` y `2021A&A...653A..43C`; el fan-out le dio `acota` a la primera y
`contextualiza` a la segunda. **Mismo ancla, dos clases**, y `--resolver` rehusaba —haciendo bien:
no podía saber a cuál—. Esas 5 `acota` no se podían marcar resueltas **por ningún medio**, así que
`verif_counts` las contaba pendientes para siempre; en las 5 la condición **sí** estaba resuelta en
la prosa, con cita y página.

**Qué cambió (1.256.0).** La dirección es `(ancla, bibcode)` (`lb.row_key`), la clave que `Row` ya
tenía. `<ancla>=` sigue valiendo y ahora resuelve la única `acota` del bloque aunque una
`contextualiza` comparta el ancla (el 100 % de los 5 casos medidos); con **dos `acota`** rehúsa
nombrando los bibcodes y se desambigua con `<ancla>:<bibcode>=`.

⚠ **El otro lado del mismo bug, que la medición no vio porque nadie lo ejercitó:** `_rewrite_rows`
indexaba los cambios por ancla, así que escribir una celda la escribía en **todas** las filas del
bloque. `row_key` es una sola función para las dos mitades — la regla duplicada ya divergió tres
veces en este repo (#215/#324/#335).

## 2026-09-11 · Una propuesta leída de un artefacto versionado no se podía cerrar (#435)

**Medido** en una bóveda real (2026-09-10), `python scripts/proposals.py` → **62 propuestas**, sobre
275 notas y 264 notas de paper:

| productor | lee | n | ¿se cerraba al firmar? |
|---|---|---|---|
| `scope_requests` | `raw/extraccion/**` (versionado, #311) | 59 | **no** |
| `refutations` | `vistas[].refuta` (add-only) | 1 | **no** |
| `empty_axis_cells` | la tabla `## Inventario por eje` de la nota | 2 | **sí** |

**60 de 62 eran permanentes.** El tercero es el contraejemplo que muestra qué forma tiene una
propuesta cerrable: lee la **nota**, y cuando la celda se llena desaparece sola.

**El caso reproducible.** `2012ApJS..200...15A` tenía `refuta: ["GJ 581"]`; se firmó la decisión con
el comando que la propia propuesta imprime como `→`
(`triage.py gj_581 --drop-core … --reason …`), el comando hizo lo suyo y dejó el motivo en
`vault/config/registro/gj_581.yaml`, versionado — y `proposals.py` **seguía listando la misma
propuesta con el mismo `→`**. Mecanismo, leído en el código:
`grep -nE "load_themes|load_registro|decisiones|registro" scripts/proposals.py` → **cero hits**.

**Qué cambió (1.256.0).** `refutations` cruza contra `decisiones` del registro del sujeto, y para eso
necesita `cfg.subject_slug`: el reclamo lleva el **nombre** (`GJ 581`) y el registro va por **slug**
(`gj_581`) — ese salto era el que hacía que la firma no se encontrara. Lo firmado se lista **aparte**
(AUD-207). Para `scope_requests` el cruce **no es decidible** —la firma es el `alcance` de
`themes.yaml`, texto libre— así que la pantalla lo **declara** (D-43) y cada fila trae el alcance
vigente al lado, leído con la misma función que el re-estampado (`cfg.declared_scopes`).

⚠ **Lo que NO se hizo:** filtrar `scope_requests` por una heurística de «esto ya se concedió». Un
filtro que adivina mal **pierde el pedido**, y un pedido que nadie lee se pierde por definición
(#328): ahí la dirección segura es dejarlo pendiente y declarar por qué.

## 2026-09-11 · El backlog más grande del repo no tenía comando (#436)

**Medido** reemplazando **11 preprints** por su versión de editor en una bóveda real (2026-09-10),
con los PDF que aportó el usuario. Todo corrió desde un script de scratch **no versionado**, porque
el `→` de #298 manda a `fetch_pdf.py <slug> --force` y ése no aplica al caso normal: la copia del
editor está tras paywall.

| | |
|---|---|
| categoría #298 | **161 de 264** notas de paper (la más grande de la bóveda) |
| papers reemplazados | 11 |
| pares de verificación que caducan | **76** (~7 de mediana por paper) |
| notas afectadas | 6 (`ica` 24, `ica-ruido` 15, `gj_581` 15, `rv-doppler` 14, `icasso` 6, una query 2) |
| extrapolado a los 70 de prioridad alta | del orden de **500 pares** |

**Las tres piezas que se contradecían** (leídas en el código, no supuestas):

1. el PDF vive bajo **cada slug** que ingestó el paper (`2010ApJ...722..937D` bajo `gj_581` y
   `rv-doppler`; `2023A&A...675A.187O` bajo `ica` e `ica-ruido`) y **nadie lo enumeraba**;
2. `extract_fulltext.py` toma **slug** y su `--force` re-extrae el slug entero, lo que vence las
   anclas de fuente (D-20) de **todos** los papers del tema. El workaround que quedó —borrar el
   `.txt` y correr sin `--force`— no estaba documentado en ningún lado;
3. la guarda de #383 **no puede disparar** en la mayoría de la bóveda: **247 notas con PDF y sólo 25
   con `pdf_sha`**, así que en las otras 222 el reemplazo es invisible y la nota sigue diciendo
   `pdf_source: eprint` sobre un PDF de editor. Falso negativo estructural, no caso borde.

⛔ **Y la inconsistencia que no levantaba nadie:** `raw/extraccion/**` es versionado y no regenerable
(#311), así que después del reemplazo la bóveda tiene una extracción que cita `p. 5` de un documento
que ya no está, mientras el PDF nuevo pagina por volumen (Cardoso 1998 arranca en la **2009**; Dawson
2010 en la **937**; HePPCAT en la **4819**). Las citas textuales siguen bien —`contrast --validar` dio
**0 alteraciones** en las cinco notas tocadas— y **todos los localizadores quedan mal**:
`verify-citations` chequea que la fuente lo **diga** y `--validar` que la cadena no esté **alterada**,
y las dos cosas son ciertas con la página apuntando a la nada.

**Qué cambió (1.256.0).** `scripts/replace_pdf.py` + `extract_fulltext --bibcode`, y el lint reporta
la extracción marcada `_paginacion`.

⚠ **Dos desvíos respecto de lo que pedía el issue, con su motivo:** el rastro va a la nota del
**paper** y no al registro de un sujeto (un PDF es compartido por todos los slugs que lo ingestaron,
así que el registro guardaría N copias de un solo hecho y va por sujeto; la nota es versionada y es
lo que el consumidor lee), y la extracción **no se re-pagina**: se marca. Re-paginar exige volver a
abrir las páginas, que es el paso caro que #205 dejó como único camino de lectura.

## 2026-09-11 · El gate que podía correr en 0,2 s costaba 11 minutos de CI (#438)

**Cómo se midió.** Al cerrar la tanda #433-#436, que agrega tres categorías al lint:

| | |
|---|---|
| tier 0 (`pytest tests/`) | **2890 passed**, ~2 min — verde |
| job `poblada` del CI | **failure** en **11 min 5 s** |
| qué falló | el golden del lint (le faltaban las 3 categorías nuevas) y los conteos publicados (132 contra 135) |

`pytest.ini` deselecciona `poblada` a propósito, así que el loop de desarrollo **no puede ver** esos
dos artefactos y el tier completo se corre al cerrar la tanda — en la práctica, después del push.
No era la primera vez: el handoff de la tanda #420-#426 anota *«golden regenerado UNA vez en la
tanda»* como paso a mano.

**La medición que decidió el fix** — la lista de categorías del lint es **independiente del corpus**:

```
lint.collect() sobre el vault del template : 135 categorías · 41 bloqueantes · 4 SEV_CIERRE
lint.collect() sobre un toy_vault (tier 0) : 135 · 41 · 4
lint.collect() sobre el corpus sembrado    : 135 · 41 · 4
```

y de las 135 categorías, las que **no** aparecen por título en `golden/lint_seed42.md` son **0**. O
sea que las dos mitades que rompen el CI son decidibles sin sembrar nada.

**Qué cambió (1.256.2).** `tests/test_conteos_publicados.py` en tier 0: los tres conteos publicados
(`tests/README.md`, `docs/contrato.md` INV-41) y la **cobertura de títulos** del golden, en **0,2 s**.
Los asserts se **movieron**, no se copiaron: en `tests/poblada/test_conteos_exactos.py` quedan los
números que sólo ese tier conoce (las anomalías del generador y el ruido declarado), así que cada
número lo afirma un solo test.

**Visto morir por la línea que prueba** (regla de método 3): agregando una categoría de prueba a
`lint.collect()`, tier 0 falla en 0,2 s con *«el lint tiene 136 categorías y `tests/README.md` dice
otra cosa»* y *«1 categoría(s) del lint NO están en el golden — regeneralo con `UPDATE_GOLDEN=1 …`»*,
nombrando la categoría.

⚠ **Lo que NO se movió, a propósito:** el golden **completo** (mensajes, conteos por categoría,
poblaciones) sigue en `poblada` — esa mitad es la que caza una regresión de comportamiento y depende
del corpus sembrado.

## 2026-09-11 · `replace_pdf` prometía un rastro que no escribía, y no miraba lo que sacaba (#437)

**Medido en la instancia al validar #436** (v1.256.0). Dos huecos del mismo comando:

1. **La promesa vacía.** El docstring de `replace()` decía *«and the signed `pdf_reemplazo`»* y
   `grep -rn pdf_reemplazo scripts/ tests/ docs/` daba **una** aparición: esa. El `--reason`
   sobrevivía en `_paginacion` y en stdout; la nota del paper —lo que viaja y lo que lee quien
   consume la afirmación— no decía que el PDF se reemplazó ni por qué. Regla de método nº 4 con el
   docstring de contrato: un mapa que atribuye mal es peor que uno vacío.
2. **La copia del editor puede ser PEOR.** El único reemplazo que hubo que **revertir** el
   2026-09-10 fue `2014Sci...345..440R`: la copia de *Science Express* tiene **7 páginas y no trae
   los Supplementary Materials**; el preprint tiene **33** y la ficha cita **§S1.1**. Sin marca de
   arXiv y con otro sha, pasaba las dos rehusadas — y habría dejado la ficha citando una sección
   que el documento nuevo no contiene, con 9 pares vencidos de yapa.

**Qué cambió (1.257.0).** `pdf_reemplazo` se **escribe** (add-only, con `paginas: 33 → 7`) y el lint
cruza la marca de la extracción contra la firma de la nota; `page_warning` compara páginas **antes
de copiar** —el saliente está en disco sólo en ese instante— y **avisa, no rehúsa**: una copia del
editor más corta puede ser legítima, y el que decide es quien mira. El conteo es UNA función
(`cfg.pdf_page_count`): el `pdf_paginas` del cosechador lo hacía inline.

**El tercer hueco, decidido con el usuario (1.257.1):** «cambiada» se mide contra el PDF que está
en disco, no contra la lectura vieja. En `quote_verdict` —la única implementación, #324— cuando el
prefijo viene SÓLO de extracciones marcadas `_paginacion`, el juez pasa a ser el `.txt` del
documento nuevo: verbatim → pasa; arranque igual y cola distinta → **bloquea** (`txt_nuevo`);
silencio → `extraccion_vieja`, la marca `⚠verificar en el PDF`, nunca «pasa». La atribución movida
bloquea igual. Lo que NO se hizo: degradar siempre (el gate no mordería nunca en esas fuentes) ni
re-leer (es el paso caro, y el alcance que imprime `replace_pdf` ya es esa lista).

⚠ **Discrepancia de medición, declarada y después NO reproducida (regla 5 → #439):** en la
sesión, `mutar --guardas` reportó viva `page_warning::if@L141` y la misma mutación a mano la mataba.
Re-medido el mismo día con el árbol quieto: las 4 guardas de `page_warning` **mueren**. Queda como
*no reproducido*, no como bug del tooling. Lo que sí era real —y parecía lo mismo— está en #439.

## 2026-09-11 · Los tests de `quote_verdict` vivían donde `--guardas` no mira (#439)

**Cómo se encontró.** Cerrando #437, `mutar --guardas` sobre `lib_quotes` acotado a `quote_verdict`
reportó **9 guardas vivas** del juez de citas (#324). Primero lo anoté como discrepancia del tooling:
dos mutadas a mano mataban un test. **No era el tooling** — esos tests vivían en
`tests/test_lib_config.py` (donde `quote_verdict` se re-exporta) y `--guardas` mira
`tests/test_lib_quotes.py`, que no tenía ninguno. La medición de #333/#324 «las guardas mueren» se
hizo contra un archivo que no las ejercita.

**La regla:** un test vive en el archivo del módulo que prueba, o las redes que miran por módulo
(dirigida, guardas) no lo ven — INV-101 aplicado a dónde vive el test. Enumerado por AST (función
pública de `scripts/<mod>.py` que algún `tests/test_*.py` llama y `tests/test_<mod>.py` no):

| | |
|---|---|
| módulos | **11** |
| funciones | **36** (`lib_config` 12, `lib_quotes` 10, `lint` 3, `make_notes` 3, siete con 1) |

Para las 36, la red 1 y la de guardas estaban ciegas y la de cobertura (red 4) las daba por
ejecutadas: el verde no decía nada sobre si sus tests las distinguen.

**Qué cambió (1.258.0).** Los tests de `lib_quotes` se mudaron a su archivo y se cubrió lo que
quedó vivo; y un gate de tier 0 con ratchet (`tests/test_tests_en_su_archivo.py`,
`tools/tests-ratchet.yaml`) mecaniza la regla: el conteo sólo baja, y una función NUEVA testeada
desde otro archivo pone el test en rojo aunque el total no suba.

## 2026-09-11 · El backfill de #437 escribía la mitad que ningún chequeo mira (#440)

**Medido en la instancia al validar v1.257.1:** los **15** reemplazos preprint→publicado hechos a
mano el 2026-09-10 (el comando no existía) quedaron con `pdf_source: publisher` y nada más —
`pdf_reemplazo` en **0**, `_paginacion` en **0 de 288** extracciones, `extraccion_despaginada` =
`(0)`. Las dos mitades de #437 se disparan por `_paginacion` en la **extracción**, y la guía de
migración mandaba backfillear la **nota**. El fix era correcto e **inerte** justo donde se midió el
problema: los 23 pares de copyedición seguían juzgados por la lectura del preprint.

**La regla:** una marca que un chequeo usa para decidir tiene que existir también en los casos
anteriores al comando que la estampa, o el chequeo declara que no los mira. La llevan
`_paginacion`, `_cambios` del ground-truth (AUD-42) y `versions_disponible` (#298).

**Qué cambió (1.258.1).** `replace_pdf.py --backfill`: estampa las dos mitades sin tocar el PDF ni
re-extraer, con `sha_anterior: "?"` donde se perdió (no se inventa: con `?` la marca sigue siendo
decidible para los dos lectores, lo que se pierde es sólo el «cuál documento era»). Un solo
escritor de la firma (`sign_note`) para el reemplazo y el backfill.

## 2026-09-11 · Dos devueltos por la instancia con el fix instalado (#430, #435)

**#430, tercera vuelta.** Con el fix de v1.250.0 adentro, `--restamp-section` volvió a comerse el
backtick de apertura de `ica-ruido.md:665` **dos veces en vivo** (`c8d1eec` bajo v1.254.0, y otra
vez a mano bajo v1.256.0). Repro: `lb.subsection_split("… cuerpo: \`(inferencia de [[b1]], [[b2]])\`.",
"Inferencias declaradas")` → `'(inferencia de …)\`.'`. Mecanismo: el mapa plano→original apunta al
primer carácter **no adorno** de la prosa (`(`), y el adorno que lo precede en el original —que la
normalización se comió— quedaba fuera del corte. Fix (1.258.2): el offset retrocede sobre el adorno
pegado al arranque; el de cierre de un token anterior no entra porque siempre hay un separador entre
medio. Test con la línea exacta de la instancia.

**#435, devuelto.** `cfg.subject_slug('GJ 581')` → `'GJ 581'`: la clave de `stars.yaml` es el
**nombre** canónico y el slug es un campo (`themes.yaml` sí está indexado por slug), y la función
devolvía la clave. `dropped_signature` buscaba `registro/GJ 581.yaml`, no encontraba nada, y la
propuesta firmada el 09-10 seguía pendiente: **60 de 62 seguían permanentes** — el número del issue
no se había movido. El test no lo vio porque su doble estaba indexado por slug y con `name`, la
forma de `themes.yaml` (regla de método nº 2: el doble con otro contrato esconde el bug en la
diferencia). Fix (1.258.2): `subject_slug` y `declared_scopes` (el segundo portador, nombrado por la
instancia) tratan la clave como nombre y sacan el slug del campo; los dobles se derivan de la forma
real (`conftest.STARS`); regla firmada en `tools/portadores.yaml` con `star_by_slug` como
implementación canónica y nueve portadores enumerados.

## 2026-09-11 · Un dato que el repo ya tiene no se le pide al operador (#441)

**Medido en la instancia** al cerrar #440: `--backfill` sobre los 15 reemplazos a mano y **los 15
salieron con `sha_anterior` real, ninguno `?`** — pero el sha lo recuperó el validador con un script
aparte, mientras la guía y el comando asumían que se había perdido. Mecanismo: `raw/` es inmutable y
versionado, así que el reemplazo es un commit que modificó el archivo; con git-lfs el blob es un
pointer y el `sha10` del framework es el **prefijo del `oid`** (los dos son sha256 del contenido).
Alcanza el pointer, aunque el objeto LFS no esté en local.

**Qué cambió (1.259.0).** `cfg.previous_blob_sha10(path)`: el padre del último commit que MODIFICÓ
el archivo, pointer o blob. `--sha-anterior auto` es el default; sin modificación en la historia
**no hubo reemplazo** y el backfill rehúsa en vez de firmar `?`; copias por slug con shas distintos
→ declara y pide elegir. Test contra un repo git real en el `toy_vault`.

## 2026-09-11 · La regla de #440 sobre sus otros portadores (#442)

`_cambios` del ground-truth (AUD-42) y `versions_disponible` (#298) también son marcas que un
chequeo usa para decidir y que sólo estampa `sweep_external`. Un snapshot re-bajado a mano o una
nota cuyo bibcode publicado se conoció por otra vía **no las llevan**, y desde el artefacto no se
distingue «no cambió» de «nadie comparó» — la ambigüedad de #440. Medido en la instancia: `_red.yaml`
registra la pasada, los dos JSON de ground-truth no tienen `_cambios`, y los 11 que #440 destapó no
tenían `versions_disponible`.

**Qué cambió (1.259.0) — la salida (b):** no hay backfill posible para `_cambios` (lo que NEA tenía
antes no está en el repo), así que las categorías **declaran a quién no miran** en su población:
*«sobre N ground-truth con `_cambios` — los M sin la marca NO se miran»* y *«sobre N notas — K con
`versions_disponible`; las demás se deciden por `pdf_source`»*. Un `(0)` deja de leerse como
veredicto sobre lo que no se miró (D-43).

## 2026-09-11 · Dos hallazgos del barrido de conformidad de la instancia (#443, #444)

La instancia corrió **todos** los migradores y re-estampadores con hash antes/después (red 6) sobre
una bóveda con `lint` rc 0. Nueve pasaron con 0 bytes; dos no.

**#443 — `--migrate-verif-archivo` no era no-op sobre lo migrado.** Tocó **10 filas** de dos
hermanos: todas `no verificable por extracción` con `Hash fuente` = `—` —la fila que #223 exime
porque no hay archivo— y las escribió como `txt:—`; en una fila lo hizo **tres veces**, porque el
`replace` buscaba `| — |` donde estuviera (Condición incluida). Dejó un **bloqueante** (#117) más
un #221 y un #226. Fix (1.259.1): la columna se localiza por el encabezado y se reemplaza sólo
esa celda contando barras no escapadas; la fila con placeholder se saltea; dos guardas que no
decidían nada (`source_kind is not None`, `fila.source_hash and …`) salieron. ⚠ Tres guardas de
identificación de fila (`dest.exists()`, `startswith("|")`, `anchor in ln`) quedan vivas en
`--guardas` por construcción: su mutación deja el mismo estado final.

**#444 — `stale_verif` contaba la cabecera estampada como prosa.** `--restamp-headers` estampó la
cabecera en **127 de 271** notas de paper y **4** salieron «stale» pidiendo re-verificar sin que
ninguna afirmación cambiara: la cabecera la estampa `make_notes` pero no es una sección, así que
`solo_prosa` la conservaba. Fix (1.259.1): `cfg.header_block` —UNA definición, la que ya usaban las
cirugías de cabecera (INV-15)— y `prose_changed_since` la saca antes de comparar.

**#444, devuelto (1.259.2).** Las 4 notas seguían «stale», ahora con *«fuera de los bloques
citables»*: `header_block` se anclaba en `GENERATOR_LINE`, que es **justo la línea que el backfill
agregó** — la versión a la fecha del bloque tenía el aviso `⚠ Capa LLM` sin generador, así que de
ese lado devolvía `None`, eximía sólo la cabecera nueva y el diff era el blockquote entero. La
forma de #440 otra vez: la marca existe después del comando que la estampa y el chequeo la usa
sobre una versión anterior. Hoy la cabecera se reconoce por **cualquiera** de sus líneas estampadas
(`HEADER_MARKS`: generador, aviso de capa LLM, `_Estado —`, `_Ground-truth —`, constantes de
`lib_config`), con test sobre la versión vieja sin generador.


## 2026-09-12 · La firma del reemplazo revertida por un scratch (#446)

La instancia reemplazó **4 PDFs** (uno por slug) con `replace_pdf.py` y **9 notas** que llevaban
`pdf_source: publisher` firmado por `--backfill` el día anterior volvieron a `eprint` sin que nadie
las tocara. Mecanismo: `extract_fulltext --bibcode X` re-extrae UN `.txt` y re-estampaba el slug
**entero**, y `pdf_source_info` resolvía por marca de arXiv → `sources:` → `build/<slug>/pdf_source.json`
— el registro de la **primera** descarga, gitignored, que nadie actualiza. Para una copia del editor
(sin marca, bibcode ADS) el único escalón que contestaba era `build/`, y decía `eprint`. Sin mirar el
diff el backlog de #298 habría subido de 142 a 151 sin que nadie consiguiera ni perdiera un PDF.

**Qué cambió (1.260.0):** `make_notes.signed_pdf_source` —la firma `pdf_reemplazo` entra en la
precedencia entre la marca de arXiv y `sources:`, y vale sólo si `pdf_sha` es el sha del PDF en disco
(bajo el slug, o cualquier copia)—; y `extract_fulltext.stamp_targets`: con `--bibcode` se estampan
sólo las notas cuyo `.txt` se tocó. Portadores firmados (`tools/portadores.yaml`, issue 446).

## 2026-09-12 · El reemplazo que producía el bloqueante D-18/D-20 (#448)

31 preprints reemplazados con `replace_pdf.py` en la instancia; después, `lint` **bloqueó** con 3
bibcodes cuyo `.txt` difería entre slugs. Mecanismo: el bucle de re-extracción enumeraba los slugs
desde `vault/raw/pdfs/**`, y D-18 trae el `.txt` al slug del sujeto **sin** el PDF — `2015Voss`
tenía PDF sólo bajo `ica` y `.txt` bajo `ica` e `ica-ruido`. El `.txt` del otro slug quedaba
describiendo el preprint mientras el PDF y su hermano describían el publicado: el invariante que
D-18/D-20 hace bloqueante, producido por el comando que existe para cerrar ese backlog. 3 de 31
(~10 %). La medición del docstring («2 de 11 vivían bajo dos slugs») contaba slugs de **PDF**.

**Qué cambió (1.260.1):** `cfg.bibcode_slugs(stem)` —UNA enumeración, por artefacto— y el bucle
itera la unión: el slug sin PDF recibe la copia del `.txt` regenerado (`pdftotext` es determinista
sobre el mismo archivo); si ningún slug con PDF tenía `.txt`, se extrae en el primero y se copia de
ahí; si no queda ninguno, se avisa y el lint lo bloquea. El reporte declara los copiados aparte de
los re-extraídos. Portador nuevo: el detector «vista fechada sin fuente en disco» del lint.

## 2026-09-12 · «Prosa cambiada» sobre una línea en blanco (#445)

Familia de #431/#444 —un cambio que no mueve ninguna afirmación reportado como stale—, con repro de
una línea: el lint pedía (*Forma del artefacto*) la línea en blanco entre una fila de tabla y el
`## Régimen de validez` de `harps-drs`; insertarla dio `reverify_subset` → **209 re-anclables, 0
anclas cambian** y `lint` → *«la prosa cambió (fuera de los bloques citables)»* sobre la misma
edición. `prose_changed_since` comparaba `solo_prosa` texto contra texto; el ancla de bloque
normaliza el reflow. Población: 1 nota, justo al cerrar el backlog de forma que el lint pide.

**Qué cambió (1.260.2):** el disparador es el **conjunto de anclas** de los bloques citables
(`lb.split_blocks` sobre la prosa descontada, viejo contra working tree): iguales ⇒ no stale, y la
comparación textual previa —que ya no decidía nada— salió. La rama *«fuera de los bloques citables»*
desapareció con ella; un bloque citable **borrado** sigue disparando y el hallazgo lo nombra.

## 2026-09-12 · El delta de un tema con la lente global (#447)

El lint mandaba `query_ads.py --dry-run --slug icasso`, que no corre (`--slug` no existe: el slug es
posicional). Corrido bien, `query_ads.py icasso --theme --dry-run` → *«core 10 → 1 · SALEN del core:
9 — con extracción LLM: 9»*: **los 9 `extra_core` del tema** (`via: usuario|citado-por-corpus`,
`puertas: [manual]`), con el décimo quedando porque pasa la lente global por accidente. Y el backlog
del lint decía **−45 saldrían** para `ica` y **−20** para `ica-ruido`: el canon (Comon 1994,
Hyvärinen 1998, Cardoso 1998…), core por `facet:` propia + puerta 2. Dos lectores del corte de un
tema aplicaban la lente global e ignoraban `regla_tema`: `reclass_diff` (con `classify_record`, y una
guarda `via == "manual"` que #303 ya midió que nadie escribe) y `lens_core_text` (sólo
`facets`/`require`/`min_facets`, con `lens_current(slug)` colgando la regla que nadie leía).
Consecuencia: *Lente desincronizada* era un falso positivo permanente en los 3 temas de método de la
bóveda, y la pantalla del sub-modo D de `maintain` proponía `--drop-core` de 9 papers con extracción
pagada.

**Qué cambió (1.260.3):** `cfg.theme_core(facet_ok, core_global, citas, umbral)` —UNA combinación,
con `gate2_open`— la llaman `classify_theme`, `puertas_abiertas` y `lens_core_text` (que aplica
`regla_tema` con el `citation_count` de la nota); `reclass_verdicts` clasifica un tema con `facet:`
vía `reclassify_for_theme` sobre una copia y exime la curación por bibcode (`cfg.curated_bibcodes`,
compartida con `lens_diff_offline`); el lint imprime `query_ads.py <slug> [--theme] --dry-run`.

## 2026-09-13 · El `→` con dos significados: un `contradice` abierto con el gate en rc 0 (#450)

Tras re-verificar 425 pares a ciegas en la instancia (#436 → D-20), el hermano de `hd_40307` quedó
con una fila `soportada→contradice` —la ficha decía «no publica RV individuales» y el publicado sí
las publica—, la cabecera dijo **«3 contradicen (3 resueltas)»** y `lint --cierre hd_40307` dio
**rc 0**. Barrido de la bóveda: **6 filas en 4 notas** con el último eslabón `contradice`/
`no-soportada`, **5 abiertas contadas como resueltas**, dos de sesiones anteriores que nadie vio.

Mecanismo: `resueltos()` devolvía `True` ante *cualquier* texto tras el separador, y el mismo
separador encadena rondas (#232/#274c). Dos significados en un carácter, y el lector elegía el
benigno; la partición de la cabecera iba por el **primer** eslabón, así que la fila caía en
`soportadas`. Es INV-117 reabierto por la mecánica de rondas: **el veredicto que exige acción es el
último, y era el que nadie miraba.**

**Qué cambió (1.261.0):** `lb.current_verdict` (el último eslabón) y `lb._cell_parts` (UNA
partición de la celda, compartida por sus tres lectores); `resueltos` exige que la anotación venga
**después** del veredicto vigente; `verif_counts`/`verif_summary` particionan por el vigente y
declaran `revertidas` —lo único que esa partición dejaría de mostrar, y el blanqueo que #232 teme—;
`lb.chained_verdict` (#366) mira el vigente y no `prev[0]`, con lo que un `soportada→contradice`
re-anclado y limpio ya no vuelve `soportada` pelada; `write_verif_sidecar.append_round_verdict` (ex `chained_verdict`, AUD-442) parte con
`lb._cell_parts` en vez de abrir a mano sobre `→` (su pregunta es otra: qué se escribió último). El
hallazgo del lint nombra el vigente. ⚠ La anotación sigue siendo texto libre, que es cómo se escribe
el estado del punto 3 del issue (#316) sin abrir `VERDICTS`.

## 2026-09-13 · La prosa que afirma el preprint sobre la copia del editor (#449)

Tras reemplazar 31 preprints con `replace_pdf` (#436), **43 salvedades en 31 notas** seguían
diciendo en su `## Vista`: *«El PDF en disco es el PREPRINT de arXiv (marca «arXiv:1208.4122v2 …»
en el margen de la p. 1), coherente con `pdf_source: eprint` y `eprint_version: v2`»*. Las tres
mitades falsas: el archivo es la copia del editor, el campo dice `publisher` y `eprint_version`
está en `null` (#383). Ninguna capa lo vio — `lint` rc 0, `contrast --validar` rc 0,
`verify-citations` con 0 pares vencidos. La 44ª es la simétrica: `2025A&A...696A.141H` con
`pdf_source: eprint` y el cuerpo diciendo *«es la VERSIÓN PUBLICADA — NO el preprint»* (la copia del
editor estaba en disco desde antes, así que `replace_pdf` la rechazó por byte-idéntica).

Es #213 visto del otro lado: la salvedad **sobre el artefacto** no lleva `[[bibcode]]` y queda
afuera del fan-out por construcción. #213 estructuró las decidibles (`txt_pierde`, `pdf_paginas`) y
ésta —la más decidible de todas, con tres testigos máquina-legibles— quedó en prosa libre.

**Qué cambió (1.262.0):** `cfg.doc_claims_on_disk` (qué líneas afirman qué documento hay en disco —
la mención negada no cuenta, la línea ambigua se saltea), `cfg.doc_on_disk` (los tres testigos en su
precedencia: marca de arXiv → firma → campo) y `cfg.disk_doc_conflict` (el cruce). El lint lo levanta
como **backlog** —cuál mitad está mal lo decide quien lea— y `replace_pdf` avisa al firmar cuántas
líneas quedaron diciendo preprint, con el `grep` listo, sin reescribir. ⚠ El punto 3 del issue (la
salvedad `pdf_leido` como tipo estructurado de `SALVEDAD_TIPOS`) queda pendiente: el issue lo declara
«a futuro» y cambia el schema de la extracción.

**Devuelto por la instancia y re-medido (1.262.1).** Sobre `Almagesto-Tesis` con v1.262.0 mergeada:
**5 hallazgos sobre 268 notas de `papers/`, precisión 0/5** —la condición de devolución que fija
`docs/validacion-instancia.md` para esta categoría es literal, *«devolver si dispara sobre una nota
coherente»*—. Y el detector de afirmaciones, aparte del de conflicto, marcaba **15 líneas en 12
notas**, de las cuales **4** lo eran de verdad. El mecanismo: `\bdisco\b` decidía la población y en
una bóveda astro *disco* es palabra de dominio (disco de debris, disco delgado/grueso de la Galaxia,
disco circunestelar — 19 notas de ese corpus la usan así), y `publicad[oa]` pelado es ubicuo en prosa
científica. Los cinco, y la angostura que cierra cada uno:

| # | qué decía | por qué era falso | angostura |
|---|---|---|---|
| 1 | «parámetros del **disco de debris** … sin incertidumbres **publicadas**» | dominio | ancla = el documento |
| 2 | «su **disco** ya estaba **publicado** (Lestrade et al. 2012)» | dominio | ídem |
| 3 | «los **discos** delgado y grueso … la base de datos **publicada**» | dominio, **y** la línea vive en `## Traducción del abstract` | ídem + `SECCIONES_ESTAMPADAS` (#214) |
| 4 | «la comparación es contra la copia **publicada** de Udry (en **disco** desde …)» | la afirmación es sobre el PDF de OTRO bibcode | bloque que nombra otro `[[bibcode]]` → ambiguo |
| 5 | un **comentario YAML del frontmatter**: la 4ª línea de una explicación de cinco que dice exactamente lo contrario | la negación vive en las líneas vecinas | frontmatter fuera + la unidad es el **bloque** (#224) |

La cuarta angostura —«si la oración nombra un apellido que no es el de la nota»— **no** se
implementó: decidir si una palabra es el autor de otro trabajo no es decidible desde la nota, y
adivinarlo cambiaría estos falsos positivos por otros nuevos. El ancla tiene tres formas, y las tres
predican sobre el archivo: `<documento> (que está) en disco` pegado, `<documento> … en disco es …`, y
`en disco es/hay el/la …`.


## #451 · la condición de una ronda posterior se perdía si la fila ya tenía una (2026-09-12, instancia `Almagesto-Tesis`, v1.260.3)

Tras re-verificar **425 pares** (rondas `r-reempl`/`r-fix`, un subagente por fuente), el cruce de
los JSON del fan-out contra los hermanos escritos con `write_verif_sidecar --from …` dio **55
condiciones `acota` de esa ronda que no llegaron a su fila**: `rv-doppler` 37, `harps-drs` 9,
`hd_40307` 4, `ica-ruido` 3, `ica` 1, `2008A&A...479..277B` 1. La celda seguía publicando la
condición de la ronda anterior —`contextualiza: …` o `acota→resuelta: …`— sobre un hallazgo nuevo
de clase `acota`.

El caso que muestra el costo (`hd_40307`, ancla `4f79992baa`, `2017MNRAS.468.4772S`): la fila decía
`acota→resuelta: su propio bloque, con cita y página · …` y el JSON de la ronda decía que la nota
**se contradice consigo misma** —un bullet declaraba «no consta» y el siguiente metía el dato al
promedio—. Ese hallazgo quedó en `build/`, gitignored, bajo una celda que publicaba «resuelta».

**Los dos caminos, leídos en el código.** (1) `chained_condition` conservaba la previa si estaba
resuelta **y era de la misma clase**, así que cualquier `acota` nueva sobre una `acota` resuelta se
descartaba — correcto para la MISMA condición, pérdida para otra. (2) La fila re-anclada (el
arrastre de #407) copiaba `condition=previa.condition` sin mirar la ronda: el juicio quedaba fuera
por el ancla vieja y la fila se rearmaba con veredicto y condición viejos. Ése es el camino del
ciclo normal —resolver → editar → re-anclar (#282)—, así que cada corrección dejaba ciega a la fila
para la ronda siguiente; son las 9 de `harps-drs`, con `contextualiza` en la fila y `acota` en el
JSON.

**Qué cambió (1.263.0).** La celda `Condición` pasa a ser una **cadena** con separador propio
(`lb.COND_CHAIN_SEP`, `⟂`) y rige el **último eslabón** (`lb.current_condition`), igual que
`current_verdict` una columna más allá (#450). El separador es propio a propósito: el `→` de esta
celda ya separa la clase de su resolución, y darle un segundo significado es exactamente el defecto
que #450 acababa de cerrar. `chained_condition` compara por **texto** (`lb.condition_same`,
normalizado) en vez de por clase; `--resolver` reescribe el eslabón vigente
(`lb.replace_current_condition`) en vez de la celda entera; el armador reconoce el juicio cuyo ancla
es la de la **fila previa** de un par vivo —igualdad exacta, nunca cruzando `bibcode`— como ese
mismo par re-anclado, y ya no lo descarta; y el escritor **declara** la condición de la ronda que no
quedó vigente, con su motivo. El único caso que queda es benigno (la ronda no declara condición
sobre una fila resuelta), y declararlo es lo que lo mantiene benigno.

## #452 · la salvedad que dice QUÉ DOCUMENTO se leyó, estructurada (punto 3 de #449)

No es una medición nueva: es la salida de la que ya está arriba. El detector de #449 leía prosa
libre y dio **5 hallazgos sobre 268 notas de `papers/`, precisión 0/5**; v1.262.1 lo angostó a
cuatro condiciones y bajó el ruido, pero el problema de fondo quedó — **el detector tiene que
adivinar de quién habla la oración**. El caso 4 lo muestra entero: *«la comparación es contra la
copia publicada de Udry (en disco desde el 2026-09-12)»* es **verdadera** y es sobre el PDF de otro
bibcode. Ninguna heurística sobre prosa castellana decide eso, y la quinta angostura que proponía la
instancia —«un apellido que no es el de la nota»— se descartó por lo mismo: no es decidible desde la
nota, y adivinarlo cambia estos falsos positivos por otros nuevos.

**Qué cambió (1.264.0).** Tercer tipo en `cfg.SALVEDAD_TIPOS`: `pdf_leido` + `documento`
(vocabulario de `PDF_SOURCE_OK`, #296) + `bibcode` opcional. Lo chequea
`harvest_views._check_pdf_leido` contra los **tres testigos** que ya resuelve `cfg.doc_on_disk` —los
llama, no los reimplementa—, con las tres respuestas de siempre: verdadera se publica con su
evidencia, falsa **no se publica** y el cosechador la grita, y `web` (que ningún testigo del disco
decide) sale **no evaluable con su motivo** (D-43). `extraction_prompt` lo pide en las dos líneas
donde antes decía «decilo en `salvedades`» sin decir cómo — que es por qué venía en prosa (#213
midió 0 de 43 extracciones emitiendo una estructurada). `cfg.looks_decidable` pasa a cubrir la
tercera decidible **por el mismo ancla** que el detector de #449 (`_DOC_EN_DISCO_RE`: una segunda
implementación de «qué documento afirma esta oración» es la regla de método nº 2 otra vez). Y la
categoría `doc_en_disco` del lint queda como **residuo**, con la salida nombrada.

⛔ **El migrador PROPONE y no escribe** (`harvest_views.py <slug> --propose-pdf-leido`): la salvedad
vive en `raw/extraccion/<slug>/<bib>.json`, que es versionado y **no regenerable sin volver a leer
el PDF** (#311) — el mismo motivo por el que `split_subject_slugs` filtra en la nota y deja el JSON
quieto. Y hay un caso que un script no puede cerrar: *publicado* no distingue `publisher` de `ads`,
así que cuando la nota no declara `pdf_source` emite el hallazgo **sin valor** en vez de inventar la
procedencia que #296 cerró.

**Devuelto por la instancia y corregido (1.264.1).** El chequeo (`_check_pdf_leido`) se firmó —seis
pares reales, las tres respuestas—; el **migrador** no: **6 propuestas, 2 correctas**. Tres
mecanismos, los tres decidibles, más un cuarto de alcance:

| propuesta | qué pasó |
|---|---|
| `1999ISPL....6..145H` → `publisher\|ads` | la cláusula dice «NO es la version tipografiada …, sino el MANUSCRITO del autor» y la clase la decidió «paginacion **publicada** 145-147», **300 caracteres más adelante** |
| `2000NN.....13..411H` → `publisher\|ads` | «es la versión de los autores para la web …, **NO** el tipografiado del editor»: sin negación del lado publicado, **invertida** |
| `2011A&A...535A..17B` → `eprint` | el JSON es inmutable (#311) y es anterior a un `replace_pdf`: su propio chequeo la rechazaba en la misma corrida |
| `2020BAAA...61B..27U` → `eprint` | la nota tiene `pdf: null`, y la salvedad dice «no hay archivo en disco donde buscar una marca de agua» — una afirmación de NO-existencia |

Y el efecto que no se veía en las seis: la forma **más común** del corpus es *«es el PREPRINT de
arXiv …, no la versión publicada en A&A»* — nombra las dos, salía ambigua, y por eso el lint listaba
**51 notas** y el migrador veía **4**. O sea: el issue creaba un backlog de 51 y entregaba salida
para 4.

**Qué cambió (1.264.1).** La clase la decide la **cláusula** que el ancla matcheó
(`_clause_class` sobre `_CLAUSULA_SEP`), con el bloque todavía como unidad de la **negación
vecina** (#224: se une primero, porque un hard-wrap no es un límite de oración). Negación
**simétrica** (`_NO_PUBLICADO_RE`). **`web` es una clase** (`_WEB_RE`: manuscrito del autor, versión
para la web) y `disk_doc_conflict` la descuenta antes de cruzar — ningún testigo del disco la decide,
así que no puede contradecir a nadie. Y el proponente **cruza `doc_on_disk` antes de proponer** —si
los testigos desmienten la prosa del JSON el hallazgo es la caducidad, no una entrada que el chequeo
rechaza— y **saltea la nota sin PDF**.

## #453 · el bloque de salvedades no tenía re-estampado acotado (2026-09-13, al cobrar #452)

#452 quedó andando —87 propuestas sobre 80 bibcodes, **50 de las 51** notas que el lint lista, 0
rechazadas por su propio chequeo— y al ir a **pegarlas** no había camino. Tres pasos, los tres
medidos en la instancia:

1. pegar la entrada en `raw/extraccion/<slug>/<bib>.json` **no cambia la nota** (el bloque lo
   escribe el cosechador), y el lint sigue listando la prosa —la categoría subió de 53 a **170** con
   el ancla nueva—;
2. `harvest_views.py <slug>` **sin** `--force` no re-estampa prosa redactada, y además **rechaza las
   32 vistas de `icasso`** porque el `lente`/`fecha` del JSON ya no coincide con el de la nota: le
   pasa a toda vista cosechada antes de #395/#307;
3. `--force --paper <bib>` sí escribe y **re-fecha la lectura**. Medido sobre
   `2011PLoSO...627594P`: `fecha: 2026-08-31 → 2026-09-13` y la `lente` de ocho facetas reemplazada
   por la de hoy, sobre una lectura que **no volvió a ocurrir** y una pregunta que no cambió. Es
   INV-146 roto del otro lado (#395 lo corrigió en la dirección contraria).

O sea: la única salida que existía para cobrar #452 **falsificaba la fecha de lectura**, y por eso
la instancia no estructuró ninguna de las 50.

**Qué cambió (1.265.0).** `harvest_views.py <slug> --restamp-salvedades [--paper] [--dry-run]`
reescribe **sólo** el bloque de salvedades desde el JSON, chequeando las estructuradas como siempre
(`check_salvedad`), sin tocar `vistas[]` ni la prosa de la vista. Con `enfasis` la unidad es la
sub-sección `### Lente — <x>` (#239), así que dos lecturas del mismo sujeto no se pisan. El bloque
que tiene prosa que el cosechador no escribió se **rehúsa** nombrando la nota —misma doctrina que
`write_view_section`—, y el renderer es **uno solo** (`render_salvedades`, sacado de `render_view`).
Y la salvedad estructurada acepta **`evidencia`**: lo que el lector vio no lo re-deriva el chequeo
—re-deriva el veredicto— y el JSON es versionado y no regenerable (#311), o sea el registro de esa
lectura.

**Devuelto por la instancia y corregido (1.265.1).** El modo `--paper` cumplió lo que pedía el issue
—44 propuestas de #452 cobradas, **0 líneas** de `fecha`/`lente`/`sujeto`/`txt`/`fuente` tocadas en
40 notas, idempotente, y la categoría del lint bajando de 170 a **131**—; el **barrido sin
`--paper`** no: re-estampó 144 notas y **27 pasaron a afirmar un documento que sus propios testigos
desmienten** (`doc_en_disco` de 0 a 27), con **50 `⚙ verificada` desaparecidas** en silencio.

El caso, en `2011A&A...535A..17B`: la nota decía «**Esta vista se leyó del preprint** de arXiv…»
—corregida a mano el 09-12— y el re-estampado escribió «**El PDF en disco es el preprint**…», contra
testigos que dicen `publicado` (`pdf_reemplazo` firma `publisher`). El mecanismo en una línea: **la
guarda miraba la FORMA del bloque** (¿están los marcadores?, `salvedades_span`) **y no su
CONTENIDO**, así que la prosa corregida dentro de un bloque bien formado le era invisible. Es la
misma familia que el proponente de #452 antes de v1.264.1: *el JSON puede ser más viejo que la nota,
y hay que cruzar el disco antes de escribir.*

**Qué cambió (1.265.1).** Antes de escribir cada nota se cruza `cfg.disk_doc_conflict` sobre el
**texto resultante** —la misma función que ya llama `--propose-pdf-leido`—: si el re-estampado
dejaría la nota afirmando lo que los testigos desmienten, esa nota se **rehúsa** nombrándola, y el
mensaje distingue *lo INTRODUCE este re-estampado* de *ya estaba*. Y una `⚙ verificada` que **deja de
serlo** se avisa con su número: es un cambio de estado (el PDF se reemplazó y el conteo de páginas ya
no da), no ruido de diff. ⚠ Menor, de la misma devolución: la salvedad ya estructurada que sale **no
evaluable** dejó de contar en la categoría del lint —su `evidencia` es prosa y matcheaba el ancla, y
estructurarla es justo lo que la categoría pide, así que listarla dejaba un backlog que ninguna
acción cierra (2 de 44)—; la marca la escribe el cosechador y la lee el lint por una sola constante
(`cfg.NO_EVALUABLE_MARCA`).

**Devuelto por segunda vez y corregido (1.265.2).** Las tres correcciones de 1.265.1 se midieron y
andan —`doc_en_disco` **0** tras el barrido (eran 27), las **27 rehusadas** nombrándolas, **28**
`⚙ verificada` perdidas avisadas en 18 notas (0 en silencio, el número por nota coincide) y
`vistas[]` intacto en las 65 notas tocadas—, pero el barrido **reescribió 28 salvedades**:

- **22 eran las correcciones del 09-12.** El cruce ancla en «el PDF **en disco** es…» y la
  corrección está redactada *«Esta vista se leyó del PREPRINT…»*: esa frase **no ancla**, así que la
  guarda no la veía y el JSON la pisaba. Y el texto que quedaba era falso **e invisible**: sin «en
  disco» no dispara `doc_en_disco`. O sea: la guarda y el detector comparten ancla, así que sólo
  protege las frases que el detector sabe mirar.
- **1 cita textual reemplazada por otra que la fuente no dice** (`1999ITNN...10..626H`: *«…the
  convergence is proven globally»* → *«…it converges globally»*; el `.txt` tiene la de la nota, 1
  ocurrencia, y la del JSON cero). **No la caza nada**: una salvedad no lleva `[[bibcode]]`, así que
  `contrast --validar` la declara no evaluable — el agujero de #213 que este módulo existe para
  tapar.
- **1 escape perdido** (`\$20.00` → `$20.00`).

**Devuelto por tercera vez y corregido (1.266.0).** La regla estructural se midió y anda —**0**
salvedades en prosa reescritas sobre 46 notas (+279/−15 líneas, 0 bullets borrados), **55** rehusadas
con su motivo, `doc_en_disco` en 0 **y 0 rehusadas por INTRODUCE** (la regla las atrapa antes, sin
ancla), 1 `⚙ verificada` perdida avisada, `vistas[]` intacto y la segunda pasada en 0 notas—, pero el
mismo barrido **duplicó 25 notas**. El lint lo mostró en lockstep: *«Salvedades sin la marca de
#213»* **25 → 0** y *«párrafo duplicado»* **0 → 25**, las mismas notas.

El mecanismo: el bloque **pelado** anterior a #213 (`**Salvedades:**`) no estaba en
`SALVEDAD_MARCAS`, así que `salvedades_span` devolvía `None` y la nota no caía ni en la rama que
rehúsa ni en la que reemplaza — caía en la que **agrega**, y quedaba con los dos bloques y cada
bullet repetido (`2007AN....328.1043C`, L125 y L135). El falso verde es **doble**: la nota sale de la
categoría de #213 **justo porque** ahora tiene el bloque marcado, con el contenido duplicado abajo.

**Qué cambió.** `SALVEDAD_MARCAS_LEIDAS` separa lo que se **lee** de lo que se **escribe**: el bloque
pelado se reconoce —y por lo tanto se **migra**, que es lo que cierra la deuda de #213 de verdad— y
`render_salvedades` sigue emitiendo sólo los dos marcados, así que el schema viejo no vuelve a salir
de ningún escritor. Sus bullets cuentan como los de **prosa** (el bloque pelado era todo juicio del
extractor: no había chequeo), de modo que migrar no abre un agujero en la guarda de reescritura.

**Qué cambió (1.265.2).** La regla pasa a ser **estructural y sin ancla**: *una salvedad en prosa ya
escrita no se reescribe*. Agregar y quitar son seguros —cobrar una propuesta de #452 es exactamente
quitar la prosa y agregar la estructurada—, y lo que se rehúsa es el cambio de **texto** de una que
sigue ahí, que es donde vive la corrección a mano. Se compara sólo el bloque de **prosa**: el de
`⚙ verificada` lo re-deriva `check_salvedad` del disco, así que un texto distinto ahí es la respuesta
nueva del chequeo y no la edición de nadie. Medido sobre el mismo barrido: deja pasar **43 de 65** y
frena las 22.

## #454 · la cita de una salvedad se verificaba contra el artefacto del que salió (2026-09-13)

Sale del barrido de #453. En `1999ITNN...10..626H` el re-estampado escribió una cita que la fuente
no dice —«…**it converges** globally» donde el paper dice «…the convergence is **proven**
globally»—, y no la cazó nada: el `.txt` tiene la de la nota (**1** ocurrencia) y la del JSON
(**0**), con `lint` rc 0 y `contrast --validar` rc 0.

Las dos capas fallan por motivos distintos, y los dos son estructurales:

- **`verify-citations`** la deja afuera **por construcción**: descompone la nota en pares
  (afirmación, `[[bibcode]]`) y una salvedad no lleva ninguno. Es el agujero de #213, que
  `SALVEDAD_TIPOS` tapó **sólo** para las decidibles por máquina.
- **`contrast --validar`** sí la mira —#373/#394 le suman el bibcode de la propia nota— pero la
  **aprueba**: la cita está en `extraction_texts(propio)` porque **de ahí salió**, así que el paso 2
  devuelve `txt_degradado` («la nota tiene razón, el índice la perdió»). Y `txt_accuses` no la
  acusa: pide un prefijo largo que después diverja, y acá la frase entera es otra.

**Qué cambió (1.266.0).** `quote_verdict` acepta `copiada`: cuando la cita vive en un bloque que la
**máquina** estampó desde la extracción, el paso 2 **deja de aprobar** y el veredicto es
`sin_testigo_propio` —no evaluable con su motivo (D-43)—, porque ahí el único testigo independiente
es el `.txt` (paso 1, que sigue mandando). El predicado es **uno solo** para los dos gates
(`cfg.quote_from_stamped_block`, #324), `contrast --validar` emite la marca `⚠verificar en el PDF`
(#225/#341) y declara la población aparte de `solo_extraccion`, que mide otra cosa.

⚠ Y un hallazgo del propio gate de #409 al firmar la regla: `carriers.existe` no contaba el
**re-export**, así que una regla implementada en `lib_quotes` **no se podía declarar** —por el módulo
real el gate decía «no llama» (nadie importa `lib_quotes`: los consumidores usan `cfg.`) y por el de
la fachada, «no existe»—. `lib_config` re-exporta a propósito (AUD-306); hoy el `ImportFrom` cuenta.

**Devuelto por cuarta vez y corregido (1.266.1).** La duplicación se fue (*«párrafo duplicado»* en 0,
`2007AN....328.1043C` con un solo bloque y el contenido una sola vez), pero el barrido dio **−41
bullets / +0 sobre 29 notas**: migrar el bloque pelado lo reemplaza por el render, y **todo bullet
que la nota tenía y el JSON no, desaparece**. Entre los 41: **2 registros de curación**
(*«⚠ ARTEFACTOS BORRADOS … `triage.py --drop-core`»*, que #112 pide visibles), **5 correcciones de
#449** y el resto salvedades escritas a mano de alto valor.

El mecanismo es el **simétrico** del de la vuelta anterior, y salía de la propia regla: con el bloque
marcado, la corrección a mano queda como línea distinta → reescritura → se rehúsa (anduvo **56**
veces); con el bloque pelado **no tiene contraparte en el render**, así que no hay par similar, no es
reescritura, y se borra. Las 5 correcciones de #449 lo muestran: en la 3ª vuelta las protegía la
guarda, en la 4ª desaparecen. Y el bloque pelado es por definición anterior a #213, o sea **la
población con más prosa que nadie volvió a escribir en ningún JSON**: justo donde borrar duele más.

**Qué cambió (1.266.1).** La regla se simetriza: **agregar pasa · reescribir se rehúsa · borrar un
bullet de prosa se rehúsa · borrar una `⚙ verificada` pasa avisando** (como ya hacía). Con una
escotilla decidible que mantiene vivo el cobro de #452: el bullet que se va **porque se estructuró**
no es un borrado —su texto sigue en la nota, dentro de la salvedad estructurada (`evidencia`)—, y lo
que no tiene contraparte en ninguna parte, sí lo es. ⚠ Menor de la misma vuelta: el mensaje de #454
interpolaba el literal *«sin fuente adyacente»* donde va el bibcode — el bloque de salvedades no
lleva `[[bibcode]]`, así que ahí el dueño es **la nota**.

## #455 · la segunda pasada por fecha clasificaba con la lente global (2026-09-13, `Almagesto-Tesis`)

Corriendo `ingest_theme.py ica-ruido` —tema de método con `search_fq: null` (#351)— para meter un
paper curado, la cadena creó **10 notas que nadie pidió**, todas de la segunda pasada (#79). **7 de
10 no matchean la faceta propia del tema** —supresión de clutter de radar, radar pasivo LEO, radar
UWB en una mina, respiración por WiFi, ranging óptico, signos vitales por radar, detección de
combustión por vibraciones en motores— y sin embargo salieron `relevant: True`, se bajaron sus PDFs,
se extrajeron sus `.txt` y se les creó nota.

El mecanismo: `recent_pass` llama a `query_ads` directo, que clasifica con la lente **global** y
nunca pasa por `classify_theme`; sus `facets` son las globales y **`puertas` queda vacío** — la marca
de #126 que dice *por cuál puerta entró*— con `relevant: True`. Un core sin ninguna puerta abierta es
literalmente el estado que D-26 declara imposible. Misma familia que #208 (el preview) y #447 (el
delta): el veredicto de core dependía de **por qué camino** llegó el paper, cuando tendría que ser
función de `(paper, lente del tema)`.

**Qué cambió (1.267.0).** `reclassify_for_theme` corre una segunda vez sobre `recs` **completo** —
después de todo lo que suma registros (segunda pasada, `extra_core`, glifo, chaining) y **antes** de
la exclusión declarada (#112), que es el orden que esa regla ya fijaba—, así que la cobertura no
depende de enumerar caminos: los cubre por construcción. La primera pasada se conserva porque el
chaining se ancla a los core de la query directa. Y `core_without_gate` es la red barata:
`relevant: True` con `puertas: []` se reporta con sus bibcodes, ⚠ sólo en temas **con** faceta propia
(sin ella la lente global es la que corresponde, así que avisar sería un falso positivo permanente).

⚠ Lo que el issue declara y **no** se toca: con `search_fq: null` la **puerta 3** cambia de
significado —deja de ser *«es astro»* y pasa a ser *«su abstract usa palabras que la lente astro
matchea»*—, y por ahí entraron dos casos de polisemia pura que la regla admite (`radial velocities`
de corrientes marinas medidas por radar HF; artefactos oculares en EEG vía componentes
independientes). Eso es diseño, no bug, y queda dicho.

## #457 · los dos residuos del re-estampado acotado (2026-09-13)

Con #453 cerrado, quedaban tres notas sobre las que el re-estampado **no converge**: una rehúsa para
siempre y la otra propone un cambio que no hay que aceptar.

**1 · La vista con `### Lente` tiene DOS bloques y no se puede direccionar.** `section_span` devuelve
hasta el próximo `## `, así que la sección de la vista incluía su sub-sección de lente y
`salvedades_span` encontraba **dos** bloques: devolvía `None`, había marcas, y el re-estampado
rehusaba la nota con *«tiene prosa que no escribió el cosechador»* — un mensaje que además apunta a
la causa equivocada, porque esa prosa la escribió él. Medido, 2 notas con la misma forma
(`2001HyvarinenKarhunenOja` con `## Vista — ica` en L121 y su lente en L198;
`2011PLoSO...627594P`, ídem), y son **las dos únicas** propuestas de `--propose-pdf-leido` que no se
podían cobrar por ningún camino. Es el simétrico de #239: con `enfasis` la unidad es la sub-sección,
así que **sin** él la unidad es la vista **menos** sus lentes.

**2 · `render_salvedades` escapaba `|` pero no `$`.** `2004ISPL...11..470D` lleva en su salvedad la
línea de copyright de IEEE, y la nota la tiene escapada (`1070-9908/04\$20.00 © 2004 IEEE`); el
render emitía `$20.00` **sin** el escape, así que el re-estampado proponía quitarlo — y esa nota
tiene **31** `$` más, o sea que un delimitador suelto tiene con qué emparejarse y arrastrar media
nota a modo matemático. Era, además, la única diferencia entre esa nota y su render.

**Qué cambió (1.267.1).** `_view_without_lenses` recorta la sección de la vista en su primer `### ` y
`cfg.escape_dollars` neutraliza el `$` que no es delimitador —hermano de `escape_cell` (#240) un
carácter más allá—, sin tocar el span `$…$` bien formado ni el que ya venía escapado.

## #458 · `query_ads` no paginaba y el remedio prescrito era un no-op (2026-09-13)

Tema `ica-ruido`, que declara `search_fq: null` (#351) y por eso tiene un universo grande: ADS
reporta **6964**.

```
rows=2000 →   2000 papers · 3 CORE
rows=3000 →   2000 papers · 3 CORE
rows=7000 →   2000 papers · 3 CORE
```

La request se armaba **una sola vez** —sin `start` ni bucle— así que todo lo que pasara de 2000 era
inalcanzable, y tanto el aviso del corte como la categoría *Corpus truncado* del lint mandaban a
*«subí `--rows`»*: sobre ese tema, eso no cambia **nada**. Es el defecto que #294 ya había arreglado
un nivel más allá, en el slice por término de OpenAlex.

Y la segunda mitad: con `--rows 3000` el aviso decía *«sólo se trajeron 3000»* cuando llegaron
**2000**, y ese número entraba en `busquedas[]` — que es **versionado** y es la pieza que responde
*«sobre qué universo de papers afirma esta ficha»* (#51/D-28). Una corrida dejaba escrito para
siempre que trajo 3000.

**Qué cambió (1.268.0).** `query_ads` **pagina** (`_ads_page` + bucle con `start`, tope
`ADS_PAGE_MAX`), con tres cortes: se juntó lo pedido, se agotó el universo, o la página volvió
**corta** —menos filas de las pedidas significa que ADS no tiene más para dar, y sin ese corte un
tope que el servidor no declara sería un bucle infinito—. El corte se mide contra lo que **volvió**
(`num_found > len(docs)`), el registro guarda `rows` (la perilla) **y** `traidos` (el universo real),
y el remedio que se prescribe puede funcionar: mientras quede universo por pedir, *«subí --rows»*;
cuando lo pedido ya volvió entero, *«subir --rows NO alcanza: acotá la query»*. El lint dice lo
mismo, y `traidos` ausente = corrida anterior al fix (no «trajo cero»).

## #456 · `pdf_leido` conflagaba dos ejes y en un PDF reemplazado no había valor correcto (2026-09-13)

`pdf_leido` se documentó como *«qué documento se leyó»* (#452) pero su chequeo lo cruza contra **lo
que hay en disco HOY** (`cfg.doc_on_disk`). Mientras las dos cosas coinciden —el caso normal— el tipo
funciona; cuando no, **no hay valor correcto**. Y no es un caso raro: es exactamente la población que
creó #436, un PDF **reemplazado**.

Medido en `Almagesto-Tesis`: **27 salvedades** donde el texto dice *«Esta vista se leyó del preprint
de arXiv (marca de agua …)»* —verdadero, y es el hecho que #449 pide conservar—, `doc_on_disk` dice
**publicado** (`pdf_reemplazo` firma `publisher`), y `--propose-pdf-leido` proponía `documento:
publisher` con ese mismo texto como `evidencia`. El chequeo la daba por **verificada** y la nota
publicaba una línea cuyo campo dice *publisher* y cuya evidencia dice *preprint*. ⚠ Y la otra salida
tampoco existía: declarar `eprint` —lo que de verdad se leyó— lo **rechazaba** el chequeo. El hecho
verdadero no era expresable en el tipo.

**Qué cambió (1.268.1).** Campo `leido` (opcional, mismo vocabulario cerrado, `SALVEDAD_CAMPO_LEIDO`)
junto a `documento`: el primero lo declara la lectura y su testigo es la firma del reemplazo
(`pdf_reemplazo`, #441); el segundo lo deciden los tres testigos del disco y es el que se verifica.
Con los dos, el chequeo dice lo que `_paginacion` (#436) ya marca del lado de la extracción —**la
vista es anterior al reemplazo, sus localizadores son del documento viejo**— y
`--propose-pdf-leido` propone la salvedad **entera** en vez de reportar sólo *«quedó vieja»*. ⚠ Sólo
cuando la nota declara `pdf_reemplazo`: sin la firma no consta cuándo cambió el documento, así que
sigue siendo una corrección y no un valor.

## #459 · el desacuerdo frontmatter ↔ exportación comparaba dos codificaciones (2026-09-13)

La categoría de #397 reporta **10 hallazgos sobre 270 notas**. Leídos uno por uno, **9 son la misma
cadena escrita de dos maneras**: `Hα` contra `H{\ensuremath{\alpha}}`, `“` contra
`{\textquotedblleft}`, `M⊕` contra `M\ensuremath{\oplus}`, `Cramér` contra `Cram{\'e}r`, más
comillas tipográficas y *title case* contra *sentence case*. **El décimo sí es real** —`2008Yang`,
`year` 2008 en el frontmatter contra 2007 en la exportación: el año impreso contra el de publicación
online de Crossref— y es exactamente lo que la categoría existe para encontrar: un **año**, que es lo
que termina impreso en una cita.

Es la quinta superficie de la misma ceguera (#168, #276, #283, #309): todo chequeo que mire texto
normaliza primero. #400 ya había plegado los dos marcados, pero con una **lista corta** de comandos
TeX: `\ensuremath` se iba y el `\alpha` de adentro quedaba como la palabra «alpha» contra la `α` del
catálogo, que `method_key` descarta por no ser alfanumérica ASCII.

**Qué cambió (1.268.2).** `_TEX_CMD_RE` pliega **cualquier** `\comando` y `_TEX_ACENTO_RE` resuelve
el acento de BibTeX (`{\'e}`, `\"o`, `\~n`) dejando la letra. ⛔ La lista de diacríticos es
**cerrada** y no «cualquier no-alfanumérico»: `\&` es un **escape**, no un acento, y con el set
abierto `H\&K` perdía el `&` junto con la barra.

⚠ **Lo que NO se hizo, y es una decisión:** el issue ofrecía saltear el `title` y comparar sólo los
campos sin tipografía. No se tomó porque el único acierto duro que tuvo esta categoría fue un paper
con el título de **otro** (#392, un título declarado de memoria): saltearlo para bajar el ruido
costaría justo ese hallazgo. El ruido se cierra plegando, no eximiendo. Queda **1 falso** de los 10
—el escape de IEEE `Crame/spl acute/r`, que es basura del catálogo y no TeX—, contra 9 antes.

## #460 · el comando TeX que denota un SÍMBOLO se plegaba a vacío (2026-09-13)

Residuo medido de #459 sobre las **270 notas** de la instancia: el plegado cerró **5 de 10 sin
regresiones**, pero quedaron **5**, y **3 son la clase que el issue existía para cerrar**.

`_TEX_CMD_RE` **borra** el comando, y el que denota un **carácter** no tiene letra que dejar:
`\textquotedblleft` **es** `“`, así que borrado queda `Comment on Stellar` contra `Comment on
“Stellar` del catálogo — y abajo `method_key` colapsa lo no-alfanumérico a `-`, así que sobra un
separador y la comparación dice «distinto». `\textasciitilde` es `~`, mismo caso. Y `\raisebox`
es peor: el nombre se va y su **argumento dimensional sobrevive como texto** (`gl-0-5ex581`), que
agrega caracteres que ninguna de las dos fuentes dice. La simetría que el plegado declara sólo se
cumple para el comando que representa **nada**.

**Qué cambió (1.269.0).** Tres pasadas en orden, y el orden decide: `_TEX_LAYOUT_RE` (se come el
nombre **y su argumento**), `_TEX_SIMBOLO_RE` (lista **cerrada** comando→carácter, por el mismo
argumento que `_TEX_ACENTO_RE`: con set abierto se adivina) y recién después el borrado genérico.
⚠ Y el borde de un comando es la primera **no-letra**, no `\b`: entre `e` y `5` no hay borde de
palabra, y `Gl\raisebox{-0.5ex}\textasciitilde581` era justo el caso medido.

## #461 · el aislamiento del corpus de test no cubría `EXTRACCION` (2026-09-13)

`tests/poblada/conftest.py` re-apunta 20 constantes de `lib_config` al corpus sintético y
`EXTRACCION` no estaba. Los chequeos que la leen veían la **bóveda real de la máquina**: medido en
una instancia poblada, `extraccion_despaginada (68)` —el conteo de la bóveda de verdad, que el
corpus sintético (seed=42, 0 extracciones) no puede producir— rompiendo los **dos** tests que
existen para fijar el comportamiento del lint. Verdes en el template, rojos en cualquier instancia:
el gate `poblada` no podía distinguir «regresión» de «bóveda poblada».

⚠ Preexistente, no de la tanda que lo destapó. Y no es sólo el lint: **nueve módulos** leen la
constante, entre ellos `lib_quotes` —el juez de citas de #324, que cachea por
`str(cfg.EXTRACCION)`— y `entity`/`replace_pdf`, que además **escriben**.

**Qué cambió (1.269.0).** Las tres que faltaban (`EXTRACCION`, `MAILTO_FILE`, `STATUS`) entran al
mapa, y —lo que cierra la clase— `tests/poblada/test_aislamiento.py` **compara** `_PATH_ATTRS`
contra las constantes de path que `lib_config` expone, leídas del módulo: si mañana aparece una
nueva, el test la exige sin que nadie se acuerde. Más su simétrico: que el fixture las re-apunte de
verdad. Dos declaraciones del mismo mapa que divergieron es la regla de método nº 2, y esto es el
corolario de INV-101 un nivel más abajo.

⚠ Lo que **no** se hizo: firmar la regla en `portadores.yaml`. El gate de #409 compara **llamadas a
funciones** (`carriers.calls` es AST sobre `ast.Call`) y acá lo compartido es una **constante leída
por atributo**, que no puede ver. La red que cierra la clase es el assert, que es más fuerte que una
lista firmada; queda dicho para que nadie lo lea como un portador sin declarar.

## #462 · la propuesta mostraba el arranque del bullet, no la cláusula que decidió (2026-09-13)

Validando #456: las propuestas eran **correctas** y el extracto las hacía parecer lo contrario. La
evidencia impresa decía *«Esta vista se leyó del preprint de arXiv»* y el `documento` propuesto
decía `publisher`; la cláusula que ancló —*«el PDF **en disco** es hoy la copia del editor»*— está
**400 caracteres después**, y el extracto cortaba a ~110 desde el principio del bullet. Medido: **10
de 37** propuestas se leían así, y las 10 estaban bien clasificadas.

`propose_pdf_leido` se quedaba con la clase y **descartaba la línea**; la información que hace
auditable la propuesta ya estaba calculada y se tiraba una línea antes de imprimirse. Es #289 en
otra superficie: el operador no podía distinguir *«la cláusula lo decidió»* de *«el detector se
equivocó»* sin abrir el JSON, y el modo de falla es firmar una propuesta que no se entendió.

**Qué cambió (1.269.0).** `cfg.deciding_clause` devuelve la **cláusula** que ancló y produjo la
clase —con la misma partición que el clasificador, no una segunda lectura— y la propuesta imprime
eso.

**Devuelto y corregido (1.269.1).** Con v1.269.0 el lint seguía dando **5** y los tres de
codificación seguían ahí. Las tres pasadas del plegado eran correctas —aisladas hacen exactamente lo
que el commit promete— y **nunca veían una llave**: `bibtex_fields` pelaba el agrupamiento
(`valor.replace("{","").replace("}","")`) antes de entregar el campo, con su motivo declarado (ADS
escribe `author = {{Mayor}, Michel}`). Sin `}` de cierre, `\textquotedblleftStellar` **es** un
comando de 25 letras y el borrado genérico se llevaba la palabra:

```
v1.266.1: 'Comment on \textquotedblleftStellar activity masquerading'   (no plegaba)
v1.268.2: 'Comment on  activity masquerading'                            ← ya se la comía
v1.269.0: 'Comment on  activity masquerading”'
```

Y `_TEX_LAYOUT_RE` matcheaba sólo el nombre (su cuantificador de argumento es `*`), dejando
`-0.5ex` como texto.

**Qué cambió (1.269.1).** El pelado de llaves **se mueve después del plegado**: `bibtex_fields`
devuelve el valor con su agrupamiento **intacto** y el único que pela es `fold_tex`, como último
paso. `check_sources` —el otro consumidor, que saca el apellido del `author`— pide el pelado por ese
mismo plegador, que además le resuelve el acento de un `Cram{\'e}r`.

⛔ **La regla: un plegador de markup se aplica sobre el markup INTACTO; el normalizado que borra
delimitadores va después, nunca antes.** Es la regla de método nº 2 en su forma más pura — los tests
del fold le pasaban cadenas **con** llaves y el único productor real le pasaba cadenas **sin**
llaves, y el bug vivía exactamente en esa diferencia. Por eso el gate quedaba verde en el template
con el caso medido rojo en la instancia. El test nuevo va contra `bibtex_fields`, no contra una
cadena escrita a mano.


## #465 · el ratchet de tamaño medía el techo, no el presupuesto (2026-09-14)

**Estado al medir.** `CLAUDE.md` 1929 líneas / 157 564 B contra techo 1936 / 158 800: **7 líneas
libres**, el mismo estado que #340 midió al pasar el muro a aviso (1639/1640). Serie por `git`:
21 kB (1-jul) → 32 kB (1-ago) → 133 kB (1-sep) → 158 kB (14-sep), ~1,8 kB/día. Firmas en
`crecimientos`: **43 subas, 0 rechazadas** (2026-08-31 → 2026-09-13). El gate pasaba en verde.

**Lo que NO era la salida, medido antes de tocar.** (a) Prosa de medición inline: 77 líneas, **5 %
de los bytes**, casi toda dentro de la regla como su consecuencia — el archivo sigue en la densidad
que #340 midió (3 %). (b) Mover el schema de notas a `docs/` (`### papers/`: 405 líneas, 21 %): de
las 752 líneas de la zona candidata, el 97 % tiene red —39 % bloqueante del lint, 11 % backlog, 33 %
guarda en script o test— pero **se cobra en el cierre o al correr el script, no antes de escribir**;
72 de 137 anclas viven sólo en `CLAUDE.md`. Descartado por la restricción del usuario (no perder
ninguna regla). (c) «Duplicación con los skills»: 6-gramas normalizados sobre los 141 bloques con
ancla (1427 líneas) — 49 bloques comparten ancla con un skill, **2 bloques / 12 líneas** son copia
real (≥ 50 % de texto en común), 45 sólo comparten el `#N`: el skill cita la regla, no la repite.

**Lo que sí salió.** Partir por audiencia: reglas de método 1-3, convención de idioma y las diez
redes → `docs/desarrollo.md` (−103 líneas, −7,9 kB, −5 %): una instancia no escribe código del
framework (#377). Las reglas 4-6 se quedan: rigen operaciones de bóveda, no de código —«riesgo ~0
sobre el bloque entero», como proponía el issue, no era cierto—. Techo 1936/158 800 → 1835/150 000.

**Hallazgo secundario, verificado.** La entrada de #345 en `crecimientos` no tenía `- fecha:` y
YAML la anidó en la del merge de #344: 44 `ancla:`, 43 entradas parseadas, la firma del merge
reemplazada por la de #345 sin que el gate lo viera (compara sólo la última). ⚠ La red que se
escribió primero contaba `- fecha:` y **no cazaba el defecto original** (43 = 43, porque la entrada
anidada no tenía esa línea): se vio al re-crear el defecto y ver el test en verde. La que quedó
cuenta `ancla:`.

**Red nueva (`tests/test_doc_size.py`):** `sale:` obligatorio en toda suba desde 2026-09-14; alarma
de pendiente (aviso, no rojo: ≥ 6 subas en 14 días, anclada a la última suba y no al calendario —
hoy dispara con 44); techo por `SKILL.md` (los 4 grandes: 13 kB el 1-jul → 185 kB hoy;
`verify-citations` solo 66 kB) con suba firmada en `crecimientos_skills` y techo declarado al
nacer. Las seis mutaciones dirigidas mueren por la línea que prueban.

## #463 · el chequeo contra un tercero sin salida para «el tercero se equivoca» (2026-09-14)

**El caso.** `check_sources.py ica` en `Almagesto-Tesis` reportó `2012Naik` → *declarado «Naik»,
Crossref dice «R.»*, **bloqueante**. La entrada y el DOI están bien: la primera página del PDF —la
autoridad que #392 manda abrir— dice *«Ganesh R. Naik»*, y el registro de Crossref para
`10.5772/52324` trae `[{"given": "Ganesh", "family": "R."}]`: InTech cargó mal el nombre **en el
catálogo** y perdió el apellido. `crossref_meta` lee bien lo que hay; lo que hay está mal.

**Por qué era peor que una operación trabada.** Las tres salidas prescritas suponen que el
equivocado es el repo: corregir `sources:` publica `author: R.` —la atribución falsa que esta misma
categoría existe para impedir—, migrar a `extra_core` no cambia quién tiene razón, y el DOI es el
correcto. La cuarta, no escrita, era borrar el veredicto del registro: la próxima corrida lo repone.
Y como el hook `pre-commit` corre el lint, el único bloqueante de toda la bóveda dejaba **cada
commit siguiente** —de cualquier sujeto— pasando por `--no-verify`, que apaga el chequeo entero.

**La regla, no el caso.** Todo chequeo que compare lo que el repo declara contra un tercero necesita
una salida para «el tercero se equivoca», y esa salida es una **firma versionada con motivo**, no la
corrección del dato correcto — la forma que el framework ya usa en `--drop-core … --reason`,
`no_sintetizado`, `segunda_mano_revisada` (#433) y `no_vista`.

**Lo que se implementó.** `metadata_revisada: [{campo, declarado, catalogo, motivo, fecha}]` en el
item de `sources:`; `cfg.metadata_review` es la **única** implementación de la regla (la llaman el
lint y `check_sources`); `check_sources.py <slug> --firmar <key> --campo <c> --motivo "<por qué>"`
imprime el bloque listo para pegar y **no escribe** `themes.yaml`, con los dos valores sacados del
cruce REGISTRADO y no de memoria (#392).

**La decisión de diseño que importa: la firma cubre un ESTADO, no un campo.** Si apagara el campo,
el día que el catálogo se corrige nadie se entera y la firma se vuelve un apagador permanente. Vale
mientras `declarado` y `catalogo` sigan siendo los que firmó; si cualquiera se mueve, **vuelve a
bloquear** nombrando qué cambió. Es la doctrina del ancla de verificación (D-4) y de `if_version`.
Y la firma **rota** no se ignora: la forma se juzga sobre **todas** las entradas, no sobre la que
matchea el campo consultado — un `campo: autor` (typo) no matchea ninguna consulta, así que mirando
sólo la que matchea el typo entraba **mudo**, que es el modo de falla de #71 y #73.

**Alcance declarado (#409).** Se firmó en `tools/portadores.yaml` sobre 10 módulos que matchean
`crossref|datacite`: **usan** `lint` y `check_sources`; los otros ocho quedan `fuera-de-alcance`
**con motivo**, y los dos que llevan la misma relación se declaran como tales —`check_retractions`
(su veredicto es un hecho del catálogo sobre el paper, sin par declarado↔catálogo que firmar) y
`sweep_external` (reporta y pregunta antes de aplicar, AUD-206: no bloquea)—. `bibtex_drift` (#397)
tiene un caso vivo del mismo tipo (`2006Tichavsky`, con `Crame/spl acute/r` en la exportación de
IEEE) y es **backlog**, así que no frena nada: cuando bloquee, la firma es ésta y no una nueva.

**Redes.** Las 4 funciones nuevas y las 6 guardas de `metadata_review` mueren en su test dirigido.

## #466 · el filtro server-side que repetía el criterio normalizado (2026-09-15)

`fetch_bibtex.doi_candidate` mandaba a Crossref `query.author=<familia>` **y** comparaba después el
apellido con `cfg.method_key`, que pliega la diéresis. Crossref **no la pliega al buscar**, así que
el registro cuyo `family` es «Hyvärinen» —el que el chequeo local aceptaría— se descartaba antes de
llegar a esa línea.

**Sonda contra el servicio real** (2026-09-15, mismo título, `rows=5`, una sola variable):

| query | ¿aparece el título exacto? | top-1 |
|---|---|---|
| **CON** `query.author=Hyvarinen` | **no** | otro paper, `family: 'Hyvarinen'` |
| **SIN** `query.author` | **sí** | `family: 'Hyvärinen'` |

Y el motivo publicado decía *«Crossref devolvió 5 resultado(s) y ninguno con el título EXACTO»*
sobre un caso donde el título **matchea exacto**: quien lo lee concluye que Crossref no tiene el
trabajo. Regla de método 4 — un mapa que atribuye mal es peor que uno vacío.

**Lo que entró.** Dos etapas con **una sola regla de juicio** (`_crossref_try`, para que la
severidad de #397/#399 no derive entre ellas): la 1 conserva el filtro —recall preciso, y si
resuelve la 2 **no se corre**— y la 2 lo suelta con `rows` 5 → 20, porque sin el filtro compiten más
registros por slot (en la sonda el bueno entró **5.º**). La severidad no se afloja: sigue exigiendo
título exacto **y** apellido normalizado, sólo que ahora sobre candidatos que llegaron. El motivo
declara las etapas y lo que trajo cada una, y la red que no contesta **corta** en vez de dejar que
la etapa 2 convierta un 429 en un veredicto (D-43).

**Verificado end-to-end contra Crossref**: el título de Hyvärinen & Oja 2000 devuelve
`10.1016/s0893-6080(00)00026-5` con `[sin query.author (#466)]` en el motivo. Antes: vacío.

⚠ **Portadores: cero, y declarado igual** — es el único lugar del repo que filtra server-side por un
campo de texto no-ASCII y lo re-compara normalizado (`query_ads` lee `author` de la respuesta, no lo
manda en la query). `--check` en 0 no alcanza si nadie enumeró (#409).

## #467 · el hueco de `bibtex` era mudo, y el lint no tenía dónde verlo (2026-09-15)

`bibtex_for` **calculaba** el motivo del hueco y lo tiraba por stdout de una corrida que además
escribe: la distinción que su propio docstring promete —*«no tiene exportación oficial»* vs *«nadie
preguntó»*— se perdía al terminar el proceso. Medido: **17 de 272** notas sin `bibtex`, con
`bibtex_accessed` poblado en **0** de las 17, y `lint.py` en **rc 0** — sus dos categorías
(`bibtex_sin_fuente`, `bibtex_drift`) miran notas que **ya** tienen entrada.

**Lo que entró.** `sin_bibtex: <motivo>` + `bibtex_accessed` del intento, estampado por
`fetch_bibtex` y **borrado** cuando el hueco se cierra; dos categorías de lint, la declarada
**aparte** de la muda (AUD-207). Es el sexto campo de la familia del motivo obligatorio.

**Orden forzado por el propio issue**: #466 primero. Persistir hoy el motivo habría persistido uno
**falso** —decía «ninguno con el título EXACTO» sobre casos donde el título matchea—, y un motivo
falso escrito en la nota es peor que ninguno (regla de método 4).

**El borrado de la clave NO se duplicó** (#244): `make_notes._drop_keys` subió a
`lib_config.drop_fm_keys_from_block` —con `drop_fm_keys` como envoltorio por archivo— y `make_notes`
delega. ⚠ La guarda de re-parseo compara contra el **ANTES** y no es `is None`: `split_fm` devuelve
`{}` tanto para «no parsea» como para «no hay», así que con `is None` no dispararía nunca — el falso
limpio de siempre. Y esa mitad tiene su propio caso de uso: la nota que **ya** estaba rota se
repara sacando la clave que la rompió, así que una guarda que mirara sólo el DESPUÉS la dejaría sin
forma de arreglarse con la herramienta.

**Un portador que apareció solo.** `carriers --check` marcó `fetch_bibtex` contra el patrón
`sin_abstract` de #416: matchea porque el docstring nuevo **nombra** la familia de campos. Declarado
`fuera-de-alcance` con ese motivo — no lee ni escribe el campo. El gate haciendo lo suyo sobre prosa.

## #468 · un 429 movía la nota de la deuda a «decisión registrada», con rc 0 (2026-09-15)

#467 persistió el motivo del hueco. La mitad que faltaba es **cuál motivo se puede persistir**: los
tres carriles de la cascada devolvían el **mismo vacío** para *«el servicio no contestó»* y para
*«el servicio contestó que no hay»*, así que `main` concatenaba el motivo de red al del hueco y lo
**estampaba**. `sin_bibtex` es el campo que el lint titula *«decisión registrada, **no es deuda**»*:
un 429 de Crossref sacaba la nota del backlog y la ponía del lado de la firma, sin que nadie firmara.

**Población: 0 de 13 hoy** — en la corrida real de esta bóveda (2026-09-15) Crossref contestó las 13
veces. Latente, no realizado, y así lo declara el issue. ⚠ Pero la condición está **medida en este
repo**: la sonda de #466 (2026-09-14) reporta *«1 no evaluable (`2003Sarela`, HTTP 429)»* — una de
17. Con el código de v1.272.0, esa misma corrida habría escrito el hueco declarado.

Tres consecuencias, ninguna reversible sola: **rc 0** (`errores` sólo juntaba fallos del carril
ADS), la deuda desaparecida del único reporte que la nombraba, y con `--slug` **la cadena estampada**
(D-57) sobre notas que nadie midió. Para volver a verlo había que re-correr el paso caro — lo que
#467 existía para evitar.

**Lo que entró.** Los cuatro carriles devuelven la señal de red **aparte** del veredicto:
`ads_bibtex` agrega los bibcodes **sin consultar** (por bibcode, no en la prosa del error),
`doi_bibtex` y `arxiv_bibtex` un tercer/segundo elemento, y `doi_candidate` el que `_crossref_try`
ya calculaba y ella tiraba por el mismo slot. `bibtex_for` los junta en `sin_medir`, y mientras esa
lista no esté vacía el motivo **no es un veredicto**: no se estampa, la corrida sale en **rc 2** y
`save_paso` no firma. ⛔ La distinción quedó **en el campo, no en la prosa**: quien la lee es una
categoría del lint, no una persona.

**El corte 4xx / 5xx es parte del arreglo**, no un detalle: el 404 de arXiv *es* una respuesta —«ese
id no está»— y clasifica como hueco medido, igual que el 404 de ADS (#399). Sin esa línea, el fix
cambiaba un falso «decisión» por una deuda permanente que nadie puede cerrar.

**Portadores (#409).** Enumerados con `carriers --propose fetch_bibtex.stamp_bibtex_gap --patron
'cfg\.stamp_fm_fields|save_registro|_red\.yaml'`: 8 módulos, los 8 `fuera-de-alcance` con motivo.
Cinco ya llevan la regla bien —`sweep_external` (`rc == 2` y el detector fuera de `cubrio`, el
precedente exacto), `check_retractions` (a `errors`, nunca a un veredicto por paper), `check_sources`
(`no-evaluable` en el vocabulario cerrado), `make_notes --fill-abstracts` (`continue` sin escribir) y
`lint` (SIMBAD: `null` ≠ `[]` → ⛔ NO EVALUADO)—; los otros tres no consultan afuera. `fetch_bibtex`
la reintroducía un nivel más abajo, sobre el único campo de la familia que además **se escribe en la
nota**.

## #469 · el test del codificador asserteaba que la bóveda no tiene bloqueantes (2026-09-15)

`test_lint_no_muere_en_una_consola_no_utf8` dice qué mide: que el `print` final del reporte no tire
`UnicodeEncodeError` en una consola `ascii`. Lo probaba su primera línea. La segunda —`assert
r.returncode == 0`— afirmaba otra cosa: que **la bóveda de quien corra la suite no tiene
bloqueantes**. `exit 1` es el trabajo del lint y el estado normal a mitad de una operación.

**Dos poblaciones medidas.** En la copia de `tools/mutar.py`, que excluye `vault/raw/pdfs` a
propósito: **1415 filas** ancladas a `pdf:` reportadas como archivo ausente, exit 1, y
`mutar.py <archivo>` devolviendo 2 para **cualquier** archivo — la **red #1 inoperable** por un solo
test («1 failed, 3008 passed»). En el árbol real de `Almagesto-Tesis`, cada vez que la bóveda tiene
deuda bloqueante: rojo con `assert 1 == 0` y `stderr` **vacío** — quien lo lea concluye que el
reporte no sobrevive a una consola `ascii` (regla de método 4, un mapa que atribuye mal).

**Reproducido acá antes de tocarlo** (regla de método 3, el test visto morir por la línea que
prueba). La semilla del template está limpia, así que el defecto no se manifiesta solo: se sembró un
wikilink roto en `vault/wiki/queries/`, el lint salió en **rc 1** sin `UnicodeEncodeError` ni
traceback, y el test **viejo** murió con `assert 1 == 0` / `stderr=b''` mientras el **nuevo** pasaba.

**Lo que entró.** El test asserta lo que nombra y nada que dependa del contenido: sin
`UnicodeEncodeError` **y sin `Traceback`** en `stderr` —una excepción no atrapada sale con el mismo
`1` que los bloqueantes, así que el rc no la distingue—, `returncode in (0, 1, 2)` (el vocabulario
cerrado del lint: limpio · bloqueantes · no evaluado) y el reporte **llegado** a stdout, porque un
lint que no imprime nada pasaría todo lo anterior sin ejercer el codificador ni una vez. Verificado:
`mutar.py scripts/fetch_bibtex.py` vuelve a correr entero — 13 funciones, 0 sobrevivientes.

**Portadores (#409).** `tools/carriers.py` no puede enumerarlos: sus `ARBOLES` son
`("scripts", "tools")` y esta regla vive en `tests/`. Enumerados a mano con
`grep -rn "subprocess.run" tests/*.py` filtrando los `tmp_path`: son **dos** los tests que corren un
proceso externo contra el repo real. El otro, `test_rutas_absolutas`, **ya la lleva bien** —
`pytest.skip` con motivo visible cuando no hay `.git`— y su docstring documenta este mismo daño
(*«Un test agregado hoy dejaba inoperable el gate que audita a todos los demás»*). La regla quedó
escrita en `docs/desarrollo.md`, al lado de INV-101.

⚠ **Lo que NO entró, y por qué.** El issue sugiere symlinkear `pdfs`/`fulltext` en la copia de
`mutar` en vez de omitirlos. No se hizo: la promesa de cabecera de `mutar` es *«el árbol real NO se
toca»*, y un symlink la rompe para esos dos directorios a cambio de nada que el fix estructural no
dé ya. La exclusión es correcta para lo que la copia necesita; lo que no podía seguir era que un
test dependiera de ella.

## #471 · la exportación de ADS traía la revista como macro, y el bloque no se pegaba (2026-09-15)

Reportado desde la instancia (nicklessagus/Almagesto-Tesis#6) al alinear una entrada del `.bib` de
la tesis con su ficha: `2026ARA&A..64..449B` con `journal = {\araa}`. Sin `aas_macros.sty` el campo
compila **vacío**, y `bibstem` (`ARA&A`) no es un nombre. Cada entrada nueva del `.bib` exigía
reemplazar la macro a mano — la transcripción que #397 existe para eliminar.

**Población (instancia, 2026-09-15): 126 de 219** bloques con `bibtex_source: ads`. Por macro:
`\aap` 63 · `\apj` 21 · `\mnras` 19 · `\aj` 7 · `\pasp` 3 · `\apjl` 2 · `\pre`, `\nat`,
`\memsai`, `\araa`, `\apjs`, `\aaps` 1 c/u. En el template, 0 (la semilla no corre
`fetch_bibtex`).

**Verificado contra la API real** (mismo `POST /v1/export/bibtex`, dos bibcodes): con
`journalformat: 1` (el default) vuelve `{\araa}` / `{\aap}`; con `journalformat: 3`, `{Annual Review
of Astronomy and Astrophysics}` / `{Astronomy and Astrophysics}`. El resto del bloque es idéntico.

**Lo que entró, y lo que NO.** El issue de la instancia proponía dos salidas; la segunda —una tabla
fija de las 12 macros presentes → nombre— se **rechazó**: un `bibtex` con procedencia `ads` tiene que
ser lo que ADS devolvió, y una tabla en el repo es un campo de la cita redactado acá (INV-151). Entró
la primera: `ads_bibtex` pide el formato 3, y `lib_config.bibtex_journal_macro` —UNA función— decide
para `fetch_bibtex` (la nota con macro es **pendiente** sin `--force`: la cadena idempotente cierra
el backlog) y para el lint. Sólo cuenta el campo que es exactamente una macro: `{A\&A}` no dispara.
⚠ Desde #473 esa función es `lib_config.bibtex_no_pegable`, que la envuelve: la regla no cambió, se
descubrió que tenía **tres** síntomas y que #471 cubría uno.

**Portadores (#409).** `carriers --propose lib_config.bibtex_no_pegable --patron
'journalformat|get\("bibtex"\)'`: 2 llaman (`fetch_bibtex`, `lint`), 0 matchean sin llamar.

## #478 · la tabla derivada que no declara su cobertura (2026-09-16)

Lo levantó el validador al cerrar #477, como observación y no como devolución. #477 firmó que el
vocabulario cerrado es **una** lista; esto cierra el otro lado: **quién deriva de ella**.

Barrido sobre `scripts/` y `tools/` (dict de módulo cuyas claves son subconjunto de un vocabulario
cerrado de `lib_config`, con 2+ claves). Devuelve **dos**:

| tabla | vocabulario | cubre | falta |
|---|---|---|---|
| `harvest_views._DOC_DE_FUENTE` | `PDF_SOURCE_OK` | ads, eprint, publisher | **web** |
| `make_notes._FULLTEXT_QUALITY` | `FULLTEXT_SOURCE_OK` | ocr, pdftotext, web | ninguna |

⚠ **El hueco de `web` no era el defecto.** Está documentado y es doctrina D-43: un snapshot no
lleva marca de arXiv ni firma de reemplazo, así que no tiene testigo y sale **no evaluable con su
motivo**, que es la tercera respuesta y no la segunda. El defecto es que **esa decisión vivía sólo
en un comentario**: nada la cruzaba contra la constante, así que el día que `PDF_SOURCE_OK` gane un
quinto valor, ese valor cae por el mismo `.get()` y **no hay cómo distinguir «deliberadamente no
evaluable» de «se olvidaron»** — la confusión que D-43 existe para no producir, dentro del código
que la predica. Y `_FULLTEXT_QUALITY`, que hoy cubre todo, desempata entre copias del mismo paper
con default 0: un valor nuevo perdería contra `ocr` **en silencio**, o sea que una extracción de
mejor calidad quedaría descartada sin que nada avise.

**Lo que entró.** Cada tabla declara su complemento como constante hermana (`_SIN_TESTIGO`,
`_FULLTEXT_QUALITY_FUERA`) y un test cruza la **partición** contra el vocabulario. ⛔ Partición y no
inclusión: `claves ⊆ vocabulario` ya se cumplía en las dos y no habría cazado nada — lo que tiene
que romper es el vocabulario que **crece**. Verificado: agregando un valor ficticio a cada
vocabulario, los dos tests caen.

**Y la mitad que arregla la clase (#409), que es la que importa:**
`test_toda_tabla_derivada_de_un_vocabulario_cerrado_declara_su_cobertura` corre el mismo barrido
sobre el repo y exige que toda tabla encontrada esté en `TABLAS_CON_COBERTURA`. Las dos de hoy ya
tienen su cruce; lo que ese assert cierra es la **tercera**, la que alguien escriba mañana.
Verificado agregando una tabla nueva en `triage.py`: el test la nombra con su vocabulario. Lleva
además su propia red —que el barrido siga viendo las conocidas—, porque un barrido que deja de
reconocerlas pasaría con **cero** tablas miradas, que es el falso limpio de D-43 dentro del gate
que existe para no producir uno.

⛔ **Por qué NO tiene entrada en `tools/portadores.yaml`**, y no es un olvido: su «¿quién más lleva
esta regla?» lo contesta el **barrido**, que es exhaustivo por construcción. Una declaración firmada
a mano sería estrictamente peor —hay que acordarse de firmarla—. La regla no vive en un símbolo de
`scripts/`: vive en la relación entre cada tabla y su vocabulario, y eso se **enumera**, no se
declara.

## #477 · el barrido que #476 habilitó: 5 reglas que viven en una constante (2026-09-16)

#476 hizo declarable la regla cuyo portador compartido es una constante. Éste es el barrido que
quedó pendiente al cerrarlo, y su valor está tanto en lo que entra como en lo que **se descarta con
motivo**. Sobre el template: 86 constantes públicas de `lib_config`, **32 leídas por dos o más
módulos**, **0** firmadas.

| clase | n | se declara | por qué |
|---|---|---|---|
| ruta de la bóveda | 14 | **no** | su regla es *«no hardcodear»*, y `portadores` pregunta quién la LLEVA (medio repo), no quién la evade: 14 entradas con hasta 18 consumidores harían ilegible el archivo sin cerrar esa otra pregunta |
| string / marca | 8 | **no** | su divergencia rompe algo **ruidoso, no silencioso**: si el escritor y el lector de una marca divergen, la marca no aparece |
| regex de parseo | 4 | **no** | ídem, y `lib_blocks` ya centraliza el parseo que importa |
| **vocabulario cerrado** | 4 | **sí** | el valor fuera de lista cae por un `else` **en silencio** (#296/#80) |
| **tabla de decisión** | 2 | 1 | `AUTORIDAD_CAMPO` (#70/D-1); `BIBTEX_NO_PEGABLE` ya va por la función que ambos llaman (#473) |

Las cinco declaradas y sus portadores: `PDF_SOURCE_OK` (5 lectores), `PENDING_OK` (3),
`FULLTEXT_SOURCE_OK` (2), `UNIDAD_CITA_OK` (2), `AUTORIDAD_CAMPO` (2). `portadores.yaml`: **54 → 59**
reglas.

**Lo que encontró el gate al declararlas, y es el punto.** Los patrones de las entradas nuevas son
el nombre del **campo** (`pdf_source`, `unidad_cita`), no sólo el de la constante, y eso levantó
**7 módulos** que tocan el campo sin leer la lista. Cada uno pedía una respuesta distinta, y
ninguno era un portador:

- `fetch_arxiv` y `fetch_web` registran su rama con un **literal que la cadena siempre conoce**
  (`eprint`, `web`): no eligen entre valores.
- `extract_fulltext` re-estampa por **verdad de disco** —la marca de arXiv en el `.txt`, que es
  retroactiva (#57)—, o sea que su entrada es el archivo y no un valor declarado.
- `discover` **propone una URL y para** (#313/#358); `extraction_prompt` lo nombra en la prosa del
  prompt; `harvest_views` y `proposals` **consumen** una unidad ya validada.

Los siete quedaron `fuera-de-alcance` **con su motivo**, que es la mitad del gate que evita la
atribución falsa: decir «lleva la regla» de quien sólo toca el campo sería el mapa que la regla de
método nº 4 llama peor que el vacío.

## #476 · el gate de portadores sólo veía una de las dos formas de llevar una regla (2026-09-16)

#409 pide que toda regla nombre a sus portadores y que el gate los verifique. `carriers.calls`
responde mirando **sólo `ast.Call`**, así que una regla cuyo portador compartido es una
**constante** —una tabla, un vocabulario cerrado, un regex— no se podía declarar: se lee por
atributo (`cfg.EXTRACCION`) y eso nunca es una llamada, de modo que el gate contestaba *«declarado
`usa` y NO llama»*. Reproducido antes de tocar nada, sobre una entrada con dos consumidores reales:

```
-> (entrada de prueba)/scripts/fetch_bibtex.py: declarado `usa` y NO llama a `lib_config.BIBTEX_NO_PEGABLE` …
-> (entrada de prueba)/scripts/lint.py:         declarado `usa` y NO llama a `lib_config.BIBTEX_NO_PEGABLE` …
```

⚠ El número de esa entrada de prueba se escribe así a propósito: un `#N` inventado en un documento
lo levanta `test_todo_numero_de_issue_que_el_repo_cita_existe` (#292), y con razón — pasó al
redactar esta misma entrada.

Las dos salidas que quedaban eran malas: declarar `fuera-de-alcance` a un módulo que **sí** lleva la
regla —una atribución falsa, que la regla de método nº 4 llama peor que el vacío— o no declarar la
regla. Se eligió la segunda dos veces, y las dos quedaron anotadas: **#461** se cerró **sin firmar**
en `portadores.yaml` con la nota de que era un hueco del gate, y **#473** sólo pudo firmarse porque
*además* de la tabla existe una función que ambos consumidores llaman.

**Población (template, 2026-09-16).** `lib_config` expone **86** constantes públicas; **62** las lee
al menos otro módulo y **32 las leen dos o más**, o sea 32 candidatas a ser el portador compartido de
una regla. Declaradas como `funcion:` en `tools/portadores.yaml` antes de este issue: **cero**.

| constante | módulos que la leen |
|---|---|
| `PAPERS` | 18 |
| `ROOT` | 15 |
| `FULLTEXT` | 14 |
| `ALMAGESTO_VERSION` | 13 |
| `EXTRACCION` | 9 |

**Lo que entró.** `carries` hace UNA pregunta —«¿este módulo lleva la regla?»— y ramifica por lo que
el **símbolo** es (`es_callable`), nunca por el consumidor: una función se lleva llamándola
(`calls`, sin cambios), una constante leyéndola (`reads`). ⛔ Ramificar es lo que conserva el
veredicto de las reglas que ya cerraban en 0: `ROOT` y `PAPERS` los toca medio repo, así que contar
lecturas de atributo para una regla de función volvería portador a quien sólo la nombra —
exactamente lo que #347 midió y prohibió—. Y el reporte de `--propose` **nombra la vía** (`LLAMAN a`
vs `LEEN`), porque las dos piden acciones distintas: a una función hay que hacerla llamar, a una
constante hay que leerla.

**El efecto inmediato**, que es la prueba de que el hueco era real: `--propose lib_config.EXTRACCION`
pasó de no poder enumerar nada a listar sus **9** portadores, y la regla de #461 quedó **firmada**
con los nueve motivos, ocho meses de deuda declarada cerrada por el mismo cambio que la hizo
posible. `portadores.yaml`: 52 → 54 reglas.

## #474 / #475 · el borrado que rehusaba, y el que igual estampaba el hueco (2026-09-16)

Los levantó la **validación de #473 en la instancia**, corriendo `fetch_bibtex.py` contra la bóveda
real. Dos de las tres clases de #473 validaron; la tercera —la que **descarta** el cascarón— no
llegó a la nota, y dejó a la nota en el estado que el fix dice impedir.

**El mecanismo, en cuatro pasos.** El bloque de Crossref llega en **una línea con `\n` final**, así
que `yaml.safe_dump` lo serializa como escalar entrecomillado de cuatro líneas **con una línea
vacía** antes de la comilla de cierre:

```yaml
bibtex: '@book{2010, ISBN={…}, url={…},
  DOI={…}, publisher={Elsevier}, year={2010} }

  '
bibtex_source: crossref
```

1. `fm_key_span` define continuación como *«línea indentada NO vacía, o item `- `»*, así que **se
   frena en la línea vacía** y devuelve dos líneas de las cuatro (#474).
2. `drop_fm_keys_from_block` deja huérfana la `  '` de cierre.
3. La guarda de #244 hace su trabajo: el re-parseo falla, **no se escribe nada** y devuelve `False`.
4. `fetch_bibtex` **ignora el retorno** (#475): anuncia el borrado, y `stamp_bibtex_gap` escribe
   `sin_bibtex` sobre la nota que todavía tiene el bloque.

**Población de #474: 19 de 259** notas con `bibtex` no pueden perder el campo sin romper el
frontmatter — **el carril Crossref completo** (`1998Cichocki`, `1998Hyvarinen`,
`1998HyvarinenICANN`, `2000Ikeda`, `2001Hyvarinen`, `2004DaviesNoisyICA`, `2004Himberg`,
`2004Hyvarinen`, …). No es un accidente de un campo: es la forma que el serializador produce para
**todo** valor terminado en salto.

**Y el lint no lo veía.** Con la nota contradictoria en disco, `lint.py` salía en **rc 0**: «hueco
declarado» no la contaba porque tiene `bibtex`, «no pegable» sí la contaba porque tiene `bibtex`, y
no había categoría para *`bibtex` y `sin_bibtex` a la vez*. El estado que el fix declara imposible
era invisible para el único chequeo que podía nombrarlo — por eso la escotilla y su red entran
juntas.

**Lo que enseñan las dos, y es lo mismo que enseñó la jornada anterior.** #474 es la **sexta** vez
que el repo paga «el bloque de una clave» implícito (#244, `_set_lista_de_mapas`, #306, #327, #436
y ésta), y la primera en que lo incompleto es **la definición central** y no un consumidor: se
arregla para los seis de una vez. Y los tests viejos de `fm_key_span` construían el frontmatter **a
mano**, mientras el único productor real es `safe_dump` — el bug vivía exactamente en esa
diferencia, que es la **regla de método nº 2** por tercer día consecutivo. El test nuevo serializa
el bloque real de Crossref.

⚠ **Y el mismo error de test volvió dentro del fix:** los primeros casos del escape (`''`, `\"`)
asertaban el span conservador, que es **el mismo valor** que da la vía correcta cuando no hay línea
vacía — o sea que pasaban con el escape roto. `mutar.py --guardas` los midió: **8 de 13** guardas sin
test que las distinga. Reescritos con la línea vacía adentro (y con una comilla en una clave
posterior, para el caso simétrico), quedó **1 de 13**: `q not in ("'", '"')`, una guarda de **tipo**
cuyo camino alternativo converge al mismo `None`, declarada en su docstring en vez de cubierta por
un test que no mediría nada.

**Portadores (#409).** `fm_key_span`: 1 usa (`make_notes`), 1 fuera de alcance (`fetch_bibtex`, que
llega por el envoltorio). `drop_fm_keys`: 1 usa (`fetch_bibtex`, sus dos llamadas), 1 fuera de
alcance (`make_notes`, que usa el nivel de texto y no persiste).

## #473 · «no se pega» tenía tres formas y #471 cubría una (2026-09-16)

Lo levantó la **validación de #471 en la instancia** (Almagesto-Tesis#6), y por el único método que
podía levantarlo: **compilar el `.bib` de verdad**. Un `.bib` con las 259 entradas de la bóveda más
`\nocite{*}` y `plain.bst`, `pdflatex → bibtex → pdflatex`, antes y después del fix:

| | antes de v1.273.0 | después |
|---|---|---|
| `Undefined control sequence` | **149** (`\aap` 77, `\apj` 25, `\mnras` 24, `\aj` 10, …) | **0** |
| warnings de `bibtex` | 13 | **13** |
| errores de `bibtex` | 2 | **2** |
| `\bibitem` impresos | 257 (sobre 259) | **257** |

El fix de #471 cerró su columna entera y **no movió ninguna de las otras tres filas**: los 13
warnings y los 2 errores son del carril **Crossref/DataCite**, y `fetch_bibtex.bibtex_closed` los
daba por **cerrados** porque sólo miraba la macro de revista. Las tres formas, con su población:

| forma | ejemplo | n | qué hace `bibtex` |
|---|---|---|---|
| cascarón **sin autor ni título** | `@book{2010, ISBN={…}, DOI={…}, publisher={Elsevier}, year={2010}}` | 1 | `empty author and editor` · `empty title` · `to sort, need author, editor, or key`: **la cita se imprime vacía** |
| **mes como macro no estándar** | `month=July`, `month=June`, `month=Sept` | 5 notas | `string name "july" is undefined`: el mes **se pierde** |
| **clave repetida entre notas** | `Hyv_rinen_1998` (`1998Hyvarinen` y `1998HyvarinenICANN`), `Hyv_rinen_2001` | 2 pares | `Repeated entry … I'm skipping whatever remains`: **la segunda entrada desaparece** (257 sobre 259) |

**Lo que entró, y por qué son TRES consecuencias y no un grado.** La regla de #471 no cambió —la
exportación se pide en la forma en que se pega y no se post-procesa (#397)—: lo que cambió es que
cada síntoma pide una acción distinta, y mezclarlas produce un defecto en cada dirección.

- `macro_revista` → **`pendiente`**: el bloque sirve (lleva autor, título, volumen; sólo un campo
  compila vacío) y pedirlo de nuevo lo arregla.
- `sin_autor_ni_titulo` → **`descartable`**: no imprime nada, así que guardarlo es **peor** que el
  hueco —el hueco lo ve el lint, la cita vacía se cuela al PDF—. La cascada sigue al carril
  siguiente y, si ninguno trae una referencia, `fetch_bibtex` **saca el bloque avisando** y declara
  `sin_bibtex` con un motivo que dice que alguien **sí contestó**: la acción de quien lo lea es otra
  (buscar la cita en la portada, no re-preguntarle a un servicio que ya contestó). Es el caso 4 de
  la cascada de #397 —un libro— con un cascarón encima.
- `mes_no_estandar` → **`residuo`**: es lo que Crossref da. Llamarlo pendiente re-bajaría la misma
  entrada en cada pasada y dejaría una deuda que **ninguna corrida puede cerrar**, que es el ruido
  permanente que #435 midió (60 de 62) **dentro del chequeo que #471 creó para que el backlog se
  cerrara re-corriendo**. Se nombra en una categoría aparte, con la salida (`@string{july =
  "July"}`) y sin tocar el bloque.

Y en la otra dirección: llamar `descartable` a un `pendiente` **borra un bloque bueno por un campo
roto**, que es el barrido que #453 pagó con cuatro devoluciones. Por eso la conjunción del cascarón
es angosta —faltan `author` **y** `editor` **y** `title`, los tres que el `.bst` necesita para
imprimir algo—: con título y sin autor la referencia sale incompleta, no vacía.

**Lo que NO entró.** Reescribir el mes o rellenar autor/título desde el frontmatter: sería redactar
un campo de la cita (#397/INV-151). La clave repetida tampoco se renombra —el contrato ya dice que
un bloque es pegable «cambiando sólo la clave», así que cuál renombrar lo decide quien pega—: lo que
faltaba es que la pérdida fuera **visible**.

**Dos regresiones que encontró la suite vieja, y son la regla de método nº 2.** Dos tests
preexistentes cayeron con el detector nuevo, los dos por **fixtures degeneradas**: `@article{x}` y
`@dataset{y}`, bloques sin un solo campo que ningún backend real devuelve. El doble le daba a
`main` un caso que su población no produce. Se corrigieron los dobles, no el detector.

**Portadores (#409).** `carriers --propose lib_config.bibtex_no_pegable --patron
'journalformat|get\("bibtex"\)'`: 2 llaman (`fetch_bibtex`, `lint`), 0 matchean sin llamar.
`carriers --propose lib_config.bibtex_citekey --patron 'bibtex_citekey|startswith\("@"\)'`: 2 llaman,
0 sin llamar — el segundo portador apareció al enumerar: `fetch_bibtex.split_entries` sacaba la clave
de cita **a mano** para indexar la exportación de ADS, que es la misma pregunta que hace el detector
de la repetida. Con dos implementaciones, el índice y el detector dejarían de hablar de lo mismo.

## #472 · el roll-up publicaba deuda sobre un `no_vista` declarado cuando otro sujeto pobló `methods` (2026-09-15)

Lo levantó `audit-note` sobre `ica-ruido` (Almagesto-Tesis), por tres frentes separados. #268 había
hecho valer `no_vista` en las cuatro redes, pero `_estado_paper` la consultaba **sólo si `methods`
estaba vacío** — y `methods` lo puebla la lectura bajo cualquier sujeto. El paper leído para el hub
(`ica`) y declarado `no_vista` para el radio caía a «extraído, no sintetizado».

**Población: 2 de 40** filas de `## Papers que tocan este tema` en `ica-ruido`
(`1994SigPr..36..287C`, leído bajo `ica`; `2011PLoSO...627594P`, bajo `icasso`), con el lint
listando los dos como *«declarado, no es deuda»*: dos capas contradiciéndose sobre el mismo par.
En el template, 0 (la semilla no declara `no_vista`).

**Lo que entró.** La declaración se consulta **antes** de la escalera de `methods`: es por par
(paper, sujeto) y no depende de quién más leyó la nota. Una implementación para los dos roll-ups
(D-10/#300), así que el paper de estrella en la misma situación queda cubierto sin enumerar caminos.
El test nuevo muere sin el fix.

**Portadores (#409).** `carriers --propose make_notes._no_vista_declarada --patron 'no_vista'`:
0 llaman, 5 matchean — los cinco `fuera-de-alcance` con motivo (el lint decide por sujeto en sus
cuatro redes; `lib_config` es el parser; `harvest_views`, `triage` y `fetch_bibtex` no derivan
estado). Los tres «menores» del issue (fecha sin comillas en `vistas[]`, snippet de 80 caracteres,
`## Excluidos` sin fecha) son reglas distintas y quedan en el issue.

## #499 · el detector decidía por fecha y el comando que lo cierra conserva la fecha (2026-09-22)

Reportado desde `Almagesto-Tesis`. `lint.check_stale_verif` decide *«vencido»* comparando la prosa
contra la versión committeada **en la fecha del bloque**; `write_verif_sidecar --reanclar` (#480) —el
comando que el propio framework manda correr para cerrarla— **conserva** esa fecha a propósito
(#395: re-anclar no es verificar). Las dos mitades son correctas por separado y juntas dejan la
categoría encendida **para siempre** sobre el caso que #480 existe para soportar: la corrección
**derivada de la propia verificación** (#282/#257). Las dos ya se contradecían por escrito —la firma
`fuera-de-alcance` de `write_verif_sidecar` en la regla de #431 dice *«su eje de caducidad es el
ANCLA por par … no mira fechas de archivo»*, y el lint mira fechas de archivo—.

**Población (bóveda `Almagesto-Tesis`, HEAD `9eba04e`, con `scripts/` de este template):**

| | antes | después |
|---|---|---|
| `Verificación stale` | **9** de 14 notas de entidad | **0** |
| pares en esas notas | 1499 | 1499 |
| filas que `--reanclar` mueve | **0** en las nueve | — |
| `## Verificación de citas (2026-09-20)` | 9 | 9, con `· re-anclado 2026-09-22` |
| `Cabecera > _Estado —_ desfasada` | 0 | 7 (cierra con `make_notes.py <slug>`) |

Las nueve: `harps-drs` (213 pares), `ica-ruido` (269), `ica` (230), `icasso` (239), `rv-doppler`
(152), `gj_581` (137), `hd_40307` (179), `blanqueo-…-dos-ejes` (41), `fastica-…-de-sesgo` (39). ⚠ El
issue midió **8**: `ica` entró entre su commit (`25e780a`) y el HEAD de hoy. El `0 re-ancladas` es lo
que prueba el defecto — cada par del cuerpo ya tenía su fila con el ancla de hoy, y el lint pedía
igual correr el fan-out sobre 1499 pares que no tienen nada que verificar.

**Lo que entró** (salida 2 del issue, la que respeta #431 y D-12): `--reanclar` **declara** el
arrastre como sufijo del mismo encabezado —`## Verificación de citas (2026-09-20 · re-anclado
2026-09-22)`, `cfg.reanchor_date`— y `check_stale_verif` compara contra `max(d, re-anclado)`. No la
salida 1 (que el detector use `lb.match_rows_to_pairs`): también daba 9 → 0, pero pierde señal —
#407 empareja por **cobertura del extracto**, así que una fila puede ser arrastrada sobre una
afirmación materialmente cambiada—. Y no `--fecha`: publicaría `verificación 2026-09-22` sobre una
ronda que leyó los PDFs el 2026-09-20, o sea un backlog falso cambiado por una **fecha falsa en el
artefacto que viaja** (D-12). La fecha de verificación no se mueve, `verification_date` no cambia de
veredicto (lee la PRIMERA fecha de cada encabezado), una ronda de fan-out **borra** el sufijo y los
reescritores que no re-leen nada (`--resolver`, `--migrate-condition-prefix`, `--restamp-section`) lo
**conservan**.

**El costo declarado:** cerrar `Verificación stale` enciende `Cabecera > _Estado —_ desfasada` en 7
de las 9 (las dos `queries/` no llevan esa línea), porque D-12 publica el arrastre al lado de la
fecha de verificación. Es backlog con salida de un comando —el que la propia categoría imprime— y no
una deuda nueva: es la cabecera diciendo la verdad.

**Portadores (#409).** `carriers --propose lib_config.reanchor_date --patron 're-anclado|reanchor'`:
1 llama (`write_verif_sidecar`, que es quien lo escribe), y `lint` y `make_notes` van declarados
`usa` — son los dos lectores, el que decide la caducidad y el que publica la tercera fecha de D-12.
⚠ Lo que este issue **no** resuelve: `scripts/triage.py` sigue sin declarar en la regla de #431
(preexistente; su `patron` es `last_change_dates|solo_prosa`).

## #500 · el localizador es para VERIFICAR: el gate chequea «está en esa página», no «con qué numeración» (2026-09-22)

Reportado desde `Almagesto-Tesis` con acuerdo explícito del usuario, después de **cobrar** la deuda
que #492 había encendido. La frase que lo abrió: *«esto de citar el número de página de la
publicación es medio una fantasía, nadie va a eso»*.

**El razonamiento que se cayó.** INV-155 justificaba la convención —página **impresa**— con que
*«el localizador es lo que el consumidor COPIA (`\citep[p.~N]`)»*. Ese consumidor **no existe en el
campo de la bóveda**: en astronomía se cita el paper y, si hace falta, la sección o la figura. El
que sí usa el localizador es el **verificador que abre el PDF de disco**, y `Read` rasteriza por
**índice** — o sea que la numeración que el gate castigaba era la *más* útil de las dos. Una
convención elegida para un uso que no ocurre, cobrando deuda sobre el uso que sí ocurre.

**La factura, medida (bóveda `Almagesto-Tesis`, 2026-09-22).**

| | número | qué dice |
|---|---|---|
| localizadores en estado `indice` esa mañana | **518** | la categoría entera |
| de ésos, en papers cuyo PDF **nunca se reemplazó** | **438 (85 %)** | no es consecuencia de #436/#437: las notas citaron la hoja del archivo desde el día uno y nada lo chequeaba hasta #492 (19/09). El gate encendió una factura **retroactiva de un mes** sobre trabajo que no estaba mal |
| cobrados con `apply_fixes` | **413** | una sesión entera, 88 filas re-ancladas, dos defectos del corrector, una guarda nueva (numeración impresa incoherente en `2003nnsp.conf...27H` y `1997Wentzell`) y +9 «fuera de alcance» por la ventana de 80 caracteres. **Valor para el consumidor real: cero** — la afirmación era verificable antes y después |
| residuo que pedía juicio o PDF por unidad | **105** | 73 compuestos, 18 en salvedades, 10 con numeración incoherente, 4 duplicados |
| **`MAL`** (la cita NO está en la página que dice) | **68 → 68** | la mitad que sí vale se ve **igual** con las dos reglas |

**Lo que entró (1.303.0).** `quote_page_verdict` pasa a **`ok | mal | no_evaluable`** (`impresa` se
renombra `ok`: un estado llamado «impresa» que acepta el índice miente — regla de método nº 4) y la
cita en la página que el localizador nombra, **por cualquiera de las dos numeraciones**, es `ok`;
entra ahí también el caso que antes salía *no evaluable* por «coincide con el índice y ese `.txt` no
tiene numeración impresa derivable», porque ya no hay convención que decidir. `REGLA_LOCALIZADOR`
manda **sección, figura, tabla o ecuación primero** —sobreviven al cambio preprint→editor— y la
página como pista en la numeración que sea, con `[índice del PDF]` **opcional**; se conservan
`L1234` (#80/#200) y `Fig. N, p. M` (#195). `contrast --validar` pierde `pag_indice` y
`pag_declarado` (y sus claves `pagina_indice`/`pagina_indice_declarado` en `_citas.yaml`), y
`repaginate._check_item` deja de rechazar la respuesta que coincide con el índice.

⛔ **Lo que NO se aflojó.** El `mal` y sus dos evidencias —el número impreso en la página hallada
(#493) y la etiqueta `L45` sin plegar (#496)— quedan intactos: sirven para decidir `mal`, no para
castigar el índice.

**Medición del cambio, sobre la bóveda ENTERA sin escribirle** (worktree de `Almagesto-Tesis` en
`9eba04e`, `scripts/` de `c09935d` contra los de 1.303.0; 285 notas, 10541 citas):

| | antes (`c09935d`) | después (1.303.0) |
|---|---|---|
| localizadores mirados | 6376 | 6376 |
| en la página que dicen | 3628 impresa + 105 índice + 4 declarados = **3737** | **3949** |
| **MAL** | **68** | **68** |
| no evaluables | 2571 | **2359** |
| fuera de alcance | 12109 | 12109 |

Los 212 que ganó `ok` salen **de `no_evaluable`**, no de `mal`: son el caso «coincide con el índice
y no hay numeración impresa derivable». La categoría `indice` desaparece de la pantalla.

**Quién MÁS lleva la regla (#409).** Toda categoría del lint o de `contrast` que convierta **una
convención de escritura** en deuda sin un consumidor que la necesite. La familia: *un gate que exige
una FORMA tiene que nombrar a quién le sirve esa forma, y si no hay nadie, chequea el HECHO y no la
forma.*

**Portadores.** Con el símbolo del issue —`carriers --propose lib_quotes.quote_page_verdict
--patron 'pag_indice|pag_declarado|PAGE_INDEX_DECLARED|REGLA_LOCALIZADOR'`— salen **0 llamadores**:
los consumidores invocan `cfg.quote_page_verdict` (re-export, AUD-306) y `carriers` no cruza el
re-export. **Hallazgo aparte sobre `carriers.py`**, no de este issue: la regla se firma por el
símbolo re-exportado (`lib_config.quote_page_verdict`), que sí los ve — **2 `usa`** (`contrast`,
`repaginate`) + **2 `fuera-de-alcance`** (`extraction_prompt` y `make_notes` sólo *rinden*
`REGLA_LOCALIZADOR`) + el propio `lib_config`, en la entrada 500 de `tools/portadores.yaml`.

## #501 — la ventana del localizador corta a mitad del número (v1.303.1)

**Medido en Almagesto-Tesis (`bac5653`, v1.303.0):** 31 de 13 760 citas `«…»` con el localizador
partido por la ventana de 80 caracteres fijos; 2 de los 62 `MAL` de `contrast --validar` eran
sólo eso (`p. 2021` leído `p. 2`, `p. 11` leído `p. 1`); 3 localizadores corruptos (`p.
20210210210213`, `p. 14111`, `p. 11110`) de un script de scratch que copiaba el mismo corte que el
escritor de `repaginate`. Reproducido con el código del template: tres pasadas de
`_replace_locator` sobre `p. 13` en el borde dan `p. 20210210213`.

**Fix:** `lib_quotes.locator_matches` —la ventana acota dónde ARRANCA el token, que se lee entero
hasta el `«` siguiente— y la usan los cuatro portadores (`page_locators_after`, `_loc_token`,
`_replace_locator`, `restamp_view_locators`). Entrada 501 de `tools/portadores.yaml`.

## #504 — el localizador es el de AL LADO, no el de la afirmación vecina (v1.306.0)

**Medido en Almagesto-Tesis (`9b3be08`, v1.305.0), `contrast --validar` antes → después, con
el código del template sobre un worktree de la instancia:** MAL **65 → 14** · en la página que
dicen 3968 → 3893 · localizadores mirados 6393 → 6244 · no evaluables 2360 → 2337 · rc 0.

- **Salen 60.** Muestra de 14 (10 ubicables): los 10 eran el número de la afirmación vecina; en 6
  la regla ahora lee el correcto —el que introduce la cita (`p. 293 («…»)`, `conclusiones (p. 21):
  «…»`) o el de su celda— y en 4 queda sin localizador (no evaluable, nunca MAL).
- **Entran 9.** 7 son localizadores que la regla vieja no leía porque van ANTES de la cita («en la
  p. 1 («…»)» con la cita en la p. 3): candidatos a errores reales de la bóveda. 2 son entradas del
  `log.md` que registran una corrección («p. 12 → **p. 11**»): toma el primero.
- **Los 10 realmente mal que la instancia corrigió hoy, re-introducidos (`bac5653^`):** siguen MAL
  los 6 que el gate puede juzgar; los 3 de `688A.112V` no tienen cita al lado (fuera de alcance,
  igual que antes) y el de `1998Cardoso` (`p. 20210210210213`) lo lee `PAGE_LOC_RE` como `p. 2021`
  —límite previo del regex, no de esta regla—.
- **Iteración medida.** La primera versión estricta subió los MAL a 84: el énfasis markdown alrededor
  de la cita (`*«…»*`, 234 casos — la ceguera de la regla de método nº 4), los rótulos de
  localizador (`§2.2,`, «en el margen de la p.»), la fila de tabla (el localizador en otra celda es
  de su cita) y quedarse con el primer número de «p. 27 PDF (tesis p. 3)». Y «(Ec. 14, p. 18), «…»»
  no introduce la cita: el número cierra la ecuación.

**Fix:** `lib_quotes.adjacent_locators` —la adyacencia en los dos sentidos—, usada por
`page_locators_after` (gate) y por los dos escritores. Entrada 504 de `tools/portadores.yaml`.

## AUD-474 / AUD-402 — el localizador que introduce la cita siguiente, y el número tras la coma (v1.309.0)

**Medido en Almagesto-Tesis (`30b4b75`, v1.306.0), `contrast --validar` antes → después, con
`lib_quotes`/`contrast` del template sobre un worktree de la instancia:** MAL **8 → 5** · en la
página que dicen 3899 → 3900 · localizadores mirados 6244 → 6242 · fuera de alcance 12389 → 12375 ·
no evaluables 2337 → 2337 · rc 0.

- **AUD-474 (cierre de #504). Salen 3, entran 0.** Son los tres casos que el validador midió y
  verificó correctos en la nota: `2009A&A...497..563N` L161 («Abstract: «…»; conclusiones (p. 21):
  «…»») y `2018A&A...609A..12Z` L171 («…»; §4.5 (p. 11), sobre…, dice «…») quedan sin localizador
  (no evaluables: el correcto va antes, con prosa en el medio); `2018MNRAS.476.4584K` L131 («p. 4:
  «…»; … p. 8: «…»») pasa a leer `p. 4` y sale en la página que dice.
- **Iteración medida.** La primera versión metió 1 MAL nuevo (`1999NeCom..11..803A` L146): en una
  FILA, el `:` que presenta la cita siguiente estaba en otra celda y le quitaba a ésta el `p. 15` de
  la suya. Un borde de celda entre el número y la cita siguiente la deja afuera de la firma.
- **AUD-402. 15 localizadores cambian, revisados uno por uno:** 10 años de referencia bibliográfica
  (`pp. 582-585, 1996`), `p. 12, 150 corridas`, `p. 5, 8 parámetros`, la figura `p. 7, 5a`, la coma
  decimal `p. 9, 0,45 km/s` (antes, páginas 0 y 45) y tres localizadores CORRUPTOS del `log.md`
  (`p. 20210210210213`, `p. 14111`) que se leían `p. 2021`/`p. 1411`. La primera versión perdía
  además 6 páginas reales (`pp. 2056, 2061`, `p. 139, 144 PDF`, `p. 16, 18 (Figs.…)`, `pp. 8-9, 12
  ni…`): el borde suma paréntesis, `PDF` y conjunciones, y un `20xx` tras una página de cuatro
  cifras sigue siendo página.
- ⚠ **Límite declarado:** tras una primera página de cuatro cifras un año no se distingue de una
  página (`pp. 1045-1056, 2003` sigue leyendo 2003): de los 5 así en la instancia, 4 son años en
  referencias bibliográficas y 1 una página real (`pp. 2056, 2061`).

**Fix:** `lib_quotes.adjacent_locators` (`_introduce_la_siguiente`) y `PAGE_LOC_RE`
(`_page_loc_re`, `_PAGE_BORDER`).

## #506 — `## Vista — ica` devolvía la sección de `ica-ruido` (v1.314.0)

**Medido en Almagesto-Tesis (`b2634c4`, v1.313.0), `scripts/` del template sobre un worktree de la
instancia**, comparando `section_start` viejo ↔ nuevo sobre las 298 notas de `vault/wiki/`: cada
encabezado presente en la nota + `## Vista — <s>` para los 7 sujetos declarados + los sujetos y
énfasis de `vistas[]` (3531 búsquedas).

- **Cambian 24, las 24 del mismo tipo:** `## Vista — ica` en una nota que sólo tiene la vista de
  `ica-ruido` → antes la sección de `ica-ruido`, ahora `-1`. Ninguna otra búsqueda cambia (ningún
  encabezado fijo de la bóveda va seguido de `-`/`_`).
- **Pares de prefijo entre los sujetos declarados:** `ica`/`ica-ruido` e `ica`/`icasso`. El segundo
  ya lo separaba la regla de #176 (`s` es alfanumérico); el primero es el del issue. La red del
  test, corrida sobre los sujetos de la instancia: 0 pares fallan.
- **`vistas[] ↔ cuerpo`: 0 → 0.** El lint no pasa por `section_start`: `lint.vistas_en_cuerpo`
  extrae el sujeto completo por regex y ya distinguía `ica` de `ica-ruido`. Hoy ninguna nota declara
  `ica` sin su sección (la de `2014ISPM...31...18A` ya se arregló insertando el stub). ⚠ El issue
  dice que el lint dio esa nota por coherente; con el lector del lint no se reproduce — declarado,
  no re-medible (el estado de la nota cambió).
- **Lint entero antes ↔ después: idéntico** (salvo la fecha), rc 0 los dos.
- **Consecuencia para las 24:** con el corte viejo, cosechar `ica` en cualquiera de ellas rehusaba
  («ya tiene prosa redactada») y `--force` pisaba la vista de `ica-ruido`; ahora la sección se agrega.

**Fix:** `lib_config.section_start` (`_SLUG_CONT`: `-`/`_` pegados continúan el nombre) y
`harvest_views._lens_span` (era un `find` pelado; la misma trampa con `### Lente — <énfasis>`).
Portadores: entrada 506 de `tools/portadores.yaml`.

## #507 — un `--dry-run` no escribe en ningún modo del script que lo declara (v1.315.0)

**Defecto (medido por el validador en Almagesto-Tesis, v1.313.0):** `harvest_views.py <slug> --theme
--paper <bib> --dry-run` sobre tres extracciones nuevas dejó **5 archivos, +177/−4** (tres notas y
dos registros): el flag sólo llegaba a `--restamp-salvedades` y la cosecha normal lo ignoraba.

**Portadores** (todo `add_argument("--dry-run"`, 7 scripts), modo por modo:

| script | modos | decisión |
|---|---|---|
| `harvest_views` | cosecha · `--restamp-salvedades` · `--propose-pdf-leido` | **respeta** (la cosecha corre los mismos escritores sobre una copia de la nota; no trae el `.txt` ni estampa la cadena) |
| `make_notes` | `--fill-abstracts` · el resto (slug, `--rename-paper`, `--web`, los `--restamp-*`/`--migrate-*`) | respeta · **rehúsa** (ya rehusaba; pero `--restamp-index --fill-abstracts --dry-run` corría el re-estampado: con `--dry-run` ahora se despacha sólo `fill_abstracts`) |
| `repaginate` | `--list` · `--apply` · `--out` | no escribe · respeta · **rehúsa** (escribía el paquete ignorando el flag) |
| `write_verif_sidecar` | `--from` · `--reanclar` · `--restamp-section` · `--resolver` · `--migrate-condition-prefix` | respeta (todos escriben por `emit`) |
| `replace_pdf` | reemplazo · `--backfill` | respeta |
| `check_sources` | cruce · `--firmar` | respeta · no escribe |
| `query_ads` | `--dry-run` es un modo propio, despachado antes que todo modo que escribe | respeta |

**Medición sobre Almagesto-Tesis entera** (`b2634c4`, worktree con `scripts/` de v1.315.0):

- **Ida.** `harvest_views --dry-run` sobre los 7 slugs con extracciones (2 estrellas, 5 temas:
  287 JSON; todos rechazados por `upsert_view` porque ya tienen su vista fechada, comportamiento
  previo); `--paper <bib> --force --dry-run` sobre `2026A&A...705A.226B` (ica), `2026RASTI...5ag038F`
  (ica) y `2012ApJS..200...15A` (gj_581, con `.txt` bajo otro slug): anuncia `+16/-8`, `+16/-8` y
  `+5/-2` líneas y «1 .txt traídos al slug». Más `make_notes` (26 flags, el slug y `--rename-paper` con
  `--dry-run` → rc 2; `--restamp-index --fill-abstracts --dry-run` → rc 0), `repaginate --list` y
  `--out` (rc 2, sin directorio), `write_verif_sidecar --restamp-section --todo` (13 notas),
  `--reanclar` y `--migrate-condition-prefix`, `check_sources ica` (36 fuentes, red real),
  `harvest_views --restamp-salvedades` y `--propose-pdf-leido`: **`git status --porcelain -- vault`
  vacío.**
- **Vuelta.** Sin `--dry-run`, los dos `--paper --force`: `git diff --numstat` da exactamente
  `5/2` y `16/8` en las notas, el `.txt` traído (untracked) y `+7` en cada registro (la cadena,
  que el dry-run no estampa).

## #508 — `carriers --check` resuelve el re-export: una regla, cualquiera de sus nombres (v1.316.0)

**Medido sobre el template (`ea085a1`):**

- #500 re-firmada por el definidor (`lib_quotes.quote_page_verdict`): `--check` **antes: 2 hallazgos
  falsos** (`contrast.py`, `repaginate.py`: «declarado `usa` y NO llama» — los dos llaman
  `cfg.quote_page_verdict`) · **después: 0**. Queda firmada así; la firma por la fachada era el parche.
- 80 re-exports top-level en `scripts/`+`tools/`; 8 reglas firmadas por el nombre de fachada (#454,
  #492, #494, #495, #496, #500, #501, #504). Con la resolución, `--check` sobre las 80 reglas da **0
  hallazgos: ningún portador nuevo** que antes fuera invisible (las 7 firmadas por la fachada se
  dejan: los dos nombres son equivalentes).
- Si es función o constante se decide sobre el **definidor** (sobre la fachada todo re-export
  contestaba «callable»): ninguna regla vigente cambia de veredicto.
- `--propose` por el definidor lista como firmados los `fuera-de-alcance` declarados bajo el nombre
  de la fachada (antes salían como «nadie declaró»).
- Costo: `_parse` cacheado por fuente; `--check` **71 s → 17 s** (antes cada consulta re-parseaba
  `lib_config`).
- Punto 2 del handoff: `triage.py` **no es portador** de #431 (no llama `prose_changed_since` ni
  matchea el patrón; `--sintesis` declara la fecha, no la compara). Firmado `fuera-de-alcance`.

## #509 — `_extraction_of` elige la extracción por el SUJETO de la vista (v1.317.0)

**Medido sobre un worktree desechable de la instancia (`b4646f2`, después de la reversión a mano del
validador), `make_notes.py --restamp-lente`:**

- Las 298 extracciones de la instancia declaran `vista.sujeto` (el cosechador rechaza las que no),
  así que filtrar por sujeto no deja sin lectura a ninguna vista que tuviera la suya.
- **Código viejo:** `27 files changed, +259/−101` — la contaminación se regenera.
- **Código nuevo:** 3 notas cambian, las tres en la vista `ica-ruido` (`2023A&A...675A.187O`,
  `2025A&A...696A.152O`, `2026A&A...705A.234O`): su `lente` todavía era la de la extracción de
  `ica` (5 ejes) y pasa a las claves de la de `ica-ruido` (8). **Residuo de la contaminación que la
  reversión a mano no alcanzó**; sin viñetas nuevas.
- Vistas «sin extracción en disco»: 54 → 66. Las 12 de más son vistas que antes recibían la
  extracción de otro sujeto; ahora se reportan y no se tocan.

## #510 — una ronda sin condición sobre una cadena pendiente quita el eslabón (v1.318.0)

**Reportado por el validador sobre la instancia (v1.317.0):** 6 celdas `… ⟂ — |` en 4 hermanos
(`ica` ×3, `gj_581`, `harps-drs`, `hd_40307`), todas de tres rondas acotadas seguidas: la segunda
encadenó una condición nueva y la tercera no declaró ninguna. Eran las 6 de la categoría #221
(«Condición sin clasificar»). Reparadas a mano en la instancia.

**Fix en la función compartida** (`lib_blocks.replace_current_condition`), no en `chained_condition`:
es la que escribe el eslabón, y así la hereda cualquier llamador. Sin cadena no cambia nada (`—` se lee
como «sin condición», igual que una fila nueva). Los dos tests nuevos fallan sobre el código viejo.

## #511 — el sello de arXiv lleva fecha; la cita de la bibliografía no (v1.319.0)

**Medido leyendo los `.txt` de la instancia (sólo lectura), `arxiv_stamp`/`arxiv_stamp_id` viejo vs
nuevo:** 329 `.txt`, 161 con marca según el regex viejo, **1 cambia**: `gj_667c/2014IAUS..299..287G`
(`('v2', '1111.5019')` → `(None, None)`), el falso positivo del issue. Las otras 160 dan idéntico
(versión e id), incluidos los sellos `astro-ph/…` sin categoría y los que `pdftotext` parte en dos
líneas. La exigencia va en `ARXIV_STAMP_RE` como lookahead, así que los dos lectores la heredan.

## #512 — publisher-first: el preprint sólo con decisión declarada (v1.320.0)

**Medido sobre un worktree desechable de la instancia (v1.319.0 → scripts de v1.320.0, sólo lectura
de la instancia real):**

- **Lint, sin aceptaciones declaradas:** «La nota se apoya en el PREPRINT…» (#298) **122 → 122**,
  el mismo conjunto de stems (el issue citaba 150, medido antes de los reemplazos a mano).
  `preprint_aceptado`: 0. La función compartida `has_published_version` no movió ninguna nota: la
  instancia no tiene `astro.ph`, `PhDT` ni `MsT` con `pdf_source: eprint`.
- **Con una aceptación sembrada** (`2002MNRAS.334...53M` en `hd_40307`): 122 → **121** en la deuda y
  **1** en `preprint_aceptado`, nombrando la declaración que la cubre.
- **Fetchers, offline sobre los `build/<slug>/ads.json` de la instancia** (8 sujetos, 247 core, 198
  con `arxiv_id`): `fetch_arxiv` bajaba los 198; ahora baja **19** (arXiv-only) y retiene **179** para
  el editor. De esos 179, **178 ya tienen PDF en disco** (re-correr la cadena no toca nada: la
  idempotencia es por verdad de disco) y **1** (en `gj_581`) iría al carril publisher-first.
- **No medido contra la red:** el orden ADS_PDF → PUB_PDF usa el mismo cliente de siempre
  (`fetch_pdf.download_pdf`); el issue ya midió `link_gateway/…/PUB_PDF` (IOP 200, OUP 403). Los
  tests cubren el orden, el filtro de la cascada abierta y el residuo con dobles de red.

## #513 — `replace_pdf --slug` instala la PRIMERA copia declarando su procedencia (v1.321.0)

Hallado al cerrar #512: la salida «traé el PDF del editor» del residuo `publicado-no-conseguido` no
tenía comando (`replace_pdf` rehusaba sin copia previa) y dejar el archivo a mano en `raw/pdfs/`
dejaba `pdf_source: null` (#415). No hay medición sobre la instancia: el modo es nuevo y no hay
población previa; la prueba es el próximo residuo `publicado-no-conseguido`. Tests: la instalación
(copia, `.txt` acotado al bibcode, `pdf:`/`pdf_sha`/`pdf_source` en la nota, sin `pdf_reemplazo`),
las negativas (slug no declarado, preprint vendido como publicado, sin `--slug`) y que con copia
previa `--slug` no cambia nada.

## #514 — el chaining resta también los `--drop-core` del sujeto (v1.322.0)

**`load_triage` viejo vs nuevo, leyendo los registros de la instancia (worktree desechable, sólo
lectura):** `gj_581` 197 → 202 (los 5 `--drop-core`), `ica` 0 → 21, `ica-ruido` 0 → 10; los otros
cinco sin cambio. Candidatos pendientes hoy en los `ads.json`: 0 en todos (el caso del issue ya se
resolvió a mano), así que el efecto se ve en la próxima corrida de `query_ads`. En los temas el
número sube pero no cambia nada visible: sin compuerta de triage, `load_triage` no se consulta en el
chaining y el barrido es de estrellas.

## #515 — `quote_owner`: localizador antes del link, tope a la rama «antes», celda vs introductor (v1.323.0)

**Dueño viejo vs nuevo de las 200 citas en bloques de ≥2 fuentes** de la instancia (HEAD `91a714f`,
worktree desechable): cambian **3**, las tres que debían —`hd_40307` L870 `2019C` → `2016D` (camino
a), `hd_40307` L518 `2016D` → `None` (b, 311 car.), `ica-ruido` L716 «the exact recovery…» `2024K` →
`None` (c)—; las otras 197 conservan dueño, incluidas las 32 que resuelve la rama «antes» a ≤89
caracteres (tope: 160). Lint: `cita_no_verbatim` **43 → 41** (salen L518 y L716; L870 sigue, ahora
contra el `.txt` de `2016A&A...585A.134D`). `contrast --validar`: rc 0 → 0, no evaluables
191 → 189, el resto igual.

**Dicho y no cerrado:** la segunda cita de `ica-ruido` L716 («the latent source S…», de `2015Voss`)
sigue atribuida a la celda `2024K`: la cita anterior corta la rama «antes» (`_CORTE_ANTES`), así que
la prosa no le da dueño y gana la celda. La investigación había contado 4 mal atribuidas; con este
arreglo se corrigen 3.

## #517 — `refresh_issues` y `mutar --ratchet` rehúsan en una instancia (v1.325.0)

**Worktree desechable de la instancia (HEAD `0d88d79`, remotes `origin` + `upstream`), sólo lectura:**
`python tools/refresh_issues.py` → rc 2, «esto es una INSTANCIA», `tools/issues.json` sin tocar
(`git status` no lo lista); `python tools/mutar.py --todo --ratchet` → rc 2 antes de mutar,
`mutacion-ratchet.yaml` con el mismo sha1. En el template (sólo `origin`) las dos siguen corriendo:
la suite del ratchet pasa. La señal es la de #390 (`lint.git_remotes`, ahora una sola lectura de
remotes para los dos). `trace_invariants.py` también escribe framework (`docs/trazabilidad.md`) y
queda fuera de alcance, firmado: en una instancia regenera el archivo mergeado, sin diff.

## #518 — el residuo de `fetch_pdf` dice qué copia es la del editor, sin repetir URL (v1.326.0)

**Caso (instancia, 2026-09-23):** los 2 `bloqueado` de la bóveda (`gj_581` `2009A&A...497..583Z`,
`ica` `2009JGRE..114.0B27E`) listaban la misma URL dos veces —OpenAlex y Unpaywall devuelven la
misma `publishedVersion`, y se intentaba bajar dos veces— y las dos eran la copia del editor sin
decirlo. Ahora `copias_libres: [{url, src}]` deduplicada por URL (la segunda aparición completa el
`src` si la primera no lo traía) y el cierre, con `src: publisher`, imprime el `replace_pdf …
--slug <slug> --source publisher` de #513; el cierre de #512 también. Lectores de `copias_libres`
fuera de `fetch_pdf`: 0 en código (`carriers.py --propose`), 1 en el skill (`rescate-pdfs.md`,
actualizado). `build/missing_pdf.json` es regenerable: sin lector tolerante.

**Medido contra la red real** (`fetch_free_copy` sobre los dos DOI, sin escribir en la instancia):
`2009A&A...497..583Z` → 1 copia (`aanda.org`, `src: publisher`), antes 2; `2009JGRE..114.0B27E` →
Wiley `publisher` + HAL (`src` desconocido), antes Wiley ×2. Las dos imprimen el comando de #513, con
el bibcode entre comillas (`&` en A&A).

## #516 — `cita_revisada`: la cita confirmada en la página se firma (v1.327.0)

**Instancia (HEAD `0d88d79`, worktree desechable, `scripts/` de v1.327.0):** sin firmas, `#220` 41 y
`#333` 9 (los 43 → 41 son #515). El reporte ofrece la entrada lista para pegar en **47 de 48**
hallazgos que pasan por `quote_verdict` (38 + 9); la que falta es la atribución ambigua (`harps-drs`
L816, dos fuentes, #316), que no se firma. Las otras 2 de `#220` son citas de `disputes[]` del
frontmatter (`check_note_disputes`), que no pasan por `quote_verdict` y quedan fuera del alcance.
**Firmando las 47 tal como las imprime el reporte** (página y motivo de relleno, sólo para medir
el mecanismo): `#220` 41 → 3, `#333` 9 → 0, `cita_revisada` 47, huérfanas 0; `contrast
--validar` rc 0, `discrepan` 576 → 567 y no evaluables 193 → 153, «resueltas» 13 → 60. **Ida y
vuelta:** cambiar dos bytes del PDF de `2021A&A...653A..43C` devuelve sus 3 citas y nombra las 3
firmas («el PDF cambió», con los dos sha); editar una cita firmada la devuelve a `#220` y su firma
queda huérfana. Primera pasada: 3 huérfanas falsas, la misma cita dos veces en una nota (dos
hallazgos, dos entradas iguales) — la firma usada se compara por contenido, no por identidad.

**Dicho y no cerrado:** `contrast` lista 576 `discrepan` y el lint 9 en `#333` sobre el mismo corpus;
la firma calla en los dos, pero la diferencia de poblaciones entre los dos portadores no es de este
issue.

## #513 (reabierto) — la primera copia saca la marca `pending_source` (v1.328.0)

**Copia de la instancia (sin `.git`, sólo lectura sobre la real):** «Fuentes pendientes» 5 → **4**
tras `make_notes.py --restamp-pdf-links`: sale `2009A&A...497..583Z` (PDF instalado por
`replace_pdf --slug`); antes del comando el lint ya la nombraba con «el PDF YA está en disco». Diff
de `vault/wiki/`: **1** archivo, sólo las líneas `pending_source`/`pending_motivo`. Las otras 4 siguen
sin PDF. `2009JGRE..114.0B27E` no tenía la marca.

## #519 — «vista SÓLO del abstract» por sujeto (v1.329.0)

**Copia de la instancia (sin `.git`, sólo lectura sobre la real):** la categoría 10 → **9**; sale
`2026RAA....26g5019B` (HD 40307: base `abstract` + relectura `pdf` con `enfasis`). Diff del reporte:
sólo esa categoría.

## #520 — `solo_abstract` para resúmenes de congreso (v1.330.0)

**Copia de la instancia, con `solo_abstract` declarado en las 2 notas de `ica`:** unverifiable 9 → 5,
vista_solo_abstract 9 → 7, vista_sin_fuente_en_disco 10 → 8, cita_opaca 13 → 12 (la cita de L480
sale `en_su_txt` contra el `## Abstract`), `solo_abstract_ok` 0 → 2. Diff del reporte: sólo esas.

## #521 — la reanudación del empalme se busca en las otras columnas (v1.331.0)

**Copia de la instancia:** `contrast --validar` rc 1 → 0; «`.txt` en contra» 535 → 460. Sin
la guarda de sonda completa en las otras lecturas salían 79: las 4 de más eran colas cortas
(«uncertainty.», «9 solar radii», «shorter than ≈10 years», «present in our data») que aparecen en
cualquier lado del documento, y siguen acusando. Lint: 4 `cita_revisada` quedan huérfanas (eran
empalmes firmados).

## #522 — la ronda que limpia un veredicto malo anota `→corregida` (v1.332.0)

**Copia de la instancia (v1.331.0 → 1.332.0):** 47 filas `revertidas` en 9 notas de 2064 filas / 18
hermanos (20 `contradice→corregida→soportada`, 8 `soportada→contradice→soportada`, 8
`no-soportada→corregida→soportada`, 5 `contradice→soportada`, 6 otras). Lint: `verif_estructura`
0 → 9, nada más. `--migrate-verdict-chain --todo`: 47 celdas, segunda corrida 0; contradicen 4 → 40
y no-soportadas 4 → 15 en la suma de cabeceras, todas resueltas. Efecto colateral: una fila
(`deteccion-estadistica` #38) re-trunca su extracto al re-emitir (`render_verif_table`, preexistente).

## #524 — el probe que recorta un corpus declarado queda en el registro (v1.334.0)

**Copia de la instancia (sin `.git`, sólo lectura sobre la real):** categoría nueva
`corpus_sin_probe` **3** (`rv-doppler`, `deteccion-estadistica`, `indicadores-actividad`: los tres
`source: ads` + `query: null` + `extra_core`, ninguno con `probes:`); declarada 0. Diff del reporte:
sólo esas dos cabeceras. Con `corpus_sin_probe` declarado en `rv-doppler`: 3 → 2, declarada 0 → 1.
`--registrar` no se midió contra ADS (la escritura la cubre el test con doble de `query_ads`).

## #525 — notación cruda copiada de la extracción (v1.335.0)

**Copia de la instancia:** detector (superíndice, subíndice con llaves, comando LaTeX; fuera de
`$…$`, «…», código y `[[…]]`) sobre 11 576 filas de tabla: **288** hits, 283 en `## Vista` y **5** en
`## Inventario por eje`. Leídos a mano: las 5 del inventario y 33 de la vista, todos verdaderos. Una
primera versión con `_DOLLAR_MATH_RE` dio 10 en el inventario, con 5 falsos (`H$\alpha$`, que Obsidian
renderiza); se cambió a emparejar cada `$` con el siguiente. El lint publica sólo el inventario (la
vista es copia de la extracción inmutable). Diff del reporte: sólo la categoría nueva, 0 → 5.
`sigma`, `<=` y `A_b` sueltos no entran al detector (también son prosa); las tildes, tampoco.

## #523 — síntesis sin declarar (v1.333.0)

**Copia de la instancia (sin `.git`, sólo lectura sobre la real):** categoría nueva `sintesis_no_declarada`
0 → **3** sobre 10 registros (`rv-doppler` 31, `indicadores-actividad` 33, `harps-drs` 26
sintetizados — los del issue). Diff del reporte: sólo esa categoría. Ida y vuelta: `triage.py
rv-doppler --sintesis --n-papers 31` → 2.

## #526 — `_refutado`: lo que una verificación refutó en la extracción (v1.336.0)

**Copia de la instancia (sin `.git`, sólo lectura sobre la real):** `--refutar-extraccion` sobre
`2015MNRAS.446.1478B` («grilla aleatoria», fila `0c20c8bbc1` de `deteccion-estadistica.verif.md`)
marcó 1 extracción en 2 campos; la segunda corrida, 0 (JSON idéntico, md5 igual). `contrast
deteccion-estadistica --grep aleatori --filas`: 4 → **3** filas pegables, 1 rehusada con su
refutación; `--cita` igual. `harvest_views --force --dry-run` del paper: 1 cosechada (+2/-2) → 0,
rehusada. Lint y `contrast --validar`: salida idéntica antes y después.

**Devuelto por el validador (v1.338.0):** en la instancia dio «1 cosechadas, +3/-1». El chequeo de
`_refutado` corría DESPUÉS de `upsert_view`: la sección se rehusaba y `vistas[]` se re-fechaba igual
(#395). El «→ 0» de arriba se midió en una copia cuya vista ya tenía fecha del día, así que el
re-fechado no dejaba diff: el medidor no veía el eje. Corregido (el chequeo decide antes de declarar
la vista), sobre un worktree de la instancia: 1 cosechada (+3/-1) → **0 cosechadas, 1 sin cambios**.
Sin `--force` sobre el slug: 13 rechazadas → 12 + el aviso de `_refutado`, sin otra diferencia.

## #527 — `apply_fixes` re-emite los bloques que se pidieron (v1.337.0)

**Copia de la instancia, `deteccion-estadistica.md` (212 pares, 210 bloques):** caso 1 (`\n\n` en un
`str`) antes aplicaba mudo 212 → 212 / 210 → 210 (fundido), ahora rehúsa; como lista, 210 → 211.
Caso 2 (corte antes de `- CS^2`) antes 210 → 211 bloques con **1** párrafo sin cita y `$` suelto,
ahora 210 → 210 y 0. Caso 4 (sacar la cláusula citada) antes rehusado como «fusión», ahora pasa con
`retira` declarado (212 → 211) y sigue rehusado sin declarar. Ida y vuelta (aplicar la identidad
sobre la salida): 0 cambios. Falsos positivos: el fix identidad sobre los 1799 bloques de
`concepts/` + `stars/` da 1789 aplican / 10 no localizables, **igual** antes y después. Caso 5 (`reverify_subset` y el cambio dentro de `$…$`) no se tocó.

## #528 — el ancla de `warn_revisada` es el bloque de `split_blocks` (v1.339.0)

**Worktree de Almagesto-Tesis (`5b3f637` + v1.338.1):** en `hd_40307`, los dos hits de
`bloque_con_varios_hechos` en `## Huecos` (L923, L946) tenían la misma ancla (`d7df7c126e`); ahora,
`84d4e97f55` y `919dda86ca`. `make_notes.py --migrate-warn-anchor` re-firma **9** anclas en 9 notas y
**declara 1** (`ica-ruido`, `8237e326e5`, que cubría hits en 3 bloques). La segunda corrida re-firma 0.
Lint, antes → después de migrar: fuga (1) y costura (4) iguales; «bloque con más de un hecho» 10 → 13,
revisadas 105 → 102 y huérfanas 10 → 11. Son exactamente los 3 hits y la firma declarada; ninguna otra
categoría cambia. Sin migrar, el cambio de ancla solo deja 20 huérfanas y 93 revisadas.

## #529 — la primera ingesta frena con la lista de lo que se va a bajar (v1.340.0)

**Worktree de Almagesto-Tesis (`f1704cf`):** `first_ingest` da `False` en los **10** sujetos existentes
(3 estrellas, 7 temas): un refresh no frena de más. Tema nuevo de prueba (`query: abs:"chromatic
index" abs:"radial velocity"`) contra ADS real: `ingest_theme.py` corre `query_ads`, frena con rc 1
antes de `fetch_arxiv` y lista los 9 core (9 publicados, 0 sólo eprint, 1 «ya en disco»). PDFs en
la bóveda: 365 → 365. Portador que el issue no nombraba: la mitad ADS de un tema **mixto**
(`ingest_offads` con `query:` o `extra_core:`) corría la sub-cadena **sin ninguna guardia**. Ahora
pasa por la misma.

## #530 — al usuario se le pide el residuo, no el core (v1.340.1)

El mensaje de #529 invertía el orden: pedía los PDFs del editor **antes** de dejar que la cadena
publisher-first (#512) los intentara. En la instancia (primera ingesta de `gj_674` + `hd_41248`) se
le pidieron **13** PDFs al usuario; con `--yes` la cadena bajó 2 sola, y el pedido correcto era de
**11**, con links. Ahora el orden es: recortar → `--yes` → rescate → residuo de `missing_pdf.json` →
`--acepta-preprint`. El residuo impreso lleva además cada copia libre con su URL.

## #531 — la carátula de HAL se rehúsa al instalar y se detecta en el `.txt` (v1.341.0)

**Worktree de Almagesto-Tesis (`fc09fb4`):** con una carátula tipo HAL antepuesta a
`2014A&A...566A..35S` (14 → 15 páginas), `replace_pdf.py … --source publisher` rehúsa e imprime
`mutool merge -o <salida.pdf> <pdf> 2-15`; el PDF instalado, sin carátula, no dispara. Con
`page_count` de ADS en el `ads.json` (re-query de `hd_41248` y `gj_674`): 17 de 18 `publisher`
coinciden. Sólo avisa `2010EAS....42..131F`, 6 contra 5, con la página de copyright **al final**:
es lo que midió el issue. Los 3 `eprint` no se cruzan. **La red del lint encontró 3 PDFs reales con la
carátula de HAL**, que entraron antes y que nadie había visto: `1994SigPr..36..287C` (`web`),
`2009Icar..201..504M` (`eprint`) y `2025A&A...701A..17C` (`publisher`), los tres en `ica`.

## #532 — instalar un PDF lo saca del residuo (v1.341.1)

**Worktree de Almagesto-Tesis, con el `build/hd_41248/missing_pdf.json` real (6 entradas):** se quitó
`2014A&A...566A..35S` del disco y se reinstaló con `replace_pdf.py … --slug hd_41248`. El residuo
pasa a 5 entradas, sin ésa, y la salida lo dice. Antes quedaba listado hasta re-correr `fetch_pdf`:
en la instancia real, el residuo de `hd_41248` todavía lista PDFs instalados hoy.

## #533 — el localizador se re-pagina entero, numeración por numeración (v1.342.0)

**Worktree de Almagesto-Tesis antes de `5be796f`:** se reinstalaron los 3 PDFs de `ica` sin la
carátula de HAL. Da las mismas **69** ítems del issue (43 + 11 + 15), de los cuales **59** tienen
más de una numeración o ubicación. Se aplicaron las respuestas que dieron los lectores (hoja del PDF
− 1, impresa sin cambio), una por numeración. Contra la corrección a mano de `5be796f`: Charpentier
**0** campos distintos; Comon **2**; Icarus **5**. De esos 7, **1** es la corrección de contenido
que se aplicó aparte («upon request» p. 312 → 304). Los otros **6** son localizadores **no
adyacentes a ninguna cita** (`«…» (§3.2, p. 14 …)`, `App. A (p. 33 …): …`): `items()` no los
enumera, así que ninguna relectura los toca. Es un hueco anterior a #533, que queda para un issue
propio. El caso «colapsado» de #494 (una página para un `linea` que nombraba varias; 765 de 5627
en la medición original) **deja de aceptarse**: la otra página quedaba nombrando el documento
reemplazado.

## #534 — la relectura enumera también los localizadores sueltos (v1.343.0)

**El mismo armado que en #533** (worktree antes de `5be796f`, los 3 PDFs de `ica` sin carátula,
respuestas por numeración con hoja del PDF − 1): los ítems pasan de **69 a 138**. Los 69 nuevos son
localizadores sueltos, en su mayoría páginas impresas que se confirman sin cambio. Contra la corrección
a mano: Charpentier **0** e Icarus **0** campos distintos (antes 5). En Comon quedan **2**, ambos
esperables: la corrección de contenido aplicada aparte y un localizador **dentro** de una cita
(`«p. 304 (PDF p. 19)»`), que por diseño no se reescribe porque es texto verbatim. De paso, el apply
conservaba mal el prefijo: `pp. 12-13` salía `p. 12-13`. Ahora queda `pp.` si lo nuevo sigue siendo
un rango.

## #533 devuelto — rangos, tokens con varias páginas y huecos en prosa (v1.344.0)

El validador encontró dos defectos con lectores reales. (1) `_check_item` pasaba
`(pagina, pagina)` a `quote_page_verdict`, y con un rango eso da un conjunto vacío: 4 respuestas de
Comon que el PDF confirma quedaron rehusadas. (2) `p. 299, p. 304` es UN token de `PAGE_LOC_RE` con
dos páginas: contado como una numeración, el lector no podía devolverlas, lo declaró `null`, y el
apply escribió ~400 caracteres de motivo dentro de la prosa. Ahora la unidad es la **etiqueta**
(`label_spans`), los rangos se leen con `page_locators` (la misma lectura que el gate) y el hueco en
prosa va a la marca. Re-medido sobre el caso real (138 ítems): el mismo resultado que en #534, con
2 diferencias esperables en Comon. El chequeo de rangos contra texto real no se pudo decidir ahí: el
`.txt` de Comon es OCR y no deriva la numeración impresa, así que da no evaluable. Lo cubre el test
(rojo con el código viejo, verde con el nuevo, y el control fuera del rango rehúsa).

## #535 — la deuda de sueltos de un cierre anterior a #534 (v1.345.0)

**Worktree de Almagesto-Tesis (`3a05aed`):** con v1.344.0, `repaginate --list` da **0**. Con v1.345.0
da **78 extracciones · 2123 localizadores** a releer, y el lint lista las mismas 78 en la categoría
de deuda de paginación. Los 2123 son exactamente los sueltos que midió el issue; el issue contaba 79
extracciones, y probablemente la que falta se cerró con v1.344.0 al validar #533. La ronda
(`repaginate <bib> --out …`) emite **sólo los sueltos**: por ejemplo, 61 ítems en
`rv-doppler/2023AnRSA..10..623H`. Al cerrarla, el `_repaginado` viejo se conserva, gana `sueltos: {…}`
y `alcance: sueltos`. Todo cierre nuevo ya nace con `alcance`. La estimación del issue (~1600
corridos) es una **estimación**, no una medición: sólo la relectura lo dice.

## #536 — los roll-ups de estrella cuentan los métodos del `--drop-core` (v1.346.0)

**Copia de `vault/wiki` + `vault/config` de Almagesto-Tesis (2026-09-26):** con v1.345.0,
`metodos_rows` de `hd_41248` da **117** filas, **16** de ellas de los 2 pares descartados con
`origen: sujeto` (`2022A&A...667A.104S`, `2023A&A...674A..10H`). Con v1.346.0 da **101**, 0 de pares
descartados; la ficha re-estampada pasa a `68 método(s) · 101 aplicación(es)` y no lista `3SD`. La
matriz baja de **2114 a 2098** celdas (método, estrella, paper) y la columna `hd_41248` de 11 a 9
papers con `methods`. Las otras 5 estrellas no cambian (0 pares descartados con `methods`).
`## Datos públicos` lleva la misma regla; en la instancia no cambia (0 filas de pares descartados).

## #537 — tabla y blockquote de un `nuevo` lista se escriben tal cual (v1.347.0)

Reproducción del issue sobre v1.345.0: un bullet y un fix `nuevo: [bullet, tabla de 2 filas,
blockquote de 2 líneas]`. `--write` dejaba la tabla en una línea y el blockquote sin su `>` interior.
Ninguna guarda saltaba: los pares suben. Con v1.347.0 la tabla y el blockquote quedan byte a byte,
`split` = 3 y no hay fallas. El test `test_537_…` da rojo con el código viejo y verde con el nuevo.
La red de #527 (bloques pedidos = bloques escritos) ahora cuenta un elemento `verbatim` por sus
propios bloques: una tabla cuenta uno por fila. Portadores (`carriers --propose apply_fixes.rewrap`):
ningún otro módulo re-envuelve bloques de una nota.

## #539 — la fila que exigía acción no se re-ancla por parecido (v1.348.0)

**Worktree de Almagesto-Tesis (`c7adf65`), ficha `toliman`.** El estado previo a la ronda 2 no
estaba en git: se reconstruyó deshaciendo `build/toliman/fixes{2,1}` con `apply_fixes` y
escribiendo el hermano desde `verif/r1`. Resultado: 78 de 79 pares juzgados, con 2 veredictos que
exigían acción y 3 `acota` sin resolver, como decía el issue. El bloque del hueco movido no se pudo
reconstruir. Con el cuerpo corregido, `verify_fanout --solo-nuevos` pasa de **2 pares en 2
fuentes** (v1.345.0) a **6 en 6**: 4 de esos pares tienen una fila parecida cuyo veredicto exigía
acción. Hay 2 huérfanas: una es la cita que la corrección retiró (`retira`). La `acota` nueva que
encontró la ronda ciega (2024A&A...687A.281Z) **no** la manda este criterio: su fila previa no
exigía acción. El issue deja ese caso afuera a propósito, porque la cobertura sigue decidiendo para
las filas `soportada` sin `acota` pendiente.

## Prompts sin arqueología y el juez con su propio archivo (v1.350.0)

Auditoría de prompts en la instancia Almagesto-Tesis (2026-09-26). El prompt del extractor viaja en
cada extracción (36 en una sola estrella) y llevaba cuatro relatos de incidente: la fecha de una
medición del `.txt`, los contornos de #281, un detector de otra capa con precisión 0/5 sobre 268
notas y un extractor que inventó una degradación. Se reescribieron como regla más porqué en
presente. Cada juez del fan-out de verify leía el `SKILL.md` entero (863 líneas, casi todo del
orquestador); en la ficha `toliman` fueron 32 + 13 + 2 jueces de ~90-110 k tokens cada uno. Las
reglas del juez pasaron a `reference/juez.md` y el `SKILL.md` bajó de 66 499 B a 57 225 B. Al fijar
el techo, los relatos «Medido…» en `.claude/skills/**/*.md` eran 45 (41 en los `SKILL.md`, como
contó el issue, más 4 en `reference/`); el párrafo de §3 bajó uno y el techo queda en 44.

## #566 — el extracto cortado dentro de `«…»` (v1.369.0)

Almagesto-Tesis (worktree de `HEAD`, 2026-10-03), todos los `*.verif.md`: **544 de 3004** celdas
`Afirmación` terminaban en `…` con más `«` que `»`, en 21 hermanos (`harps-drs` 103, `icasso` 98,
`ica-ruido` 76, `ica` 71, `rv-doppler` 57). Re-cortando cada celda con la función nueva (sin
escribir; la celda guardada es prefijo del original y el corte nuevo sólo retrocede, así que se
decide desde el prefijo): **0** quedan abiertas, 0 quedan vacías y **2** —extractos que abren con
`*«`— no tienen corte seguro y vuelven enteros. Portador `make_notes._titulo_corto`: 0 de 435 cortes
de título caen dentro de `$`/`«`, y 0 de 212 filas de roll-up estampadas con `…` tienen un span
abierto; queda `fuera-de-alcance` con ese motivo.

## #564 — la paginación de actas con guion (`p. V-61`) es un localizador (v1.370.0)

Worktree de Almagesto-Tesis (`00d4a4b7`) con `scripts/` de 1.370.0. Los localizadores `p. V-NN` /
`pp. V-NN–V-NN` de `vault/raw/extraccion/ica-ruido/1999scas....5...16H.json` pasan de **0 de 58**
leídos por `page_locators` a **58 de 58**. El lint completo sale **idéntico** (diff vacío): la
categoría «Evidencia sin localizador» ya estaba en 1 —no 7 como contó el issue— porque la instancia
lo había rodeado agregando «= p. N del PDF» en el hermano, y la fila restante es de
`2010ComonJutten`, ajena. La numeración impresa de esa fuente sigue **no derivable**
(`printed_pages` → `[None]*6`): el OCR imprime `v-57`…`v-59` en minúscula —que el freno de #496
lee como matemática— y `V-6 1` partido; sólo la p. 4 (`V-60`) queda como evidencia de borde. Eso no
es la gramática: es el `.txt`.

## Borrar un bloque desde `apply_fixes`: `nuevo: null` (v1.371.0, #568)

En un audit-note de Almagesto-Tesis (2026-10-01) se vaciaron los `## Inventario por eje` de tres
conceptos con un script ad-hoc: 30 filas citadas salieron fuera del conteo de pares, porque el
escritor no tenía forma de borrar una fila (`""` fallaba por conteo de bloques, `[]` se rehusaba
sobre una fila y sobre prosa borraba sin documentar y con blanco doble). Reproducido el vaciado con
`nuevo: null` sobre una copia en `5f1c2250`: `ica-constrained` 16 filas, pares 70 → 54;
`pca-alta-dimension` 7, 51 → 44; `pca-clasico` 7, 33 → 26. Cero fallas, sin blanco doble, y la
segunda corrida no resuelve ninguna fila (ya no están). `[]` pasa a rehusarse en las dos ramas.

## La tabla estampada se compara entera (#563, v1.372.0)

`check_papers_table_stale` comparaba conjuntos de stems y `check_index_stale` conjuntos de links:
un paper que cambia de `Estado` sin entrar ni salir del universo quedaba con la tabla y el
«N · M sintetizados» mintiendo y el lint en 0. Ahora se compara la sección entera contra el
re-render del estampador. Lint sobre Almagesto-Tesis (worktree desechable, `scripts/` del template):
en HEAD (`00d4a4b7`) la categoría queda igual, 1 hallazgo (`ica`), y el resto del reporte no cambia
(diff de encabezados vacío). Sobre `5f1c2250` pasa de 1 a 2: aparece `pca-clasico`, encabezado
`3 · 2` → `3 · 3` y la fila de `2014arXiv1404.1100S`, como midió el issue. El detector cubre además
las cuatro tablas de ficha que no tenían ninguno, y en las 7 fichas no agrega hallazgos.

## Un valor multilínea no corta el bloque de ejes (v1.373.0, #565)

Medido sobre Almagesto-Tesis en un worktree desechable (2026-10-03), parser viejo contra nuevo
sobre las 477 vistas con `**Ejes:**`: cambia una sola nota, `2023A&A...678A...2C` (vista
`pca-alta-dimension`), que pasa a contestar `detection`, `ml` y `simulation`. La frontera del bloque
también cambia sólo ahí. El lint (rc 0 antes y después) baja la categoría #254/#270 de 9 a 8, y el
resto del reporte queda igual. Simulando `_backfill_axes` con los ejes de la extracción
(sin escribir), no se agrega nada y el texto queda idéntico; antes se agregaban los tres ejes en
medio del bullet `method`. Otra nota, `1984ApJ...279..763N`, tiene un valor con párrafos
separados por blanco y sin sangría. No se puede leer entero sin confundirlo con el texto de después
del bloque, así que queda como límite declarado: hoy no cambia el conteo.

## #567 — el cosechador es idempotente sobre la misma lectura (v1.374.0)

Worktree desechable de Almagesto-Tesis (`00d4a4b7`), `harvest_views.py <slug> --theme --dry-run`
el 2026-10-03. RECHAZADAS antes → después: `ica-constrained` 11 → 0, `icasso` 32 → 0, `ica-ruido`
39 → 0, `pca-alta-dimension` 4 → 0 (son más que los 2/32/37/1 del issue porque la fecha de hoy ya
no coincide con ninguna cosecha). Población `txt` sobre toda la bóveda: 27 de 469 vistas con `txt`
apuntan a otro slug que el que resolvería una re-corrida, y en las 27 los dos `.txt` son iguales
byte a byte, así que no hace falta backfill. Lo que el rechazo tapaba sale en la corrida real: 8+5
notas con merges add-only de `methods` y cambios de cuerpo que el rechazo no dejaba llegar (no auditados uno por uno). Corridas sucesivas: `ica-ruido`
converge en la segunda (5 → 1 → 0); **`icasso` no converge** (8 → 9 → 9): `2004Himberg`, `2017Kairov`,
`2019AJ....158..161D` y `2021Zhao` tienen dos lecturas (`<bib>.json` y `<bib>__orden.json`) cuyas
ayudas de lectura (`stamp_reading_aids`) difieren, y cada una re-escribe la de la otra en cada
corrida. Lo deja así el archivo; no es txt/fecha/lente y queda fuera de este issue.

## `entity.py` sin round-trip de `safe_dump` (v1.375.0, #561)

Almagesto-Tesis `00d4a4b7`, worktree desechable. Antes (v1.368.1, medido en el issue):
`rename pca pca-clasico` llevó `themes.yaml` de 327 líneas de comentario a 0, diff 1571+/1677−.
Después: `rename pca-clasico pca-x` deja 334 → 334 comentarios y diff 1+/1− (la clave);
`rename gj_581 gj_581x` deja `stars.yaml` 95 → 95, diff 1+/1− (`slug:`). `delete icasso` borra
269 líneas, todas del bloque de la entrada (81 son comentarios indentados de esa entrada), ninguna
en columna 0, y nombra la cabecera de 4 líneas que queda (`themes.yaml:1142-1145`). Los otros
portadores (`_citas.yaml`, `_red.yaml`, `save_registro`) son sólo-máquina: 0 comentarios en los
registros de la instancia.

## `entity.py rename` coherente o rehúsa (v1.376.0, #562)

Almagesto-Tesis `00d4a4b7`, worktree desechable. Los 10 temas de la instancia tienen
`concept == slug`, así que `rename pca-clasico pca-x` ahora rehúsa (rc 1, `git status` vacío): el
caso del issue (6 wikilinks rotos, rc 0) no se puede producir. Al medir la estrella apareció el
mismo defecto por otro lado: `rename gj_581 gj_581x` (v1.375.0) salía con rc 0 y `lint --cierre
gj_581x` en 1, con 63 wikilinks `[[gj_581]]` rotos (la ficha se llama por el slug) y el `slug` del
JSON de ground-truth viejo («renombre a medias», bloqueante). Con el fix: `lint --cierre gj_581x`
rc 0, `slug: gj_581x` en el registro; quedan WARN/backlog (112 `pdf:` a la ruta vieja, cabecera de
estado, 2 notas con verificación stale por la reescritura de wikilinks) y los dos primeros los
cierran `make_notes.py gj_581x` y `--restamp-pdf-links` (medido: 0 y 0). La lista final nombra 408
líneas con el slug viejo (extracciones, rutas, `objective.yaml`). Ida y vuelta
(`gj_581x → gj_581`): `git status` vacío.

## El re-anclaje mira el bloque entero, no la ventana del extracto (v1.380.2, #573)

Reportado por la sesión de Almagesto-Tesis (`934f65f0`, sólo lectura). Repro: la fila `soportada`
de 2025A&A...696A.141H en `rv-doppler` (`2c278ecf~1`) contra el bloque de `2c278ecf`, que agregó
«1,51 y 0,92 m/s» al final: v1.380.1 da `carry_needs_reverify → False` (re-ancla); v1.380.2,
`True`. Ruido, sobre los 3504 pares con ancla vigente de la instancia (cuántos irían a re-verificar
si se editara su bloque): todos los tokens fuera de la ventana contra claim+evidencia+condición,
1054; sin localizadores ni enteros/objetos/autores, sólo decimales, **168 (4,8 %)** — valores que la
fila nunca citó. Segundo hallazgo de la misma sesión, descartado: 40 pares `soportada` con números
sin evidencia (de 1114), 0 errores francos y 1 lectura de figura imprecisa.

## Borrar el caption nombra las filas que heredan su cita (v1.380.1, #572)

Residuo declarado al cerrar #568. Reproducción mínima (caption `[[2000A]]` + 2 filas sin bibcode
propio + un párrafo): `nuevo: null` + `retira: [2000A]` sobre el caption daba pares 4 → 1 y el
rechazo genérico de #222/#527. Con el fix: rechazo **nombrado** («borra el ámbito de cita de 2
bloque(s) … desde L7»), archivo intacto; caption + filas en el mismo lote pasa (4 → 1). Sólo cambia
el mensaje de un rechazo que ya ocurría: nada nuevo se escribe ni se deja de escribir.

**Corrección del validador (Almagesto-Tesis, `ica.md`, Tabla 12.1: caption de 3 líneas, 6 filas
que heredan `[[2010ComonJutten]]`):** lo de arriba vale sólo cuando nada precede al caption. Con un
párrafo citado antes, v1.380.0 **aplicaba** el borrado (pares 271 → 270): las 6 filas pasaban a
heredar la cita de ese párrafo (p. 476) — **mala atribución silenciosa**, que la red de pares no ve
porque el conteo no baja. v1.380.1 la rehúsa («6 bloque(s) … desde L399», archivo byte a byte
igual); caption + filas en un lote aplica. Cosmético, sin issue: ese lote deja encabezado y
separador de la tabla sin filas (igual que vaciar un inventario en #568).

## Los snippets flow se pegan con cualquier valor (v1.380.0, #571)

`theme_decision_proposals` sobre todas las extracciones de Almagesto-Tesis (`6e424d2f`, sólo
lectura), re-parseando cada línea emitida: **127 propuestas, 23 no parseaban** con v1.379.2 (motivos
con `$…{…}$` o comas), **0** con `yaml_scalar(v, flow=True)`. El validador había visto 1 de 80 sobre
la cosecha de tau Ceti; el barrido completo da más porque cubre todos los slugs.

## `entity.py rename` renombra el caso normal (v1.379.0, #570)

Worktree desechable de Almagesto-Tesis (`c89ada9e`, scripts del template copiados adentro). Baseline
`lint --cierre icasso` rc 0. `rename icasso icasso-x`: movió nota + hermano, 17 notas con wikilinks,
22 notas y 32 extracciones re-apuntadas; tras los re-estampados y 6 `--reanclar` que imprime,
`lint --cierre icasso-x` rc 0 y **los conteos de las 163 categorías iguales al baseline**. Sin los
`--reanclar`: 3 pares vencidos (hub `ica`) y 5 stale — la reescritura de `[[icasso]]` mueve anclas.
La lista final bajó de 184 a 54 líneas, todas texto libre, `methods`, comandos viejos del registro.
Estrella `gj_674 → gj_674x`: mismo resultado (antes del fix: `estrellas: [gj_674]` del alcance y el
puntero al `.verif.md` quedaban viejos). Primeras corridas: las extracciones vienen en formatos a mano
(indent 1, compactas) y un dump las rechazaba → cirugía de texto con chequeo semántico.

**v1.379.1 — devuelto por el validador.** `rename pca-alta-dimension …` dejaba `"tema":
"pca-alta-dimension"` en `raw/extraccion/pca-clasico/2016RSPTA.37450202J.json` (la decisión #558,
que `theme_decision_proposals` volvía a proponer bajo el slug muerto); por la misma regla faltaban
`cola_tema[].tema` y `refuta` (nota y extracción). Con el fix, sobre `827df4bb`: 0 restos, `lint
--cierre` rc 0, conteos iguales salvo «Operación sin entrada en `log.md`» 12→13 (el rename no se
anotó: ahora el cierre lo pide). Lista final: 9 líneas, todas prosa, `methods` o comandos viejos.

**v1.379.2 — segunda devolución.** La forma FLOW `- {tema: <slug>, …}` —la que imprime
`theme_decision_proposals` para pegar— y `- {sujeto: <slug>, …}` quedaban con el slug viejo: la
regex sólo veía la forma block. Población en la Tesis: 0 (lo mostró la siembra del validador).

## Las ayudas de lectura no se pisan entre lecturas (v1.377.0, #569)

Worktree desechable de Almagesto-Tesis (`76c30c50`, v1.376.0), `harvest_views.py <slug> --theme` sobre
`ica`, `ica-ruido`, `pca-clasico` y `deteccion-estadistica`, sin lecturas nuevas. Con v1.376.0: 21
archivos, +94/−187 (reproduce la medición del validador: `## Conclusiones` reemplazadas por versiones
más cortas). Con el fix: 12 archivos, +28/−8, todos merges add-only de `methods` (una línea por nota)
y el paso en `cadena` de los registros; 19 avisos «no se pisa»; segunda corrida 0 cosechadas en los
cuatro. Regresión de #567 (v1.374.0): antes la vista rechazada hacía `continue` y nunca llegaba a
`stamp_reading_aids`, así que el rechazo por fecha tapaba el pisado.

## #574 — la escotilla por par contra la prosa, y el estado verdadero del roll-up (v1.381.0)

Medido sobre la instancia Almagesto-Tesis en worktrees desechables (bóveda entera, 392 notas de
paper, 21 sujetos), con los `scripts/` de este commit copiados encima.

- **Categoría `no_sintetizado_citado`** — recall en `37abd671` (post-audit de rv-doppler, el
  estado sobre el que se midieron los 9 pares del issue): **9/9**, exactamente los pares de la
  tabla. En HEAD `e5fa8e60`: **6**, los 6 de la tabla que la instancia todavía no corrigió
  (rv-doppler ×2, harps-drs ×3, pca-alta-dimension ×1); falsos positivos: **0** (el chequeo es
  determinista: escotilla declarada para X + `[[bibcode]]` en `cfg.solo_prosa` de la nota de X).
- **(a) `no_vista` + cita**: en `37abd671`, 15 filas pasan de `sin vista (declarado)` a
  `sintetizado sin vista del sujeto` (deteccion-estadistica 4, indicadores-actividad 4,
  rv-doppler 4, ica 2, harps-drs 1) — los 15 pares de la variante hermana del issue.
- **(b) `methods: []` con vista fechada**: `1978PASP...90..267V` y `1997A&A...326..741S` pasan de
  `sin extraer` a `sintetizado` en indicadores-actividad (2/2 del comentario); en el lint,
  «Campos incompletos» 7→5 y «Recorte de lectura sin declarar» 1→0 en HEAD.
- **(c) harps-drs**: 13 filas `sintetizado` → `sintetizado sin vista del sujeto` en `37abd671`
  (+1 por (a)) = las 13+1 de las 14 fuentes sin `vistas[].sujeto == harps-drs` del comentario.
  Fuera de harps-drs: deteccion-estadistica 15, indicadores-actividad 12, rv-doppler 11. Ninguna
  ficha de estrella cambia.
- **Re-estampado**: `make_notes.py <slug>` (`--theme` para temas) sobre los 21 sujetos, dos veces:
  la primera toca sólo las 5 notas de concepto con estados cambiados; la segunda no cambia nada
  (hash de `vault/**/*.md` idéntico, IDEMPOTENTE). Antes del re-estampado el lint reporta esas 5
  tablas como desactualizadas (0→5), que es el backlog esperado.

## El `Rol` de `## Régimen de validez` se cruza entero y por encabezado (v1.382.0, #575)

Worktrees desechables de Almagesto-Tesis, scripts del template copiados adentro, sólo lectura.
`contrast.role_mismatches` filtrado a `## Régimen de validez`:

- **rv-doppler pre-audit** (`37abd671^` = `0e952fa3`): **5/5** filas del issue
  (2001A&A...379..279Q, 2026ARA&A..64..449B, 2013A&A...557A..93F ×3), y 0 en las filas de
  2015A&A...583A.118M cuya condición nombra a 2020A&A...642A.157M (los 2 falsos positivos de
  `bibs[:1]`).
- **harps-drs pre-audit** (`outputs/audit-harps-drs-2026-10-11/harps-drs.ANTES.md`, papers de
  HEAD): **2/2** discrepancias reales de rol (2015ApJ...808..171D y 2015Msngr.162....9L, F7-03).
  Las otras 7 de las «9 filas» del issue son grafía (`aplicación` ×5, `árbitro` ×2, F3-08): misma
  clave por `cfg.method_key`, **no** son hallazgo por diseño (se normaliza al comparar, #243).
- **HEAD** (`e5fa8e60`), `lint.py` sobre la bóveda entera: `rol_regimen` = **4** sobre 25 notas de
  entidad (465 filas de Régimen), las 4 verdaderas: deteccion-estadistica L1166-1167
  (2013ApJ...770..133H escrito `aplicacion`, declara `arbitro`) e ica L783/L806
  (2019AJ....158..161D escrito `fundacional`, declara `aplicacion`). 0 falsos positivos. Antes de
  excluir el `role` vacío salían 2 más (2023spi..conf...22M sin `role`): eso es la categoría del
  paper sin `role`, no una discrepancia.

## La prosa de las sub-secciones de verificación, entera (v1.383.0, #577)

**Causa.** `d3a4aeea` de Almagesto-Tesis (2026-09-06, framework 1.246.1) re-escribió la sección con
`write_verif_sidecar` (1.239.0–1.249.x): `free_text_of` leía **la línea** del nombre, así que el
triage con hard-wrap quedó en su primera línea (`harps-drs`: «— 7 marcas en el cuerpo: la
comparación»). Mismo mecanismo en `rv-doppler` (envuelto en `e8a5dc57`, cortado después). Desde
1.250.0 (#430) `_lost_prose` ya no corta: **rehúsa** el párrafo como «prosa que se perdería». El fix
lee el párrafo (`lb.subsection_free_text`) y lo re-emite con su wrap. `ica-ruido` en HEAD no está
cortado (reescrito a mano); en `d3a4aeea` traía el fragmento de «Condiciones perdidas» triplicado
(#430) y «Las `acota`, una por una:» sin la lista.

**Red** (`lb.subsection_cut`, en `verif_estructura`, backlog). Recall sobre los cinco casos
conocidos: en `37abd671^` 3/3 hallazgos (rv-doppler 2, harps-drs 1, sin falsos positivos); con
`harps-drs.ANTES.md` + hermano, 1 de 2 (el empalme de «Omisiones» cierra con punto: invisible a la
forma). Falsos positivos en HEAD (`e5fa8e60`): 0 sobre 25 notas de entidad (75 sub-secciones).
**Descartado** el chequeo «N marcas ⇒ N bibcodes o ninguno»: una marca nombra varias premisas, y en
HEAD da distinto de N y de 0 en 12 de 30 notas; el caso que lo motivó (`…]],`) lo agarra el cierre.
Escritor sobre HEAD: `--restamp-section --todo` toca 1 nota (sólo el salto de línea final, previo) y
la segunda corrida 0.

## #578 — `apply_fixes` inserta filas y mueve bloques (v1.384.0)

Worktree desechable de Almagesto-Tesis en `37abd671` con los `scripts/` de esta rama; las notas de
partida son las de ANTES de cada audit (`37abd671^:rv-doppler.md` y `harps-drs.ANTES.md`), con los
fixes del audit aplicados primero por el mismo escritor, y después las filas que en el audit
entraron a mano (`secE-filas-nuevas.json`, `fixes-filas-nuevas/sec{D,G}.json`, formato
`{insertar_despues_de, filas}` que inventaron los redactores) convertidas a `despues_de` + `nuevo`.

| nota | fixes del audit | inserción (filas / fixes) | pares | vuelta (`nuevo: null`) |
|---|---|---|---|---|
| rv-doppler | 122, pares 315 → 362 | 16 / 11, 0 fallas | 362 → 378 (+16, una por fila) | 378 → 362, byte a byte |
| harps-drs | 134, pares 308 → 311 | 15 / 10, 0 fallas | 311 → 328 (+17: una fila cita 3) | 328 → 311, byte a byte |

Mover F2-08 (harps-drs, el párrafo de τ Cet sobre las líneas del stitching, 7 líneas, de `## Los
pipelines alternativos` a la cola de `## El sistemático que hay que sacar: el *stitching*`): pares
311 → 311, sin cambio de ámbito; moverlo de regreso (tras el bloque que lo precedía) reproduce el
archivo byte a byte. Regresión: el escritor viejo (v1.380.2) y el nuevo sobre los tres juegos de
fixes reales (`rv-doppler/fixes`, `harps-drs/fixes`, `harps-drs/fixes-r1`) dan los mismos conteos
y el mismo texto (122/0/315→362, 134/0/308→311, 0/8 fallas idénticas). Falsos positivos: el aviso
nuevo de cambio de ámbito no salió en ninguna de las seis corridas (n = 27 inserciones + 2
movimientos); sólo dispara con `despues_de`/`mover` o con un caption reescrito.

## La clase de la condición tiene segunda opinión (v1.385.0, #580)

**Señal determinista: descartada.** Sobre las 1611 `contextualiza` de los 30 hermanos `.verif.md`
de Almagesto-Tesis (HEAD, sólo lectura) y los 6 casos del issue (`harps-drs.verif.ANTES.md`, filas
#17, #57, #99, #111, #140, #202): negación (`no|not|sin|ni…`) 5/6 de recall marcando 722/1611;
vocabulario restrictivo (`sólo|only|únicamente`) 3/6 con 254/1611; negación y restrictivo juntos
3/6 con 155; hedge 2/6 con 88; contraste 1/6 con 88; «la nota / la afirmación» 1/6 con 46; un
número de la condición que no está en el extracto, 5/6 con 1215. Con una tasa base de ~5 % (6 de
116 en la nota auditada), ninguna sirve para publicar una categoría del lint.

**Red de proceso: `verify_fanout.py --segunda-clase`.** Prompt generado sobre la ficha y el
hermano ANTES de la auditoría (116 `contextualiza`, 0 sin bloque), dos jueces independientes por
redacción del prompt:

- Primera redacción («ante la duda, `acota`»): 48 y 58 propuestas de 116; recall 6/6 en los dos.
- Redacción publicada (`contextualiza` si la afirmación ya lleva la condición; precisar no es
  acotar): **26 y 26 propuestas de 116, recall 6/6 en los dos**; acuerdo entre jueces 104/116, 20
  propuestas en común. Además marca F5-04 (#240) y F5-05 (#22) en los dos jueces, y F5-05 (#205)
  en uno: casos que la auditoría levantó como `acota` sin contarlos entre los 6.

Lo que esto NO mide: la precisión. De las 26 propuestas, 6 + 2-3 coinciden con la auditoría; las
otras ~17 nadie las juzgó (la auditoría no las marcó, que no las vuelve falsas). La redacción se
ajustó una vez sobre esta misma nota, así que el 6/6 tiene sesgo de ajuste: hace falta una segunda
nota auditada para medirlo limpio. Por eso el juez propone y la firma es del operador
(`write_verif_sidecar.py --reclasificar`).

**Movido del skill** (relatos que el `SKILL.md` de `verify-citations` llevaba y que pagan esta
suba): antes de que existiera `write_verif_sidecar` (#403), el armador del hermano escrito a mano se
equivocó 2 de 4 veces —matcheó `bibcode` en el nivel equivocado (55 falsos «sin veredicto») y
hasheó un PDF como texto (117 «vencidos por fuente»)—; los conteos de las sub-secciones escritos a
mano decían «las 20 marcadas `acota`» sobre una tabla con 3 y «cinco inferencias» sobre seis
marcas (#280); sin el encadenado de #232, una ronda de re-verificación dejó 3 `contradice` de la
ronda 1 en 0 en el bloque final; y antes de #434, las filas `acota` que compartían ancla con una
`contextualiza` no se podían marcar resueltas por ningún medio.

## #581 — vista fechada y `no_vista` del mismo sujeto; `no_vista` que invoca una lectura que no existe (v1.386.0)

Worktrees desechables de Almagesto-Tesis: HEAD (`976e38f6`, post-audit de harps-drs) y `9e72664b`
(el commit previo a la corrección), con `scripts/` de v1.386.0 encima.

- **(1) vista ∩ `no_vista`.** 183 entradas `no_vista` en HEAD; 48 conviven con una entrada de
  `vistas[]` del mismo sujeto y **las 48 son el stub SIN `fecha`** —incluidos los dos casos del
  issue sobre `ica` (`2021MNRAS.505.1699C`, `2020A&A...633A..76C`)—, que es el compañero de diseño
  de la escotilla (#256: `no_vista` no borra la entrada). Con `fecha` (lectura ocurrida): **0** en
  HEAD y 0 en `9e72664b`. El rechazo en `load_no_vista` se acotó a la vista FECHADA: bloquear el
  stub habría puesto en rojo 48 escotillas correctas. Lint de las dos bóvedas: rc 0, sin
  `fm_broken` nuevos (0 falsos positivos). Escritor: cosecha de los 18 sujetos (10 temas, 8
  estrellas) ida y vuelta — ningún cambio toca `no_vista` ni una línea de estado (las 13 notas que
  cambian son drift de cosecha previo); la segunda corrida da 0 cosechadas en los 18.
- **(2) motivo que invoca otra lectura** (`no_vista_lectura_ausente`, backlog). En `9e72664b`: **1**
  hallazgo, el caso del issue (`2021MNRAS.505.1699C` / `harps-drs` → «su vista bajo `ica`»):
  recall 1/1. En HEAD: **0** (falsos positivos 0). Población: 51 motivos con una frase
  «vista/leído/lectura bajo|desde|de …» (52 referencias); a mano, todas las que nombran un sujeto
  de la nota apuntan a una vista fechada. El `633A..76C` del issue no es caso de (2): su motivo no
  invoca ninguna lectura. Techo declarado: un sujeto escrito por su slug (`hd_41248` por
  `HD 41248`) o un motivo redactado de otra forma no se ve.

## Paper leído fuera del registro del sujeto (v1.387.0, #582)

Dos worktrees desechables de Almagesto-Tesis con los scripts del template: `976e38f6` (padre de
`b1b5ec93`, la curación a mano de harps-drs) y HEAD `e5fa8e60`; bóveda entera, 18 sujetos.
**Recall 3/3**: en `976e38f6` `harps-drs` lista `2021A&A...653A..43C`, `2023A&A...678A...2C` y
`2023arXiv231206586B` entre sus 9; en HEAD los tres ya no salen (6 restantes). **Población en HEAD:**
41 pares (paper, sujeto) en 8 temas, 0 estrellas, 0 no evaluados; los 41 tienen vista fechada del
sujeto y faltan en su registro, o sea que cumplen la regla (0 FP contra la definición). Los 41 tienen
decisión de curación en **otro** sujeto (casi todos `sources:`/`extra_core` del hub `ica` leídos
desde un radio, o papers de las estrellas leídos desde `rv-doppler`/`harps-drs`): la regla es por
sujeto (#111), y que valga la del vecino lo decide el usuario. La cabecera `> _Estado — …_` cambia en
esos 8 temas («N leídos fuera del registro»), así que `estado_desfasado` sale 8 hasta re-estampar.
Lint completo sobre HEAD: rc 0, ~2 min. En el corpus sembrado del golden: 0.

### #580 — precisión de la segunda opinión, medida por el validador (v1.387.2)

Sobre `rv-doppler` en la instancia (2026-10-11), los dos jueces de `--segunda-clase` coincidieron en
31 propuestas de `acota`; adjudicadas contra el PDF, **20 eran correctas (65 %)**. Una de cada tres
propuestas firmada sin mirar la fuente metería un error: el skill y la salida de la CLI piden
adjudicar contra el PDF antes de `--reclasificar`.

## Destino de `acota→resuelta: <dónde>` con vocabulario cerrado (v1.388.0, #576)

Dos worktrees desechables de Almagesto-Tesis con los scripts del template: HEAD `454997d8` y
`0e952fa3` (`37abd671^`, rv-doppler antes del audit); bóveda entera, 30 notas con hermano.
**Población en HEAD:** 244 resoluciones (163 en el eslabón vigente, 81 en eslabones anteriores) con
115 textos distintos. **Migrador** (`--todo --migrate-condition-destination`): mapea **180** (≈94
`bloque`, ≈86 `regimen`; las que no son la frase pelada conservan el texto como detalle tras ` — `)
y **lista 64 sin mapear** (45 vigentes, 19 de eslabones anteriores): «en la prosa…», «el bloque
siguiente», «mismo ítem», «en la fila», «en la fila del inventario», «`## Huecos`, hueco 1», «la celda
ya dice…». Varias nombran lugares que el vocabulario no tiene (otro bloque, `## Huecos`, el
inventario): las decide el usuario con `--resolver <par>=<bloque|regimen>`, que antepone el destino
al texto libre sin pisarlo (probado sobre una de gj_581: escribe y la re-corrida es no-op).
Dry-run sin escritura, ida y vuelta idempotente (hash de `vault/**/*.md`), en los dos commits.
**Lint `cond_destino`:** HEAD 163 antes de migrar (todas fuera de vocabulario) → **45** después (las
45 vigentes sin mapear); `regimen` sin fila con el bibcode: **0 sobre 85** → 0 FP. **Recall en
`0e952fa3`: 0/4** (#54, #117, #136, #299 de rv-doppler) **y 0/2** (las de F5-04 con la fila sin la
condición): las 6 son `regimen` y su bibcode SÍ tiene alguna fila de Régimen (2026ARA&A..64..449B,
2025A&A...696A.141H, 2011A&A...528A...4B, 2013A&A...557A..93F), así que el cruce por bibcode que
pide el issue no las ve. Exploratorio, no implementado: un cruce por cita («…» de la condición
presente en la nota) marca 24 de 41 `regimen` de rv-doppler en `0e952fa3` —incluye #54, #110, #111,
#117, #224, #299— pero también 42 de 86 en HEAD, donde la mayoría son paráfrasis en castellano: no
es preciso sin adjudicar.

**v1.390.0 — los destinos que faltaban.** El validador desglosó las 45 vigentes por destino real
(comentario en #576): 24 en el propio ítem/fila/celda, 7 «en la prosa» sin decir qué bloque, 5 en
`## Huecos`, 4 en el bloque siguiente, 2 en una fila del inventario, 1 fila de Régimen nombrada que
el migrador no vio, 1 doble (prosa + Régimen) y 1 en la vista de una nota de paper. El vocabulario
suma `siguiente`, `huecos` e `inventario` (éste cruzado como `regimen`, contra `## Inventario por
eje`) y el migrador, esas grafías. Mismo worktree de HEAD `454997d8`: mapea **221**, lista **23**
(10 vigentes, 13 de eslabones anteriores); de las 45, 35 reciben destino y coinciden con el
desglose del validador caso por caso. **`cond_destino` 45 → 10**, las 10 fuera de vocabulario
(«en la prosa», «ya estaba en la prosa», «Síntesis §2, mismo ítem», el ítem de la vista, la doble):
no dicen qué bloque y quedan para `--resolver`. Destino-tabla sin fila: **0** (`inventario` 0/2).

## Alcance en dos renglones y `slug(N)` (v1.389.0, #579)

Dos worktrees desechables de Almagesto-Tesis (`37abd671`, de donde partió el audit de rv-doppler, y
HEAD `454997d8`), bóveda entera. **Sin regresiones:** el lint completo con los scripts del template
en `e661033` y con los de este fix da **diff vacío** en los dos commits (18 notas con `## Huecos`; *Alcance de
hipótesis* sigue en 0 y *Hueco sin ALCANCE* en 4, rv-doppler incluida, porque su
nota todavía no usa la forma nueva). **Recall sobre los dos defectos** (`scope_state` sobre el
alcance de rv-doppler re-escrito en el worktree, iguales en los dos commits):

| alcance | antes | después |
|---|---|---|
| `[rv-doppler] + estrellas: [tau_ceti, toliman,` / `> kapteyn] · 58` | `slug_fantasma` (`> kapteyn`) | `quedo_corto` 127 (cuenta los 4 slugs enteros, correcto) |
| `[rv-doppler, indicadores-actividad(5)] + [tau_ceti(4), toliman(4),` / `> kapteyn(2)] · 58` | `slug_fantasma` (4 items) | `ok`, 43 + 15 = 58 |
| `[rv-doppler] + [kapteyn(20)] · 63` (kapteyn tiene 14) | `slug_fantasma` | `parcial_imposible` |

El reparto 5/4/4/2 de los 15 es ilustrativo (el usuario declara su N); lo medido es que con
`slug(N)` el «quedó corto» falso (164 contra 58) desaparece y que el `(N)` mayor que el disco se
acusa.

## Hostname de NEA con apóstrofo (v1.391.0, #585)

Contra NEA real (2026-10-17): `fetch_pscomppars('GJ 699')` antes → `ORA-00933` (payload
`hostname='Barnard's star'`); después → 4 filas (`Barnard b/c/d/e`). Control: `HD 33793` sigue
dando 1 fila (`Kapteyn c`). Los tres portadores (`main`, `fetch_host`, `nea_diff`) pasan por
`fetch_pscomppars`, así que el escape vive ahí. La asimetría `nea_diff` (clave de `stars.yaml`) vs
`main` (`simbad:`) queda como estaba: con el escape, las dos consultas resuelven.

## `pdf_leido` tras repaginar (v1.392.0, #584)

`_leido_detalle` recibe la extracción de la vista (por archivo, no por bibcode) y, con `_repaginado`
sin `PAGINATION_OPEN_MARKS`, dice que los localizadores «se repaginaron releyendo el PDF el
<fecha>». Con `_paginacion` o `_repaginado_parcial` sigue diciendo «documento viejo». Medido sólo
en la suite; la medición sobre las 14 salvedades de la instancia queda para el validador.

## Carril off-ADS para `fuera_del_registro` (v1.393.0, #583)

`triage.py <slug> --accept-key <clave> --reason` escribe `{decision: aceptado, origen: sujeto}` en
`decisiones`; `registro_universe` ya las leía (ahora también por `note_stem`). Los lectores de
descartes filtran `decision == "descartado"`, así que la entrada no se lee como drop. Rehúsa
bibcode ADS, clave sin nota y pisar un descarte (D-52). El lint elige carril por
`is_ads_bibcode`. `--drop-core` ya aceptaba claves sintéticas (no consulta ADS). Medido sólo en la
suite; los 14 pares de la instancia, para el validador.

## `is_ads_bibcode` y la sintética de 19 caracteres (v1.394.0, #583)

Validación de v1.393.0: `1999HyvarinenSurvey` (19 caracteres) pasaba por bibcode ADS, así que
`--accept-key` la rehusaba y el lint le ofrecía `extra_core` (`fuera_del_registro` 14 → 1). Se exige
además que el último carácter sea mayúscula o `.`. Sobre las 503 notas de Almagesto-Tesis (sólo
lectura): 442 bibcodes siguen siéndolo y la única clave que cambia de clase es ésa. Portadores
(`triage`, `lint`, `fetch_bibtex`) pasan todos por `cfg.is_ads_bibcode`.

## La cita corta, por su propio carril (v1.395.0, #586)

Sobre Almagesto-Tesis (sólo lectura, copia del tooling con `vault/` enlazada; 2026-10-18), notas de
entidad: **857** citas cortas. Con `quote_verdict` sin tocar, 0 pasan por el `.txt` (`QUOTE_FRAG_MIN`
= 25 descarta toda pieza corta), así que el carril es propio: palabra entera contra el `.txt`.
Resultado: 686 en su `.txt`, 91 glosas, 36 sin `.txt`, **44 marcas** (2 glosas coladas: «con PDF y
sin leer», «color de RV»). Umbral de vocabulario: 1.0 → 37 marcas, 2/3 → 43, 1/2 → 63 con 20 glosas;
se tomó 2/3. Con las notas de paper y el `log` en la población eran 605 marcas (de 8097 cortas), por
eso quedan afuera. Los tres defectos del issue, en su estado previo a la corrección (HEAD de la
instancia): los tres `ausente`; la cita correcta del PDF («the most inactive star is Gl 699»),
`en_su_txt`. Con la extracción como testigo, dos de los tres pasaban (nacieron ahí). `rc` de
`--validar` sin cambio (0).

## La firma de la cita corta, en los dos portadores (v1.396.0, #587)

Sobre Almagesto-Tesis en `b046d94b` (34 firmas cortas nuevas; sólo lectura): `cita_revisada_huerfana`
89 → **56** con el lint de v1.396.0; 35 firmas cortas pasan a la lista aparte de `cita_revisada`.
De las 56, dos son firmas cortas que siguen huérfanas por una buena razón: su cita
(«several lamps of the same manufacturer», «To be concluded in October issue») hoy está en su `.txt`
(`en_su_txt`), así que no hay hallazgo que cubrir. `contrast` dice lo mismo. Las otras 54 no son de
este issue: son de antes.

## La matemática pegada a una palabra no se escapa (v1.397.0, #588)

Medido por el validador sobre Almagesto-Tesis (antes del fix): 92 salvedades en prosa, en 71
extracciones, cambiaban al pasar por `escape_dollars` por el patrón `palabra$…$` (`m s$^{-1}$`), y
`--restamp-salvedades --paper 2017ApJ...846...59D` las rehusaba como «reescritas» (6). En el
template, los casos de moneda de AUD-476 (`US$20 y $x$`, `04$20.00`, `de $5 a $10`) siguen
escapados con el lookbehind sin `\w`: los descarta el cierre (`(?![\d$])`, `(?<=[^\s\\])`).

**Regresión de v1.397.0, cerrada en v1.398.0.** El validador midió sobre Almagesto-Tesis 11 spans
falsos nuevos en 9 notas, todos `$x$<dígito>`: el cierre rechazado por el dígito reabría y se
emparejaba con el `$` siguiente de la línea (`C III($\lambda$1176 Å)/C III($\lambda$977 Å)`). Con
v1.397.0, 91 de las 92 salvedades ya coincidían con la nota; la restante y otras 5 de
2017ApJ...846...59D son de otro origen (nota corregida a mano, JSON viejo).

**Segunda regresión, cerrada en v1.399.0.** v1.398.0 calculaba el «cierre rechazado» sobre todos los
`$` de la línea: el cierre de un span válido más el dígito del span siguiente le prohibían abrir a
ése (`($a$–$0.89$)`; el validador midió 10 aperturas escapadas en 7 notas). Ahora se decide en la
misma pasada izquierda→derecha, desde el último span conservado. Sobre `vault/wiki/` de
Almagesto-Tesis (sólo lectura, 14 411 líneas con `$` sin backticks, sin `.verif.md`): spans con ≥3
palabras de prosa adentro v1.396 256 · v1.397 94 · v1.398 76 · **v1.399 68**, y **0** que v1.397 no
tuviera; de los 87 spans que v1.397 dejaba como matemática y v1.399 escapa, los 87 son falsos (83
del tipo `$1176 Å)/C III($`, 4 con prosa). Heurística de prosa: ≥3 palabras de 3+ letras fuera de
comandos LaTeX; los 68 restantes no se revisaron uno por uno.

## Narrativa de medición movida desde `make_notes.py` (v1.415.26, #630)

Las mediciones que vivían sólo en docstrings y comentarios de `scripts/make_notes.py`; el
código conserva la regla y su ancla. Por función, con el ancla del caso:

- `pdf_source_info` (#446): 9 notas revertidas a `eprint` en una sesión, sin que nadie las tocara.
- `stamp_pdf` (#304): en un ingest real, 4 de 4 PDFs rescatados quedaron `pdf: null`, con el lint imprimiendo la ruta exacta y ningún comando que la aplicara.
- `stamp_pdf` (#383): el preprint y el publicado reemplazado diferían en RESULTADOS, no en redacción.
- `stamp_scope` (#312): en dos libros, la re-lectura extrajo 37 valores nuevos de capítulos que la nota declaraba fuera de alcance.
- `restamp_sources_meta` (#353): en la instancia, cuatro notas se corrigieron a mano.
- `_extraction_of` (#509): 134 bullets y 24 lentes ajenos en 29 notas.
- `_backfill_axes` (#395b): 48 pares cuyo JSON trae la clave vacía y cuya prosa no tiene línea para ella.
- `index_tables` (#237): los tres commits que tocaban el `index.md` de una instancia real eran anteriores a su instanciación.
- `index_tables` (test_escala): en el tier `poblada`, el ratio de `yaml.safe_load` por nota saltó de 2,0x a 3,2x sobre 900 notas cuando el lint no pasaba `fms`.
- `restamp_headers / stamp_header` (#69): en una bóveda real, 22 de 25 notas sin el aviso de capa LLM, y las mismas 21 sin `GENERATOR_LINE`.
- `clean_catalog_markup_notes` (#271): 249 ocurrencias de markup crudo en 42 notas de una bóveda real.
- `restamp_abstracts` (#277): 39 de 138 notas sin `## Abstract` con el lint en rc 0.
- `fill_abstracts` (#413): 29 notas con el placeholder, 15 con DOI, y OpenAlex tenía el abstract de 10 — incluidos los dos `pending_source`.
- `merge_frontmatter_list` (#306): 1 de 31 cosechas perdió `weighted PCA`, alias del tema (el único `methods` con destino en el roll-up).
- `vista_block` (#398): 47 notas con la plantilla del prompt en el cuerpo, 46 de ellas bajo un sujeto ya declarado `no_vista`.
- `stamp_header` (#378): 60 de 169 notas con el orden invertido, 10 avanzadas a los pasos 3-4 y 6 con la cabecera ya borrada.
- `theme_membership` (#347): `papers_universe('pca','theme')` → `set()` contra `concept_rollup_rows('pca')` → el paper.
- `subject_note` (#338): 2 de 3 sujetos de una bóveda real son temas.
- `concept_rollup_rows` (#243): un concepto `pca` alcanzaba 21 papers de 24 y callaba los 3 que escribieron `PCA`.
- `concept_rollup_table` (#300): un concepto cerrado y verificado anunciaba 89 papers sobre una síntesis que citaba 30, con 57 reclamados sin leer.
- `_titulo_corto` (#264): en una nota real, 31 de 49 filas de `## Papers` y 4 de 10 de `## Excluidos` cortadas sin marca.
- `metodos_table` (#245): 106 wikilinks rotos sobre dos estrellas.
- `metodos_table` (#273): en una ficha real, 369 filas sobre 291 métodos (374 de 1278 líneas, 30 % de la nota); agrupar por clave baja a 291 (21 %).
- `metodos_table` (#262): 297 métodos publicados sobre 291 reales.
- `_reemplazar_seccion` (#260): 3 de los 8 `##` de una ficha real desaparecían del outline.
- `datos_table` (#424): 4 tablas de datos en una sola estrella, las cuatro de RV e índices de actividad.
- `matrix_rows` (#429): con dos estrellas cerradas, 23 de 42 métodos declarados no casaban con ningún paper de su sujeto por `method_key`.
- `stamp_touched_theme_rollups` (#558): 72 pares acumulados en silencio en 4 temas.
- `identidad D-19` (D-19): en la instancia real, 2 trabajos con dos notas cada uno.
- `_finish_rename` (#228): la nota que quedó fuera del alcance del cosechador era justo la que llevaba una salvedad falsa.
- `estado_line` (#105): dos corridas idénticas de `ingest_theme.py ica` diferían sólo en esta línea (y en el registro, que sí debe crecer, D-28).
- `write_paper_notes` (AUD-197): 141 de 908 notas reclamadas por 2+ sujetos.
- `write_web_paper_note` (#106): la nota de Comon 1994 decía 0 citas y el trabajo tiene 8266.

## Narrativa de medición movida desde `lib_config.py` (v1.415.30, #630)

Las mediciones que vivían sólo en comentarios y docstrings de `scripts/lib_config.py`; el
código conserva la regla y su ancla. Por símbolo, con el ancla del caso:

- `PDF_SOURCE_OK` (#296): sobre 138 notas, 85 `eprint`, 50 sin valor, 1 `ads` y 2 con prosa dentro del campo (una de ellas, información legítima de adquisición que terminó en el campo equivocado sin que nada lo dijera).
- `HYP_STATUS` (D-37): el caso de la instancia real era `status: supuesto operativo con caveat conocido`.
- `EXTRACCION` (#311): 33 extracciones ≈ 4,9 M tokens de subagente, 988 KB en disco, y `git ls-files build/` devolvía 0 — no viajaban a ninguna otra máquina.
- `ARXIV_STAMP_RE` (#511): 134 de 135 marcas de una instancia llevan fecha; la que no, era el falso positivo.
- `arxiv_stamp_id` (#426): de 176 notas con `pdf_source: eprint`, 14 no tenían `arxiv_id` y 13 eran recuperables de su propio `.txt`, sin red.
- `SECCIONES_ESTAMPADAS` (clean-room 2026-08-25, red #2): sobre la ficha de HD 40307, `lib_blocks.pairs_of` devolvía 178 pares (afirmación, bibcode) contra 68 reales — 110 de metadata—, y entre ellos nueve bibcodes que no están en ninguna afirmación: los cuatro sin fulltext y los cinco declarados `no_sintetizado`. Correr `verify-citations` habría lanzado 110 subagentes sobre filas de tabla, cuatro contra un `.txt` inexistente.
- `SECCIONES_ESTAMPADAS` / `## Datos públicos` (#425): `_estado_paper` reportaba `sintetizado` sin prosa en 1 de 4 notas, y en las 4 al cosecharlas.
- `REGLA_LOCALIZADOR` (#500): en una bóveda real, 518 localizadores en el estado `indice`, 438 (85 %) en papers cuyo PDF nunca se reemplazó y 413 cobrados a mano con valor cero para el lector, mientras los 68 mal se ven igual con las dos reglas.
- `split_table_rows` (#486): en una bóveda real, 17 filas en 2 notas de 287, con `lint` en rc 0; en una de ellas, dos condiciones `acota` marcadas resueltas apuntaban a filas que el lector no puede leer.
- `ads_parcial` (#487): 963 registros / 52 core → 25 / 25, apéndice vacío, `lint` rc 0 antes y después.
- `table_shape_issues` (#227): en una nota real, dos filas de `## Régimen de validez` fundidas en una línea física (10 pipes en una tabla de 4 columnas): una afirmación entera —su única precondición sobre calibrar PCA contra datos sintéticos— quedó invisible, y era un par verificado.
- `headings_glued_to_table` (#260): en una ficha real, 3 de sus 8 `##` desaparecían así, y con ellos el `49 · 28 sintetizados` de D-10, el conteo de métodos y los cuatro conteos INV-81 de la cabecera de verificación.
- `unclosed_markers` (#227): un `` ` `` abierto en la línea 104 cuyo siguiente backtick estaba en la 372 — 268 líneas dentro de un inline-code que nunca cierra, producido por una edición empalmada.
- `unclosed_markers` (#227): contar por línea dio 5 falsos positivos en la primera nota probada.
- `duplicate_paragraphs` (#227): un párrafo repetido verbatim a once líneas, con dos finales distintos, y entre las dos copias el párrafo introductorio de otra sección, que quedó publicada sin prosa.
- `duplicate_paragraphs` (#349): en una bóveda real, 7 hallazgos y los 7 falsos; el corpus ya tenía una tercera forma estampada (`- PREPRINT: …`) que una lista de prefijos habría perdido.
- `facet_tokens_without_boundary` (#236): en la faceta-eje `rv` de una bóveda real, `expres` (por el espectrógrafo EXPRES) matcheaba 21 registros vía `expressed`, `expressions`, *Venus Express* y *Mars Express*; `neid` matcheaba el apellido `Schneider`. 19 de los 193 registros con esa faceta la tenían sólo por ésos, y con `require: [rv]` la faceta era la única puerta: 4 de 32 papers vivos eran core por accidente.
- `reuse_note` (#297): en una bóveda real, 85 de 138 notas eran `pdf_source: eprint` (62 %) y `_red.yaml` no existía — la pasada de red nunca había corrido.
- `facet_dead_alternatives` (#291): en un tema real, `non-?gaussianity matrix` (casi seguro un `|` perdido) exigía la frase literal, que tienen 0 archivos, mientras 29 tienen `non-gaussianity` — un término que define el tema y alias declarado nunca clasificó a nadie.
- `fm_key_span` (#327): el re-estampado de `alcance` rehusó escribir en 5 de 5 notas que llevan el campo — el 100 % de su población.
- `fm_key_span` (#474): en una bóveda real, 19 de 259 notas —todo el carril Crossref— no podían sacar su `bibtex` sin romper el frontmatter; el quinto pago por tener «el bloque de una clave» implícito cayó en el sexto consumidor.
- `previous_blob_sha10` (#441): en la instancia, 15 de 15 reemplazos hechos a mano se recuperaron así, ninguno `?`.
- `pdf_page_count` (#437): una copia *Science Express* de 7 páginas sin los Supplementary Materials reemplazaba un preprint de 33 páginas que la nota cita por §S1.1; sin marca de arXiv y con otro sha, los dos rechazos la dejaban pasar.
- `header_block` (#444): los 4 «stale» falsos de #444 sobrevivieron al primer fix exactamente por esto.
- `header_block` (#431): `--restamp-headers` estampó la cabecera en 127 de 271 notas de paper de una instancia y 4 salieron «stale» sin que cambiara una sola afirmación.
- markup de catálogo (#271): la lista original de seis etiquetas dejaba afuera 111 de las 249 ocurrencias medidas en una bóveda real.
- `escape_cell` (#240): en una bóveda real, 19 filas en 13 notas de un tema.
- `escape_dollars` (#457): la línea de copyright IEEE de una salvedad real (`1070-9908/04$20.00 © 2004 IEEE`) en una nota con 31 `$` más.
- `_NOTATION_MASK_RE` (#525): la regla de pandoc dejaba afuera `H$\alpha$`: 5 falsos positivos en 10 en una bóveda real.
- `RAW_NOTATION_RE` (#525): en una bóveda real, 5 de 5 filas de inventario y una muestra de 33 de los 288 hits en filas de tabla leídos a mano, todos verdaderos.
- `method_key` (#243): sobre 30 notas de un tema, 64 métodos, 69 grafías y cinco colisiones (`PCA`/`pca`, `MCMC`/`mcmc`, `SVD`/`svd`, `SysRem`/`sysrem`, `wPCA`/`wpca`).
- `lens_filename` (#371): en la bóveda donde se cazó, 13 prompts generados, los 13 apuntando al archivo de la primera lente, sobre un sujeto donde 33 citas tenían la extracción como único testigo.
- `concept_alias_index` (#245): en una bóveda real, de 121 `methods` sin página destino el índice de alias cierra 7 (`ff-prime` → la nota de indicadores de actividad, `rv-color` → `crx`, `heteroscedastic-noise` → `ica-noise`…).
- `looks_decidable` (#234): en una bóveda real, 0 de 43 extracciones emitían una salvedad estructurada, y una falsa volvió a colarse.
- `LINK_RE` (AUD-277): el 2026-08-28, un target multilínea hizo que un wikilink real dejara de contar como entrante y su destino se reportara huérfano.
- `view_axes` (#270): en una bóveda real, 257 huecos sobre 79 vistas que declaran lente.
- `view_axes` (#395c): en una bóveda real, 13 vistas salían como *«no contesta NINGUNO de sus 7 ejes»* con los siete contestados ahí mismo.
- `section_start` (#101): el 2026-08-25, `lint.inventario_sin_llenar` reportó una ficha cuyo inventario tenía 36 filas como *«el contraste cross-paper no dejó rastro»*.
- `VERIF_SUFFIX` (#344): el 2026-08-31, en una bóveda real, una nota de entidad pesaba ~72-75 k tokens y el 71-77 % de esos bytes era el bloque `## Verificación de citas`; el contenido real (síntesis, inventario, régimen, huecos) eran 16-21 k.
- `get_mailto` (INV-67): el 2026-08-28, doce llamadas vivas llevaban el `git config user.email` embebido en la URL.
- `subject_refusal` (#343): re-medido sobre la bóveda real tras #331, `extraction_prompt.py ica <bib>` y `fetch_ground_truth.py ica` seguían reventando.
- `theme_inherited_fq` (#351): en `ica`, con el `fq` heredado entran 0 papers por la puerta fundacional con `fundacional_min_citas: 2000` declarado; sin él, dos, entre ellos Comon 1994 (2297 citas, el paper fundacional del campo). El tema se ingestó, sintetizó y cerró sin su canon, y nada en el reporte lo dijo.
- `theme_inherited_axes` (#307): en un tema real, 6 de 8 facetas heredadas volvieron vacías en casi todas las 12 extracciones.
- `fold_tex` (#400): tres de los siete hallazgos de la categoría nueva de drift eran el mismo título escrito en dos markups, HTML del catálogo ADS contra TeX de la exportación.
- `is_ads_bibcode` (#399): mandar las 19 claves sintéticas al export de ADS devolvía 404 para el lote entero.
- `is_ads_bibcode` (#583): 442/442 bibcodes reales de una bóveda terminan en mayúscula o `.`; `1999HyvarinenSurvey`, la única que no.
- `BIBTEX_VENUES` (#485): los cuatro `bibstem` de una bóveda real decían `JMLR`/`AISTATS`/`NIPS (…)` a secas, sin volumen. `desde_anio` medido índice por índice el 2026-09-17: JMLR v1-v5 dan 0 links `.bib`, v6 (2005) da 73; NeurIPS contesta desde 1987; PMLR desde su v1 (2007).
- `BIBTEX_VENUE_ESTADOS` (#485): cerrando #484, sobre 6 notas la tabla acertó 4, afirmó de más 1 (`2003Sarela`, JMLR vol. 4, mandado a una página que no lo tiene) y calló 1 (`2001Vollgraf`, `bibstem` vacío).
- `bibtex_no_pegable` (#473): compilando el `.bib` de una bóveda real (259 entradas, `plain.bst`), tras #471 quedaban 0 `Undefined control sequence` y todavía 13 warnings y 2 errores, todos del carril Crossref/DataCite.
- `bibtex_citekey` (#473): en una bóveda real, 257 `\bibitem` de 259 entradas, por dos pares de notas de Hyvärinen.
- `_bibtex_chunks` (#418): en una bóveda real, 30 de 30 entradas Crossref volvían sin `year`, `doi` ni `title`.
- `bibtex_fields` (#460): el título quedaba «Comment on  activity masquerading», y los tres hallazgos de codificación que #459/#460 tenían que cerrar seguían abiertos.
- `split_fm` (INV-36): el 2026-08-28, una sola nota con YAML válido no-mapa tumbaba `lint.main()` entero con `AttributeError` en `normalize_lists` —22 llamadores—, sin reporte, sin nombre de archivo y sin escribir ningún output.
- `verification_date` (AUD-136): hasta 11 bloques de verificación en una nota de una bóveda real.
- `reanchor_date` (#499): en una bóveda real, 9 de 14 notas de entidad stale, 1499 pares, y `--reanclar` reportando `0` filas a mover en las nueve.
- `SIMBAD_TYPE_PREFIXES` (#422): contra ADS el 2026-09-06, `AU Mic` → 406 resultados, `V* AU Mic` → 0.
- `norm_simbad_id` (#422): de 9 targets RV típicos, 7 llevan al menos un identificador con prefijo, entre ellos AU Mic y eps Eri.
- `crossref_years` (#414): en `2008Yang` (Human Brain Mapping 29, 2008), `issued` y `published-online` dicen 2007-06-27 y `published-print` dice 2008-06.
- `write_text_atomic` (D-53/INV-90): con `ulimit -f` sobre el writer que más escribe, el `write_text` directo dejaba una nota de 16.071 B en 8.192 B, con 198 de 400 ocurrencias de la extracción LLM desaparecidas sin aviso.
- `write_bytes_atomic` (H-07/INV-90): un `write_bytes` directo cortado dejó un PDF truncado de 35 B en el destino final.
- `save_registro` (#51/#64): con un registro de 111 KB, 17 de 46 lecturas concurrentes vieron el archivo cortado.
- `config_items` (#479): 22 de las 59 notas con PDF y `pdf_source: null` entraron por `extra_core`, sin lugar donde declararlo.
- `declared_pdf_sources` (#415): en una bóveda real, 38 de las 57 notas con PDF y sin procedencia entraron por el carril `sources:`.
- `load_discarded_aliases` (#252): en `hd_40307`, con la curación hecha y documentada identificador por identificador en un comentario YAML, se reportaban igual 18 identificadores.
- `VISTA_TIPOS` (#188): en una bóveda real, 141 de 908 notas reclamadas por 2+ sujetos y ninguna con una segunda sección de extracción.
- `SALVEDAD_TIPOS` (#213): un extractor afirmó una degradación del `.txt` que no existía, invocando #205 para darse autoridad, y lo cazó un duplicado accidental de la extracción.
- `NO_EVALUABLE_MARCA` (#453): 2 de 44 salvedades al cobrar #452.
- `SALVEDAD_TIPOS['pdf_leido']` (#452): sobre prosa, el detector de #449 midió 5 hallazgos con precisión 0/5 sobre 268 notas.
- `SALVEDAD_TIPOS['nota_estado']` (#497): `2011Remes` afirma un bloque de pendiente y un `## Abstract` vacío que hace rato no tiene.
- `SALVEDAD_CAMPO_LEIDO` (#456): 27 salvedades cuyo campo diría `publisher` y cuya propia evidencia dice *preprint*.
- `vista_fecha_str` (#481): 1 de 336 vistas de una bóveda real tenía la `fecha` como `date`.
- `alias_bibcodes` (D-19): en una bóveda real, el par sobrante estaba fechado un día DESPUÉS de la consolidación.
- `load_no_vista` (#256): en un corpus real, 0 de 138 notas podían alcanzar la escotilla.
- `load_no_sintetizado` (#553): 15 de 52 notas con la escotilla tenían ≥2 sujetos.
- `load_reviewed_second_hand` (#433): de 66 hallazgos, 48 seguían listados después de mirarlos uno por uno; 40 eran colisiones numéricas («6,3» de eta_Earth contra 6,3 pc de distancia; 4000 K contra 4000 líneas CCD).
- `load_verified_second_hand` (#591): en #435, 60 de 62 propuestas eran permanentes; en la validación de #590, 7 de 10 filas chequeadas a mano eran falsas alarmas y ninguna podía salir de la lista.
- `load_reviewed_warn` (#502): 25 de 25 hits de fuga de implementación eran el parámetro del propio paper, citado con página.
- `signed_text_matches` (#481): 5 firmas vivas de una bóveda real llevan el corte pre-#481.
- `theme_axes` (#307): sobre 32 extracciones de un tema de método, `rv`, `activity`, `planet` y `discovery` volvieron pobladas en 7 de 32 (las mismas 7: sus únicas fuentes astro), mientras los ejes que el tema necesitaba —identificabilidad, heterocedasticidad por época y por canal, qué garantiza el blanqueo— nunca se preguntaron.
- `pdf_slug` (#305): en un tema real, 7 de 31 —el núcleo fundacional—, dos de ellos libros de 500+ páginas cuyo `alcance` manda leer por índice y citar por página.
- `_NO_PUBLICADO_RE` / `_clause_class` (#452): sin la negación del lado publicado se perdían 47 de 51 salvedades de la forma más común («es el PREPRINT de arXiv …, no la versión publicada en A&A»).
- `_CLAUSULA_SEP` (#452): la clase de una salvedad la decidía una mención de la paginación de la revista 300 caracteres más adelante.
- `deciding_clause` (#462): 10 de 37 propuestas correctas se leían contradictorias porque la cláusula que decidía la clase («el PDF en disco es hoy la copia del editor») estaba 400 caracteres después de la apertura («esta vista se leyó del preprint de arXiv»), y el extracto cortaba a ~110.
- `doc_claims_on_disk` (#449): 43 salvedades en 31 notas seguían diciendo que el PDF en disco era el preprint después de que `replace_pdf` puso la copia del editor.
- `doc_claims_on_disk` / `_DOC_EN_DISCO_RE` (#449): la primera versión dio 5 hallazgos sobre 268 notas en la instancia, precisión 0/5.
- `bibcode_slugs` (#448): 3 de 31 reemplazos de una corrida dejaban un `.txt` describiendo el preprint mientras el PDF describía la copia publicada.
- `artefacto_en_otro_slug` (D-18): 33 copias duplicadas en la instancia real.
- `save_barrido` (#251): en `hd_40307`, tres entradas idénticas —misma fecha, misma query, los mismos 83 bibcodes— declaraban las tres `n_nuevos: 83`, o sea 249 hallazgos donde hubo 83.
- regla de combinación de facetas (#15): sobre el pool del chaining, exigir la faceta del eje recorta 928→254.
- `refuse_dry_run` (#507): un «preview» de cosecha dejó 5 archivos, +177 líneas.
- `theme_core` (#447): en una bóveda real, el dry-run proponía sacar 9 de 9 `extra_core` de un tema y el canon de otros dos (−45, −20), todos core por su propia faceta o por la puerta 2.
- `txt_slug` (#405): en una bóveda real, 26 de 208 reclamos de tema, a través de cinco temas.

## Narrativa de medición movida desde `lib_blocks.py` (v1.415.30, #630)

Las mediciones que vivían sólo en comentarios y docstrings de `scripts/lib_blocks.py`; el
código conserva la regla y su ancla. Por símbolo, con el ancla del caso:

- docstring del módulo (D-4/D-20): medido con ESTE módulo sobre una instancia real, población notas de entidad (28 archivos: `stars/` + `concepts/` + `queries/`; se excluyen `papers/`, y `log.md`/`index.md`, que no afirman — `log.md` solo aporta 361 pares espurios): 840 pares — 395 en ítems, 260 en párrafos, 176 en filas, 9 en blockquotes; 745 citan por su cuenta y 95 heredan (11 %). El derrame máximo de un ámbito es de 30 hijos (una tabla de keywords bajo un caption con una sola fuente). ⚠ El plan de implementación citaba 761 / 560 párrafos / 141 listas / 54 tablas / 6 blockquotes para el mismo corpus: el total es compatible (761 citas crudas ↔ 840 pares, por herencia +95 y deduplicación dentro de un bloque), el reparto por tipo no (la causa probable: aquella medición contaba una lista entera como un bloque — «141 en listas (24 bloques)»). Vale el número del código.
- `source_hash` (#403): escribiendo un `.verif.md` a mano, 117 pares «vencidos por fuente» sobre PDFs que nadie había tocado, con el mensaje apuntando al lugar equivocado («el PDF cambió desde la verificación»).
- `CONDITION_KINDS` (#221): el fan-out puebla la condición en el 89 % de los pares (medido sobre 96); ninguna de las condiciones medidas era descartable.
- `INFER_MARK` (#276): sin `[`*_~]*` la marca era ciega al énfasis markdown y el detector veía 2 de 5.
- `current_condition` (#451): en una instancia, 55 condiciones de una ronda de 425 pares nunca llegaron a su fila, una de ellas diciendo «the note contradicts itself».
- `condition_split` (#427): en una bóveda real, 41 de 957 celdas con la clase duplicada, 7 de ellas `acota` (filas resueltas que el encabezado seguía contando como pendientes).
- `condition_split` (#283): en una nota real, 74 de 88 celdas reportadas como «condición sin clase» sólo por el adorno (84 % falsos positivos).
- `replace_current_condition` (#510): el `… ⟂ —` era 6 de 6 de los hallazgos de esa categoría en una instancia.
- `locator_kinds` (#122): 11 de 114 filas de un concepto real citaban una página y vigilaban el `.txt`.
- `split_blocks` (1.38.2): sobre la ficha de HD 40307 recién sintetizada, 178 pares contra 68 reales —110 de metadata de roll-ups—, con nueve bibcodes que no aparecen en ninguna afirmación, cuatro de ellos sin `.txt`; el fan-out habría lanzado 110 subagentes a verificar filas de tabla.
- `split_blocks` (#224): una cita de 5 líneas donde invertir el sentido de la línea 67 (`uncorrelatedness is equivalent` → `is NOT equivalent`) dejaba el ancla IDÉNTICA.
- `_ADYACENTE` (#488): la forma `«…» ([[bib]], p. 4)` tenía 46 ocurrencias en 4 archivos de la bóveda, todas reportadas ambiguas; eran 3 de los 11 ambiguos de una sola nota. El caso de prosa en el hueco es el medido de 131 caracteres.
- `_ADYACENTE` (#515): sin `[\s—–-]*`, la única forma `(p. 4) ([[bib]])` de una bóveda real caía a la rama «antes» y la adueñaba un link 264 caracteres atrás.
- `_TOPE_ANTES` (#515): en una bóveda real (v1.322.0), de las 34 citas que resolvía la rama «antes», las correctas quedan a ≤89 caracteres del link y las 2 equivocadas a 264 y 311; el tope (160) se puso en el medio.
- `_pegado` (#325): sobre los seis hallazgos de «atribución equivocada» de una bóveda real, el link ganador estaba a 131, 247, 436 y 657 caracteres, cruzando prosa; eran 6 de 12 hallazgos bloqueantes.
- `quote_owner` (#316): en un hub real, 12 de 12 hallazgos «duros» de la categoría eran citas correctamente atribuidas en prosa, concentradas en cuatro líneas; un verificador advirtió que re-atribuirlas destruía la inferencia de la nota.
- `VERDICTS` (1.39.0, eliminación de `parcial`): el 2026-08-25, sobre la ficha de HD 40307, dos corridas independientes del fan-out (jueces nuevos y ciegos, 60 pares) coincidieron en el 95 % (57/60); las tres divergencias vivían en el borde `soportada`↔`parcial`, todas en la misma dirección, y `contradice` reprodujo 2/2.
- `VERDICTS_WITHOUT_SOURCE` (#223): 9 filas de un concepto real, todas correctas, bloqueaban el cierre por no declarar archivo.
- `current_verdict` / `resueltos` (#450): 5 veredictos abiertos (`soportada→contradice`) en 4 notas, dos de ellas de sesiones anteriores, bajo encabezados que decían «209 soportadas / 0 contradicen», con `lint --cierre` en rc 0.
- `resueltos` (INV-117): el 2026-08-28, `'contradise'`, `''` y `'no soportada'` (con espacio) devolvían `True`.
- `VERIF_SUBSECCIONES` (#232): de 91 condiciones pobladas, 28 declaraban una omisión de la nota, y nada en la nota decía cuáles se juzgaron no vinculantes.
- `_SUBSECTION_TEMPLATES` (#430): dos notas reales publicaban DOS conteos contradictorios en la misma línea, el segundo todo ceros.
- `subsection_split` (#430): en una bóveda real, 10 sub-secciones en 4 notas con el placeholder escrito encima del triage.
- `_subsection_prose_start` (#430, tercera vuelta): medido en vivo, la línea quedó `(inferencia de …)\`.` con el fix de v1.250.0 adentro, dos veces.
- `verif_counts` (#263): en una ficha real, 73 + 6 + 5 = 84 sobre 88 pares; las 4 que faltaban eran `no verificable por extracción` correctas.
- `verif_counts` (#274c): una nota de 8 rondas emitió 13 veredictos malos y publicó 11.
- `verif_counts` / `verif_subsection_lines` (#280): en una nota real, «las 20 marcadas `acota`» sobre una tabla que tenía 3, y «cinco inferencias» sobre seis marcas en el cuerpo (un ítem de más y uno faltante).
- `verif_summary` (#286): «9 no-soportadas» con las 9 resueltas y `lint --cierre` en 0.
- `row_key` (#434): en una bóveda real, cerrando una ronda ciega, de 20 `acota` 5 compartían el ancla con una `contextualiza` y ninguna herramienta podía marcarlas resueltas.
- `parse_verif_table` (#128/INV-117): la fila con menos celdas que el encabezado se perdía entera (medido el 2026-08-28); indexar por posición una fila corrida volvía «vencidos por edición» 18 pares (medido el 2026-08-25).
- `render_verif_table` (#284): en la reconstrucción de una ficha real, 73 de 131 filas volvieron con `anchor == ""`, todas filas acarreadas cuya `Evidencia` transcribe una tabla del paper.
- `_SPANS_ABIERTOS` / `truncate_claim` (#274b): 10 de 88 filas de una ficha real cortadas a media fórmula, las únicas 10 con `$` impar de toda la nota.
- `_SPANS_ABIERTOS` / `truncate_claim` (#566): 543 de 2996 extractos de una instancia terminaban con una `«` abierta; un extracto que ABRE con `«` (todo el prefijo un solo span) es 2 de 3004 filas medidas.
- `verdict_chain` (#274c): en una nota que corrió ocho rondas se emitieron 13 veredictos malos y 11 llegaron al bloque (mismo caso que `verif_counts`).
- `chained_verdict` (#366): en una nota de 10 rondas, 1 `contradice` en la ronda 1 → el bloque final decía 0 contradicen, sobre 62 pares huérfanos acumulados por el mismo mecanismo.
- `chained_verdict` (#522): 47 filas en 9 notas de una instancia (ya en § #522 de este archivo), siete de ellas publicando «0 contradicen».
- `second_hand_rows` (#279): en una nota real, 4 valores perdieron la marca de segunda mano, uno de ellos usado como corroboración independiente de sí mismo.
- `_REF_BRACKET_RE` / `_DESIGNACION_RE` / `quantities` (#350): referencias, tags y localizadores eran la mitad del ruido; `Gl 725 B` producía 6 de los 9 falsos positivos que quedaban tras el resto del filtro; todo cruce de un entero de dos o tres cifras fue colisión (`135 RV` contra `135 min`, `200 exposiciones` contra un período de 200 d).
- `second_hand_lifted` (#350): el disparo por paper era 398 de 462 pares, 86 % (ya en § #350 de este archivo: 399 hallazgos sobre 463 pares); con una cifra de dos significativas, la mitad de los cruces medidos en una bóveda real era colisión («4,5 años» de baseline contra «4,5 Gyr» de edad).
- `render_verif_row` (#274a): la celda con un `repr()` de lista de Python, medida en dos filas de una ficha real.
- re-anclaje (#282): sobre una ficha real en un `audit-note` completo, el subconjunto a re-verificar creció 63 → 76 → 78; en la misma pasada, de 78 pares vencidos 72 eran correcciones derivadas de la propia verificación.
- `_LOCALIZADOR_RE` (#573): los números que sólo dicen dónde (página, sección, figura…) eran la mayor parte del ruido medido en una instancia.
- `carry_needs_reverify` (#539): en una instancia, `--solo-nuevos` mandó 1 par donde las fuentes corregidas tenían 38, y la ronda ciega sobre ésas encontró una `acota` nueva.
- `carry_needs_reverify` (#554): una corrección que cambió el objeto con cobertura 0.938, y un juez ciego aprobó el objeto equivocado.
- schema del fan-out de verify (#259): al cerrar `hd_40307` (2026-08-29: 8 rondas, ~60 subagentes, el mismo prompt salvo el bibcode), la clave de la lista llegó en tres formas —`pares` (la mayoría), `veredictos` (ronda 1), `resultados` (2 archivos de la ronda 3)— y el identificador del par en dos —`ancla` (la mayoría), `n` (5 archivos de la ronda 7)—; el consumidor falló dos veces con `KeyError` antes de terminar en un lector tolerante.
- `verify_fanout_json_block` (#365): 2 incidentes de clave de más en 10 rondas, uno rebotado por la barrera DESPUÉS de pagar la lectura entera del PDF (107 290 tokens, 13 tool uses) para re-emitir el mismo veredicto.

## Narrativa de medición movida desde `lint.py` (v1.415.30, #630)

Las mediciones que vivían sólo en comentarios y docstrings de `scripts/lint.py`; el código
conserva la regla y su ancla. Por símbolo, con el ancla del caso:

- `LINK_RE` (INV-02): el 2026-08-28, `"[[ y sigo.\nEl radio vive en [[gp-kernels]]"` devolvía UN solo target multilínea y el destino real salía huérfano (bloqueante).
- `fm_error` (YAML válido no-mapa): medido el 2026-08-28; la nota evadía en silencio todos los chequeos de su tipo.
- `scope_wikilinks` (#368): 3 links en el blockquote de alcance → 3 pares → 2 `no-soportada` bloqueantes y dos lecturas completas de PDF para descubrir que la pregunta no tenía sentido.
- `gaps_bullets` (#342): medido el 2026-08-31, 2 huecos falsos en un tema y 4 en otro; los seis afirmaban que la bóveda no contestaba algo que sí contestaba, y los seis se cazaron por accidente.
- `merge_ours_driver_risk` (#390): medido en repos sintéticos el 2026-09-03 (dos clones del mismo `origin` tocando un archivo `merge=ours`).
- `STATUS_MAX_FECHADOS` / `STATUS_MAX_LINEAS` (#302): en una bóveda real, un `STATUS.md` de 537 líneas con 12 encabezados fechados.
- `_field_is_marked` (INV-128): los tres falsos limpios por substring (`e` dentro de «desactualizado», `4` dentro de `5344`) medidos el 2026-08-28.
- `vistas_en_cuerpo` (AUD-178): 6 de 908 notas de paper con bloque de verificación.
- `inventario_sin_llenar` (#72): medido el 2026-08-25, el contraste cazó un `K_d` copiado de la Tabla 2 de Mayor+2009 que la prosa del mismo paper contradice («la Tabla 2 dice 4,55»); la pasada encontró cinco inconsistencias internas de fuentes por esta vía, ninguna visible para el chequeo claim↔fuente.
- `ABSTRACT_CLAVE` (#216): el caso es el mismo abstract palabra por palabra, en otro congreso y truncado.
- `_abstract_norm` (#216): en `openalex.py` el matcheo por título resolvió 18 de 25 casos y 2 apuntaban a otro trabajo.
- `note_files` (orden estable): el golden `test_lint_golden_semilla_fija` pasaba local y fallaba en CI con un diff donde ningún hallazgo cambió, sólo su posición.
- `normalize_lists` (#71): un fuzz de tipos sobre los campos documentados encontró 32 combinaciones que volteaban el lint.
- `INFER_MARK` (INV-86): las dos fallas de la forma vieja (falso positivo bloqueante y falso negativo por paréntesis anidado) medidas el 2026-08-28 en una bóveda cuyo dominio incluye inferencia bayesiana.
- `INFER_MARK` (#276): en una ficha real, de 5 marcas de prosa 3 llevaban backticks y el detector veía 2 de 5 (no miraba el 60 % de su población).
- `check_second_hand_lifted` (#433): leída la categoría entera de a uno, 48 de 66 hallazgos seguían listados después de mirarlos todos.
- `check_second_hand_lifted` (#350): preguntar «¿este paper tiene alguna segunda mano?» daba sí en 398 de 462 pares (86 %); 6 de cada 7 avisos no accionables (la forma de #198, «2 de 3 avisos no accionables»).
- `check_identidad_duplicada` (D-19): en la instancia real, 2 trabajos con dos notas cada uno.
- `check_identidad_duplicada` (#229): una nota usó `versions[]` para decir «no son duplicados» y dejó a una de las 4 notas sin `doi` ni `arxiv_id` fuera de los dos chequeos; el lint declaraba «sobre 32 notas» mirando 31.
- `check_identidad_duplicada` (#114): el registro publicado traía `arxiv_id: null` y el del preprint el DOI DataCite, ningún campo coincidía; y en el corpus sintético dos `.txt` ilegibles sembrados daban un tercer duplicado que nadie sembró (INV-106).
- `stamped_section_diff` (#563): 1 de 17 roll-ups de una bóveda real con la fila de `Estado` movida o el encabezado mintiendo, con el lint en 0.
- `check_papers_table_stale` (#60): el roll-up Dataview reemplazado prometía 155 papers y discutía 8.
- `check_papers_table_stale` (test_escala): sin la pasada única el lint saltaba de ~2,0 a 5,9 parseos YAML por nota (techo 2,3); una pasada extra subía el ratio a ~3,0, y el doble parseo split_fm+fm_error ya se come 2,0.
- `check_papers_table_stale` (#338): 2 de 3 sujetos de una bóveda real son temas, y un paper que reclama estrella y tema con las dos tablas vacías se reportaba 1 de 2.
- `check_sintesis_no_declarada` (INV-82): 3 de 10 sujetos de una bóveda real publicaban una nota sintetizada sin su fecha.
- `check_duplicate_without_id` (#216): en `ica`, de 52 core 6 sin ningún identificador (12 % del corpus invisible para el chequeo), y ahí apareció un duplicado real con el mismo texto palabra por palabra.
- `check_ground_truth_movido` (#396): al extraerlo, el golden volvió byte-idéntico.
- `check_status_stacked` (#302): en una bóveda real, `STATUS.md` con 537 líneas, 12 encabezados fechados apilados y cuatro listas de próximos pasos, una de las cuales contradecía un estado posterior del mismo archivo.
- `check_scope_desync` (#312): 2 libros, 37 valores nuevos extraídos de capítulos que la nota declaraba fuera de alcance.
- `check_depaginated_extractions` (#436): `contrast --validar` dio 0 alteraciones sobre las cinco notas tocadas por el reemplazo.
- `check_reused_artifact_unchecked` (#297): en una bóveda real, 62 % del corpus era `eprint` y `_red.yaml` no existía.
- `check_fulltext_without_note` (#108): en una bóveda real, 10 de 30 `.txt` de un tema quedaron sin nota.
- `check_index_stale` (#237): los tres commits del `index.md` de una bóveda real eran anteriores a su instanciación.
- `check_lens_broken` (AUD-56): medido en un clon limpio con el `objective.yaml` de una instancia en 1.11.0 (`topics:` en vez de `facets:`), el lint cerraba en exit 0.
- `check_sources_provenance` (#111): en una bóveda real, los 40 papers que tenía la nueva no entraron los 40 a mano, y no había forma de saber cuáles pidió el usuario.
- `check_sources_metadata` (#353): en una bóveda real (52 fuentes), 1 autor falso por Crossref (derivado del nombre del archivo), 1 año a ±1 (online-first), 3 títulos con variantes y la primera página del PDF sin apellido o año en 14 (capítulos, preprints, `Hyv¨arinen`).
- `check_sources_metadata` (#463): `2012Naik`, cuyo registro de Crossref trae `given: Ganesh, family: R.` y perdió «Naik».
- `check_unsynthesized_by_subject` (#559): en una instancia, 12 pares (paper citado en la ficha A y reclamado por B sin cita ni escotilla) con el lint en 0; la membresía de tema sólo por `methods` era 91 de 103 pares.
- `check_no_sintetizado_citado` (#553): en una instancia, 9 pares resueltos en silencio a favor de la cita.
- `check_theme_pairs` (#558): 72 pares acumulados en 4 temas, 29 de ellos de los dos últimos ingests de estrella.
- `check_dangling_methods` (#245): resolver por `aliases` cerró 7 de 121 en una bóveda real.
- `check_verif_structure` (#232): de 91 condiciones pobladas, 28 declaraban una omisión de la nota y nada decía cuáles se juzgaron no vinculantes.
- `check_verif_structure` (#337): las tres notas de un `--cierre` con 1, 7 y 19 marcas reales recibían «19» las tres.
- `check_verif_structure` (#577): cuatro sub-secciones publicadas cortadas a mitad de frase durante un mes, con lint y `--cierre` en 0.
- `check_verif_row_pairs` (#200): 6 de 8 filas marcadas de un concepto real eran el caso del doble localizador, todas correctas.
- `check_verif_row_pairs` (#226): sobre las 99 filas de una nota real, 81 `Evidencia` y 79 `Condición` cortadas con `…` a exactamente 191 caracteres; al truncar se iba el `p. N`, así que 62 de 90 filas con `pdf:` no tenían localizador legible y el chequeo de #122 devolvía 0 (69 % de la nota).
- `check_verif_row_pairs` (#221): el fan-out puebla la condición en el 89 % de los pares; resolverlas todas daba 86 filas de `## Régimen de validez` sobre una nota de 413 líneas.
- `check_verif_row_pairs` (#427): la clase escrita dos veces en 41 de 957 celdas, 7 de ellas `acota`.
- `check_extraccion_no_declarada` (INV-83): una síntesis que salió de 8 de 42 papers sin declararlo.
- `check_gaps_scope` (#342): 6 huecos falsos en dos temas, los seis cazados por casualidad.
- `check_table_shape` (#486): 17 filas en 2 notas de 287 con la tabla partida, con el lint en rc 0, y dos condiciones `acota` dadas por resueltas apuntando a filas ilegibles.
- `check_paper_salvedades` (#253): en `hd_40307`, tras una tanda de extracción bien hecha, 12 de 17 hallazgos eran líneas del propio cosechador.
- `check_log_quotes` (#391): una entrada del `log` publicó como cita verbatim con página una frase que invierte lo que dice el paper.
- `check_note_quotes` (#516): la misma cita dos veces en la nota daba dos firmas iguales en 3 de 47 casos.
- `check_note_quotes` (#627): sobre `pairs_of` el lint miraba 2 215 citas de una bóveda real contra las 15 773 de `contrast`.
- `check_note_quotes` (#454): una cita que la fuente no dice, publicada con `lint` rc 0.
- `check_note_quotes` (#315/#317): con el `.txt` de único juez la señal era 2 de 17 en un concepto y 0 de 35 en otro.
- `check_note_quotes` (#288): de cinco hallazgos abiertos uno por uno, cuatro eran el `.txt` partiendo la cita.
- `check_note_quotes` (#318/#321): sobre 32 hits, 6 de atribución, 6 de alteración, y entre los otros 20 una cita que #315 usa como ejemplo de cita correcta.
- `check_note_quotes` (#587): cada `cita_revisada` del carril corto salía huérfana (34 de 34).
- `check_state_header` (#69): sin el recorte, el corpus sintético limpio reportaba 4 fichas que nunca habían pasado por el estampador.
- `check_paper_bibtex` (#467): 17 de 272 notas sin `bibtex`, con `bibtex_accessed` poblado en 0 de las 17.
- `check_paper_bibtex` (#400): 3 de los 7 primeros hallazgos eran el mismo título en dos marcados; otros 3 de 7 eran títulos truncados, cortados en 84, 80 y 71 caracteres.
- `check_paper_bibtex` (#459): 9 de los 10 hallazgos de `title` eran la misma cadena en dos codificaciones.
- `check_paper_bibtex` (#483): 2 de 2 drifts eran del catálogo (`2008Yang`: Crossref da el año online-first; `2006Tichavsky`: residuo SGML en el título).
- `check_bibtex_no_pegable` (#435): 60 de 62 propuestas permanentes.
- `check_bibtex_claves_repetidas` (#473): en una bóveda real, 257 `\bibitem` impresos de 259 entradas, por dos pares de notas de Hyvärinen cuyas exportaciones volvieron como `Hyv_rinen_1998` / `Hyv_rinen_2001`.
- `check_paper_pdf_link` (#380): de 10 notas fuera de contrato el lint reportaba 7 y callaba sobre 3, los tres libros del corpus; soltar también la condición `pdf_ok` pasaría la categoría de 0 a 60 sobre el corpus sintético del golden.
- `check_paper_coverage` (#268): una nota con `no_vista` declarado y motivo seguía recibiendo «conseguir el PDF» sobre una tabla VizieR, que no es un paper.
- `check_paper_coverage` (#348): el recorte se reportaba 0 veces con `thesis_links: [PCA]` y 1 con `pca`.
- `check_paper_views` (#481): la fecha sin comillas parseada como `date` en 1 de 336 vistas.
- `check_paper_views` (#270): 257 huecos sobre 79 vistas con lente declarada.
- `check_paper_views` (#395c): 13 vistas reportadas como «no contesta NINGUNO de sus 7 ejes» con los siete ahí mismo.
- `check_paper_views` (#256): 0 de 138 notas de una bóveda real alcanzaban la escotilla `no_vista`.
- `check_paper_views` (#449): 43 salvedades en 31 notas seguían diciendo «el PDF en disco es el PREPRINT» después de `replace_pdf`, con `lint` rc 0.
- `check_paper_views` (#398): 46 notas con la plantilla del stub bajo un sujeto `no_vista` durante seis días; con `if vistas:` la categoría de reclamos declarados cayó de 66 a 30 sin que las 36 restantes aparecieran en ninguna otra (INV-153).
- `check_note_links` (INV-02): en el clean-room del 2026-08-25, 117 «citas» en tau_ceti contadas sobre el texto entero, 0 de ellas en prosa.
- `prose_changed_since` (#431): en una instancia, 4 de 8 hallazgos de `check_stale_verif` eran ediciones de la sección estampada, todas del mantenimiento que el framework prescribe.
- `prose_changed_since` (#444): el backfill de #247 (`--restamp-headers`, 127 de 271 notas) disparó 4 «stale» falsos.
- `check_stale_verif` (#499): 9 de 14 notas de entidad, 1499 pares, `0` filas a mover en las nueve.
- `check_facet_boundary` (#236): `expres` entraba por «Venus Express», «Mars Express» y «expressed», `neid` por «Schneider»; 19 de 193 registros tenían la faceta sólo por ahí y, con `require: [rv]`, 4 de 32 papers vivos eran core por accidente.
- `check_theme_inherited_fq` (#351): en `ica`, 0 papers por la puerta fundacional con el `fq` heredado contra 2 sin él (incl. Comon 1994).
- `check_theme_inherited_axes` (#360): 6 de 8 facetas vacías en 12 extracciones, con los ejes del tema desparramados en `aporte`.
- `BLOQUE_MAX_CHARS` / `BLOQUE_MAX_HECHOS` (#408): sobre 672 bloques con cita de una bóveda real, mediana 390 caracteres y 2 hechos citados, p90 968 y 5, máximo 2621 y 19; los tres bloques donde nacieron los defectos al corregir estaban en el p90 o arriba (el peor, el más largo de la bóveda).
- `_COSTURA_RE` (#406): sobre 224 notas de una bóveda real, 53 hits sin filtro, 19 sacando cuantificadores, 3 sacando además preposiciones y unidad-anotación (los 3, falsos positivos revisables); el shingle repetido dio 74 falsos y 0 verdaderos.
- `_UNIDADES` (#411): el vocabulario de 1.241.0 llevó la categoría de 3 a 533 hits, 407 de ellos ruido; `mas` daba 339 hits (64 %) con milliarcsecond cero veces en el corpus, `K` 33 hits; corregido, 570 → 3 sobre 215 notas, los 3 falsos positivos que #406 aceptó.
- `_ET_AL_RE` (#594): el filtro por año lleva la categoría de 351 hits a 31 sobre 659 menciones.
- `check_page_only_locator` (#598): la pista acertó 13 de 20, y un candidato único se equivocó varias veces.
- `check_foreign_author` (#594): en la nota previa al fix marca exactamente la mención «Al Moulla et al.»; en una bóveda entera, 31 de 659 menciones, todas segunda mano legítima.
- `AGREGACION_RE` (#556): sobre 28 notas de entidad (1097 bloques de prosa), el patrón amplio dio 136 hits, mayormente afirmaciones de un solo paper; éste dio 45, mayormente agregaciones reales sin marcar.
- `source_lookup` (#220): la exención `pdf_source: eprint` cubría 45 de 49 papers de una estrella real.
- `check_paper_note` (#277): 39 de 138 notas reales sin `## Abstract`, con el lint en rc 0.
- `check_note` (test_lint_una_pasada_de_yaml): el doble parseo que el test ratcheaba, 2130 de 2132.
- `main --cierre` (#121): al cerrar un tema, el único bloqueante era de otra estrella, y hubo que auditar las categorías a ojo, una por una, para verlo.
- `check_extraccion_no_declarada` (#346): el detector apagado para 2 de los 3 sujetos de una bóveda real (los temas).
- `check_paper_pdf_link` (#48): en una instancia real el frontmatter estaba sano mientras 351 de 621 notas no tenían el link `[📄 PDF]`.

## #637 — el localizador de ESA cita, en SU numeración (v1.415.34)

Sobre la Tesis (657 notas, commit `7f97dea3`), `contrast --validar`: **32 → 11 `MAL`**, y los 26
que el validador confirmó falsos contra el PDF salen todos (18 pasan a `ok`, 8 a sin localizador o
no evaluable). De los 11 que quedan, 6 son del `log.md`, 2 piden el PDF (SPIE, desfasaje de una
hoja) y 4 son localizadores equivocados que antes aprobaba una página impresa mal leída (`p. 1996`
en Wentzell, `p. 11` en un abstract de Zhao). Población 9977 → 9972 localizadores con cita; `ok`
7586 → 7620. La numeración impresa cambia en 29 de 603 `.txt`, siempre de un número imposible
(`-6`, `0`, `29`, `1996`) o de un hueco a la hoja que imprime la página.


## #638 — una cota de NEA no entra al espejo como medición (v1.415.35)

Contra `pscomppars` en vivo (2026-11-09), los cinco casos del issue: DS Tuc A b pasa de
`mass_earth: 413.179` a `null` con `cotas: {pl_bmasse: {valor: 413.179, lim: 1}}`; AU Mic b
(`pl_msinielim=1`) y HD 40307 b/c/d (`pl_bmasselim=1`) conservan la masa elegida (8.99, 4.0, 6.6,
9.5 M⊕) y la cota queda registrada, ya fuera de la elección por consistencia. Los otros 8
planetas de esas tres estrellas, sin cambios y sin clave `cotas`. Las columnas con gemela `lim` en
`pscomppars` cubren todos los campos espejados salvo `dist_pc`.

## #639 — la copia de catálogo explica el `sin_abstract` que se queda (v1.415.36)

En la Tesis, 6 notas con `sin_abstract: true` y abstract verbatim llenado por `--fill-abstracts`
(2020AstL...46..177S, 2000NN.....13..411H, 2016Natur.536..437A, 2018Natur.563..365R,
2009JASA..104..682J, 2017EPJP..132..364C); un extractor lo emitió como salvedad `nota_estado`.
Desde v1.415.36 la copia de catálogo sale con la línea `CATALOGO_SIN_ABSTRACT` después del abstract.
Las 6 ya llenadas no tienen placeholder, así que el flag no las re-escribe: la línea se pega a mano.

## #640 — lo que la `## Vista` estampa y no afirma no es un par (v1.415.37)

Sobre la Tesis (worktree desechable de `9ca146c3`, scripts del template): 72 filas de verificación en
13 notas de paper eran de esos bloques (14 `**Ejes:**`, 14 + 14 rótulos de salvedades, 30 ejes
`_(sin datos)_`). Sólo el fix: los pares sin verificar bajan 1446 → 1236, pero las 72 filas sin
par disparan 72 huérfanas + 377 «por edición» falsas en cascada (el emparejador del lint consume
pares ajenos). Con `write_verif_sidecar --reanclar` sobre las 13 notas (13/13 ok; descarta
exactamente esas 72 y las declara): huérfanas 2 (las previas), «por edición» 0; pares vencidos
9537 → 9263, sin localizador propio 110 → 56. Lint rc 0 en los tres estados.

## #641 — lo que predica sobre la nota no es un par (v1.415.38)

Sobre una copia de la Tesis (árbol de trabajo del 2026-11-20, sin `.git`: `stale_verif` no evaluado
en los dos estados). Filas de verificación sobre líneas de salvedades o de estado: 305 estampadas
(`⚙ verificada` 301 en 90 notas: 294 `soportada`, 3 `contradice`, 3 `no-soportada`, 1 no
verificable; línea de estado 5 en 5 notas) y 664 de salvedad en prosa en 102 notas, de las que 628
`soportada` y 9 corregidas: la prosa SÍ habla de la fuente, por eso sigue siendo par (sacar el
bloque entero descartaba 964 filas). Con el fix + `write_verif_sidecar --reanclar` (98 de 116
hermanos; 18 rehúsan por pares sin fila, estado previo): 308 filas descartadas y declaradas,
`verif_sin_resolver` 14 → 5 (las 5 de prosa), pares vencidos 1236 → 1144, notas sin verificar
536 → 500. Salida de la prosa medida en `1998Cichocki`: 2 bullets pasados a `evidencia` de una
`txt_pierde` y una `nota_estado` + `--restamp-salvedades` → 2 líneas `⚙`, fuera de los pares.
«Salvedades sin la marca de #213», decidido por línea: 3 → 9 notas (las 3 con el bloque duplicado
del barrido de v1.265.2 y 3 más que la marca de otra vista tapaba).

**v1.415.39 — el emparejador fila↔par del lint.** `check_verif_row_pairs` emparejaba en una
pasada: la fila sin par exacto consumía como «movido» el par exacto de una fila posterior, y en una
nota de paper (todos los pares con el bibcode propio, #635) una huérfana arrastraba a las de atrás.
Sobre la misma copia, con el fix de pares y SIN migrar: pares vencidos 3229 con una pasada (la
Tesis midió 3101 sobre su merge) → 1452 con las exactas primero = 308 huérfanas + 1144 sin
verificar, 0 «por edición». Las 308 son las que `--reanclar` descarta. El lint pasa a usar
`lb.match_rows_to_pairs` (el emparejador de `--reanclar`), con `umbral=0` y un par sobrante del
mismo bibcode para la fila que quedó sola: mismo conteo.

## #642 — la `⚙ verificada` se re-deriva aunque la prosa difiera (v1.415.40)

Copia de la Tesis (árbol del 2026-11-20). `1994SigPr..36..287C` (decía 29 páginas, el PDF tiene 28)
y `2009Icar..201..504M` (64 / 63): `--restamp-salvedades --paper` rehusaba por 3 y 1 salvedades en
prosa que difieren del JSON; ahora saca la línea vieja (1 línea menos en cada nota, avisada como
«DEJARON de estarlo») y deja la prosa verbatim. Barrido de todos los slugs, v1.415.39 → v1.415.40:
notas tocadas 61 → 98, rehusadas 151 → 114; en 38 se refrescó sólo el bloque `⚙`. El diff entre
los dos barridos (32 archivos, +41/−28) es sólo de líneas `- ⚙ verificada`, un rótulo de bloque y
dos líneas en blanco: ninguna línea de prosa.

## #643 — el punto de una abreviatura no cierra la cláusula (v1.415.41)

Copia de la Tesis (árbol del 2026-11-20), `--propose-pdf-leido` y `doc_claims_on_disk` sobre las
652 notas de paper. Propuestas 79 → 81: las 2 nuevas (`2009A&A...493..639M`, `2023A&A...675A.168M`)
proponen `publisher` y coinciden con el `pdf_source` de la nota. Extractos cortados en una
abreviatura («Figs.», «pp.», «p.», «Ann.», «Annu.»): 8 → 0. Afirmaciones sobre el disco 155 → 153:
+1 correcta y −3, las tres en líneas `⚙ verificada` de `pdf_leido` cuya `evidencia` dice «…PREPRINT
(…, p. 1) mientras que el bibcode es el publicado»: salían `preprint` porque el corte en «p.»
separaba las dos mitades; enteras nombran las dos clases y salen ambiguas. Coinciden con el disco y
las re-deriva el cosechador (#642). Probado y descartado: anclar también «en disco está el …» las
recupera pero sube las afirmaciones a 737 (todas las líneas `⚙` de `pdf_leido`).

## #645 — sin PDF en disco, `pdf_leido` no se verifica (v1.415.42)

Reportado por la Tesis (2026-11-20): 1 de 437 notas con la línea `⚙ verificada: en disco está el …`
no tiene PDF bajo ningún slug (`2023A&A...674A..10H`, `--drop-core` del 2026-09-25); `pdf_source`
sobrevive al archivo (#230) y `doc_on_disk` lo tomaba por testigo. Copia de la Tesis, con el fix:
`--restamp-salvedades --paper` deja la línea en «no evaluable: … no hay PDF en disco», al lado de
la de `pdf_paginas`; el lint entero sale idéntico con y sin el fix, y `--propose-pdf-leido` no
cambia (ya salteaba la nota sin PDF).

## #646 — el par que un fix reescribió se re-verifica, tenga el veredicto que tenga (v1.415.43)

Reportado por la Tesis (ronda del 2026-11-20): tras `apply_fixes` sobre 55 notas de paper y 3
conceptos, `--solo-nuevos` dejó **263 anclas corregidas** sin re-juzgar —filas `soportada` cuyo
extracto seguía cubriendo el bloque—; re-verificadas a ciegas con `--anclas`: 272 pares, **12
`acota` y 16 localizadores mal**, 0 `contradice`. `carry_needs_reverify` decide por la fila, y la
fila `soportada` no guarda que el juez pidió corregir (localizador, completitud, `nota`): el dato
vive en el directorio de fixes. `--fixes <dir>` (`reverify_subset`, `verify_fanout --solo-nuevos`)
manda a re-verificar el par (bloque del `nuevo`, fuente del fix); el vecino de otra fuente en el
mismo bloque se sigue re-anclando (#282). Sin medir sobre la instancia: lo mide el validador.

**Reapertura (v1.415.47).** El validador midió dos formas de fix cuyo `bibcode` no es fuente de
ningún par del bloque: el corrector escrito a mano con el slug de la nota (130 de 869 JSON en
`build/`) y el `retira`, que lleva el bibcode que SALE (25 fixes en 16 archivos; caso
2001LevineDomany L175: el par que quedaba salía re-anclable y el fix «sin par»). Ahora el fix habla
por todos los pares del bloque, como `_fusionados`; «sin par» queda para el `nuevo` ausente.

## #647 — referencia transcripta con la página de la lista propia (v1.415.44)

Copia de la Tesis en `4a727d61` (antes de corregir), con los scripts nuevos: `ref_pagina_propia`
da **5 hits en 3 notas, los 5 reales** (1999ITNN [7], [19], [24]; 2002ITBE [33]; 2014spsi [5]),
igual que el reporte. Sobre `be7c38a5` (corregida): 0. La primera versión de la regex daba 9 falsos
en `295aa061` (cita autor-año «…», Saar & Donahue 1997, p. N; la forma correcta `(lista de
referencias, p. N)`; prosa con `p. N` entre paréntesis): se excluyen `et al.`, `&`, `;`, `(`/`)` y
`p.`/`pp.` dentro del venue, y quedan en 0. Origen de los 5: la relocalización global del
2026-09-20 (`5395eccd`, v1.291.0) reescribió `pp. 287–314, 1994` → `p. 634`; el atribuidor actual
(`adjacent_locators`, `page_locators_after`) no toma esas `pp.` como localizador del título, así
que ningún escritor de hoy lo repite.

## #648 — vista que compara con el corpus (v1.415.45)

Copia de la Tesis con los scripts nuevos. En `295aa061` (2026-11-21, antes del triage de la
ronda): `vista_comparativa` da **22 hits en 17 notas, 20 reales** (frase: 16; `[[X]]` posterior o
sin su autor en el `.txt`: 6). Falsos: dos «las otras fuentes» de BSS (señales, no papers); el
aviso «No se compara acá con ninguna otra fuente» se excluye (era el tercero). En `be7c38a5`, ya
corregida: 3 (las dos de BSS y `[[2004Himberg]]` en la vista de Levine–Domany, real: habla de un
paper posterior). El reporte medía 43 hits con otra lista de frases; no se reprodujo su lista. La
señal (c) —alias de método ausente del `.txt`— queda afuera (~50 % real según el reporte).

## #649 — `unverified` y la familia del bloque declaran la población que recorren (v1.415.46)

Desde #635 las notas de paper deben verificación y llevan bloque, y trece categorías seguían
declarando `entidades`. Copia de la Tesis en `be7c38a5`: las doce que recorren `anchor_notes`
pasan de «sobre 46 notas de entidad» a **«sobre 233 notas con bloque de verificación»**, y
`unverified` a las notas que deben verificación (fichas, conceptos, queries y papers). Los conteos
de hallazgos no cambian; en el golden sintético, «sobre 29» pasa a «sobre 0» (ninguna nota con
bloque) y a «sobre 86».

## #650 — tres MAL falsos de `contrast --validar` (v1.415.48)

Copia de la Tesis en `be7c38a5`, `contrast --validar` sin slug: **9 → 6 MAL**, y salen exactamente
los tres del issue — A: 2011PLoSO L155 (re-cita abreviada `«Since the other…»: p. 1` en la celda
vecina), B: 2023AnRSA L200 (`pp. 13 (…) y 33 (…)`), C: 2016spsi L147 (IEEE sin ToUnicode: el `1`
de una ecuación y un `2` daban «p. 2» a un paper impreso 4363–4367; ahora la hoja queda sin
número). Ningún MAL nuevo; `FUERA DE ALCANCE` +2 (las segundas páginas que ahora se leen). Lint
completo de la misma copia: todas las categorías iguales. La regla C reusa la racha de
`PAGE_OFFSET_MIN` hojas: un libro que reinicia la numeración por capítulo (#492) la tiene.

## #651 — la `acota` sin resolver se lista (v1.415.49)

Copia de la Tesis en `295aa061` (2026-11-21, la medición del issue): `acota_abierta` da **8 sobre
16 294 filas con condición** — las 5 del issue (`ica` ×2, `icasso`, la query de blanqueo ×2), el caso
2017ApJ...846...59D, y las 2 encadenadas de 2008A&A...479..277B, que son **abiertas de verdad**: la
celda es `acota→resuelta: bloque · <vieja> ⟂ acota: <nueva>`, una ronda posterior re-encontró la
condición y rige el último eslabón (#451); el lector no se equivoca. En `be7c38a5` da 0 (el
validador ya las había resuelto a mano). Con `--cierre <slug>` bloquea la del sujeto.

## #652 — la página de la re-cita en la celda vecina es de la cita (v1.415.50)

Copia de la Tesis en `d6d75836`, veredicto por cita de `contrast --validar` sin slug (16 288
citas), v1.415.49 contra v1.415.50: **ok +5, no evaluable +1, MAL =6, sin localizador −6**; ningún
otro veredicto cambia. Entran las dos de la observación de #650: 2011PLoSO L155 (`«Since the
other…»: p. 1` → ok) y 2024MNRAS.535.2562C L226 (`(«if some components…») en p. 2572` → no
evaluable: la hoja no tiene número legible), más cuatro `«…» en p. N` que ya estaban escritas así.
Dos borradores más anchos fabricaron MAL y se descartaron: el `)` y el `en` aceptados sin más
tomaban el número del ítem siguiente (`p. 293 («A»), p. 303 («B»)`) y el de la oración siguiente
(`«A» En p. 3 (261): «B»`); y la re-cita sin la restricción a su celda le prestaba a la cita el
número de la columna siguiente (un título de sección entre comillas, subcadena de la cita).

## #653 — nada se declara verificado sin re-chequear: fix que parte un bloque, `--reanclar` tras un fix, ronda parcial con par nuevo (v1.415.51)

Copia de la Tesis en `8f30d752` (v1.415.50), con los directorios de fixes de su `build/` (sólo
lectura). **Fix que parte un bloque (AUD-652):** 58 de 4877 fixes de reemplazo (869 JSON) llevan
`nuevo` lista, en 29 directorios; `touched_pairs` los salteaba sin nombrarlos. `reverify_subset
--fixes` sobre los 27 pares (directorio, nota) cuyo `nuevo` sigue en una nota: re-anclables 12 254 =,
a re-verificar 0 =, «sin par» 47 → 51 — las cuatro partidas cuyo bloque ya cambió después ahora se
nombran en vez de perderse; ningún par se mueve porque esas notas ya se re-verificaron. **`--reanclar`
(AUD-665):** pasa a partir con `reverify_subset.classify`; sin `--fixes`, `--reanclar --dry-run`
sobre las 233 notas con hermano da el mismo resultado nota por nota antes y después (233 ok, 0
re-ancladas). **Ronda parcial (AUD-653):** 0 de 233 notas tienen hoy un par sin fila, así que el
camino está latente en la instancia; lo cubre el repro de la auditoría como test.

## #654 — el cosechador no borra lo que no entiende ni re-escribe lo refutado (v1.415.52)

Copia de la Tesis en `8f30d752`, v1.415.50 contra v1.415.52. Sin cambio medible, porque las tres
formas que dispararían el defecto tienen población 0 ahí: entradas no-mapa en `vistas[]`,
`no_vista` y `versions[]`: 0 (el lint las bloquea); `_refutado`: 1 entrada, sin `$`, `|` ni `\`;
continuaciones sangradas dentro de un bloque de salvedades: 0. Las 77 salvedades `nota_estado`
dan el mismo veredicto con las dos versiones, y `contrast --validar` sin slug sale byte-idéntico
(rc 0). Las cuatro defensas son latentes y quedan fijadas por test (AUD-644/645/646/655, repros
de la auditoría 2026-12-04). AUD-675: con el assert de que los casos de `test_611` se parten, el
mutante `conclusions_owed → False` muere (antes sobrevivía) y `→ True` sigue muriendo; `mutar.py
--dirigida harvest_views` mata todas. El barrido de portadores sumó `versions[]` de
`--rename-paper` (los dos caminos podaban el alias escrito como string, que `alias_bibcodes` lee).

## #655 — una regla de localizador: escritor y gate ubican la cita igual (v1.415.53)

Copia de la Tesis en `eafb6a4b`, v1.415.50 contra v1.415.53. **AUD-651** (`quote_position`: la
cita se ubica como «…» cuyo contenido ES la cita, en el gate, en `repaginate` y en `quote_owner`):
`repaginate.items` sobre 962 extracciones (36 949 ítems), **idéntico**; por cita, dueño y
localizadores sobre 26 276 citas (largas y cortas) de `vault/wiki/`: **6 cambian, las 6 bien** —tres
citas cortas de notas de paper que tomaban la posición de una larga que las contiene
(`«magnetic activity»` gana su `(p. 4, Fig. 5)`; `«we observed»` y `«closely follows»` pierden la
`p. 13`/`p. 33` de la larga) y tres menciones del `log` (exento). La cabeza de una cita anterior
también engañaba al `«`+cita del gate: `None` donde la cita tiene su `(p. 7)`. `contrast --validar`:
salida idéntica, rc 0. **AUD-661** (`STRUCTURAL_WORDS`, una lista; `_LOCALIZADOR_RE` sale con el
mismo patrón): `localizador_solo_pagina` **334 → 336** —entran dos `(p. 147)` sobre 2018PhDT cuya
extracción dice `cap. 5, p. 147` (`capítulo` ya contaba, la abreviatura no)— y una pista suma
`Algorithm 1`; ninguna sale. El resto del lint, igual. **AUD-654** (`own_page_range`: el conteo del
PDF trasladado por `printed_page_offset`; sin numeración impresa, no evaluable): 0 candidatos en
HEAD; en `4a727d61` los 5 reales de #647, iguales (los 5 por Crossref: el respaldo nunca juzgó).
Contra los 239 papers con `pages` declaradas, el respaldo coincide en 168 (+3 a ±2), no deriva rango
en 16 y de los 52 que
difieren, 42 son PDF preprint numerado desde 1 (el respaldo describe el documento en disco) y 10
otros (suplementos de Nature/Science numerados aparte, portada sin número).

## #656 — la extracción como testigo en la vista de paper; qué es un par (v1.415.54)

Copia de la Tesis en `eafb6a4b` (PDFs sin bajar: `GIT_LFS_SKIP_SMUDGE`, así que los pares vencen
«por fuente» igual en los dos estados), v1.415.50 contra v1.415.54. `contrast --validar` sobre
16 303 citas: «sólo respaldadas por la extracción» **316 → 197**. Las 119 que salen son
exactamente los `txt_acusa` de notas de paper, y su mensaje pasa de «la extracción dice» a «la nota
dice». Los 8 `txt_acusa` de fichas y conceptos no cambian. `alteradas` 0, `copiadas` 2723 y
`discrepan` 2851 quedan igual. En el lint ningún conteo cambia: 111 mensajes de `cita_txt_discrepa`
pasan a «la nota dice»; los otros 8 los exime el lint por `.txt` OCR (#220).
`INV-170`/`INV-171` enuncian conducta vigente y no cambian ningún veredicto. La consecuencia de
INV-170 es la que se midió en #635 (pares de `papers/` 0 → 31 263, `--cierre` global rc 0 → 1) y
el usuario la aceptó (decisión A, 2026-11-08).

## #657 — los comandos que se mandan corren: carátula en `pdf:` local, `replace_pdf` y sus argumentos (v1.415.55)

Copia de la Tesis en `8f30d752`, scripts v1.415.50 contra v1.415.55. **AUD-648:** de los 73
`sources[].pdf` de `themes.yaml`, 71 legibles (2 rutas ya no existen) y **0** con carátula: la
compuerta nueva del carril local no frena ninguna re-corrida existente. `lint.py`: rc 0 y las 165
categorías idénticas en los dos lados (`pdf_con_caratula` = 0; sólo cambian las fechas de los
snippets, la corrida cruzó la medianoche). **AUD-649:** `replace_pdf.py 2007A&A...469L..43U <pdf> --source eprint --reason …
--slug gj_581 --sha-anterior deadbeef00 --dry-run` daba rc 0 y «PDF reemplazado en 1 slug(s)»
con los dos argumentos ignorados; ahora rc 2 nombrando `--sha-anterior`, y sin él, `--slug`
(«ya tiene en gj_581: esto es un reemplazo»); `--backfill` con el PDF, rc 2. **AUD-669:** el mismo
dry-run decía «re-extraídos», «marcadas», «re-derivar» y «anotá … y commiteá»; ahora «a reemplazar»,
«a re-extraer», «a marcar», el alcance (8 pares en 2 notas) y «no se escribió nada»; árbol de la
copia intacto. **Al medir apareció un portador más:** los comandos del reporte salían con el
bibcode sin comillas (`--paper 2007A&A...469L..43U`, `--fuentes …`, y la nota
`2008A&A...479..277B.md`): el shell corta en el `&` y manda el resto al fondo. Ahora van con
`shlex.quote`. Queda fuera (otro módulo, misma familia): ~7 comandos impresos por `lint.py` con
`{stem}`/`{bib}` sin comillas.

## #658 — el contrato y los catálogos dicen lo que el lint y los escritores hacen (v1.415.56)

Sin cambio de comportamiento: `lint.py` cambia sólo el texto del `--help` de `--cierre` y cuatro
docstrings (marcas `@inv`), así que no se midió sobre la instancia. Lo medido es la red, sobre el
template (`lint.collect()`: 165 categorías, 35 `SEV_BLOQUEANTE`, 6 `SEV_CIERRE`). **AUD-491 (3.ª
vez):** de los cuatro portadores de la lista de `SEV_CIERRE`, tres estaban mal antes del fix: el
help (decía «seis», nombraba cinco por descripción y ninguna clave), el Apéndice A («cinco», sin
`acota_abierta` ni `stale_pairs`) y `CLAUDE.md` (nombraba seis, tres sin clave). `docs/lint.md` era
el único al día. **AUD-637:** el Apéndice A no nombraba ninguna de las 35 bloqueantes por clave, y la
lista omitía `bad_decision_value` (#636) —`not_evaluated` vivía en su propio párrafo y
`alias_con_nota` dentro de «duplicado por identidad (D-19/#229)»—; ahora las 35 llevan su clave y
el test las cruza en las dos direcciones. **AUD-658:** el mapa de INV-164 cruzaba sólo
`SEV_BLOQUEANTE`; con las de cierre adentro, el test rompió con las 6 sin fila (no sólo
`acota_abierta`). Las cinco que ya tenían invariante en la prosa (D-2) se mapean ahí, y
`acota_abierta` amplía INV-79. Los huecos de AUD-662/659/576 amplían invariantes vigentes (INV-155,
INV-86, INV-161, INV-137), con el test que ya los medía: ningún ID nuevo.

## #659 — la doc y la ayuda dicen lo que hace el código (v1.415.57)

Copia de la Tesis en `4589e7b4` (scripts v1.415.55) contra v1.415.57. **AUD-296:** 20 `.txt` de la
bóveda llevan el header OCR viejo («citable CON SALVEDAD … la cita textual vale para prosa»); nada
lo lee salvo la marca de la primera línea, por prefijo (`make_notes`, `backfill_scanned_mark`, el
reintento por OCR), así que siguen reconocidos como OCR y no se reescriben (`raw/`). Los nuevos
salen con «indice con salvedad (se cita del PDF)»; la referencia de verify lo dice. **AUD-650:**
0 encabezados `## <estampada>-…`/`## <estampada>_…` en la bóveda: la regla compartida no mueve
ningún conteo. **Comandos con `&`:** el test nuevo recorre las f-strings de `scripts/` y listó 54
interpolaciones de un dato (bibcode, stem, clave, ruta) sin `shlex.quote` en 13 módulos —30 en
`lint.py`, no ~7—; `strip_cover_command` tampoco citaba las rutas. En la Tesis, el reporte del lint
traía 73 comandos con un bibcode de A&A pelado (36 `replace_pdf.py`, 36 `--acepta-preprint`, 1
`repaginate.py`): ahora salen entre comillas y son las únicas 37 líneas que cambian. `lint.py` rc 0
y las 165 categorías idénticas en los dos lados; `contrast.py --validar` rc 0. Los slugs quedan sin
citar (claves de config, sin `&` por convención).

## #660 — tests que no pueden fallar o que describen migradores borrados (v1.415.58)

Sólo tests y `tests/README.md`: no cambia lo que un script escribe, así que no se midió en la
instancia. Mutación a mano, antes → después, contra el test nombrado: **AUD-672** (guarda AUD-535
`if args.fecha and args.refutar:` → `if False:`): `[modo0]` vivía —`--migrate-verdict-chain` lo
borró #624 y argparse salía 2 con `--fecha` en la línea de usage— y sólo `[modo1]` moría. El caso
borrado no tiene reemplazo vivo (los otros modos honran `--fecha`; el flag retirado lo cuida
`test_docs_ejecutables`): queda un test, que lee el error por su texto y muere con `DID NOT RAISE`.
**AUD-673** (`verify_fanout.write_round`, la mitad `.txt` de la guarda neutralizada): vivía →
muere con `['2020A', '2021B'] == ['2021B']`; el test corre ahora las dos fuentes con uno solo de
los dos archivos, y la mitad PDF también muere. **AUD-674** (población de `schema_retirado`
`0 * (…)` y sin `_n_registros`): vivía → muere; el test siembra una nota de cada población y ata
el `3` y el desglose. **AUD-636/676/677**: 4 filas de `tests/README.md`, 9 cabeceras (5
reescritas, 4 borradas por vacías), el docstring de `--sync-mirror` que citaba `--migrate-disputes`
como contrato y el nombre del test del ciclo de `test_upgrade.py`, más el gemelo de tier 2
(`test_idempotencia_ciclo_de_estampadores_…`), que nadie había listado. Portadores por `grep`
(`carriers.py` no mira `tests/`): flags retirados en argv, `>= 0` sobre conteos y cabeceras con
«migr» → ningún otro. La guarda gemela de `check_verify_fanout.verdict_errors` muere en la suite
(por `test_write_verif_sidecar`), no en su propio archivo.

## #661 — un fix no se arrastra en la ronda acotada; una sola «fuente sin archivo»; el test de comillas ve `print` y `+` (v1.415.59)

AUD-682, reproducido antes de arreglar: una ronda `--from` acotada que no juzga un par reescrito
por un fix lo re-anclaba por cobertura con el veredicto viejo, y como el lint compara contra la
fecha `· ronda parcial`, la afirmación corregida quedaba como verificada. Ahora `--fixes` también
vale con `--from` (el mismo flag, sin agregar ninguno): la fila de ese par queda como estaba y el
lint la da vencida. La regla está en `carry_needs_reverify(…, touched)`, que usan los tres caminos.
En una copia de la Tesis (`51f79373`, v1.415.58): la partición de `reverify_subset.classify` en 233
notas con hermano, sin `--fixes` y con cada uno de los 171 pares (dir de fixes, nota) que tocan
algún par, da **idéntica** antes y después (404 particiones).
AUD-689: antes del fix, con `mutar --guardas` sobre `verdict_errors` sobrevivían las tres guardas
#595 con sus propios tests, y la mitad `.txt` mutada a mano (`… and True`) pasaba
`test_check_verify_fanout.py`. Ahora la condición es una sola (`check_verify_fanout.source_unreadable`,
la importa `verify_fanout`), las 11 guardas mueren y la mutación a mano también.
AUD-688: el detector ahora ve las cadenas con `+` y los `print` con varios argumentos. Sobre
`scripts/` no encontró ningún dato sin `shlex.quote`; con la regex cambiada a `slug` sí ve las
concatenaciones `+ slug` de `triage.py`, o sea que lee código real.

## #662 — una sola definición del bloque de salvedades y el escalar suelto no se pierde (v1.415.60)

Reproducidos los dos antes de arreglar (tests rojos). **AUD-683:** con un bullet de salvedad
partido en dos líneas, `restamp_salvedades` rehusaba («prosa que no escribió el cosechador»):
`salvedades_span` tenía su propia regla (bullets o blanco). Ahora acepta lo que `lb.in_caveats`
llama bloque, y la guarda de #453 compara cada bullet con su continuación (`_bullet_groups`): sin
eso, aceptar la continuación la perdía al re-renderizar cuando agregaba algo a mano. **AUD-684:**
`vistas: "texto"` pasaba por `as_list` como `[]` y `upsert_view` escribía sólo la vista nueva;
igual `versions` en `--rename-paper` y `busquedas` en `save_busqueda`. `cfg.as_entries` (lista →
ella, `None` → `[]`, otro → `[v]`) es lo que leen `append_entry` y esos escritores: el escalar
queda como primera entrada y el lint lo sigue bloqueando. Se eligió conservar (no rehusar) por
coherencia con #654. Tesis (copia de `51f79373`, v1.415.58 contra v1.415.60): población 0 de las
dos formas (0 escalares en `vistas`/`versions` sobre 930 notas; 0 continuaciones sangradas en
bloques de salvedades) y `--restamp-salvedades --dry-run` sobre los 37 slugs sale idéntico
(951 revisadas, 899 tocadas, 25 rehusadas; las «tocadas» son artefacto de la copia sin LFS:
`pdfinfo` no lee el puntero y la `⚙ pdf_paginas` sale no evaluable). Defensas latentes, fijadas por test.

## #663 — una regla de localizador, también para `quantities`, `repaginate` y el acusador (v1.415.61)

Copia de la Tesis en `51f79373` (scripts idénticos a v1.415.58) contra v1.415.61. **AUD-685**
(`_LOCATOR_RE` se arma con `STRUCTURAL_WORDS` + lo que no es lugar estructural): `quantities` sobre
cada línea de `vault/wiki/` (49 037 con alguna cantidad) **pierde 6492 números en 5452 líneas y no
gana ninguno**; por la palabra que los come: 6357 tras `§`, 741 `Sección`, y `Remark`/`Proposición`/
`Definition`/`Corollary`/`Sect. A1`… — todos lugares, ninguno un valor (muestra de 40 a mano). Aguas
abajo: `proposals` «segunda mano que B no muestra» 110 → 108 (la fila que sale tenía como única
cantidad `§3.4.1`; 930 → 933 no evaluables), lint igual en `segunda_mano`. **AUD-686** (`items` no
emite la cita repetida; `_replace_locator` la ubica con `quote_position` desde el principio):
reproducido —`aporte#2` cargaba la `p. 3` de la primera, `apply` lo rehusaba con «alguien lo
corrigió a mano» y la `p. 7` ya era el suelto `@1`—; en la Tesis `repaginate.items` sobre 962
extracciones (36 949 ítems), **idéntico** (0 casos). **AUD-687** (matemática sin `$…$`): los del
reporte eran ζ/σ/β/ε donde la capa de texto lee `c`, `/3`, `ò` o nada; la clase es mayor: el lint
lista **111 → 67** colas de `txt_acusa` y `contrast --validar` **128 → 81** «con el `.txt` en
contra»; las 44 colas que salen arrancan todas en un símbolo (`≲`, `∼`/`~`, `<`, `=`, `≫`, `×`, una
griega) que el `.txt` rinde distinto (`¼` por `=`, `v0:05` por `<0.05`, `∼` por `~`), ninguna en una
palabra cambiada. Caen donde caían sin acusar: 42 vistas a «no evaluable», 4 a «no está en el
`.txt`», 1 a «la fuente sí la dice, el `.txt` la parte». `0` alteradas, rc 0, igual que antes.


## #660 (cont.) — el test que leía el `stars.yaml` real (v1.415.62)

Lo midió la Tesis al validar v1.415.58: `test_declared_pdf_sources_junta_lo_declarado_…` parcheaba
`load_themes` pero no `load_stars`, y `config_items` lee también el `extra_core` de estrellas
(#479): en la instancia levantaba un `extra_core` con `pdf_source: eprint` y el dict salía con una
clave de más (en el template pasaba porque la semilla no declara `pdf_source`). Barrido de los
tests que parchean `load_themes` sin `load_stars`: dos; el otro (`test_discover::test_preview_theme_slug_desconocido`)
no pasa por `config_items`.

## #664 — el Apéndice A de `operacion.md` se borra (v1.415.63)

Revisión previa en 4 tramos (553–902, 903–1425, 1426–2002, 2003–2433): 207 bloques, 186 líneas
editadas después del corte (`60b9b3e`) en ~40 commits. Una sola pieza vivía sólo ahí: el `caso` y
la fecha del «Hallazgo para la bóveda» (#599), mudados a `CLAUDE.md` § Frontera dura. Obsoletos
encontrados en el apéndice: 8 (ancla de fuente sobre el `.txt`, `triage --migrate`,
`classify_offline`, confirmar con `grep` en vez del PDF, entre otros). `operacion.md`: 2433 → 551
líneas.

## #665 — `appearance.json` sale del índice (v1.415.64)

Lo midió la Tesis: Obsidian reescribe `vault/.obsidian/appearance.json` (`{"showRibbon": true}`,
el default) con la app abierta, y `git checkout` no lo deja limpio. De los 5 archivos versionados
de `vault/.obsidian/`, sólo ése es por-persona (era `{}` en el template). El comentario del
`.gitignore` listaba además como commiteados `plugins/`, `snippets/`, `themes/` y `hotkeys.json`:
`plugins/` ya estaba ignorado y los otros tres no existen; ahora lista los cuatro reales.

## #666 — dos modos o un modificador sin su modo rehúsan (v1.415.65)

Reproducido en la copia del template (test paramétrico `test_666_…`, 30 casos): en HEAD, 22 de los
24 que corren sin red ni mutación salían por la cascada (corría el primer modo, o el modificador no
hacía nada) y sólo 2 rehusaban (los chequeos a mano de `triage --drop/--drop-source` y
`check_retractions --paper/--slug`, que ahora son grupos de argparse). Portadores
(`carriers.py --propose lib_config.refuse_unhonored --patron 'parse_args\('`): 35 `main` con
argparse; con el mismo defecto, además de los tres del issue: `contrast` (`--validar/--preflight/
--parafrasis` y los modificadores del listado), `discover` (4 modos), `repaginate` (`--list/--out/
--apply`), `fetch_web` (campos de la nota con `--no-note`), `sweep_external` (`--yes` con
`--bibcodes`), `fetch_bibtex` (`--paper` con `--slug`), `tools/carriers.py` y `tools/mutar.py`.
Los bloques a mano de `write_verif_sidecar`, `query_ads` ×2, `replace_pdf`, `verify_fanout` y
`make_notes` pasan por `cfg.refuse_unhonored`; se quedan el chequeo de `--resolver/--reclasificar`
(modo combinado) y el de `--dry-run` + slug de `make_notes`. Cambio de forma: los rechazos de
`replace_pdf` que no leen disco salen ahora por el exit 2 de argparse (stderr), no por `return 2`.
Ningún escritor cambia lo que escribe: no se midió en la Tesis.
## #667 — el lint lee cada archivo de config una vez por corrida (v1.415.66)

Copia desechable de la Tesis en `cd957946` (`vault/raw/pdfs` como symlink de sólo lectura a la
Tesis, para que lo que hashea el PDF no salga falseado), `python scripts/lint.py` entero: **299,8 s
→ 112,2 s**, rc 0 → 0. El reporte es **idéntico línea por línea** salvo una: la población de
`corrections` pasa de «699 notas de `vault/wiki/`» a «653 notas de `papers/`» (INV-40: la produce
`check_paper_retractions`, que sólo corre sobre notas de paper). ⚠ La corrida «después» compartió
la máquina con la suite: el tiempo es una cota superior.

En el `toy_vault`, una corrida de `collect` parseaba `themes.yaml` 47 veces, `stars.yaml` 25,
`objective.yaml` 12 y el registro 8; ahora 1 cada uno (`_parse_config` dentro de
`config_read_once`, que `collect` activa como decorador). Cada llamador recibe una copia y el error
de lectura le llega a cada consumidor. En el mismo cambio: `lint.prose_links` (una definición de
«la nota del sujeto cita este paper», antes cuatro), los tres chequeos del inventario y del régimen
filtran lo que `collect` ya leyó (`entity_texts`, con la misma profundidad `CONCEPTS/*/*.md`), cada
hermano `.verif.md` se parsea una vez (antes seis), `lb.body_and_offset` (antes `_cuerpo`) reemplaza
cuatro copias del idioma cuerpo/offset y sale el retorno muerto `vista_solo_abstract` de
`check_paper_reading_aids`. El mensaje de un registro con YAML roto nombra ahora el archivo en vez de
`<unicode string>`.

## #668 — el test de vocabularios cerrados importa `DISPUTE_SOURCES` (v1.415.67)

Medido por el validador contra la Tesis: tier 1+2 de poblada, 1 falla en 77 —
`test_vocabularios_cerrados_en_todo_el_corpus` rechazaba las 5 posiciones `source: nea` de
`tau_ceti`, válidas desde D-2—. El test tenía su propia copia `{ground_truth}`, anterior a D-2;
ahora usa `lint.DISPUTE_SOURCES`. Sale además su chequeo de `bearing` (schema retirado: el lint
bloquea cualquier `bearing:`). `relevance`/`confidence`/`status` de planeta no tienen otra
definición en `scripts/`.

## #669 — el estado actual del schema es el único: sale `schema_retirado` (v1.415.68)

Copia desechable de la Tesis (`916fe591`) con los `scripts/` de antes y de después, `python
scripts/lint.py` entero, rc 0 → 0. El reporte es **idéntico** salvo cinco títulos que dan 0 y se
van —`Schema retirado`, la plantilla vieja de `## Vista`, `status` / `decisiones[].decision` /
`role` fuera de vocabulario— y un título que entra, `Valor fuera de un vocabulario CERRADO` (0),
con la población compuesta (653 papers · 46 de entidad · 37 registros: «y `build/`» sale con
`triage.json`).

Salen las siete filas de `RETIRED_SCHEMAS` sin camino vivo que las produzca, la tabla misma,
`retired_migrator_recipe`/`RETIRED_MIGRATORS_TAG`, la plantilla vieja del stub y su detector, y el
detector de `bearing` (decisión 7). Las cuatro guardas se mudan: `no_sintetizado` escalar →
`fm_broken`; `planets[].disputes[]` → `bad_disputes` (cualquier forma, un motivo por nota); el
hermano sin `Ancla`/`Hash fuente` → par nota↔hermano (bloqueante). `bad_roles`/`bad_status`/
`bad_decision_value` se funden en `vocabulario_cerrado`, cada hallazgo con `[campo · población]`.

⚠ **Declarado: `## Extracción (LLM)` sin `vistas[]` deja de bloquear** y pasa a backlog
(`reclamo_sin_vista`). Para que esa red exista se saca el recorte `if "vistas" in fm:`, que salteaba
el reclamo de la nota sin la clave (INV-153): en la Tesis, 192 notas no tienen la clave y ninguna
tiene reclamo, así que el efecto es 0. En el corpus sintético de poblada, cuyos papers nacen sin
`vistas`, el golden pasa de 0 a 69 reclamos sin vista (backlog), declarados como ruido deliberado
en `test_conteos_exactos`: el silencio anterior era el recorte.

## #670 — salen los tres lectores tolerantes residuales (v1.415.69)

Lote de borrado (INV-13; decisión 2026-12-06: el estado actual es el único posible). Población en
la Tesis, las tres formas en **0**: 0 de 39 registros con `busqueda:`, ningún `build/verify_bench/bench.json`
(ni en el template ni en la Tesis), `objective.yaml` sin `topics:`. Salen el plegado de `busqueda:`
en `cfg.save_busqueda`, `bench_verify.legacy_bench_path` con sus dos ramas (el `@inv INV-75` pasa
al reporte atado a su condición) y la pista `topics:` del mensaje de `lente_rota` (el chequeo de
lente vacía, INV-150, queda). Ningún reporte del lint sobre la Tesis cambia: no se midió aparte.

## #673 — salen las perillas que mienten o sobran (v1.415.74)

Copia de la Tesis en `753042ff`: `write_verif_sidecar --restamp-section --todo --dry-run` (v1.415.73)
y `--restamp-section --dry-run` sin nota (v1.415.74) imprimen lo mismo, *«0 sección(es) se
re-estamparía(n) sobre 235 nota(s) con hermano»*, rc 0. `reverify_subset` no cambia de partición: el
umbral que usaba por default (0,60) es el default de `match_rows_to_pairs`, el mismo que ya aplicaban
`--reanclar`, la ronda acotada y `verify_fanout`. Uso en la Tesis de las perillas que salen (conteo de la pasada 2026-12-05: log,
historial, registros): `--umbral`, `--banda`, `--min-citadores`, `--out-dir` y `citation_index
--out`, 0; `--todo`, sólo en la forma `--restamp-section --todo`, que pasa a ser `--restamp-section`.

## #675 — duplicación chica de implementación: una sola casa por regla (v1.415.76)

Refactor (frente D de la pasada 2026-12-05: D4, D5, D6, D7, D9, D10, D11). Copia de la Tesis en
`b66a7645`, `scripts/` de v1.415.75 contra v1.415.76: **`lint.py` (27 145 líneas, rc 0),
`contrast.py --validar` (11 611 líneas, rc 0) y `proposals.py` (224 líneas) byte a byte idénticos**.
Es lo esperado: las dos correcciones de comportamiento tienen población 0 allá. La identidad por
nombre de archivo de `harvest_views` (#374) sólo muerde una extracción sin `bibcode` (0 de 964
en `b66a7645`; ninguna ilegible ni no-objeto), y el apellido de D5 da 0 diferencias de veredicto sobre 638 papers (`D.verif.md`).

Entraron `cfg.iter_extractions` (un recorrido en vez de seis; el JSON ilegible sale con
`data = None` para que `replace_pdf` siga avisando del propio), `cfg.fold_key` (un normalizador de
apellidos en vez de tres: `Hyv¨arinen` daba `hyvarinen` / `hyv arinen` / `arinen`),
`cfg.rewrite_wikilinks`, `query_ads.stamp_classification`, `cfg.copies` bajo `pdf_slug`/`txt_slug`.
Los dos `_family` pasan a `cfg.author_surname` (`Rasmussen & Williams` → `Rasmussen`, antes
`Williams`). Salen 7 delegadores puros y los alias `x = cfg.y` de un solo uso (8, más
`lint.VERIF_HEAD_RE`, sin uso); quedan `verif_section` y `subidas_de_techo`, que fijan constantes.
Sin tocar `bench_verify` (salvo su docstring) ni `lint.note_files` (D9, cambiaría la población del
gate del fan-out). ⚠ Declarado: `replace_pdf` avisa ahora también del JSON propio que parsea pero
no es un objeto (antes lo salteaba callado).

## #676 — sueltos de L1/L2/L13: la doc nombra lo que existe y el posicional se rehúsa (v1.415.77)

Cinco ítems, los cinco re-verificados ciertos. (1) `classify_offline` no existe: se nombraba en
`CLAUDE.md`, `docs/lint.md`, `docs/contrato.md` (INV-156), el mensaje de `sin_abstract` y tres
docstrings; la función es `cfg.note_lens_text`. Queda una mención, la de § #664 de este archivo, que
la registra como obsoleta. (2) `data_availability_mal_formada` entra a `docs/lint.md` (el docstring
de `lint.py` decía `data_mal_formada`). (3) La cifra «7 de 13» venía de `2f5999a`: 13 defectos = 4
`no-soportada` + 3 `contradice` + sobre-generalizaciones, y las siete fallas eran de atribución; es la
medición que registra #119, que pasa a ser el ancla. (4) En HEAD, 12 casos nuevos del test
paramétrico de #666 salían con rc 0 (o, en `--rename-paper A B <slug>`, intentaban renombrar): el slug
con los barridos y `--rename-paper` de `make_notes` (y `--force`/`--theme`), el bibcode con
`repaginate --list` y `--out`/`--apply` sin bibcode (corrían el listado), el slug de `contrast` con
`--preflight`, `--parafrasis` o `--validar <valor>`, y el de `query_ads <slug> --probe "<query>"`
sin `--theme` ni `--registrar`. Portadores del posicional opcional
(`carriers.py --propose lib_config.refuse_unhonored --patron 'add_argument\("[a-z]+", nargs="[?*]"'`):
esos cuatro más `replace_pdf` (#657) y `tools/mutar.py` (#666), que ya rehusaban, `write_verif_sidecar`
(todo modo lee la nota) y `proposals` (un modo). Sale el bloque `--dry-run` + slug de `make_notes`
(#507), que el grupo y el posicional dejaban muerto. Un comando publicado lo hacía: `operacion.md`
documentaba `contrast.py [<slug>] --validar <nota>`, con el slug ignorado; queda sin él.
(5) `sujetos=` sale de los cuatro chequeos por sujeto: `collect` corre dentro de
`cfg.config_read_once` (#667), así que `cfg.all_subjects()` ya no re-parsea.

Copia desechable de la Tesis (`b66a7645`, `scripts/` idénticos a HEAD del template, PDFs por
symlink): `lint.py` entero, rc 0 → 0, stdout (10 538 líneas) y `outputs/lint-*.md` **idénticos byte a
byte**; `contrast.py --validar`, rc 0 → 0, salida idéntica. Lint 2 min 0 s → 1 min 54 s.

## #677 — L6: escritores de frontmatter por el escritor único (v1.415.78)

Los tres ítems, re-verificados ciertos en HEAD (`8a91b36`). **D1**: `_stamp_pdf_field`,
`stamp_fulltext`, `stamp_accessed` y `sweep_external.stamp_version_disponible` escribían la primera
línea de la clave a mano, sin #244 ni continuaciones (#327): con la clave en forma `clave: >-` +
continuación, el valor viejo sobrevivía pegado al nuevo (`'2026-08-28 2020-05-05'`, los cuatro
rojos). `stamp_scope` tenía la guarda pero re-implementaba el escritor. La enumeración de portadores
(`carriers.py --propose lib_config.write_fm_blocks --patron 'fm_bounds\('`) sumó dos más con la
misma forma: `stamp_keywords` y `retarget_artifacts`. Los siete escriben por `cfg.write_fm_blocks`;
la clave NUEVA va al final del frontmatter (antes `fulltext*`/`pdf_source`/`eprint_version`/`arxiv_id`
iban tras un ancla y `keywords` tras `facets:`). **D2**: seis lectores hacían `safe_load(...) or {}`
y un frontmatter-lista reventaba con `AttributeError` (seis rojos); `cfg.parse_fm_block` es el
parseo estricto, con el motivo que ya publicaba `lint.fm_error` y `except Exception` (una fecha
imposible levanta `ValueError`). `split_fm` y `fm_error` pasan por él. **D3**: `cfg.edit_fm_list`
es la cirugía de listas; `merge_frontmatter_list` y las dos de `entity` son su `fn`. `entity` no
encontraba un ítem entre comillas ni leía la flow envuelta (#306), y el `False` era mudo; hoy dice
el rehúso y calla sólo «nada que hacer» (el renombre recorre todos los papers).

Copia desechable de la Tesis (`2cd47430`, `scripts/` idénticos a HEAD, PDFs por symlink):
`lint.py` rc 0 → 0 y `contrast.py --validar` rc 0 → 0, salidas **idénticas byte a byte** (10 537 y
10 843 líneas). Estampadores de D1 sobre los 655 papers (`stamp_fulltext`, `stamp_pdf`,
`retarget_artifacts`): el diff de la bóveda es **idéntico** con los scripts viejos y los nuevos
(0, 0 y 106 notas: `retarget_artifacts` repunta igual en los dos). `--restamp-pdf-links`: 0
cambios. Ida y vuelta de `edit_fm_list` (renombrar el primer ítem y volver) sobre las 2 534 listas
de `stars`/`thesis_links`/`methods`/`role`/`keywords`: 0 rehúsos, 0 bytes en `stars` y
`thesis_links`; cambian 47 notas, todas por desenvolver una `methods:` flow envuelta (mismo
frontmatter parseado), que es la forma que el retro-linkeo ya escribía desde #306. Un primer
borrador rehusaba un `keywords` en bloque cuyo ítem entre comillas sigue en una línea que también
empieza con `- `: el ítem es el `- ` a la sangría del primero.

## #678 — `ads.json` y fetchers: sale `--limit`, un preludio, ausente ≠ corrupto (v1.415.79)

Copia desechable de la Tesis (`2cd47430`, `scripts/` en v1.415.77, con los 35 `build/<slug>/ads.json`
reales copiados encima), v1.415.77 contra v1.415.79: `lint.py` (27 146 líneas) y `contrast.py
--validar` rc 0 → 0, **idénticos byte a byte**; `query_ads.py --dry-run`, `triage.py <slug>` y
`triage.py <slug> --prioridad` sobre los 35 sujetos, idénticos; `make_notes` sobre los 35, misma salida
y mismo diff de la bóveda salvo la `version` que estampa el registro. Con UN `ads.json` cortado
(`tau_ceti`, primeros 5 000 bytes): antes los seis lectores medidos (`triage`, `query_ads --dry-run`,
`make_notes`, `fetch_pdf`, `fetch_arxiv`, `check_retractions --slug`) morían con `JSONDecodeError` y
traceback, rc 1 —en `check_retractions` el 1 es «detectó retractados»—; después, los cinco primeros
salen con la negativa `⛔ build/tau_ceti/ads.json no se puede leer`, y `check_retractions`, con rc 2
(«no pudo chequear»). Los barridos sobre `build/*/ads.json` de todos los sujetos (lint, `keywords` de
`make_notes`, `page_count` de `replace_pdf`) siguen salteando el roto: quedan fuera de #678.

## #679 — catálogo del lint: claves ↔ `docs/lint.md`, un ítem por nota (v1.415.80)

Copia de la Tesis en `2cd47430` (PDFs por symlink), lint v1.415.77 contra v1.415.80: **rc 0 → 0**,
reporte idéntico salvo B6 — el título de `headerless` (0 → 0, ahora nombra el aviso de capa LLM) y
la categoría `sin_aviso_llm` que sale (0 sobre 655 papers). B4 no mueve ningún ítem: los 7 de
`huecos_sin_alcance` son `quedo_corto`, que conserva su texto; los cuatro estados unificados y el
wikilink dan 0 en la instancia (en el golden de poblada, tampoco). Golden de poblada regenerado:
el título nuevo, los dos ítems de `headerless` con el texto nuevo y la categoría que sale.
`docs/lint.md` antes del cambio: 85 de 160 claves de `collect()` sin nombrar (B7a); hoy cada entrada
arranca con su clave y el test cruza las dos direcciones. B7b recortó 24 entradas (1484 → 1350
líneas); cada medición que salió se buscó en el cuerpo de su issue o acá antes de sacarla, y las
que no estaban (`131` aristas de un hermano, #344; `11 reemplazos → 76 pares`, #436) se quedaron.
No se recortaron las entradas que #672 mudó de `CLAUDE.md` (bibtex #397/#467/#471/#473/#484/#593,
`pdf_leido` #449/#452/#453/#456, firmas #463, #524, #594) ni las de #333/#373/#437 que #671 sacó de
`CLAUDE.md` con el argumento de que vivían en `lint.md`.
Lo que la fusión destapó en poblada: los papers de anomalía dedicados del generador (`_paper_anom`)
no llevaban el aviso de capa LLM, y `sin_aviso_llm` no estaba en el assert de contaminación, así
que nadie lo medía; con la categoría única, `test_conteos_exactos` lo cazó (2–11 ítems de
contaminación). El generador estampa ahora la cabecera entera, como el bucle principal.

## #684 — la inicial `Y.` no es la conjunción, y `Đ` no se pierde al plegar (v1.415.81)

Reproducido en 35f77d9: `author_surname("Y. Bengio") == ""`, `author_surname("A. Y. Ng") == "A."`
(AUD-707, regresión de #675) y `fold_key("Đorđević") == "ordevic"` (AUD-704). La «y» castellana
corta ahora sólo en minúscula (`cfg.AUTHOR_SEP`, que `check_sources._SPLIT_AUTHORS` llevaba copiado
con la misma «y»), y `fold_key` pasa a minúsculas **antes** de la tabla de letras que NFKD no
descompone, que queda sólo en minúscula: no puede faltar una caja.
**Eth y thorn quedaron afuera, medido:** el plan proponía `ð`/`Ð` → `d` y `þ`/`Þ` → `th`, y en la
copia de la Tesis cambiaba el plegado de 60 de 970 `.txt`: en la salida de `pdftotext` esos glifos
son `(` `)` `+` (y `Ð` la ligadura `fi`) sustituidos por la fuente (`ð4:0 2:8Þ`, `1 þ e`); pegados
a la letra siguiente, `\bapellido\b` dejaba de encontrar el nombre en la página. Ningún nombre de
los 461 de la instancia lleva eth o thorn.
Copia de la Tesis en `5bb3d653` (PDFs por symlink), v1.415.80 contra v1.415.81: `author_surname`,
el corte de `check_sources` y `fold_key` dan **lo mismo** sobre los 461 autores declarados
(`first_author` + `sources:`), los 655 títulos y los 970 `.txt` (0 diferencias); el lint, igual
(rc 0 → 0, `diff` vacío sobre 10 565 líneas del reporte). Los falsos que el fix saca no están en
la instancia: viven en nombres como `Y. Bengio` o `A. Y. Ng`.
## #687 — tests que no podían fallar y atribuciones falsas del mapa (v1.415.82)

**`_seccion` (helper de `tests/test_lint.py`) exige que el título encabece una sección del
reporte**, y `render` escribe un `## <titulo> (N)` por cada categoría de `collect()`: sobre HEAD
murieron exactamente los dos tests de AUD-701/702 (`'PLANTILLA del stub'`, `'pre-R-5'`: 2 failed, 747 passed);
los demás llamados pasan. Los cinco helpers de `tests/poblada/` que buscan una sección por
título ya lo afirmaban (`categoría no encontrada en el reporte`). Borrados, porque su sujeto salió a
propósito (decisión 2026-12-06): AUD-701/702, AUD-721 (el migrador de campos del `.txt`, #669), AUD-723
(`build/<slug>/triage.json`: ningún lector) y AUD-724 (`busqueda:` escalar: ningún lector). AUD-725:
borrado — `test_docs_ejecutables::test_los_flags_retirados_siguen_retirados` ya cubre `--umbral` y
`--banda` en todo `scripts/`, y `@inv INV-169` atribuía `refuse_unhonored`, que `reverify_subset` no
llama. AUD-722 re-apuntado al mensaje de hoy: con `planet_disputes` mutado a un ítem por carácter,
el test muere (`(planeta b, b, b, b, b, b, b)`), igual que `test_669_planet_disputes_…`.
`mutar --trazabilidad` completo, con INV-171 ya corregido: **298 filas, 1 atribución falsa** —INV-68
(`lint.is_instance`), cuyos dos tests marcados pasan con la función vacía; la marca va a
`test_is_instance_es_el_remote_upstream`—; 15 filas no evaluadas (`main` y clases de excepción).
INV-171 (AUD-726): la rama `True` de `extraction_witnessed` la matan 4 tests sin marca; se marcan
los dos que son del invariante (`test_656_la_cita_RE_TIPEADA_…`, `test_454_…`), y los tres de la
rama `False` conservan la marca porque matan las otras dos filas. Después: `--solo INV-171,INV-68`
→ 5 filas, 0 falsas.
## #686 — la ronda parcial y el `no verificable` sin premisa no cierran el par (v1.415.83)

Copia de la Tesis en `5bb3d653` (con los PDF del checkout), v1.415.80 contra v1.415.83: `lint
--cierre` da el **mismo reporte, categoría por categoría** (*Pares de verificación vencidos* 0 → 0).
B-2: la bóveda tiene **80 filas** `no verificable por extracción` sin archivo declarado y **0** de
sus fuentes tiene hoy PDF o `.txt`, así que no reabre ninguna: la regla cubre el caso futuro (llega
el PDF), medido en el fixture de AUD-696 (0 → 1 par sin verificar). B-1 sólo cambia lo que escribe
la próxima primera ronda acotada; lo ya escrito no se re-lee. En toy (sonda de AUD-695): primera
ronda con `--fuentes` sobre 2 pares → `(2026-03-01 · ronda parcial 2026-03-01)`, antes sin sufijo.
## #688 — la receta de `headerless` cierra lo que reporta (v1.415.84)

Reproducido en el template (C-1/AUD-703): paper con `> _Generado con Almagesto v…_`, sin aviso de
capa LLM en el cuerpo y «Capa LLM» en un comentario YAML → `headerless` 1, `--restamp-headers` «0 de
1», `headerless` 1. `stamp_header` salía temprano mirando el texto entero; el lint, sólo el cuerpo.
Hoy los dos preguntan por `make_notes.has_llm_notice` (cuerpo) → «1 de 1», `headerless` 0, el
frontmatter sigue parseando. F-7/AUD-727: `tools/mutar.py --guardas scripts/lint.py --solo check_headerless`
→ 7 de 7 guardas mueren (antes sobrevivía `if@L5775/and[1]→True`), por el par tier 0 con/sin aviso.
Tesis (copia en `5bb3d653`): `headerless` 0 → 0 y reporte del lint idéntico salvo la versión;
`--restamp-headers` 0 de 692 antes y después (ninguna nota lleva «Capa LLM» en el frontmatter).
Sembrando el caso en `1901Pearson` (aviso quitado del cuerpo + comentario YAML): con v1.415.80,
1 → «0 de 692» → 1; con v1.415.84, 1 → «1 de 692» → 0.
## #683 — `ads.json` roto es una negativa en todo lector (v1.415.85)

Copia de la Tesis en `df989d78` con los 35 `build/*/ads.json` reales, v1.415.84 contra v1.415.85.
Sanos: lint con el **mismo reporte** salvo la versión, rc 0 → 0; `contrast --validar` idéntico.
Cortados a mano `eps_eri` (estrella, 7 candidatos; JSON truncado) y `ica-ruido` (tema con
`truncated`; objeto sin `records`). Antes: lint rc 0, *Corpus truncado* 1 → 0 sin aviso y `eps_eri`
caía al registro con «sin build/eps_eri/ local» (falso); `triage ica-ruido` «nada pendiente» rc 0;
`make_notes ica-ruido --theme` moría con `KeyError: 'records'` **después** de quitar el apéndice
«Excluidos por el filtro» del concepto (19 líneas borradas: el objeto sin `records` pasaba por sano
y `stamp_excluded` lo leía como «no excluye a nadie», INV-139); `--restamp-keywords` rc 0 con
«no había de dónde». Después: lint rc 1 con **2** ⛔ no evaluado (uno por sujeto, nombrando el
`query_ads` con `--theme` en el tema); `triage`, `make_notes --theme`, `fetch_pdf` rc 1 sin tocar
`vault/`; `--restamp-keywords` nombra los 2 y sale 1; `check_retractions --slug` rc 2 con el archivo.
## #685 — la cirugía de listas no se lleva el comentario de al lado (v1.415.86)

AUD-708 reproducido en el template: lista en bloque con un comentario entre dos ítems y otro al
final; sacar o renombrar el ítem de arriba (o sacar el último) borraba el comentario, con `(True,
"")`. Hoy el comentario y la línea en blanco no son de ningún ítem y quedan en su lugar.
Tesis (copia de `df989d78`; `entity.py --yes` no se corrió, sólo dry-run): dos notas reales con
`thesis_links` en bloque sembradas con `  # a mano` después de `- iva`, sobre copias en el scratch:
`edit_fm_list` rename/delete de `iva` con v1.415.84 → comentario perdido en 4 de 4; con v1.415.86
→ 4 de 4 conservado, diff = sólo la línea del ítem. Regresión: las 655 notas de `papers/`
(copias) × 5 pares campo/slug × agregar/sacar/renombrar → 3275 + 313 + 313 escrituras, **byte a
byte idénticas** entre las dos versiones (la bóveda no tiene comentarios en el frontmatter).

## #689 — la caché de config por corrida, enunciada y vigilada (v1.415.87)

AUD-711: las garantías de `config_read_once` (#667) —una foto por corrida, una copia por llamador,
el error a cada consumidor, el alcance muere con la corrida— no las enunciaba ningún invariante, y la
precondición «dentro no se escribe config» no la vigilaba nada. Hoy es INV-174 y la vigila
`_publicar`: una escritura bajo `vault/config/` dentro del alcance rehúsa con `RuntimeError`. Test
rojo antes del fix: `DID NOT RAISE <class 'RuntimeError'>`. El error cacheado re-lanzado al mismo
objeto acumulaba traceback: **17 → 19 → 21** cuadros en tres llamadas; hoy se re-lanza con el
traceback original (constante). Tesis (copia en `df989d78`, PDFs enlazados): `python scripts/lint.py`
rc 0 → 0 y reporte **idéntico byte a byte** con la guarda puesta — ninguna escritura de config
dentro de `collect`, la guarda no saltó.

## #682 — el flag con default y el `--theme` que el modo no lee rehúsan (v1.415.88)

Rojo en 1471cdb: 11 casos de `test_682_…_REHUSA` con rc 0 (`DID NOT RAISE`, o el `sys.exit` del
listado de `triage` en vez del rc 2), y `--rows 2000` pasado a mano no llegaba a `escotillas`.
Copia de la Tesis en `df989d78` (v1.415.84): `lint.py` rc 0 → 0, reporte **idéntico byte a byte**
(10 564 líneas; la categoría que cambia de texto, *lente no evaluable* de un tema, no tiene filas
allá). Invocaciones: `query_ads.py ica --theme --dry-run`, `query_ads.py ica --dry-run --rows 5`,
`harvest_views.py ica --theme --propose-pdf-leido` y `triage.py ica --via descubrimiento` pasan de
rc 0 a rc 2 nombrando el flag; `query_ads.py ica --dry-run` (la receta de `maintain` D.0) da la misma
salida que el `--theme --dry-run` de antes (la lente sale del slug, #447). Nada escrito en `vault/`.
## #690 — el `_atribuido` de la segunda mano usa `author_surname` (v1.415.89)

Reproducido en el template: bloque que cita `[[2020X]]` (vista con `sigma` → `Pendse 2011` de
segunda mano) y linkea `[[2011NeuIm..55..593P]]` con `first_author: Gautam V. Pendse` → 1 hallazgo
(el conjunto llevaba `gautam v. pendse`); con `cfg.author_surname` → 0, y sin el link al dueño sigue
saliendo. El patrón ampliado de #612 (`split\(","\)\[0\]`) levantó un segundo portador:
`check_sources.bib_meta` tomaba la inicial final de un `.bib` sin coma (`Hyvarinen A.` → `A.`).
Tesis (copia de `df989d78`, PDFs del checkout): lint con los `scripts/` de 1471cdb contra los de
v1.415.89, reporte idéntico salvo la versión (0 `first_author` en orden natural con nombre de pila);
`bib_meta` sin población allá (0 `.bib` bajo `vault/`).

## #681 — lo mudado llega completo y lo decidido se aplica entero (v1.415.90)

Decisión 5 (a): `vista_block` perdió la rama `motivo`/`fecha`, que ningún llamador pasaba (sólo
dos tests), y con ella los tres reconocedores de «_No leído desde…_» (`is_view_status_line`,
`lib_blocks._VIEW_STATUS_RE`, el renombre de `entity.py`). Test rojo antes del fix:
`assert ['sujeto', 'motivo', 'fecha'] == ['sujeto']`. `mutar --trazabilidad --solo INV-152`: 1
fila, 0 con atribución falsa. Si una bóveda conserva esas líneas, cada una pasa a ser **par de
verificación** (el PDF no la respalda) y el cosechador deja de pisarla sin `--force`: sobre las 47
notas de la Tesis previas a su limpieza (`199f7ad2^`), **46 pares** nuevos. La Tesis las reemplazó
por la línea estándar antes del merge (`199f7ad2`: 0 notas con «No leído desde»).
Tesis (copia de `199f7ad2`, PDFs del checkout): `lint.py`, `lint.py --cierre` y `contrast.py
--validar` con los `scripts/` de 5569685 contra los de v1.415.90 dan **el mismo rc y reporte
idéntico** salvo la versión (10 578 / 10 579 / 10 844 líneas; rc 0 / 1 / 0, el 1 de `--cierre`
es previo). El resto de #681 es doc: #455 a `ingest-theme`, `--anclas` a `verify-citations`,
la regla general de INV-169 a `desarrollo.md`, INV-13/INV-64 cuentan tres formas (`bearing`
salió sin guarda, decisión 7) y §2ad de la guía de migración con los siete flags de #673/#678.
## #680 — la doc y los `motivo` de los portadores nombran lo que existe (v1.415.91)

Rojo en 5569685, dos gates nuevos de `test_docs_ejecutables`: `` `módulo.símbolo` `` de la doc sin
definición por AST (5: `make_notes._wikilink_re`, `harvest_views._resolve_txt_slug`,
`sweep_external.sweep_versiones`, `check_retractions._mailto`, `triage.VIA_FUENTE`) y `motivo` de
`tools/portadores.yaml` con flags que su módulo no declara ni escribe o símbolos que ningún código
usa (18: `--umbral`/`--banda`, `--out`, `--out-dir`, el de `write_verif_sidecar`, `view_stub_kind`,
`_BULLET_ANOTACION`, `excluidos_del_sujeto` ×2, `_header_block`, `check_bibtex`, …). El símbolo
pelado en prosa quedó fuera del gate: 19 hits en la doc, casi todos historia correcta en la columna
de evidencia del contrato. Tesis (copia en `027764b1`, PDFs del checkout): lint con los `scripts/`
de 5569685 contra los de v1.415.91, rc 0 → 0; cambia sólo *Lista de papers desactualizada* 2 → 25:
las **23** fichas de estrella cuyo `## Métodos aplicados…` lleva el texto estampado viejo
(«one-liner determinista de `CLAUDE.md`»). Re-estampadas con `make_notes.py <slug>` en la copia:
cada ficha difiere en esa sola línea, la categoría queda en 0 y *Operación sin entrada en `log.md`*
sube 21 → 34 (la `cadena` que estampa cada corrida).

## #691 — la línea de estado estampada de una vista no es prosa (v1.415.92)

Copia de la Tesis en `3f43853b` (con la precondición de #681: 46 líneas «No leído desde»
reemplazadas por la de `make_notes.vista_block`), PDFs del checkout: lint con los `scripts/` de
dbd7070 contra los de v1.415.92, rc 0 los dos. **«Verificación stale» 36 → 30**; ninguna otra línea
del reporte cambia. De las 13 notas cuyo único bloque distinto era
`_Reclamado por \`ica\`; sin leer desde este sujeto._`, salen las 6 re-ancladas o con ronda
parcial (la rama `certified` no mira lo que desapareció); las otras **7** (1999ISPL....6..145H,
2002Cardoso, 2004DaviesNoisyICA, 2011PLoSO...627594P, 2020A&A...633A..76C, 2021MNRAS.505.1699C,
2022ApJ...935...75Z) siguen, ahora con «1 bloque(s) citable(s) desaparecieron»: la versión a la
fecha del bloque tiene la forma vieja `_No leído desde \`ica\`: …_`, que estampaba `vista_block`
hasta #681 y que #681 sacó del reconocedor. Es la forma de #440/#444 (una marca vieja leída sobre
una versión anterior); no se re-agregó la forma vieja (sin capa de retrocompatibilidad): esas 7 se
cierran re-verificándolas. Medido aparte, reconocer también `_No leído desde \`` da 36 → 23. 2017Kairov,
2022AJ....163..171Z y 2023AnRSA..10..623H vuelven a su conteo previo a la precondición (2, 2, 3).
## #696 — el apellido del primer autor sale de `author_surname` en cuatro copias más (v1.415.95)

Reproducido en el template: `openalex._apellido` y `search_arxiv._citekey` daban `Jr` con «John
Smith Jr.» y `Adal` con «Tülay Adalı» (el filtro `[^A-Za-zÀ-ÿ]` deja afuera la `ı`); `triage.accept_source`
armaba `author: Jr.` (el campo que `check_sources` cruza y bloquea) y `check_sources.datacite_meta`
cortaba sólo en ` and ` minúscula (`Aapo Hyvarinen AND Erkki Oja` → `Oja`). Las cuatro llaman ahora
a `cfg.author_surname`; la clave sintética conserva sólo letras (`[\W\d_]` fuera). El `patron` de
#612 se amplió a `split()[-1]` sobre un nombre de autor. Tesis (copia de `f57b906f`, PDFs del
checkout): lint, `lint --cierre` y `contrast --validar` con los `scripts/` de 191f684 contra los de
v1.415.95, salida idéntica salvo la versión (rc 0 / 1 / 0; ningún lector del lint pasa por estas
cuatro). `triage.py ica --accept-source 10.1109/MSP.2014.2300511` (Adalı primera autora, red real):
`key: 2014Adal` → `key: 2014Adalı`, el resto del snippet igual.
## #693 — plegado por `fold_key` y recorrido por `iter_extractions` en siete copias más (v1.415.96)

Reproducido en el template, un test rojo por copia: `hal._matches` y `fetch_bibtex.doi_candidate`
comparaban con `method_key` (`Adalı` ≠ `Adali`, `Hyv¨arinen` ≠ `Hyvärinen`: el depósito o el DOI
bueno se descartaba); `discover._arxiv_pdf` sólo pasaba a minúsculas (`: a tutorial` ≠ `-- A
Tutorial` → `pending`); `contrast.extracciones` caía con `AttributeError` ante un `[1, 2]`;
`proposals.scope_requests` identificaba por `f.stem` (la lectura con lente quedaba fuera);
`harvest --paper` y `restamp_view_locators` elegían por el nombre del archivo (el segundo, sin red
ante un JSON roto), y `repaginate --list` imprimía un comando con el nombre del archivo cuando la
extracción no trae `bibcode`. Ahora pasan por `cfg.fold_key` / `cfg.iter_extractions` +
`extraction_identity`. Quedan firmadas `fuera-de-alcance` `make_notes._extraction_of` (busca UN
archivo por nombre en todos los slugs) y `entity` (su `rglob` baja más hondo, donde no hay
extracciones). Tesis (copia de `f57b906f`): lint, `lint --cierre` y `contrast --validar` idénticos a
los de 191f684 salvo la versión (rc 0 / 1 / 0); `repaginate.py --list` idéntico; `proposals.py`
«Ampliar el `alcance`» **133 → 146 filas, 20 → 22 extracciones**: entran las dos lecturas con lente
(`2001HyvarinenKarhunenOja__estructura-temporal-…`, `2010ComonJutten__cap-12-…`), 6 + 7 pedidos que
`f.stem` dejaba sin nota.

## #694 — toda validación de motivo pasa por `declared_motive` (v1.415.97)

Las copias del barrido #692 (G4/G5), re-verificadas en 191f684 antes de tocarlas: las 14 aceptaban
`<motivo>`, `true` y `sí` donde `declared_motive` da `''`. Por modo de `triage`, con
`--reason '<motivo>'` sobre el `toy_vault`: `--drop`, `--drop-source`, `--accept-key`,
`--drop-core`, `--acepta-preprint` y `--extraccion subconjunto` salían 0 y escribían el registro
(`motivo: sí`), `--accept-source` llegaba a la red (rc 1); `--promote-source` pegaba `<motivo>` en el
`extra_core` impreso. `check_sources --firmar` y `fetch_bibtex --firmar` daban rc 0 con la firma;
`--refutar-extraccion` anotaba la extracción; `repaginate._check_item` aceptaba como motivo de
`pagina: null` la plantilla de su propio `RESULT_SCHEMA`; `save_no_disputa` persistía. El barrido de
`scripts/` sumó dos que la tabla no tenía: `triage --extraccion subconjunto` y `save_no_disputa`.
En la Tesis (copia de `f57b906f`) ningún registro ni config tiene ya un motivo de esa forma, así que
el fix no cambia lo escrito: lint (rc 0), `lint --cierre` (rc 1) y `contrast --validar` (rc 0)
dan el mismo reporte antes y después salvo la versión. Con un sujeto real, `triage.py 61_vir
--extraccion subconjunto --reason '<motivo>'` escribía `criterio: <motivo>` en el registro (rc 0) y
ahora rehúsa sin escribir.

## #695 — reclamo→sujeto por `subject_slug`, alcance por `declared_scopes` (v1.415.98)

Copia de la Tesis en `f57b906f`, PDFs del checkout, `scripts/` de 191f684 contra los de v1.415.98.
`lint`, `lint --cierre` y `contrast --validar`: **reporte idéntico** (diff vacío; rc 0 / 1 / 0 los
dos lados): ningún `extra_core` de la Tesis declara `alcance`, ninguna vista de tema escribe su
sujeto con otro espaciado y ningún reclamo `stars`/`thesis_links` usa un nombre no canónico (0 en el
barrido), así que las copias que diferían no tienen allí el input que las separa. `entity`
(`referencias` = lo que `delete`/`plan` tocan, y `notas_del_slug` = alcance de `--cierre`) sobre los
37 sujetos: igual salvo **`nirps` cierre 37 → 38** (`2023A&A...675A.187O`, `methods: [lbl]`, alias
`LBL` de `nirps` en otra caja). El primer borrador, con los alias de tema en el mismo nivel que los
nombres propios, daba **`icasso` refs 20 → 0** e `ica` 105 → 110: `icasso` es alias de `ica` y slug
de su radio, y «primero declarado» le daba el radio al hub (`delete ica` le sacaba el reclamo a 20
papers de `icasso`). Hoy el nombre propio (clave, slug, `name`, `concept`, `title`) gana sobre el
alias ajeno; es la única colisión nombre↔alias de la Tesis.
Caso real forzado en la copia (`2009A&A...494..237T` con `stars: [HD 10700]`, alias de tau Ceti):
`entity.py plan tau_ceti` lista 34 → **35** papers (el del alias entra a lo que `delete` toca) y
`triage --drop-core` dice «pertenece también a HD 10700» → «ya tiene extracción LLM» (la nota se
conserva por la lectura, no por un dueño inventado).
## #697 (parte lint) — copias residuales en `lint`/`bench_verify` (v1.415.99)

Sitios de G1 (`docs/internal/carriers-692/G1.md`) que el issue lista, re-verificados contra 191f684.
Los 14 que difieren tienen su test rojo con el input que los separa (11 tests `test_697_*` en
`test_lint.py`/`test_bench_verify.py`); los equivalentes se reemplazaron sin test nuevo. Cambio de
comportamiento sólo donde la copia difería: `in_dir(f,"papers")` → `cfg.is_paper_note` (×6);
`no_vista` por par en `check_paper_coverage`; `vistas[] ↔ cuerpo` y las `### Lente` por
`_header_suffix_ok` contra lo declarado (la lente con `-`/`–` o dentro de un fence ya no cuenta);
`contraste_pendiente` cuenta citas de prosa; salvedades decidibles = bullets de `lb.in_caveats` con su
continuación (las marcas, exactas); `wikilink_re` extendida con `\|` (renombres incluidos); `## `
sangrado como sección estampada; copia de PDF/`.txt` entre slugs = `pdf_slug`/`txt_slug`; el bench
siembra sobre `lb.note_pairs` y valida contra `VERDICTS_FANOUT`.

Tesis (copia de `f57b906f`, PDFs del checkout): `lint.py`, `lint.py --cierre` y `contrast.py
--validar` con los `scripts/` de 191f684 contra los de v1.415.99 → **salida byte a byte idéntica**
(lint rc 0; cierre 425 bloqueantes, rc 1, los mismos; contrast rc 0). Población: 152 bibcodes con PDF
y 187 con `.txt` bajo más de un slug (copias idénticas, D-18: el hash no cambia); 139 notas con
`no_vista`, ninguna `high` sin lectura con un sujeto reclamado sin declarar.

## #697 (parte resto) — una regla, una función: las copias fuera del lint (v1.415.100)

Copia de la Tesis en `f57b906f`, PDFs del checkout: `lint`, `lint --cierre`, `contrast --validar`
y `proposals` con los `scripts/` de 191f684 contra los de v1.415.100. rc iguales (0 · 1 · 0 · 0).
**Única diferencia: «El frontmatter y la exportación oficial dicen cosas distintas» 4 → 6**
(`2017SPIE10400E..18W` y `2024SPIE13096E..0CA`, `pages`: ADS da el localizador electrónico de SPIE
—«1040018», «130960C»— y Crossref otro número). La causa es el arreglo de la función compartida
`cfg.bibtex_fields`, no la copia de `check_sources`: leía el `"` de un umlaut TeX (`{\"a}`) como
comilla de apertura y la entrada se tragaba el resto de los campos. Sobre las 648 notas con
`bibtex`, **49** parseaban distinto y recuperan **638** campos; esas dos son las únicas en las que un
campo recuperado discrepa. Son diferencias reales a juzgar (#593), y se firman o se corrigen.
`contrast --validar` y `proposals`: idénticos. `--sync-mirror` no rellena nada en la Tesis con
ninguna de las dos versiones (0 de 23 fichas), así que el escritor nuevo no tiene diff que medir ahí.
Los doce tests rojos (`test_697_*`) murieron por la línea que prueban antes del arreglo.

## #698 — los hallazgos de paso del barrido #692 (v1.415.101)

Copia de la Tesis en `f57b906f`, PDFs del checkout: lint, `lint --cierre` y `contrast --validar` con
los `scripts/` de 191f684 contra los de v1.415.101. rc iguales (0 · 1 · 0) y **ninguna categoría
cambia de conteo**; las únicas 8 líneas distintas por reporte son la firma `cita_revisada` para
pegar, que ahora lleva `pdf_sha: '3610289085'` entrecomillado (`yaml_scalar`). Medido aparte sobre
la misma copia: 331 notas con `pdf_sha`, ninguna de puros dígitos octales (2 de puros dígitos sin
cero inicial, que YAML lee como entero pero `str()` devuelve igual); 0 notas con `corrections`; 0
títulos con `|` en las notas de paper ni en los `ads.json` de `build/` (el ítem `escape_cell` de
`excluded_table`/`papers_table` no se reproduce y no se tocó); los dos lectores de año del lint
(`_year_of`, `_year`) coinciden en los 655 `year` de la copia; y `relevance` vale `high` en 653
notas y `low` en 2, así que las dos definiciones de core de `citation_index` (`!= "low"`) y
`lens_diff_offline` (`== "high"`) dan la misma población (653): difieren sólo en una nota sin
`relevance` o con otro valor, que la Tesis no tiene. Lo arreglado no mueve nada en la Tesis porque
cada defecto necesita su entrada rara (registro ilegible, sha octal, bibcode arXiv en un tema con
puerta 2, `corrections` a mano, `simbad` ≠ nombre, bibcode con `/`, concepto ≠ slug, par
descartado con nota conservada, clon bajo una carpeta `stars`): los tests la construyen.

## #709 — el aviso de dato de otro trabajo, sin tocar la prosa (v1.415.117)

Clon desechable de la Tesis en `389ddcc2`, PDFs del checkout. `--restamp-headers` estampa **700 de
700** notas (23 fichas, 14 conceptos, 4 queries, 659 papers), y **0** en la segunda corrida. Los
pares `(bibcode, ancla)` son iguales en todas: **0 anclas cambian sobre 35 099** (8 099 en fichas,
conceptos y queries). Lint antes y después: `stale` 183 = 183 y una sola categoría se mueve,
`segunda_mano` 0 → 1, por sumar `queries/` al chequeo (7 404 pares).

**Descartado, medido antes de escribir código:** exigir la frase «segunda mano» en el bloque y no
acreditar el apellido del dueño dispara 296 pares en 272 bloques, y en una muestra de 14 la mayoría
ya nombraba al dueño y al menos 2 cruzaban con otro dato de la celda. Acreditar por tramo de cita
(hasta el paréntesis que sigue al `[[bibcode]]`) da 13 pares, varios falsos, y no ve el caso que lo
motivó (`barnard` L540: el valor va después del bibcode).

**Corrección (v1.415.118):** las 7 frases entre «» del aviso entraban al conteo de citas cortas de
`contrast --validar` en las 41 notas que no son de paper. En un clon de la Tesis (`a8f351e5`), 1319 → **1032**
cortas y 342 → **55** no evaluables; el resto del reporte y el lint quedan iguales.

## #710 — el juez anota de quién es el dato (v1.416.0)

**Sin rondas nuevas**, clon de la Tesis en `c4ce264b`: el lint sólo cambia por el crédito del apellido
compuesto, `segunda_mano_revisada` 186 → **181** y `segunda_mano_huerfana` 0 → **4**.

**Con juez**, en el mismo clon: Bonfils 2013 sobre `barnard`, dos jueces independientes, uno con 25
pares y otro con 14 de ellos y la regla final. Los dos atribuyen a van Leeuwen (2007) los mismos **4** pares
(paralaje y movimiento propio). Discrepan en 3 de los 14 (las 226 medidas de Zechmeister como término de
comparación), que la regla final resuelve como `propio`. Con la ronda del primero, el lint nombra L545 y
L706, que toman el movimiento propio y no nombran a van Leeuwen. Es una fuente y una ficha: no mide la
tasa de acierto del juez.

## #707 / #708 — alias de `versions[]` y oraciones del lint (v1.417.0)

Clon de la Tesis en `44d0f047`, antes y después. Lint: sólo se mueve «Campos incompletos», 13 → **9**
(`61_vir` sin P_rot; `hd_20794` b y f; `kapteyn` c). `gt_prose_conflicts` da 0 en las 23 fichas con los dos
partidores: el corte de más no escondía ninguna contradicción. `proposals`: dueños de segunda mano
ausentes 874 → **873**, por un alias en forma de mapa — y esa fila resolvía a un paper **ajeno**: el cruce es
por apellido y año, y Baik, Ben Arous y Péché 2005 tapaba a Baik y Silverstein 2004 (lo devolvió la
Tesis). Desde v1.417.1 la celda que nombra dos autores descarta al candidato con otro `n_authors`.

**Validación en la instancia (v1.417.1 contra v1.416.4, en copias):** cambian 70 de 4105 filas de segunda mano y
en ninguna entra un dueño nuevo; dueños ausentes 874 → **877**. Límite: con dos autores en los dos lados no se
distingue al segundo («Saar & Osten 1997» resuelve a Saar & Donahue 1997).

## #704 — sorteo de pares verificados para cotejo humano (v1.417.1)

33.570 pares `soportada` vigentes en la Tesis, 0 vencidos; la misma semilla repite el sorteo. En 1500 pares
sorteados (524 notas), la afirmación está en la nota y en la línea indicada, y el PDF existe. ⚠ Mide la
herramienta: la tasa de error del verify sigue **sin medir** hasta que una persona haga el cotejo.

## #713 / #714 — lo excluido no se cosecha y lo leído no vuelve a triage (v1.416.3 / v1.416.4)

Copias de la Tesis, v1.416.2 contra v1.416.4. **#713**, los 37 sujetos con extracción: 18 excluidas en 5
sujetos, los otros 32 dan los mismos conteos; el código viejo recreaba 5 `.txt`, el nuevo **0**. **#714**,
`eps_eri` contra ADS real: `2021RNAAS...5..155M`, con vista fechada, queda en `records` y no en `candidates`;
ningún descartado del registro (107) vuelve. No medido en otro sujeto.

## #716, #717, #718 — cadena de verify, identidad y punteros de LFS (v1.418.1 a v1.418.3, 2027-01-01)

Validados por la instancia (666 notas, 34.511 pares). **#716:** de 772 juicios `contradice` de las rondas que
quedan en `build/`, 177 no dejaron rastro en ningún commit de los `.verif.md` (aproximado: ancla, evidencia o
cobertura ≥ 0,60); ninguno conserva hoy el mismo par, así que se perdió el registro y no se encontró un error
vivo. **#717:** 0 duplicados en 659 papers; sembrando una gemela sólo con DOI, el código viejo detecta 0 de 482
y el nuevo 482 de 482. **#718:** en un clon sin `git lfs pull`, 34.431 pares vencidos falsos → 0; el hash del
puntero coincide con el del PDF en los 928.

## #719, #720, #722, #723, #724 — retractados, lint, benchmark, documentación y prompts (v1.418.4 a v1.419.1, 2027-01-01)

Validados por la instancia con los PDFs reales. Lint v1.418.3 contra v1.419.1: mismos hallazgos; cambian el
título de `retracted` y las poblaciones. **#719** (simulado): dos citas sin marcar → exit 1, nombradas;
marcadas → exit 0. **#720:** la bóveda no tiene enlaces con ruta, así que esa rama queda sin caso real.
**#722:** 648 fuentes, ninguna cae al `.txt`; el fan-out no se corrió. **#724:** extracción de `2026Peroux`
repetida: el agente no abrió la nota y trae 39 filas contra 20 de la previa, con todos sus números.

## #725, #726 — truncación tapada y datos publicados (v1.419.2, v1.420.0, 2027-01-01)

Validados por la instancia. **#725:** sin `build/`, `ica-ruido` sale truncado con fecha 2026-11-11
(7039 / 2000) y es el único de 37 registros que cambia. **#726:** la extracción repetida de `2026Peroux` puso
el DOI en `data_availability` y dejó `role` vacío; cosechar dos veces no duplica y las 7 notas que ya traían
el campo no cambian.

## #727 — el `role` vacío que el lector contestó (v1.420.1, 2027-01-01)

Validado por la instancia: «Campos incompletos» baja de 10 a 7 y es lo único que cambia en el lint. Las otras
dos notas que salen (`2026arXiv260103244T`, `2023spi..conf...22M`) son revisiones: el vacío es correcto.
