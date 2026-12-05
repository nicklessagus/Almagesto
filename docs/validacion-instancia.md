# Validación en la instancia — qué revisar antes de cerrar cada issue

Para el agente **validador** de una bóveda poblada (`Almagesto-Tesis`): el template implementa y
pushea; la instancia mergea (`docs/migracion-instancia.md` §0), **valida contra su contenido real**,
y **cierra el issue en GitHub con la medición** — o lo devuelve con lo que falló. Acá va, por
issue, qué entró, cómo validarlo y qué cuenta como «devolver».

⛔ **Sin medición no se cierra.** Un issue nació de un caso medido en la instancia; se cierra cuando
ese caso, corrido de nuevo, hace lo que el fix promete. Lo que no se pudo correr se declara.

Acumulativo por tanda; la sección de la guía de migración que corresponde va nombrada. ⚠ Las
secciones anteriores a v1.412.0 que corren un migrador de un solo uso lo hacen con el template en el
tag `v1.411.3`: #624 los sacó de HEAD.

---

## T4 (resto) · v1.189.0–v1.190.0 — guía §2g

### #361 · anclaje con traceback + `descubrimientos` que nadie leía

**Qué entró.** (a) `_preview_theme` envuelve `anchored_records` como `cascade` a cada backend: fila
`anclaje` en la cobertura (impresa y registrada), y la línea de cierre sale aunque OpenAlex esté
en 429. (b) Categoría backlog `cascada_sin_correr` (población: temas) con tres estados; sólo temas
`source:` ≠ `ads`.

**Validar.**
```bash
python scripts/lint.py | grep -A4 "cascada de descubrimiento"
python scripts/discover.py --theme icasso      # con OpenAlex sin presupuesto: debe terminar en
                                               # «→ todo esto son CANDIDATOS», con «anclaje FALLÓ»
python -c "import yaml;print(yaml.safe_load(open('vault/config/registro/icasso.yaml'))['descubrimientos'][-1]['cobertura'])"
```
Esperado: lint con **2** hallazgos (`icasso`: openalex FALLÓ; `rv-doppler`: nunca corrió), el
comando sin traceback, y la última entrada del registro con la clave `anclaje`.

**Devolver si:** el lint reporta `ica` o `ica-ruido` (sus cascadas corrieron con los tres
backends), o si `discover --theme` sigue muriendo con traceback con OpenAlex caído.

**Al cerrar, dejar:** los dos slugs reportados y el estado de cada uno; la cobertura de la
corrida nueva de `icasso`.

### #358 · el carril ADS no consultaba el resolver OA; Europe PMC

**Qué entró.** `fetch_pdf` recorre `discover.iter_pdf_candidates` (OpenAlex → Unpaywall → Europe
PMC → arXiv por título exacto) al agotar los `esource`; prueba **todos**; el residuo lleva
`estado` (`sin-copia-libre` | `bloqueado`) y `copias_libres`; `pdf_source` sólo cuando el
candidato lo sabe. `download_pdf`/`_curl_pdf` ya validaban `%PDF` (test que lo fija).

**Validar.**
```bash
python scripts/fetch_pdf.py icasso
python scripts/extract_fulltext.py icasso
python scripts/lint.py
```
Esperado: bajados **2** (`2022PLoSO..1770556W` por OpenAlex/PLoS; `2019Bioin..35.4307C` con la
URL de OUP marcada «no entregó PDF» y luego Europe PMC), `pdf:` y `fulltext:` estampados en las
dos notas, `missing_pdf.json` sin entradas (o con `estado` en cada una). Los PDF con `%PDF` al
inicio (`head -c4`). Cerrar el ciclo del tema: extracción de los dos con la lente de `icasso`.

**Devolver si:** alguno de los dos sigue «sin conseguir» con copia libre (mirar `copias_libres`
del residuo y decir cuál URL falló y qué devolvió), o si un `.pdf` escrito no arranca con `%PDF`.

**Al cerrar, dejar:** bibcode → depósito que lo entregó y tamaño; `pdf_source` de cada uno.

⚠ Ninguno de los dos issues toca contenido: no hay prosa que re-verificar. Tras `fetch_pdf`,
los dos papers cambian de estado en el roll-up de `icasso` (`sin extraer` → lo que sigue).

---

## T5 + T6 · v1.191.0–v1.197.0 — guía §2h

### #354 · el `fq` siempre visible con procedencia

**Qué entró.** `query_ads.fq_line`: probe, corrida (tema y estrella) y `--sweep` imprimen
`fq: <valor|null — no acota> (del objetivo | del tema | heredado del objetivo | …)`, antes del conteo.

**Validar.** `python scripts/query_ads.py --probe 'title:"Icasso"' --rows 15` → primera línea
`fq: database:astronomy (del objetivo)` y el 0 se lee con su filtro; `python scripts/query_ads.py
icasso --theme --probe` → `fq: null — no acota (del tema)`. **Devolver si** algún modo con conteo
no lo imprime. **Al cerrar:** pegar las dos líneas.

### #360 · ejes heredados: aviso en probe, backlog del lint, `vista_ejes_faltantes` no evaluable

**Validar.** `python scripts/lint.py | grep -A6 "sin \`ejes:\`"` → un hallazgo por tema con
`facet:` y sin `ejes:`; `vista_ejes_faltantes` dice *no evaluable* para sus vistas. Declarar
`ejes: []` en uno y confirmar que ese tema desaparece de las dos. **Devolver si** un tema sin
`facet:` aparece, o si con `ejes:` declarado sigue apareciendo. **Al cerrar:** N temas reportados y
cuáles quedaron con ejes declarados.

### #384 · corpus declarado con bibcode ADS

**Validar.** Con `rv-doppler` en `source: ads` + `query: null` + `extra_core:`:
`python scripts/ingest_theme.py rv-doppler` → línea «corpus declarado — N bibcode(s) … sub-cadena
`--extra-only`», sin el aviso «tema mixto SIN fuentes», cadena idempotente (0 bajados). Y un tema
`source: ads` sin `query` ni `extra_core` rehúsa nombrando las dos vías. **Devolver si** la cadena
corre `query_ads --theme` sin `--extra-only` o si el aviso de #211 sigue saliendo.

### #382 · `unidad_cita`/`alcance` en `extra_core`

**Validar.** Declarar en la entrada de la tesis `2021PhDT.........6D` `unidad_cita: pagina` y
`alcance: "<lo que entró>"`; `python scripts/make_notes.py --restamp-alcance` → la nota lleva los
dos campos; `python scripts/extraction_prompt.py rv-doppler 2021PhDT.........6D --theme` → el
prompt manda empezar por el índice, pega el alcance, `conclusiones` vacío, cita por página.
`unidad_cita: hoja` o `pagina` sin `alcance` → la cadena rehúsa con el mensaje. **Devolver si** el
prompt no ramifica o el lint no ve los campos en la nota.

### #357 · el contador de la puerta 2

**Validar.** `python scripts/query_ads.py icasso --theme --probe --rows 300` → línea
`puerta 2 (\`fundacional_min_citas: N\`): citation_count de ADS en esta query = min–max sobre K
papers` + el aviso «el contador es el de ADS» (el `fq` es `null`). **Devolver si** falta con el
umbral declarado. **Al cerrar:** pegar el rango; la decisión OpenAlex sigue abierta
(`docs/decisiones-abiertas.md`), no la cierra este issue.

### #353 · lo declarado contra el DOI

**Validar.** Los tres `check_sources.py` de la guía + `lint.py`. Esperado: `fuente_metadata_falsa`
= **1** (`2006VanDerBaan`, Crossref: Vrabie), `fuente_metadata_dudosa` ≈ 24 (3 título · 1 año ±1 ·
6 no-evaluable · 14 primera página). Corregir la entrada de `2006VanDerBaan` (o su DOI), re-correr
`check_sources.py ica` → la bloqueante en 0. Confirmar que `themes.yaml` no cambió por el script.
**Devolver si** una fuente con DOI correcto y autor correcto sale `autor`, o si el script escribe
`themes.yaml`. **Al cerrar:** los conteos por veredicto y qué decidiste con las 14 del carril PDF.
⚠ El cruce reveló además que el `2011Yang` del issue ya fue migrado; el **T5b** (promover una fuente a `extra_core` en un comando)
sigue pendiente en el template y no se valida acá.

### #377 / #376 (T6)

#377 es doc: leer la regla nueva y cerrar. #376: (3) hecho (el test del grafo lee sólo `search`
y nombra el remedio); **(2) se deja a propósito** — el test de existencia de `vault/config/*.yaml`
que la doc nombra pasa en toda instancia que tenga los archivos que la doc promete, y una instancia
sin `themes.yaml` es una instancia a la que le falta un archivo del schema, no un falso positivo.
Comentarlo así en el issue y cerrarlo, o devolverlo si `Almagesto-Tesis` lo ve rojo.

---

## T5b · v1.198.0 — guía §2i

### #353 (comentario 2) · `triage --promote-source`

**Qué entró.** `triage.py <slug> --promote-source <key> --bibcode <bib>`: `rename_paper(fix_key=True)`
+ metadata de catálogo desde ADS (`fetch_bibcodes`) + chequeo de curación antes/después + snippet
de `extra_core`. No edita `themes.yaml`.

**Validar.** Elegir un item de `sources:` con bibcode ADS real (los ApJ de Waldmann), correr el
comando, pegar el `extra_core`, sacar el item, `ingest_theme.py <slug>`, `lint.py`. Esperado: la
nota nueva conserva `no_vista`/`no_sintetizado`/`salvedades`/`vistas`/`methods` byte a byte (diff
del frontmatter contra `git show HEAD:`), `versions` vacío, `first_author`/`citation_count` de ADS,
`## Abstract` verbatim si el stub tenía el placeholder, los wikilinks reescritos, `lint` sin
huérfanas ni wikilinks rotos por el renombre. **Devolver si** se pierde una clave curada sin que
el comando lo grite (rc 1 + «PERDIÓ curación»), o si escribe `themes.yaml`. **Al cerrar:** qué
fuente se promovió y el diff de frontmatter.

---

## Seguimiento de #353 · v1.199.0 — guía §2j

Los seis hallazgos del cierre de #353, en un commit. **Validar:** `check_sources.py ica` de nuevo
→ los cuatro Hyvärinen en `no-evaluable (primera página ilegible …)`, `2007GomezHerrero` (o su
clave actual) en `ok`; `make_notes.py --restamp-sources-meta` → 0 notas (ya corregidas a mano) o
las que difieran de `sources:`; `triage.py ica --promote-source <key> --bibcode <bib>` en
cualquier item → el bloque `extra_core:` impreso pasa por `yaml.safe_load`; `--rename-paper …
--fix-key` → el resumen dice «sin alias». **Devolver si** un apellido compuesto correcto sigue
saliendo `autor` por Crossref, o si el carril PDF sigue acusando sobre una primera página
mojibake. Sin issue nuevo: los seis quedaron en el comentario de cierre de #353.

---

## #392 · v1.200.0 — guía §2k

Regla transversal en `CLAUDE.md` + cláusula con comando en cuatro skills. **Validar:** leer las
cinco piezas y, en la próxima declaración de una fuente, que el paso lleve a la primera página y a
la planilla del usuario antes de escribir. Cierra el issue si la regla cubre los cuatro casos
medidos; **devolver** si falta un skill donde se escriba identidad a mano. Los puntos 3 y 4 del
issue (carril mecánico contra `.bib`/`.csv`; `url:` contra el `<title>`) no entran en esta versión:
decidí si los querés como issue aparte.

---

## #392 (3 y 4) · v1.201.0 — guía §2l

**Validar:** poner un `.bib` (aunque sea de una entrada) en la carpeta de un `pdf:` declarado y
correr `check_sources.py <slug>` → esa fuente sale `[bib]`; una fuente `url:` con snapshot sale
`[web]`. Un `.bib` que contradiga el autor declarado → `fuente_metadata_falsa` (bloquea); el carril
web nunca bloquea. **Devolver si** el parser no lee tu `.bib` real (mandame la entrada que falla).

---

## #430 · v1.250.0 — guía §2m

La prosa del triage de las tres sub-secciones se perdía en silencio al re-escribir el bloque.
**Validar:** `write_verif_sidecar.py --restamp-section --todo --dry-run` primero (declara población
y nombra lo que rehúsa), después sin `--dry-run`; `git diff vault/wiki` → las 2 líneas con
fragmento duplicado quedan con **uno solo** y su prosa intacta, y las sub-secciones adornadas
conservan su texto; segunda corrida = 0 cambios (red 6); `lint.py` rc 0 y sin *«no publica el
conteo»* sobre sub-secciones correctas. **Devolver si** alguna nota pierde prosa, si el comando
rehúsa sobre una línea que a ojo está bien formada, o si el lint sigue reportando la sub-sección en
negrita. **Al cerrar:** cuántas secciones se re-estamparon y sobre cuántas notas con hermano.

---

## #427 · v1.252.0 — guía §2n

**Validar:** `lint.py` → la categoría *Condición sin clasificar* nombra las celdas con la clase
DOS veces (esperado ~41 sobre las notas verificadas, 7 `acota`); correr
`--migrate-condition-prefix` nota por nota → el lint baja a 0 en esa mitad y
`cond_acota_resueltas` de la cabecera **sube** en las 7 que ya estaban resueltas y no se contaban;
segunda corrida = 0 migradas (idempotente); `--resolver <ancla>=<dónde>` sobre un `acota` abierto →
la cabecera de *Condiciones perdidas* cambia el `(N resueltas)` y la fecha del bloque **no se
mueve**. **Devolver si** una celda migrada pierde texto, o si `--resolver` rehúsa sobre un `acota`
legítimo. **Al cerrar:** cuántas celdas se migraron por nota y el delta de `cond_acota_resueltas`.

## #428 · v1.252.0 — guía §2ñ

**Validar:** sobre `build/gj_581/verif/` (las tres rondas que motivaron el issue), un solo comando
con `--from a1 --from a2 --from a3` → el hermano sale igual que el que se armó a mano; y sobre una
ronda con anclas muertas, `--descartar-anclas-muertas` escribe los vivos **nombrando** los
descartados. Sin el flag el mensaje tiene que ofrecer los dos caminos. **Devolver si** el encadenado
no reproduce el resultado serial, o si el mensaje de rehúse no dice cómo salir. **Al cerrar:**
cuántos pares se recuperaron sin re-pagar fan-out.
## #431 · v1.253.0 — guía §2o

**Validar:** `python scripts/lint.py` y comparar la categoría *Verificación stale* contra la
corrida anterior — los cuatro falsos medidos (`ica`, `icasso`, `hd_40307` y la query de blanqueo,
cuya única edición fue dentro de `## Verificación de citas`) tienen que **desaparecer**, y los que
queden tienen que decir qué bloque cambió. Segundo chequeo, barato: editar a mano una sub-sección
del bloque de una nota cualquiera (sin commitear) y re-correr el lint → esa nota **no** aparece;
tocarle un párrafo con cita → aparece, con el extracto del párrafo. **Devolver si** desaparece un
hallazgo cuya edición SÍ tocó la prosa (sub-disparo: es la dirección prohibida), o si una nota
sana empieza a salir con la salvedad «no se pudo aislar la prosa».

## #429 · v1.254.0 — guía §2o

La instancia tiene **dos estrellas cerradas** (`gj_581`, `hd_40307`), que es el corpus donde se midió
el defecto. **Validar:** `python scripts/lint.py` ANTES → *Matriz método × estrella desactualizada*
con 1 hallazgo (la matriz sigue con el texto de bóveda vacía y sin la sección estampada);
`python scripts/make_notes.py --restamp-matrix` → una tabla con **dos columnas** (`[[gj_581]]`,
`[[hd_40307]]`), una fila por `method_key` de los `methods` de sus papers, la línea `> Alcance …`
con el N de papers con `methods` poblado por estrella, y la cola colapsada en un `<details>` que
declara cuántos métodos quedaron adentro; correrlo **dos veces** → la segunda no cambia un byte
(red 6); `lint.py` DESPUÉS → la categoría en 0 y **sin wikilinks rotos nuevos** (el método sin nota
destino tiene que salir como código, no como `[[link]]`). **Devolver si** aparece una fila cuyo
método viene de `methods_applied.literature` y no de la extracción (sería el hueco falso de vuelta),
si un `—` sale sin la línea de alcance que lo acota, o si un concepto que era huérfano deja de
reportarse (la matriz estampada **no** cuenta como link entrante, #249). **Al cerrar:** cuántas filas
y columnas quedaron, y cuántos métodos salieron como código por no tener nota destino.

## #432 · v1.255.0 — sin guía de migración (no cambia ningún artefacto)

Latente al medirlo: la plantilla de #344 escribe las tres sub-secciones del bloque como **párrafos**,
así que hoy la población es cero y no hay nada que migrar. **Validar:** `python scripts/lint.py` tiene
que dar **exactamente el mismo reporte** que antes del merge (si cambia algún conteo, la bóveda tenía
un `###` dentro de una sección estampada y esos pares eran fantasmas: mirar cuáles desaparecieron).
Chequeo positivo, barato: agregarle a una nota un `### Con condición \`acota\`` dentro de
`## Verificación de citas` con un `[[bibcode]]` adentro y correr `python scripts/verify_fanout.py
<nota> --dry-run` (o el `--cierre` del lint) → ese par **no** puede aparecer. **Devolver si** un par
de prosa real deja de contarse (sub-disparo: la dirección prohibida) o si el lint pierde hallazgos de
fuga de implementación en una sección propia titulada con `###`.

## #433 · v1.256.0 — el cruce de segunda mano tiene salida

La instancia es donde se midió: **66 hallazgos leídos uno por uno con un agente por nota**
(`rv-doppler` 21, `hd_40307` 15, `gj_581` 13, `harps-drs` 10, `ica-ruido` 6, `ica` 1), 20 reales, 6
ya atribuidos y 40 coincidencias numéricas, y **48 seguían listados** después de arreglar los 20.
**Validar:** `python scripts/lint.py` ANTES y DESPUÉS del merge, sin tocar ninguna nota → la
categoría *«Valor de SEGUNDA MANO levantado sin la marca»* tiene que **bajar sola** (son los ~8 cuyo
dueño no es «apellido + año»: `compilación PASTEL`, el design review de la ESO, `Dean, Kowalski y
Pell`), y ninguno de los 20 reales ya arreglados puede volver. Después, firmar **una** coincidencia
con el snippet que imprime el hallazgo y volver a correr → sale de la deuda y aparece en *«REVISADO y
rechazado»* con su motivo. **Devolver si** un cruce real desaparece (el crédito sería demasiado
laxo), si una declaración pegada del reporte cae en *«no corresponde a ningún hallazgo»* (el matcheo
por prefijo no estaría funcionando), o si la categoría no baja nada (el crédito nuevo no alcanzaría a
las formas medidas). **Al cerrar:** cuántos bajaron por crédito y cuántos hubo que firmar — ése es el
número que dice si la mitad automática valió.

## #434 · v1.256.0 — la `acota` que comparte ancla con una `contextualiza`

Medido en `harps-drs` al cerrar la ronda ciega del 2026-09-10: 158 filas, 20 `acota`, **5
irresolubles sobre 4 anclas**. **Validar:** en esas 5 (el bloque «Post-procesado en vez de
re-reducción: dónde se engancha» cita `2023A&A...678A...2C` y `2021A&A...653A..43C`),
`write_verif_sidecar.py <nota> --resolver <ancla>=<dónde>` ahora tiene que **resolver la `acota` y
dejar la `contextualiza` intacta**; `lb.verif_counts` sube `cond_acota_resueltas` en 1 por cada una.
Correrlo dos veces → no-op (red 6). **Devolver si** toca la fila de la `contextualiza`, si rehúsa
sobre un ancla con una sola `acota`, o si con dos `acota` no nombra los bibcodes para desambiguar.
**Al cerrar:** cuántas de las 5 quedaron resueltas y si el conteo de la cabecera dejó de mentir.

## #435 · v1.256.0 — la propuesta firmada deja de estar pendiente

Medido acá: **62 propuestas**, 60 permanentes. El caso reproducible es `2012ApJS..200...15A` con
`refuta: ["GJ 581"]`, firmado con `triage.py gj_581 --drop-core … --reason …` y **seguía listado**.
**Validar:** `python scripts/proposals.py` → esa propuesta sale de lo pendiente y aparece como *«ya
FIRMADA»* con el motivo del registro; las 59 de `alcance` siguen pendientes (su firma es texto libre)
pero ahora cada fila trae *«alcance vigente: …»*, que tiene que coincidir con `themes.yaml`.
**Devolver si** una refutación **sin** firmar deja de listarse, si el alcance vigente que imprime no
es el de la config, o si una categoría no declara su estado de firma. **Al cerrar:** cuántas de las
62 quedaron pendientes de verdad.

## #436 · v1.256.0 — el reemplazo de PDF

Medido acá reemplazando **11 preprints** con un script de scratch: 76 pares vencidos en 6 notas.
**Validar** con **uno** de los 70 de prioridad alta y con `--dry-run` primero: el alcance impreso
tiene que coincidir con las filas del hermano que citan ese bibcode, y el dry-run no puede tocar un
byte (red 6 con `find vault -name '*.md' | md5sum`). Después, la corrida real: el PDF queda
reemplazado **en todos los slugs** donde vivía, `pdf_source`/`pdf_sha` coherentes, `eprint_version`
en `null`, **un solo** `.txt` re-extraído, y `lint.py` reporta la extracción en
`extraccion_despaginada` sin que ninguna otra categoría se mueva. **Devolver si** acepta un PDF con
la marca de arXiv como `--source publisher`, si re-extrae el slug entero (mirá cuántos `.txt`
cambiaron con `git status`), si deja una copia vieja en otro slug, o si el alcance impreso no
coincide con lo que después reporta el lint como vencido. **Al cerrar:** cuántos slugs tocó, cuántos
pares quedaron por re-verificar, y si el número del alcance fue exacto.

## #437 · v1.257.0 — la firma y el aviso de páginas

Medido acá: el caso de `2014Sci...345..440R` (7 páginas contra 33, la ficha citando §S1.1) y las 11
notas reemplazadas sin rastro. **Validar:** `python scripts/replace_pdf.py 2014Sci...345..440R
<la copia de Science Express> --source publisher --reason "…" --dry-run` → tiene que imprimir
`⚠ PÁGINAS: … 26 página(s) MENOS … (7 contra 33)` y **no** rehusar; sin `--dry-run` sobre un
reemplazo real → la nota gana `pdf_reemplazo` con `paginas`, `sha_anterior`/`sha` y el `--reason`,
y un segundo reemplazo del mismo paper **apila** una entrada (no pisa). `python scripts/lint.py` →
`extraccion_despaginada` marca *«NO lo declara en `pdf_reemplazo`»* en las 11 viejas y **no** en la
nueva. **Devolver si** el aviso falta o rehúsa, si `pdf_reemplazo` pisa la historia, o si el conteo
de páginas discrepa con `pdfinfo` a mano. **Al cerrar:** cuántas de las 11 quedaron firmadas a
mano y con qué `sha_anterior` (si se perdió, `?`: no se inventa).
**Y el ítem 3 (v1.257.1):** sobre los 23 pares de copyedición que salieron por #389, volver a poner
la redacción publicada en UNA y correr `contrast.py <slug> --validar`: si el `.txt` re-extraído la
tiene verbatim → rc 0 sin hallazgo; si no la encuentra → rc 0 con la marca `⚠verificar en el PDF`
lista para pegar y *«PDF REEMPLAZADO»* en el motivo; y una cita deliberadamente mal contra el PDF
nuevo (arranque igual, cola inventada) → rc 1 nombrando *«`.txt` NUEVO»*. **Devolver si** una cita
correcta contra el PDF nuevo sigue bloqueando, o si una alterada contra el PDF nuevo pasa.

## #440 · v1.258.1 — el backfill de los 15 reemplazos a mano

Medido acá: 15 notas con `pdf_source: publisher` y nada más, `extraccion_despaginada` = `(0)`.
**Validar:** `replace_pdf.py <bibcode> --backfill --source publisher --reason "…" --dry-run` sobre
uno → no cambia un byte; sin `--dry-run` → la nota gana `pdf_reemplazo` con `sha_anterior: "?"`,
`sha` del PDF en disco y `paginas: "? → N"`, y **cada** extracción del bibcode gana `_paginacion`;
repetirlo → rehúsa (*«ya declara `pdf_reemplazo`»*). Sobre los 15: `lint.py` →
`extraccion_despaginada` = **15** (y sin *«NO lo declara»*), y sobre uno de los 23 pares de
copyedición `contrast --validar` deja de acusar con la lectura del preprint (o marca, o bloquea
contra el `.txt` nuevo — #437 ítem 3). **Devolver si** el backfill toca un PDF o un `.txt`, si
inventa un `sha_anterior`, o si después del backfill la categoría sigue en 0. **Al cerrar:**
cuántos de los 15 quedaron con `sha_anterior` real y cuántos con `?`.

## #430 (3ª vuelta) y #435 (devuelto) · v1.258.2

**#430:** el repro del comentario —`lb.subsection_split("Inferencias declaradas — 3 marcas en el
cuerpo: \`(inferencia de [[b1]], [[b2]])\`.", "Inferencias declaradas")`— tiene que devolver la prosa
**con** el backtick de apertura. Después, sobre `ica-ruido.md` (con la línea 665 reparada a mano):
`write_verif_sidecar.py vault/wiki/concepts/methods/ica-ruido.md --restamp-section --dry-run` y la
corrida real → la línea 665 queda byte a byte; segunda corrida → 0 (red 6). **Devolver si** vuelve a
perder el backtick o cualquier otro adorno de apertura de la prosa.

**#435:** `cfg.subject_slug('GJ 581')` → `'gj_581'`; `python scripts/proposals.py` → la refutación
de `2012ApJS..200...15A` sale de lo pendiente y aparece como *«ya FIRMADA»* con el motivo del
registro; el conteo de permanentes baja de 60. **Devolver si** sigue en pendiente, o si una estrella
con alias sólo resuelve por el nombre canónico.

## #441 y #442 · v1.259.0

**#441:** sobre uno de los 15 ya firmados a mano (`9d3083d`), des-firmar en un worktree descartable y
correr `replace_pdf.py <bibcode> --backfill --source publisher --reason "…"` sin `--sha-anterior` →
el `sha_anterior` firmado tiene que coincidir con el que recuperaste con tu script (prefijo del `oid`
del pointer padre). Sobre un PDF agregado ya publicado (sin modificación en git) → rehúsa con *«NO
hubo reemplazo»*. **Devolver si** firma `?` teniendo historia, o si firma un sha que no es el del
padre del último commit que modificó el archivo.

**#442:** `python scripts/lint.py` → las categorías *Ground-truth que cambió* y *apoya en el
PREPRINT* declaran en su línea `> sobre …` cuántos artefactos llevan la marca y cuántos no se
miran; con los dos JSON de ground-truth sin `_cambios` tiene que decir *«sobre 0 … — los 2 sin la
marca NO se miran»*. **Devolver si** la población sigue contando los sin marca como mirados.

## #443 y #444 · v1.259.1

**#443:** repetir el barrido: `make_notes.py --migrate-verif-archivo` sobre la bóveda ya migrada →
**0 filas** y hash de `vault/**` sin moverse; `lint.py` sin el bloqueante #117. **Devolver si**
cambia un byte o si una fila con hash sin prefijo deja de migrarse (la celda del hash tiene que
cambiar, y sólo ésa).

**#444:** `make_notes.py --restamp-headers` ya corrió; `lint.py` → *Verificación stale* sin las 4
notas de paper (`2001LevineDomany`, `2008A&A...479..277B`, `2012embc.conf..101A`,
`2013IJBHI..17..629H`); tocar un párrafo con cita en una de ellas → vuelve a aparecer nombrando el
bloque. **Devolver si** alguna sigue «stale» por la cabecera o si un cambio real deja de verse.

**#444 (devuelto) · v1.259.2:** mismo chequeo que arriba — las 4 notas salen de *Verificación stale*
sin tocar nada; la cabecera se reconoce por el aviso `⚠ Capa LLM` aunque la versión vieja no tenga
la línea del generador. **Devolver si** alguna sigue con *«fuera de los bloques citables»*.


## #446 · v1.260.0

Sobre `2017PhRvE..96d2114K` (o cualquiera de las 9): `python -c "import sys;sys.path.insert(0,'scripts');
import make_notes as mn;print(mn.pdf_source_info('ica-ruido','2017PhRvE..96d2114K'))"` → `('publisher',
None)` con `build/ica-ruido/pdf_source.json` diciendo `eprint`. Después `extract_fulltext.py ica-ruido
--bibcode 2017PhRvE..96d2114K` (sin `--force`) → la nota queda `publisher` y **ninguna otra nota del
slug cambia** (hash de `vault/wiki/papers/` antes/después, red 6). Repetir un reemplazo real con
`replace_pdf.py` → las notas ya firmadas del mismo slug no se mueven. **Devolver si** una firmada
vuelve a `eprint`, o si una nota con `pdf_sha` distinto del PDF en disco toma la firma como válida.

## #448 · v1.260.1

Sobre un bibcode con PDF en un slug y `.txt` en dos (`2015Voss`: PDF en `ica`, `.txt` en `ica` e
`ica-ruido`): `replace_pdf.py 2015Voss <pdf> --source publisher --reason "…" --dry-run` → el reporte
dice *«copiados a 1 slug(s) … ica-ruido»*; la corrida real → `sha` igual en los dos `.txt` y `lint.py`
sin el bloqueante D-18/D-20. **Devolver si** el `.txt` del slug sin PDF queda distinto, o si el
reporte cuenta el copiado como re-extraído.

## #445 · v1.260.2

`lint.py` sobre `harps-drs` con la línea en blanco puesta → sin *Verificación stale*; tocar un párrafo
con cita → vuelve nombrando el bloque; borrar un párrafo con cita → *«N bloque(s) citable(s)
desaparecieron»*. **Devolver si** un cambio de forma (línea en blanco, encabezado renombrado, fence)
sigue disparando, o si un cambio real en un bloque citado deja de verse.

## #447 · v1.260.3

`python scripts/query_ads.py icasso --theme --dry-run` → *«SALEN del core: 0»* (o sólo
`2019AJ....158..161D` si además apretás la faceta); `ica` → sin el canon en «salen». `lint.py` → la
categoría *Lente desincronizada* deja de listar −45/−20 sobre `ica`/`ica-ruido`; el comando que
imprime para el caso no evaluable **corre** tal cual. **Devolver si** un `extra_core` o un paper con
`citation_count` ≥ umbral y la faceta propia sigue saliendo, o si una estrella cambió de veredicto
respecto de v1.259.2 (ahí no cambió nada salvo la exención por bibcode).

## #450 · v1.261.0

Sobre las 6 filas del barrido: `lint.py` → las 5 abiertas salen como **bloqueante** de #91 nombrando
el vigente (`soportada→contradice` (vigente: `contradice`)), y la 6ª (`…→corregida (r9 …)`) no; la
cabecera de `hd_40307` pasa de «3 contradicen (3 resueltas)» a contar la abierta, y
`lint --cierre hd_40307` da **rc ≠ 0** hasta resolverla. **Devolver si** alguna cadena que termina en
`no-soportada`/`contradice` sigue pasando, si una `contradice→corregida` empezó a bloquear, o si la
cabecera de una nota sin cadenas cambió algún número.

## #449 · v1.262.0

Como las 43 ya se reescribieron a mano acá, el chequeo es al revés: `lint.py` → la categoría en
**(0)** sobre la población de papers; revertí UNA a su texto viejo («El PDF en disco es el
PREPRINT …») y tiene que aparecer nombrando los testigos. Un reemplazo nuevo con `replace_pdf.py`
sobre una nota cuya vista diga preprint → *«⚠ PROSA: N línea(s) …»* con el `grep`, y la nota **sin
tocar**. **Devolver si** dispara sobre una nota coherente, sobre una línea que niega (*«— NO el
preprint»*) o sobre una que nombra las dos.

### #449 (2ª vuelta) · v1.262.1 — **devuelto** y re-angostado

**Qué falló.** 5 hallazgos sobre 268 notas, **precisión 0/5**, y 15 líneas marcadas por
`doc_claims_on_disk` de las que 4 lo eran de verdad. `\bdisco\b` decidía la población y en una
bóveda astro *disco* es palabra de dominio; `publicad[oa]` pelado es ubicuo.

**Qué entró.** Cuatro angosturas, todas en `cfg.doc_claims_on_disk` (una sola función, los dos
llamadores le pasan el stem): (a) el ancla es una frase que **predica sobre el archivo** —
`<documento> (que está) en disco`, `<documento> … en disco es …`, `en disco es/hay el/la …`— y no
`disco` suelto; (b) el **frontmatter** y las `SECCIONES_ESTAMPADAS` quedan afuera (#214); (c) la
unidad es el **bloque, no la línea** (#224); (d) el bloque que nombra un `[[bibcode]]` que no es el
de la nota es **ambiguo y se saltea** — habla del PDF de otro paper. ⚠ El apellido **no** se
chequea: no es decidible desde la nota.

**Validar.**
```bash
python scripts/lint.py | grep -A6 "QUÉ DOCUMENTO hay en disco"   # los 5 falsos NO vuelven
# y la recall: revertí UNA nota a su texto viejo («El PDF en disco es el PREPRINT …») → aparece
# nombrando los testigos; las 4 verdaderas de `doc_claims_on_disk` (1999ISPL....6..145H,
# 2000NN.....13..411H, 2011PLoSO...627594P, 2020BAAA...61B..27U) tienen que seguir marcadas.
```

**Devolver si** vuelve alguno de los cinco, si alguna de las 4 verdaderas dejó de marcarse, o si
dispara sobre una nota coherente por otra vía. ⚠ Y sigue abierto el punto 3 del issue original
(`pdf_leido` en `SALVEDAD_TIPOS`): es lo que cierra esto de verdad —una salvedad estructurada lleva
el bibcode adentro y no hay que adivinar de quién habla la oración—, y va como issue propio.

## #451 · v1.263.0

**Qué entró.** La celda `Condición` es una **cadena** (`⟂`) y rige el **último eslabón**
(`lb.current_condition`), como el veredicto de al lado (#450). `chained_condition` compara por
TEXTO, no por clase; `--resolver` reescribe el eslabón vigente y conserva la historia; el armador
reconoce como el MISMO par re-anclado el juicio cuyo ancla es la de la fila previa (igualdad exacta,
nunca cruzando `bibcode`) y ya no lo descarta; el escritor declara la condición que no quedó
vigente.

**Validar.** Sobre las notas donde midieron las 55 (`rv-doppler` 37, `harps-drs` 9, `hd_40307` 4,
`ica-ruido` 3, `ica` 1, `2008A&A...479..277B` 1), re-correr el escritor con los JSON de esa ronda:

```bash
python scripts/write_verif_sidecar.py <nota> --from build/<slug>/verif/<ronda>
# las `acota` nuevas tienen que aparecer ENCADENADAS detrás de la resuelta, y la fila volver a
# contar como pendiente: `lint.py --cierre <slug>` y el `cond_acota_resueltas` de la cabecera.
python scripts/lint.py | grep -A4 "Condición sin clasificar"
```

El caso de `hd_40307` (ancla `4f79992baa`, `2017MNRAS.468.4772S`) es el que hay que ver entrar: la
condición que dice que la nota se contradice consigo misma.

**Devolver si** una condición de la ronda sigue sin llegar a su celda, si re-correr el escritor sobre
el mismo fan-out **colapsa** la cadena (tiene que ser un no-op), si una resolución firmada
desaparece, o si el escritor lista como «no entró» una condición que sí quedó vigente.

## #452 · v1.264.0

**Qué entró.** `pdf_leido` en `SALVEDAD_TIPOS` (`documento` del vocabulario de `pdf_source`, más
`bibcode` opcional), su chequeo determinista contra los tres testigos de `cfg.doc_on_disk`, las dos
líneas del prompt que ahora lo piden estructurado, `looks_decidable` cubriendo la tercera decidible
por el mismo ancla de #449, y `--propose-pdf-leido` (propone, no escribe).

**Validar.** Acá están las 43 salvedades que midieron #449, ya reescritas a mano:

```bash
python scripts/harvest_views.py <slug> --propose-pdf-leido   # las que siguen en prosa, con la
                                                             # entrada lista para pegar
python scripts/lint.py | grep -A6 "salvedad en prosa que un script podría decidir"
# y el chequeo en vivo: poné `{"tipo":"pdf_leido","documento":"eprint"}` en la extracción de un
# paper cuyo PDF sea la copia del editor → el cosechador la GRITA y NO la publica.
```

**Devolver si** una salvedad `pdf_leido` verdadera no se publica verificada, si una falsa se
publica, si `--propose-pdf-leido` propone sobre una salvedad que no habla del documento en disco
(mismo criterio que #449: dispara sobre una nota coherente), si propone un `documento` que la nota
no respalda, o si **escribe** en algún JSON de `raw/extraccion/`.

### #452 (2ª vuelta) · v1.264.1 — el chequeo quedó, el migrador se corrigió

**Qué entró.** Las cuatro correcciones, todas en el lado del proponente/clasificador y **ninguna**
toca `_check_pdf_leido`: (a) la clase la decide la **cláusula** que el ancla matcheó, con el bloque
todavía como unidad de la negación vecina (#224); (b) negación **simétrica** (`_NO_PUBLICADO_RE`);
(c) **`web` es una clase** —manuscrito del autor, versión para la web— y no contradice a ningún
testigo; (d) el proponente **cruza `doc_on_disk`** antes de proponer y **saltea la nota sin PDF**.

**Validar** — sobre las mismas seis, que es la medición que devolvió el issue:

```bash
python scripts/harvest_views.py <slug> --propose-pdf-leido
```

- `2025A&A...696A.141H` → `publisher` y `2011PLoSO...627594P` → `publisher|ads` siguen igual;
- `1999ISPL....6..145H` y `2000NN.....13..411H` tienen que salir **`web`** (no `publisher|ads`);
- `2011A&A...535A..17B` tiene que salir como **«la salvedad quedó VIEJA: en disco está el
  publicado»**, sin entrada para pegar;
- `2020BAAA...61B..27U` **no tiene que aparecer** (`pdf: null`).

Y la cobertura: el conteo de propuestas tiene que acercarse a las **51** notas que el lint lista con
salvedad en prosa sobre el documento en disco, no quedarse en 4 — la forma «es el PREPRINT …, no la
versión publicada en A&A» ya no sale ambigua.

**Devolver si** alguna de las seis vuelve a proponer mal, si el conteo sigue muy por debajo de las 51
(declarando cuántas y por qué quedaron afuera), o si alguna propuesta nueva la rechaza su propio
chequeo.

## #453 · v1.265.0

**Qué entró.** `harvest_views.py <slug> --restamp-salvedades [--paper <bib>] [--dry-run]`: reescribe
sólo el bloque de salvedades desde el JSON, con `check_salvedad` como siempre, **sin tocar
`vistas[]` ni la prosa**. Con `enfasis`, la unidad es `### Lente — <x>`. El bloque con prosa ajena se
rehúsa. Y `evidencia` es campo de la salvedad estructurada.

**Validar** — es justo el paso que quedó trabado al cerrar #452:

```bash
python scripts/harvest_views.py <slug> --restamp-salvedades --dry-run   # qué cambiaría
# pegá una de las 50 propuestas de `--propose-pdf-leido` en su JSON y corré sin --dry-run:
python scripts/harvest_views.py <slug> --restamp-salvedades --paper <bib>
```

- la nota tiene que publicar la salvedad **verificada**, y su `vistas[]` —`fecha` y `lente`—
  quedar **byte a byte igual** (es el defecto que produjo el issue);
- las **32 vistas de `icasso`** que `harvest` rechazaba tienen que re-estamparse igual: este camino
  no compara `lente` ni `fecha`;
- correrlo dos veces no cambia nada (red 6);
- y la categoría del lint tiene que **bajar** a medida que se pegan las propuestas.

**Devolver si** re-estampar cambia `fecha`, `lente` o cualquier campo de `vistas[]`; si pisa prosa
de la vista o del bloque que no escribió el cosechador; si no es idempotente; o si una salvedad
falsa se publica por este camino (el chequeo es el mismo).

### #453 (2ª vuelta) · v1.265.1 — el barrido dejó de revertir correcciones

**Qué falló.** El barrido **sin `--paper`** re-estampó 144 notas y dejó **27 afirmando un documento
que sus testigos desmienten** (`doc_en_disco` 0 → 27) con **50 `⚙ verificada`** desaparecidas: la
guarda miraba la forma del bloque y no su contenido, y el JSON conserva la prosa anterior al
`replace_pdf`.

**Qué entró.** (a) Antes de escribir se cruza `cfg.disk_doc_conflict` sobre el texto **resultante**
y la nota se **rehúsa** nombrándola, distinguiendo *lo INTRODUCE* de *ya estaba*; (b) se **avisa** la
`⚙ verificada` que deja de serlo, con su número; (c) la estructurada **no evaluable** ya no cuenta
como deuda de prosa en el lint.

**Validar** — es el barrido que hubo que revertir:

```bash
git status --short vault/wiki/papers/          # limpio antes
python scripts/harvest_views.py <slug> --restamp-salvedades      # los siete slugs, SIN --paper
python scripts/lint.py | grep -A4 "QUÉ DOCUMENTO hay en disco"   # tiene que seguir en 0
```

- `doc_en_disco` **no puede pasar de 0**, y las 27 tienen que salir como **rehusadas** con su
  motivo;
- ninguna `⚙ verificada` desaparece sin aviso;
- la categoría #234 tiene que bajar también por las 2 estructuradas no evaluables que antes contaba.

**Devolver si** el barrido vuelve a escribir sobre una nota corregida a mano, si `doc_en_disco` sube,
si una `⚙ verificada` se va en silencio, o si la rehusada era en realidad segura (falso positivo
sobre una nota coherente).

### #453 (3ª vuelta) · v1.265.2 — una salvedad en prosa ya escrita no se reescribe

**Qué falló.** Las tres correcciones de 1.265.1 se midieron y andan, pero el barrido **reescribió 28
salvedades**: 22 correcciones del 09-12 (redactadas *«esta vista se leyó del…»*, que **no ancla**,
así que el cruce no las veía y el texto falso quedaba además invisible para `doc_en_disco`), **una
cita textual** cambiada por otra que la fuente no dice —que ninguna capa caza, porque una salvedad no
lleva `[[bibcode]]`— y un escape perdido.

**Qué entró.** La guarda pasa a ser **estructural**, sin depender de ningún ancla: se rehúsa la nota
cuando el re-estampado **reescribiría** una salvedad en prosa ya escrita. Agregar y quitar siguen
pasando. Sólo mira el bloque de prosa (el de `⚙ verificada` lo re-deriva el chequeo).

**Validar** — el mismo barrido completo, sin `--paper`:

```bash
git status --short vault/wiki/papers/
python scripts/harvest_views.py <slug> --restamp-salvedades
git diff --stat vault/wiki/papers/
```

- **cero** salvedades en prosa reescritas: toda línea que sale del diff tiene que ser un `+` o un
  `-`, nunca un par que cambia el texto de la misma;
- las **22** tienen que salir como rehusadas con *«REESCRIBIRÍA N salvedad(es) en prosa»*;
- las **43** que sólo agregan o quitan tienen que seguir pasando (incluidas las 44+2 ya cobradas,
  que son no-op);
- `doc_en_disco` en 0 y `vistas[]` intacto, como en la 2ª vuelta.

**Devolver si** alguna salvedad en prosa cambia de texto, si una nota que sólo agregaba o quitaba
queda rehusada (falso positivo que frenaría el trabajo), o si el conteo de rehusadas no coincide con
las notas que tienen corrección a mano.

## #454 · v1.266.0

**Qué entró.** `quote_verdict(..., copiada=True)` deja de aprobar por la extracción cuando la cita
vive en un bloque que la máquina copió de ella (el de salvedades): sin el `.txt` el veredicto es
`sin_testigo_propio`. Predicado compartido por los dos gates, marca `⚠verificar en el PDF` en
`contrast --validar`, población declarada. Y `carriers.existe` cuenta el re-export.

**Validar** — el caso está en la bóveda:

```bash
python scripts/contrast.py --validar vault/wiki/papers/1999ITNN...10..626H.md
python scripts/lint.py | grep -B2 -A6 "no es testigo"
```

- la cita de la salvedad de `1999ITNN...10..626H` tiene que salir **con la marca** y contarse en la
  población nueva, en vez de pasar en silencio;
- una cita en **prosa** de una ficha o un concepto —re-tipeada por el sintetizador— tiene que
  seguir aprobándose por la extracción (#315): la regla es sobre quién escribió el bloque, no sobre
  la cita;
- `contrast --validar` no puede empezar a bloquear por esto (es marca, no bloqueante).

**Devolver si** una cita en prosa deja de aprobarse, si la de una salvedad sigue pasando en
silencio, si la marca no sale, o si el gate de cierre pasa a bloquear por esta población.

### #453 (4ª vuelta) · v1.266.0 — el bloque pre-#213 se MIGRA en vez de duplicarse

**Qué falló.** El barrido **duplicó 25 notas**: el bloque pelado `**Salvedades:**` (pre-#213) no
estaba en las marcas, así que caía en la rama que AGREGA y la nota quedaba con los dos bloques y
cada bullet repetido. Falso verde doble — la nota salía de la categoría de #213 **por tener** el
bloque marcado, con el contenido repetido abajo.

**Qué entró.** `SALVEDAD_MARCAS_LEIDAS` separa lo que se lee de lo que se escribe: el pelado se
reconoce (y se migra), y `render_salvedades` sigue emitiendo sólo los dos marcados. Sus bullets
cuentan como los de prosa, así que la guarda de reescritura los protege igual.

**Validar** — el mismo barrido:

```bash
python scripts/harvest_views.py <slug> --restamp-salvedades
python scripts/lint.py | grep -E "Salvedades sin la marca|párrafo duplicado"
```

- *«párrafo duplicado»* tiene que quedarse en **0** (era 0 → 25);
- *«Salvedades sin la marca de #213»* baja porque el bloque se **migró**, y el contenido tiene que
  aparecer **una sola vez** (chequealo en `2007AN....328.1043C`, que es el caso medido);
- una corrección a mano dentro de un bloque pelado tiene que seguir **rehusándose**.

**Devolver si** una nota queda con el contenido repetido, si *«párrafo duplicado»* sube, o si migrar
pisa una corrección a mano que vivía en el bloque viejo.

### #453 (5ª vuelta) · v1.266.1 — la regla se simetriza: perder una prosa se rehúsa

**Qué falló.** La duplicación se fue, pero el barrido dio **−41 bullets / +0** sobre 29 notas: al
migrar el bloque pelado, todo bullet que la nota tenía y el JSON no, desaparecía — entre ellos 2
registros de curación (#112) y 5 correcciones de #449.

**Qué entró.** Agregar pasa · reescribir se rehúsa · **borrar un bullet de prosa se rehúsa** ·
borrar una `⚙ verificada` pasa avisando. Escotilla: el bullet que se va porque se **estructuró** no
es un borrado (su texto sigue en la nota, dentro de `evidencia`). Y el mensaje de #454 nombra la
nota en vez del literal *«sin fuente adyacente»*.

**Validar** — el mismo barrido:

```bash
python scripts/harvest_views.py <slug> --restamp-salvedades
git diff --stat vault/wiki/papers/   # ningún `-` de bullet de prosa
```

- **0 bullets de prosa borrados** (era −41): las 29 notas tienen que salir rehusadas con
  *«BORRARÍA N salvedad(es)»*;
- los 2 registros de curación y las 5 correcciones de #449 **intactos**;
- cobrar una propuesta de #452 tiene que **seguir pasando** si la prosa vieja viaja en `evidencia`
  —y rehusarse si no, que es lo que conserva el registro de la lectura—;
- `párrafo duplicado` sigue en 0.

**Devolver si** algún bullet de prosa desaparece, si el cobro de #452 con `evidencia` queda
rehusado, o si la escotilla amnistía un borrado que no tiene contraparte en la nota.

## #455 · v1.267.0

**Qué entró.** `reclassify_for_theme` sobre `recs` COMPLETO (después de todo lo que suma registros y
antes de la exclusión declarada, #112), así que la segunda pasada por fecha y el chaining quedan
cubiertos por construcción. Más `core_without_gate`: `relevant: True` con `puertas: []` se reporta,
sólo en temas con faceta propia.

**Validar** — es la corrida que produjo el issue:

```bash
python scripts/query_ads.py ica-ruido --theme          # o la cadena entera
python -c "import json;d=json.load(open('build/ica-ruido/ads.json'));\
print([r['bibcode'] for r in d['records'] if r['relevant'] and not r.get('puertas')])"
```

- los 7 de `query:recent` que no matchean la faceta propia tienen que salir **`relevant: False`**
  con *«sin la faceta propia del tema»*, y **no** bajarse ni crear nota;
- **ningún** core con `puertas: []` (la lista de arriba tiene que dar vacía);
- los `extra_core` y el `2026ChPhB..35e0401H` que declaraste **siguen core**, con `puertas`
  poblado;
- y los 9 que sacaste con `--drop-core` siguen afuera (la re-clasificación corre **antes** de la
  exclusión declarada, así que no los devuelve).

**Devolver si** un paper sin la faceta propia sigue entrando core por cualquier camino, si algún
core queda con `puertas: []`, si la re-clasificación revierte un `--drop-core`, o si toca un
`extra_core`.

## #457 · v1.267.1

**Qué entró.** (1) La sección de una vista **sin** `enfasis` termina en su primer `### `, así que la
vista con lente se puede direccionar. (2) `cfg.escape_dollars`: el `$` suelto se escapa, el span
`$…$` y el ya escapado no.

**Validar** — son las tres notas del issue:

```bash
python scripts/harvest_views.py <slug> --restamp-salvedades --dry-run
```

- `2001HyvarinenKarhunenOja` y `2011PLoSO...627594P` **dejan de rehusarse**, y sus propuestas de
  `--propose-pdf-leido` se pueden cobrar; el bloque de la lente **no se toca**;
- `2004ISPL...11..470D` **deja de aparecer** (el render ya emite el escape que la nota tiene);
- el re-estampado converge: segunda pasada en 0 notas.

**Devolver si** alguna de las tres sigue sin converger, si el re-estampado de la vista toca el bloque
de una lente, o si un `$…$` legítimo queda escapado (cambiaría la fórmula).

## #458 · v1.268.0

**Qué entró.** `query_ads` pagina con `start` (tope `ADS_PAGE_MAX`); el corte se mide contra lo que
volvió; `busquedas[]` guarda `rows` **y** `traidos`; el aviso y el lint prescriben un remedio que
puede funcionar.

**Validar** — es la corrida que produjo el issue:

```bash
python scripts/query_ads.py ica-ruido --theme --rows 7000
python -c "import yaml;b=yaml.safe_load(open('vault/config/registro/ica-ruido.yaml'))['busquedas'][-1];print(b['rows'], b['traidos'], b['n_found'])"
```

- con `--rows 7000` tienen que volver **más de 2000** papers (antes daba 2000 con cualquier valor);
- `busquedas[]` guarda los dos números, y `traidos` es el largo real;
- el aviso dice *«se trajeron N (pedidas M)»*, nunca M como si fuera N;
- y cuando ADS ya dio todo lo que la query puede dar, el remedio que imprime es **acotá la query**,
  no *«subí --rows»*.

⚠ Ojo con el costo: paginar 6964 son ~4 requests más por corrida. Si preferís un tope declarado por
sujeto, eso es un issue aparte (lo ofrecí como tercera opción y quedó afuera).

**Devolver si** con `--rows` alto siguen volviendo 2000, si `traidos` no coincide con el largo real,
si el aviso vuelve a reportar lo pedido como traído, o si la paginación pide páginas de más
(`start` más allá de `num_found`).

## #456 · v1.268.1

**Qué entró.** `pdf_leido` acepta un segundo eje **`leido`** (opcional, vocabulario de `pdf_source`):
`documento` = qué hay en disco (lo que se verifica), `leido` = de qué se construyó la vista (su
testigo es `pdf_reemplazo`). `--propose-pdf-leido` propone los dos cuando no coinciden y la nota
declara el reemplazo; sin firma sigue siendo *«quedó VIEJA»*.

**Validar** — son las 27 que dejaste en prosa:

```bash
python scripts/harvest_views.py <slug> --propose-pdf-leido | grep -A2 "leido"
```

- las 27 tienen que salir ahora con los **dos** ejes (`documento: publisher`, `leido: eprint`) en vez
  de como corrección sin entrada;
- al estructurar una, el chequeo la da **verificada** y el detalle dice *«la vista se leyó del
  eprint, o sea ANTES del reemplazo del <fecha>: sus localizadores son del documento viejo»*;
- una salvedad sin `leido` sigue funcionando igual que antes (el eje es opcional).

**Devolver si** alguna de las 27 sigue sin poder escribirse, si el chequeo rechaza una salvedad con
los dos ejes bien puestos, o si el detalle afirma una caducidad sobre una nota que no declara
`pdf_reemplazo`.

## #459 · v1.268.2

**Qué entró.** `fold_tex` pliega **cualquier** comando TeX (no una lista corta) y resuelve el acento
de BibTeX. La comparación de `title` **se conserva**: el ruido se cierra plegando, no eximiendo.

**Validar:**

```bash
python scripts/lint.py | grep -A12 "exportación oficial dicen cosas distintas"
```

- de los 10, tienen que quedar **2**: el `year` de `2008Yang` (el real, que pide una decisión de
  convención: año impreso contra el online de Crossref) y `2006Tichavsky`, cuyo escape de IEEE
  (`Crame/spl acute/r`) no es TeX y no se pliega;
- los otros 8 desaparecen;
- y el acierto de #392 —un paper con el título de OTRO— tiene que seguir saliendo (probalo
  inyectando un `title` ajeno en una nota).

**Devolver si** alguno de los 8 vuelve, si el acierto de #392 deja de salir, o si un `&` escapado
(`H\&K`) deja de coincidir con su par del catálogo.

## #460 · #461 · #462 · v1.269.0

**Validar #460** — los 5 que quedaban:

```bash
python scripts/lint.py | grep -A10 "exportación oficial dicen cosas distintas"
```

Tienen que quedar **2**: el `year` de `2008Yang` (real, pide decisión de convención) y
`2006Tichavsky` (escape de IEEE, no TeX). Los tres de `\textquotedblleft`/`\raisebox` se van.

**Validar #461** — es el gate que estaba rojo allá y verde acá:

```bash
pytest tests/poblada -q -m poblada
```

**62 passed**, sin los dos rojos de `extraccion_despaginada (68)`. Y el test nuevo tiene que morir
si sacás una constante del mapa (probalo: es lo que garantiza que no vuelva a divergir).

**Validar #462:**

```bash
python scripts/harvest_views.py ica-ruido --theme --propose-pdf-leido
```

Las 10 propuestas que se leían contradictorias tienen que mostrar ahora la cláusula *«el PDF en
disco es hoy la copia del editor…»*, no el arranque *«esta vista se leyó del preprint…»*.

**Devolver si** vuelve alguno de los 3 hallazgos de codificación, si `poblada` sigue rojo por leer
la bóveda real, o si una propuesta sigue mostrando un extracto que contradice su propia clase.

### #460 (2ª vuelta) · v1.269.1 — el plegado va ANTES del pelado de llaves

**Qué falló.** Las tres pasadas eran correctas y nunca veían una llave: `bibtex_fields` pelaba el
agrupamiento antes, así que `\textquotedblleftStellar` era un comando de 25 letras y el borrado
genérico se llevaba la palabra.

**Qué entró.** `bibtex_fields` conserva el agrupamiento; el único que pela es `fold_tex`, como
último paso. `check_sources` pide el pelado por ese mismo plegador.

**Validar:**

```bash
python scripts/lint.py | grep -A10 "exportación oficial dicen cosas distintas"
```

Tienen que quedar **2** (`2008Yang` por el `year`, `2006Tichavsky` por el escape de IEEE). Los tres
de codificación —`2015Sci...347.1080A`, `2015Sci...347.1080R`, `2011arXiv1109.2505F`— cierran.

⚠ Y mirá que `check_sources` siga sacando bien el apellido: es el otro consumidor de
`bibtex_fields` y el que más se podía romper al mover el pelado.

**Devolver si** queda alguno de los tres, si aparece un hallazgo nuevo, o si el cruce de `sources:`
empieza a fallar por un apellido con llaves.


---

## T-doc · v1.270.0–v1.271.0 (#465 · #463)

⚠ **#465 (v1.270.0) ya se validó y cerró el 2026-09-14** desde la instancia, con su medición en el
issue (techo/presupuesto del ratchet, el YAML anidado, `docs/desarrollo.md`). No tiene entrada acá
porque la validación precedió a este documento; lo que sigue es lo que falta cerrar.

### #463 · la firma para «el equivocado es el catálogo»

**Qué entró.** `metadata_revisada: [{campo, declarado, catalogo, motivo, fecha}]` en el item de
`sources:` como cuarta salida del bloqueante `fuente_metadata_falsa` (#353), con
`cfg.metadata_review` como única implementación y una categoría de backlog **declarado** aparte
(`fuente_metadata_firmada`). El bloque lo arma `check_sources.py --firmar`, que **propone y no
escribe** `themes.yaml`.

**Validar** — el caso es tuyo, `2012Naik` en `ica`:

```bash
python scripts/check_sources.py ica                      # el bloqueante sigue ahí: «Crossref dice «R.»»
python scripts/check_sources.py ica --firmar 2012Naik --campo author \
  --motivo "InTech cargó `given: Ganesh, family: R.` en Crossref y perdió el apellido; la p. 1 del PDF dice «Ganesh R. Naik»"
# pegar el bloque en el item `key: 2012Naik` de vault/config/themes.yaml
python scripts/lint.py
git commit -m "…"                                        # y esta vez SIN escotilla
```

Esperado: `fuente_metadata_falsa` **1 → 0**, `fuente_metadata_firmada` **0 → 1** con tu motivo a la
vista, y **`git commit` sin `--no-verify`** — que es el daño que el issue midió. Confirmá que
`themes.yaml` no lo tocó el script: el bloque lo pegás vos.

**Y la propiedad que hay que ver funcionar** (es la decisión de diseño, no un detalle): la firma
cubre un **estado**. Cambiá a mano el `catalogo:` de la firma a otra cosa y re-corré el lint — tiene
que **volver a bloquear** diciendo «hoy devuelve «R.»». Después dejalo como estaba. Si no vuelve a
bloquear, la firma es un apagador permanente y hay que devolver el issue.

**Devolver si** la firma apaga la categoría sin importar lo que diga el catálogo, si `--firmar`
escribe `themes.yaml`, si una firma con `campo:` mal escrito pasa inadvertida, o si el snippet que
imprime no es el que la firma acepta.

**Al cerrar:** los dos conteos, y si te apareció algún otro caso del mismo tipo entre tus 52
fuentes (el issue nombra `2006Tichavsky` del lado de `bibtex_drift`, que es backlog y no bloquea).

## #499 · v1.302.0 — el re-anclaje declara su fecha y el lint compara contra ella

**Qué entró.** `--reanclar` (#480) estampa `· re-anclado <hoy>` en el encabezado del bloque
—`## Verificación de citas (2026-09-20 · re-anclado 2026-09-22)`— sin tocar la fecha de
verificación (#395), y `lint.check_stale_verif` compara la prosa contra `max(fecha del bloque,
re-anclado)`. Una ronda de fan-out (`--from`) borra el sufijo; `--resolver`,
`--migrate-condition-prefix` y `--restamp-section` lo conservan. Parser único:
`cfg.reanchor_date`.

**Validar** — el caso es tuyo, las notas que el lint lista hoy en `Verificación stale`:

```bash
python scripts/lint.py | grep -A 12 '^## Verificación stale'     # esperado: 9 sobre 14 notas de entidad
python scripts/write_verif_sidecar.py vault/wiki/stars/gj_581.md --reanclar --dry-run
#   → «137 fila(s) sobre 137 par(es) … 0 re-anclada(s) … fecha del bloque 2026-09-20
#      (conservada: nada se verificó), re-anclado <hoy> (#499)»
python scripts/write_verif_sidecar.py vault/wiki/stars/gj_581.md --reanclar   # y las otras ocho
python scripts/make_notes.py gj_581                              # D-12: la cabecera publica el arrastre
python scripts/lint.py | grep -A 3 '^## Verificación stale'      # esperado: 0
```

Las nueve, con sus pares: `harps-drs` 213 · `ica-ruido` 269 · `ica` 230 · `icasso` 239 ·
`rv-doppler` 152 · `gj_581` 137 · `hd_40307` 179 · `blanqueo-…-dos-ejes` 41 ·
`fastica-…-de-sesgo` 39 (1499 en total, `0 re-ancladas` en las nueve: el hermano ya estaba en
sincronía y lo que faltaba era el declarante). Medido en un worktree de tu HEAD `9eba04e` con los
`scripts/` del template: **9 → 0**.

**Y la propiedad que hay que ver funcionar** (es la decisión de diseño, no un detalle): la fecha de
**verificación** no se mueve. Después de re-anclar, `grep '^## Verificación de citas' <nota>` tiene
que seguir diciendo `(2026-09-20 · re-anclado …)` y la cabecera `> _Estado —_`, `verificación
2026-09-20, re-anclado <hoy>`. Y editá una afirmación **después** de re-anclar: la categoría tiene
que **volver a encenderse** — si no vuelve, el sufijo es un apagador permanente y hay que devolver
el issue.

**Lo que cambia de lugar, declarado:** al cerrar `Verificación stale` se enciende **`Cabecera
> _Estado —_ desfasada`** en las 7 notas con registro (las dos de `queries/` no llevan esa línea).
Es esperado y la cierra el `make_notes.py <slug>` que la propia categoría imprime.

**Devolver si** el sufijo apaga la categoría aunque la nota se haya editado después del arrastre, si
`--reanclar` mueve la fecha de verificación, si una ronda de `--from` deja el sufijo viejo puesto, o
si `--restamp-section`/`--resolver` lo borran.

**Al cerrar:** los dos conteos (`Verificación stale` antes/después) y cuántas notas te quedaron en
`Cabecera > _Estado —_ desfasada` antes de re-estampar.

## #500 · v1.303.0 — el localizador es para verificar: el gate chequea «está en esa página»

**Qué cambió.** `quote_page_verdict` pasa de cuatro estados a **`ok | mal | no_evaluable`**
(`impresa` → `ok`) y acepta la página que el localizador nombra **por cualquiera de las dos
numeraciones** (la impresa o el índice del PDF). Desaparecen las dos categorías de `contrast
--validar` que reportaban la convención —«en el índice del PDF SIN decirlo» y «declarado(s)
como índice»— y sus claves `pagina_indice` / `pagina_indice_declarado` de
`vault/config/registro/_citas.yaml`. `REGLA_LOCALIZADOR` manda sección/figura/tabla/ecuación primero
y la página como pista; `[índice del PDF]` queda opcional. ⛔ El `mal` **no se toca**.

**Correr:**

```bash
python scripts/contrast.py --validar          # ANTES (con el framework viejo), guardá la línea
# … traer v1.303.0 …
python scripts/contrast.py --validar          # DESPUÉS
python scripts/lint.py                             # sin categorías nuevas ni desaparecidas
```

**Esperado**, mirando la línea `> localizadores de página:` — medido sobre `Almagesto-Tesis`
(`9eba04e`, 285 notas, 10541 citas):

| | antes | después |
|---|---|---|
| localizadores mirados | 6376 | **6376** (igual) |
| en la página que dicen | 3628 + 105 + 4 = 3737 | **3949** |
| **MAL** | 68 | **68** (idéntico) |
| no evaluables | 2571 | **2359** |
| fuera de alcance | 12109 | **12109** (igual) |

Los +212 salen **de `no_evaluable`**, no de `mal`: son las citas que coincidían con el índice sobre
un `.txt` sin numeración impresa derivable. Tu bóveda dará otros números, pero **las tres
propiedades tienen que valer**: el total no se mueve, `MAL` no baja, y lo que gana `ok` sale de
`indice` + `declarado` + `no_evaluable`.

**Devolver si** algún `MAL` desaparece (la mitad que vale se aflojó), si el total de localizadores
cambia, si `repaginate --apply` acepta una `evidencia` que el `.txt` ubica en **otra** página (la
guarda sigue rechazando el `mal`), o si el prompt de extracción arranca con la cadena entera
`el **localizador** es …` en vez del recorte (`extraction_prompt` corta por ese prefijo literal).

**Al cerrar:** las cinco filas de la tabla con tus números, y si te quedó algún localizador `MAL`
nuevo que antes salía `indice` (no debería: son estados disjuntos).

## #506 · v1.314.0 — `## Vista — <sujeto>` se busca por el nombre exacto

Tras el merge, desde la raíz de la instancia:

```bash
python scripts/lint.py > /tmp/lint506.log 2>&1; echo RC=$?      # sin categorías nuevas ni cambios de conteo
python -c "
import sys,glob;sys.path.insert(0,'scripts');import lib_config as c
s=sorted(set(c.load_stars())|set(c.load_themes()))
p=[(a,b) for a in s for b in s if a!=b and b.startswith(a)]
print('pares', p)
print('fallan', [(a,b) for a,b in p if c.section_start(f'## Vista — {b}\nx\n', f'## Vista — {a}')>=0])"
python -c "import sys;sys.path.insert(0,'scripts');import lib_config as c;print(c.section_start(open('vault/wiki/papers/1997Wentzell.md',encoding='utf-8').read(),'## Vista — ica'))"   # -1
```

**Esperado** (medido sobre `b2634c4`): el lint idéntico al de v1.313.0; `pares` =
`[('ica','ica-ruido'), ('ica','icasso')]` y `fallan` = `[]`; la búsqueda de `ica` en `1997Wentzell` (sólo tiene
`## Vista — ica-ruido`) da `-1`: son 24 notas así, donde antes la cosecha de `ica` rehusaba («ya
tiene prosa redactada») y `--force` pisaba la vista de `ica-ruido`. (No uso `harvest_views
--dry-run` como prueba: ver el issue gemelo sobre `--dry-run`.)

**Devolver si** alguna sección fija (`## Papers`, `## Verificación de citas (…)`, `## Abstract`)
deja de encontrarse, o si la cosecha de `ica` toca la sección de `ica-ruido`.

## §#507 · v1.315.0 — un `--dry-run` no escribe en ningún modo

```bash
git status --porcelain -- vault                                            # vacío antes
python scripts/harvest_views.py <tema> --theme --paper <bib> --dry-run    # una extracción nueva
git status --porcelain -- vault                                            # sigue vacío
python scripts/harvest_views.py <tema> --theme --paper <bib>              # la real
git diff --numstat -- vault
```

**Esperado:** el dry-run imprime `(dry-run) <bib>.md: +A/-B línea(s)` y termina en «dry-run: no se
escribió nada (#507)»; `git status` sigue vacío. La corrida real escribe **exactamente** `A/B` en
la nota, más la cadena en el registro y, si el `.txt` vivía bajo otro slug, la copia al tema (el
dry-run la anuncia como «.txt traídos al slug»). `python scripts/make_notes.py --restamp-index
--dry-run` y `python scripts/repaginate.py <bib> --out <dir> --dry-run` salen con exit 2 y no
escriben.

**Devolver si** algún modo de un script que declara `--dry-run` deja `git status` distinto, si el
`+A/-B` anunciado no coincide con el `git diff --numstat` de la corrida real, o si un modo que
antes lo respetaba ahora rehúsa.

## §#509 · v1.317.0 — `--restamp-lente` elige la extracción por sujeto

```bash
python scripts/make_notes.py --restamp-lente
git diff --stat -- vault
```

**Esperado** (medido sobre `b4646f2`): cambian **3** notas, sólo en `vistas[].lente` de la vista
`ica-ruido` (`2023A&A...675A.187O`, `2025A&A...696A.152O`, `2026A&A...705A.234O`), que todavía
tenía la lente de `ica`: residuo de la reversión. Ninguna viñeta de eje nueva. La lista «sin
extracción en disco» sube de 54 a 66 (vistas que antes recibían la extracción de otro sujeto).
Una segunda corrida no cambia nada.

**Devolver si** alguna vista gana una viñeta o un eje de lente que no esté en la extracción de SU
sujeto (`vault/raw/extraccion/*/<bib>.json` con `vista.sujeto` igual al de la vista).

## §#510 · v1.318.0 — la ronda sin condición no escribe `⟂ —`

```bash
grep -rn ' ⟂ — |' vault/wiki --include='*.verif.md'     # 0 (las 6 ya se repararon a mano)
python scripts/lint.py | grep -A3 'Condición sin clasificar'
```

**Esperado:** 0 celdas `⟂ —` y la categoría #221 en 0. La prueba del escritor es la próxima ronda
acotada que no traiga condición sobre una celda encadenada: la celda vuelve al eslabón anterior.

**Devolver si** aparece una celda terminada en ` ⟂ —` o ` ⟂ ` después de una ronda de
`verify_fanout`/`write_verif_sidecar` con v1.318.0.

## §#511 · v1.319.0 — la cita de arXiv en la bibliografía no es el sello

```bash
python scripts/extract_fulltext.py gj_667c --bibcode 2014IAUS..299..287G   # re-estampa sin re-bajar
python scripts/lint.py | grep -A3 'Identidad duplicada'
```

**Esperado:** la nota corregida a mano (`pdf_source: ads`, sin `eprint_version` ni `arxiv_id`) no
vuelve a romperse; «Identidad duplicada» no la lista. Sobre los 329 `.txt`, ninguna otra marca
cambia (medido: 1 de 161).

**Devolver si** alguna nota con `pdf_source: eprint` pierde la marca tras re-extraer (un sello real
sin fecha legible en el `.txt`).

## §#512 · v1.320.0 — publisher-first: el preprint sólo con `acepta_preprint`

```bash
python scripts/lint.py | grep -E 'PREPRINT habiendo|Se lee el PREPRINT'
python scripts/ingest_star.py gj_581          # o un append de prueba: bibcode publicado nuevo en extra_core
grep -B2 -A6 publicado-no-conseguido build/gj_581/missing_pdf.json
python scripts/triage.py gj_581 --acepta-preprint <bib> --reason "prueba"   # imprime, no escribe
```

**Esperado:** sin aceptaciones, la categoría #298 queda igual (medido: 122 → 122, mismos stems) y
`preprint_aceptado` en 0. Re-correr la cadena no re-baja nada (178 de los 179 retenidos ya tienen PDF
en disco). Un core publicado nuevo que el editor no entrega aparece en `missing_pdf.json` como
`publicado-no-conseguido` con `doi`, `editor` y `eprint`, y el cierre de `fetch_pdf` lo lista con las
dos salidas; NO aparece bajado desde arXiv. Pegar el bloque de `--acepta-preprint` y re-correr baja
el eprint y el lint lo mueve a `preprint_aceptado`.

**Devolver si** `fetch_arxiv`/`fetch_pdf` bajan un eprint de un bibcode publicado sin
`acepta_preprint` (`build/<slug>/pdf_source.json` con `eprint` para ese bibcode), si el residuo pierde
el `estado` de #358 para un publicado SIN eprint a la vista, o si un `acepta_preprint` mal formado
tumba el lint en vez de salir *no evaluado*.

## §#513 · v1.321.0 — la primera copia del PDF del editor

Sobre un paper con `publicado-no-conseguido` en `build/<slug>/missing_pdf.json` y el PDF del editor
en mano:

```bash
python scripts/replace_pdf.py <bib> <ruta.pdf> --source publisher --slug <slug> --reason "<motivo>"
python scripts/lint.py | grep -B1 -A3 '<bib>'
```

**Esperado:** el PDF queda en `raw/pdfs/<slug>/`, el `.txt` extraído, la nota con `pdf:`,
`pdf_sha` y `pdf_source: publisher`; ni `pdf_reemplazo` ni `_paginacion`; el lint no lo lista en
«PDF sin procedencia» ni en #298. Re-correr `extract_fulltext <slug>` no cambia `pdf_source`.

**Devolver si** la nota queda con `pdf_source: null`, o si el comando escribe algo al rehusar.

## §#514 · v1.322.0 — el chaining no re-propone un `--drop-core`

```bash
python scripts/query_ads.py gj_581
python scripts/triage.py gj_581
```

**Esperado:** 0 candidatos pendientes; si el grafo de citas vuelve a traer `2012ApJS..200...15A`,
cuenta en «N ya descartados antes» y no en la cola.

**Devolver si** un bibcode con decisión `descartado` de cualquiera de los dos carriles (`chaining`,
`sujeto`) aparece como candidato pendiente.

## §#515 · v1.323.0 — `quote_owner` no atribuye a una fuente que no toca la cita

```bash
python scripts/lint.py
python scripts/contrast.py --validar
```

**Esperado:** «Cita textual que no está en su fuente» baja de 43 a 41: salen `hd_40307` L518 y
`ica-ruido` L716 («the exact recovery…»); `hd_40307` L870 queda, pero nombrando `2016A&A...585A.134D`.
`contrast` sigue en rc 0.

**Devolver si** alguna otra cita de esa categoría cambia de fuente nombrada, o aparece una nueva.

## §#517 · v1.325.0 — `refresh_issues` rehúsa en la instancia

```bash
python tools/refresh_issues.py
git status --short tools/
```

**Esperado:** rc 2 con «esto es una INSTANCIA (remote `upstream` declarado)» y `git status` sin
`tools/issues.json`. Lo mismo con `python tools/mutar.py --todo --ratchet` (rehúsa antes de mutar).

**Devolver si** `tools/issues.json` o `tools/mutacion-ratchet.yaml` quedan modificados, o si alguna
de las dos corre en la instancia.

## §#518 · v1.326.0 — la copia bloqueada del editor, una vez y con su comando

```bash
python scripts/fetch_pdf.py gj_581
python -c "import json;[print(m['bibcode'],m['estado'],m['copias_libres']) for m in json.load(open('build/gj_581/missing_pdf.json'))]"
```

**Esperado:** `2009A&A...497..583Z` con **una** entrada en `copias_libres`, `src: publisher`, y en la
salida la línea «la bloqueada es la copia del EDITOR» con `python scripts/replace_pdf.py
'2009A&A...497..583Z' <ruta.pdf> --slug gj_581 --source publisher --reason "…"`.

**Devolver si** una URL aparece dos veces, o si una `publishedVersion` bloqueada sale sin el comando.

## §#516 · v1.327.0 — `cita_revisada`: firmar la cita confirmada en la página

```bash
python scripts/lint.py
python scripts/contrast.py --validar
```

Pegar, en la nota de cada cita releída verbatim en el PDF (las 36 de `#220` y las 9 de `#333` de
STATUS §3g), la entrada que el reporte imprime al lado del hallazgo, llenando `pagina` y `motivo`.

**Esperado:** `#220` y `#333` bajan a lo no firmado (las 5 de #515 no se firman: se arreglan); la
sección «Cita CONFIRMADA en la página» las lista con su página y motivo; `contrast` las cuenta en
«resueltas» y deja de imprimirlas. Reemplazar el PDF de una fuente firmada (`replace_pdf`) o
editar una cita firmada la devuelve y nombra la firma en «`cita_revisada` que no cubre».

**Devolver si** una firma con `<pág.>` sin llenar exime, si una cita firmada sigue listada en `#220`/
`#333` (o en `contrast`), o si una firma aparece huérfana sin que haya cambiado ni la cita ni el PDF.

## §#513 (reabierto) · v1.328.0 — la fuente que llegó sale de «Fuentes pendientes»

```bash
python scripts/make_notes.py --restamp-pdf-links
python scripts/lint.py
```

**Esperado:** «Fuentes pendientes» baja de 5 a 4 (sale `2009A&A...497..583Z`) y la nota pierde sólo
`pending_source`/`pending_motivo`. En adelante `replace_pdf --slug`, `fetch_pdf` y `make_notes <slug>`
la sacan solos.

**Devolver si** otra nota cambia, o si una nota sin PDF en disco pierde la marca.

## §#519 · v1.329.0 — «vista SÓLO del abstract» se juzga por sujeto

```bash
python scripts/lint.py
```

**Esperado:** `📄 Vista construida SÓLO del abstract` baja de 10 a 9 (sale `2026RAA....26g5019B`,
releído del PDF con `enfasis`). Ninguna otra categoría cambia.

**Devolver si** sale una nota cuyo sujeto no tiene ninguna lectura `fuente: pdf` con fecha.

## §#520 · v1.330.0 — `solo_abstract: <motivo>` para un resumen de congreso

Agregar al frontmatter de `2022cosp...44..588J` y `2022eas..conf.1709L`
`solo_abstract: "<motivo>"` y correr `python scripts/lint.py`.

**Esperado (medido en copia):** citas no verificables 9 → 5 · vista SÓLO del abstract 9 → 7 · vista
SIN fuente en disco 10 → 8 · cita NO EVALUABLE 13 → 12 (la de `ica` L480 se evalúa contra el
`## Abstract` y pasa) · la categoría nueva *Fuente que ES su abstract* lista las 2.

**Devolver si** otra categoría cambia, o si la cita de L480 cae en otra categoría de cita.

## §#521 · v1.331.0 — el empalme de columnas reanuda en la OTRA columna

```bash
python scripts/contrast.py --validar
python scripts/lint.py
```

**Esperado (medido en copia):** `contrast --validar` rc 1 → **0** (sale el ⛔ de
`2013A&A...557A..93F` L241). «con el `.txt` en contra» 535 → 460: los 75 que salen son empalmes
(pies de página, cabeceras de revista, datos de figuras, referencias). En el lint, 4 firmas
`cita_revisada` pasan a *no cubre ningún hallazgo* (38 → 42): `harps-drs` (2016A&A...585A.134D,
2021A&A...653A..43C), `indicadores-actividad` (2011A&A...528A...4B) y `gj_581`
(2012arXiv1211.1280T). Eran empalmes firmados y ya no disparan: se sacan esas entradas.

**Devolver si** sale un ⚠ cuya cola del `.txt` es la misma frase con otra palabra (eso es un verdadero
positivo), o si vuelve una cola corta (<24 caracteres) a perdonarse.

## §#522 · v1.332.0 — la ronda que limpia un veredicto malo anota `→corregida`

```bash
python scripts/lint.py
# en el tag v1.411.3 (#624):
#   write_verif_sidecar.py --migrate-verdict-chain --todo --dry-run
#   write_verif_sidecar.py --migrate-verdict-chain --todo
#   write_verif_sidecar.py --migrate-verdict-chain --todo   # idempotente
python scripts/lint.py
```

**Esperado (medido en copia):** antes de migrar, *Bloque de verificación incompleto* 0 → **9**
(una línea por nota: `ica-ruido` 13, `hd_40307` 10, `rv-doppler` 9, `ica` 5, `icasso` 3,
`harps-drs` 2, `deteccion-estadistica` 2, `gj_667c` 2, `indicadores-actividad` 1); ninguna otra
categoría cambia. El migrador re-encadena **47** celdas de 2064 filas en 18 notas (la segunda corrida:
0); la suma de cabeceras pasa de 4 → **40** contradicen y 4 → **15** no-soportadas, todas resueltas,
y las siete notas que publicaban «0 contradicen» dejan de hacerlo. Sólo cambia la celda `Veredicto` y
la cabecera de la sección; la fecha del bloque se conserva. Después de migrar el lint vuelve al
reporte de antes (la categoría a 0).

**Devolver si** cambia otra columna además de `Veredicto` (salvo el re-truncado de un extracto largo
al re-emitir, que ya hacían `--resolver`/`--migrate-condition-prefix`), o si alguna celda migrada
queda `→soportada` al final.

## §#524 · v1.334.0 — el probe que decide un recorte deja rastro (`probes:`)

```bash
python scripts/lint.py
```

**Esperado (medido en copia):** categoría nueva *Corpus declarado sin el probe del que se recortó*
con **3** temas (`rv-doppler`, `deteccion-estadistica`, `indicadores-actividad`); la declarada
(`corpus_sin_probe`) en 0. Ninguna otra categoría cambia. Para cerrarla: re-correr el probe de cada
recorte con `python scripts/query_ads.py <slug> --theme --probe "<query>" --registrar --criterio
"<recorte>"` (escribe `probes:` en `vault/config/registro/<slug>.yaml`), o declarar
`corpus_sin_probe: <motivo>` en el tema si el probe no se puede registrar (medido en copia sobre
`rv-doppler`: 3 → 2 y la declarada 0 → 1).

**Devolver si** aparece un tema con `query:` poblada o `source:` ≠ `ads`, o si `--registrar` toca
otra sección del registro.

## §#523 · v1.333.0 — sujeto sintetizado sin `sintesis:` en el registro

```bash
python scripts/lint.py
```

**Esperado:** la categoría nueva *Síntesis sin declarar* lista **3** sujetos (`rv-doppler` 31,
`indicadores-actividad` 33, `harps-drs` 26 sintetizados). Ninguna otra categoría cambia. Cerrarla es
`python scripts/triage.py <slug> --sintesis --n-papers <N>` + `make_notes.py <slug> --theme` por
sujeto (medido en copia: con `rv-doppler` declarado baja a 2).

**Devolver si** aparece una estrella (las 3 ya declaran `sintesis:`) o un sujeto sin papers
`sintetizado` en su roll-up.

## §#525 · v1.335.0 — notación fuera de `$…$` en el inventario, y el prompt que la pide

```bash
python scripts/lint.py
python scripts/extraction_prompt.py <slug> <bibcode> | grep -n '#525'
```

**Esperado (medido en copia):** categoría nueva *Notación sin renderizar* con **5** filas —`gj_581`
(`10^-128`), `deteccion-estadistica` ×3 (`F^M`, `10^−3`, `10^-0.13`), `indicadores-actividad`
(`−0.33y^3`)—, las 5 notación cruda de verdad. Ninguna otra categoría cambia. El prompt nuevo pide
`$…$` y tildes fuera de «…». Se cierra re-tipeando SÓLO la notación a `$…$`.

**Devolver si** aparece una fila con `H$\alpha$` u otra matemática ya entre `$`, o texto de «…».
**Esperado:** la categoría nueva *Síntesis sin declarar* lista **3** sujetos (`rv-doppler` 31,
`indicadores-actividad` 33, `harps-drs` 26 sintetizados). Ninguna otra categoría cambia. Cerrarla es
`python scripts/triage.py <slug> --sintesis --n-papers <N>` + `make_notes.py <slug> --theme` por
sujeto (medido en copia: con `rv-doppler` declarado baja a 2).

**Devolver si** aparece una estrella (las 3 ya declaran `sintesis:`) o un sujeto sin papers
`sintetizado` en su roll-up.

## §#526 · v1.336.0 — lo refutado en la extracción deja de servirse pegable

```bash
python scripts/write_verif_sidecar.py vault/wiki/concepts/methods/deteccion-estadistica.md \
  --refutar-extraccion 0c20c8bbc1:2015MNRAS.446.1478B --texto "grilla aleatoria" \
  --reason "la fuente dice grilla no uniforme refinada adaptativamente, no aleatoria (pp. 1484-1485)"
python scripts/contrast.py deteccion-estadistica --grep aleatori --filas
```

**Esperado (medido en copia):** el primer comando marca 1 extracción (`ground_truth[7].que`,
`ejes.method`); repetirlo dice «0 marcadas · 1 ya lo estaba» y el JSON no cambia. `--filas` pasa de
4 filas pegables a **3** + la línea `⛔ … NO se sirve como pegable` y el cierre
`1 fila(s) REFUTADA(s)`. `harvest_views deteccion-estadistica --theme --paper 2015MNRAS.446.1478B
--force --dry-run` pasa de «1 cosechada, +2/-2» a «la vista NO se re-escribe». Lint y
`contrast --validar`: sin cambios.

**Devolver si** otra fila deja de salir, o si el lint cambia alguna categoría.

**Re-entrega v1.338.0 (devuelto 2026-09-25: «1 cosechadas, +3/-1»).** La sección se rehusaba pero
`vistas[]` se re-fechaba (`fecha` → hoy + `previa`). Esperado ahora: el mismo `--dry-run` da
**«0 cosechadas, 1 sin cambios»**; sin `--force` sobre el slug, la única diferencia es que ese paper
pasa de un rechazo genérico por `fecha` al aviso de `_refutado`.

## §#527 · v1.337.0 — `apply_fixes` devuelve los bloques que se pidieron

Sobre una COPIA de `concepts/methods/deteccion-estadistica.md`, un JSON de fixes por caso y
`python scripts/apply_fixes.py <copia> <dir> --write`: (1) un párrafo como `nuevo` con `\n\n`
adentro; (2) un `nuevo` que el ancho 100 corta justo antes de `- CS^2 [[bib]].`; (4) sacar de un
ítem la cláusula con su `[[bibcode]]`, sin y con `"retira": ["<bib>"]`.

**Esperado (medido en copia, 212 pares / 210 bloques):** (1) rehúsa y pide lista (antes: aplicaba,
212 → 212 pares y el párrafo fundido); la misma partición como lista pasa, 210 → 211 bloques. (2)
aplica con 210 → 210 bloques y 0 párrafos sin cita (antes: 210 → 211, un ítem espurio se llevaba la
cita). (4) sin `retira` rehúsa; con `retira` escribe, 212 → 211 pares.

**Devolver si** un fix que antes aplicaba limpio ahora se rehúsa sin traer `\n\n` ni abrir bloque.

## §#528 · v1.339.0 — el ancla de `warn_revisada` es el bloque, no el párrafo

```bash
# make_notes.py --migrate-warn-anchor   ← en el tag v1.411.3 (#624)
python scripts/lint.py
```

**Esperado (medido en worktree sobre `5b3f637`):** 9 anclas re-firmadas y **1 declarada**
(`ica-ruido` · `bloque_con_varios_hechos` · `8237e326e5` → 3 bloques); la segunda corrida re-firma 0.
En el lint, los dos hits de `hd_40307` L923/L946 salen con anclas **distintas**. «Bloque con más de un
hecho» 10 → 13, revisadas 105 → 102, huérfanas 10 → 11; fuga y costura sin cambios. Los 3 hits
de `ica-ruido` se re-revisan y se firma el ancla de cada bloque.

**Devolver si** cambia otra categoría, o si la segunda corrida re-firma algo.

## §#529 · v1.340.0 — la primera ingesta frena antes de bajar

Declarar en `themes.yaml` un tema nuevo de prueba con `query:` y correr
`python scripts/ingest_theme.py <slug>` (sin `--yes`); después, sacar el tema.

**Esperado (medido en worktree sobre `f1704cf`, query `abs:"chromatic index" abs:"radial velocity"`):**
rc 1 después de `query_ads`, sin ningún `fetch_*`. Se imprime «PRIMERA ingesta … 9 core por bajar»,
la lista con publicado/sólo eprint, revista, DOI y «ya en disco», y los cuatro pasos (recortar,
publicados, `--acepta-preprint`, `--yes`). Los PDFs de `vault/raw/pdfs` no cambian. Un refresh de
cualquier sujeto existente **no** frena por esto.

**Devolver si** un sujeto ya ingestado frena como primera ingesta, o si algo se baja antes del `--yes`.

## §#530 · v1.340.1 — primero la cadena, después el residuo al usuario

Repetir la receta de §#529 (tema nuevo de prueba, sin `--yes`).

**Esperado:** el mensaje de la guardia nombra, en este orden, recortar → `--yes` → rescate manual →
lo que falte de `build/<slug>/missing_pdf.json` → `--acepta-preprint`. Sin la lista de publicados como
pedido previo. En una corrida con `--yes` que deje residuo `publicado-no-conseguido`, cada entrada
imprime sus `copia libre (<src>): <url>`.

**Devolver si** el mensaje o `cadena-ads.md` le piden al usuario PDFs antes de `--yes`.

## §#531 · v1.341.0 — la carátula de repositorio corre los localizadores

```bash
python scripts/lint.py                       # categoría «PDF con la CARÁTULA de un repositorio»
python scripts/query_ads.py hd_41248         # re-query: el ads.json gana `page_count`
```

**Esperado (medido en worktree sobre `fc09fb4`):**
- La categoría nueva lista **3** notas de `ica`: `1994SigPr..36..287C`, `2009Icar..201..504M` y
  `2025A&A...701A..17C`. Las tres tienen «To cite this version» en la página 1 del PDF. Se cierran
  quitando la página 1, instalando con `replace_pdf.py` y re-paginando.
- `replace_pdf.py` sobre un PDF con carátula de HAL rehúsa e imprime el comando `mutool merge`.
- Con el `ads.json` refrescado, al instalar un `--source publisher` avisa si las páginas no
  coinciden con ADS. De los PDFs de `hd_41248` y `gj_674`, sólo avisaría `2010EAS....42..131F`
  (6 contra 5, página al final).

**Devolver si** la categoría lista un PDF sin carátula, o si un `publisher` que coincide con ADS avisa.

## §#532 · v1.341.1 — instalar un PDF lo saca del residuo

Sobre una COPIA con `build/<slug>/missing_pdf.json`: instalar con `replace_pdf.py` uno de los
bibcodes listados (primera copia con `--slug`, o reemplazo).

**Esperado:** la salida dice «sale del residuo `missing_pdf.json` de: <slug>» y el archivo ya no lo
lista (medido: `hd_41248`, 6 → 5). Con `--dry-run` no cambia nada. El residuo real de la instancia
lista PDFs ya instalados hasta que se re-corra `fetch_pdf hd_41248`: eso es de antes del fix.

**Devolver si** una instalación deja el bibcode en el residuo, o si saca otro.

## §#533 · v1.342.0 — dos numeraciones, cada una con la suya

Sobre una COPIA previa a `5be796f`: reinstalar los 3 PDFs de `ica` sin carátula con `replace_pdf`,
emitir las rondas (`repaginate.py <bib> --out …`) y aplicar resultados cuya `pagina` sea una lista
por numeración.

**Esperado:** el prompt de cada item con varias numeraciones lo dice y pide lista (59 de 69).
`--apply` escribe `p. 288 (PDF p. 2)` (antes quedaba `(PDF p. 3)`), rehúsa una `pagina` que sea un
localizador entero (`§3.2, p. 13 …`) o que traiga menos numeraciones que el item, y separa
«confirmado(s) sin cambio» de «reescrito(s)». Contra la corrección a mano quedan 6 localizadores no
adyacentes a una cita (hueco aparte) y la corrección de contenido de Comon.

**Devolver si** una numeración queda vieja en un item que se contó como reescrito.

**Re-entrega v1.344.0 (devuelto 2026-09-25).** (1) Una respuesta con rango (`"290-291"`) se chequea
como rango: los 4 rehusados de Comon tendrían que pasar. (2) Un token con varias páginas
(`p. 299, p. 304`) pide una por página: `aporte@7` y `hueco@3` piden lista de 2. (3) Un
`pagina: null` en prosa **no** toca el texto: el localizador queda intacto y el hueco va a
`_repaginado.huecos` con su motivo. En un `linea` el hueco sigue yendo al campo (#494). El
apply reemplaza sólo las ETIQUETAS numéricas: `p.`/`pp.`, separadores y calificadores quedan como
estaban.

## §#534 · v1.343.0 — la relectura enumera también los localizadores sueltos

Mismo armado que §#533 (copia previa a `5be796f`, los 3 PDFs de `ica` sin carátula).

**Esperado:** `repaginate.py <bib> --out …` emite **81 / 31 / 26** ítems (Comon / Icarus /
Charpentier), con ids `ruta@k` para los sueltos, que llevan su contexto en `valor`. Aplicadas las
páginas por numeración, sólo Comon difiere de la corrección a mano: la corrección de contenido y
el `«p. 304 (PDF p. 19)»` que está dentro de una cita.

**Devolver si** la deuda se cierra con un localizador suelto sin releer, o si se reescribe uno
dentro de «…».

## §#535 · v1.345.0 — reabrir los sueltos de los cierres anteriores a #534

```bash
python scripts/repaginate.py --list
python scripts/lint.py        # categoría de deuda de paginación
```

**Esperado (medido en worktree sobre `3a05aed`):** 78 extracciones · 2123 localizadores, cada una
marcada «`_repaginado` sin `alcance`: sueltos sin releer (#535)». El lint lista las mismas 78 y rc 0,
porque es backlog. La ronda de una de ellas emite sólo sus sueltos (ids `ruta@k`). Al aplicarla, el
`_repaginado` conserva su fecha y gana `alcance: sueltos`. La relectura de las 2123 es trabajo de la
instancia; el template no la corre.

⚠ Un cierre hecho con v1.343.0–v1.344.0 **también reaparece**: esas versiones ya enumeraban los
sueltos, pero no estampaban `alcance`, y la marca no guarda la versión. Releerlo sólo los confirma.

**Devolver si** una extracción cerrada con v1.345.0 o posterior aparece en la lista, o si la ronda
emite ítems que no son sueltos.

## §#536 · v1.346.0 — `--drop-core` sale de `## Métodos aplicados` y de la matriz

```bash
python scripts/make_notes.py hd_41248
python scripts/make_notes.py --restamp-matrix
```

**Esperado (medido en una copia de la bóveda):** `## Métodos aplicados a esta estrella` de
`hd_41248` pasa de 117 a **101** aplicaciones y deja de listar `3SD`, `astrometric orbit fitting` y
`genetic algorithm`. La matriz pierde 16 celdas y la columna `hd_41248` pasa de 11 a 9 papers con
`methods`. `## Papers` sigue listando los dos papers como `excluido a mano` (#116).

**Devolver si** un paper con `--drop-core` sigue aportando métodos o datos a la ficha de esa
estrella, o si desaparece de la columna de OTRA estrella que no lo descartó.

## §#537 · v1.347.0 — `apply_fixes` no re-envuelve tablas ni blockquotes

Con la próxima corrección de `audit-note`/`verify-citations` cuyo `nuevo` sea una lista con una tabla
o un blockquote:

```bash
python scripts/apply_fixes.py <nota.md> <dir-de-fixes> --write
```

**Esperado:** `✂ el bloque se PARTE en N`, y la tabla y el blockquote quedan en el archivo tal como
venían en el JSON: una fila por línea y un `>` en cada línea. La prosa se sigue re-envolviendo a
100 columnas.

**Devolver si** una tabla, un blockquote, un fence o un `$$…$$` de `nuevo` queda re-envuelto, o si un
elemento de prosa deja de re-envolverse.

## §#539 · v1.348.0 — `--solo-nuevos` re-verifica la fila corregida

```bash
python scripts/reverify_subset.py vault/wiki/stars/<slug>.md
python scripts/verify_fanout.py vault/wiki/stars/<slug>.md --out build/<slug>/verif/rN --solo-nuevos
```

**Esperado:** tras corregir bloques cuya fila era `no-soportada`, `contradice` o `acota` sin
`→resuelta`, esos pares salen **a re-verificar**, aunque el texto se parezca. `reverify_subset`
imprime «de ésos, N con fila parecida cuyo veredicto exigía acción». Además,
`write_verif_sidecar --reanclar` rehúsa esos pares y una ronda acotada no les arrastra la fila
vieja. Medido sobre `toliman` reconstruida: pasa de 2 a 6 pares. Las filas `soportada` sin `acota`
pendiente siguen re-anclándose.

**Devolver si** un par corregido cuya fila exigía acción queda entre los re-anclables, o si una fila
`soportada` sin `acota` pendiente pasa a re-verificar sólo por una edición.

## §#542 · v1.352.0 — los tests de `--ratchet` fijan el guardia de instancia

```bash
python -m pytest tests/test_mutar.py -q
```

**Esperado:** verde con el remote `upstream` declarado. Un fixture `autouse` fija
`lint.is_instance` en `False` (el test de instancia lo pisa con `True`) y hace fallar a cualquier
test que llegue a `git remote` del clon real.

**Devolver si** algún test de `test_mutar.py` falla en la instancia y pasa en el template.

## §#543 · v1.353.0 — el lint cruza la firma de un `refuta`

```bash
python scripts/lint.py | grep -A4 "REFUTA un reclamo\|ya FIRMADO"
python scripts/proposals.py hd_41248
```

**Esperado:** `reclamo_refutado (0)` y `2023A&A...674A..10H` en la categoría nueva
`reclamo_refutado_firmado` («visible, no es deuda»), con el motivo del `--drop-core`. `proposals.py`
sin cambios.

**Devolver si** un par firmado sigue en la deuda, o si un sujeto cuyo nombre no resuelve a slug sale
como firmado.

## §#540 · v1.354.0 — el archivo que lee el juez también pasa la red de arqueología

```bash
grep -nE "Medido|[0-9]+ de [0-9]+ |1\.[0-9]+\.[0-9]" .claude/skills/verify-citations/reference/juez.md
python -m pytest tests/test_verify_fanout.py -q -k arqueologia
```

**Esperado:** el grep vacío; las mediciones pasaron a `reference/historia-veredictos.md`. El test
recorre cada `.claude/skills/…md` que el prompt generado manda a leer, y la regex atrapa además
«medido sobre N», «medido: N» y «en X.Y.Z». Con el `juez.md` de v1.351.0 da 5 hits.

**Devolver si** el prompt del extractor o el juez vuelven a narrar una medición sin que el test lo
note, o si la regex atrapa un localizador.

## §#566 · v1.369.0 — el extracto no corta dentro de una cita `«…»`

Sin migración: los `.verif.md` existentes no se reescriben. Cada fila se re-corta sola la próxima
vez que `write_verif_sidecar.py` re-escriba ese hermano (todas sus filas pasan por
`truncate_claim`, también las que se llevan fuera del alcance de la ronda; la excepción es la fila
que exigía acción sobre un bloque que cambió, que se lleva TAL CUAL hasta que una ronda la juzgue,
#539/AUD-543).

```bash
python - <<'PY'
import sys, glob; sys.path.insert(0, 'scripts'); import lib_blocks as lb
n = 0
for f in glob.glob('vault/wiki/**/*.verif.md', recursive=True):
    for r in lb.parse_verif_table(open(f, encoding='utf-8').read()) or []:
        c = r.claim
        if c.endswith('…') and c.count('«') > c.count('»'):
            new = lb.truncate_claim(c[:-1] + ' ' + 'z' * 400)
            n += new.count('«') > new.count('»') and not new.endswith('z' * 400)
print('abiertas tras re-cortar:', n)
PY
```

**Esperado:** `abiertas tras re-cortar: 0` (antes: 544 de 3004 filas en 21 hermanos). Dos filas de
`ica.verif.md` abren con `*«` y no tienen corte seguro: al re-escribirse vuelven **enteras**.

**Devolver si** una fila re-escrita termina con `«` abierta o con un `»` que la fuente no cierra ahí.

## §#564 · v1.370.0 — la paginación de actas con guion es un localizador

Sin migración. Medir:

```bash
python -c "import sys,json,re;sys.path.insert(0,'scripts');import lib_config as c
s=open('vault/raw/extraccion/ica-ruido/1999scas....5...16H.json',encoding='utf-8').read()
l=re.findall(r'pp?\. V-\d+(?:[–-]V-\d+)?',s);print(len(l),sum(bool(c.page_locators(x)) for x in l))"
```

**Esperado:** `58 58`. El «= p. N del PDF» que se agregó a mano en `ica-ruido.verif.md` ya no hace
falta (sacarlo es opcional: la fila sigue siendo legible con las dos numeraciones).

**Devolver si** `p. 5-16` deja de leerse como rango `('5','16')`, o si `V-61` se pliega a `V61`.

## §#568 · v1.371.0 — borrar un bloque es `nuevo: null` + `retira`, dentro del escritor

Sin migración. En un worktree desechable de la instancia en `5f1c2250` (antes del vaciado ad-hoc),
armar un JSON de fixes con cada fila citada de `## Inventario por eje` de `ica-constrained` como
`{"viejo": <fila>, "nuevo": null, "retira": [<sus bibcodes>]}` y correr
`python scripts/apply_fixes.py <nota> <dir> --write`.

**Esperado:** 16 fixes aplicados, `pares: 70 → 54`, sin línea en blanco doble; quedan encabezado y
separador de la tabla. Con `"nuevo": ""` o `[]`, o con un `retira` que no es exactamente el
conjunto de bibcodes de la fila, falla y no escribe.

**Devolver si** un `null` sin `retira` escribe, o si los pares bajan más que `|retira|`.

## §#563 · v1.372.0 — la tabla estampada se compara entera, no por sus links

```bash
python scripts/lint.py | grep -A6 "Lista de papers desactualizada"
python scripts/lint.py | grep -A3 "index.md\` desactualizado"
```

**Esperado:** sin migración. En HEAD sigue saliendo sólo `ica` (cambió de universo), ahora con el
encabezado viejo → nuevo además de los `faltan`. Sobre un árbol en `5f1c2250` sale también
`pca-clasico` («cambió la fila de 2014arXiv1404.1100S», encabezado `3 · 2` → `3 · 3`). Las cuatro
tablas de ficha nuevas en el detector (`## Planetas`, `## Indicadores…`, `## Métodos aplicados…`,
`## Datos públicos`) no agregan hallazgos en las 7 fichas. Si alguno sale, se cierra con el
`make_notes.py <slug>` que nombra el hallazgo.

**Devolver si** una ficha recién estampada reporta alguna de sus tablas, o si un `Estado` que cambió
no sale.

## §#565 · v1.373.0 — un eje con valor multilínea no corta el bloque **Ejes:**

Sin migración: el lector acepta la continuación **sin sangrar** de las notas ya escritas, así que no
hace falta re-estampar nada.

```bash
python scripts/lint.py | grep -A12 "254/#270"
```

**Esperado:** la categoría baja de 9 a 8 y `2023A&A...678A...2C` ya no aparece (su `method` ocupa
cinco líneas, `(a)`…`(e)`, y `detection`, `ml`, `simulation` están después). `--restamp-lente` no
agrega nada a esa nota. Una vista cosechada desde ahora sale con la continuación sangrada dos
espacios.

**Límite declarado:** `1984ApJ...279..763N` (vista `rv-doppler`) tiene un eje cuyo valor trae
párrafos separados por blanco y **sin** sangría; el lector lo da por terminado en el primer
párrafo. Hoy no cambia nada (es el último eje del bloque y no falta ninguno); si algún día
`--restamp-lente` tuviera que agregar un eje ahí, lo insertaría después del primer párrafo.
Re-cosechar esa vista lo deja sangrado.

**Devolver si** otra nota cambia de ejes contestados, o si `--restamp-lente` agrega algo a una nota
que antes no tocaba.

## §#567 · v1.374.0 — re-cosechar la misma lectura es «sin cambios»

```bash
for s in ica-constrained icasso ica-ruido pca-alta-dimension; do
  python scripts/harvest_views.py $s --theme --dry-run | grep "vistas:"
done
```

**Esperado:** ninguna línea con `RECHAZADAS` (antes 11/32/39/4 el 2026-10-03, por `txt`, `fecha` y
`lente`). Sin backfill: las 27 vistas cuyo `txt` apunta a otro slug tienen el mismo `.txt` byte a
byte y quedan como están. Sin `--dry-run` `icasso` cuenta 8-9 «cosechadas» en cada corrida (ver
mediciones: dos lentes que se disputan las ayudas de lectura, no es este issue).

**Devolver si** queda algún rechazo por `fecha`, por `lente` sin `lente` declarada en el JSON, o por
un `txt` cuyos dos `.txt` son iguales.

## §#561 · v1.375.0 — `entity.py` edita `themes.yaml`/`stars.yaml` sin perder comentarios

Sin migración. En un worktree desechable de la instancia:

```bash
grep -c "^\s*#" vault/config/themes.yaml vault/config/stars.yaml
python scripts/entity.py rename <estrella> <slug-nuevo> --yes
git diff --stat -- vault/config/themes.yaml vault/config/stars.yaml
grep -c "^\s*#" vault/config/themes.yaml vault/config/stars.yaml
```

**Esperado:** los mismos conteos de comentarios antes y después y un diff de **una** línea (`slug:`
en `stars.yaml`; la clave en `themes.yaml` para un tema). `delete` saca sólo el bloque de la entrada
(sus comentarios internos van con ella) y **nombra** el comentario de cabecera que queda arriba.

**Devolver si** cambia alguna línea fuera de la entrada, o si una entrada con forma rara (flow style,
comentario en columna 0 adentro) se escribe en vez de rehusar sin tocar nada.

## §#562 · v1.376.0 — `entity.py rename` deja la bóveda coherente o rehúsa

Sin migración. Si algún `vault/config/registro/<slug>.yaml` tiene un `slug:` distinto del nombre
del archivo (renombres viejos), corregilo a mano. En un worktree desechable de la instancia:

```bash
python scripts/entity.py rename <tema-con-concept-igual-al-slug> x --yes   # rc 1, no toca nada
python scripts/entity.py rename <estrella> <slug-nuevo> --yes
head -1 vault/config/registro/<slug-nuevo>.yaml
python scripts/lint.py --cierre <slug-nuevo>
python scripts/entity.py rename <slug-nuevo> <estrella> --yes && git status --short vault
```

**Esperado:** el tema rehúsa nombrando el caso y `git status` queda vacío; la estrella sale con
`slug: <slug-nuevo>` en el registro, `lint --cierre` en 0 (la deuda que queda es backlog/WARN y la
cierran los re-estampados que imprime), la lista de líneas con el slug viejo al final, y la vuelta
deja `git status` vacío.

**Devolver si** un rename con rc 0 deja un bloqueante nuevo en `lint --cierre <nuevo>`, o si
reescribe texto libre (`motivo`, prosa) por su cuenta.

## §#569 · v1.377.0 — otra lectura no pisa las ayudas de lectura ya escritas

Sin migración. Las notas que la re-cosecha de v1.374.0–v1.376.0 haya degradado (si se corrió sin
`--dry-run` y se commiteó) se recuperan desde git: `git log -p -- vault/wiki/papers/<bib>.md`.

```bash
for s in ica ica-ruido pca-clasico deteccion-estadistica; do
  python scripts/harvest_views.py $s --theme; done; git diff --stat -- vault/wiki/papers
```

**Esperado:** ninguna sección `## Conclusiones` / `## Traducción …` reemplazada (sólo merges add-only
de `methods`); avisos `no se pisa (#569)` donde otra lectura trae otro texto; la segunda corrida da
0 cosechadas. **Devolver si** una re-cosecha sin lecturas nuevas achica alguna ayuda de lectura.

## §#570 · v1.379.0 — `entity.py rename` renombra el tema con `concept == slug`

Sin migración. Reemplaza el rehúso de §#562 para ese caso. En un worktree desechable de la
instancia (con `scripts/` del template copiado ADENTRO del worktree):

```bash
python scripts/entity.py rename <tema> <tema>-x --yes        # imprime re-estampados y re-anclajes
python scripts/make_notes.py <tema>-x --theme && python scripts/make_notes.py --restamp-pdf-links
python scripts/make_notes.py --restamp-matrix && python scripts/make_notes.py --restamp-index
python scripts/write_verif_sidecar.py <nota> --reanclar        # cada una de las que imprimió, al final
python scripts/lint.py --cierre <tema>-x
```

**Esperado:** la nota y su `.verif.md` movidas, `concept:` nuevo en `themes.yaml` (comentarios
intactos), `lint --cierre` en 0 y el reporte completo con los mismos conteos por categoría que antes
del rename; la lista final sólo con texto libre, `methods` e historia del registro. Lo mismo con una
estrella. **Devolver si** reescribe un `methods`, un `motivo` o prosa, o si un conteo del lint cambia
(salvo «Operación sin entrada en `log.md`» hasta anotar el rename).

**v1.379.1:** además `temas[].tema` y `refuta` de las extracciones, `cola_tema[].tema` y `refuta` de
la nota. `grep -rn '"tema": "<tema>"' vault/raw/extraccion` tras el rename: vacío.

**v1.379.2:** también la forma flow (`- {tema: <tema>, …}`, `- {sujeto: <tema>, …}`): sembrada en
un paper, tras el rename `split_fm` lee el slug nuevo.

## §#571 · v1.380.0 — los snippets flow se pegan con cualquier valor

Sin migración. Re-cosechar un tema con propuestas #558 pendientes (o `harvest_views.py <slug>
--theme --dry-run`) y pegar cada línea `cola_tema: - {…}` / `no_sintetizado: - {…}` en un
frontmatter de prueba: `split_fm` tiene que leer el `motivo` igual al de la extracción, incluido el de
`2010ApJ...725..875I` (`$S_{HK}$`). **Devolver si** alguna línea emitida no parsea.

## §#572 · v1.380.1 — borrar el caption nombra las filas que heredan su cita

Sin migración. En un worktree desechable, sobre una nota con una tabla cuyas filas heredan la cita del
caption: un fix `nuevo: null` + `retira: [<bib>]` sobre el caption tiene que fallar con «borra el
ámbito de cita de N bloque(s)» (no el mensaje genérico de pares) y dejar el archivo byte a byte igual;
el mismo fix más uno por fila (`nuevo: null`, `retira: [<bib>]`) tiene que aplicar. **Devolver si**
el rechazo sigue siendo el genérico o si caption + filas en un lote se rehúsa.

## §#573 · v1.380.2 — el re-anclaje mira el bloque entero, no la ventana del extracto

Sin migración (no reescribe filas existentes: sólo cambia qué se re-ancla de acá en más). En un
worktree desechable: el repro del issue (fila de 2025A&A...696A.141H, `2c278ecf~1` vs `2c278ecf`)
tiene que dar `carry_needs_reverify → True`; `reverify_subset.py` sobre una nota cuyo bloque se
editó sin tocar números tiene que seguir re-anclándolo. **Devolver si** el repro re-ancla, o si
la proporción de pares que se manda a re-verificar tras una edición de forma (sin números) no es ~0.

## §#578 · v1.384.0 — `apply_fixes` inserta filas y mueve bloques

Sin migración. En un worktree desechable: convertir las `inserciones` a mano de un audit
(`{insertar_despues_de, filas}`) a fixes `{"n", "despues_de": <fila>, "nuevo": [filas]}` y correr
`apply_fixes.py <copia> <dir> --write`: los pares tienen que subir exactamente lo que agregan las
filas, y borrarlas de nuevo (`nuevo: null` + `retira`) tiene que devolver el archivo byte a byte. Un
`{"n", "mover": <bloque>, "despues_de": <ancla>}` (caso F2-08 de harps-drs) tiene que dejar los pares
iguales y volver byte a byte al moverlo de regreso. **Devolver si** una fila con celdas de más entra,
si los pares de una inserción no suman al piso, o si una ida y vuelta no reproduce el archivo.

## §#590 · v1.401.0 — la fuente original de un valor de segunda mano se propone

Sin migración (sólo lee). `python scripts/proposals.py` tiene que mostrar la categoría *📎 Fuente
ORIGINAL…* con población = valores de segunda mano de la bóveda (medido en Almagesto-Tesis: 3388, 396
no evaluables, top van Leeuwen 2007 con 35). Revisar a mano los ~10 primeros dueños: cada uno tiene que
estar **ausente** del corpus de verdad. **Devolver si** alguno está presente (falso ausente por la
clave apellido + año que no sea el caso preprint declarado), o si un dueño presente en una celda con
`[[bibcode]]` aparece en la lista.

## §#590 · v1.401.1 — el preprint citado casa con el publicado si la celda lo marca

Sin migración. `python scripts/proposals.py`: «Bonfils et al. (2011, submitted)» ya no figura (es
2013A&A...549A.109B); «Mayor et al. (2008)» y «Bonfils et al. (2012)» sin marca siguen (límite
declarado). **Devolver si** un dueño REALMENTE ausente desaparece de la lista por el corrimiento de año.

## §#590 · v1.402.0 — el valor de segunda mano se busca en el texto de su dueño

Sin migración (sólo lee). `python scripts/proposals.py`: categoría *🔎 Valor de segunda mano que el
texto de su dueño B no muestra* (medido en una copia: 1643 con dueño, 801 no evaluables, 110 filas).
Abrir el PDF de B para ~10 filas y clasificarlas: B dice el número (falso aviso del `.txt`) · B dice
OTRO número (hallazgo real en la vista de A) · B no es el dueño (mala resolución). **Devolver si**
los falsos avisos son la gran mayoría sin una causa común arreglable, o si una fila con el número
literal en el `.txt` de B aparece en la lista.

## §#590 · v1.402.1 — el número de B se busca sin el filtro de la celda, con truncado y a cualquier precisión

Sin migración. `python scripts/proposals.py`, categoría 🔎: 1643 / 801 / **93** filas (eran 110).
Plavchan 8.46321, Léger 0.853585 y Jenkins 2.97 ya no tienen que aparecer. **Devolver si** queda
alguna fila con el número literal (o su redondeo o truncado) en el `.txt` de B.

## §#591 · v1.403.0 — lo verificado en el PDF de B se firma

Sin migración. Tomar 2–3 filas de 🔎 ya verificadas a mano en #590 (p. ej. Toledo-Padrón 2019, 3846 d
= 10.53 yr, pp. 11/14) y firmarlas en la nota de A:
`segunda_mano_verificada: [{ref: <B>, que: <qué como lo imprime proposals>, localizador: p. 14, motivo: …}]`.
`python scripts/proposals.py`: esas filas salen de lo pendiente y aparecen en «✓ ya FIRMADA(s)»; una
firma con un `que` que no corresponde sale como huérfana; sin `localizador`, `lint.py` bloquea
(`fm_broken`). **Devolver si** pegar el `qué` tal como lo imprime proposals no casa, o si una firma
válida sigue dejando la fila pendiente.

## §#591 · v1.403.1 — la firma huérfana no se esconde en el tope

Sin migración. Con una `segunda_mano_verificada` de `que` ajeno, `python scripts/proposals.py` la
muestra **primera** en 🔎, aunque la categoría pase el tope de 25. **Devolver si** queda dentro del
«… y N más».

## §#592 · v1.404.0 — un campo de firma es texto, no «lo que quede tras `str()`»

Sin migración (medido en Tesis: 0 firmas mal formadas). Repetir las cinco filas de la medición del
issue: `localizador: [7]`, `que: ['q']`, `ancla: [1]`, `pagina: [7]` y el `<…>` sin completar tienen
que dar frontmatter inválido (bloqueante). Lo mismo para `motivo: [m]` en `acepta_preprint`
(aborta) y en `metadata_revisada` (`rota`), y `data_availability` con `localizador: [4]` vuelve a
backlog. **Devolver si** alguna pasa, o si una firma legítima de Tesis (número de página, fecha
YAML, autores como lista en `metadata_revisada`) empieza a bloquear.

## §#593 · v1.405.0 — `pages` del `bibtex` contra una segunda autoridad

Sin migración; el backfill es de red. `python scripts/fetch_bibtex.py` (toda la bóveda: estampa
`bibtex_segunda_autoridad` en las ~500 notas con `doi` y bloque no-Crossref, una consulta a Crossref
por nota). Después `python scripts/lint.py | grep -A12 "exportación oficial dicen cosas distintas"`:
tienen que salir las 8 del issue (o las que Crossref resuelva hoy), ninguna con la misma primera
página. Firmar 2 con `fetch_bibtex.py --paper 2017isbi.conf...31K --firmar --campo pages --motivo
"el PDF imprime pp. 81–84"` y `--paper 2010OLEB...40..591P` (el caso en que Crossref no gana) →
pasan a `bibtex_drift_firmado`. **Devolver si** aparece un falso positivo por formato (`L12`,
`e1234`, rango con otro guion), si alguna corrida estampa sobre una caída de Crossref, o si
re-correr re-consulta las ya estampadas sin `--force`.


## §#624 · v1.412.0 — los migradores de un solo uso salen de HEAD; los detectores, a una tabla

```bash
python scripts/lint.py          # antes del merge y después: mismo rc, mismos conteos
```

**Validar:** los conteos del lint son **iguales** antes y después del merge, salvo la fusión
declarada: las diez categorías de schema retirado (`old_facets`, `old_bearing`,
`campos_txt_viejos`, `old_no_sintetizado`, `old_disputes`, `legacy_triage`, `old_registro`,
`vistas_schema_viejo`, `verif_inline`, `old_verif_template`) son ahora **una**,
`## ⛔ Schema retirado …`, con la suma de sus conteos (medido en el template sobre la instancia:
0 → 0). Su población declara las tres (papers · entidades · registros). `make_notes.py --help`
ya no lista los migradores; `--restamp-abstracts` y `--clean-catalog-markup` siguen.

**Devolver si** cambia cualquier otro conteo, si el rc cambia, o si una receta del lint manda a
un flag que HEAD no tiene sin nombrar el tag `v1.411.3`.


## §#623 · v1.413.0 — un solo cargador para las listas de mapas con motivo

```bash
python scripts/lint.py          # antes del merge y después: mismo rc, mismos conteos
```

**Validar:** la salida del lint es **idéntica** antes y después del merge (medido en el template
sobre la instancia: 162 categorías, 5433 hallazgos, rc 0 en los dos lados) y la config sigue
cargando: `extra_core`, `aliases_descartados` y `acepta_preprint` de `stars.yaml`/`themes.yaml`
suman 832 entradas sin error. Lo nuevo sólo muerde lo que hoy no hay: un `motivo` placeholder
(`<…>`), booleano o numérico en esos campos aborta, y `cola_tema` no-mapa o `no_sintetizado` como
lista de strings son `fm_broken`.

**Devolver si** cambia cualquier conteo o el rc, o si la cadena aborta al cargar la config.


## §#625 · v1.414.0 — un escritor de frontmatter, un localizador, un corte de sección

```bash
python scripts/lint.py          # antes del merge y después: salida idéntica, mismo rc
```

**Qué entró.** `cfg.write_fm_blocks` es el escritor único de claves del frontmatter (en su lugar,
varias claves en una escritura, re-parseo #244, y tres respuestas: escribió / sin cambios / no pude);
`set_fm_scalar`, `stamp_fm_fields` (sin el fallback que re-serializaba), `upsert_view` y el viejo
`_set_lista_de_mapas` pasan por él. Los localizadores a mano pasan a `fm_bounds`/`frontmatter_span`
y los cortes de sección a `cfg.section_span`/`section_text`.

**Validar:** la salida del lint es **idéntica** antes y después del merge (medido en el template
sobre la instancia: 162 categorías, byte a byte, rc 0). Re-estampar es idempotente igual que antes:
`make_notes.py --restamp-index`, `make_notes.py <slug>`, `--restamp-pdf-links`, `--restamp-alcance`
y `harvest_views.py <slug>` dejan el mismo `git diff` con los scripts viejos y los nuevos. Lo único
que cambia en disco es lo que antes se rompía: escribir `no_vista`/`pdf_reemplazo`/`versions` ya no
borra las líneas en blanco del frontmatter (72 de 945 escrituras medidas cambiaban el `bibtex` de
otra clave, #474) ni manda la clave al final; y en las 13 notas con una línea en blanco al final del
frontmatter, `upsert_view` la conserva y agregar una clave nueva la absorbe.

**Devolver si** cambia cualquier conteo o el rc, o si una cosecha (`harvest_views`) o un
`--rename-paper` deja un frontmatter que no parsea.

## §#626 · v1.415.0 — un solo generador de YAML «para pegar» (absorbe #603 y #610)

Sin migración. Todo snippet «pegar en …» con sus valores completos sale de `cfg.paste_yaml`, que
re-parsea lo que emite y **rehúsa** si no da el mismo valor. La plantilla que va en línea dentro de
un hallazgo, con huecos (`<…>`, `…`) que llena quien decide, no pasa por ahí —no hay valor que
re-parsear—: la firma de `cita_revisada` (`lib_quotes.reviewed_quote_entry`), la de
`segunda_mano_revisada` y las salidas `no_sintetizado`/`cola_tema` del lint (#659). `yaml_scalar`
de bloque ya no trunca un valor multilínea (#603); `theme_decision_proposals` imprime la entrada
`- {…}` sola y nombra bajo qué clave va (#610: la línea `cola_tema: - {…}` no parseaba);
`triage --accept-source` deja de imprimir `!r` de Python; `--promote-source` usa el snippet
canónico con el `motivo` real y el `pdf_source`/`unidad_cita`/`alcance` del item.

**Validar:** `harvest_views.py <slug> --theme --dry-run` sobre un tema con propuestas #558: pegar
cada `- {…}` bajo la clave que nombra en un frontmatter de prueba y `split_fm` lee el `motivo` igual
al de la extracción. `triage.py <slug>` (bloque `extra_core:`) y `--acepta-preprint … --reason`
pegados tal cual parsean con su loader. `python scripts/lint.py`: salida idéntica antes y después.
**Devolver si** alguna línea emitida no parsea pegada en su lugar, o si un motivo llega truncado.

## §#600 · v1.415.1 — las ayudas de lectura tampoco re-escriben lo `_refutado` (INV-160)

Sin migración. `stamp_reading_aids` aplica el mismo guard que la vista (#526): una pieza
(`## Abstract` transcripto, `## Traducción del abstract`, `## Conclusiones`, `## Traducción de las
conclusiones`) cuyo texto contiene una cadena `_refutado` de la extracción no se escribe —ni en la
primera cosecha ni con `--paper --force`— y se avisa con `⛔ … NO se escribe`.

**Validar:** `python scripts/lint.py` idéntico antes y después. Si hay una extracción con
`_refutado` (`grep -rl _refutado vault/raw/extraccion`): `harvest_views.py <slug> --paper <bib>
--force --dry-run` no anuncia cambios en `## Conclusiones` que reintroduzcan la cadena refutada.
**Devolver si** una sección de lectura vuelve a contener texto que `_refutado` declara refutado.

## §#601 · v1.415.2 — `entity.py rename` no reescribe las entradas fechadas de `log.md`

Sin migración. `_rewrite_subject_layers` saltea `wiki/log.md` (append-only), como ya lo hacía
`_mentions`: las rutas `raw/(pdfs|fulltext)/<viejo>/`, `config/registro/<viejo>.yaml` y los
alcances `estrellas:/temas: [<viejo>]` de entradas viejas quedan como estaban. Los `[[wikilink]]`
del `log` sí se re-apuntan (resolución de link; `--rename-paper` igual).

**Validar:** en un worktree desechable, `python scripts/entity.py rename <slug> <slug>-x --yes`
sobre un slug que el `log` nombre en una ruta o alcance → `vault/wiki/log.md` byte a byte igual
salvo `[[wikilink]]` a la nota renombrada (`git diff --stat vault/wiki/log.md`).
**Devolver si** una entrada fechada del `log` cambia una ruta, registro o alcance del slug.

## §#602 · v1.415.3 — la lectura que cierra una `no_vista` guarda su motivo (D-52)

Sin migración. Cuando `harvest_views` estampa una vista fechada y saca la `no_vista` de ese sujeto
(#581), la entrada de `vistas[]` que la cierra lleva `previa_no_vista: <motivo>` (precedente D-52:
el `previa` de una decisión de triage anulada). Las escotillas de estado (`sin_bibtex`,
`pending_source`) se siguen sacando sin rastro. La parte AUD-581 (`migrate_all_no_sintetizado`)
desapareció con el migrador en v1.412.0 (#624).

**Validar:** `python scripts/lint.py` idéntico antes y después. Sobre una nota con `no_vista` de
un sujeto con extracción pendiente: `harvest_views.py <slug> [--theme] --paper <bib>` → la vista
fechada lleva `previa_no_vista` con el motivo que tenía la escotilla y la `no_vista` ya no está.
**Devolver si** la escotilla se saca y su motivo no queda en la nota.

## §#604 · v1.415.4 — los append del registro no podan las entradas no-mapa (INV-53)

Sin migración. Todo append a una lista acumulativa pasa por `cfg.append_entry`, que conserva lo
que ya estaba: `descubrimientos`, `probes`, `no_disputas`, `capturas_web` y `pdf_reemplazo` (los
cinco del issue) y además `barridos`, `busquedas` y `cadena`, que filtraban para computar y
escribían lo filtrado. Filtrar para leer sigue igual.

**Validar:** `python scripts/lint.py` idéntico antes y después. Una entrada a mano no-mapa en una
de esas listas (p. ej. `cadena:` de un `registro/<slug>.yaml` de un worktree desechable) sobrevive
a la próxima corrida que appendea (`make_notes.py <slug>` estampa su paso en `cadena`).
**Devolver si** un append deja la lista con menos entradas que antes más una.

## §#605 · v1.415.5 — `stale_verif` ve la edición posterior a un re-anclaje

Sin migración. Tras un arrastre declarado (`· re-anclado R`), las filas del hermano certifican los
bloques CITADOS (con pares = filas, igualdad); el resto de la prosa se compara contra git igual.
Antes, con todo par colgando de una fila, la nota se salteaba entera: un párrafo sin cita agregado
después del arrastre, o un bloque citado borrado, no disparaban.

**Validar:** `python scripts/lint.py` → *Verificación stale* igual que antes si nadie editó después
de un arrastre (Tesis 2026-11-07: 2 → 2; las 5 notas re-ancladas certifican y no disparan). En un
worktree desechable, agregar un párrafo sin cita a una nota re-anclada → la nota aparece en
*Verificación stale* nombrando ese bloque.
**Devolver si** el párrafo agregado no dispara, o una nota re-anclada sin edición posterior dispara.

## §#606 · v1.415.6 — localizador vs dato: una definición, y ante la duda dato

Sin migración (no reescribe filas: cambia qué se re-ancla de acá en más). `claim_objects_changed`
aplica el filtro de localizadores también a la ventana (agregar «(p. 5)» a un extracto entero ya no
manda a re-verificar) y el filtro se angosta: «ejemplo»/«example», un `(0.3)` suelto y un año son
dato. Lo sacado (un localizador que la fila llevaba y el bloque cambió) sigue mandando a re-verificar.

**Validar:** `python scripts/lint.py` idéntico (el lint no usa esta función). Sobre la Tesis
(2026-11-07), evaluando cada fila contra su bloque actual como si se hubiera editado: **7** pares
pasan de re-anclar a re-verificar —cinco son valores entre paréntesis (`(0.4)`, `(1.45)`, `(0.02)`,
`(0.42)`), dos referencias a ecuación sin palabra (`(6.71)`, `(12.22)` de 2010ComonJutten: re-verificar
de más, aceptado)— y **0** en la otra dirección. **Devolver si** un decimal tras «por ejemplo» o un
`(0.3)` suelto agregado a un bloque se re-ancla con `reverify_subset.py`.

## §#607 · v1.415.7 — la cita corta numérica ausente del `.txt` lleva la marca

Sin migración. `short_quote_verdict`: una cita corta sin palabras («0.995», «K=9.9») que el `.txt`
no trae sale `ausente` (con su marca `⚠verificar en el PDF`), no `glosa`: sin palabras no hay test
de idioma. Una sola función para `contrast --validar` y el lint (#587).

**Validar:** `python scripts/contrast.py --validar` → en la línea *citas cortas*, glosas
**−3** y «que el `.txt` no trae» **+3** (Tesis 2026-11-07: 96 → 93 y 41 → 44; las nuevas:
«$D>3$» de 2019AJ....158..161D en icasso, «3.10^6» de 2014MNRAS.443.2517H en rv-doppler —el `.txt`
dice «3.106», el exponente se perdió— y «P(χ2) = 0.0001» de 2012A&A...541A...9G en gj_581). rc igual.
**Devolver si** una cita corta sin letras ausente del `.txt` sale contada como glosa.

## §#617 · v1.415.8 — la ronda parcial de verify no mueve la fecha de la nota

Sin migración (no reescribe encabezados existentes). `write_verif_sidecar --from` sobre un fan-out
que deja pares sin juzgar (`verify_fanout --anclas`/`--fuentes`) **conserva** la fecha del bloque y
estampa `· ronda parcial AAAA-MM-DD` al lado, como `· re-anclado` (#499); el lint compara contra la
mayor y `> _Estado —_` lo publica con su rótulo. Parcial = alguna fila quedó sin juzgar (por
conjunto, no por conteo). La ronda que juzga todos los pares re-fecha y borra el sufijo.

**Validar:** `python scripts/lint.py` idéntico (Tesis 2026-11-07: idéntico, ninguna nota lleva
todavía el sufijo). En la próxima ronda acotada real (p. ej. `verify_fanout.py <nota> --anclas …`
+ `write_verif_sidecar.py <nota> --from <dir>`): el encabezado queda `(<fecha vieja> · ronda parcial
<hoy>)`, la salida dice «ronda PARCIAL», y `make_notes.py <slug>` estampa `, ronda parcial <hoy>` en
`> _Estado —_` sin dejar la cabecera desfasada. **Devolver si** una ronda de 4 de 36 pares mueve la
fecha, o una ronda completa deja el sufijo.

## §#608 · v1.415.9 — las firmas de segunda mano cubren un estado

Sin migración. (a) `que`/`valor` firmados matchean por igualdad normalizada, o como prefijo sólo con
el `…` del corte (#481) o con exactamente 80 caracteres (el corte viejo `_q[:80]`,
`cfg.LEGACY_CUT`): un `que` corto ya no calla toda fila del `ref`. (b) `segunda_mano_verificada`
guarda `valor` (el que imprime `proposals.py`); la firma sin `valor`, o cuyo valor cambió, vuelve
arriba en 🔎 como «⟲ re-firmá» — no rompe la nota ni es huérfana. (c) `warn_revisada` de
`autor_ajeno` en una nota que no es ficha/concepto/query sale en `warn_revisada_huerfana`.

**Validar:** `python scripts/lint.py` idéntico (Tesis 2026-11-07: idéntico; las 5 firmas
`segunda_mano_revisada` de 80 caracteres siguen eximiendo). `python scripts/proposals.py | grep -c
"re-firmá"` → **2** (las dos `segunda_mano_verificada` de la Tesis, sin `valor`: 2024ApJS..274...35I
y 2026RASTI...5ag065B); el bloque «ya FIRMADA(s)» de 🔎 desaparece. Cierre: agregarles
`valor: <el «…» de la fila>` → vuelven a «ya FIRMADA(s)» y `re-firmá` da 0. **Devolver si** una
firma vigente de `segunda_mano_revisada` deja de eximir, o la firma con `valor` correcto sigue
pidiendo re-firmar.

## §#609 · v1.415.10 — todo PDF instalado pasa por las compuertas de `fetch_pdf`

Sin migración (no toca lo ya instalado). (1) `fetch_web.download_pdf` (la `url:` que sirve un PDF,
#242) rehúsa la copia con carátula de repositorio (`cfg.repository_cover`, INV-168) y la borra. (2)
Con versión publicada y sin `acepta_preprint`, `fetch_pdf` saltea también la copia libre de versión
**desconocida** (`src=None`: HAL, Europe PMC, OpenAlex sin `version`) — puede ser el manuscrito del
autor (#512); la línea impresa dice «versión desconocida» y la URL.

**Validar:** `python scripts/lint.py` idéntico (Tesis 2026-11-07: idéntico). En la próxima corrida
real de `fetch_pdf.py <slug>` con un publicado sin PDF del editor: las copias de HAL/Europe PMC salen
«salteada: versión desconocida … (#512, #609)» y el paper queda en `missing_pdf.json`; con
`acepta_preprint` para ese bibcode, se prueban. **Devolver si** una copia de HAL con carátula queda
instalada por `fetch_web`, o una copia `src=None` entra sin `acepta_preprint`.

## §#611 · v1.415.11 — la propuesta de `sin_conclusiones` usa el predicado del lint

Sin migración. `cfg.conclusions_owed(fm, texto, pdf_en_disco)` decide si se debe `## Conclusiones`
para el lint (`check_paper_reading_aids`) y para `harvest_views.conclusions_hatch_proposal`: ya no
difieren en `unidad_cita: seccion`, `sin_conclusiones: true`, PDF en disco ni vistas todas del abstract.

**Validar:** `python scripts/lint.py` idéntico (Tesis 2026-11-07: idéntico). En la próxima cosecha
que vuelva sin conclusiones, la línea «→ <bib>: la lectura volvió sin conclusiones…» sale sólo para
notas que la categoría «sin `## Conclusiones`» del lint lista. **Devolver si** la propuesta aparece
para una nota que el lint no pide (o falta para una que sí).

## §#612 · v1.415.12 — el autor de un bibcode sale de una sola extracción

Sin migración. `cfg.author_surname` extrae el apellido de `first_author` para `autor_ajeno` (lint),
`contrast.autor` (`--cita`/`--filas`), `check_sources.declared_family` y el índice de dueños de
`proposals` (#590): «Nombre Apellido» y «Apellido et al.» ya no dan un apellido equivocado.
`contrast.autor` marca `et al.?` sin `n_authors` y `?` sin `year` (#392); conserva la grafía.

**Validar:** `python scripts/lint.py` y `python scripts/proposals.py` idénticos (Tesis 2026-11-07:
idénticos; `autor_ajeno` en 0; ningún `first_author` cambia de apellido). `python scripts/contrast.py
<slug> --cita --grep <re>` sobre uno de los 23 papers sin `n_authors` → `Apellido et al.? AAAA`.
**Devolver si** un «Apellido et al.» sobre su propio paper sigue saliendo `autor_ajeno`.

## §#631 · v1.415.13 — `headerless` también mira las notas de paper

Sin migración en el template. `check_headerless` usa la población de `--restamp-headers`
(`lint.carries_header`: `stars/`, `concepts/`, `papers/`), declarada como «fichas, conceptos y
notas de paper».

**Validar:** `python scripts/lint.py | grep "Cabecera no estampable"` → **(353)** en la Tesis
(2026-11-07, worktree limpio). Cierre del validador: `python scripts/make_notes.py --restamp-headers`
→ «cabeceras: 353 de … estampadas», y la categoría baja a **0**. **Devolver si** el conteo no
coincide con lo que estampa `--restamp-headers`.

## §#632 · v1.415.14 — la propuesta se pega tal cual y `--restamp-alcance` es idempotente

Sin migración. (a) `harvest_views.theme_decision_proposals` emite la entrada `- {…}` con la
indentación de la lista `no_sintetizado:`/`cola_tema:` que la nota ya tiene (`  - ` si así está), en
su propio renglón; sin lista previa, columna 0. (b) `make_notes.stamp_scope` no reescribe
`unidad_cita`/`alcance` cuando el valor parseado es igual (no re-cita plano → comillas).

**Validar:** `python scripts/make_notes.py --restamp-alcance` sobre la Tesis → «0 nota(s)
re-sincronizadas» ya en la PRIMERA corrida (antes: 2, sólo re-citado), y `git status` limpio. En la
próxima cosecha que proponga una decisión sobre una de las 10 notas con lista indentada, la línea
sale con `  - {…}` y pegada parsea. **Devolver si** la primera corrida de `--restamp-alcance` toca
alguna nota sin cambio de valor.

## §#614 · v1.415.15 — `proposals.py` cuenta bien población y total

Sin migración. (a) En 🔎, el valor de segunda mano cuyo dueño es A misma entra en la población como
**no evaluable** (antes no se contaba en ninguno). (b) Título y total cuentan lo que el tope esconde:
la fila «… y K más» vale K, no 1.

**Validar:** `python scripts/proposals.py` sobre la Tesis → 📎 **834** (antes 26), 🔎 **110** (antes
28) con «sobre 1893 valores … (900 no evaluables)» (antes 1887/894), total **1084** (antes 194).
**Devolver si** el número de un título no es filas listadas − 1 + K de su «… y K más».

## §#615 · v1.415.16 — `_clase.json` no rompe la barrera del fan-out

Sin migración. Qué `*.json` de un directorio de fan-out es salida del juez lo decide
`check_verify_fanout.fanout_files` (sin el manifiesto ni `_clase.json`), y lo usan la barrera y
`write_verif_sidecar.load_fanout`; el conteo de archivos de la pantalla también.

**Validar:** en un directorio con sólo `{"clases": []}` como `_clase.json`,
`python scripts/check_verify_fanout.py <dir>` → «0 archivo(s)» y rc **1** («no escribió nada»;
antes: 3 hallazgos de schema sobre `_clase.json`). Sobre una ronda real con `_clase.json` al lado,
rc 0 si los demás archivos cumplen. **Devolver si** `_clase.json` aparece nombrado en un hallazgo.

## §#616 · v1.415.17 — flags que el modo no honra se rehúsan (INV-169)

Sin migración. `query_ads`: `--criterio` sin `--registrar`, y `--dry-run` o `--probe` con
`--sweep`/`--extra-only` (y `--dry-run --probe`) salen con exit 2 (los otros dos flags de la
búsqueda que apagaban chaining y glifo se borraron en #629).
`write_verif_sidecar`: un modo por corrida (`--from`, `--restamp-section`, `--reanclar`,
`--refutar-extraccion`, `--resolver`/`--reclasificar`); `--todo` sólo con
`--restamp-section` y sin nota; `--descartar-anclas-muertas` sólo con `--from`; `--texto`/`--reason`
sólo con `--refutar-extraccion`.

**Validar:** `python scripts/write_verif_sidecar.py vault/wiki/stars/61_vir.md --reanclar --todo
--dry-run` → exit **2** (antes: rc 0, re-anclaba la nota ignorando `--todo`); `python
scripts/query_ads.py hd_40307 --sweep --dry-run` → exit **2** (antes: corría la re-clasificación e
ignoraba `--sweep`). Las corridas de un solo modo siguen igual. **Devolver si** algún skill o doc
manda una combinación que ahora rehúsa.

## §#618 · v1.415.18 — el juez sabe que en un par `inferencia` chequea sólo la premisa

Sin migración. `verify_fanout.prompt_for` marca el par cuyo bloque lleva `(inferencia de …)` con
la fuente del prompt entre sus premisas («⚠ Par `inferencia`: juzgá SÓLO la premisa…»), y `juez.md`
trae la regla («El par `inferencia`»).

**Validar:** sobre la Tesis hay **586** pares `inferencia` (de 8238) en **35** notas: en la próxima
ronda de `verify_fanout.py <nota> --out <dir>` sobre una de ellas, el prompt de cada premisa lleva
la línea ⚠ debajo del par. **Devolver si** un `no-soportada` de un par `inferencia` se justifica en
que la fuente no dice la conclusión.

## §#619 · v1.415.19 — `apply_fixes` borra sólo bloques; el fix sin `viejo` falla nombrado

Sin migración. `nuevo: null` exige que `viejo` sea un bloque ENTERO de `lib_blocks.split_blocks`
(antes, por la rama exacta, borraba un encabezado). Un fix sin `viejo`, `despues_de` ni `mover`
cae en `res.failed` con su motivo (antes: `KeyError` que tiraba la tanda).

**Validar:** un fix `{"n":1,"viejo":"## Huecos","nuevo":null,"retira":[]}` sobre
`vault/wiki/stars/61_vir.md` → «fallan: 1 … `viejo` no lo es» y «NO se escribió nada» (antes:
«✂ BORRA el bloque entero»). `{"n":1,"nuevo":"x"}` → «el fix no dice qué toca» (antes:
`KeyError: 'viejo'`). **Devolver si** un borrado de bloque legítimo (fila, párrafo, ítem) rehúsa.

## §#627 · v1.415.20 — un solo recorrido de citas: el lint mira las `## Vista`

Sin migración. `lib_quotes.walk_quotes` (bloque → cita → dueño → fuentes → veredicto) es el
recorrido de `contrast.validar`, y ahora el lint (`check_note_quotes`, `check_log_quotes`) lo
recorre también: TODOS los bloques, no sólo los pares, así que la transcripción de una `## Vista`
de nota de paper (sin wikilink: el bibcode ES la nota) entra. El `log` conserva `quote_found`
(#391) y el lint su exención OCR (#220); las lecturas son las de `contrast`
(`fulltext_readings`, una sola caché).

**Validar (Tesis, scripts del template):** la población de las citas del lint pasa de **2156** a
**15201** citas chequeables; `cita_txt_degradado` 241 → **3278**, `cita_txt_discrepa` 9 → **436**,
`cita_no_verbatim` 73 → **104**, `cita_log` 17 → **18** (la entrada que hereda el bibcode del
encabezado, como en los pares); `cita_inventada` sin cambio y `lint` rc 0. `contrast
--validar` idéntico antes y después. **Devolver si** una categoría bloqueante sube, o si
`contrast --validar` cambia.

## §#628 · v1.415.21 — lint: métodos por clave, supresión por clave, `via` en `cfg`, `refuta` único

Sin migración. (a) `dangling_methods` lista UN ítem por `cfg.method_key`, con todas las grafías y
la unión de los papers; `methods_colision` se borró (161 categorías). (b) Lo no evaluado se
suprime por clave (`lint.suppressed_keys`), y `collect` rehúsa una clave suprimida sin categoría.
(c) `cfg.SOURCES_VIA` es la única definición del `via` de `sources:` (lint y `triage`). (d)
`proposals.refutation_states` es la única regla de `refuta`: pendiente · firmada · firmada sin
reclamo (listada aparte, AUD-207); sin reclamo y sin firma = resuelta a mano.

**Validar (Tesis):** `dangling_methods` **2079** (antes 2190 ítems por grafía), sin la categoría
de grafías (antes 116), `reclamo_refutado_firmado` **2** (antes 1: faltaba `2012ApJS..200...15A` /
GJ 581, firmado y con el reclamo quitado), y `proposals.py` sigue listando 2 firmadas, 0
pendientes. Lint rc 0. **Devolver si** una grafía de un método sin nota no aparece en su ítem.

## §#629 · v1.415.22 — flags y scripts que sobran

Sin migración. Se borran: el flag que metía no-core en `fetch_pdf`, `fetch_arxiv` y `make_notes`
(un no-core entra por `extra_core`, con decisión registrada); los flags de `query_ads` que apagaban
el chaining y el rescate por glifo (0 usos); el script de diagnóstico de maqueta (nada lo
importaba: `CANALETA_MIN`/`GUTTER` viven en `lib_quotes`); el lote JSON de `write_verif_sidecar`
(duplicaba `--resolver` repetible).
`contrast --validar` es UN modo: sin valor, la bóveda (gate, registra la pasada); con un slug, el
sujeto; con la ruta de una nota (`….md`), esa nota con su listado por línea (el de `audit-note`).

**Validar:** `python scripts/contrast.py --validar` → la misma salida que el viejo barrido global
(15201… citas, rc 0 en la Tesis); `python scripts/contrast.py --validar vault/wiki/stars/61_vir.md`
→ listado por línea con `· L…` de no evaluables; `make_notes.py <slug>` con el viejo flag de
no-core → exit 2 (argparse). **Devolver si** un skill o doc nombra todavía un flag borrado.
