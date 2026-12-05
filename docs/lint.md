# Lint — catálogo de categorías, severidades y cómo se cierra cada una

> Referencia completa del chequeo de salud (`python scripts/lint.py`). El **cuándo** correrlo y las
> reglas de comportamiento del gate viven en `CLAUDE.md` (sección *Lint*); acá está el catálogo
> categoría por categoría, con su severidad y su resolución. Cada regla lleva su `(#N)`/`(D-N)`: el
> issue público tiene el caso que la produjo y la medición.

## Severidades y doctrina del reporte

Tres severidades: **bloqueante** (exit ≠ 0), **WARN** (se revisa a mano, no frena) y **backlog**
(deuda declarada, se trabaja con el skill `maintain`). No existe "informativo" (AUD-207): lo que
distingue a una categoría declarada-y-resuelta no es el nivel sino que se reporta **aparte**, para
que la deuda real no quede mezclada con la que alguien ya cerró declarándola.

- **⛔ No evaluado** (un chequeo que **no pudo correr** — `objective.yaml` ilegible, sin `git` para
  medir la verificación stale): **cuenta para el exit y su categoría normal se suprime del
  reporte**. Un `(0)` que nadie midió se lee como veredicto, y ése es el falso limpio que el lint
  existe para no producir. Es hecho del **entorno**, no de la bóveda. Misma doctrina en `query_ads`:
  **rehúsa clasificar** con una lente ilegible en vez de degradar a `{}` en silencio.
- **Población declarada (INV-40):** cada categoría del reporte dice sobre qué corrió
  (`> sobre 412 notas de vault/wiki/`). Un `(0)` no distingue *«miré todo y no hay nada»* de *«no
  miré nada»*. Lo que no se puede declarar honestamente dice `⚠ población no declarada` — son
  exactamente dos, nombradas y con techo.

## El cierre: `--cierre` y `--cierre <slug>` (R-1, #121)

Un solo detector, dos severidades: sin flag es la **pasada periódica** (las seis categorías
`SEV_CIERRE` —`stale_pairs`, `unverified`, `verif_cabecera`, `cita_inventada`,
`par_tema_sin_decidir` y `acota_abierta`— reportan como
backlog); con `python scripts/lint.py --cierre` cuentan para
el exit — es el paso de cierre de toda operación que tocó la nota, donde un par sin verificar
significa que **no terminaste**. Los skills de cierre lo invocan con el flag; la pasada de higiene de
`maintain`, sin él.

⛔ **El flag toma el SUJETO: `python scripts/lint.py --cierre <slug>` (#121).** El razonamiento de
R-1 es sobre lo que **esa operación tocó**; aplicado a la bóveda entera, una deuda vieja en otro
sujeto deja el gate en rojo antes de empezar, y un gate que se audita a ojo deja de ser un gate. Con
el slug, el **alcance** son las notas del sujeto por las tres vías: su ficha/concepto (que se llama
por `concept`, no por el slug), los papers con artefacto bajo `raw/*/<slug>/`, y los
**retro-linkeados** (visibles sólo por `stars`/`thesis_links`/`methods` del frontmatter).
⚠ Dos recortes deliberados: **el reporte NO se acota** (la deuda ajena se lista entera, marcada
*«no frena»* — esconderla la volvería invisible) y **el alcance acota SÓLO la severidad de cierre**
(un bloqueante cuenta venga de donde venga; si no, `--cierre <slug>` sería más débil que un `lint`
pelado). Un slug inexistente **rehúsa** (exit 2): acotar a una entidad que no existe daría cero
hallazgos sobre una bóveda con deuda. Sin argumento, pasada de cierre global (deliberada).

## Bloqueantes

Deben quedar en **0**:

- **Wikilinks rotos.**
- **Frontmatter no parseable o con forma inválida**: nota que empieza con `---` y cuyo YAML no
  parsea, o un campo que el schema declara **lista** escrito como escalar / con elementos que no son
  mapas (`planets:`, `thesis_links:`). En los dos casos la nota **evade en silencio** los chequeos
  por elemento de su tipo.
- **Papers retractados** (flag `retracted`, lo estampa `scripts/check_retractions.py` vía Crossref;
  la cadena de ingest chequea sólo el slug con `--slug`, el barrido completo es la pasada periódica
  de `maintain`): una fuente retractada citada rompe la frontera dura.
- **Páginas huérfanas.** Un auto-link (`[[x]]` dentro de `x`) no es entrante (AUD-500). ⚠ El
  `index.md` **no** cuenta como link entrante (#249), ni la matriz `method_star` (también
  estampada): desde que se
  estampa por verdad de disco lista todo, así que contarlo dejaba el detector en 0 permanente —
  **metadata derivada no es evidencia**. ⚠ La misma decisión vale para el **grafo de Obsidian**
  (#301): `vault/.obsidian/graph.json` viene con `search: -path:wiki/log.md -path:wiki/index.md`,
  porque si esas aristas no son evidencia para el lint tampoco son estructura para el grafo —
  medido, el 7 % de las aristas de una bóveda salía de esos dos archivos, y las 50 del índice
  significan «está en el top 50 por citas». Es un **default**, visible en el panel del grafo y
  reversible en dos clics; en una instancia ya creada entra por el próximo merge del template.
  ⛔ **Y el hermano `<nota>.verif.md` entra por el mismo argumento** (#344): `cfg.note_paths` lo saca
  de todo enumerador —«un hermano no es una nota»— y el grafo lo dibujaba igual, con una arista por
  cada `[[bibcode]]` de su tabla, todas hacia papers que la nota ya linkea. Es la distorsión de #301
  multiplicada: el índice aportaba 50 aristas en TODA la bóveda; **un** hermano de una ficha real
  tiene 131. El filtro es `-path:.verif.md`, y lo vigila
  `tests/test_docs_ejecutables.py::test_el_grafo_no_dibuja_como_estructura_lo_que_el_lint_no_cuenta`.
- **Contradicciones ground-truth↔ficha** — **qué planetas (no cuántos) y campo por campo**: planeta
  que la ficha lista y NEA no (típicamente una señal no confirmada escrita en `planets[]` en vez de
  `disputes` como `<letra>.existence`), planeta que NEA confirma y la ficha no lista, letra
  repetida, valor que difiere del ground-truth o que existe cuando NEA no lo tiene. Comparar
  *cuántos* dejaba pasar el caso peor: dos listas del mismo largo que no son los mismos planetas.
  **También bloquea el ground-truth que el espejo no puede leer** (JSON ilegible o no-objeto, `host`
  que no es mapa, `planets` que no es lista, `slug` interno que no matchea el archivo, ficha sin
  frontmatter legible): no es "la garantía no corrió" — el archivo que **es** la autoridad está
  roto, y callarlo deja la ficha sin vigilancia con el lint en verde.
- **Masa de ground-truth inconsistente con la m·sini implícita** (K/P/e/M\* — atrapa best-mass
  espurias de NEA).
- **`thesis_links` sin página destino** (tag que no matchea ninguna nota → no acumula en el
  roll-up; typo típico `shift-vs-shape` vs `shift_vs_shape`). Su hermano `methods` sin destino es
  backlog (ver abajo): la asimetría es real — un `thesis_links` nombra un concepto que
  `ingest-theme` crea en la misma operación que lo siembra. ⛔ **El destino se busca por clave
  normalizada y por `aliases`, el mismo predicado que el hermano backlog (#243/#245/#348):** con el
  string crudo, `thesis_links: [PCA]` contra `concepts/methods/pca.md` en disco salía colgante —un
  falso positivo **bloqueante**— mientras `make_notes.theme_membership` decía que es el mismo
  concepto y lo acumulaba en el roll-up.
- **`disputes` con la `ref` de una posición sin paper destino** (la disputa no es trazable),
  **`disputes` mal formadas** (#71: sin `field`, con menos de dos posiciones, con una posición que
  no dice quién la sostiene, o `source` fuera del vocabulario). El schema viejo
  (`planets[].disputes[]`) es una fila de *Schema retirado* (abajo).
- **`role` fuera del vocabulario** (`fundacional|aplicacion|arbitro`): un typo deja el rol mudo
  para el contraste cross-paper. La misma categoría (`bad_roles`) cubre **todo campo con
  vocabulario cerrado** de la nota de paper: `unidad_cita` (`linea|pagina|seccion`, #80) y
  `pending_source` (`cfg.PENDING_OK`).
- **`pdf_source` / `fulltext_source` fuera de su vocabulario cerrado** (#296:
  `eprint|ads|publisher|web` y `pdftotext|ocr|web`; `null`/ausente = **desconocido**, que es
  legítimo y no significa «publicado»). No es cosmético: el campo **decide lecturas** —`eprint` dice
  que las citas son contra el preprint— y un valor fuera de vocabulario cae por el `else` de todo
  `== "eprint"` en silencio (#363: ese `else` eximía además del chequeo de cita textual hasta
  1.111.0, y la doc lo siguió afirmando 59 versiones menores). Medido: 2 de 138
  notas llevaban **prosa** en el campo. Salida: el valor a `null` y la prosa **movida** a
  `pending_motivo` o `salvedades` (a mano, o con el migrador del tag `v1.411.3`, #624).
- **Incoherencia `vistas[]` ↔ cuerpo** (#188) en los dos sentidos (vista declarada sin su
  `## Vista — <sujeto>`; sección sin declarar). La extracción sin `vistas[]` es una fila de
  *Schema retirado*.
- **Fila de tabla con más celdas que su encabezado (#227)**: GFM descarta el excedente, así que el
  contenido queda **invisible para el lector** mientras toda herramienta que parsea el archivo lo
  sigue viendo — y puede estar certificado como par verificado. La fila con **menos** celdas no
  entra (AUD-409: GFM completa las que faltan y se renderiza), y un bloque ``` queda afuera en las
  dos mitades, con UNA regla de qué es una tabla (AUD-410).
  ⛔ **Y la tabla PARTIDA por una línea en blanco (#486), misma categoría porque es el mismo efecto
  y otra salida** (borrar la línea, no escapar un `|`): *una tabla es una tabla por su ENCABEZADO*,
  así que las filas que quedan del otro lado no tienen contra qué compararse y **pasaban limpias
  por todos los chequeos de tabla** —incluido el de arriba, que compara contra un encabezado que
  ahí no existe—; `split_blocks` las sigue clasificando `kind='fila'`, o sea que el ancla,
  `verif_rows` y el bloqueante de #227 las daban por buenas. Medido en una bóveda real: **17 filas
  en 2 notas de 287** con `lint` en rc 0, y en una de ellas **dos condiciones `acota` figuraban
  como RESUELTAS apuntando a filas que el lector no puede leer**. El criterio es el separador
  `|---|` bajo la primera fila de cada corrida, y un bloque ``` queda afuera (ahí una tabla es un
  ejemplo, no un artefacto).
- **Registro que no se puede leer** (YAML roto o forma inválida — AUD-131/INV-139): **revierte la
  curación entera** (los `--drop` dejan de aplicarse, los `--drop-core` vuelven a ser core, el
  triage re-propone sin el motivo). `load_decisiones` **rehúsa operar** (doctrina de la lente
  ilegible, INV-80) y `save_registro` **rehúsa escribir** sobre un registro que no parsea — es el
  único artefacto no regenerable de la bóveda.
- **Veredicto que exige acción sin resolver** (#91) y las demás reglas del bloque de verificación —
  ver la sección *Verify* de `CLAUDE.md`: `no-soportada`/`contradice` pelados bloquean; la
  resolución se anota en la celda (`contradice→corregida`), nunca pisa el veredicto (#232).
  ⛔ **Se decide por el ÚLTIMO eslabón de la cadena (#450)**, no por el primero, y la resolución
  tiene que venir después de él: `soportada→contradice` **bloquea** (la ronda 2 contradice y nadie
  la resolvió), `no-soportada→corregida` no, `no-soportada→corregida→no-soportada` sí. El hallazgo
  **nombra el vigente** cuando la celda es una cadena, porque leída de izquierda a derecha dice lo
  contrario de lo que rige.
- **El par nota ↔ hermano de auditoría** (#344/INV-148) — tres categorías, las tres bloqueantes.
  Desde 1.165.0 la **tabla** del bloque vive en `<nota>.verif.md` (hermano, mismo directorio) y en la
  nota quedan la línea de cabecera, las tres sub-secciones y un puntero:
  - **Tabla DENTRO de la nota** (schema anterior a 1.165.0): detector, nunca lector tolerante —
    leerla de los dos lados dejaría dos casas para una tabla. Es la fila `verif_inline` de
    *Schema retirado*.
  - **Nota con cabecera de verificación y SIN su hermano**: la nota publica una línea que afirma N
    pares y la tabla que la respalda no está en ningún lado — no es «cero vencidos», es una
    afirmación que nadie puede evaluar (D-43).
  - **Hermano `.verif.md` HUÉRFANO** (su nota ya no existe): un rastro de auditoría que no se puede
    cerrar contra nada. Lo llevan solos `entity.py delete|rename` (séptima capa, INV-19) y
    `--rename-paper`; aparece cuando algo movió la nota a mano.
- **Celda `Hash fuente` sin prefijo `txt:`/`pdf:`** (#117): *no consta* no es `txt`; se cierra
  re-verificando el par, o con el migrador del tag `v1.411.3` (#624), que deducía el archivo
  del hash que la fila ya guardaba. Excepción nombrada (#223): la fila `no verificable por
  extracción` no declara archivo, porque no hay ninguno.
- **Schema retirado** (`schema_retirado`, #624/INV-13): una categoría, once filas — ver la tabla
  de abajo.
- **Duplicado por identidad** (D-19: mismo `doi`/`arxiv_id` en dos notas) y **bibcode en
  `versions[]` con nota propia** (#229).
- **Marca `inferencia` sin premisas** (D-42: sin al menos un `[[bibcode]]` no hay nada que
  auditar). El énfasis markdown alrededor de la palabra no cambia nada (#276).
- **Fuente retractada citada en prosa sin la marca `⛔retractada`** (D-47, `prosa_retractada`):
  con la marca pasa a **su propia categoría backlog** (`prosa_retractada_marcada`, *«visible, no
  destruida»*) — no existe severidad «informativa» (AUD-207).
- **`bibtex` sin `bibtex_source`** (#397, `bibtex_sin_fuente`): una entrada de cita **sin
  procedencia** es, por definición, un bloque que escribió alguien — y una entrada BibTeX redactada
  de memoria sale plausible, con volumen y páginas verosímiles, sobre el dato que termina **impreso**
  en un informe. Se cierra bajándola de su exportación oficial (`python scripts/fetch_bibtex.py
  --paper <bibcode> --force`) o borrando el campo: el hueco es un estado correcto, la cita inventada
  no. ⚠ `bibtex_source` es **vocabulario cerrado** (`ads|crossref|datacite|doi|arxiv|venue|institucional`) y cae
  en la misma categoría que `pdf_source`/`fulltext_source` fuera de vocabulario (#296).
  ⛔ **`venue` es la exportación oficial del SITIO del venue (#484)** —JMLR, NeurIPS, PMLR la
  publican por paper— y es la referencia canónica de los trabajos **sin DOI ni arXiv id**, la
  población que hoy cae al hueco de #467 (medido: 5 de 14, 3 citados por la tesis). Es el único
  carril que pega una persona, así que exige **`bibtex_url`** (la página de donde se copió): sin
  ella cae en ESTA categoría. `fetch_bibtex` no la re-baja ni con `--force` (ningún carril la
  regenera) y el motivo del hueco (#467) dice qué pasa con el venue de esa nota.
  ⛔ **HAL (#505) se consulta ANTES de declarar el hueco** (`hal.find`: por DOI o por título EXACTO +
  primer autor + año ±1): si tiene el depósito, `fetch_bibtex` imprime su exportación lista para
  pegar con `bibtex_source: institucional` + `bibtex_url` y NO estampa `sin_bibtex`; si no, el
  motivo del hueco dice que se consultó. HAL que no contesta no es veredicto (#468).
  ⛔ **`institucional` (#503) es el mismo contrato para la exportación que publica la INSTITUCIÓN
  de los autores** (Pure, DSpace, la página del laboratorio) cuando el venue no publica ninguna —
  actas sin sitio, revistas extintas—. Declararla `venue` publicaría una procedencia falsa. ⚠ Es
  **menos autoridad** que las otras: la exporta quien escribió el paper, no quien lo publicó; y como
  `venue` no se post-procesa (#473): sus defectos se nombran, no se corrigen.
  ⛔ **Y ese aviso tiene CUATRO estados, nunca silencio (#485)** — es D-43 un nivel más abajo, sobre
  el texto que alguien va a seguir: **publica** (la URL, que es lo accionable) · **fuera de la
  cobertura conocida** (el venue publica, pero no para ese año: decirle «publica» manda a una página
  vacía) · **no evaluado** (falta el `bibstem`, o el `year` que decide la cobertura — no se pudo
  mirar, que no es un veredicto) · **no consta** (`bibstem` declarado y ninguna entrada matchea).
  ⛔ El cuarto no pide agregar venues: `BIBTEX_VENUES` es la lista de los que el framework
  **conoce**, no la de los que publican, así que callar ahí convierte *no lo conozco* en *no lo
  publica*. Medido cerrando #484 sobre 6 notas: la tabla acertó 4, **afirmó de más 1** (`2003Sarela`,
  JMLR vol. 4) y **calló 1** (`2001Vollgraf`, `bibstem` vacío). La cobertura va por **año** y no por
  volumen (un `bibstem` casi nunca trae el volumen; el año está siempre en el frontmatter), y es
  medida índice por índice el 2026-09-17: JMLR desde 2005, NeurIPS desde 1987, PMLR desde 2007.
  ⚠ Antes de declarar el hueco, `fetch_bibtex` pregunta si el **DOI existe**: con `title` y
  `first_author` consulta Crossref y, **sólo con título exacto normalizado + apellido del primer
  autor**, PROPONE el DOI para que alguien lo popule (nunca lo estampa — el matcheo por título es lo
  que este repo prohíbe resolver solo: `discover` lo midió en 18 de 25 resueltos, **2 apuntando a
  otro trabajo**). Medido: `2011Naik` no era un paper sin fuente oficial sino uno cuyo DOI
  (`10.5772/52324`) Crossref tiene y la nota no lleva. ⛔ **Y el candidato con título exacto y autor
  distinto se imprime como DUDOSO** (#399): el registro Crossref de ese mismo paper lleva
  `family: "R."` —metadata rota del editor—, así que la exigencia de apellido lo dejaba **mudo** y
  el caso que motivó el issue no aparecía en ninguna salida. Un candidato que nadie ve es
  indistinguible de no haber buscado.
- **`pdf_source` de editor (`publisher|ads|web`) con `eprint_version`** (#383): contradicción
  interna del frontmatter —el PDF es del editor y la nota dice que leyó un preprint—, y manda a
  re-verificar contra el documento equivocado. Nace del REEMPLAZO de un PDF por otro de distinta
  procedencia, que #230 no cubría (cubre el borrado); hoy `stamp_pdf` lo detecta por `pdf_sha`.
- **`status` de hipótesis fuera del vocabulario cerrado** (D-37, `bad_status`: `abierta |
  sostenida | disputada | refutada`, `lint.HYP_STATUS`): el consumidor lee ese campo para decidir
  si se apoya en la hipótesis, y la prosa libre lo deja mudo. Se cierra escribiendo el valor que
  la tabla de evidencia deriva (su hermano backlog, `status_vs_evidencia`, vigila esa derivación).
- **`decisiones[].decision` del registro fuera del vocabulario cerrado** (#636,
  `bad_decision_value`: `descartado | aceptado | anulada`, `cfg.DECISIONES`, D-52): los lectores
  comparan contra `descartado`, así que un typo (`descartada`) deja la curación muda y el paper
  vuelve a ser core. Nombra slug y clave; se cierra corrigiendo el valor a mano en
  `vault/config/registro/<slug>.yaml`. El escritor (`save_decisiones`) rehúsa el mismo valor.
- **Nota de paper sin destino** (D-23/INV-94, `sin_destino`): ninguno de `stars`, `thesis_links`
  ni `methods` poblado → el paper no entra en ningún roll-up y ninguna síntesis lo alcanza; un link
  entrante no lo salva (no es lo mismo que huérfana). La salida es **poblar el campo**, no borrar
  la nota: es extracción ya pagada.
- **`sources:` sin procedencia** (#111, `bad_sources`): entrada de `sources:` sin `via` o sin
  `motivo`, `via` fuera del vocabulario binario (`usuario | descubrimiento`, `cfg.SOURCES_VIA`)
  o con el valor **retirado** `reporte` (#206 — mensaje propio: se traduce a `via: usuario` + el
  documento en `motivo`), `sources:` que no es lista o entrada que no es mapa (AUD-179: evadían el
  chequeo con cero hallazgos), y la **misma clave** declarando dos fuentes distintas (las dos
  escriben `papers/<key>.md` y comparten `.txt`: desambiguar con sufijo). En off-ADS todo entra
  por decisión de alguien; el snippet correcto lo arma `triage.py <slug> --accept-source <doi>`.
- **Lente vacía o incoherente** (`lente_rota`): `relevance.facets` vacío en `objective.yaml`
  (típico: `topics:`, el schema pre-R-5), `relevance.require` exigiendo una faceta que no existe,
  o cualquier otra perilla que `combination_rule` rechaza —`min_facets` mayor que las facetas, una
  faceta vacía o que no compila— (AUD-411) → **nada** puede ser core, y eso se ve igual que «no hay papers»; `query_ads` lo agarraba recién
  al correr. Se cierra migrando `topics:` → `facets:` o con el skill `setup`.
- **Mismo bibcode con `.txt` DISTINTO entre slugs** (#190/INV-135, `divergent_txt`): las copias
  de D-18 tienen que coincidir byte a byte; dos hashes significan que alguien re-extrajo bajo un
  slug y no bajo el otro (`--force`, el upgrade a OCR o el backfill de la marca no se propagan), y
  el ancla de fuente (D-20) vigila una sola. Se **reporta, no se repara**: copiar la «buena» sobre
  las otras escondería que medio corpus se re-extrajo. Población: `raw/fulltext/`.
- **Nota de paper sin `## Abstract`** (#124/#277, `sin_abstract`) — detalle en *Backlog —
  verificación y garantías*, donde vive con sus hermanas de #124; es bloqueante.
- **`sources:` con autor o año que Crossref desmiente** (#353, `fuente_metadata_falsa`) — detalle
  en *Backlog — curación, registro y búsqueda*, junto a sus hermanas backlog; es bloqueante. Su
  cuarta salida, cuando el equivocado es el catálogo, es la firma `metadata_revisada` (#463).
- **Driver `merge=ours` REGISTRADO en un clon que tiene `origin`** (#390, invierte #99):
  `merge=ours` es una regla por **path** y git no puede condicionarla por remoto, así que el mismo
  driver que protege contra `upstream` **descarta en silencio** lo que traiga `origin` — la otra
  máquina del mismo usuario, sin conflicto y sin aviso. Arreglo:
  `git config --unset merge.ours.driver`, y traer el template con
  `git -c merge.ours.driver=true merge upstream/main`, que conserva la protección sin dejarla
  puesta contra `origin`. ⚠ Sin `origin` el chequeo **no aplica**: ahí el driver es pura
  protección. Se reporta **una vez** —es una decisión del clon, no de cada patrón— nombrando
  cuántos patrones abarca.

### Schema retirado (`schema_retirado`, #624)

Un schema que el lector ya no interpreta **se detecta y bloquea**, nunca se lee con un lector
tolerante (INV-13). Los diez detectores son **una tabla** de once filas (`lint.RETIRED_SCHEMAS`:
las extracciones en `build/` ya no se publican bajo el título de `busqueda:`, AUD-381) y **una
función** (`lint.retired_schema`); el driver de verificación saltea la nota sobre lo que la tabla
contestó. Cada hallazgo nombra su fila y su población (`[old_facets · papers] …`), y la
categoría declara la suma de las tres poblaciones (INV-40). Los migradores de un solo uso salieron
de HEAD en #624 —medido: ninguna instancia activa tenía nada que migrar— y viven en el tag
**`v1.411.3`** (`cfg.RETIRED_MIGRATORS_TAG`): la receta es *«re-ingestar, o migrar con el
template en el tag»*, con el comando que ese tag trae.

| Fila | Mira | Población | Qué detecta | Salida (en el tag `v1.411.3`) |
|---|---|---|---|---|
| `old_facets` | frontmatter de paper | papers | `topics:` (pre-R-5; el vigente es `facets:`) | `make_notes.py --migrate-facets` |
| `old_bearing` | frontmatter de paper | papers | `bearing:` (pre-D-21; la postura vive en la hipótesis) | `make_notes.py --migrate-bearing` |
| `campos_txt_viejos` | frontmatter de paper | papers | `symbols_lost` / `fulltext_layout` (#205) | `make_notes.py --migrate-txt-fields` |
| `old_no_sintetizado` | frontmatter de paper | papers | `no_sintetizado` escalar (#553: es por sujeto) | `make_notes.py --migrate-no-sintetizado` |
| `vistas_schema_viejo` | cuerpo de paper | papers | `## Extracción (LLM)` sin `vistas[]` (#188) | `make_notes.py --migrate-vistas` |
| `old_disputes` | frontmatter de toda nota | entidades | `planets[].disputes[]` (#71), y su forma inválida (`disputes` que no es lista) | `make_notes.py --migrate-disputes` |
| `verif_inline` | nota con bloque de verificación | entidades | la tabla todavía DENTRO de la nota (#344) | `make_notes.py --migrate-verif-sidecar` |
| `old_verif_template` | hermano `.verif.md` | entidades | plantilla sin `Ancla` / `Hash fuente`: nada evaluable | re-correr `verify-citations` (operación viva) |
| `old_registro` | registro | registros | `busqueda:` (mapa, pre-D-28) | `make_notes.py --migrate-registros` (o re-correr la cadena) |
| `extraccion_en_build` | `build/` | registros | extracciones en `build/*/extraccion/` (pre-#311): no viajan | `make_notes.py --migrate-extracciones` |
| `legacy_triage` | `build/` | registros | `build/<slug>/triage.json` (pre-1.9.0), barrido propio; un JSON roto cuenta `?` | `triage.py <slug> --migrate` |

## WARN (se revisa a mano, no frena)

- **Fuga de implementación** (regla #0): heurística de alta señal (perilla/dial/`w_j`/`peso(`);
  cada hit se revisa y se saca del vault si es material de implementación. **No mira las
  `SECCIONES_ESTAMPADAS`** (#214): una traducción no es una afirmación de la bóveda, y el «nuestro
  código» del castellano es el *our code* **del paper**. La exención **no** alcanza a
  `## Vista — <sujeto>`: esa prosa la escribe el extractor y ahí una fuga sería real.
- **Áreas de `concepts/` fuera de `concept_areas`**: las áreas son abiertas, la lista es referencia
  para el typo-check, **nunca se bloquea** (`make_notes` avisa pero crea igual). Si el objetivo no
  declara `concept_areas`, el typo-check queda **apagado** y el lint lo dice (una línea): la lista
  no se infiere del disco, porque eso convertiría un typo ya cometido en "área declarada".
- **Objetivo sin instanciar** (`objective.name` sigue en el placeholder del template): la bóveda
  clasifica "core" con la regex del ejemplo — correr el skill `setup`.
- **PDF ↔ disco** (higiene): el campo `pdf` no refleja el PDF real (bajado y `null`, o puntero
  roto). Su hermano **cuerpo ↔ frontmatter**: el link `[📄 PDF]` de la cabecera —metadata derivada—
  debe existir sii `pdf` apunta a un PDF vigente. Las dos las cierra
  `python scripts/make_notes.py --restamp-pdf-links`, que desde #304 estampa **primero el campo**
  por verdad de disco (`stamp_pdf`, el gemelo de `stamp_fulltext`) y después el link: hasta
  entonces el lint imprimía la ruta exacta y **ningún comando la aplicaba** —`pdf:` se escribía sólo
  al crear el stub, así que el PDF que aparece después (rescate manual, cierre de un `pending`) no
  se linkeaba nunca; medido, 4 de 4—. "Cabecera fuera del contrato" pide normalizar la cabecera
  primero.
- **Bloque con más de un hecho** (#408): bloque con `[[bibcode]]` arriba del p90 medido en largo
  (`BLOQUE_MAX_CHARS`, 1000) o en hechos citados (`BLOQUE_MAX_HECHOS`, 5: citas «…» + localizadores
  `(p. N)`/`(L N)`). Medido sobre 672 bloques de una bóveda real: los tres bloques donde nacieron
  los defectos al CORREGIR estaban en el p90 o arriba — el peor era el más largo de toda la bóveda.
  Un bloque largo tiene costuras, y las costuras es donde el empalme rompe. **Resolución: partir**
  —dos párrafos en prosa, dos filas del mismo eje en una tabla— con `apply_fixes` y `nuevo` como
  lista de bloques. No bloquea: una transcripción de tabla declarada es larga y está bien.
- **Costura de unidad** (#406): una unidad (`m/s`, `km/s`, `pc`, `M⊕`…) que no sigue a un número —
  «2 puntos m/s» donde el `m/s` era del `1,70` de la frase anterior— es la firma mecánica de un
  empalme mal hecho, y es exactamente lo que ninguna otra capa ve: `contrast --validar`,
  `lint --cierre` y el fan-out miran las CITAS, y la prosa entre ellas no la mira nadie. Tres
  filtros medidos (número, cuantificador y preposición antes; unidad-anotación seguida de coma):
  53 → 19 → **3** hits sobre 224 notas, los 3 falsos positivos revisables. Lo que se midió y
  DESCARTÓ: el shingle repetido (74 falsos positivos, 0 verdaderos sobre el defecto real).
- **Agregación sin `inferencia`** (#556, firmable como las anteriores): una oración de ficha o
  concepto que cuantifica sobre el corpus o sobre varias fuentes («el corpus», «las N fuentes»,
  «casi todos», «la mayoría de») sin `[[bibcode]]` propio ni la marca `(inferencia de [[…]])` en su
  bloque. El preflight de #490 sólo mira líneas que agregó un corrector; la prosa de la síntesis no
  tenía red. Afuera por estructura: `## Huecos`, blockquotes, filas, secciones estampadas, la
  oración que sólo introduce («…:») y las líneas `_plantilla_`. Medido en una bóveda real (28 notas
  de entidad): el patrón ancho del issue («ningún», «todas», rangos) daba 136 hits; éste, 27,
  ~2/3 agregaciones reales.
- **Autor ajeno** (#594, firmable como las anteriores): un «Apellido et al.» **sin año** en una
  línea de ficha, concepto o query cuyos `[[bibcode]]` no son de ese primer autor (`first_author`
  del paper). Ninguna capa miraba el autor que la prosa le pega a una cita: el juez de verify juzga
  el contenido, y «Al Moulla et al.» sobre un paper de Artigau pasó verify y `--cierre`. Con año
  es casi siempre segunda mano legítima y queda afuera; la línea cuyos bibcodes no tienen
  `first_author` no se evalúa. El apellido sale de `cfg.author_surname` —la misma extracción que
  `contrast.autor` y `check_sources`—: «Gautam V. Pendse» da `Pendse` (#612). Por **línea**, como se midió: sobre una bóveda real (635 papers),
  30 hits sobre 139 menciones sin año, todos segunda mano salvo el caso real. El año que el
  hard-wrap pasó al renglón siguiente **del mismo bloque** cuenta (v1.408.1: 3 falsos positivos
  de 29 en la instancia, «según Donati et al.⏎(1997)»); los autores siguen siendo los de la línea,
  así que la mención y su `[[bibcode]]` en renglones distintos no se ven. Corre después del
  barrido (necesita el `first_author` de todos los papers).
- **`.obsidian/` en la raíz del repo**: la bóveda se abrió mal (el grafo indexa el andamiaje);
  abrir `vault/` como vault y borrar ese directorio.
- **Alias de más** (declarado en `stars.yaml` y que resuelve a otro objeto).

## Precondiciones de `verify-citations` (las tres son **backlog**)

Se listan para que el fan-out no corra sobre aire — severidad **backlog** en las tres
(`SEV_BACKLOG`; «precondición» describe para qué sirven, no es un nivel del reporte): **citas no
verificables** (`unverifiable`: bibcode citado sin su `.txt` en `vault/raw/fulltext/`), **fuentes
pendientes** (`pending_srcs`: `pending_source` con uno de los cuatro valores de `cfg.PENDING_OK`
—`paywall|scan|unextractable|adquisicion`—, derivada al usuario con su puntero) y **fulltext
ilegible** (`illegible_txt`: mojibake, escaneo sin capa de texto, o marca de agua repetida por
página — existe pero no sirve para grep ni verify; rescate: PDF sano, OCR, o marcar `pending`).

## Backlog — verificación y garantías

- **Localizador ajeno** (#594): un par `soportada` cuya columna `Localizador` del hermano
  dice `otro_lugar` o `sin_localizador`: el contenido está en la fuente, pero no donde la nota dice.
  No bloquea (el dato es verdadero); se cierra corrigiendo el localizador en la nota, lo que vence
  el ancla y la re-verificación vuelve con `ok`. Medido en una bóveda real: 7 de 40 pares
  `soportada` con algún localizador equivocado.
- **Localizador sólo-página** (#598, `localizador_solo_pagina`): la prosa le pega a un `[[bibcode]]` sólo «(p. N)» y
  la extracción de esa fuente ubica algo en esa página por sección, figura, tabla o ecuación
  (`lib_quotes.structural_index`, un segmento del `linea` = un lugar). Muestra los candidatos como
  **pista**, no como propuesta: el aviso es real 20/20, pero el candidato acierta 13/20 (a veces
  el único es otra sección de la misma página); el localizador se confirma en el PDF. Sin estructural para esa página (resúmenes, libros sin
  numeración) no se reporta. `contrast --cita` avisa lo mismo al emitir el fragmento, sin sustituir.
  Medido en una bóveda real: 337 de 822 paréntesis sólo-página pegados a un `[[bibcode]]`.
- **Pares de verificación vencidos** (D-4/D-20), por **par** y no por archivo: *sin verificar*,
  *vencido por edición* (el ancla no coincide), *vencido por fuente* (el archivo leído cambió),
  *fila huérfana* (la afirmación se borró). Bloquean con `--cierre` (R-1).
- **Cobertura de verificación**: nota con citas **en prosa** (los `[[bibcode]]` de secciones
  estampadas no son citas) y sin bloque `## Verificación de citas` → nunca pasó por el skill. D-5
  dice que la nota **nace 100% verificada**, así que no es deuda vieja: es la operación que la tocó
  sin terminar (INV-79). Bloquea con `--cierre`.
- **Verificación stale**: la nota se editó después de la fecha de su bloque; red para notas con
  bloque y sin tabla parseable (las anclas son el mecanismo principal). Se mide por `git`; fuera de
  un repo cae a **⛔ No evaluado**, nunca a silencio (D-43). La rama "bloque sin fecha" corre
  siempre.
  ⛔ **La fecha del archivo es sólo el DISPARADOR (#431):** lo que se reporta es lo que dice
  `lint.prose_changed_since` sobre la prosa **fuera de `cfg.SECCIONES_ESTAMPADAS`** —la versión
  committeada hasta la fecha del bloque contra el **working tree**, así que la edición todavía sin
  commitear también se exonera—. `## Verificación de citas` es una sección estampada: `pairs_of` no
  la mira, así que editarla no puede cambiar ninguna afirmación ni ningún ancla, y sin embargo
  cambiaba el archivo (medido: **4 de 8** hallazgos de la categoría, los cuatro dejados por el
  mantenimiento que el propio framework pide — escribir el triage de la corrida, marcar una `acota`
  resuelta, re-anclar). El hallazgo dice además **qué** cambió (cuántos bloques citables difieren y
  un extracto del primero); si no hay commit hasta esa fecha o `git` falla, se cae al comportamiento
  viejo **declarándolo** («no se pudo aislar la prosa: se compara la fecha del archivo»). Cuesta dos
  llamadas a `git` por nota **disparada**, no por nota.
  ⛔ **Y la fecha contra la que se compara es `max(fecha del bloque, re-anclado | ronda parcial)` (#499, #617).** El
  comando que el propio framework manda correr para cerrar esta categoría —`write_verif_sidecar
  --reanclar` (#480)— **conserva** la fecha del bloque a propósito (#395: re-anclar no es
  verificar), así que la comparación por fecha dejaba encendida para siempre justo la corrección
  DERIVADA de la verificación (#282/#257), que se re-ancla y no se re-pregunta (salvo la fila que
  exigía acción —`no-soportada`/`contradice` vigente o `acota` sin resolver—, que va a
  re-verificar, #539, y con `--reanclar --fixes <dir>` el par que un fix reescribió, #646). Hoy `--reanclar`
  **declara** el arrastre en el encabezado (`## Verificación de citas (2026-09-20 · re-anclado
  2026-09-22)`) y el detector compara contra esa fecha; el mensaje nombra las dos. Medido en
  `Almagesto-Tesis` (2026-09-22): **9 de 14** notas de entidad, 1499 pares, `--reanclar` moviendo
  **0 filas** en las nueve (el hermano ya estaba en sincronía: lo que faltaba era el declarante) →
  categoría **9 → 0**, con la fecha de verificación intacta. D-12 publica el arrastre al lado de
  la fecha de verificación, y desde #550 el mismo `emit` re-estampa la cabecera `> _Estado —_`, así
  que cerrar esta categoría ya no deja ese backlog detrás (también en `--dry-run`, AUD-589).
  ⛔ **Y el arrastre cubre la corrección todavía sin commitear (AUD-542).** El lint corre antes del
  commit, así que «el commit a la fecha del arrastre» es HEAD sin la corrección: si **pares y filas
  del hermano son el MISMO conjunto** `(bibcode, ancla)`, los bloques citados quedan certificados por
  sus filas y **sólo ellos**; el resto de la prosa se compara contra git como siempre (#605: un
  párrafo sin cita agregado después del arrastre —aun el mismo día— o un bloque citado borrado, cuya
  fila queda colgando, disparan).
  ⛔ **Y «cambió» lo decide el CONJUNTO DE ANCLAS de los bloques citables (#445)**, que es lo que las
  filas cuelgan (D-4): una línea en blanco entre una tabla y un `## ` —la edición que *Forma del
  artefacto* pide—, un encabezado renombrado o un fence no mueven ninguna ancla y **no disparan**.
  Texto contra texto disparaba sobre esa línea con `reverify_subset` diciendo «0 anclas cambian»:
  cerrar un hallazgo producía otro. Un bloque citable **borrado** sí dispara (sus filas quedan
  huérfanas) y el hallazgo lo dice.
- **Condición con su clase escrita DOS veces** (#427, dentro de *Condición sin clasificar*): para
  `condition_resolved` esa celda es igual de muda —lee el token que sigue al **primer** separador y
  ahí encuentra la clase, no la resolución— así que la fila se resuelve, la celda lo dice, y el
  conteo la sigue contando como pendiente para siempre. Medido: 41 de 957 celdas, 7 de ellas
  `acota`. Se cierra re-verificando el par, o con el migrador del tag `v1.411.3` (#624).
  ⛔ **Y la celda puede ser una CADENA** (#451): `acota→resuelta: <dónde> · <vieja> ⟂ acota:
  <nueva>` — la clase, la resolución y el conteo se deciden por el **último eslabón**
  (`lb.current_condition`), igual que el veredicto de al lado (#450). Una fila así vuelve a contar
  como **`acota` pendiente**, que es lo que es: la resolución firmada vale para la condición vieja,
  no para la que trajo la ronda nueva.
- **Condición `acota` resuelta en un destino que no se sostiene** (#576, `cond_destino`, backlog):
  `acota→resuelta: <dónde>` afirma algo **sobre la nota**, y con texto libre nada lo cruzaba.
  `<dónde>` es vocabulario cerrado (`lb.CONDITION_DESTINATIONS`): **`bloque`** (la condición vive
  en el bloque del propio par: su ítem, fila o celda), **`siguiente`** (el bloque que le sigue),
  **`huecos`** (`## Huecos`), **`regimen`** o **`inventario`** (una fila de `## Régimen de
  validez` / `## Inventario por eje` con el `[[bibcode]]` del par), con detalle libre opcional
  detrás de ` — ` (`lb.resolution_split`). Dos hallazgos: el destino **fuera de vocabulario**
  (sólo en el eslabón vigente, el que `--resolver` puede re-declarar) y **un destino-tabla sin
  ninguna fila que linkee el bibcode** (en **todo** eslabón: el viejo también lo afirma).
  `bloque`, `siguiente` y `huecos` sólo se validan: la condición vive en prosa y no hay cruce
  barato y preciso. Backlog como su hermana de la misma celda
  (`cond_sin_clasificar`, #221). Se cierra con `--resolver <ancla>:<bibcode>=<destino>`, que
  antepone el destino al texto libre y lo conserva **entero** como detalle, sin pisarlo ni adivinar
  qué parte repite el destino (#613; el migrador por grafías conocidas se retiró en #624). ⚠ El cruce es **por bibcode**: no ve la condición que no llegó a una fila existente
  de esa fuente (medido en #576: 0 de los 6 casos de rv-doppler). La prosa de *Condiciones
  perdidas* queda fuera de alcance.
- **Condición `acota` sin resolver** (#651, `acota_abierta`, `SEV_CIERRE`): la `acota` vigente
  (último eslabón, #451) que nadie resolvió — fuera de su condición la afirmación es falsa, así que
  se resuelve sí o sí (#221/#576). Antes sólo la contaba la cabecera («1 `acota` (0 resueltas)») y
  una ronda que devolvía una nueva la dejaba abierta con el lint en rc 0. Mismo lector que la
  cabecera (`condition_kind` + `condition_resolved`); una celda `acota→resuelta: … ⟂ acota: …` está
  **abierta**. Población: filas con condición. Se cierra con `--resolver <ancla>:<bibcode>=<destino>`.
- **Celda truncada que no puede truncarse** (#226): sólo `Afirmación (extracto)` admite `…`;
  `Evidencia` (con su localizador al final, completo) y `Condición` no. Y la fila donde el cruce de
  localizadores **no se pudo evaluar** se reporta como *no evaluable*, no como ok.
- **Sub-sección del bloque con un conteo que su propia tabla desmiente** (#280): INV-81 mecanizó la
  cabecera y dejó las tres sub-secciones como prosa libre, y derivaron igual — medido, «las 20
  marcadas `acota`» sobre una tabla con **3**. Los fragmentos los genera
  `lib_blocks.verif_subsection_lines`, el mismo código que lee la tabla; *Omisiones* no lleva número
  (es juicio, no está en la tabla). Sólo se reporta la sub-sección **presente**: la ausente ya la
  reporta el chequeo de #232. ⛔ **La comparación va normalizada** (`lb.subsection_split` ubica la
  línea, `lb.fragment_stated` compara, #430): cruda, la sub-sección cuyo fragmento un fan-out puso
  en negrita se reportaba desincronizada y **ninguna edición la cerraba** —el conteo ES el
  correcto—. Regla de método nº 4, quinta vez (#168, #276, #283, #309).
- **Prosa de una sub-sección que no cierra como frase** (#577, misma categoría, backlog): #430
  garantiza que el triage no se **pierda**, no que esté **entero**. Se lee el **párrafo** (con su
  hard-wrap, `lb.subsection_free_text`, el mismo lector del escritor) y se reporta el que termina
  en `,` `;` `:` o en una palabra pelada (`lb.subsection_cut`); exentos el «ninguna» de una
  palabra y el pendiente. Medido: el escritor de 1.239.0–1.249.x leía sólo la primera línea y
  dejó cuatro sub-secciones cortadas un mes con lint y `--cierre` en 0. ⚠ Mira el **final**: el
  párrafo empalmado por la mitad y cerrado después pasa.
- **Veredicto que exigió acción y una ronda posterior limpió PELADO** (#522, misma categoría,
  backlog): `contradice→soportada` se cuenta como soportada y sale de «N contradicen» —medido: 47
  filas en 9 notas, siete publicando «0 contradicen»—. El escritor lo producía hasta 1.331.0; desde
  1.332.0 anota `→corregida` (`lb.chained_verdict`). Se cierra re-verificando esos pares, o con el
  migrador del tag `v1.411.3` (#624; conservaba la fecha del bloque).
- **Cabecera del bloque desincronizada de la tabla de su hermano** (#344/INV-148, **R-1**: backlog
  en la pasada periódica, **bloquea con `--cierre`**). INV-81 cruzando archivos: los conteos los da
  `lib_blocks.verif_summary`, el mismo código que lee la tabla, y desde #344 la tabla vive en OTRO
  archivo — la cabecera es lo único del rastro que viaja con la nota, así que si deriva el
  consumidor no tiene con qué notarlo. Se exige la **línea canónica entera** (hasta 1.164.0 se
  comparaba sólo el fragmento «N pares», con la tabla ahí al lado para desmentirla), comparada con
  el markdown normalizado. Bloquea con `--cierre` porque la cabecera la escribe `verify-citations`,
  que es paso de cierre.
- **Cabecera publicada ≠ la que el estampador daría hoy** (#233): nadie cruzaba lo publicado con lo
  producible — una nota puede publicar dos de las tres fechas obligatorias y pasar el gate.
- **Nota de paper sin `## Abstract`** (#124/#277, **bloqueante** — listada arriba en
  *Bloqueantes*; el detalle vive acá con sus hermanas): es la única capa **auditable**
  del cuerpo —copia de catálogo, no síntesis— y `classify_offline` la lee para re-clasificar sin
  `build/` (D-49). Medido: **39 de 138** notas de una bóveda real ya no la tenían, con el lint en
  rc 0, porque el stub off-ADS nunca la escribía y nadie chequeaba. Se cierra con
  `python scripts/make_notes.py --restamp-abstracts` (escribe la SECCIÓN con `_(no disponible)_`;
  el contenido lo completa la próxima extracción, que no pisa un verbatim ya puesto).
- **Nota de paper sin `## Conclusiones`** (#124/#277, backlog): son lo que el paper afirma **sin
  lente**, o sea lo que hace barata una segunda vista cuando otro sujeto reclama el mismo paper.
  Tres exenciones, las tres estructurales: `unidad_cita: pagina` (un libro no tiene esa sección),
  sin PDF en disco o con la vista construida del abstract (#207: no las tiene por construcción), y
  la escotilla declarada **`sin_conclusiones: <motivo>`** — motivo obligatorio, como toda escotilla
  de curación acá; la declarada se reporta aparte, en «visible, no es deuda». Cuando la lectura
  vuelve sin conclusiones, `harvest_views` imprime la línea lista para pegar y **no** la escribe
  (#538): si la fuente no tiene esa sección lo decide quien leyó; propone exactamente cuando este
  chequeo pide — un predicado para los dos, `cfg.conclusions_owed` (#611). Y avisa en la otra dirección
  (#546): la lectura que vuelve vacía **y lo declara en `salvedades`** contra una nota que ya
  publica `## Conclusiones` de una lectura vieja — propone sacar la sección, no la saca.
- **Nota de paper sin el aviso de capa LLM** (#247/#277, backlog): es la clase de nota con más
  contenido generado y era la única sin el aviso que nombra sus tres capas. La marca se busca en el
  **cuerpo** (un `pending_motivo` que la mencione daría falso negativo, AUD-135) y la repara
  `--restamp-headers`, que desde #277 también arregla la nota que tiene la línea del generador y
  perdió el blockquote — antes esa nota no se reparaba nunca y la categoría era incerrable.
- ⛔ **Cita textual que la EXTRACCIÓN desmiente** (#318/#321, `--cierre`): bloquea sólo con
  **evidencia positiva** de que la cita se movió o se completó — la frase está verbatim en la
  extracción de **otro** bibcode de la nota (atribución), o coincide un prefijo largo del mismo
  bibcode y **diverge la cola** (el patrón de #314, la cita completada al copiar). Sube a bloqueante
  con `--cierre <slug>`: una operación que altera una cita textual no puede cerrar en verde.
  ⛔ **El silencio de la extracción NO cuenta** (#321): es una transcripción **selectiva y lenteada**
  (#188) y el framework manda citar del PDF (#205), así que «no está en el JSON» no prueba
  fabricación — medido, entre los 20 hits de esa clase había citas legítimas, una usada por #315
  como ejemplo de cita **correcta**. Ese caso queda en backlog, junto con la fuente **sin extracción
  en disco** (no evaluable) y la cita **ambigua** (#316). Es la doctrina de siempre: **evidencia
  positiva bloquea, el silencio se declara** (D-43).
  ⚠ Y para clasificar un hit hay que volver a la **nota**, no al reporte: el extracto va truncado a
  70 caracteres (#226), así que decidir desde el reporte da un resultado falso.
- **Cita textual entre comillas que su fuente no contiene** (#220): «esta cadena está en este
  archivo» es un `grep`, no un LLM. ⛔ **Se decide contra la EXTRACCIÓN antes que contra el `.txt`**
  (#315/#317): la extracción es la transcripción hecha **leyendo el PDF**, así que una cita que está
  ahí y no en el `.txt` dice que el índice está degradado y **la nota está bien** (cae en la
  categoría de #288), mientras que una que no está en ninguno de los dos la **inventó el
  sintetizador**. Con el `.txt` como único juez la señal era **2 de 17** en un concepto y **0 de
  35** en otro — un detector que delega 54 confirmaciones manuales al PDF se deja de leer.
  ⛔ **En una nota de PAPER el bibcode de la NOTA se suma a los candidatos** (#394, el simétrico de
  #373 que `contrast` ya tenía): ahí el bibcode **es la nota**, no un `[[wikilink]]`, así que la
  transcripción de su `## Vista` se juzgaba contra el `.txt` del vecino —que en esa frase es una
  **mención**—. Medido: **5 de 19** hallazgos de esta categoría eran palabras del propio paper, 3
  verbatim en su propio `.txt`, y la misma cita salía limpia en `contrast --validar`: dos
  veredictos sobre una cita es la divergencia que #324 declaró prohibida, por eso la regla es **una
  función** (`cfg.note_own_bibcode`/`cfg.with_own_bibcode`) y no una copia. **Suma, nunca
  reemplaza**: con «el adyacente cede», la cita legítima del vecino queda juzgada contra el `.txt`
  propio y el falso positivo cambia de dirección en vez de desaparecer.
  ⛔ **Y la cita se prueba contra SU fuente, no contra todas las del bloque** (#316): el dueño es el
  `[[bibcode]]` adyacente (la convención `«…» [[bib]]`), y una **lista** de fuentes pegada a la cita
  (`[[A]], [[B]]`) no tiene dueño — ahí se prueba contra todas y **el mensaje declara que el
  hallazgo es más débil**. ⛔ **La adyacencia se EXIGE (#325):** entre la cita y su link sólo puede
  haber puntuación, markup de cierre y el paréntesis del localizador (`»* (p. 4) [[bib]]`); antes de
  la cita se admite la cláusula que la introduce (`[[bib]] dice: «…»`) pero no cruzar otra cita, un
  fin de línea, un punto y seguido o un borde de celda; y **en una fila de tabla manda la columna
  *Fuente*** (la celda que contiene sólo un `[[bibcode]]`). Hasta 1.135.0 la convención estaba
  documentada y no exigida —tomaba el primer link posterior a **cualquier** distancia: 131, 247, 436
  y 657 caracteres medidos—, así que una **mención** («…atribuyendo ese paso a [[X]]») le ganaba a la
  fuente declarada: **6 de 12 hallazgos bloqueantes** de una bóveda real eran notas que atribuyen
  bien. Con prosa en el medio no hay dueño → ambigüedad → no bloquea. Medido: 12 de 12 hallazgos duros de un hub eran párrafos de contraste que
  atribuían bien en prosa, y «resolverlos» —reatribuir la cita al bibcode contra el que se testeó—
  habría **destruido la inferencia** que la nota declara. Tres estados: está → nada; no está en ninguna → hallazgo
  (no-verbatim o de otra fuente, se distingue a mano); **no evaluable** (sin `.txt` o
  `fulltext_source: ocr`) → categoría propia, porque contarlo en contra sería inventar deuda.
  ⛔ **La matemática PARTE la cita, no se borra (#326):** `$…$` se eliminaba y las dos mitades se
  **pegaban**, produciendo una cadena que no existe en ningún `.txt` — el mismo argumento por el que
  la elipsis parte, aplicado al marcador equivocado. Con `CLAUDE.md` mandando `$...$` en la bóveda,
  la población afectada era toda cita que toque una fórmula (**412 de 3036** medidas), y ninguna
  podía pasar el primer paso del veredicto: el detector mandaba a corregir lo ya correcto y no había
  corrección que lo apagara.
  ⛔ `pdf_source: eprint` **salió de la exención en #275**: cubría 45 de 49 papers de una ficha real
  y dejaba el chequeo con población **cero** (66 citas, 0 evaluadas), o sea un `(0)` que se lee
  verde. Desde #205 el `.txt` se deriva del mismo PDF eprint que el extractor abrió, y este chequeo
  no pregunta si el valor coincide con el publicado —ahí `eprint` sigue siendo salvedad, para
  `verify-citations`— sino si la cadena está en el archivo que se leyó. Y el comparador resuelve
  dos mañas del formato que producían falsos positivos en masa: el **guión de corte** (se borra de
  los dos lados) y el **de-entrelazado por canaleta** de un `.txt` a dos columnas — se busca por
  columna, nunca en el texto plano, porque ahí vive el empalme col.1→col.2 que nadie escribió (#46).
  La población declarada son **las citas evaluables**, no las notas.
  ⚠ **Un hallazgo de esta categoría NO se resuelve editando la nota contra el `.txt`** (#288):
  desde #205 el `.txt` es el **índice**, no la fuente, y en un paper a dos columnas empalma texto
  vecino en medio de la frase — una cita correcta aparece rota. Se confirma en el **PDF**; si el PDF
  la dice, el defecto es de la extracción y la cita **no se toca**. Cuando eso se puede decidir
  mecánicamente —números de línea metidos entre las palabras— el hallazgo cae en su propia
  categoría, *«la fuente SÍ la dice y el `.txt` la parte»*, que no pide corregir nada de la nota.
  Medido abriendo cinco hallazgos uno por uno: **cuatro eran el artefacto, uno era la nota**.
  ⛔ Y desde #267 se chequean también las citas del **frontmatter**: `disputes[].posiciones[].value`
  contra **su propia** `ref` —juntar los refs de la nota fabricaría una atribución cruzada— y
  `disputes[].note` contra cualquiera de las fuentes de esa disputa (misma regla que el cuerpo),
  y la firma `cita_revisada` las exime igual que en el cuerpo (#633).
  Quedaban fuera de todo, porque `pairs_of` opera sobre el cuerpo: medido, 23 posiciones con `ref:`
  y 6 citas textuales sin mirar en una ficha real, y una corrección de la verificación que aterrizó
  sólo en la prosa y dejó el frontmatter —la capa que el contrato llama auditable— con el número
  viejo. Sólo cuenta si **ninguna** fuente del bloque la tiene; la cita elidida
  (`«A … B»`) se chequea por fragmentos; la **página** no se puede chequear así y se dice (media red
  declarada vale más que ninguna). Existe porque el eje *¿la fuente dice esto?* es **ortogonal** a
  *¿la cita es verbatim?*: seis citas no-verbatim volvieron `soportada`, correctamente.
- **Cita que sólo la extracción atestigua** (#333/#454/#634, backlog). ⛔ **Sin testigo propio
  (#454/#634):** toda la `## Vista` de una nota de paper (con sus `### Lente`) la copia la máquina
  del JSON, así que ahí la extracción no es testigo; si el `.txt` calla, la cita cae acá, no
  evaluable con su motivo (D-43) y con la marca `⚠verificar en el PDF`, nunca como `txt_degradado`.
  **Tampoco acusa** (v1.415.32): ni la cola divergente (#373/#314), ni el prefijo de un PDF
  reemplazado (#437), ni el `txt_acusa` que arrancaba en ella — una vista **corregida contra el
  PDF** difiere de su JSON a propósito y bloqueaba. La extracción sólo **enruta**: si todavía trae
  la cita, cae acá; si no (la vista se editó), en *«Cita textual que no está en su fuente»*, firmable.
  El único juez de una cita copiada es el `.txt` de su fuente (acusa con #333, absuelve con #288).
  **Las DOS lecturas del mismo PDF no coinciden** (#333): la extracción aprueba la cita
  —o sea que el detector de arriba dice `✅`— y el `.txt` de **esa misma fuente** trae un prefijo
  largo de la cita y **sigue distinto**. ⛔ La discrepancia **no** es «PDF vs `.txt`»: el PDF es la
  fuente y siempre tiene razón; lo que difiere es **quién lo leyó** —`pdftotext`, determinista, y un
  LLM—, así que lo único cierto es *andá a mirar esta página*. Existe porque una cita alterada que
  nace **en la extracción** es invisible para `contrast --validar` por construcción: su juez **es**
  la extracción (#315/#317), y hasta 1.161.0 el `.txt` sólo podía absolver.
  ⛔ **Y la extracción de un PDF REEMPLAZADO no acusa sola (#437):** con cualquiera de las marcas
  de `REPLACED_DOC_MARKS` —`_paginacion`, que abre la deuda, y `_repaginado`/`_repaginado_parcial`,
  que la cierran (#495: repaginar actualiza los LOCALIZADORES y nunca la transcripción, así que la
  razón por la que la cola no puede juzgar sobrevive al cierre)—, su cola
  distinta es la redacción del preprint contra la del publicado (medido: 23 pares de copyedición,
  la nota correcta bloqueaba y la incorrecta pasaba). Ahí «cambiada» se mide contra el PDF que está
  en disco: la cita verbatim en el `.txt` nuevo pasa; el `.txt` nuevo que trae el arranque y sigue
  distinto **bloquea** (`cita_inventada`, nombrando al testigo nuevo); y el `.txt` nuevo que calla
  cae acá, con la marca — nunca «pasa». La atribución movida bloquea igual: no depende del documento.
  Lo que vuelve admisible la acusación es una asimetría medida: **cuando el `.txt` falla la cadena
  está AUSENTE, no distinta** (matemática, corte de columnas, salto de línea). De ahí las tres
  guardas, y la del medio es la que compró la re-medición: la divergencia arranca en un **borde de
  palabra** —`pdftotext` rompe PALABRAS (ligadura `ﬁ`, `mix tures`, empalme) y un LLM que transcribe
  mal cambia PALABRAS—, no toca `$…$` ni un borde de celda, y el `.txt` sigue al menos
  `CITA_COLA_MIN` caracteres (una lectura que se corta calla, no contradice). Medido sobre una
  bóveda real el 2026-08-31, con el cortador de #332/#336 ya arreglado: de 25 citas aprobadas con un
  solo testigo, **7 candidatas → 3 acusaciones, las 3 verdaderas** (los 4 descartes eran artefactos
  del `.txt`, cazados por el borde de palabra). **Backlog, nunca bloqueante**: el `.txt` es un índice
  degradado y desde #323 este gate frena operaciones. ⛔ **La salida es la marca, no la corrección**
  (#341): cuál de las dos lecturas gana lo decide quien abra la página — medido en contra, el
  `log.md` de esa bóveda registra una corrección previa que recortó la nota **hacia** la cadena
  inventada porque el `.txt` partido parecía decirla. Por eso `contrast --validar` **emite**
  `⚠verificar en el PDF (<las dos colas>, <fecha>)` lista para pegar y **no escribe** en `vault/`;
  una vez pegada, la levanta la categoría **`verificar_pdf`** (el bullet siguiente). Desde 1.162.0
  el string vive en `lib_config.VERIFICAR_PDF_MARK`: con dos copias, una herramienta podía proponer
  una marca que ningún detector levanta — deuda escrita que se lee como agendada y no lo está.
- **Marcada para chequear contra el PDF** (#225, `verificar_pdf`, backlog): la cuarta marca en
  línea, `⚠verificar en el PDF (<qué se dudó>, <fecha>)`, es deuda **abierta** —la producen
  `audit-note` y `contrast --validar`— y se reporta con su línea hasta que alguien abra el PDF, la
  verifique y **saque la marca**. Nunca bloqueante: la afirmación puede ser cierta, y la marca
  existe para hacerla visible sin destruirla, igual que `⛔retractada` y `⚠desactualizado`.
- **Vista que compara con el corpus** (#648, `vista_comparativa`, backlog): la `## Vista` dice
  lo que dice ESA fuente; comparar es `inferencia` y va al `## Inventario por eje`. Dos señales por
  línea: un superlativo sobre el tema/corpus/bóveda, «las otras fuentes», «el resto del tema»,
  «ninguna otra fuente» (fuera de «…» y del aviso «No se compara acá»); o un `[[X]]` de otra nota de
  paper, sin `inferencia` ni «segunda mano» en la línea, **posterior** al paper o cuyo primer autor
  no aparece en su `.txt`. Falso positivo declarado: «fuentes» de BSS (señales, no papers).
- **Referencia con la página de la lista propia** (#647, `ref_pagina_propia`, backlog): en una
  `## Vista`, `«Título», venue (vol./no./Proc./año), p. N` —página suelta, sin rango— con N
  dentro de las páginas impresas del propio paper (Crossref → `bibtex` → conteo del PDF trasladado
  por la numeración que imprime su `.txt`, #655) es la página donde la fuente imprime su
  bibliografía, no la del trabajo citado. `verify-citations` no la ve: la fuente «dice» esa página.
  Se corrige copiando las `pp.` de la lista, o ninguna. Sin rango —ni numeración impresa
  derivable—, el candidato sale **no evaluable**. Techo: la referencia sin título entre «…» no se ve.
- **Condición sin clasificar** (#221, `cond_sin_clasificar`, backlog): una fila del bloque de
  verificación con `Condición` poblada que no empieza por `acota:` ni por `contextualiza:`
  (`lib_blocks.condition_kind`). El fan-out la puebla en casi todos los pares, así que sin el
  vocabulario «resolvé cada condición» es la nota entera; `acota` obliga a editar (fila de
  `## Régimen de validez`), `contextualiza` va al reporte. Se cierra clasificándola en la celda.
- **Localizador que contradice al archivo vigilado** (#122, `verif_localizador`, backlog): la
  evidencia cita una **página** y la fila vigila el `.txt` (`txt:<sha10>`), o cita una **línea** y
  la fila vigila el PDF. Si la cita salió de ese archivo, re-anclar al prefijo correcto; si la
  fuente es larga (`unidad_cita: pagina`) y se leyó del `.txt`, van los **dos** localizadores
  (#200). Distinta de *evidencia sin localizador* (#226), que es *no evaluable*, no contradicción.
- **`methods` sin página destino, resuelto también por `aliases`** (#245): el nombre canónico de
  un método es el **stem** de su nota y `aliases` es la tabla de sinónimos que el schema ya pide —
  y nadie la leía, así que `bisector span` y `bis` contaban como dos deudas donde hay una. Medido
  en una bóveda real: cierra 7 de 121. Chico, y del tipo correcto: lo que vacía ese backlog es que
  el **extractor vea la lista** antes de inventar una grafía, que es la otra mitad del arreglo (el
  prompt ahora la pega, con tope declarado y sin cerrar el vocabulario).
- ⚠ **NO es categoría del lint — markup crudo de catálogo en `## Abstract`** (#271): ADS
  devuelve `<SUB>`, `<ASTROBJ>`, `<A href>`, `<P />` y eso **es HTML válido** para cualquier
  renderer — medido, 249 ocurrencias en 42 notas; `<ASTROBJ>HD 40307</ASTROBJ>` deja el nombre
  del objeto **invisible**. La limpieza corre en los tres backends al ingestar
  (`lib_config.clean_catalog_markup`) y lo ya publicado se cierra con `python
  scripts/make_notes.py --clean-catalog-markup`; **ningún detector de `lint.py` lo levanta**
  (AUD-380: este bullet lo prometía). ⚠ Ese backfill cambia bytes que leen el detector de
  duplicados (#216) y el diff de lente offline (D-49): re-medirlos después.
- **Indicador de actividad esperado sin nota de concepto** (#250, backlog): era el **único**
  campo-lista de `stars/` sin destino chequeado ni link —`thesis_links` bloquea, `methods` es
  backlog, y éste no tenía ninguno de los dos—, así que la ficha nombra cinco indicadores y el
  lector no puede llegar al concepto que explica ninguno. Se compara con `cfg.indicator_key`, que
  saca la **glosa final entre paréntesis**: el campo es prosa para un humano (`BIS (bisector de la
  CCF)`) y comparar crudo haría dangling al 100 % — un backlog que nace todo falso es uno que nadie
  vuelve a mirar. El puente visible es la sección estampada `## Indicadores de actividad esperados`.
- **Dos conceptos declaran el mismo alias** (#245, backlog): el roll-up resuelve al primero en
  orden alfabético y **lo dice**. Cuál concepto denota un nombre es curación: elegir en silencio
  decide por el usuario (regla de método 5).
- **La vista no contesta los ejes de su propia lente** (#254/#270, backlog): el prompt deriva sus
  ejes de `relevance.facets` desde #254 y nada comparaba lo **contestado** contra lo **declarado**
  en `vistas[].lente` — y el silencio de una vista sobre una faceta se lee como «se miró y no hay
  nada». Medido: 257 huecos sobre 79 vistas con lente declarada. Se reporta **nombrando los ejes**;
  no se reporta la vista sin `lente` (no hay contra qué comparar) ni la que no tiene `fecha` (la
  lectura no ocurrió). Del lado del origen, el cosechador estampa el eje contestado en vacío como
  `_(sin datos)_`: sin eso la deuda es permanente, porque «se preguntó y no hay nada» no se
  distingue de «nunca se preguntó».
  ⛔ **La comparación es por el par `(sujeto, énfasis)`** (#395c): una segunda lectura del mismo
  sujeto (#239) contesta sus ejes en su `### Lente — …`, y el chequeo los buscaba en el bloque de la
  primera — medido, **13 vistas** reportadas como «no contesta NINGUNO de sus 7 ejes» con los siete
  ahí mismo. El mensaje nombra la lente, porque con dos lecturas del mismo sujeto «la vista de X» no
  dice cuál hay que completar. ⛔ **Y la lente contra la que se compara la escribe el PROMPT**
  (#395a): el cosechador estampaba los ejes vigentes **al cosechar** —209 slots declarando facetas
  que la instancia agregó al objetivo *después* de esas lecturas—, así que este detector leía esa
  declaración como verdad y pedía re-leer 209 papers para nada. Backfill de lo ya escrito:
  `make_notes.py --restamp-lente`, por verdad de la extracción versionada.
  ⛔ **Un valor multilínea no corta el bloque `**Ejes:**`** (#565): la línea pegada a un bullet es
  su continuación (sangrada, como la estampa `cfg.axis_bullet`, o no, como quedaron las notas
  previas); tras un blanco sigue sólo si lo próximo está sangrado. Esa frontera es **una función**
  (`cfg.axes_block_end`), la misma que usa `--restamp-lente` para insertar: cortando en la
  continuación, el detector daba por no contestados los ejes siguientes y el backfill los
  re-insertaba en medio del bullet.
- **`## Vista` que sigue publicando la PLANTILLA del stub** (#398, backlog): hasta 1.211.0 el stub
  estampaba las **instrucciones al extractor** en el cuerpo de toda nota de paper, como marcador de
  posición para que el chequeo `vistas[]` ↔ cuerpo cerrara. No las lee nadie —el agente que lee el
  paper recibe sus reglas de `extraction_prompt` y el cosechador pisa la sección con el JSON—, y
  mientras la lectura no ocurre la nota le muestra al lector un **pedido como si fuera contenido**,
  bajo un encabezado que ella misma presenta como síntesis de un LLM (#247). Medido: **47 notas**,
  46 de ellas bajo un sujeto ya declarado `no_vista`. Hoy el stub lleva **una línea de estado** —
  `_Reclamado por \`X\`; sin leer desde este sujeto._`, o `_No leído desde \`X\` (fecha): <motivo>._`
  con `no_vista`—. La plantilla vieja la reporta `vista_con_plantilla` (backlog) y se cierra
  re-cosechando la vista, o con el backfill del tag `v1.411.3` (#624), que **no tocaba la
  entrada de `vistas[]`** (el frontmatter tiene que seguir diciendo que el sujeto reclama el paper,
  #256) ni una vista con prosa redactada.
  ⛔ **Y `vistas: []` ya no apaga el chequeo de reclamos** (#398): la rama corría bajo `if vistas:`,
  así que la nota que quedaba con la lista vacía —el estado que deja el operador que saca la entrada
  y la sección— salía del chequeo **entero**, ni deuda ni declarada. Medido: la categoría de
  reclamos declarados cayó de 66 a 30 sin que las 36 restantes aparecieran en ninguna otra. La nota
  de schema **viejo** (sin la clave) sigue exenta: la reporta la categoría bloqueante de arriba.
- **El frontmatter y la exportación oficial dicen cosas distintas del mismo paper** (#397,
  `bibtex_drift`, backlog): `doi`, `year` y `title` del frontmatter se cruzan contra los campos de
  adentro del `bibtex`. Es un gate de deriva de metadatos que antes no se podía hacer — el caso que
  lo motivó es una ficha `2011Naik` que declara `year: 2012` en su propio frontmatter. Backlog
  porque cuál de los dos está mal es **juicio**; lo que no es juicio es que el que viaja al informe
  es el BibTeX. ⛔ **Y ese juicio tiene dónde escribirse (#483):** cuando el equivocado es el
  **catálogo** —medido, 2 de 2: `2008Yang` (Crossref da el año online-first) y `2006Tichavsky`
  (residuo SGML en el título)— se firma con `metadata_revisada` **en la nota de paper**, la misma
  regla de #463 (`cfg.metadata_review`), que `fetch_bibtex.py --paper <bib> --firmar --campo <c>
  --motivo "<por qué>"` imprime lista para pegar (propone, no escribe). La firmada pasa a
  **`bibtex_drift_firmado`** (declarado, no es deuda, AUD-207); cubre un ESTADO: si el `bibtex` se
  re-baja y cambia, la firma vence y el drift vuelve a reportar nombrándola; y la firma que
  ningún drift consulta —rota, o sobre un campo que hoy coincide— también sale acá, nombrada
  (AUD-472). Se compara **normalizado** (`cfg.method_key`, #243): un DOI en mayúsculas no es una
  discrepancia, y un falso positivo acá manda a revisar a mano una cita correcta. ⚠ Un campo que
  una de las dos partes no dice **no se reporta**: eso es un hueco de schema (INV-63), no un
  desacuerdo.
  ⛔ **Y `pages` se cruza contra una SEGUNDA autoridad (#593):** el frontmatter del carril ADS sale
  del mismo registro que el bloque, así que un error del catálogo pasaba limpio (medido en una
  instancia: 8 de 463 con primera página distinta de Crossref, 6 de ellos actas de IEEE).
  `fetch_bibtex` estampa `bibtex_segunda_autoridad: {fuente: crossref, pages, fecha}` en la nota con
  `doi` cuyo bloque no es de Crossref (una vez; `--force` re-pregunta; la caída no estampa, #468), y
  el lint compara la **primera página** (`cfg.first_page`: Crossref puede dar el rango de un volumen
  entero). Cuál rige es juicio —con su evidencia, el PDF si lo hay—: se firma con `metadata_revisada` `campo: pages`
  (`fetch_bibtex.py --paper <bib> --firmar --campo pages --motivo`), y el bloque **no** se
  post-procesa (#471).
  ⛔ **Se pliega el MARKUP de los dos mundos antes de comparar** (#400): el frontmatter trae el HTML
  del catálogo ADS (`H<SUB>2</SUB>O`, `&amp;`) y la exportación el TeX (`H$_2$O`, `\&`) — el mismo
  título en dos marcados. Medido sobre los 7 primeros hallazgos de la categoría: **3** eran esto, o
  sea que todo título con un subíndice o un `&` era un hallazgo permanente (`cfg.catalog_compare_key`).
  ⛔ **Y cuando el título del frontmatter es PREFIJO ESTRICTO del oficial se dice que está TRUNCADO**
  y se manda a re-estamparlo: otros 3 de los 7 lo estaban, cortados en 84, 80 y 71 caracteres —no es
  un `[:N]`—, y ahí «uno de los dos está mal» no ayuda a decidir cuál. El acierto real de la
  categoría fue el caso sin prefijo: una nota con el título y el autor de **otro paper**, declarados
  de memoria (#392), que ninguna otra red vio.
- **`no_vista` se consulta en las cuatro redes** (#268): la escotilla que #256 hizo alcanzable
  decidía sobre **una** categoría, y las otras tres contaban la misma nota como deuda — medido, una
  nota con `no_vista` declarado y motivo seguía recibiendo *«conseguir el PDF»* sobre una tabla
  VizieR, que no es un paper y para la que ninguno de los cuatro valores de `pending` sirve. Hoy el
  sujeto declarado no entra al detector de *sin fuente en disco*, no cuenta en el recorte de lectura
  (`extraccion: todos los core` dejaba de cerrar por su culpa) y el roll-up lo publica con estado
  propio, `sin vista (declarado)`, en vez de `sin extraer`. ⚠ La forma **inválida** del campo sigue
  siendo bloqueante: el parseo temprano guarda el error y lo re-levanta donde se reporta.
  ⛔ **Y en el roll-up la declaración va ANTES de `methods` (#472):** ese campo lo puebla la lectura
  bajo **cualquier** sujeto, así que consultarla sólo con `methods` vacío publicaba *«extraído, no
  sintetizado»* sobre el paper leído para el hub y declarado `no_vista` para el radio — dos deudas
  que el usuario ya cerró con motivo, y esta categoría diciendo lo contrario sobre el mismo par
  (medido: 2 de 40 en `ica-ruido`). La declaración es por par y no depende de quién más leyó la nota.
  ⛔ **Pero la CITA va antes que cualquier escotilla (#574):** si la nota del sujeto cita el paper en
  prosa, el estado es `sintetizado` —con la vista fechada de ese sujeto— o **`sintetizado sin vista
  del sujeto`** —sin ella: la ficha lo usa y nadie lo leyó con su lente, así que esos bloques no
  tienen testigo en la cadena—. Los dos cuentan en el encabezado. «Extraído» es
  `cfg.note_has_reading` (una vista fechada alcanza aunque `methods` esté vacío), en el roll-up y
  en *sin extraer* de este catálogo.
- **La prosa afirma sobre la autoridad algo que su ground-truth desmiente** (#278, backlog): el
  espejo #70 vigila el **frontmatter** campo por campo y nunca el cuerpo. Medido: una ficha publica
  *«NEA publica las dos como `confirmed`»* sobre un planeta que NEA no lista — falso contra cuatro
  lugares del mismo archivo, con el lint en verde. Ninguna otra capa lo ve: `verify-citations` exime
  por contrato los valores de ground-truth y `find-contradictions` compara claim↔claim **entre
  fuentes**. Heurística deliberadamente angosta (la oración tiene que nombrar la autoridad, un verbo
  de listar y la letra **introducida** como planeta/señal), y se reporta **la frase** (#236). Punto
  ciego declarado: la letra escrita sin introductor y la oración de polaridad mixta.
- **Valor de segunda mano levantado sin la marca** (#103/#279, backlog): la extracción marca el
  valor que la fuente atribuye a **otro** trabajo —es el mecanismo de error nº 1 medido— y la
  síntesis lo tira. Medido: 4 casos en una ficha real, uno usado como **falsa corroboración
  independiente** («otras dos fuentes dan 7,15» era una sola medición ajena contada dos veces). Se
  mira por bloque citante (las secciones estampadas quedan fuera) y el hallazgo se apaga cuando el
  bloque ya nombra la segunda mano — sin esa escotilla la deuda sería inextinguible.
  ⛔ **Se cruza el VALOR, no el paper (#350).** El aviso preguntaba *«¿este paper tiene ALGUNA
  segunda mano?»*, que sobre un survey o un handbook —llenos de atribuciones a terceros por
  construcción— se contesta que sí siempre: medido, **398 de 462 pares, el 86 %**, la forma de #198
  con 6 de cada 7 avisos no accionables. Hoy se pide que el bloque y el valor marcado compartan un
  **literal** —una cantidad afirmada o un fragmento entrecomillado—, y el hallazgo lo **nombra**
  (`la línea toma 34.6 …`), que es lo que lo vuelve triage en vez de relectura.
  ⚠ Tres recortes, todos medidos: no cuentan los números que no son valores (la referencia `[27]`,
  el tag `(6.18)`, el localizador `Sect. 2.3`, el año, la designación de catálogo `Gl 725`); una
  sola cifra de menos de tres dígitos significativos tampoco (colisiona: *«4,5 años»* de baseline
  contra *«4,5 Gyr»* de edad), salvo que la fila comparta **dos**; y el bloque que ya nombra al
  tercero —en prosa, o citando **su** paper— no dispara. ⛔ El decimal castellano se lee **dentro de
  la matemática** (`$P = 4{,}3115$`): sin deshacer las llaves no cruza ni un valor de una ficha
  real. Población: el **par** (bloque citante, bibcode), no la nota — con 8 de denominador, 398
  hallazgos no se pueden leer (INV-40 cumplido en la letra y no en el espíritu).
  ⛔ **Y la categoría tiene SALIDA (#433).** *Recall-only* sin salida es ruido que se deja de
  mirar: medido cerrando la categoría entera con un agente por nota, **48 de 66 hallazgos seguían
  listados** después de revisarlos uno por uno —40 coincidencias numéricas, donde el bloque no toma
  ese valor de nadie y **no hay nada que escribir** que las saque, y 8 atribuciones cuyo dueño no es
  «apellido + año»—. Dos mitades: el crédito se lee con `attribution_terms` (el apellido, el
  `[[bibcode]]` linkeado, el nombre propio y la sigla — alcanza a *«compilación PASTEL»*, a un
  documento de la ESO y a personas citadas sin año), y lo que el detector no puede decidir se
  **firma** en el frontmatter de la nota. ⚠ Lo que el crédito NO hace es acreditar por una forma
  genérica («promedio de literatura»): la celda que no nombra a nadie no tiene término distintivo
  que buscar, así que acreditaría al bloque por la PALABRA — esa clase la cierra la escotilla.
- **Cruce de segunda mano REVISADO y rechazado con motivo** (#433, backlog): la escotilla del NO de
  la categoría de arriba — `segunda_mano_revisada: [{ref, que, motivo}]` en el frontmatter de la
  nota, forma dura como `extra_core` (D-58) e identidad **`(ref, que)`**, no el ancla (que se
  vencería en el próximo reflow por una revisión que sigue valiendo). Va en su **propia** categoría
  (AUD-207: lo declarado-y-resuelto no se mezcla con la deuda real), con el motivo a la vista.
  Misma doctrina que `aliases_descartados` (#252) y que *«reclamo sin vista DECLARADO»* (#268).
- **`segunda_mano_revisada` que no corresponde a ningún hallazgo** (#433/#256, backlog): la
  declaración que no exime nada. Un `que` mal copiado deja la escotilla en **no-op silencioso** —el
  modo de falla de #256, un campo parseado y consumido por nadie—, así que se reporta: o el cruce ya
  no dispara (sacá la entrada) o el `ref`/`que` no es el que el lint nombra. El `qué` se compara
  **normalizado**, y por prefijo **sólo si termina en el `…`** del corte (#481, #608): la forma
  canónica de firmar es pegar lo que el reporte dice y el reporte lo trunca; un prefijo pelado
  («P») callaba toda fila del `ref` (`cfg.signed_text_matches`). El corte viejo, `_q[:80]` sin `…`
  (exactamente 80 caracteres, `cfg.LEGACY_CUT`), sigue valiendo como prefijo.
  ⚠ Su hermana **`segunda_mano_verificada: [{ref, que, valor, localizador, motivo}]`** (#591, nota
  de A) firma el valor **confirmado** en el PDF de B; no es categoría del lint sino firma de
  `proposals.py` (#590), y el lint sólo le exige la forma dura: sin `localizador` es `fm_broken`.
- **Hit de fuga/bloque/costura REVISADO y firmado con motivo** (#502, backlog): la escotilla de las
  WARN que decide una persona leyendo (`cfg.WARN_REVISABLE`: fuga de implementación, bloque con más
  de un hecho, costura de unidad, agregación sin `inferencia` #556, autor ajeno #594) — `warn_revisada: [{categoria, ancla, motivo}]` en el frontmatter de la nota.
  El lint imprime el `ancla` al final de cada hit; firmar es pegarla. ⛔ El ancla hashea el BLOQUE
  **de `split_blocks`** (#528: párrafo, ítem de lista, blockquote o fila — el mismo que producen
  los pares; con el párrafo, una firma sobre un ítem eximía a la lista entera): si la prosa cambia,
  la firma deja de cubrir y el hit vuelve — lo juzgado ES la prosa. Las firmas pre-v1.339.0 se
  re-firman, o con el migrador del tag `v1.411.3` (#624). Forma dura (D-58): sin `motivo` o con una categoría fuera de `WARN_REVISABLE`,
  no exime nada. Las WARN de higiene no se firman: se cierran arreglando.
- **`warn_revisada` que no corresponde a ningún hit** (#502/#256, backlog): el bloque cambió
  (re-revisalo y firmá el ancla nueva) o el hit ya no dispara (sacá la entrada). Una de
  `autor_ajeno` en una nota que no es ficha/concepto/query (donde no corre) es huérfana (#608).
- **Cita CONFIRMADA en la página del PDF y firmada** (#516, backlog): la escotilla de #220
  (`cita_no_verbatim`) y #333 (`cita_txt_discrepa`), cuyo propio mensaje manda al PDF —
  `cita_revisada: [{ref, cita, pdf_sha, pagina, motivo, fecha}]` en el frontmatter de la nota. El
  lint y `contrast --validar` imprimen la entrada lista para pegar al lado del hallazgo
  (sólo con UNA fuente candidata con PDF en disco: la atribución ambigua se arregla, no se firma). ⛔
  Cubre un ESTADO: la `cita` (normalizada, por prefijo) y el sha del PDF de `ref` al firmar; editar
  la cita o reemplazar el PDF (#436) la devuelve. Calla en los DOS portadores de `quote_verdict`
  (`lib_quotes.reviewed_quote`, #324). Forma dura (D-58): sin `pagina`/`motivo`, o con el `<…>` de
  la plantilla, no exime. ⚠ No es para la cita mal atribuida: ésa se arregla (#515).
- **`cita_revisada` que no cubre ningún hallazgo** (#516/#256, backlog): el PDF cambió (re-leé la
  página y re-firmá), la cita cambió, o ya no dispara (sacá la entrada); la firma mal formada se
  nombra acá.
- **Cita textual de `log.md` que su fuente no dice** (#238, `cita_log`): la bitácora es
  append-only, así que una cita fabricada ahí es **permanente** — medido, una entrada publicaba
  como cita textual **con página** una frase que invierte el sentido de lo que dice el paper.
  ⛔ **La salida es sacar la cita del `log`, no marcarla** (#391): una cita es una afirmación
  chequeable por máquina y el `log` es el único lugar de `vault/wiki/` que ninguna capa de
  verificación audita (`verify-citations` va nota por nota y no lo lee). Va **a su nota**, donde el
  fan-out y las anclas la cubren; si la entrada necesita mostrarla para explicarla, va dentro de un
  **blockquote**, que es **mención y no afirmación** (#387). Esa exención es la única que queda y es
  **estructural** —sale de `Block.kind`, no de olfatear un string—; la decide
  `lib_quotes.log_quote_exempt`, compartida con `contrast --validar` (#386, INV-141).
  ⚠ Hasta 1.215.0 la salida era la marca `⚠ corregido …`, retirada por dos motivos: era una
  convención en **texto libre que decidía un chequeo** (cada consumidor nuevo tenía que aprenderla)
  y escribirla en la entrada vieja **es editarla**, o sea que rompía el append-only que protegía.
- **Operación sin entrada en `log.md`** (#118/INV-131, `log_sin_entrada`, backlog): el registro
  del sujeto tiene pasos de `cadena` con fecha y `log.md` no tiene un encabezado `## <fecha> — …`
  de esa fecha que **nombre** al sujeto (slug, nombre canónico, `concept` o alias, por palabra —
  AUD-216: `ica` está dentro de «verificación»). Se cierra appendeando lo que se hizo.
- **Ground-truth sin su ficha de estrella** (#498, `gt_sin_ficha`, backlog): el **espejo inverso**
  del barrido de #70, que va ficha→GT. Un `raw/ground_truth/<slug>.json` colgado —la estrella se
  borró, o el ingest quedó a medias— **no lo mira nadie**: es un snapshot de NEA que nadie publica
  y que ninguna nota cita. La salida es recrear la ficha (`make_notes.py <slug>`) o borrar el GT.
  Población: `raw/ground_truth/`. ⚠ Vivía como un `xfail(strict=True)` del **tier 2** sobre el
  hueco de la bóveda semilla, o sea un hecho de UNA bóveda en el gate que corre contra OTRA: en una
  instancia sana el test pasaba y el tier se ponía rojo **por haberse arreglado** (XPASS strict).
  Acá viaja y se mide donde esté.

- **Ground-truth que cambió bajo la prosa** (AUD-42, `gt_cambiado` / `gt_cambiado_marcado`,
  backlog las dos): `sweep_external` deja `_cambios` en `raw/ground_truth/<slug>.json` al aplicar
  un diff de NEA, y el ancla de fuente (D-20) **no** hashea ese JSON, así que la frase que citaba el
  valor viejo queda verde. No bloquea —la frase puede seguir siendo cierta y borrarla destruiría
  trabajo—: se pide la marca `⚠desactualizado` **pegada al valor**, decidida **por campo** (#131:
  una sola marca en cualquier parte silenciaba todos los cambios de la estrella). Con la marca
  puesta pasa a `gt_cambiado_marcado` (*visible, no destruida*): revisá la prosa, actualizala y
  sacá la marca. Población: `raw/ground_truth/`.
  ⚠ **La población declara a quién NO mira (#442):** `_cambios` la estampa sólo `sweep_external`
  al aplicar un diff de NEA; un snapshot re-bajado a mano (`fetch_ground_truth --force`) o editado
  no la lleva, y desde el artefacto no se distingue «NEA no cambió» de «nadie comparó». La línea
  `> sobre N ground-truth con _cambios — los M sin la marca NO se miran` es la salida (b) del issue:
  no hay backfill posible (lo que había antes en NEA no está en el repo), así que se declara.
- **Contraste cross-paper (3b) sin rastro** (#101, `contrast_missing`, backlog): la ficha o el
  concepto tiene `## Inventario por eje` con la **fila vacía de la plantilla** y ≥2 papers
  extraídos citados. Ausencia de la sección = declarado; presente-y-vacío = el paso se salteó —
  y su producto no se nota si falta. Se cierra corriendo `contrast.py <slug>` y escribiendo el
  inventario (o sacando la plantilla si el contraste es imposible con un solo paper).
- **Notación sin renderizar en el inventario** (#525, `notacion_cruda`, backlog): una fila de
  `## Inventario por eje` con matemática fuera de `$…$` —superíndice (`10^-3`), subíndice con
  llaves (`sum_{i}`) o comando LaTeX (`\sigma`)—, sin mirar dentro de «…», código ni
  `[[wikilinks]]`. Obsidian la muestra literal. Viene de `contrast --filas`, que copia la
  extracción tal cual (#322/#330); se cierra re-tipeando **sólo la notación** a `$…$`. Las tablas
  de `## Vista` quedan afuera a propósito: son copia de una extracción inmutable (#311), y desde
  #525 el prompt del extractor pide `$…$`. Medido en Almagesto-Tesis: 5 filas, las 5 verdaderas.
- **Rol de `## Régimen de validez` que el paper no declara** (#575, `rol_regimen`, backlog): la
  celda `Rol` afirma el `role` del paper de la celda `Fuente` (#73), y el cruce contra el
  frontmatter recorre la tabla **entera** (el pre-flight de #490 sólo ve filas agregadas). Mismo
  lector que el pre-flight, `contrast.role_mismatches`: celdas **por encabezado**, nunca el primer
  `[[bibcode]]` de la fila; grafía por `cfg.method_key` (`aplicación` = `aplicacion`, no es
  hallazgo); con varios papers en `Fuente`, hallazgo sólo si **ninguno** declara el rol; sin
  `role` declarado, no evaluable. Se cierra corrigiendo la celda o, si el que está mal es el
  frontmatter, el `role` del paper.
- **`status: sostenida` contra su propia tabla de evidencia** (D-37/#177, `status_vs_evidencia`,
  backlog): una hipótesis `sostenida` con filas `desafía` en la tabla. El `status` se **deriva**
  de la tabla; con evidencia repartida es `disputada`. Es lo único que impide que `status` sea un
  campo que el agente elige.
- **`index.md` desactualizado contra la verdad de disco** (#237, `indice_viejo`, backlog): cada
  tabla estampada del índice se compara **entera** (#563) contra lo que `restamp_index` escribiría
  hoy (`make_notes.index_section`), y el hallazgo **nombra los stems** que faltan, que sobran y
  cuya fila cambió (`P_rot`, `status`, `confidence` derivan del frontmatter) → `python
  scripts/make_notes.py --restamp-index`.
- **Matriz método × estrella desactualizada contra la extracción** (#429, `matriz_vieja`,
  backlog): la sección estampada de `vault/wiki/matrices/method_star.md` se compara contra lo que
  `make_notes.matrix_table` daría hoy —sin la línea `> Alcance`, que lleva la fecha y se mueve
  sola— y el hallazgo **nombra los métodos** que faltan y que sobran →
  `python scripts/make_notes.py --restamp-matrix`. Mismo criterio que las otras tres tablas
  (D-10). ⚠ Una bóveda **sin** el archivo no reporta: la matriz es un archivo de instancia y no
  llevarla es una decisión. ⚠ Lo que la matriz publica es `methods` (la extracción), **no**
  `methods_applied.literature` (la curación de la ficha): no hay clave de join entre los dos y
  cruzarlos publicaría huecos falsos.
- **Entradas de `## Verificación de citas` sin las tres sub-secciones** o con cabecera derivada a
  mano (INV-81): los conteos los genera `lib_blocks.verif_summary`, el mismo código que lee la
  tabla.

## Backlog — notas y schema

- **`methods` sin página destino**: la versión no bloqueante de `thesis_links` (la nota destino la
  crea otra operación, `ingest-theme`). **Un ítem por clave normalizada** (`cfg.method_key`, #628):
  las grafías del mismo método (`PCA`/`pca`) son UNA deuda, listada con todas sus grafías y la
  unión de los papers; con destino, la grafía no tiene consecuencia (el roll-up junta por clave,
  #243). ⛔ Los **sinónimos** (`gls`/`periodograma-gls`) no se juntan solos: eso es juicio.
- **Reclamo sin vista** (#188): un sujeto reclama el paper y nadie lo leyó desde ahí. Un
  `methods` cuenta como reclamo **sólo si ese nombre denota un tema declarado**, y eso se evalúa por
  clave normalizada (#348): con el string crudo, `methods: [PCA]` no era el tema `pca` y la categoría
  quedaba vacía según la grafía que eligió el extractor. Se cierra
  haciendo la vista o declarando `no_vista: [{sujeto, motivo}]`; el **declarado pasa a su propia
  categoría** (*«visible, no es deuda»*). Su hermana, la **vista sin `fecha`** (sembrada por el stub
  y nunca leída), es backlog propio; y la **vista con `fecha` sin comillas** (#481,
  `vista_fecha_no_str`, backlog) también: YAML la lee como fecha y no como str, así que toda
  comparación con la que escribe el cosechador la deja afuera (medido: 1 de 336) —
  `make_notes.py --restamp-lente` la re-serializa. ⛔ La escotilla decide sobre la vista **sin fecha** (#256), que
  es donde vive el reclamo pendiente; `no_vista` **no borra** la entrada de `vistas[]` — declara por
  qué no se leyó. ⛔ **La vista FECHADA y el `no_vista` del mismo sujeto son un error de forma**
  (#581): `load_no_vista` rehúsa y cae en *frontmatter inválido* (bloqueante). El cosechador saca
  el `no_vista` del sujeto al estampar su lectura —y pisa su línea *«No leído desde…»*—, así que
  sólo lo produce una edición a mano.
- **`no_vista` que invoca una lectura que no existe** (#581, `no_vista_lectura_ausente`, backlog,
  heurística): el motivo de `no_vista[X]` nombra la vista de otro sujeto Y que la nota conoce
  (*«su vista bajo `ica` lo cubre»*, tras *vista/leído/lectura bajo|desde|de*) y Y no tiene vista
  **fechada** —stub, declarado `no_vista` él mismo, o ausente—. Se cierra haciendo esa lectura o
  reescribiendo el motivo; un motivo redactado de otra forma no se ve.
- **Vista sin `fuente`, y vista construida SÓLO del abstract** (#207, `vista_sin_fuente` /
  `vista_solo_abstract`, backlog las dos): `fuente: pdf|abstract` dice **de qué** se construyó la
  lectura. Ausente = *no consta* (una vista escrita desde ocho líneas de abstract se lee igual que
  una del paper: el dato no se inventa, se pide al extractor). `fuente: abstract` **no es un
  error** —la vista es legítima y está declarada—: el hallazgo pide **conseguir el PDF** (mismo
  carril que `pending_source`, visto desde la lectura), y ojo, el abstract es donde la fuente
  afirma de más. Se juzga por **sujeto** (#519): una segunda lectura del PDF (`enfasis`) lo
  cierra. Sólo se evalúa en vistas **con fecha**; un `fuente: pdf` sin PDF en disco lo
  rechaza antes el cosechador (#207).
- **Fuente que ES su abstract** (#520, `solo_abstract_ok`, listada aparte: no es deuda): un resumen
  de congreso no tiene paper detrás, así que el `## Abstract` verbatim es **toda** la fuente. Se
  declara `solo_abstract: <motivo>` en la nota (sin motivo no aplica: ni `true` ni el `<motivo>`
  de la plantilla, AUD-541) y entonces: no pide PDF
  (`vista_solo_abstract`), no reporta la fuente perdida (`vista_sin_fuente_en_disco`), y las citas
  a ese paper se evalúan contra su `## Abstract` en vez del `.txt` (`unverifiable`, `cita_opaca`,
  y `contrast --validar` por la misma función, `lib_quotes.abstract_source`).
- **La vista REFUTA un reclamo que sigue en el frontmatter** (#212): se leyó y el resultado dice
  que el reclamo es falso; la salida es el `--drop-core` que el cosechador imprime, no aflojar el
  add-only. **El firmado sale de la deuda (#543):** `--drop-core` deja el reclamo en `stars` a
  propósito (#116), así que el lint cruza la firma en `decisiones` del sujeto —nombre → slug, como
  `proposals` (#435)— y lista el par aparte (`reclamo_refutado_firmado`, *«visible, no es deuda»*).
- **Extraído pero no sintetizado** (#75): paper con `methods` poblado cuyo bibcode no aparece
  citado en ninguna ficha ni concepto — la extracción nunca llegó a la síntesis, y es el único paso
  salteable sin otro rastro (su modo de falla es omisión; `verify-citations` no lo ve: valida cada
  afirmación, no la cobertura del conjunto). Se cierra sintetizando o declarando
  `no_sintetizado: [{sujeto, motivo}]` (#553: por sujeto, como `no_vista`; el escalar viejo es la
  fila `old_no_sintetizado` de `schema_retirado`). Dos recortes de población: la cita debe estar en nota de **entidad**
  (una `queries/` es respuesta puntual) y la nota no-core (`relevance: low`) no entra. **Y por
  par (#559):** el paper que otro sujeto sí cita pero que un sujeto que lo reclama **directamente**
  (`stars`, `thesis_links`) no cita ni declara: el mismo universo que `## Papers` publica como
  «extraído, no sintetizado». La pertenencia a un tema sólo por `methods` queda afuera (es #558).
- **Par (paper, tema) sin decidir** (#558, `SEV_CIERRE`): el paper que llega a un tema sólo por
  `methods`, desde la ingesta de OTRO sujeto, y que nadie decidió. Se cierra con `no_sintetizado`
  para el tema (no aporta) o con `cola_tema: [{tema, fecha, motivo}]` (pendiente); el ítem es el
  paper, así que `lint --cierre <estrella>` frena en los pares que crearon sus papers. `make_notes
  <estrella>` re-estampa el roll-up de los temas que tocan sus papers, y el extractor propone
  `temas: [{tema, aporta, motivo}]`, que el cosechador imprime listo para pegar. Medido en una
  bóveda real: 91 pares. La **cola** se lista aparte, con fecha (`cola_tema`, backlog). La forma
  no-mapa de `cola_tema` y la lista de strings de `no_sintetizado` son `fm_broken` (D-58, #623).
- **`no_sintetizado[X]` y la nota de X cita el paper** (#574, `no_sintetizado_citado`, backlog): la
  escotilla por par afirma que la nota de X no sintetiza ese paper, y la prosa (`cfg.solo_prosa`)
  dice lo contrario. El roll-up publica la cita; cuál de las dos mitades está mal lo decide quien
  lee: sacar la escotilla para ese sujeto, o la cita. `no_vista[X]` con cita **no** es este
  hallazgo (una nota puede citar lo que no leyó con la lente de X): el roll-up lo publica
  `sintetizado sin vista del sujeto`. Medido en una instancia: 9 pares.

- **Paper con vista del sujeto fuera del universo de su registro** (#582, `fuera_del_registro`):
  un paper con vista **fechada** de una estrella o un tema que no está en la unión de
  `busquedas[].bibcodes`, `extra_core`, `sources:` y `decisiones` de ese sujeto (ni por su alias de
  `versions[]`). Entró por retro-link (`stars`/`thesis_links` add-only, retro-tag, o `methods`) y
  no dejó decisión de curación (#111/INV-24). Una fila por sujeto con los bibcodes y el carril
  según la clase de clave (#583): para un bibcode ADS, el snippet de `extra_core` de `triage.py`
  (`cfg.extra_core_snippet`, `via: usuario`; el `motivo` lo escribe el usuario); para una clave
  sintética off-ADS, `triage.py <slug> --accept-key <clave> --reason` (decisión `aceptado`, carril
  `sujeto`, sin re-declarar el item de `sources:` del tema dueño). O `triage.py <slug> --drop-core
  … --reason`. La cabecera `> _Estado — …_` publica el
  mismo conteo («N leídos fuera del registro», `make_notes.outside_registry`) para que «N
  acumulados» no se lea como el corpus de la nota. El registro con una búsqueda que no guardó sus
  `bibcodes` sale **no evaluado** sólo si hay un candidato que esa búsqueda podría cubrir.
- **Vista fechada sin fuente en disco** (#217): la lectura ocurrió y ya no hay contra qué
  re-verificarla (los artefactos los borró `--drop-core`). Ninguna otra red lo ve: el ancla de
  fuente no se entera de un archivo que **desapareció**.
- **Corrección publicada** (`corrections`, #52 — erratum/corrigendum/EoC): el paper sigue citable;
  lo que hay que revisar son los valores extraídos (un corrigendum corrige justo ese número).
- **Salvedad en prosa que un script podría decidir, y salvedad sin la marca de #213** (#234):
  se reescribe estructurada (`SALVEDAD_TIPOS`). Mira **sólo** el bloque de las NO verificadas
  (#253): un detector no audita lo que la máquina escribe; el `**Salvedades:**` pelado (schema
  pre-#213) sí se mira.
- **Nota sin los campos del schema de su tipo** (INV-63, `lib_config.SCHEMA_NOTA` — la lista que
  escriben los writers de `make_notes`, no una copia de la prosa): se exige la **clave**, no el
  valor (`null` es el caso normal del espejo #70).
- **Duplicado sin `doi` ni `arxiv_id`** (#216): comparación por el arranque del `## Abstract`
  verbatim; **reporta, no fusiona** (la distinción «mismo trabajo en dos congresos» vs «dos etapas
  del mismo programa» es real). Salida: `--rename-paper` + `versions[]`, o `--drop-core` con motivo.
- **PDF con la carátula de un repositorio como página 1** (#531, `pdf_con_caratula`, backlog): la
  primera página del `.txt` trae la carátula de HAL («HAL Id», «To cite this version»), así que cada
  «p. N» leído de ese PDF está corrido en 1. Es la red de lo que entró antes de que `replace_pdf`
  la rehusara al instalar. Salida: quitar la página 1, `replace_pdf.py` y `repaginate.py` (#494).
- **PDF en disco con `pdf_source: null`** (#415/#479, `pdf_sin_procedencia`, backlog): el campo
  decide lecturas y para el PDF que trajo el usuario no se re-deriva (medido: 59 de 254 notas, 37
  por `sources[]` y 22 por `extra_core`). El hallazgo nombra el **carril** de config donde
  declararlo (`sources[]` de un tema o `extra_core` de un tema/estrella, ambos con la clave
  `pdf_source: eprint|ads|publisher|web`, mirando la portada — #392) y el comando que lo propaga
  (`extract_fulltext.py <slug>`); sin carril lo dice: sólo queda la marca de arXiv, `pdf_reemplazo`
  o el registro del fetcher en `build/`.
- **`fulltext: null` + `fulltext_source: <valor>`** (#230): afirma cómo se extrajo un texto que no
  existe. El par `pdf: null` + `pdf_source: <valor>` **no** es hallazgo (la procedencia de la
  lectura que ocurrió sobrevive al archivo). ⚠ No tiene clave propia: se publica dentro de
  **`incomplete`** (*Campos incompletos*, abajo).
- **Cabecera no estampable** (#69: sin la línea `> _Generado con Almagesto v…_`, ancla de todos los
  estampadores): las cirugías de cabecera devuelven `False` en silencio sobre ella. Se arregla con
  `python scripts/make_notes.py --restamp-headers` (lee la versión del `generator`, no la inventa).
  Población: fichas, conceptos **y notas de paper** —las mismas que barre `--restamp-headers`—
  (`lint.carries_header`, #631).
- **Wikilink en el blockquote de ALCANCE** (#368): el alcance de `## Huecos` o de una hipótesis
  (D-34) es contabilidad del corpus —qué temas, cuántos papers, a qué fecha— y un `[[bibcode]]` ahí
  entra al fan-out como par que **ningún PDF puede respaldar**: medido, 3 links → 2 `no-soportada`
  bloqueantes y dos lecturas de PDF completas para descubrir que la pregunta no tenía sentido. La
  regla es *no pongas un link ahí*, no *no mires ahí*: se reemplaza por el nombre del paper.
- **Cabecera DESPLAZADA o AUSENTE** (#380, dentro de *PDF ↔ disco / cuerpo*): son **tres** estados y
  el detector modelaba dos. *Desplazada* = la línea existe fuera del contrato (típicamente adentro
  de `## Abstract`, por el orden invertido de #378) → **mover** a mano. *Ausente* = ya se perdió (la borró el cosechador, #379) → **reconstruir**, del
  historial de git; `--restamp-pdf-links` **no** puede, porque necesita la cabecera que falta.
  ⚠ El reporte ya **no** está condicionado a que falte el link `[📄 PDF]`: `has_link` mira el texto
  entero, así que una cabecera desplazada lo lleva igual y la conjunción apagaba el detector —
  medido, 7 reportadas de 10, y las 3 mudas eran los tres libros del corpus.
- **Roll-up estampado desactualizado** (D-10): se reporta **nombrando los stems** y el comando lo
  arma `cfg.make_notes_cmd` (INV-141), así que sale con `--theme` cuando corresponde.
  ⛔ **Se compara la sección ENTERA contra su re-render, con la misma función que el estampador
  (#563, `lint.stamped_section_diff`)**: comparar sólo los links dejaba mudo al paper que cambió de
  `Estado` sin entrar ni salir del universo, y al encabezado «N · M sintetizados» que mentía. El
  hallazgo nombra faltan / sobran / filas cambiadas y el encabezado viejo → nuevo. En la ficha
  cubre además `## Planetas`, `## Indicadores de actividad esperados`, `## Métodos aplicados a esta
  estrella` y `## Datos públicos` (`make_notes.star_rollup_sections`); ausentes no son deuda (el
  estampador no las inventa).
  ⛔ **Cubre los DOS tipos de sujeto desde #338**: #300 llevó las dos garantías de D-10 al
  estampador de un concepto y el detector se había quedado en `stars/` —medido, 2 de 3 sujetos de
  una bóveda real son temas, y un paper que reclama una estrella y un tema con las dos tablas
  vacías se reportaba 1 de 2—. Un tema estampa su roll-up bajo **uno** de los dos encabezados
  (`## Papers` estilo ficha → `papers_universe`, o `## Papers que tocan este tema (auto)` →
  `concept_rollup_rows`, D-24) y **cada uno se compara contra SU universo**: exigir el ausente
  inventaría un hueco en la nota que eligió el otro. La nota que no trae **ninguno** de los dos es
  su propio hallazgo — no puede recibir la cirugía nunca, y eso sólo lo decía un `print` de
  `make_notes` al pasar. ⚠ El corte es `cfg.section_span`: `## Papers` es **prefijo** de
  `## Papers que tocan este tema (auto)` (la trampa de #176).
- **Hub que menciona un radio existente sin `[[wikilink]]`**: sin el link el radio no está en el
  grafo y el hub se lee como si el sub-aspecto no existiera.
- **Concepto/hipótesis sin ninguna cita** (cobertura): afirma sin fuente → no chequeable.
- **Alcance de hipótesis sin declarar o vencido** (D-34): sin el blockquote `> Alcance …` un
  veredicto negativo se lee como universal; los slugs son directorios de `raw/fulltext/`, así que el
  universo se re-cuenta y el lint marca la hipótesis que quedó corta.
- **Hueco sin ALCANCE declarado** (#342): un hueco es una afirmación **negativa** —*«nadie da un
  criterio para elegir $n$»*, *«ICASSO no aparece en ninguna fuente»*— y **por construcción no tiene
  `[[bibcode]]` que la respalde**, así que no la mira ninguna otra capa: `verify-citations` va
  claim↔su propia fuente y `find-contradictions` claim↔claim, y las dos parten de una cita. Medido
  el 2026-08-31: **2 huecos falsos en `ica` y 4 en `ica-ruido`**, los seis afirmando que la bóveda
  no puede responder algo que **sí** responde, y los seis cazados **de casualidad** (verificadores
  que contradijeron la afirmación desde su propia fuente sin habérselo propuesto). El origen no fue
  descuido: los seis salieron de **agregar los campos `hueco` de las extracciones**, que son **por
  lente** —lo que *esa* fuente no da— y agregarlos los convierte en una afirmación universal.
  ⛔ La red es la misma forma que D-34: el `## Huecos` con bullets declara
  `> Alcance <fecha> · temas: [...] / estrellas: [...] · N papers` **dentro de la sección**, y el
  lint lo cruza contra el disco (sin declarar · sin slugs · sin `· N papers` · slug fantasma ·
  `slug(N)` imposible · quedó corto). ⛔ **Un slug puede entrar en parte (#579): `slug(N)`** =
  «N papers de este slug, no todos sus `.txt`» —el concepto que cita papers con el texto bajo otros
  slugs—. Ese item aporta su N al re-conteo (no puede hacer «quedar corto» al alcance) y es
  `slug(N)` **imposible** si el directorio tiene menos de N `.txt`; los slugs sin `(N)` se siguen
  re-contando enteros. El bloque se lee **sin el `>` de cada renglón** (regla de método 4): una
  lista partida en dos renglones ya no produce el slug fantasma `> kapteyn`. El blockquote de **nivel de nota** de una hipótesis no cuenta: declara el alcance
  del *veredicto*, que es otra afirmación. La escalera es una sola implementación
  (`lint.scope_state`) para los dos consumidores. Población: las notas de `stars/` y `concepts/`
  con `## Huecos` **escrito** — la sección con la glosa del stub y sin un solo bullet no afirma
  nada y no entra. ⛔ **Lo que esto NO hace** es verificar la negativa: preguntarle a cada fuente
  del alcance *«¿tu paper dice algo de X?»* es un fan-out por hueco, y queda aparte. Ésta es la red
  barata: declarar el alcance y chequearlo contra el disco.
- **Marcador sin cerrar** (`` ` ``/`$`) y **párrafo duplicado** en la misma nota (#227): se cuentan
  por **párrafo**, no por línea (las notas van hard-wrapped y contar por línea grita en falso). ⚠ Un
  marcador **escapado** (`\$`, ``\` ``) no abre ni cierra (#309): ése es el arreglo correcto de un
  literal —Obsidian lo renderiza— y contarlo dejaba al operador eligiendo entre un bug de
  renderizado, un backlog permanente o borrar el carácter de una transcripción verbatim, que el
  framework justamente pide. El hallazgo nombra **las dos líneas**: la del párrafo abierto y la del
  impar. ⛔ El duplicado se cuenta **dentro de su vista** (#349): con varias vistas (#239) cada una
  estampa su propia línea estructural —el eje que la lente preguntó y la fuente calló, la salvedad
  chequeada— y son idénticas **por construcción** (medido: 7 hallazgos, los 7 falsos). Cada
  `## Vista — <sujeto>` y cada `### Lente — <énfasis>` es un ámbito; el resto de la nota sigue
  siendo uno solo, que es lo que mantiene vivo el caso de #227. Se cortó por ámbito y **no** eximiendo
  prefijos: esa lista habría que mantenerla, y el corpus medido ya traía una tercera forma
  estampada (`- PREPRINT: …`) que no estaba en ella.
- **`## ` pegado a una fila de tabla, sin línea en blanco** (#260): GFM corta bien, pero
  Python-Markdown absorbe el encabezado como fila de la tabla de arriba y el `##` desaparece del
  outline. Backlog y no bloqueante a propósito: el daño depende del renderer. Sólo cuenta una
  **fila de tabla** como línea previa.
- **Faceta con token alfabético corto sin `\b`** (#236): matchea **dentro** de otra palabra
  (`expres` → *expressed*) y el falso positivo de una faceta no deja rastro — el paper entra, se
  baja y se sintetiza. El hallazgo nombra la palabra que lo disparó cuando hay corpus en `build/`.
- **`alcance`/`unidad_cita` de la nota ≠ el declarado en `sources[]`** (#312): los dos campos viajan
  de `themes.yaml` al stub **al crearlo** y ahí se congelan, así que ampliar el alcance de un libro
  deja la nota afirmando que ese material *no entra* mientras lo publica en su vista (medido: 2
  libros, 37 valores nuevos). El chequeo de completitud compara contra el de la **nota**, así que un
  alcance viejo no lo deja sin información: lo deja con información **falsa**. Se cierra con
  `python scripts/make_notes.py --restamp-alcance` (acá la autoridad es la **config**, al revés que
  `pdf:`/`fulltext:`, donde es el disco).
- **`STATUS.md` apilado como bitácora** (#302): el estado tiene **una** lista de próximos pasos y
  no se appendea — lo histórico y el handoff por corte de contexto van a `wiki/log.md`, que es
  append-only por contrato. Tres señales, las tres offline: más de una sección de *próximos pasos*
  (la que produce el daño: medido, cuatro listas y una contradiciendo un estado posterior del mismo
  archivo, en el primer archivo que un agente lee al iniciar sesión), más de
  `lint.STATUS_MAX_FECHADOS` encabezados fechados apilados, y el techo de tamaño
  `lint.STATUS_MAX_LINEAS`. Los números viven en `lint.py` y no en `tools/doc-size-ratchet.yaml`
  porque el STATUS es de la **instancia** (`merge=ours`): un ratchet del template no lo describiría.
- **La nota se apoya en el PREPRINT habiendo versión publicada** (#298): dos señales en una
  categoría. (a) `versions_disponible: <bibcode>` — el hallazgo del detector de versiones, que desde
  #298 se **estampa** para sobrevivir a la corrida (antes era una línea en stdout: correr la pasada
  y no actuar en el momento borraba el hallazgo, y la siguiente lo redescubría); se cierra con
  `--rename-paper` o declarándolo en `versions[]`. (b) `pdf_source: eprint` con bibcode **publicado**
  — no hay problema de identidad, así que `discover_versions` no la mira por contrato (D-19 es sobre
  identidad), y es justo donde el framework avisa que una discrepancia numérica es diferencia de
  versión. Medido: 82 de 138 notas. ⚠ Y **no** hay agujero de verificación asociado: la exención
  del chequeo de cita textual salió en 1.111.0 (#275/#363).
  ⚠ **La población declara a quién NO mira (#442):** `versions_disponible` la estampa sólo
  `sweep_external.sweep_versiones`; una nota cuyo bibcode publicado se conoció por otra vía no la
  lleva, y se decide por `pdf_source`. La línea `> sobre N notas — K con la marca; las demás se
  deciden por pdf_source` es lo que distingue «se miró» de «no había marca».
  ⛔ **Y desde #436 la categoría tiene una salida EJECUTABLE.** El `→` mandaba a
  `fetch_pdf.py <slug> --force`, que no aplica al caso normal —la copia del editor está tras paywall
  y la trae el usuario—, así que la categoría más grande de la bóveda (161 de 264 notas de paper) se
  cerraba a mano: `python scripts/replace_pdf.py <bibcode> <ruta.pdf> --source publisher --reason
  "<motivo>"`. Copia a **todos** los slugs, re-extrae **sólo ese** `.txt` (`extract_fulltext
  --bibcode`, porque el `--force` del slug entero vence las anclas de todos los papers del tema),
  escribe `pdf_sha`/`pdf_source` y anula `eprint_version`, marca la extracción (abajo) y **emite el
  alcance de la re-verificación** listo para `verify_fanout --fuentes`. Rehúsa el archivo idéntico y
  el preprint declarado `publisher`. Medido: 11 reemplazos → **76 pares** vencidos en 6 notas.
  ⛔ **Desde #512 la otra salida es DECLARAR que se lee el preprint**: `acepta_preprint: [{bibcode,
  motivo, fecha}]` en la config de cualquier sujeto (`triage.py <slug> --acepta-preprint <bib>
  --reason`); la nota sale de esta categoría y va a **`preprint_aceptado`** (backlog, «declarado, no
  es deuda», AUD-207), con la declaración que la cubre. Vale **por bibcode**, no por par (paper,
  sujeto): el PDF es uno y se reusa entre slugs (D-18). «Versión publicada» lo decide
  `cfg.has_published_version`, la misma función que usan los fetchers: arXiv (`arXiv`, `astro.ph`) y
  tesis (`PhDT`, `MsT`) no la tienen. Un `acepta_preprint` mal formado no tumba el lint: sale como
  **no evaluado**.
- **Extracción con los localizadores del documento ANTERIOR** (#436, backlog): `replace_pdf` marca
  con `_paginacion` la extracción de un PDF reemplazado; un segundo reemplazo antes de re-paginar
  **conserva** el documento leído (`pdf_sha_anterior`, fecha, motivo), avanza `pdf_sha` y nombra el
  intermedio en `intermedios` (AUD-507). ⛔ **La deuda está ABIERTA mientras quede
  una marca de `PAGINATION_OPEN_MARKS` (#494)** —`_paginacion` o `_repaginado_parcial`—: la ronda
  parcial cerró unos localizadores y dejó los otros nombrados en `pendientes`, y la categoría los
  cuenta. `_repaginado` **sale** de la categoría: ahí la relectura los actualizó. ⚠ Es la pregunta
  **contraria** a la que contesta la exención de cita de #437/#495, que mira la familia entera
  porque habla de la **transcripción** —que el repaginado no toca—; leer las dos con el mismo campo
  era el defecto. `raw/extraccion/**` es versionado y **no
  regenerable** (#311), así que no se reescribe: la cita textual sigue valiendo —medido,
  `contrast --validar` dio **0 alteraciones** en las cinco notas tocadas— y **todos los
  localizadores apuntan a un documento que ya no está** (la copia del editor pagina por volumen:
  Cardoso 1998 arranca en la 2009). ⛔ Ninguna otra capa lo ve, y es la razón de que exista:
  `verify-citations` chequea que la fuente lo **diga** y `contrast --validar` que la cadena no esté
  **alterada**, y las dos cosas son ciertas con la página apuntando a la nada.
  ⛔ **Y cruza las dos mitades del mismo evento (#437):** `replace_pdf` marca la extracción **y**
  firma `pdf_reemplazo: [{fecha, source, sha_anterior, sha, paginas, motivo}]` en la nota del paper
  (add-only: la historia). La marca sin la firma es un reemplazo hecho a mano, y la nota —lo que
  viaja— no dice que el PDF cambió ni por qué; el hallazgo lo agrega. El campo existía en el
  docstring de v1.256.0 y **no se escribía** (una sola aparición en el repo: la promesa), y el motivo
  fue justo lo que hizo falta al revertir un reemplazo.
- **La prosa afirma QUÉ DOCUMENTO hay en disco y sus testigos la desmienten** (#449): la salvedad
  *«el PDF en disco es el PREPRINT»* no lleva `[[bibcode]]`, así que `verify-citations` la deja
  afuera por construcción (#213) y `contrast --validar` mira citas, no prosa sobre el disco —
  medido, 43 salvedades en 31 notas sobrevivieron al reemplazo que cambió los tres testigos (la
  marca de arXiv del `.txt`, la firma `pdf_reemplazo`, `pdf_source`). **Backlog**: cuál mitad está
  mal lo decide quien lea —en el caso 44 medido era el **campo**, no la prosa—. El bloque ambiguo
  (nombra las dos versiones, o nombra un `[[bibcode]]` que no es el de la nota: habla del PDF de
  OTRO paper) y la mención negada (*«— NO el preprint»*) no cuentan. ⛔ La población la decide una
  frase que **predica sobre el archivo** (*«el PDF en disco es …»*), nunca `disco` suelto: en una
  bóveda astro ésa es palabra de dominio —disco de debris, disco delgado de la Galaxia— y el primer
  detector dio **5 hallazgos, precisión 0/5** sobre 268 notas. Fuera de la población: el
  frontmatter, las `SECCIONES_ESTAMPADAS` (#214), y la línea leída sola —la unidad es el **bloque**
  (#224), porque la negación puede vivir en la línea vecina. ⛔ **Desde #452 esta categoría es el
  RESIDUO:** la salvedad se emite estructurada (`pdf_leido` + `documento`, con `bibcode` si habla
  del PDF de otra fuente) y la chequea el cosechador contra los mismos tres testigos; lo que queda
  acá es lo que no se pudo estructurar. La propuesta lista para pegar sale de
  `harvest_views.py <slug> --propose-pdf-leido`, que **propone y no escribe** (la extracción es
  versionada y no regenerable, #311).
- **Artefacto reusado entre slugs sin chequear su versión, y pasada de red que nunca corrió**
  (#297): el reuso D-18 (copiar el PDF que ya estaba bajo otro slug) es correcto y se conserva, pero
  importa a un sujeto nuevo un archivo cuya **antigüedad nadie chequeó**; y la salida natural —«si
  hubiera versión nueva la búsqueda habría traído otro bibcode y D-19 los une»— es falsa justo en el
  caso frecuente, porque el DOI del preprint identifica el **depósito** y #216 garantiza que
  preprint y publicado no colisionen. Se detecta por verdad de disco (mismo bibcode con PDF bajo ≥2
  slugs) con `pdf_source: eprint`, sin `versions[]` y **con bibcode de arXiv** (#549: con bibcode
  de revista la pregunta ya está contestada y el caso es de #298, que cruza `acepta_preprint`), y el
  hallazgo trae el comando acotado
  (`sweep_external.py --bibcodes <b>`). En la misma categoría, *«`_red.yaml` no existe»*: una bóveda
  donde `sweep_external` nunca corrió no tiene **ninguna** de las seis caducidades chequeadas.
- **Alternativa de faceta con POBLACIÓN CERO, o duplicada** (#291): la dirección **simétrica** de
  #236 y la más silenciosa — una alternativa muerta no se ve nunca: la faceta compila, el corte da
  un número plausible, el registro guarda la lente como vigente y el término no participa,
  indistinguible de *«ese término no aparece en la literatura»*. Medido: `non-?gaussianity matrix`
  (un `|` perdido) exigía una frase que **0** archivos tienen mientras 29 tenían `non-gaussianity`,
  o sea que el término central del tema nunca clasificó a nadie. Se corre por alternativa contra el
  texto que lee la LENTE (título + abstract + keywords de las notas del sujeto), sobre las facetas
  de `themes.yaml` **y** las de `relevance.facets`. ⚠ La partición es por alternación de **nivel 0**
  (`cfg.facet_alternatives`): partir con `split('|')` corta adentro de los grupos y deduplicar sobre
  eso **rompe la lente** (medido: −1 paper del core). Con 0 notas sale *no evaluable*, nunca «todas
  muertas».
- **Lente desincronizada** (D-49): la `lente` del registro ya no es la vigente de `objective.yaml`.
  El diff corre sólo cuando difieren y es **offline** (título + abstract + `keywords`); nombra los
  stems que entrarían y saldrían. Alcance declarado: evalúa la mitad textual; un cambio que sólo
  mueve `noise_doctypes` se declara *no evaluable*; sin `lente` en el registro: *no evaluado*, nunca
  cero. ⛔ **Sobre un TEMA con `facet:` aplica la regla del tema (#447)** —`facet` propia ∧ (puerta 2
  con el `citation_count` de la nota contra el umbral guardado ∨ lente global), `cfg.theme_core`—
  y exime el `extra_core` por bibcode: con la global pelada la categoría era un falso positivo
  permanente en todo tema de método (medido: «−45 saldrían» sobre el canon de `ica`). El comando
  que manda para el caso no evaluable es `query_ads.py <slug> [--theme] --dry-run` (el slug es
  posicional; el `--slug` que imprimía no existía).

## Backlog — curación, registro y búsqueda

- **Triage pendiente** (#55): candidatos del chaining sin juzgar → `python scripts/triage.py <slug>`
  (pertinente → `extra_core`; ruido → `--drop … --reason`). Sin `build/` local no inventa un cero:
  cae al registro versionado y reporta el snapshot **con su fecha**.
- **Decisión con forma inválida** (entrada de `decisiones` que no es un mapa): `load_decisiones` la
  descarta, y sin el aviso el triage re-propone lo descartado sin el motivo (#51).
- **Alias que SIMBAD conoce y `stars.yaml` no declara** (#82): un alias que falta es un paper que
  nunca aparece, y degrada los tres mecanismos de recall (query directa, `--sweep`, rescate por
  glifo). Se persisten en `_simbad_aliases` del ground-truth; **persistir no es adoptar** (cuáles
  entran es curación y se versiona). El **considerado y rechazado** se declara en
  `aliases_descartados: [{id, motivo}]` (#252, forma dura D-58) y tiene **categoría propia**
  (*«visible, no es deuda»*): era el único carril de curación sin escotilla del NO, y el mensaje del
  hallazgo instruía descartar mientras lo reportaba como deuda para siempre.
- **Barrido full-text sin rastro** (#88): `query_ads.py <slug> --sweep` appendea a `barridos: []`
  **también cuando no encontró nada** (la red se tendió y volvió vacía ≠ no se corrió). El barrido
  **resta las decisiones ya persistidas** (#251), igual que el chaining, y computa
  `n_nuevos`/`n_ya_estaban` contra los barridos previos (D-28); el descarte va por
  `triage.py <slug> --drop … --reason` — el juicio es sobre el par `(paper, sujeto)`, no sobre el
  mecanismo que lo propuso.
- **Corpus truncado** (`truncated` en `build/<slug>/ads.json`): re-ingestar con `--rows` mayor. Lo
  que falta es **el medio**, no la cola: al truncar corre una segunda pasada ordenada por fecha
  (#79, `truncated.recent`). Ídem el **rescate por glifo incompleto** (`truncated_glyph`).
- **Recorte de lectura sin declarar** (core sin extraer y sin `extraccion:` en el registro; el
  sujeto del paper se indexa y se busca por clave normalizada, #348): se
  cierra con `python scripts/triage.py <slug> --extraccion todos|subconjunto`.
  ⛔ **Cubre los DOS tipos de sujeto desde #346**, por el mismo defecto de forma que #338 y con el
  mismo remedio: recorría estrellas y temas y le pedía `slug` al **mapa** de los dos, pero en
  `themes.yaml` el slug es la **clave** del YAML, así que para todo tema salía `None` y el sujeto
  se salteaba en silencio (medido sobre una bóveda real: la categoría pasa de `(0)` a `(1)`, un
  tema con **26** core sin extraer y sin criterio declarado). El barrido es hoy **una sola
  implementación**, `cfg.all_subjects()`, compartida con el detector de roll-up.
- **Síntesis sin declarar** (#523): el roll-up del sujeto (`make_notes.papers_universe`, el mismo
  que estampa `## Papers`) tiene ≥1 paper `sintetizado` y el registro no trae `sintesis:`. Gemela de
  la anterior: la fecha de síntesis es la tercera de la cabecera `_Estado_` (D-12/INV-82), no se
  puede derivar, y sin ella `estado_line` la omite **en silencio** —y `estado_desfasado` compara
  contra esa misma línea, así que no discrepaba nunca—. Medido sobre una bóveda real: 3 de 10
  sujetos (31, 33 y 26 sintetizados). Se cierra con `python scripts/triage.py <slug> --sintesis
  --n-papers <N>`, que desde #550 estampa la línea en la ficha si ya existe (igual que
  `write_verif_sidecar` estampa la fecha de verificación al escribir el bloque).
- **Tema de MÉTODO sin `search_fq`** (#351): un tema que declara `facet:` propia es, por D-26, un
  tema de método; si no declara `search_fq` hereda el del objetivo —`database:astronomy` en una
  bóveda astro—, que acota el universo **server-side, antes de traer nada**, y ninguna `facet:`
  puede recuperar lo que ese `fq` dejó afuera. Medido en `ica`: **cero** papers entran por la
  puerta fundacional con el fq heredado (teniendo `fundacional_min_citas: 2000` declarado) y dos
  sin él, Comon 1994 incluido — el tema se ingestó, se sintetizó y se **cerró** sin su canon.
  Backlog y no bloqueante (heredar puede ser correcto); se cierra declarando `search_fq:` en la
  entrada del tema, **aunque sea `null`**. El aviso simétrico sale en
  `query_ads.py <slug> --theme --probe`, que es donde el corte se decide antes de pagar
  descargas (#208).
- **`sources:` con autor o año que Crossref desmiente** (#353, `fuente_metadata_falsa`,
  **bloqueante** — listada arriba en *Bloqueantes*; el detalle vive acá con su hermana) y **`sources:` sin cruzar o cruzada con duda** (#353, `fuente_metadata_dudosa`,
  backlog): una fuente off-ADS declara su metadata a mano y nada la cruzaba. Medido: una nota
  publicaba **autor y título de otro paper** —clave sintética, `first_author`, `title` y hasta el
  `motivo` derivados del NOMBRE DEL ARCHIVO del PDF—; sólo el `doi` y el PDF eran correctos. El
  cruce lo hace `python scripts/check_sources.py <slug>` (Crossref por `doi`; sin registro,
  **DataCite** por content negotiation —#400: `10.48550/arXiv.*` es su prefijo y Crossref no lo
  registra, así que 5 de 32 DOIs de una bóveda caían en silencio al carril débil del PDF; bloquea
  como Crossref, es una fuente estructurada—; después el `.bib` del usuario en la carpeta del PDF
  declarado (#392, también bloquea); después la primera página del PDF vía `pdftotext -f 1 -l 1`, y
  para una `url:` el arranque del snapshot web —los dos, evidencia débil—), corre al ingestar y deja el
  veredicto en el registro con un snapshot de lo declarado; el lint lo lee **offline**. Severidad
  medida sobre 52 fuentes reales: bloquea sólo **autor por Crossref** y **año por Crossref con
  diferencia ≥ 2** (a ±1 es online-first vs impreso); título distinto, primera página que no
  confirma (14 de 20 sin DOI: capítulos, preprints, `Hyv¨arinen`), no evaluable, nunca cruzada y
  cruce anterior a un cambio de lo declarado son backlog con su motivo. **No reescribe**
  `sources:`: se corrige la entrada (o se migra a `extra_core` si tiene bibcode ADS) y se re-corre.
- **Nota de paper SIN `bibtex` y sin motivo** (#467, `sin_bibtex_mudo`, backlog) y **hueco de
  `bibtex` DECLARADO** (`sin_bibtex`, backlog **declarado**, aparte por AUD-207): las dos
  categorías de #397 miran notas que **ya** tienen `bibtex`, así que la nota sin entrada no
  aparecía en ningún reporte y el lint daba **rc 0** con ella adentro — medido, 17 de 272 notas,
  con `bibtex_accessed` poblado en **0** de las 17. Es el lado ciego de D-43/INV-40: ni siquiera
  había un `(0)` que mirar. `fetch_bibtex.bibtex_for` **calculaba** el motivo —su docstring dice
  para qué: *«la diferencia entre este paper no tiene exportación oficial y nadie preguntó»*— y lo
  tiraba por stdout de una corrida que además escribe, así que verlo costaba re-correr el paso
  caro. Hoy lo persiste `sin_bibtex: <motivo>` + `bibtex_accessed` **del intento** (#34: la fecha
  es la de la consulta que produjo ESE motivo), y `fetch_bibtex` **lo borra** cuando el hueco se
  cierra —un motivo que describe un estado que ya no es publicaría «no tiene exportación oficial»
  arriba de su propia entrada—. Importa más que un backlog cualquiera porque es el campo que
  existe para que **una cita impresa no se redacte de memoria** (#397): con el hueco mudo, quien
  escribe el informe no puede saber si el campo vacío significa «no hay entrada oficial» o «nunca
  se buscó», y el camino de menor resistencia es justo el que #397 prohíbe. ⚠ Y el motivo es
  confiable desde #466: el carril que pregunta si el DOI existe corre en **dos etapas** —el filtro
  server-side por autor y después sin él—, porque Crossref no pliega la diéresis al **buscar** y
  `cfg.method_key` sí al **comparar**, así que `query.author=Hyvarinen` descartaba el registro
  «Hyvärinen» antes de que el chequeo lo viera y el motivo publicado culpaba al **título**, que
  matcheaba exacto (regla de método 4: un mapa que atribuye mal es peor que uno vacío).
  ⛔ **Y el hueco se estampa sólo si se MIDIÓ (#468):** un carril caído y uno que contestó «no hay»
  devolvían el mismo vacío, así que un **429 de Crossref** movía la nota de esta deuda a la
  categoría de al lado —la que titula *«decisión registrada, **no es deuda**»*— sin que nadie
  decidiera nada, con **`rc 0`** y con la cadena firmada (D-57) sobre notas que nadie consultó; y
  para volver a verlo había que re-correr el paso caro, que es lo que #467 existía para evitar. Hoy
  los tres carriles devuelven la señal de red **aparte del veredicto** (`sin_medir`): si alguno se
  cayó, `fetch_bibtex` **no estampa**, sale en **rc 2** y la nota se queda en `sin_bibtex_mudo`,
  que es lo que es. El **4xx sí es una respuesta** y clasifica como hueco medido (mismo corte que
  el 404 de ADS, #399); sólo el timeout y el 5xx dejan al paper sin consultar. Es D-43 un nivel más
  abajo, y sobre el único campo de esta familia que además **se escribe en la nota**.
- **Nota con `bibtex` Y `sin_bibtex`** (#475, `bibtex_hueco_contradictorio`, **bloqueante**): el
  hueco declarado dice que no hay exportación oficial **arriba de la que la misma nota publica**, y
  un consumidor no puede saber cuál rige. Ninguna de las dos categorías vecinas lo veía —«hueco
  declarado» exige `bibtex` vacío y «no pegable» sólo mira el bloque—, así que la nota salía en
  **rc 0** contándose en la categoría equivocada. Lo produce un borrado que **rehusó** con su
  retorno ignorado (el defecto que #475 arregla del lado del escritor) y también una edición a
  mano; la salida es `python scripts/fetch_bibtex.py --paper <stem>`, que re-pregunta y deja UNA de
  las dos.
- **`bibtex` que NO se pega tal cual** (#471/#473, `bibtex_no_pegable`, backlog): la regla es que
  **la exportación se pide en la forma en que se PEGA, y un bloque que no se pega no está
  cerrado**. Esta categoría junta las formas que **re-correr la cadena cierra**, así que la salida
  es `python scripts/fetch_bibtex.py --paper <stem>` (o la cadena entera, idempotente: el bloque
  cuenta como pendiente **sin `--force`**). La nota que además declara `sin_bibtex` no cuenta acá:
  ya bloquea en `bibtex_hueco_contradictorio` (INV-158, AUD-502). Dos hoy:
  - **la revista como macro de AASTeX** (#471): ADS exporta `journal = {\aap}` por defecto
    (`journalformat: 1`) y sin `aas_macros.sty` —que el `.bib` de un informe normal no carga— el
    campo compila **vacío**; la ficha no lleva el nombre en ningún otro lado (`bibstem` es la
    abreviatura). Medido en una instancia: **126 de 219** bloques `ads` (149 al validarlo, la
    bóveda creció), y compilando de verdad, **149 → 0** `Undefined control sequence`. La salida no
    es una tabla macro → nombre en el repo (sería redactar un campo de la cita, lo que #397
    prohíbe): `fetch_bibtex` pide `journalformat: 3`. Sólo cuenta el campo que es **exactamente**
    una macro (`{\aap}` sí, `{A\&A}` no).
  - **el cascarón sin autor ni título** (#473): `@book{2010, ISBN={…}, publisher={Elsevier},
    year={2010}}` — identificadores y ninguna referencia, así que `bibtex` dice `empty author and
    editor` · `empty title` · `to sort, need author, editor, or key` y **la cita se imprime
    VACÍA**. Es peor que el hueco declarado: el hueco lo ve el lint, la cita vacía se cuela al PDF.
    Por eso la cascada lo **descarta** y sigue al carril siguiente; si ninguno trae una referencia,
    `fetch_bibtex` **saca el bloque** —avisando y nombrando la nota— y declara `sin_bibtex` con un
    motivo que dice que alguien **sí contestó**. ⛔ La conjunción es angosta a propósito (faltan
    `author` **y** `editor` **y** `title`): con título y sin autor la referencia sale incompleta,
    no vacía, y borrar ahí sería el barrido que revierte trabajo bueno (#453).
- **`bibtex` no pegable que es LO QUE LA FUENTE DA** (#473, `bibtex_residuo`, backlog **declarado**
  — no es deuda, va aparte por AUD-207): re-bajarlo es un **no-op**, así que **no** cuenta como
  pendiente y se **nombra** para quien pega el `.bib`. Hoy una: **el mes como macro no estándar**
  (`month=July`, `month=Sept`), que ningún `.bst` define —los estándar son `jan`…`dec`—, así que
  `bibtex` avisa `string name "july" is undefined` y **el mes se pierde**. Medido: 5 notas del
  carril Crossref. Se pega agregando `@string{july = "July"}` al `.bib` o cambiando el valor a
  mano; acá **no se redacta un campo de la cita** (#397). ⛔ Y está separada de la categoría de
  arriba porque las dos cierran al revés: llamar pendiente a un residuo fabrica una deuda que
  **ninguna corrida puede cerrar** —la nota se re-baja en cada pasada y vuelve idéntica—, que es el
  ruido permanente que #435 midió (60 de 62) dentro del chequeo que #471 creó para que el backlog
  se cerrara re-corriendo. Qué clase es cuál lo dice la tabla `cfg.BIBTEX_NO_PEGABLE`, no una lista
  enumerada en cada consumidor (#455).
- **Dos notas con la misma clave de cita** (#473, `bibtex_clave_repetida`, backlog): en un `.bib`
  la clave **es** el identificador y dos entradas no pueden compartirla — `bibtex` dice `Repeated
  entry … I'm skipping whatever remains of this entry` y la segunda **desaparece en silencio**.
  Medido en una bóveda real: **257 `\bibitem` impresos sobre 259 entradas**, por dos pares de notas
  de Hyvärinen cuyas exportaciones volvieron con la misma clave. No bloquea y **nada se reescribe**:
  el contrato ya dice que un bloque es pegable «cambiando sólo la clave», así que cuál renombrar lo
  decide quien pega. Lo que faltaba es que la pérdida fuera **visible**. Se nombra a las **dos**
  notas, y la clave sale de la misma función que la usa `fetch_bibtex` para indexar la exportación
  multi-entrada de ADS (`cfg.bibtex_citekey`).
- **`sources:` cuyo desacuerdo con el catálogo está FIRMADO** (#463, `fuente_metadata_firmada`,
  backlog **declarado** — no es deuda, va aparte por AUD-207): la **cuarta salida** del bloqueante
  de arriba, para cuando el equivocado es el **catálogo**. Las tres que prescribía el mensaje
  suponen que el equivocado es el repo, así que ahí pedían publicar una **atribución falsa**:
  medido en `2012Naik`, cuyo registro de Crossref trae `given: Ganesh, family: R.` y perdió
  «Naik» —InTech cargó mal el nombre en el propio catálogo—, con la primera página del PDF (la
  autoridad de #392) diciendo «Ganesh R. Naik». Peor que una operación trabada: el hook
  `pre-commit` corre el lint, así que **todo commit de la bóveda** —de cualquier sujeto— pasaba por
  `--no-verify`, que apaga el chequeo entero y no sólo la categoría sin salida. Se firma con
  `metadata_revisada: [{campo, declarado, catalogo, motivo, fecha}]` en el item de `sources:`, que
  arma `python scripts/check_sources.py <slug> --firmar <key> --campo <c> --motivo "<por qué>"`
  **listo para pegar** (propone y no escribe: `sources:` es config curada, igual que
  `triage --accept-source`; los dos valores salen del cruce REGISTRADO y no de memoria, #392).
  ⛔ La firma cubre un **estado**, no un campo: vale mientras `declarado` y `catalogo` sigan siendo
  los que firmó, así que si el catálogo se corrige —o alguien cambia lo declarado— el hallazgo
  **vuelve** nombrando qué se movió (doctrina del ancla, D-4, y de `if_version`). Y la firma
  **vieja o mal formada no se ignora en silencio**, porque una firma que el lector saltea se lee
  como «esto se revisó» y no cubre nada (#71/#73). ⛔ **Vuelve a la severidad que el hallazgo tiene
  SIN firma (AUD-429):** autor por Crossref o año a ≥2 bloquean; título o año a ±1 son
  `fuente_metadata_dudosa` —escalarlos al bloqueante que afirma «Crossref desmiente autor o año»
  dejaba al que firmó peor que al que no—, igual que el gemelo `bibtex_drift`. ⛔ **Y se lee
  aunque ningún hallazgo la consulte (AUD-472):** la rota, la que no es lista, o la que firma un
  campo que el cruce de hoy no marca (cruce `ok`, o veredicto de otro campo) sale nombrada en
  `fuente_metadata_dudosa` —como las huérfanas de #433—; sin cruce computable (nunca se cruzó, o
  lo declarado cambió) sólo se juzga su forma. Lo mismo en la nota de paper: la firma sin drift que
  cubrir sale en `bibtex_drift` (`cfg.metadata_review_unused`, una implementación para los dos).
  `campo` es vocabulario cerrado (`author|year|title`) y `motivo` obligatorio.
- **Tema de MÉTODO sin `ejes:`** (#360, `tema_ejes_heredados`): el simétrico literal del anterior
  sobre el otro eje de #307. Sin `ejes:` la extracción pregunta los del objetivo —los de una bóveda
  astro— a un tema de otra disciplina; medido: **6 de 8** facetas vacías en 12 extracciones y los
  ejes del tema desparramados en `aporte`, y el tema cerrado con todos los gates en verde sin
  proponerlos nunca. Backlog (heredar puede ser correcto); se cierra declarando `ejes:` en la
  entrada del tema, **aunque sea `ejes: []`** (la decisión de no preguntar ninguno). El aviso
  simétrico sale en el probe del tema. ⚠ Y `vista_ejes_faltantes` (#254/#270) sale **no evaluable**
  para las vistas de un tema que hereda: compararía los ejes contestados contra la lente global,
  que es el conjunto equivocado (D-43: un cero que nadie midió no es verde).
- **Cascada de descubrimiento (paso 0b) sin correr, vacía o coja** (#361, `cascada_sin_correr`):
  el paso 0b —`discover.py --theme <slug>`, los tres backends— es **manual** por diseño (#95/#209)
  y el registro versionado guarda si corrió (`descubrimientos`), pero nadie lo leía. Medido: un
  tema cerrado entero —12 papers, 107 pares verificados, `lint --cierre` en 0— sin haber corrido la
  cascada, y ningún gate lo dijo. Sólo para el tema **off-ADS o mixto** (`source:` declarado y
  distinto de `ads`), que es donde el skill prescribe el paso. **Tres estados** (D-43), porque
  piden acciones distintas: *nunca corrió* (correrla) · *corrió y no trajo nada* (revisar
  `query`/`aliases`/`topic`) · *corrió con backends caídos*, nombrando cuál (volver a correr —
  un 0 por caída no es «no tiene nada del tema»). Las corridas se **unen**: un backend caído en una
  y sano en otra no es deuda, y las filas `NO CORRIÓ: …` son decisiones declaradas, no caídas.
  Desde #361 la cobertura del registro lleva también la fila **`anclaje`**, con los mismos tres
  estados: antes el anclaje moría con traceback y no dejaba rastro. Backlog.
- **Corpus declarado sin el probe del que se recortó** (#524, `corpus_sin_probe`): un tema `source:
  ads` con `query: null` + `extra_core` (#384) que salió de recortar un probe guardaba en el registro
  sólo lo elegido — la query, el `fq`, la lente y el universo core del recorte no estaban en ningún
  archivo versionado (medido: probes de 118 y 177/24/48 core recortados a 13 y 32). Se cierra con
  `query_ads.py <slug> --theme --probe "<q>" --registrar --criterio "<recorte>"`, que appendea a
  `probes:` del registro (query, fq, lente, n, `bibcodes_core`, criterio); el corpus cuyo probe NO se puede registrar
  —no salió de uno, o la query se perdió— se declara con `corpus_sin_probe: <motivo>` en el tema
  (el motivo dice cuál) y va **aparte**
  (`corpus_sin_probe_declarado`, AUD-207). Backlog.
- **Cadena incompleta** (D-57/INV-91, `cadena_incompleta`, backlog): el registro de una
  **estrella** tiene `cadena` y le falta un paso del orden canónico (`cfg.CADENA_ESTRELLA`); el
  hallazgo **nombra el paso** donde se cortó y los que corrieron (*«faltan 4 pasos»* no es
  accionable). Sin `cadena` en absoluto sale *no consta* (AUD-149: no consta ≠ completa). ⚠ Sólo
  para estrellas (AUD-209): el orden de un tema depende de su `source`, así que compararlo contra
  el orden astro inventaría cortes. Se cierra re-corriendo `python scripts/ingest_star.py <slug>`
  (idempotente). Población: estrellas.
- **Capas colgadas de un slug que ya no existe** (INV-19, `artefactos_colgados`, tras un
  `entity.py delete|rename` a medias).

## Backlog — campos incompletos

No bloquean; el conteo vigente es el de los sitios que pueblan `incomplete` en `lint.py`, no una
lista en prosa (#147). Hoy: `P_rot` sin documentar en la prosa (el frontmatter nulo no es hallazgo,
#70); `activity_indicators_expected` vacío; planeta del frontmatter no discutido en la prosa; paper
core sin `methods` (sin extraer); paper extraído sin `role`; `unidad_cita` de documento largo sin
`alcance` (#80); paper relevante sin fuente en disco (#90: es core y no hay qué leer); ficha sin su
`raw/ground_truth/<slug>.json` (el barrido del espejo #70 lo maneja el JSON: sin archivo, nadie
vigila la ficha — es "la garantía no corrió acá", no "hay una violación"); un
`raw/fulltext/<slug>/<clave>.txt` sin su nota en `papers/` (#108: extracción pagada que no alcanza
ningún roll-up — pasa al angostar la `query` de un tema; se cierra re-corriendo
el comando que `cfg.make_notes_cmd` arma para ese slug, o borrando el artefacto colgado — #338: el
remedio traía `--theme` hardcodeado sobre un directorio que puede ser una **estrella**, la imagen
especular de #334); su **gemelo PDF** (#230/#338: mismo defecto y desde #205 la mitad cara de la
cadena, y hasta 1.146.0 emitía prosa en vez de un comando ejecutable); y su hermano simétrico, un
`raw/ground_truth/<slug>.json` sin su `stars/<slug>.md` (renombre a medias o ficha borrada sin
limpiar); `fulltext_source: <valor>` sin `fulltext` (#230: afirma cómo se extrajo un texto que
no está en disco); y la **m·sini implícita que no se pudo calcular** (falta `K`, `P`, `e` o `M*`
en el ground-truth — no es una contradicción, es una garantía que no corrió para ese planeta).
Son **trece** sitios (`grep -c "incomplete.append" scripts/lint.py`).

Revisar además a mano: claims stale y conceptos referidos sin página. Si faltan datos, abrir
queries para imputar (web/ADS).

## Fuera del catálogo — avisos de otros scripts

No son categorías del lint (no están en `lint.py` ni cuentan para el exit); se listan acá porque
cuidan una sección que el lint sí mira (AUD-406: estaba bajo *Bloqueantes* sin categoría detrás).

- **Snapshot del apéndice «Excluidos por el filtro»** — aviso de `make_notes`: lo re-estampa
  desde `build/<slug>/ads.json`, y ese archivo **declara si la corrida fue parcial** (#487). Con
  `--extra-only` lo es —sólo los bibcodes de `extra_core`—, así que el estampador **avisa y no
  toca la sección**: una corrida parcial que deja el apéndice vacío borra el único canal interno
  para cazar un falso negativo de la lente. ⚠ La guarda de #481 no cubre este caso y no es un bug
  suyo: compara el `n_total` del registro contra los registros del archivo, y acá **los dos son el
  mismo número**.
