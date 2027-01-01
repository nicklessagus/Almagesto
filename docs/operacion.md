# Operación de la bóveda — referencia

> La contracara del `README.md` (que es presentación + quickstart): el manual del **día a día** —
> dependencias completas, layout del repo, scripts sueltos, cómo traer mejoras del framework, qué
> viaja entre máquinas y el setup fino de Obsidian. Para el *schema* con el que opera el agente
> (frontmatter, reglas, operaciones LLM) ver `CLAUDE.md`.

## Dependencias

**Python** (pip): `pip install -r requirements.txt` (pyyaml, requests, astroquery).

**Sistema:**
- **`pdftotext`** (paquete *poppler*) — extracción de fulltext al ingestar. Debian/Ubuntu
  `sudo apt install poppler-utils` · macOS `brew install poppler` · Fedora
  `sudo dnf install poppler-utils` · Windows `conda install -c conda-forge poppler`.
- **git-lfs** — PDFs versionados. `sudo apt install git-lfs` · `brew install git-lfs`; luego
  `git lfs install` **una vez por máquina** (sin esto se commitean binarios crudos).
- **Opcional `tesseract-ocr`** (`sudo apt install tesseract-ocr` · `brew install tesseract`) —
  rescate por **OCR** de PDFs escaneados o con fuentes rotas (mojibake): con tesseract instalado,
  `extract_fulltext.py` cae solo a OCR cuando la capa de texto no es legible y el `.txt` queda
  marcado `source: ocr` (**no se cita de acá** (#205): es el índice; la fuente es el PDF).
- **Opcional `curl`** (estándar en Linux/macOS) — `fetch_pdf.py` lo usa de fallback para
  publishers cuyo WAF rechaza a python-requests.
- **Node/npm — sólo para el modo off-ADS por web.** `fetch_web.py` toma el snapshot con
  `npx defuddle` y **aborta** si no encuentra `npx`. No hace falta para el flujo ADS (estrellas y
  temas por query); sí para ingestar una fuente declarada por URL.

**Token ADS** gratis en <https://ui.adsabs.harvard.edu/user/settings/token> (~5000 consultas/día);
va en `vault/config/ads_dev_key` (gitignored) o en la variable `ADS_DEV_KEY`.

Nada de esto hace falta para **consultar** una bóveda ya poblada (el fulltext se commitea) — sólo
para ingestar. En Windows, los comandos de shell corren en Git Bash o WSL.

## Layout del repo

| Ruta | Qué hay |
|---|---|
| `CLAUDE.md` · `.claude/skills/` | Instrucciones y skills del agente. `AGENTS.md` y `.agents/skills` son symlinks a lo mismo, para otros agentes (`docs/agentes.md`, #715). |
| `vault/config/objective.yaml` | **El objetivo de la bóveda** + clasificador de relevancia (papers core). Editar para instanciar. |
| `vault/raw/pdfs/<slug>/` | PDFs (git-lfs). |
| `vault/raw/fulltext/<slug>/*.txt` | Texto completo (pdftotext; si la capa de texto es ilegible, OCR marcado `source: ocr`) — el **índice de búsqueda** del corpus (`grep`), **no** material de lectura ni de cita (#205: la fuente es el PDF). Ojo: el `.txt` puede venir del **preprint de arXiv** y no de la versión publicada; la nota del paper lo registra en `pdf_source` (ver abajo). |
| `vault/raw/ground_truth/<slug>.json` | Hechos auditables (NASA Exoplanet Archive + SIMBAD). |
| `vault/raw/refs/` | Fuentes de diseño del patrón (gist Karpathy, guía de implementación). |
| `vault/wiki/stars/<slug>.md` | Ficha por estrella (entidad). **Frontmatter = fuente de verdad** (`spectral_type`, `P_rot_days`, planetas, indicadores esperados, métodos). Lo que sale de NEA/SIMBAD es **espejo puro**: si el ground-truth no tiene el valor, el campo queda null y el dato de literatura va al cuerpo, citado. |
| `vault/wiki/papers/<bibcode>.md` | Una nota por paper (metadata ADS + abstract + **una VISTA por sujeto**: `vistas[]` en el frontmatter + `## Vista — <sujeto>` en el cuerpo, #188). |
| `vault/wiki/concepts/<área>/` | Notas transversales. Áreas **abiertas** (cualquiera); `concept_areas` (objective.yaml) es referencia para el typo-check, no restricción — `methods`/`hypotheses` reservadas. |
| `vault/wiki/queries/` | Preguntas contestadas contra el corpus. |
| `vault/wiki/matrices/method_star.md` | Matriz método × estrella — **estampada** desde la extracción (`make_notes.py --restamp-matrix`, #429; no se edita a mano). Fila = método por clave normalizada, columna = ficha de `stars/`, celda = los `[[bibcode]]` de los papers de esa estrella que lo declaran en `methods`. El `—` significa «ningún paper de esa estrella **en este corpus** lo declara», y por eso la sección declara su alcance: es una afirmación negativa (D-34). ⚠ **No** espeja `methods_applied.literature` (ese campo lo cura el agente y no tiene clave de join con `methods`). |
| `vault/wiki/index.md` | Catálogo de la wiki (se actualiza en cada operación). |
| `vault/wiki/log.md` | Registro append-only de operaciones. |
| `vault/config/stars.yaml` · `vault/config/themes.yaml` | Estrellas / temas de la bóveda (nombres canónicos + alias). |
| `vault/config/ads_dev_key` | Token NASA ADS — **GITIGNORED** (nunca se commitea). |
| `vault/config/registro/_red.yaml` | **Cuándo se miró afuera por última vez** (retracciones, correcciones, versiones, ground-truth, snapshot web, citas-puerta2) **y qué NO se pudo mirar** (`no_evaluados`, #172). Lo escribe `python scripts/sweep_external.py`, la pasada de red unificada. |
| `vault/config/registro/<slug>.yaml` | **Registro de ingesta por sujeto (se commitea).** `busquedas` (lista, **acumulativa**: una entrada por corrida; D-28: el universo es la unión): la escribe `query_ads` con `fecha`, `query` efectiva, **`fq`** resuelto (#238/#295; la pantalla lo imprime siempre con procedencia, #354), `rows`, **`traidos`** (#458: ADS topea en 2000 por request y `query_ads` pagina), `n_found`, `n_total`, `n_nuevos`/`n_ya_estaban`, `n_core`, `n_candidates`, `n_dropped`, `truncated`, `almagesto_version`, **`bibcodes`** y **`lente`** (contra la que se detecta la lente desincronizada). `cadena`: qué pasos corrieron, con fecha y versión. `decisiones`: qué descartaste y por qué, en los dos carriles (candidatos del triage y fuentes declaradas de un tema off-ADS). |
| `build/` · `outputs/` | **GITIGNORED** — intermedios de ingesta y reportes de lint. |

## Pipeline de ingesta (scripts/)

> Para el **embudo de selección** (de cuántos papers se parte y cuántos llegan a la ficha), las
> dos ingestas lado a lado y **campo por campo quién llena la ficha**, ver `docs/ingesta.md`.

División de tareas: **scripts** bajan (determinista, rate-limited); **LLM** procesa (criterio).

**La cadena completa la corren los orquestadores** — `python scripts/ingest_star.py <slug>` (estrellas)
y `python scripts/ingest_theme.py <slug>` (temas; despacha por el campo `source`, incluido el modo
off-ADS) —
cuyos headers son la **definición canónica del orden** (docs y skills apuntan ahí, no copian la
lista). Las piezas, para correr sueltas cuando hace falta un flag fino (`--rows`,
`--force` de un paso):

```bash
cd scripts     # ← el único bloque con CWD propio (cómodo para el listado); en los skills y en el
               #   resto de los docs los comandos van desde la RAÍZ del repo: python scripts/<x>.py
python query_ads.py        <slug>   # ADS → build/<slug>/ads.json + vault/config/registro/<slug>.yaml
                                    #   (`busquedas`: query efectiva, fecha, límites y conteos — versionado)
                                    #   (metadata + relevancia + citation chaining;
                                    #   --sweep = barrido full-text 2b: core que faltan → candidatos a extra_core)
python triage.py           <slug>   # juzgar los candidatos del chaining: --report deja la tabla en
                                    #   outputs/; --drop <bib> --reason "<motivo>" persiste el descarte
                                    #   en vault/config/registro/<slug>.yaml. NO se bajan hasta decidirlos
                                    #   --drop-source <clave> --reason "…" [--pointer <url|doi>]:
                                    #   el otro carril — fuente DECLARADA de un tema off-ADS que
                                    #   evaluaste y dejaste afuera (no necesita ads.json)
python fetch_arxiv.py      <slug>   # PDFs a vault/raw/pdfs/<slug>/  (rate limit arXiv: 1 req/3 s)
python fetch_pdf.py        <slug>   # PDFs aún sin bajar (sin arXiv + arXiv fallidos) vía resolver ADS
python fetch_ground_truth.py <slug> # NEA + SIMBAD → vault/raw/ground_truth/<slug>.json
python make_notes.py       <slug>   # genera vault/wiki/stars/ y vault/wiki/papers/ (idempotente; --force)
python extract_fulltext.py <slug>   # PDFs → vault/raw/fulltext/<slug>/*.txt
python check_sources.py <slug>      # #353/#392: lo DECLARADO en `sources:` contra su `doi` (Crossref),
                                    #   el `.bib` del usuario al lado del PDF, la primera página del
                                    #   PDF o el snapshot web; registra el veredicto, no reescribe
                                    #   la config (`--dry-run` mide sin escribir); el lint lo lee offline
python check_sources.py <slug> --firmar <key> --campo author|year|title --motivo "<por qué>"
                                    #   #463: cuando el equivocado es el CATÁLOGO (y no el repo), imprime
                                    #   el bloque `metadata_revisada` listo para pegar en ese item de
                                    #   `sources:` — propone y NO escribe; baja el bloqueante a declarado
python check_retractions.py         # Crossref → marca `retracted` (bloquea la cita sin `⛔retractada`) y `corrections`
                                    #   (erratum/corrigendum/EoC: backlog) (red); la cadena usa --slug <slug>,
                                    #   sin --slug barre TODA la bóveda (pasada periódica, skill maintain)
python fetch_bibtex.py --slug <slug> # #397: ÚLTIMO paso de la cadena — el BibTeX OFICIAL de cada
                                    #   paper (ADS → doi.org → arXiv), nunca redactado; sin exportación
                                    #   deja el campo vacío y declara `sin_bibtex` (#467). Sin --slug,
                                    #   toda la bóveda; --paper <bib> uno; --force re-baja (no `venue`, #484); --paper
                                    #   --firmar --campo --motivo imprime la firma del drift (#483)
python repaginate.py --list         # #494: la deuda `_paginacion` que deja `replace_pdf`, por fuente;
                                    #   `<bib> --out <dir>` arma el paquete de RELECTURA del PDF y
                                    #   `<bib> --apply <resultado>` lo escribe en la extracción (la
                                    #   página sale de mirar la hoja, nunca de la que deduce el `.txt`)
python triage.py <slug> --extraccion todos|subconjunto [--reason "<criterio>"]
                                    #   D-13: declarar QUÉ se leyó de los core (con `subconjunto`
                                    #   el criterio es obligatorio: no curar en silencio)
python triage.py <slug> --sintesis [--n-papers N] [--reason "<nota>"]
                                    #   INV-82: declarar CUÁNDO se sintetizó — la tercera fecha de
                                    #   la cabecera. No se puede derivar (git fecha el ARCHIVO)
python triage.py <slug> --prioridad # la cola de EXTRACCIÓN: ordena los core por cuántas facetas
                                    #   del objetivo tocan (#87) y los agrupa por POLÍTICA — por cuál
                                    #   puerta de D-26 entró cada uno (#126). Con eso el recorte de
                                    #   lectura se decide UNA vez y se declara con --extraccion
python lint.py                      # chequeo de salud → outputs/lint-<fecha>.md (exit 1 si hay bloqueantes)
                                    #   --cierre [SLUG]: los pares de verificación vencidos BLOQUEAN.
                                    #   ⛔ Con SLUG (#121) el alcance del EXIT son las notas de ese
                                    #   sujeto: sin él, la deuda vieja de OTRA entidad deja el gate en
                                    #   rojo antes de empezar y hay que auditarlo a ojo. El reporte NO
                                    #   se acota (la deuda ajena se lista, marcada «no frena»), y un
                                    #   bloqueante cuenta venga de donde venga
```

**Pasadas globales** (no dependen del sujeto en curso; hermanas entre sí):

```bash
python scripts/sweep_external.py    # la PASADA DE RED: los seis eventos que caducan afuera
                                    #   (retracciones, correcciones, versiones, snapshot web,
                                    #   ground-truth y cruces del umbral de la puerta 2 — #106).
                                    #   Reporta el diff y PREGUNTA antes de aplicar — con UNA
                                    #   excepción nombrada (AUD-206): `retracciones` estampa
                                    #   `retracted:`/`corrections:` SIN preguntar (metadata, no un
                                    #   valor citado; enterarse tarde es peor que el diff). La
                                    #   caducidad queda en vault/config/registro/_red.yaml, junto
                                    #   con lo que NO se pudo mirar (`no_evaluados`, #172)
python scripts/replace_pdf.py <bibcode> <ruta.pdf> --source publisher --reason "<motivo>"
                                    # #436 · REEMPLAZA el PDF (el preprint por el publicado, que es
                                    #   el caso normal de #298: 161 de 264 notas medidas). Copia a
                                    #   TODOS los slugs, re-extrae SÓLO ese `.txt`, escribe
                                    #   `pdf_sha`/`pdf_source`, anula `eprint_version`, marca la
                                    #   extracción `_paginacion` (sus localizadores son del
                                    #   documento anterior; #311 no se reescribe) y EMITE el alcance
                                    #   de la re-verificación. Rehúsa el archivo idéntico y el
                                    #   preprint declarado `publisher`. `--dry-run` para verlo antes
                                    #   `--backfill` (#440): el reemplazo hecho A MANO antes del
                                    #   comando — estampa las dos mitades sin tocar el PDF
python scripts/proposals.py [<slug>]
                                    # #328/#435 · las PROPUESTAS que esperan una firma (no es la
                                    #   deuda del lint). Cada categoría declara dónde aterriza su
                                    #   firma y si el barrido la cruza; lo ya firmado se lista aparte
python scripts/prisma.py <slug>     # #706 · el FLUJO DE SELECCIÓN de una estrella o tema, estilo PRISMA:
                                    #   identificados → excluidos (con motivo) → en la síntesis, y lo
                                    #   pendiente aparte. Cruza bibcodes, no contadores: cada paper cae
                                    #   en una sola caja. Sólo lectura: no se guarda, se recalcula;
                                    #   declara lo que no puede medir. Para el informe se copia con su
                                    #   fecha
python scripts/entity.py plan   <slug>              # las ocho capas de una entidad (#344: la séptima es el
                                                    #   hermano `.verif.md`) — no escribe
python scripts/entity.py delete <slug> --yes        # borrar sin dejar nada colgado (INV-19)
python scripts/entity.py rename <viejo> <nuevo> --yes
python scripts/citation_index.py    # índice invertido obra→citadores (caro: ADS + OpenAlex)
python scripts/trace_invariants.py [--check]        # regenera docs/trazabilidad.md desde las marcas
                                    #   `@inv` del código; `--check` sale 1 si quedó desactualizado
python scripts/search_arxiv.py "independent component analysis" --categories stat.ML --rows 25
                                    # preview de un backend no-ADS: qué trae y qué clasifica como
                                    # core con TU lente. No baja ni escribe nada. ⚠ El orquestador
                                    # `ingest_theme.py` NO corre este backend solo (#95/#144): lo
                                    # alcanza `discover.cascade`, que es el paso 0b del skill

python scripts/discover.py --theme <slug>     # DESCUBRIMIENTO multi-backend (#104): ADS + arXiv +
                                    #   OpenAlex + anclaje por las referencias de la mitad astro del
                                    #   propio tema. Cada backend recibe la query en SU idioma
                                    #   (`query:` Solr, `aliases:` para arXiv, `topic:` para
                                    #   OpenAlex), y la cobertura distingue TRES estados: corrió con
                                    #   N, FALLÓ, o NO CORRIÓ y por qué. PROPONE; no clasifica
python scripts/discover.py --topics "<tema en inglés>"   # el id T… de OpenAlex → `topic:` en themes.yaml
                                    #   (acepta VARIOS: `topic: [T1, T2]`, se buscan en OR — #293;
                                    #   y declara sus dos ceros: taxonomía vacía vs FALLÓ — #290)
python scripts/discover.py --theme <slug> --rows-por-termino 600   # el slice de `seed_terms` se PAGINA (#294)
python scripts/discover.py --resolve 10.1016/…           # ¿hay copia libre de ese DOI? (OpenAlex → Unpaywall →
                                    #   Europe PMC → HAL (#505) → arXiv por título exacto; #358: el carril ADS de
                                    #   `fetch_pdf` recorre la misma cascada antes de rendirse)
```

**Paso 3 de la cadena — la extracción, por par (paper, sujeto)** (⚠ éstos **sí** dependen del sujeto:
toman su `<slug>`, y por eso no son pasadas globales):

```bash
python scripts/extraction_prompt.py <slug> <bibcode> [--theme]
                                    # arma el prompt del paso 3 (extracción) para UN par
                                    # (paper, sujeto). Es INV-100: las reglas del skill viajan
                                    # generadas, no escritas de memoria en cada fan-out.
                                    # Pide UNA VISTA (#188), no «la extracción del paper».
                                    # Los ejes salen del tema si los declara (#307), y el PDF se
                                    # resuelve bajo CUALQUIER slug (#305)
python scripts/extraction_prompt.py <slug> <bib> --theme --enfasis "<lente>" [--ejes a,b]
                                    # SEGUNDA lectura del mismo sujeto con otra lente (#239/#308):
                                    # convive con la anterior, no la pisa
python scripts/contrast.py <slug> [--campo X] [--grep RE] [--eje] [--filas]
                                    # el lector de extracciones del paso 3b/3c (#314/#317): agrupa
                                    #   por CAMPO y **nunca trunca una cita** (un recorte cae dentro
                                    #   y el modelo la completa: 2 citas fabricadas medidas).
                                    #   NO sirve las extracciones que `--drop-core` sacó del sujeto
                                    #   (#329: 13 de 51 en un tema real, y las 13 eran polisemia
                                    #   declarada — material que le fabrica un eje falso al paso que
                                    #   PRODUCE los ejes). Declara cuántas excluyó (INV-40).
                                    #   ⛔ Con `--filas`, la celda sale TAL CUAL: las comillas son
                                    #   las del extractor y el script no pone ninguna (#330 — `valor`
                                    #   llega en tres formas y sólo una es cita de punta a punta;
                                    #   envolverlas todas publicaba 1262 de 1948 valores medidos
                                    #   como verbatim sin serlo). El banner dice cuántas de cada
                                    #   forma emitió, y que lo que sale sin «» NO se entrecomilla
python scripts/contrast.py <slug> --incluir-dropeados
                                    # la escotilla: las muestra, cada una detrás de su banner con el
                                    #   MOTIVO del descarte. Se marca, no se borra en silencio — la
                                    #   extracción se pagó (#311) y sigue en disco
python scripts/contrast.py --validar <nota>
                                    # cruza la nota contra las extracciones (#315/#317). Bloquea
                                    #   con EVIDENCIA POSITIVA (#321): la frase verbatim bajo otro
                                    #   bibcode (atribución movida) o el arranque que coincide con
                                    #   la cola divergente (se completó al copiar). PRIMERO prueba
                                    #   contra el `.txt` de SU fuente (#324): la cadena que está ahí
                                    #   prueba que la frase es de ese paper. Misma implementación
                                    #   que el lint (`cfg.quote_verdict`), no una copia
python scripts/contrast.py [<slug>] --validar
                                    # ⛔ los dos --validar NO filtran por `--drop-core` (#329): un
                                    #   paper dropeado sigue siendo TESTIGO válido de a quién
                                    #   pertenece una frase, y filtrarlo bajaría la población del
                                    #   detector fabricando falsos «mal atribuido»
                                    # BARRIDO (#323) — paso de cierre de toda operación que
                                    #   sintetice, ANTES del verify (el grep barato antes del
                                    #   fan-out caro). Con slug, las notas del sujeto; sin él, toda
                                    #   la bóveda. Declara población (INV-40), no evaluables
                                    #   (D-43) y —desde #341— cuántas de las que APROBÓ se apoyan
                                    #   en un solo testigo: la extracción de su fuente las dice y
                                    #   el `.txt` de esa misma fuente no (medido: 45 de 242). No
                                    #   es un hallazgo y NO mueve el rc; exit ≠ 0 sólo con
                                    #   evidencia positiva de alteración, así sirve de gate
                                    # ⛔ y desde #492 juzga el OTRO eje del par: el LOCALIZADOR de
                                    #   página. Cada `«…» (p. N)` se busca en el `.txt` partido por
                                    #   form feed y se contrasta — OK si la cita está en la página
                                    #   que nombra, por CUALQUIERA de las dos numeraciones (impresa
                                    #   o índice del PDF: #500 retiró la convención a declarar) ·
                                    #   MAL con la página que es · no evaluable con su motivo ·
                                    #   FUERA DE ALCANCE (sin cita textual con la que ubicarlo).
                                    #   El localizador es el ADYACENTE a la cita (#504): el que la
                                    #   sigue sin prosa en el medio, o si no el que la introduce;
                                    #   con prosa entre medio es de otra afirmación → no
                                    #   evaluable, nunca MAL. Y el de ESA cita en SU
                                    #   numeración (#637): no el de otra oración, del `;`
                                    #   siguiente ni de una lista de citas; `L14-3` y
                                    #   `page 4 of 11` son la hoja; `MAL` sólo si toda hoja
                                    #   donde cae la cita lleva número. Tampoco mueve el rc: la
                                    #   población es la más grande de la bóveda. Medido: 104 de 893
                                    #   apuntaban al PDF REEMPLAZADO (#436), o sea que la deuda
                                    #   global de `_paginacion` sale acá con su página nueva. El
                                    #   localizador compuesto (`pp. 179 y 190`) vale por CUALQUIERA
                                    #   de sus páginas, y la impresa se lee DONDE cae la cita, no de
                                    #   un offset global (1.290.0: un libro numerado por capítulo
                                    #   daba 94 MAL, los 94 falsos)
python scripts/proposals.py [<slug>]
                                    # las PROPUESTAS pendientes (#328): ampliar un `alcance`
                                    #   (#241), un `refuta` (#212), las celdas vacías del
                                    #   inventario (#310) y las dos de segunda mano (dueño
                                    #   ausente · valor sin confirmar, #590), con su MOTIVO. No es la deuda
                                    #   del lint: una propuesta espera una FIRMA, no una agenda.
                                    #   Declara población y lo no barrible; siempre sale 0
python scripts/harvest_views.py <slug> [--theme] [--force]
                                    # COSECHA el fan-out: vault/raw/extraccion/<slug>/*.json → las
                                    # notas. Estampa la vista (fecha · txt · lente), mergea
                                    # methods/thesis_links/role add-only y escribe la sección
                                    # mientras sea la línea de estado del stub. Es el único
                                    # llamador de `is_extraction` (INV-103): un JSON de verify
                                    # también trae `bibcode` y también es válido — cosechar a
                                    # mano pisó 13 notas terminadas en silencio
```

**Los cuatro cuadrantes de la curación** — aceptar/descartar × ADS/off-ADS, y ninguno queda mudo:

```bash
# ADS · descartar un CANDIDATO del citation chaining (#51)
python scripts/triage.py <slug> --drop <bib> … --reason "<motivo>"
# ADS · descartar un CORE del sujeto (#112) — el simétrico de extra_core, que fuerza la ENTRADA.
#   El carril es (paper, sujeto), no global; el paper queda VISIBLE con via: manual-drop; y los
#   artefactos (PDF y .txt) se borran, porque si quedan #108 los reporta para siempre.
python scripts/triage.py <slug> --drop-core <bib> … --reason "<motivo>"
# off-ADS · descartar una FUENTE declarada (#81)
python scripts/triage.py <slug> --drop-source <clave|url> --reason "<motivo>"
# off-ADS · ACEPTAR una fuente (#111): arma la entrada de `sources:` lista para pegar, con metadata
#   real de OpenAlex y el archivo resuelto (o `pending: paywall`). NO escribe themes.yaml.
python scripts/triage.py <slug> --accept-source <doi> --via usuario|descubrimiento \
                                --reason "<motivo>"
# off-ADS · PROMOVER una fuente que tenía bibcode ADS (#353, T5b): renombra nota + hermano +
#   artefactos + wikilinks SIN `versions[]` (#355), re-estampa la metadata de catálogo desde ADS y
#   preserva `no_vista`/`no_sintetizado`/`salvedades`/`vistas`; imprime el `extra_core` y el item
#   a sacar de `sources:`. NO escribe themes.yaml.
python scripts/triage.py <slug> --promote-source <key> --bibcode <bibcode>
# off-ADS · la CORRECCIÓN de un item de `sources:` (title/author/year/doi/n_authors) llega al stub,
#   que no se pisa solo (#353): cirugía sobre lo declarado, la curación de la nota no se toca
python scripts/make_notes.py --restamp-sources-meta
```
⚠ Los dos `via` son vocabularios cerrados **distintos** (#162/#266): `extra_core` (carril ADS) usa
`usuario | triage | citado-por-corpus` (`lib_config.EXTRA_CORE_VIA`); `sources:` (carril off-ADS)
es **binario**, `usuario | descubrimiento` (`cfg.SOURCES_VIA`). Comparten sólo `usuario`.
⛔ `reporte` se **retiró** en 1.72.0 (#206) y el lint lo bloquea con mensaje propio: se traduce a
`via: usuario` + el documento nombrado en `motivo`.

**Escotillas DESTRUCTIVAS** — las que pisan trabajo ya pagado. Ninguna se corre "para refrescar":

```bash
python scripts/fetch_web.py <slug> <clave> <url> --force-note   # ⛔ REGENERA la nota de paper: PISA la extracción
                                    #   LLM, que es el paso más caro de la cadena. Sin este flag,
                                    #   `--force` re-baja el snapshot y NO toca la nota
python scripts/extract_fulltext.py <slug> --force  # ⛔ RE-EXTRAE el .txt. Es uno de los TRES casos
                                    #   en que el .txt se reescribe, y eso VENCE las anclas de
                                    #   fuente (D-20): los pares verificados contra él quedan
                                    #   marcados. Usar cuando el texto está mal, no por rutina
python scripts/make_notes.py <slug> --force       # ⛔ re-escribe ficha y notas: pisa la síntesis LLM.
                                    #   Las cirugías idempotentes (--restamp-*) hacen lo que casi
                                    #   siempre se quiere, sin pisar prosa
python scripts/triage.py <slug> --drop-core <bib> --reason "…"  # ⛔ borra PDF y .txt del par
                                    #   (paper, sujeto). La decisión queda versionada; el artefacto no
```

⚠ **#166 · flags que existían sólo en su propio `--help`.** El barrido de la auditoría 2026-08-27
encontró **18** banderas de `argparse` que ningún documento del repo nombraba — la peor,
`fetch_web --force-note`, cuya propia ayuda dice *"PISA la extracción LLM"*. Un flag destructivo sin
mención fuera de su `--help` no tiene dónde declararse como escotilla, que es justamente lo que este
bloque arregla. Las otras quedan cubiertas por los bloques de arriba (`--prioridad`, `--drop-core`,
`--accept-source`, `--theme`/`--topics`/`--resolve` de `discover.py`,
`extract_fulltext --ocr`, `trace_invariants --check`) o son de
conveniencia (`--max`, `--paper`, `--out`, `--accessed`, `--json`,
`--root`): la lista completa está en el issue.
⚠ **Y la promesa se cumple sólo acá (re-medido el 2026-09-04):** `discover.py --seed <topic_id>`
(el ranking por citas dentro de un topic de OpenAlex) y `make_notes.py --web … --pending
{paywall|scan|unextractable|adquisicion} --reason "<motivo>"` (la fuente no conseguida, #80) no
los nombra ningún otro documento: este párrafo es su única mención fuera del `--help`.
`discover.py` declara **siete** banderas (`--theme --topics --seed --seed-terms --rows
--rows-por-termino --resolve`; #293/#294 sumaron `--seed-terms` y `--rows-por-termino`), no tres.
#673 sacó tres perillas sin registro o que desviaban un artefacto: `--min-citadores` de `discover.py`
(el corte del anclaje no quedaba en el registro, la falla de #210: queda fijo en 2),
`--out-dir` de `extraction_prompt.py` (mandaba la extracción, no regenerable, fuera de
`vault/raw/extraccion/<slug>`) y `--out` de `citation_index.py` (nadie leía un índice construido en
otro lado).
#678 sacó `--limit` de `fetch_pdf.py` y `fetch_arxiv.py`: una corrida parcial dejaba un residuo
(`missing_pdf.json`) que nada registraba como parcial (H-05). Toda corrida es completa; la
cadena es idempotente.
`contrast.py --corto` y `contrast.py --limite` **se retiraron** (AUD-287): eran el opt-in que
reintroducía el corte dentro de la cita que #314 midió, y ningún skill los usaba — `contrast.py`
imprime cada valor entero, siempre.

**Backfills** (re-estampados deterministas e idempotentes):

```bash
python scripts/make_notes.py --restamp-headers    # cabecera a las notas que nacieron sin ella
python scripts/make_notes.py --restamp-abstracts  # #277: el `## Abstract` que falte (bloqueante)
python scripts/make_notes.py --clean-catalog-markup  # #271: re-aplica el limpiador de catálogo
python scripts/make_notes.py --rename-paper VIEJO NUEVO --fix-key   # #355: clave errónea, no alias
python scripts/make_notes.py --restamp-keywords   # D-17: `keywords:` desde build/*/ads.json
python scripts/make_notes.py --restamp-pdf-links  # #47: el link [📄 PDF] ↔ frontmatter `pdf`
python scripts/make_notes.py --sync-mirror        # #70: campos espejo de NEA que quedaron en null
python scripts/make_notes.py --rename-paper VIEJO NUEVO   # D-19: ciclo preprint → publicado
```

**El estado actual del schema es el único** (INV-13/INV-64): los migradores de un solo uso
salieron en #624 y los detectores de formas que ningún camino produce, en #669. La forma vieja que
un agente todavía puede escribir bloquea en su categoría natural, con su salida viva.

**La cadena de `verify-citations`** (paso de cierre de toda operación que escriba prosa con
`[[bibcode]]`; el procedimiento vive en el skill — acá los cinco scripts, en el orden en que corren:
generar → barrera → escribir el hermano → corregir → re-verificar → escribirlo de nuevo, #716):

```bash
python scripts/verify_fanout.py <nota> --out build/<slug>/verif/r1
                                    # #369: los prompts del fan-out, UNO POR FUENTE (#100), y el
                                    #   MANIFIESTO `_esperado.json` con el número que la barrera
                                    #   compara — antes lo contaba el operador a ojo
python scripts/check_verify_fanout.py build/<slug>/verif/r1 [--esperados N]
                                    # #259: la BARRERA antes de consumir: forma del archivo, claves
                                    #   y cantidad de veredictos; con manifiesto no hace falta N
python scripts/write_verif_sidecar.py <nota> --from build/<slug>/verif/r1
                                    # #716: ANTES de corregir; si no, la ronda 1 ya no se puede escribir
python scripts/apply_fixes.py <nota> <dir-de-fixes> [--write]
                                    # #197: el aplicador SERIAL de las correcciones; sin --write es
                                    #   dry-run (el default). Avisa por bloque el material AGREGADO
                                    #   (#389: la primera opción al corregir es SACAR, no reescribir)
                                    #   #568: `"nuevo": null` + `retira` (todos sus bibcodes) BORRA el bloque
                                    #   #578: `"despues_de"` + `"nuevo": [filas|bloques]` INSERTA;
                                    #   `"mover"` + `"despues_de"` MUEVE el bloque byte a byte
python scripts/verify_fanout.py <nota> --out build/<slug>/verif/r2 --solo-nuevos --fixes <dir-de-fixes>
                                    # #646: la ronda de lo tocado (el comando que imprime
                                    #   `apply_fixes --write`): los pares sin fila y los que un fix
                                    #   reescribió, aunque su fila fuera `soportada`
python scripts/reverify_subset.py <nota> [--json build/<slug>/reverif.json] [--fixes <dir-de-fixes>]
                                    # #257/#282: qué pares se re-anclan y cuáles se re-verifican
                                    #   tras una corrección; propone y NO escribe la nota. Sin
                                    #   `--fixes` no sabe qué reescribió un fix (#646)
python scripts/write_verif_sidecar.py <nota> --from build/<slug>/verif/r1 [--from …/r2] [--fixes <dir>]
                                    # #403: el ÚNICO paso que escribe: el hermano `.verif.md` y la
                                    #   cabecera de la nota, tras correr la barrera. `--from` es
                                    #   repetible (#428); `--reanclar [--fixes <dir>]` (#480) es el
                                    #   cierre SIN ronda: lleva las filas con el ancla recalculada,
                                    #   conserva la fecha y declara `· re-anclado <hoy>` (#499); rehúsa
                                    #   si algún par va a re-verificar (con `--fixes`, el que un fix
                                    #   reescribió, #646). La ronda que deja pares sin juzgar es
                                    #   PARCIAL: conserva la fecha y declara `· ronda parcial` (#617);
                                    #   con `--fixes`, el par que un fix reescribió y la ronda no
                                    #   juzgó queda con su fila vieja, vencida, no arrastrada (#661);
                                    #   `--resolver`/`--restamp-section` (#427/#430), ver el skill
```

> **OpenAlex tiene presupuesto (#362):** 1000 créditos por día (US$ 0,10), reset a medianoche UTC.
> Lo cobran los endpoints de **lista y búsqueda** (`works?filter=…`, `works?search=…`); la **entidad
> única** (`works/doi:<doi>`) cuesta **0**. Orden de gasto, medido: el slice de `seed_terms` de
> `discover --theme` es el único consumidor grande (13 términos × páginas de 200, y quemó el día
> corrido dos veces); `resolve_pdf` y `refs_of` (el anclaje, `citation_index`) van por la entidad
> única y andan con la cuota en cero. Un 429 «Insufficient budget» **no se reintenta**: el mensaje
> dice cuándo vuelve.

Entre la query y el primer paso que gasta red y disco hay un **checkpoint humano** (la *guardia de
expansión*): si el core recién clasificado se multiplicó respecto de las notas ya ingestadas del
sujeto (default: ×1.5 y 50 papers nuevos o más), la cadena **frena** y muestra el conteo, cuántos
vinieron por el grafo de citas y el puntero a `relevance.require`/`min_facets` por si el corte quedó
flojo. `--yes` sigue a sabiendas. No es un error: es el punto donde conviene mirar antes de bajar
cientos de PDFs. **Y el primer ingest también frena (#529, INV-166):** sin `fetch_arxiv`/`fetch_pdf` en la `cadena`
del sujeto ni PDF propio en disco, la cadena se detiene antes del primer paso que baja y lista lo que
bajaría — pedir un sujeto no es aprobar su core; `--yes` sigue y deja traza. El `--probe` del skill
`setup` sigue siendo la forma de previsualizar la lente antes.

Para TEMAS (en vez de estrellas): definir el tema en `vault/config/themes.yaml` y correr
`python scripts/ingest_theme.py <slug>`: el orquestador despacha según el campo `source` de la entrada:
`ads` (default) corre la cadena de arriba con `--theme` y **sin** `fetch_ground_truth` (no hay
NEA/SIMBAD para un tema); `web` / `local-pdfs` (modo **off-ADS**, opt-in) procesa la bibliografía
declarada en la lista `sources:` de la entrada — snapshots web citables vía `fetch_web.py` (defuddle)
y PDFs locales copiados a la bóveda con clave `AAAA+Autor` (ver skill `ingest-theme`). Luego:
extracción LLM —**una VISTA por sujeto** (#188): leer PDFs/fulltext → poblar `methods`/`role`/
`thesis_links`, indicadores, P/K → cosechar con `python scripts/harvest_views.py <slug> [--theme]`
→ síntesis—, actualizar `index.md` y appendear a `log.md`. Ver `CLAUDE.md` para las operaciones en detalle.

Los scripts tienen su **suite de tests** en `tests/` (pytest; sin red ni binarios externos —
todo mockeado; corre en CI junto al lint). Diseño y alcance en `tests/README.md`; correr con
`python -m pytest tests/ -q` desde la raíz. El **auto-benchmark** del verificador de citas
(`scripts/bench_verify.py`, modo benchmark del skill `verify-citations`) se corre a pedido con la
bóveda ya poblada.

## Mantener tu bóveda actualizada (traer mejoras del framework)

Tu bóveda es **una sola implementación**: el framework (scripts, skills, `CLAUDE.md`, `vault/.obsidian/`)
vive en Almagesto; vos le agregás contenido. Tu contenido no corre riesgo al mergear:
`vault/config/objective.yaml`, `vault/config/stars.yaml`, `vault/config/themes.yaml`, `vault/STATUS.md`,
`vault/wiki/index.md`, `vault/wiki/log.md` y `vault/wiki/matrices/method_star.md` están marcados
`merge=ours` en `.gitattributes`, así que un merge del framework **nunca** los pisa — **si el driver
viaja en el comando**. ⛔ **NO registres `merge.ours.driver` en el clon (#390):** es una regla por
**path** y git no puede condicionarla por remoto, así que el driver que protege contra `upstream`
**descarta en silencio** lo que traiga `origin` —tu otra máquina—. Se pasa con `-c` en cada merge
del framework; el lint **bloquea** al clon que lo tiene registrado (`git config --unset
merge.ours.driver` si `git config --get merge.ours.driver` imprime `true`; el detalle y la
auditoría de merges anteriores están en `docs/migracion-instancia.md` §0).

**Si instanciaste con "Use this template" (recomendado):** tu `origin` es *tu* repo y Almagesto es
`upstream` (lo agregaste al instanciar). Traés mejoras del framework mergeando upstream:

```bash
git fetch upstream && git -c merge.ours.driver=true merge upstream/main   # trae mejoras del framework; tu contenido (merge=ours) queda intacto
```

⚠ **La primera vez ese comando falla** con `fatal: refusing to merge unrelated histories`, y es
esperable: "Use this template" te crea el repo con **historia limpia**, o sea sin ancestro común con
Almagesto. El primer merge se hace con el flag, y una sola vez:

```bash
git -c merge.ours.driver=true merge upstream/main --allow-unrelated-histories
```

Ahí van a aparecer **conflictos add/add en archivos de framework** que tu instancia nunca tocó (git
no tiene con qué compararlos). Se resuelven a favor de upstream — es la regla de oro: en una
instancia no se edita framework —, p. ej. `git checkout --theirs <path>` por archivo, o
`-X theirs` en el merge. Tus archivos de instancia están cubiertos aparte por `merge=ours`. Una vez
commiteado ese merge ya hay ancestro común: **del segundo en adelante alcanza el comando de arriba**.

**Si clonaste directo** (`origin` = Almagesto): traés updates con `git pull`. Para pasarte a tu **propio**
repo, creá uno vacío, convertí Almagesto en `upstream` y poné el tuyo como `origin`:

```bash
git remote rename origin upstream            # Almagesto = de dónde vienen los updates
git remote add origin <URL-de-tu-repo>       # tu repo (crealo vacío primero)
git push -u origin main
# desde ahora, para actualizar:  git fetch upstream && git -c merge.ours.driver=true merge upstream/main
```

**Regla de oro:** no edites archivos de framework (scripts, skills, `CLAUDE.md`, `vault/.obsidian/`) en tu
bóveda — así los merges quedan limpios y sin conflictos. Todo tu trabajo vive en
`vault/config/objective.yaml` + tu contenido (`vault/wiki/`, `vault/raw/`), protegido por `merge=ours`. ¿Te falta una
funcionalidad del framework? Abrí un *issue* o *pull request* en Almagesto, o mantené un parche local
— no la metas inline en tu instancia, o el próximo merge te dará conflictos.

## Portabilidad (usar el repo en varias máquinas vía git)

El núcleo del flujo es portable: el texto completo (`vault/raw/fulltext/**/*.txt`) se commitea, así que
buscar con `grep`, leer y escribir `vault/wiki/` y correr el *lint* funcionan **sin LFS**. La **extracción**,
*verify* y toda confirmación de un dato leen el **PDF** (#205) y necesitan `git lfs pull`. Qué **no** viaja
solo:

- **PDFs (`vault/raw/pdfs/**`, git-lfs):** sin `git lfs pull` quedan como punteros de texto. Los scripts
  que mandan a leer un PDF rehúsan y dicen el comando (#718); uno solo se baja con
  `git lfs pull --include "vault/raw/pdfs/<slug>/<bibcode>.pdf"`.
- **Datos crudos (FITS/PKL):** gitignored (`*.fits`, `*.pkl`). Cada ficha apunta a ellos con
  `data_local` (ruta local a los datos crudos de la estrella). Ese puntero es **machine-local**.
- **`build/`, `outputs/`:** gitignored (intermedios regenerables). Los scripts los recrean solos.
- **El token ADS (`vault/config/ads_dev_key`):** gitignored, nunca se commitea. Es lo primero que
  falta al clonar en otra máquina: ponelo de nuevo ahí (o exportá `ADS_DEV_KEY`).

Lo que **sí** viaja desde 1.9.0 y antes no: el **registro de ingesta** (`vault/config/registro/<slug>.yaml`).
Hasta 1.8.x había dos cosas atrapadas en `build/` que no eran regenerables:

- **el juicio de curación** — qué descartaste y **por qué**: el candidato del citation chaining, y
  también la fuente declarada de un tema off-ADS que evaluaste y dejaste afuera
  (`triage.py <slug> --drop-source <clave> --reason "…"`). Un
  `ads.json` sí se regenera (se le vuelve a pedir a ADS); tu decisión sobre título+abstract, no. En
  otra máquina el triage te re-proponía todo lo descartado, sin el motivo, y había que rehacer el
  trabajo. (Asimetría que lo delataba: los candidatos **aceptados** ya persistían en config
  versionada, vía `extra_core`; los rechazados no.)
- **el registro de la búsqueda** — la query efectiva, la fecha, los límites y los conteos. Sin eso no
  hay forma de saber **sobre qué universo de papers afirma una ficha**, que es lo que cualquier
  revisión sistemática está obligada a dejar asentado.

Consecuencia práctica: el lint ya no da un **falso limpio** en una máquina sin `build/`. Antes los
chequeos de *triage pendiente* y *corpus truncado* recorrían `build/` y, si no estaba, reportaban 0
sin haber mirado nada; ahora caen al registro y reportan el snapshot **con su fecha**, aclarando que
no es el conteo vigente.

**El `.txt` no siempre es la versión publicada.** Cuando el PDF vino de arXiv, el texto completo es
el del **eprint**, que en un `v1` pre-referato puede traer valores y secciones distintos de los del
paper publicado que identifica el bibcode. La nota de cada paper lo registra en `pdf_source`
(`eprint | ads | publisher | web`, más `eprint_version` cuando se conoce), y `null` significa
**desconocido**, no "publicado". Importa al citar: ante una diferencia numérica entre lo que dice la
ficha y lo que dice el `.txt`, con `pdf_source: eprint` lo primero que hay que descartar es que sean
dos versiones del mismo paper. Un corpus bajado antes de la versión 1.10.0 se completa sin re-bajar
nada: `python scripts/extract_fulltext.py <slug>` lee la marca que arXiv estampa en el texto que ya
está en disco.

Sin rutas absolutas hardcodeadas: los scripts resuelven el root del repo desde `__file__`
(`scripts/lib_config.py`), no asumen `cwd` ni `/home/...`.

## Abrir la bóveda en Obsidian

El vault de Obsidian es la carpeta **`vault/`** (no la raíz del repo): así el grafo y el explorador
muestran sólo conocimiento, sin el andamiaje (`scripts/`, `CLAUDE.md`, …). Las consultas Dataview usan
rutas relativas a esa raíz, tipo `FROM "wiki/papers"`. Si abrís la raíz por error, el síntoma es un
grafo lleno de nodos ajenos a la bóveda (reportes de lint de `outputs/`, README, tests) y queda un
`.obsidian/` en la raíz — está gitignored y el lint lo marca WARN: borralo y reabrí `vault/`.

1. Obsidian → **"Open folder as vault"** → elegir la carpeta **`vault/`** del repo.
2. *(Opcional)* Instalar/activar el plugin **Dataview** (Settings → Community plugins → Browse →
   "Dataview" → Install + Enable). **Los roll-ups de las fichas ya no lo necesitan**: desde 1.35.0
   `## Papers`, `## Planetas` y `## Métodos aplicados` son tablas **estampadas** (D-10/D-11), para
   que un agente que abre el `.md` vea los resultados y no el código de una query. El plugin sólo
   hace falta si vos escribís queries propias en tus notas.

La config compartible del vault se commitea (`vault/.obsidian/app.json`, `core-plugins.json`,
`community-plugins.json`, `graph.json`); lo volátil por máquina (`workspace.json`, `cache`), el
gusto personal (`appearance.json`, #665) y los plugins de comunidad (`vault/.obsidian/plugins/`) están
gitignored — instalá Dataview desde Obsidian (paso 2 de arriba).
