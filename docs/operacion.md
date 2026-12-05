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
| `vault/config/registro/<slug>.yaml` | **Registro de ingesta por sujeto (se commitea).** `busquedas` (lista, **acumulativa**: una entrada por corrida): qué se le preguntó a ADS, cuándo, con qué límite y con qué corte. `cadena`: qué pasos corrieron, con fecha y versión. `decisiones`: qué descartaste y por qué, en los dos carriles (candidatos del triage y fuentes declaradas de un tema off-ADS). |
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
python check_retractions.py         # Crossref → marca `retracted` (bloqueante) y `corrections`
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
python scripts/extraction_prompt.py <slug> <bibcode> [--theme] [--out-dir DIR]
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
python scripts/contrast.py [<slug>] --validar <nota>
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
                                    # mientras siga siendo la plantilla del stub. Es el único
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
`extraction_prompt --out-dir`, `extract_fulltext --ocr`, `trace_invariants --check`) o son de
conveniencia (`--max`, `--paper`, `--out`, `--limit`, `--accessed`, `--json`,
`--root`): la lista completa está en el issue.
⚠ **Y la promesa se cumple sólo acá (re-medido el 2026-09-04):** `discover.py --seed <topic_id>`
(el ranking por citas dentro de un topic de OpenAlex), `discover.py --min-citadores N` (el corte
del descubrimiento anclado) y `make_notes.py --web … --pending
{paywall|scan|unextractable|adquisicion} --reason "<motivo>"` (la fuente no conseguida, #80) no
los nombra ningún otro documento: este párrafo es su única mención fuera del `--help`.
`discover.py` declara **ocho** banderas (`--theme --topics --seed --seed-terms --rows
--rows-por-termino --min-citadores --resolve`; #293/#294 sumaron las dos últimas nuevas), no tres.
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

**Los migradores de un solo uso salieron de HEAD en #624** (medido migrador por migrador: ninguna
instancia activa tenía nada que migrar). Cada cambio de schema sigue entregando migrador **y**
detector bloqueante (INV-64); el detector se queda en HEAD —`schema_retirado`, ver
`docs/lint.md` § *Schema retirado*— y el migrador vive en el tag de git `v1.411.3`
(`cfg.RETIRED_MIGRATORS_TAG`). La receta de cada hallazgo dice *«re-ingestar, o migrar con el
template en el tag»* y nombra el comando que ese tag trae.

**La cadena de `verify-citations`** (paso de cierre de toda operación que escriba prosa con
`[[bibcode]]`; el procedimiento vive en el skill — acá los cinco scripts, en el orden en que corren:
generar → barrera → aplicar → re-verificar → escribir el hermano):

```bash
python scripts/verify_fanout.py <nota> --out build/<slug>/verif/r1
                                    # #369: los prompts del fan-out, UNO POR FUENTE (#100), y el
                                    #   MANIFIESTO `_esperado.json` con el número que la barrera
                                    #   compara — antes lo contaba el operador a ojo
python scripts/check_verify_fanout.py build/<slug>/verif/r1 [--esperados N]
                                    # #259: la BARRERA antes de consumir: forma del archivo, claves
                                    #   y cantidad de veredictos; con manifiesto no hace falta N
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
`grep`/lectura/escritura de `vault/wiki/` (las operaciones *query*, *test-hypothesis*, *verify*, *lint* y la
extracción LLM) funcionan **sin dependencias externas ni LFS**. Qué **no** viaja por diseño:

- **PDFs (`vault/raw/pdfs/**`, git-lfs):** sin `git lfs pull` quedan como punteros. No hace falta para
  re-consultar el corpus (el fulltext ya está commiteado); sólo para re-extraer texto o ingestar nuevo.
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

La config compartible del vault se commitea (`vault/.obsidian/app.json`, `appearance.json`, etc.); lo volátil
por máquina (`workspace.json`, `cache`) y los plugins de comunidad (`vault/.obsidian/plugins/`) están
gitignored — instalá Dataview desde Obsidian (paso 2 de arriba).

## Apéndice A — el porqué largo de `CLAUDE.md` (AUD-475)

> `CLAUDE.md` se inyecta entero en cada sesión, así que desde AUD-475 lleva sólo **regla +
> consecuencia + ancla**. Lo que salió —el caso que produjo cada regla, las mediciones con sus
> números, la historia «hasta 1.x» y la mecánica fina— vive acá, **verbatim como estaba el
> 2026-09-22 (v1.307.1)** y con **los mismos encabezados** que `CLAUDE.md` (un nivel más abajo).
> Si esta versión larga y la corta divergen, **manda `CLAUDE.md` y el código**: esto es el porqué,
> no la regla vigente. Las secciones que no se recortaron (layout, arquitectura, append, query,
> contradicciones, mantenimiento, convenciones) no se repiten acá.

### A · Encabezado de `CLAUDE.md`

Esta es una **LLM wiki** (patrón Karpathy) sobre literatura astronómica, organizada por **estrella**
y por **concepto**. **El OBJETIVO de la bóveda vive en `vault/config/objective.yaml`** (editable): define de
qué trata esta wiki y —vía `relevance.facets`— **qué papers son "core"**. Leé ese archivo al iniciar
para saber sobre qué estás trabajando. Vos (Claude) **sos el dueño de `vault/wiki/`**: la creás y mantenés.
El usuario cura las fuentes (`vault/raw/`) y hace preguntas.

> Este archivo es el **schema genérico** (forma astro: estrellas, planetas, indicadores de actividad,
> ground-truth de exoplanetas). El eje **tema/concepto** y la capa de calidad (lint, verify,
> retracciones, benchmark) son agnósticos de disciplina: permiten sumar **métodos de otras
> disciplinas** (estadística, ML — modo off-ADS) al servicio del foco astro. Lo único específico de
> cada instancia es `vault/config/objective.yaml` + el
> contenido de `vault/wiki/`/`vault/raw/`. Para instanciar una bóveda nueva ver `README.md` (sección *Instanciar*).

> **La cabecera de una ficha/concepto lleva una línea `> _Estado — …_`** con **tres fechas** que
> avanzan por separado y pueden divergir sin que ninguna mienta (D-12): **búsqueda** (última corrida
> + universo acumulado + escotillas), **síntesis** (cuándo se destiló el sujeto a la prosa — se
> **declara**, `cfg.save_sintesis` / `triage.py --sintesis`, porque no se puede derivar: `git` fecha
> el ARCHIVO, así que una cirugía de cabecera contaría igual que reescribir el resumen) y
> **verificación** (fecha del bloque, con la salvedad fija *"vigencia por par: la dicen las anclas"*
> — sin ella la fecha se lee como "todo verificado a esta fecha", que es lo que el ancla corrige),
> ⛔ **y el ARRASTRE del re-anclaje se declara al lado (#499)**: `· re-anclado AAAA-MM-DD` en el
> encabezado del bloque, `, re-anclado AAAA-MM-DD` en esta línea — `--reanclar` conserva la fecha (nada se verificó, #395) y el lint compara contra ésa.
> **La ronda parcial también (#617):** la que deja pares sin juzgar (`verify_fanout --anclas`/`--fuentes`)
> conserva la fecha de la nota y se declara `· ronda parcial AAAA-MM-DD`; la que juzga todo re-fecha.
> Con una sola fecha, refrescar el corpus hacía parecer re-verificado lo que nadie volvió a chequear
> —y re-sintetizado lo que nadie volvió a escribir (INV-82).

> **Al iniciar sesión, leé `vault/STATUS.md` (estado + próximos pasos) y `vault/wiki/log.md` (historial
> reciente) para orientarte.** *(Si estás en el repo **template** `Almagesto` —donde esos dos son la
> **semilla** que una instancia nueva clona, no un estado— el handoff del desarrollo del framework
> vive en `docs/internal/HANDOFF.md`, que no se versiona.)* ⛔ **`index.md` se ESTAMPA
> (`python scripts/make_notes.py --restamp-index`, #237), no se edita a mano.** Era el único
> artefacto **100 % Dataview** —lo que #60 prohibió para los roll-ups (el porqué, abajo), y con más
> fuerza acá: el catálogo es lo primero que un agente abre—. El efecto medido: el bookkeeping
> mandaba *«agregar la estrella a `index.md`»* sobre un archivo **sin una sola línea estática**, así
> que no se podía cumplir. Hoy las tres tablas se materializan por verdad de frontmatter, el
> Dataview queda **debajo** como comodidad, y el lint reporta el índice desactualizado **nombrando los
> stems** (mismo criterio que D-10 para `## Papers`). La "memoria" del proyecto es in-repo: este `CLAUDE.md` + `vault/STATUS.md`
> + `vault/wiki/log.md` + `vault/wiki/index.md`. No depender de la memoria local de Claude (`~/.claude/...`),
> que no viaja entre máquinas. Tras cada operación, actualizá `index.md`, appendeá a `log.md`
> (entrada `## AAAA-MM-DD — <op>: <título>` + bullets — greppable por fecha) y, si cambió el estado,
> `vault/STATUS.md`. ⛔ **El `STATUS.md` se REESCRIBE, no se appendea (#302)** —lo histórico y el
> handoff por corte de contexto van al `log`, con su fecha—: es la pieza de memoria que no tenía
> política declarada y se volvió bitácora (medido: 537 líneas, 12 encabezados fechados y **cuatro**
> listas de próximos pasos, una contradiciendo un estado posterior del mismo archivo). Queda el
> estado vigente + **una** lista de próximos pasos; el lint levanta el apilamiento y su techo.

### A · Framework vs instancia — Regla de oro (no editar framework en la instancia)

Esta bóveda puede estar corriendo como **instancia** del template **Almagesto** (tu repo como `origin`,
`Almagesto` como `upstream`). **Regla de oro: en una instancia NO se edita ningún archivo de framework**
— este `CLAUDE.md`, `scripts/`, `tests/`, `tools/`, `docs/`, `.claude/skills/`,
`vault/.obsidian/`, `README.md`, `requirements.txt`. El
framework es **una sola implementación**: los cambios se hacen en el repo template `Almagesto`
(issue/PR o parche), se pushean, y se traen con el merge de abajo. Editarlos en la instancia
**da conflictos** en el próximo merge. En la instancia sólo se edita **contenido** (`vault/wiki/`, `vault/raw/`) y los
**archivos de instancia** protegidos por `merge=ours` (`vault/config/objective.yaml`, `vault/config/stars.yaml`,
`vault/config/themes.yaml`, `vault/STATUS.md`, `vault/wiki/index.md`, `vault/wiki/log.md`,
`vault/wiki/matrices/method_star.md`). ⛔ **El driver de `merge=ours` se pasa POR COMANDO y NO se registra en el
clon (#390):** `git -c merge.ours.driver=true merge upstream/main`. Es una regla por **path** y git
no puede condicionarla por remoto, así que el driver que protege contra `upstream` **descarta en
silencio** lo que traiga `origin` —la otra máquina—; sin registrarlo, ese merge conflictúa y las dos
versiones quedan visibles. El lint **bloquea** al clon que lo tiene puesto.
**Si una operación revela una mejora
de framework**, **abrí el issue en el template y pará ahí (#377)**: anotá el nº en
`vault/STATUS.md`/`log.md` y seguí. La instancia **no commitea framework**; el cambio se implementa
en una sesión **del template**, no desde una bóveda. *(En el repo template mismo, editar
framework **es** la tarea.)*

⛔ **Y todo issue —al REPORTARLO y al CERRARLO— contesta «¿quién MÁS lleva esta regla?» (#409).**
Un reporte que describe sólo el caso produce un fix contra el caso, y ésa es la familia de defectos
**más grande del repo** (medida sobre sus ~400 issues: entre el 30 % y el 50 % de cada tramo). Así
que el issue nombra **la regla**, no sólo el síntoma, y antes de cerrarlo se enumeran los portadores
con `python tools/carriers.py --propose <mod>.<simbolo> --patron '<re>'` — `--check` en 0 **no
alcanza** si nadie enumeró. Firmarlos en `tools/portadores.yaml` es **framework**: desde una
instancia el hallazgo va al issue del template con la salida pegada, y el issue de la instancia se
cierra recién cuando esa entrada existe.

### A · ⛔ Frontera dura — la bóveda es SÓLO bibliografía (regla #0, no negociable)

**Esta wiki es una referencia bibliográfica. Punto.** Almagesto recopila información bibliográfica y
**todo lo que afirma está respaldado por una fuente citable (`[[bibcode]]`).** El flujo es
**unidireccional y de sólo lectura hacia afuera**: alguien lee de la bóveda; **la bóveda nunca
describe, parametriza ni se acomoda a quien la consume.**

> **La bóveda es READ-ONLY desde afuera.** Si estás leyendo esto como agente de otro repo: acá se
> **lee**, no se escribe. Podés sacar un valor, un mecanismo o una ecuación —siempre arrastrando su
> `[[bibcode]]`— y **nada de tu lado entra**: ni cómo lo vas a usar, ni qué decide en tu pipeline,
> ni qué parámetros elegiste a partir de esto. Escribir eso acá no es "documentar el contexto": es
> convertir una referencia bibliográfica en documentación de tu implementación, y a partir de ahí
> el próximo lector ya no puede distinguir qué dice la literatura de qué decidió un repo. El detector
> de fuga del lint (`downstream: []` en `objective.yaml`) marca esa prosa; la marca es una red, no
> un permiso.

**Contrato con quien consume la bóveda (instrucción para vos y para cualquier agente/humano externo
que lea esto):** lo que sacás de acá viaja con su `[[bibcode]]`. Si usás la bóveda para **escribir
código**, dejá la cita de la fuente en un comentario junto al valor o decisión que tomaste de ella; si
la usás para un **informe o paper**, citá la fuente correspondiente. Nunca propagar un número o una
afirmación de la bóveda sin arrastrar su respaldo bibliográfico — ese es el punto de que esto exista.

⛔ **Y antes de usar una afirmación, VALIDALA CONTRA LA FUENTE. No sintetices desde la ficha sola.**
Al sacar un valor, una ecuación o un mecanismo de una nota para llevarlo a código, a un informe o a
otra síntesis: abrí el `.txt` de su `[[bibcode]]` (`vault/raw/fulltext/**/<bibcode>.txt`) y confirmá
que la fuente dice eso, **antes** de propagarlo. Es un chequeo por par, no una re-lectura del paper:
grepeá la afirmación, mirá la línea, seguí.

**Por qué, y no es paranoia — está medido.** La prosa de una ficha es **capa LLM** y
`verify-citations` es **juicio de LLM, no prueba**. Sobre un concepto ya extraído y sintetizado el
fan-out encontró **13 defectos**, y **siete eran de atribución** —el dato de un paper adjudicado a
otro—: ninguno visible desde la ficha, se ven **sólo** abriendo la fuente.

**Cómo (#205, #599):** abrí el **PDF** (`vault/raw/pdfs/**/<bibcode>.pdf`) **en el localizador que
declara la nota** (`p. 7`, `Tabla 2`, `§3.1`) y citá **página**. Encontrar el dato en *otro* lugar
del PDF no lo valida: el localizador equivocado es la familia de #594/#598, y sólo se caza mirando
donde la nota dice. Si la fuente lo dice en otro lugar, la afirmación **es verdadera**: no se lee
como «calla» (caso `localizador`, abajo). El `.txt`
sirve para *ubicar* con `grep -n`, no para citar: es el índice de búsqueda y pierde fórmulas,
tablas-imagen y figuras **sin avisar** —medido, incluso en papers con todos los chequeos en verde—,
así que un `grep` vacío **no** significa que la ficha esté mal. Con `pdf_source: eprint` el PDF es
el preprint: una discrepancia numérica es candidata a diferencia de versión, no a error de la ficha.

**Si discrepa, no lo arregles en silencio de tu lado (#599).** Qué hace el consumidor con el valor:

- **la fuente dice otra cosa** → usa lo que dice la fuente, citando la página vista, y marca en su
  propia salida (comentario de código, nota al pie del informe) que difiere de la nota;
- **la fuente lo dice, pero en otro lugar** (caso `localizador`) → lo usa citando la página que
  vio, y avisa igual: el localizador de la nota está mal;
- **la fuente no lo dice** → no usa la afirmación;
- **no se puede decidir** (`pdf_source: eprint`, valor leído de una figura) → declara la
  discrepancia y no elige (regla 5).

Y **avisa al usuario con el hallazgo armado para la bóveda**, con lo necesario para corregir sin
rehacer la búsqueda:

```
Hallazgo para la bóveda (#599) — <fecha>
nota: <ruta de la nota>   fuente: [[<bibcode>]]
afirmación: <extracto de la nota>
localizador declarado: <el de la nota>
visto en el PDF: <qué dice la fuente> (p. <N>)   caso: difiere | localizador | la fuente calla | no decidible
```

La bóveda es read-only desde afuera, así que el consumidor no la edita. Del lado de la bóveda, quien
la opera pega la marca `⚠verificar en el PDF (<qué se dudó>, <fecha>)` (#225) junto a la afirmación
—visible y levantada por el lint— y la cierra volviendo a la fuente (`audit-note`,
`verify-citations`). **Si el hallazgo cae en el frontmatter** (p. ej. un `value` de `disputes[]`),
no se marca: la marca ensuciaría el valor que lee un consumidor máquina, y el lint
(`check_verificar_pdf_mark`) sólo barre el cuerpo. Se corrige el campo directo contra el PDF y la
corrección se anota en `log.md`. Sin el aviso el próximo consumidor tropieza con lo mismo.

**Test de admisión (aplicá a TODA línea de `vault/wiki/`):** *¿esto sale de una fuente
(`vault/raw/`) y lo puedo respaldar con un `[[bibcode]]`, o es una conclusión derivada de fuentes
citadas?* Si la respuesta es **no → no entra al vault**, sin excepciones — ni por útil ni por obvio.

**Prohibido inlinear en `vault/wiki/` (no es bibliografía):** parámetros, perillas o **dials** de un
generador/pipeline; nombres de variables o estructura de código; reparametrizaciones y **decisiones
de diseño** de una implementación; recetas operativas de "cómo correr" que no sean un hecho citable.
**Sí es citable (entra):** resultados publicados —**incluidos papers de simulación**: rangos
medidos, mecanismos, signos, escalas temporales, fórmulas de la fuente. La distinción es
**publicado-y-citable vs implementación de código**, no "simulación sí/no". **Si detectás
contaminación**, sacala de `vault/wiki/` y marcalo en el `log`.

**Punteros a otros repos (prosa no, frontmatter estructural sí):** lo prohibido es el puntero
downstream **en prosa / como motivación** ("para qué sirve en <repo consumidor>") — eso describe al
consumidor y rompe el flujo unidireccional. Los **campos estructurales** de `stars/` —`data_local`,
`methods_applied.ours`— **sí** pueden apuntar afuera: son contrato máquina-legible, no motivación. **Migrando una instancia heredada**:
borrar de notas de método/queries los comentarios "para qué sirve en <downstream>" y la parte
decisión-downstream de las disputas; `data_local`, `methods_applied.ours` y `log.md` se quedan.

### A · Frontmatter obligatorio

Toda nota de `vault/wiki/` lleva frontmatter YAML. Campos comunes: `tags`, `generator`
(`Almagesto v<x>`, provenance — lo estampa `make_notes` desde `lib_config.ALMAGESTO_VERSION`), y
cuando aplique `confidence: high|medium|low`.

⛔ **PROHIBIDO DE MEMORIA, en todo campo que IDENTIFICA algo (#392):** clave sintética, `author`,
`title`, `year`, `doi`, `aliases`, el `value` de una `disputes[].posiciones[]` y el `motivo` que
afirma qué es el paper salen de una fuente **abierta en ese momento** —primera página del PDF
(`pdftotext -f 1 -l 1 <pdf> -`), registro ADS/Crossref por DOI, o el `.bib`/`.xlsx`/`.csv` del
usuario al lado del PDF, que se lee **antes**—, nunca por asociación con el tema. Un campo vacío es
backlog; uno inventado se lee como verdad (medido: 4 de 29 fuentes, seis días, con la planilla al lado).

> **Dónde está el "por qué".** Cada regla de acá lleva su `(#N)` o `(D-N)`: el issue público
> (`github.com/nicklessagus/Almagesto/issues`) tiene el caso que la produjo y la medición;
> `docs/contrato.md` tiene el invariante; `docs/mediciones.md`, la evidencia con su corpus y su
> fecha. Este archivo lleva **la regla y su consecuencia**, que es lo que hay que saber antes de
> escribir una nota. ⛔ **El issue se CREA antes de escribir su número (#292):** el `(#N)` escrito
> antes de que el issue exista se lo lleva el issue siguiente, y la trazabilidad pasa de vacía a
> **mal atribuida** —el caso que la regla de método nº 4 llama peor—; pasó en vivo. La red es
> `tests/test_docs_ejecutables.py::test_todo_numero_de_issue_que_el_repo_cita_existe` contra la
> caché versionada `tools/issues.json` (`python tools/refresh_issues.py` al cerrar cada tanda **del template**; en una instancia rehúsa, #517).

⛔ **Criterio de admisión a ESTE archivo (#465): entra la regla que un agente necesita ANTES de
escribir o correr algo en cualquier sesión de una instancia.** Lo que sólo hace falta al escribir
código del framework va a `docs/desarrollo.md`; el catálogo por categoría, a `docs/lint.md`; la
mecánica de una operación, a su skill. Se inyecta entero en cada sesión, y el ratchet
(`tools/doc-size-ratchet.yaml`) mide el nivel y no la pendiente —medido: 43 subas firmadas y 0
rechazadas en 14 días—, así que **toda suba declara qué sale, o por qué nada puede salir** (`sale:`).

#### A · stars/

Campos: `name, slug, aliases, aliases_descartados, simbad_id, spectral_type, teff_K, dist_pc,
P_rot_days, mass_msun, activity_indicators_expected, planets[], disputes[], data_local,
methods_applied{literature,ours}`. Cada `planets[]` lleva `letter, P_days, K_ms, e, mass_earth,
status` (de ground-truth NEA; `mass_earth` RV-only ≈ $m\sin i$). Los desacuerdos van en `disputes` a
**nivel nota**, no dentro de `planets[]`.

⛔ **Espejo con AUTORIDAD POR CAMPO (#70 + D-1) — cada campo vale lo que dice SU autoridad o NADA.**
`spectral_type` ← **SIMBAD**; `teff_K`, `dist_pc`, `P_rot_days`, `mass_msun` (#272 — es el
factor que convierte $K$ en $m\sin i$, así que sin él la ficha declara un hueco de arbitraje sobre
un valor que su propia autoridad ya tiene) y los cinco campos de cada `planets[]` ← **NEA**
(pscomppars). La cabecera nombra *(sólo en el JSON)* el campo que el frontmatter no publica. Si la autoridad declarada calla, el campo queda `null` **aunque
la otra tenga el dato**: un valor cuya procedencia depende de quién contestó primero no es
auditable. El JSON registra en `_autoridad` quién contestó cada campo y en `_otras_autoridades` lo
que la otra decía y no se adoptó (D-2); el desacuerdo se expresa como `disputes` con `source: nea` /
`source: simbad`. Los `null` de NEA son el caso **normal** (`pl_rvamp` y `pl_orbeccen` faltan
seguido), **no se rellenan con literatura**: un número extraído por un LLM ahí queda indistinguible
del de NEA y borra la distinción auditable↔síntesis que el consumidor usa; además, adoptar un valor
cuando las fuentes discrepan es decidir por quien consume (regla #0). El valor de literatura va **al
cuerpo, citado `[[bibcode]]`**; si discrepa de NEA es una `disputes[]`; si es lectura propia va
marcado **`inferencia`**. Lo vigila el lint, campo por campo.
**Una cota de NEA no es un valor (#638):** con la bandera `<col>lim` ≠ 0 (1 = cota superior, −1 =
inferior) el número no se adopta —el campo queda `null`, también fuera de la elección por
consistencia de `mass_earth`— y se registra en `cotas: {<col>: {valor, lim}}` del planeta o del
host; la cabecera la publica como cota y `nea_diff` ve aparecer o desaparecer la bandera. Lo hace
`_val`, la única lectura de columnas NEA.

**La ficha lo publica arriba**, en el blockquote de cabecera: una línea `> _Ground-truth — …_` con
qué autoridad respondió cada campo, la fecha del snapshot, **qué campos volvieron vacíos** (distinto
de "nadie preguntó", que en el frontmatter se ve igual) y el puntero al JSON. Se estampa sola
(`make_notes.py <slug>`, idempotente) porque **el artefacto es lo que viaja**: una ficha copiada o
leída por un agente llega sin la doc al lado. El blockquote lleva además un **disclaimer ⚠ de
capa-LLM** (la prosa es síntesis a revisar; el frontmatter es auditable) — va en blockquote, así el
lint lo exime del scan de fuga.

El cuerpo trae **`## Inventario por eje`** (el paso de contraste), **`## Huecos`** (qué falta para
que la ficha alcance sola), la sección estampada **`## Indicadores de actividad esperados`** —el
puente al concepto que explica cada uno, resuelto por alias y sin la glosa entre paréntesis (#250)—
y el apéndice **`## Excluidos por el filtro`** (los no-core, top por citas con link a ADS).

⛔ **Un `## Huecos` —de ficha o de concepto— declara su ALCANCE, igual que una hipótesis (D-34,
#342):** `> Alcance <fecha> · temas: […] + estrellas: […] · N papers`, **dentro de la sección**. Un
hueco es una afirmación **negativa** y por construcción no lleva `[[bibcode]]`, así que no la mira
ninguna capa —`verify-citations` va claim↔su fuente y `find-contradictions` claim↔claim, y las dos
parten de una cita—: medido, **6 huecos falsos** en dos temas, los seis cazados de casualidad. El
alcance vuelve *acotada verdadera* una universal falsa, y el lint lo cruza contra el disco.

**Estándar: autosuficiente.** La ficha debe alcanzar por sí sola — un agente que la lee queda
servido **sin abrir ningún paper**: parámetros estelares, inventario de señales RV con $P/K/e/m\sin
i$ y estado, señales disputadas, indicadores esperados, métodos aplicados y huecos. Los
`[[bibcode]]` son **trazabilidad**: si para responder hace falta abrir el paper, eso va a la ficha.

**Regla de poda (paper secundario → ficha sólo si cambia una señal RV).** Un hecho de un paper
tangencial (no discovery, no árbitro, no actividad-$P_{rot}$) entra a la prosa **únicamente si cambia
cómo se lee una señal RV**. Todo lo demás —era instrumental, metodología RV
genérica, dinámica, ausencia de tránsito, debris, astrosismología, habitabilidad— vive en su nota de
paper y se consulta por la tabla `## Papers`. No re-narrar en la ficha lo que ya está en la
extracción.

##### A · Los cuatro roll-ups se ESTAMPAN, no son Dataview (D-10/D-11)

`## Papers`, `## Planetas` y `## Métodos aplicados a esta estrella` los regenera
`python scripts/make_notes.py <slug>` (idempotente, cirugía: no toca la prosa); el lint reporta como
backlog la tabla desactualizada **nombrando los stems**. `## Métodos aplicados a esta estrella` lleva **una fila por MÉTODO** (agrupado por clave
normalizada, con las variantes al lado) y colapsa la cola en un `<details>` que **declara cuántos
quedan adentro** (#273: por par eran 369 filas sobre 291 métodos, el 30 % de una ficha real).
`## Papers` es una tabla materializada —`Bibcode | Año | Relevancia | Origen | Estado`— cuyo
encabezado lleva **los dos números** (universo · sintetizados acá): evita prometer 155 arriba de una
síntesis de 8. El **estado** dice cuán lejos llegó cada paper (`fuera del filtro` → `sin extraer` →
`extraído, no sintetizado` → `sintetizado`, o `sintetizado sin vista del sujeto` si lo cita la prosa
sin una vista fechada para este sujeto, #574; al lado, los declarados `sin vista`, `no sintetizado`,
`en cola del tema` y el `excluido a mano`). En un concepto el roll-up es la **unión** de `methods` y
`thesis_links`, con la columna *Entró por* (D-24: esas dos llaves viven en papers distintos), y
lleva **las mismas dos garantías** (#300): se habían aplicado sólo a `stars/` y el defecto seguía
vivo acá (un concepto cerrado prometía 89 arriba de una síntesis de 30, 57 reclamados sin leer).

⛔ **El cuarto es la MATRIZ método × estrella** (`--restamp-matrix`, #429): fila = método por clave
normalizada, columna = ficha, celda = los `[[bibcode]]` de los papers **de esa estrella** que lo
declaran en `methods`; `—` = *ninguno en este corpus lo declara*, afirmación **negativa**, así que la
sección declara su alcance (D-34). ⚠ **No** espeja `methods_applied.literature` —sin clave de join
con `methods`—: llenarla a mano publicaba **huecos falsos**.

El motivo (#60): un bloque ```dataview``` le muestra a un agente que abre el `.md` **la query, no
sus resultados**, y el plugin ni está versionado. El equivalente determinista parsea el frontmatter
con el mismo parser que el tooling (`lib_config.split_fm`), desde la raíz del repo:

```bash
# papers de una estrella (equivale al roll-up `## Papers`); con `fm.get('methods')` en el print,
# los métodos DE esos papers (no todo paper que use el método)
python -c "import sys,glob;sys.path.insert(0,'scripts');import lib_config as c;[print(f) for f in sorted(glob.glob('vault/wiki/papers/*.md')) if '<nombre>' in (c.split_fm(open(f,encoding='utf-8').read()).get('stars') or [])]"
```

⛔ **No uses `grep`/`awk` sobre el frontmatter para esto.** La lista puede estar en **bloque** (como
la escribe `make_notes` al crear la nota) o en **flow style** (`stars: [tau Cet]`, como la deja
`merge_frontmatter_list` en todo paper retro-linkeado): las dos formas conviven en el mismo corpus y
cualquier patrón textual pierde una de las dos. Además el matcheo textual confunde `GJ 71` con
`GJ 710`, y `split_fm` compara por elemento.

⛔ **El roll-up compara `methods` por CLAVE NORMALIZADA, no por string exacto (#243).** El campo lo
puebla la **extracción** —un LLM por paper, vocabulario abierto—, así que el mismo método llega
escrito de varias maneras (`PCA`/`pca`, `SysRem`/`sysrem`). Comparando el string crudo, un roll-up
**subdeclara su propio universo en silencio**, que es justo lo que D-10 existe para evitar. La clave
es `casefold` + NFKD + `[^a-z0-9]+ → -` (`lib_config.method_key`), compartida por el roll-up y por
el detector del lint —sin ella, `PCA` y `pca` se reportaban como dos deudas distintas—. ⛔ Se
normaliza al **comparar**, nunca al escribir: la grafía que eligió el extractor es información sobre
cómo lo nombra el paper. Los **sinónimos** (`gls` / `periodograma-gls`) **no** se juntan solos: eso
es juicio, a veces son cosas distintas, y va a un backlog que propone y no aplica.

⚠ **El roll-up de métodos linkea `[[método]]` sólo si la nota existe —por stem **o por
`aliases`** del concepto (#245), con la grafía del extractor al lado— y si no, lo estampa como
código.** `methods` lo puebla la extracción (paso 3 de `ingest-star`) y las notas de
`concepts/methods/` las crea **`ingest-theme`**, que es otra operación: con el link incondicional,
seguir `ingest-star` al pie de la letra dejaba decenas de *wikilinks rotos* —bloqueantes— que no se
podían cerrar dentro de la operación que los creó. La señal no se pierde: el lint la reporta como
backlog *«`methods` sin página destino»*, la versión no bloqueante de lo que `thesis_links` sí
bloquea (asimetría real: un `thesis_links` nombra un concepto que `ingest-theme` crea en la misma
operación que lo siembra).

##### A · Disputas (`disputes`, a nivel nota, con posiciones explícitas — #71)

Cuando dos fuentes discrepan sobre el mismo hecho —la **existencia** de una señal o el **valor** de
un parámetro— se taguea, no se sobreescribe. Cada entrada: `field` (`P_rot` para un campo estelar,
`<letra>.<param>` para uno planetario — `b.K`, `b.existence`), `posiciones[]` (**al menos dos**; con
una sola no hay desacuerdo: es una afirmación y va a la prosa citada) y `note` opcional. Cada
posición dice **quién la sostiene**: `{ref: <bibcode>, value: …}` para un paper (el bibcode debe
existir como nota — lo chequea el lint) o `{source: ground_truth, value: …}` cuando NEA arbitra. Ese
marcador distingue *"hay autoridad y dice X"* de *"la bóveda genuinamente no sabe"*. Cuando NEA
arbitra **sigue siendo el valor de verdad** y el frontmatter no se toca (espejo puro, #70).

Vale igual para **conceptos**, donde la disputa es simétrica por definición. Sólo taguear
discrepancias **materiales** (mayores que el error). Reflejar la disputa también en la tabla/prosa.

⚠ **El schema viejo** (`planets[].disputes[]` con `field`/`ref`/`note`/`alt`) tenía el polo de
verdad hardcodeado en la forma: servía para paper↔NEA y **no podía expresar paper↔paper** —el caso
normal cuando NEA calla—, y `P_rot`, que es de la estrella, no tenía dónde colgar. **El lint no lo
lee: lo detecta y bloquea** (`schema_retirado`, #624) — una disputa que el
lector ignora en silencio es peor que un error.

#### A · papers/

Campos: `bibcode, title, first_author, n_authors, year, arxiv_id, doi, bibstem, stars[], facets[],
keywords[], methods[], thesis_links[], role[], relevance, citation_count, pdf, fulltext,
fulltext_source(pdftotext|ocr|web), pdf_source(eprint|ads|publisher|web), pdf_sha, vistas[], versions[],
bibtex, bibtex_source(ads|crossref|datacite|doi|arxiv|venue|institucional), bibtex_url, bibtex_accessed`.

⛔ **El `bibtex` se TRAE de una exportación oficial, nunca se redacta (#397).** La ficha guardaba campos sueltos y no la **referencia**, así que el informe rearmaba la entrada de memoria — y una entrada inventada sale plausible sobre el dato que termina impreso. Lo baja `fetch_bibtex.py` (cierra la cadena) por la cascada **ADS → `doi.org` → arXiv**, y el cuarto caso —un libro, un manual— deja el campo **VACÍO**: un hueco es correcto, una cita inventada no. ⛔ **`venue` es la exportación del SITIO del venue (JMLR, NeurIPS, PMLR), canónica sin DOI ni arXiv (#484): la pega una persona, así que exige `bibtex_url`** y no se re-baja. El lint **bloquea** el `bibtex` sin `bibtex_source` (sin procedencia es un bloque escrito a mano) y reporta el drift frontmatter ↔ exportación.
⛔ **Y el HUECO se declara: `sin_bibtex: <motivo>` + `bibtex_accessed` del intento (#467)**, sexto
campo de la familia de `no_sintetizado`/`pending_motivo`/`sin_conclusiones`/`no_vista`. El motivo se
tiraba por stdout, así que la nota consultada sin exportación oficial se veía **idéntica** a una que
nadie tocó (17 de 272) y el lint daba rc 0: sus dos categorías miran notas que **ya** tienen
`bibtex`. Lo estampa `fetch_bibtex` y **lo borra** al cerrarse el hueco. ⚠ Antes de declararlo
pregunta si el DOI existe, en **dos etapas** (#466): el filtro server-side por autor no puede
repetir el criterio que abajo se compara normalizado —Crossref no pliega la diéresis al buscar y
`method_key` sí al comparar—, y el motivo nombra las etapas en vez de culpar al título.
⛔ **Y se pide en la forma en que se PEGA: un bloque que NO SE PEGA no está cerrado (#471/#473).**
ADS exporta la revista como macro de AASTeX (`journal = {\aap}`, que compila vacío sin
`aas_macros.sty`), así que se pide `journalformat: 3`. ⛔ **Y NO se post-procesa** —una tabla macro
→ nombre sería redactar un campo de la cita—, así que la salida es pedirlo de nuevo, y **cada forma
de no pegarse declara su consecuencia** (`cfg.BIBTEX_NO_PEGABLE`, #473): `pendiente` se re-baja
(macro de revista) · **`descartable` NO se guarda** y la cascada sigue al carril siguiente —el
cascarón sin `author` ni `editor` ni `title` hace que `bibtex` imprima la cita **VACÍA**, y un hueco
declarado lo ve el lint mientras una cita vacía se cuela al PDF— · `residuo` se **nombra** y no se
re-baja (`month=July`, que ningún `.bst` define: re-pedirlo devuelve lo mismo, y llamarlo pendiente
fabrica una deuda que ninguna corrida puede cerrar). #471 lo implementó contra **un** síntoma y por
eso daba por cerrado el carril Crossref; medido compilando el `.bib` de una bóveda real: 0
`Undefined control sequence` y todavía **13 warnings + 2 errores**. ⚠ La **clave de cita repetida**
entre dos notas se **nombra y no se toca** (backlog): el contrato ya dice «pegable cambiando sólo la
clave», pero `bibtex` saltea la segunda **en silencio** (257 `\bibitem` sobre 259).

⛔ **Toda nota de paper pertenece a alguna ENTIDAD (D-23).** Al menos uno de `stars`,
`thesis_links` o `methods` tiene que estar poblado. Sin ninguno de los tres el paper no entra en
ningún roll-up y no lo alcanza ninguna ficha ni concepto: es extracción ya pagada que se vuelve
invisible — y no es lo mismo que una nota **huérfana**, donde basta un link entrante para tapar el
hueco. Es **bloqueante** (INV-94), y la salida es poblar el campo, no borrar la nota. ⚠ Cuando
`entity.py delete` deja un paper sin destino **avisa y no borra**: la decisión sobre una extracción
cara es del usuario.

##### A · La extracción es una lectura CON LENTE, y la nota declara cuál se hizo: `vistas[]` (#188)

El prompt del fan-out nunca pregunta *«¿qué dice este paper?»* sino *«¿qué dice **sobre
{sujeto}**?»* — pero la nota es **una por bibcode**. Con una sola sección sin scope, **el silencio
de la nota sobre un eje es indistinguible de «se miró y no hay nada»**. Cada entrada de `vistas[]`:
`sujeto` (el mismo nombre que usan `stars[]`/`thesis_links[]` — es lo que hace comparables reclamo y
lectura), `tipo` (vocabulario **cerrado** `star | theme`, declarado y no derivado, para que el lint
cace el typo), `fecha`, `txt` (de qué copia del `.txt` salió), `lente` (las facetas vigentes al
leer) y `fuente`. La sección del cuerpo es `## Vista — <sujeto>` y **no** es estampada: es
exactamente lo que `verify-citations` contrasta contra la fuente. El lint **bloquea** la
incoherencia en los dos sentidos (vista declarada sin su sección; sección sin declarar) y el schema
viejo (`## Extracción (LLM)` sin `vistas[]`). **Forma dura como `extra_core`** (D-58): el escalar y
la lista de strings bloquean.

⛔ **`txt` se cruza contra el DISCO al estamparse (#230).** Un ancla que apunta a la nada no ancla.
La asimetría con `fuente: pdf` es deliberada: aquélla **rechaza** la extracción, ésta **degrada
declarando** — si el `.txt` vive bajo otro slug se apunta ahí; si no existe **la clave no se
escribe** (*no consta*, nunca un puntero falso): desde #205 una vista puede legítimamente no tener
`.txt`.

⛔ **`fuente` dice DE QUÉ se construyó: `pdf` | `abstract` (#207).** Un paper sin PDF **no es
inextraíble** —ADS, OpenAlex y arXiv devuelven el abstract—; lo que no puede pasar es que una
lectura de ocho líneas quede indistinguible de haber leído el paper, y encima el abstract es donde
la fuente afirma **de más**. Lo **declara el extractor** y el **cosechador lo cruza contra el
disco**: `fuente: pdf` sin PDF **rechaza la extracción entera**. Ausente = *no consta*, backlog;
`fuente: abstract` también, pero ahí el pedido es **conseguir el PDF**.

⛔ **La `fecha` es lo que dice que la lectura OCURRIÓ.** El stub nace con la vista de su sujeto y
**sin** fecha (*no consta*), así la nota es coherente desde el minuto cero y el lint reporta la vista
sin fecha como backlog. La estampa el **cosechador** (`harvest_views.py <slug> [--theme]`), que
además mergea `methods`/`thesis_links`/`role` add-only, escribe la sección mientras siga siendo la
plantilla del stub —prosa redactada no se pisa sin `--force`— y **trae el `.txt` al slug del sujeto**
(D-18), sin lo cual la vista de un paper retro-tagueado no es ejecutable.

⛔ **Las `salvedades` sobre el ARTEFACTO se chequean con un script, o se publican marcadas NO
VERIFICADAS (#213).** *«El `.txt` perdió este símbolo»* no lleva `[[bibcode]]` —es sobre el archivo,
no sobre el paper—, así que `verify-citations` la deja afuera **por construcción**. Dos mitades:

- La salvedad **decidible sobre un archivo** se emite **estructurada**, con vocabulario cerrado
  (`lib_config.SALVEDAD_TIPOS`: `txt_pierde` + `cadena`, `pdf_paginas` + `n`, **`pdf_leido` +
  `documento`** —#452, con `bibcode` opcional si habla del PDF de OTRA fuente— y **`nota_estado` +
  `literal` + `presente`**, la que predica sobre LA NOTA —#497—), y la chequea el
  **cosechador** con `grep` o `pdfinfo` — máquina, no LLM. La **falsa NO se publica** y el cosechador
  la grita con su archivo; ⚠ pero **no tira la extracción** (a diferencia de #207: aquello es una
  contradicción sobre *qué se abrió*). El chequeo que **no pudo correr** sale **no evaluable con su
  motivo**, nunca «verificada» (D-43).
- Todo lo demás se publica en su **propio bloque**, marcado *«⚠ NO VERIFICADAS — juicio del
  extractor»*: publicarlo al mismo nivel visual que una fila chequeada es lo que dejó leer un
  defecto inventado como un hecho medido.

⛔ **`pdf_leido` son DOS EJES (#456): `documento` = qué hay en disco (lo verifican los tres
testigos) y `leido` = de qué se construyó la VISTA** (opcional, mismo vocabulario; su testigo es la
firma `pdf_reemplazo`, #441). Normalmente coinciden; en un PDF **reemplazado** no, y con un solo eje
**no había valor correcto** —medido, 27 salvedades cuyo campo diría `publisher` y cuya evidencia dice
*preprint*, y declarar `eprint` hacía que el chequeo la rechazara—. Con los dos, el chequeo dice lo
que `_paginacion` (#436) ya marca del otro lado: **la vista es anterior al reemplazo, sus
localizadores son del documento viejo.**

⛔ **Y la que dice QUÉ DOCUMENTO hay en disco se cruza contra el disco (#449).** *«El PDF en disco
es el PREPRINT»* es la salvedad más decidible que hay —la marca de arXiv del `.txt`, la firma
`pdf_reemplazo` y `pdf_source` son **tres** testigos máquina-legibles— y quedó en prosa libre, así
que sobrevivió al reemplazo que cambió los tres: medido, **43 salvedades en 31 notas** afirmando el
preprint sobre la copia del editor, con `lint` rc 0, `contrast --validar` rc 0 y 0 pares
vencidos. Lo levanta el lint (backlog: cuál mitad está mal lo decide quien lea — en el caso 44 era
el **campo**) y `replace_pdf` **avisa al firmar** cuántas líneas quedaron diciendo preprint, con el
`grep` listo. ⚠ Avisa y **no reescribe**: la línea conserva el hecho verdadero (*«esta vista se
leyó del preprint …»*). ⛔ **El ancla es el DOCUMENTO, no la palabra:** `\bdisco\b` + `publicado`
sueltos miden vocabulario de dominio (disco de debris, disco delgado de la Galaxia, «valores
publicados») y dieron **5 hallazgos con precisión 0/5** sobre 268 notas; la frase tiene que predicar
sobre el archivo, y el frontmatter, las `SECCIONES_ESTAMPADAS` (#214) y el bloque que nombra otro
`[[bibcode]]` —habla del PDF de otro paper— quedan afuera. La unidad es el **bloque** (#224): en el
peor de los cinco la negación vivía en las líneas vecinas. ⛔ **Y la salida es emitirla
ESTRUCTURADA (`pdf_leido`, #452):** la prosa obliga a este detector a **adivinar de quién habla la
oración** —el falso positivo nº 4 era verdadero y sobre el PDF de otro bibcode—, y adivinar un
apellido ajeno cambiaría estos falsos por otros. Estructurada, el bibcode va adentro, la deciden los
mismos tres testigos y la falsa **no se publica**; la categoría del lint queda como **residuo**: lo
que no se pudo estructurar. Propuesta lista para pegar:
`harvest_views.py <slug> --propose-pdf-leido` — **propone y no escribe** (la extracción es versionada
y no regenerable, #311), y entre `publisher` y `ads` **no elige** (#296). ⛔ **La clase la decide la
CLÁUSULA que el ancla matcheó** —el bloque sigue siendo la unidad de la *negación vecina* (#224), no
del vocabulario: medido, la decidía una mención de la paginación de la revista 300 caracteres más
adelante—, **la negación es simétrica** (sin su gemela del lado publicado, la salvedad del
manuscrito del autor se **invertía** y la forma más común del corpus —«es el PREPRINT …, no la
versión publicada»— se perdía: **47 de 51**), **`web` es una clase** (ningún testigo lo decide, y
llamarlo *publicado* era la inversión) y el proponente **cruza el disco antes de proponer** y
**saltea la nota sin PDF**: el JSON es inmutable (#311), así que puede ser anterior a un
`replace_pdf` y entonces el hallazgo útil es *«la salvedad quedó vieja»*, no una entrada que el
propio chequeo rechaza. ⛔ **Y cobrarla NO re-cosecha la vista:
`harvest_views.py <slug> --restamp-salvedades [--paper <bib>] [--dry-run]` (#453)** — toda sección
estampada desde un artefacto tiene su re-estampado **acotado**, y ésta era la excepción: la única
salida era `--force`, que **re-fecha la lectura** (medido: `fecha` y `lente` de una vista del
2026-08-31 reescritas a la de hoy sobre una lectura que no volvió a ocurrir — INV-146 roto del otro
lado, #395). No toca `vistas[]` ni la prosa; el bloque con prosa ajena se **rehúsa** en vez de
pisarse. ⚠ La salvedad estructurada lleva **`evidencia`**: lo que el lector vio (*«marca de agua en
el margen de la p. 1»*) no lo re-deriva el chequeo —re-deriva el veredicto— y el JSON es el registro
de esa lectura (#311). ⛔ **Y CRUZA EL DISCO antes de escribir:** la guarda miraba la *forma* del
bloque y no su *contenido*, así que la prosa corregida a mano adentro le era invisible — y el JSON
es inmutable (#311), o sea que puede ser **más viejo que la nota**: medido, un barrido de 144 notas
dejó **27 afirmando lo que sus propios testigos desmienten** (la corrección de #449 revertida) y
**50 `⚙ verificada` desaparecidas** sin que nada lo dijera. Hoy rehúsa la nota nombrándola, avisa
la chequeada que dejó de serlo y **migra** el bloque pelado pre-#213 en vez de agregar el marcado
abajo (medido: **25 notas duplicadas**, con el lint en lockstep — *«sin la marca»* 25→0 y *«párrafo
duplicado»* 0→25). ⛔ **Y la regla que de verdad la protege es ESTRUCTURAL y SIMÉTRICA: una
salvedad en prosa ya escrita NO SE PIERDE** —agregar pasa; reescribirla y **borrarla** se rehúsan;
borrar una `⚙ verificada` pasa avisando. **Y lo rehusado es sólo la prosa (#642):** el bloque `⚙` se re-deriva del disco y se refresca igual, con la prosa de la nota verbatim (lo declara: *«sólo el bloque `⚙`»*); `replace_pdf` imprime el comando al firmar. La escotilla que mantiene vivo el cobro de #452: el bullet
que se va porque se **estructuró** no es un borrado (su texto sigue en la nota, en `evidencia`)—, porque aquel cruce comparte **ancla** con el detector de #449 y por lo tanto sólo
mira las frases que ese detector sabe mirar: la corrección real se redacta *«esta vista se leyó
del…»*, que no ancla, así que pasaba limpia y el texto falso quedaba **invisible**. Medido: **28
salvedades reescritas** en un barrido de 65 notas —22 correcciones y una **cita textual** cambiada
por otra que la fuente no dice, que no caza ninguna capa porque una salvedad no lleva `[[bibcode]]`
(#213)—; la regla deja pasar 43 de 65.

⛔ **La lectura puede RETRACTAR el reclamo que la trajo: `refuta: [<sujeto>]` (#212).** Es el único
canal en esa dirección: `stars`/`thesis_links` se siembran **antes** de leer y `harvest_views` mergea
**add-only**, así que un reclamo falso era **infalsificable por la lectura** (el caso típico es la
**polisemia**). ⛔ El cosechador **registra y propone, no aplica**: deja el `refuta` en la vista e
imprime el `--drop-core` con su motivo, porque borrar el reclamo sería un LLM editando curación en
silencio y porque la decisión es del **par (paper, sujeto)**. El lint lo reporta como **backlog**; el
add-only **no se afloja**.

⛔ **Una SEGUNDA lectura del mismo sujeto con otra lente CONVIVE: `enfasis` (#239), y se PIDE con
`extraction_prompt.py … --enfasis "<lente>" [--ejes a,b]` (#308)** —el prompt manda leer primero la
vista anterior para no re-narrarla, y **rehúsa** si `(sujeto, enfasis)` ya tiene lectura—. La
identidad de una vista es el par `(sujeto, enfasis)` y su sección es `### Lente — <énfasis>` **dentro** de la
`## Vista` del sujeto —partir el encabezado no serviría: `section_start` recorta el sufijo que
arranca con puntuación (AUD-178) y las dos colapsarían—. El cosechador **rehúsa** cambiar un valor
ya escrito bajo la misma clave: completa lo que falta, o manda declarar la lente. **Pero re-cosechar
la MISMA lectura es «sin cambios» (#567):** no compara lo que él mismo fabrica al correr —`fecha`
(el día de la cosecha; sólo `--force` la re-escribe, #395) y la `lente` recalculada cuando el JSON
no declara una— ni un `txt` que nombra otro slug con el mismo `.txt` byte a byte; y trae el `.txt`
al sujeto **antes** de resolver `txt`. ⛔ **Y su extracción va a
`<bibcode>__<lente>.json` (#371):** al canónico pisaba, en silencio, un artefacto versionado y **no
regenerable** (#311).

⛔ **La sección de una vista SIN LEER es una LÍNEA DE ESTADO, no un prompt (#398).** Hasta 1.211.0
el stub estampaba las instrucciones al extractor en el cuerpo de **toda** nota de paper, como
marcador de posición para que el chequeo `vistas[]` ↔ cuerpo cerrara: no las lee nadie —el prompt
vive en `extraction_prompt`— y mientras la lectura no ocurre la nota publica un **pedido como si
fuera contenido** (medido: 47 notas, 46 bajo `no_vista`). Hoy dice *«reclamado, sin leer»* o *«no
leído desde X (fecha): motivo»*, que es lo que antes había que reconstruir leyendo el `log`.

⛔ **`vistas[]` la escribe SÓLO la lectura, nunca el retro-link.** Es lo que mantiene a
`stars`/`thesis_links`/`methods` como **reclamos** (`make_notes` los mergea add-only sin leer nada) y
a `vistas[]` como **lecturas**. Un reclamo sin vista es backlog y se cierra de dos maneras: haciendo
la vista, o declarándola `no_vista: [{sujeto, motivo}]` cuando ese sujeto sólo aporta al roll-up —
vale en **las cuatro** redes que cuentan la nota (#268), con estado propio: `sin vista (declarado)`,
que no es `sin extraer`. **La cita le gana a la escotilla (#574):** si la nota del sujeto cita el
paper, el roll-up dice `sintetizado sin vista del sujeto` (o `sintetizado`, con la vista fechada). **Motivo obligatorio y por sujeto**: un paper que tres sujetos reclaman se
saltea por motivos distintos en cada uno. Qué cuenta como reclamo: `stars` y `thesis_links` siempre;
`methods` **sólo si ese nombre es un tema declarado** —lo puebla la extracción, así que es producto
de la lectura—.

⛔ **Sacar `pending_source` no puede romper el frontmatter (#244).** El borrado de una clave es
**una sola función**: filtrar por `startswith` se lleva la primera línea de un escalar multilínea y
deja huérfanas las de continuación, el YAML deja de parsear y la nota evade **todos** los chequeos de
su tipo (y no es raro: `pending_motivo` es texto libre). La red es la de #222: se re-parsea y **no se
escribe** si dejó de parsear.

##### A · Identidad: el `doi`/`arxiv_id`, no el bibcode (D-19)

El preprint y el publicado son bibcodes distintos del **mismo** paper: dos notas ahí son doble
conteo, dos fuentes donde hay una, y un falso positivo permanente de #75. Hay **una sola nota
canónica** y los bibcodes viejos viven en `versions[]`; el lint bloquea el duplicado y `make_notes`
**rehúsa crear** la segunda nota.

⛔ **Un bibcode listado en `versions[]` que TIENE su propia nota BLOQUEA (#229).** La exención por
alias es incondicional: listarlo ahí lo saca de los **dos** chequeos de identidad. O es un alias (y
**no debe haber nota**) o es otro trabajo (y **no va en `versions[]`**); *«mismo programa,
resultados distintos»* se declara en **prosa o en `salvedades`**.

⚠ **Y el bibcode que `versions[]` declara como alias NO se vuelve a bajar** (D-19): es el mismo
trabajo, ya está en disco bajo el canónico. Sin esa guarda, la corrida siguiente a un renombre lo
re-baja y el par PDF+`.txt` queda como artefacto colgado **para siempre** —no tiene nota, y #229
impide que la tenga—. Lo filtran los dos fetchers, junto con los descartes de curación.

El ciclo se resuelve con `python scripts/make_notes.py --rename-paper VIEJO NUEVO`, que mueve la
nota y sus artefactos (`raw/pdfs/`, `raw/fulltext/` **y la extracción de `raw/extraccion/<slug>/`**
— #228/#374: la identidad de una extracción es el `bibcode` **de adentro**, con UNA función para
sus tres lectores, así que dejarla bajo el bibcode viejo hace que el cosechador saltee la nota
**para siempre**, y una extracción no se regenera sin re-pagar el paso más caro), **re-estampa la cabecera y re-apunta `pdf:`/`fulltext:` por verdad de disco (#356)**, deja `bibstem` en `null`
—es verdad de catálogo y el renombre no tiene catálogo—, agrega el alias —con `--fix-key` no: la clave vieja era ERRÓNEA, no un alias, y el rastro va al
`log` (#355)— y **reescribe los wikilinks de toda la bóveda**. Alcance declarado: `vault/`.

⛔ **El duplicado SIN `doi` ni `arxiv_id` lo reporta otra categoría (#216, backlog).** La clase de
fuentes donde el problema es **más** probable es la que no tiene identificador —resúmenes de
congreso, tesis, material pre-DOI—, así que `identidad()` devuelve claves distintas y el detector
bloqueante no lo ve. La señal es el **`## Abstract` verbatim** normalizado y comparado por su
**arranque**. ⛔ **NO se deduplica por título** (medido en `openalex.py`: peor que el problema), y
**reporta, no fusiona**: *«mismo trabajo en dos congresos»* vs *«dos etapas con resultados
distintos»* es una distinción real. La salida es `--rename-paper` + `versions[]`, o `--drop-core`.

##### A · `data_availability` — dónde están los DATOS del paper (#424)

⛔ **El puntero público a los datos que publicó un paper vive en SU nota**, como
`data_availability: [{doi|url, que, localizador}]`, y la ficha lo agrega en la sección estampada
`## Datos públicos`. Es un hecho **que el paper afirma** —su sección *Data availability*, o la nota
al pie de la tabla—, así que es citable con página y `verify-citations` lo chequea como cualquier
otra afirmación; el lint reporta como backlog la entrada incompleta (sin `doi|url` no hay qué
seguir, sin `que` es un link y no un dato, sin `localizador` no se puede chequear contra la fuente).
⚠ Es lo **contrario** de `data_local`, que es ruta machine-local y no viaja. Y existe porque
arreglar #421 abre el hueco: con el catálogo VizieR fuera del core —que es lo correcto, es la tabla
y no un paper— el puntero desaparece del corpus, y hasta entonces estaba ahí **por accidente**.
⛔ La bóveda **no baja ni guarda** los datos (regla #0): lo que entra es el puntero citado.

##### A · Los dos artefactos y sus dos `*_source`

`pdf` es **lo que se lee** (extracción y verificación) y `fulltext` el **índice de búsqueda** del
corpus (`grep`), con los roles que fijó #205. Los estampan por **verdad de disco** —`fulltext` lo
cierra `extract_fulltext` (`stamp_fulltext`) y `pdf` su gemelo `stamp_pdf` desde `fetch_pdf` y
`--restamp-pdf-links` (#304: el campo se escribía sólo al crear el stub, así que el PDF que aparece
después —el rescate manual, cerrar un `pending`— no se linkeaba **nunca**)—, con `null` si no hay
archivo.

⛔ **Los dos `*_source` NO se comportan igual cuando el archivo desaparece (#230).**
`fulltext_source` describe **cómo se extrajo un archivo**, así que se limpia con él (el lint marca
como backlog el par `fulltext: null` + `fulltext_source: <valor>`). **`pdf_source` sobrevive**, a
propósito: no describe el archivo sino la **procedencia de la lectura que ocurrió** —una nota cuelga
su salvedad de `pdf_source: eprint` para decir que sus citas son contra el preprint—, así que
borrarlo destruiría la salvedad junto con el archivo. El par `pdf: null` + `pdf_source: <valor>`
**no es hallazgo**. ⛔ **El REEMPLAZO del PDF sí (#383):** `stamp_pdf` guarda `pdf_sha`, y si el
archivo cambió deja `pdf_source`/`eprint_version` en `null`; editor + `eprint_version` bloquea.
⛔ **Y lo que `replace_pdf` FIRMA no lo revierte `build/` (#446):** la precedencia de `pdf_source`
es marca de arXiv → **`pdf_reemplazo`** (si su `pdf_sha` es el del PDF en disco) → `sources:` →
`build/`. El registro del fetcher describe la **primera** descarga y nadie lo actualiza; medido, 9
notas firmadas `publisher` volvieron a `eprint` en una sesión. Y `extract_fulltext --bibcode`
re-estampa **sólo** las notas cuyo `.txt` tocó.

Cuando un paper vive bajo **varios slugs** el campo es **estable**: la copia ya estampada se mantiene
salvo que llegue una de **mejor calidad** (`pdftotext`/`web` > `ocr`); no se repunta al slug que
corrió último (idempotente, sin ruido de diff). Un puntero que **ya no resuelve** sí se repunta: una
nota que apunta a un archivo que no está afirma algo falso sobre el disco (#217/#304).

⛔ **Los dos son vocabulario CERRADO y el lint los BLOQUEA (#296)** —`pdf_source: eprint|ads|
publisher|web`, `fulltext_source: pdftotext|ocr|web`, con `null`/ausente = **desconocido**—: no es
cosmético, porque el campo **decide lecturas** —`eprint` dice que las citas son contra el
preprint— y un valor fuera de vocabulario cae por el `else` de todo `== "eprint"` **en silencio**.
⚠ Ese `else` **ya no exime** del chequeo de cita textual (#275/#363). Medido: 2 de 138 notas llevaban **prosa** en el campo
—una, información de adquisición legítima que terminó ahí porque el schema no tenía dónde ponerla—.
La salida pasa el valor a `null` y **mueve** la prosa (a `pending_motivo` o a `salvedades`), no la
tira (el migrador vive en el tag `v1.411.3`, #624).

**`fulltext_source` vs `pdf_source` (#57):** el primero dice **cómo se extrajo** el texto, el segundo
**de qué documento salió** — `eprint` (arXiv: puede ser un **v1 pre-referato**, con `eprint_version`
cuando se conoce), `ads` (escaneo alojado por ADS), `publisher`, `web` (snapshot), o `null` =
**desconocido** (que **no** es "publicado"). Manda la verdad de disco: la marca que arXiv estampa en
cada página es visible en el `.txt`, por eso se detecta retroactivamente re-corriendo
`extract_fulltext` sin re-bajar nada; si no hay marca, vale la rama que registró el fetcher. Esa
misma re-corrida es el **backfill de la marca de garble**: el chequeo que estampa `fulltext_source:
ocr` sobre un PDF **ya OCReado por el editor** sólo corría al extraer. Importa porque
`verify-citations` promete que la cita textual son las palabras reales del paper: con `eprint`, una
discrepancia numérica contra un valor publicado es candidata a **diferencia de versión** y NO se
"corrige" la nota hacia el preprint.

⚠ **`symbols_lost` y `fulltext_layout` se RETIRARON en 1.71.0 (#205).** Existían para decidir si el
extractor leía el `.txt` o el PDF, y esa decisión ya no se toma: la fuente es el PDF. Ninguno de los
dos discriminaba (#193, #194). El lint **bloquea** la nota que los
lleve (`schema_retirado`). Lo que sobrevive es un hecho: **`Read` rasteriza el PDF, así que el
modelo *ve* la fórmula** — es cuestión de **modalidad, no de modelo**.

##### A · `keywords` (D-17)

Son las del catálogo (ADS ya las devuelve). No son decorativas: la lente matchea sobre **título +
abstract + keywords**, así que sin ellas re-clasificar desde la nota daría un veredicto distinto del
que dio el ingest — un diff inventado. Son lo que hace posible el **diff de lente offline** (D-49),
o sea auditar si el corpus sigue clasificado con la regla vigente **sin `build/`**, que es scratch
gitignored y no viaja. Backfill: `make_notes.py --restamp-keywords`.

##### A · `role` — qué TIPO de aporte es el paper (#73)

`fundacional` (introduce el método, mecanismo o formalismo — la fuente de la ecuación), `aplicacion`
(lo instancia en un caso: una estrella, un dataset) o `arbitro` (reanaliza y **resuelve** —o
reabre— una tensión previa sobre el mismo hecho). Uno o varios; lo puebla la **extracción**, no la
selección (`classify()` es regex sobre título+abstract+keywords y clasifica **tema**, no rol).

Es distinto de la **postura** respecto de una tesis, que desde D-21 **no vive en el paper**: vive en
la tabla de evidencia de la hipótesis, porque depende de la tesis y un paper puede tocar varias.

Sin `role`, *"contrastar dos papers" no está definido*: fundacional↔fundacional compara supuestos
y derivaciones; aplicación↔aplicación pregunta si replica y **en qué régimen**;
**fundacional↔aplicación NO es contraste, es instanciación** —tratarlo como desacuerdo **fabrica
disputas falsas**—; el `arbitro` resuelve, no promedia. Vocabulario **cerrado** y bloqueante: un
typo deja el campo mudo para la única operación que existe para consumirlo. Es agudo en temas de
**método**, donde fundamentos y aplicaciones conviven en el mismo concepto por diseño.

##### A · El aviso de capa LLM y las cuatro secciones de lectura (#124, #247)

⛔ **La nota de paper lleva el AVISO DE CAPA LLM (#247), y nombra las tres capas por separado:** lo
**auditable** (`## Abstract` verbatim + frontmatter de catálogo), la **traducción** (ayuda de
lectura, **nunca fuente de la que citar**: si citás, citás el original con su página) y la
**síntesis lenteada** (la vista). Era la única de las tres clases de nota sin él y es justamente la
que más contenido generado tiene. Backfill: `--restamp-headers`.

⛔ **`## Abstract` va en TODA nota de paper, verbatim (#124).** Es la capa **auditable** del cuerpo
—copia de catálogo, no síntesis— y `classify_offline` la lee para re-clasificar sin `build/` (D-49).
Los tres backends la devuelven: ADS en `abstract`, arXiv en el `summary`, OpenAlex como índice
invertido que `openalex._abstract` rearma. Pesa más desde #205: con el PDF como única fuente de
lectura, en un `pending_source` el abstract es **todo** lo que la nota tiene, y puede alcanzar. ⚠ Y
es justo donde la fuente afirma **de más**: una vista construida desde ahí se declara
`fuente: abstract` (#207). ⛔ **Y se llena desde el CATÁLOGO, no sólo desde el PDF (#413):**
`make_notes.py --fill-abstracts` (OpenAlex por `doi`). Para una nota `pending_source` es el **único**
camino —sin PDF no hay extracción que la complete—, o sea que el placeholder era permanente justo en
la población donde el abstract es todo lo que hay (medido: 29 con placeholder, 10 recuperables).
⛔ Reemplaza **el placeholder, nunca el encabezado** (#417: 9 de 9 notas llenadas pasaron a violar el
bloqueante de arriba), y respeta **`sin_abstract_motivo`** —el simétrico de `sin_conclusiones`: un
capítulo que arranca en «1. Introduction» **no tiene** abstract, y el catálogo devuelve igual el
arranque de la introducción para ese DOI—. Con `sin_abstract: true` (historia: así se
**clasificó**, AUD-203, no se toca) la copia lleva **después** la línea que lo explica
(`cfg.catalog_abstract`, #639; también `triage.py --promote-source`).

⛔ **Y la nota lleva tres AYUDAS DE LECTURA (#124): `## Traducción del abstract`, `## Conclusiones` y
`## Traducción de las conclusiones`.** La **vista** es lenteada —dice qué aporta el paper *a ese
sujeto*—; las conclusiones son lo que el paper afirma **sin lente**, así que no son redundantes: son
lo que hace barata una **segunda vista** cuando otro sujeto reclama el mismo paper, y desde #205
abrir el PDF es lo caro. Las estampa el cosechador desde el JSON de extracción, van **antes** de la
vista, y **la traducción va al lado del original, nunca en su lugar**.

⛔ **Una por nota, lecturas varias: la sección ya escrita no se pisa (#569).** El mismo paper se lee
desde varios temas y lentes, y cada JSON trae su propia transcripción; reemplazar en cada cosecha
hacía ganar al último JSON cosechado (medido: re-cosechar cuatro temas sin lecturas nuevas degradó 17
notas, unas `## Conclusiones` de 45 líneas a 11). El cosechador **completa** la que falta, avisa la
que difiere y sólo reemplaza con `--paper <bib> --force`. El `## Abstract` con placeholder sigue su
propia guarda (#413).

⚠ **Las traducciones se llaman `## Traducción …`, con el nombre COMPLETO — no `## Abstract (es)`.**
Ese nombre volvía a `## Abstract` un **prefijo** del suyo, y `section_start` tolera a propósito un
sufijo que arranca con puntuación (lo necesita para `## Vista — X (2026-08-27)`): con sólo la
traducción en la nota, el guard del verbatim la daba por el original y **no lo estampaba nunca**. Es
la trampa de prefijo de #176 en el vocabulario propio del framework — se saca renombrando, no
aflojando el cortador.

⚠ La **sección** la escriben los dos raíles al crear —con `_(no disponible)_` si no hay copia de
catálogo— y el cosechador la **completa** sin pisar un verbatim ya puesto (#124/#277; el stub off-ADS
no la escribía **nunca**: 39 de 138 notas de una bóveda real sin ella). Backfill:
`make_notes.py --restamp-abstracts`; el lint la **bloquea**.

⚠ **Documento largo (`unidad_cita: pagina`): sin conclusiones** — igual que la fuente leída sólo del
abstract (#207), y la que no tiene esa sección se declara `sin_conclusiones: <motivo>` (#277): un
libro no la tiene, y transcribir algo que no existe fabrica contenido. Exclusión **estructural**, no
umbral de largo.

⚠ **Cómo se leen las conclusiones, y por qué es un método:** el extractor empieza por ahí, saca los
**ejes** que el trabajo dice aportar y los **chequea contra el cuerpo** — es donde vive el *afirmar
de más*. Si el cuerpo dice menos, es un hallazgo sobre la **fuente** y va a `salvedades`.

⛔ Las cuatro secciones están en `SECCIONES_ESTAMPADAS`, así que `verify-citations` **no las mira**:
una traducción no es una afirmación de la bóveda. La red está aguas abajo —lo que de acá llegue a una
**ficha** sí se verifica contra el PDF—: **son ayuda de lectura, nunca fuente de la que citar.**

##### A · Notas off-ADS y fuentes largas

⛔ **Y el item de `sources:` —y el de `extra_core` (#479)— declara `pdf_source` (#415), el único
campo del schema que DECIDE LECTURAS.** Para un PDF que trajo el usuario no corre ningún fetcher ni
hay marca de arXiv, así que el campo quedaba `null` = *desconocido* para siempre (medido: 59 de 254
notas con PDF; 22 por `extra_core`). Precedencia: marca de arXiv → **lo declarado** → `build/` —
entre una declaración versionada y un archivo gitignored que no viaja, manda la que viaja. Vocabulario
cerrado (#296): el valor fuera de lista se avisa y **no se escribe**; el lint lista el `null` por carril.

En notas **off-ADS** el schema suma `source_url` (URL de la fuente web; `null` si es PDF local),
`accessed` (la cita "Retrieved <fecha>") y, si la fuente no se pudo conseguir, `pending_source:
paywall|scan|unextractable|adquisicion` (el lint la lista como precondición).

⛔ **`pending` es vocabulario CERRADO y lleva `pending_motivo` obligatorio (#80).** Los tres valores
históricos describen **por qué falló** la adquisición o la extracción; **`adquisicion`** describe
otra cosa —un libro que el usuario va a conseguir **no falló**, tiene otra latencia— y entraba
forzado como `paywall`, perdiendo el motivo real. El motivo es obligatorio por el mismo argumento
que el `--reason` del triage: en seis meses sirve el motivo, no la categoría. Un typo entraba mudo:
hoy la cadena aborta y el lint lo nombra.

⛔ **Una fuente LARGA declara cómo se la cita y qué parte entró (#80):** `unidad_cita:
linea|pagina|seccion` (default `linea`) y **`alcance`** (qué entró; obligatorio si la unidad no es
la línea), **en `sources:` o en `extra_core` (#382)**. Un libro rompe dos supuestos de
`verify-citations`: el fan-out asume un `.txt` que se lee **entero** —700 páginas lo revientan— y
«línea 18443» no es referencia utilizable; y casi nunca entra entero, lo que choca con el chequeo
de **completitud**, que sin `alcance` no distingue un recorte deliberado de una omisión. Eje
distinto del `txt:`/`pdf:` de #117: aquél, qué **archivo** se leyó; éste, **cómo se apunta**.

⛔ **Y se RE-SINCRONIZAN: la autoridad es la config (#312).** Viajan al stub al crearlo y se
congelaban ahí, así que ampliar el `alcance` dejaba la nota afirmando que ese material *no entra*
mientras lo publicaba en su vista (medido: 2 libros, 37 valores). El chequeo de completitud compara
contra el de la nota, o sea que un alcance viejo lo deja con información **falsa**, no sin
información: `make_notes.py --restamp-alcance`, y el lint reporta el desfasaje.

⛔ **Y los dos campos LLEGAN AL EXTRACTOR (#241).** `extraction_prompt` **ramifica por
`unidad_cita`**: para una fuente larga manda empezar por el **índice**, pega el **`alcance` declarado
textual** —sin ampliarlo solo: si lo que el sujeto necesita está afuera, se extrae lo que hay dentro
y **se declara en `salvedades`**—, recuerda que `conclusiones` va **vacío** y que se cita **por
página**. Sin `alcance` el prompt lo **dice** (*«NO DECLARADO»*) en vez de callar.

#### A · concepts/

Las áreas son **abiertas** — cualquiera según el foco de la bóveda; `concept_areas` en
`vault/config/objective.yaml` es sólo referencia para el typo-check, con `methods`/`hypotheses`
reservadas. Ésas son las dos que el framework distingue de verdad; cualquier otra que declares es
**archivado**: ningún chequeo se ramifica por el área (#246).

Campos: `name`, **`aliases`** (sinónimos EN+ES — p. ej. `[chromatic index, índice cromático,
RV-color]` — para que la ficha se encuentre por `grep` desde **cualquier término**, no sólo el
canónico; espeja `aliases` de `stars/`), **`disputes[]`** (mismo schema de posiciones explícitas que
en `stars/`, #71 — acá la disputa es simétrica por definición), `tags`, `confidence`. El cuerpo trae
`## Síntesis`, `## Inventario por eje`, **`## Régimen de validez`**, `## Huecos` y el apéndice
`## Excluidos por el filtro`.

**Régimen de validez (#74) — sólo en conceptos.** Acá no hay ground-truth ni árbitro externo, y el
eje de contraste **no es el mismo que en una estrella**: allá comparás el mismo número medido dos
veces; en un método, dos papers pueden decir cosas distintas y **estar los dos bien**, porque valen
bajo condiciones distintas (SNR, muestreo, tamaño de muestra, definición del observable). Por eso el
modo de falla dominante en un concepto **no** es "dos números no coinciden" sino **generalizar de
más**: el paper afirma X bajo condiciones C y el concepto afirma X pelado. La unidad de síntesis no
es `(campo, valor, fuente)` sino **`(afirmación, condiciones bajo las que vale, fuente, rol)`**, y
ésa es la tabla. Es el destino de los veredictos **`aparente`** de `find-contradictions` ("distinto
régimen, distinta definición, distinta época"): en una estrella se descartan como no-disputa; acá
**son el hallazgo**. El `## Inventario por eje` queda para el desacuerdo **real bajo las mismas
condiciones**, que acá es el caso minoritario. De la tabla sale además un hueco accionable que antes
no tenía forma: **"régimen no cubierto"**.

**Convención hub/radios (tema grande → varias notas).** Cuando un tema no cabe en una sola nota sin
perder foco, se estructura como **hub** (la síntesis del tema completo) + **radios** (notas satélite
del mismo área que profundizan un sub-aspecto; p. ej. hub `procesos-gaussianos`, radio `gp-kernels`).
El hub referencia cada radio explícitamente y el radio abre con su "Para qué" apuntando de vuelta al
hub. Un radio es una nota de concepto normal (mismo frontmatter y estándar de autosuficiencia);
"hub/radio" es sólo la metáfora organizativa.

⛔ **El ALCANCE de un tema es su `query` + su `facet` (#127).** *«Cuando no cabe en una nota»* es
editorial y no se puede chequear; lo que de hecho decide la partición es que cada tema necesite **su
propia query y su propia faceta**, o sea que **la terminología no se solape** — si se solapa, la
misma query trae las dos cosas y no hay nada que partir. Un radio es entonces un **tema propio**
(slug, query, faceta, registro y corpus propios) cuya nota apunta de vuelta al hub. Ejemplo: *noisy
ICA* es radio porque su vocabulario (*gaussian moments, quasi-whitening, HeteroPCA*) no lo trae una
query de «independent component»; *PCA* queda **dentro** del hub —es el baseline contra el que se
mide— y *PCA heterocedástico* **corresponde al radio**: «PCA» se parte **por régimen**, el mismo eje
que separa radio de hub.

⛔ **El hub nombra cada radio con `[[wikilink]]`, no con el slug entre backticks.** Sin el link el
radio no aparece en el grafo, no cuenta como link entrante y el hub se lee como si el sub-aspecto no
existiera. El lint lo reporta como backlog.

#### A · concepts/hypotheses/

Campos: `name`, `status` (**vocabulario CERRADO**, D-37 — `abierta | sostenida | disputada |
refutada`: el lint bloquea lo que no esté en la lista, porque un consumidor lee ese campo para
decidir si se apoya en la hipótesis y la prosa libre lo deja mudo; se **deriva de la tabla de
evidencia**, y si hay filas `desafía` con `status: sostenida` el lint lo marca).

El cuerpo lleva **tres cosas propias**:

1. **El blockquote de alcance** (D-34) — `> Alcance <fecha> · temas: […] + estrellas: […] · N
   papers · M con hits`. **Define qué significa el veredicto**: *"no hay evidencia"* no es *"no
   existe evidencia"*, es *"no hay evidencia en estos temas, con estos N papers, a esta fecha"*; sin
   él, un veredicto negativo se lee como **universal**. Los slugs son directorios de
   `raw/fulltext/`, así que el universo se puede **re-contar**: el lint compara lo declarado contra
   lo que hay hoy y marca la hipótesis si quedó corta.
2. **La tabla de evidencia** (D-21) — una fila por paper: `Paper | Postura | Qué dice (cita textual)
   | L | Régimen`. Acá vive la **postura** (`apoya`/`desafía`/`método`), **no** en la nota del paper:
   depende de la tesis —un paper puede tocar varias— y como escalar suelto en el paper es un
   veredicto sin evidencia que `verify-citations` **no puede chequear**. En la tabla hay una fila por
   par, con cita: es verificable. ⛔ `bearing` en una nota de paper es schema viejo y **el lint lo
   bloquea** (`schema_retirado`).
3. **El veredicto global marcado `inferencia`** (D-36), con sus premisas: agregar N filas en una
   conclusión es juicio del agente, no algo que una fuente diga.

Una hipótesis **no es un radio** (D-35): cruza varias entidades, así que se linkea con
`[[wikilink]]` en los dos sentidos, sin la relación padre-hijo de un hub. El roll-up mecánico de qué
papers la tocan sigue saliendo de `thesis_links`.

#### A · Estándar transversal de autosuficiencia

El estándar de `stars/` rige **igual** para `concepts/` y para las `queries/` que se archiven: la
nota debe **alcanzar por sí sola**, ser **dual-audiencia (humano y modelo)** y llevar `[[bibcode]]`
en cada afirmación para **citar y trazar**. Requisitos extra por tipo:

- **métodos e indicadores** (`concepts/methods`; un indicador —BIS, S-index, FWHM— es
  operativamente un procedimiento que produce un número, o sea un método chico, y por eso la semilla
  ya no trae un área aparte, #246): además **implementation-ready** — ecuaciones, inputs/outputs y
  pasos suficientes para **codificar el método tal como lo detallan los papers, sin abrir la
  fuente**; el detalle fino vive en los `[[links]]`. Y **con el régimen explícito** (#74): una
  ecuación sin las condiciones bajo las que vale es implementable y **equivocada** — quien la
  codifica no tiene cómo saber que estaba fuera de rango.
- **queries/hypotheses**: pregunta, **búsqueda reproducible** (el `grep` usado), evidencia citada
  for/against con su **postura declarada en la tabla de evidencia de la hipótesis** (D-21), y
  veredicto.

Si para implementar o citar algo hace falta abrir el paper, eso que falta **debe agregarse a la
nota**.

### A · Operaciones

#### A · Setup (definir el objetivo — paso 0, skill `setup`)

Genera/afina `vault/config/objective.yaml` (la **lente**: `name`/`description` + `relevance.facets`,
el clasificador de papers core). El agente traduce el foco del usuario a la regex —el usuario **no**
escribe regex— y la valida contra papers reales con `python scripts/query_ads.py --probe "<query>"`
(muestra el corte core/no-core sin bajar nada) iterando hasta que cierre. ⛔ **La lente del BUSCADOR
también sale del objetivo (#85): `relevance.search_fq`** — el `fq` de Solr que acota el universo
**server-side, antes de traer nada**, o sea la mitad **más restrictiva** del filtro (`facets` actúa
después, sobre lo ya traído). Hardcodearlo bloqueaba el caso que este framework declara soportar:
los **métodos de otras disciplinas** cuya bibliografía ADS no clasifica como astronomía. Tres
estados: sin declarar → `database:astronomy`; con valor → ése; **`search_fq: null`** → no acota, a
propósito (un `null` declarado es una decisión y no se lee igual que no declarar nada).
`relevance.facets` son **facetas** (constantes; clasifican los papers de estrella, y los de tema
**salvo que el tema declare su lente propia**), **no** sujetos (las estrellas/temas van en la query,
`stars.yaml`/`themes.yaml`). La **regla de combinación** de facetas es declarativa (no
hardcodeada): por default OR (≥1 faceta cualquiera), pero una instancia puede declarar
`relevance.require: [<faceta>, …]` (AND) y/o `relevance.min_facets: N` (≥N cualesquiera) —
`core = (≥min_facets) Y (todas las de require) Y (doctype no-ruido)`. Es la palanca contra el ruido
que el chaining mete al ampliar el pool; sin declarar nada, comportamiento histórico. Cambiar la
regla **re-clasifica** el corpus → sub-modo re-clasificar de `maintain`. No ingesta nada; después se
usan `ingest-star`/`ingest-theme`.

#### A · Relevancia de un TEMA DE MÉTODO — la lente propia y las tres puertas (D-26 / INV-88)

Para un tema de método (estadística, ML, signal processing) la lente global **no sirve, y es
activamente dañina**: con `require: [rv]` mata al paper **fundacional** (Hyvärinen no menciona RV ni
una vez), y sin filtro *"independent component analysis"* devuelve miles de papers de fMRI, EEG y
finanzas. Por eso la entrada del tema en `themes.yaml` lleva su **`facet:` propia** (regex) y la
regla pasa a ser `core = facet propia Y (puerta 2 OR puerta 3)`:

| Puerta | Criterio | Dónde vive |
|---|---|---|
| **2 · fundacional en su campo** | `citation_count >= fundacional_min_citas` | `query_ads.classify_theme` |
| **3 · lente astro global** | pasa `relevance.facets` de `objective.yaml` | ídem |

⛔ **Y los EJES DE LECTURA también son del tema (#307): `ejes:` en `themes.yaml`.** #254 los
derivó de la lente… global, así que a un tema de método se le preguntan los ejes de una bóveda astro
(medido: 4 de 8 vacíos en 25 de 32 papers; los que el tema necesitaba nunca se preguntaron y
volvieron desparramados en `aporte`). Mismos tres estados, **y sin declararlos el probe y el lint
avisan, como con el `fq` (#360)**; la `lente` de la vista guarda **los ejes que se preguntaron**, o
el diff de D-49 describiría otra lectura.
⛔ **Y el `search_fq` también es del tema (#295), porque es la mitad MÁS restrictiva.** D-26 hizo
propia la lente y dejó global el `fq`, que acota **server-side, antes de traer nada**: un tema de
otra disciplina se buscaba sobre un universo que **excluye su literatura por construcción**, y
ninguna `facet:` propia puede recuperarla (la faceta clasifica lo ya traído). Medido: 306
resultados con `database:astronomy` contra 6946 sin él, y `title:"noisy ICA"` —el término que da
nombre al tema— devolviendo **cero**. La salida **no** es sacar el `fq` (sin él el top por citas es
genómica y cardiología): es `search_fq:` en la entrada del tema, con los **mismos tres estados**
(sin declarar → hereda el objetivo · con valor → ése · `null` → no acota). El registro guarda el
**resuelto** y entra en la lente, porque cambiarlo re-clasifica el universo igual que la faceta.
⛔ **Y el tema de método que NO lo declara recibe un AVISO (#351)** —en el probe, antes del corte, y
como backlog del lint—: sin `search_fq` hereda `database:astronomy` y ahí la puerta fundacional **no
abre nunca** (medido en `ica`: 0 papers con el `fq` heredado teniendo `fundacional_min_citas: 2000`,
2 sin él —Comon 1994—; el tema se cerró sin su canon y hubo que re-sintetizarlo entero). Es **sólo
un aviso**: los tres estados no se tocan y un `null` **declarado** lo hace callar.

⛔ **Y la re-clasificación del tema va sobre el corpus COMPLETO, no sólo sobre la query directa
(#455):** entre medio suman registros la **segunda pasada por fecha** (#79) y el **chaining**, y las
dos clasifican con la lente global — medido en `ica-ruido`, **7 de 10** papers de `query:recent`
entraron core con **`puertas: []`** (radar, EEG, motores) sin matchear la faceta propia, se bajaron
sus PDFs y se les hizo nota. Corre después de todo lo que suma registros y **antes** de la exclusión
declarada (#112), y la red barata es que **`relevant: True` con `puertas: []` es un estado
IMPOSIBLE** para un tema con faceta propia: se reporta con sus bibcodes.
⛔ **Y el PREVIEW de un tema se corre con esa lente, no con la global (#208):**
`python scripts/query_ads.py <slug> --theme --probe` (la query sale de `query:` del tema).
Clasificar ahí con `relevance.facets` no es «menos preciso» sobre la población que el tema existe
para capturar: es el **veredicto opuesto** (medido en `ica`). Importa porque el preview es el
**único** lugar donde ese corte se decide **antes** de pagar descargas y extracción. En ese modo
cada fila lleva **por qué puerta entró**, el desglose por política reemplaza al contraste de
combinación —que habla de la lente global— y la línea de cierre manda a `themes.yaml`. Sin `--theme`, comportamiento
histórico; con `--theme` y un slug que no existe o que no declara `facet:`, **rehúsa** en vez de
degradar a la global. ⛔ **Y el probe dice POR QUÉ quedó afuera cada no-core (#289):** las dos
poblaciones piden acciones **opuestas** —*sin la faceta propia* (apretala) vs *pasa la faceta y
muere en la puerta* (`extra_core` o `fundacional_min_citas`)— y se mostraban idénticas sobre la
pantalla que existe para decidir eso; medido, 261 contra 32, con los dos papers que el tema existía
para capturar entre los 32. El segundo bloque lista los que **pasan la faceta**: es de donde sale
`extra_core`.
⛔ **Y el DELTA de re-clasificación de un tema también (#447):** `query_ads.py <slug> --theme
--dry-run` y la *Lente desincronizada* del lint aplican la regla del tema (`cfg.theme_core`, UNA
combinación) y eximen la curación **por bibcode**. Con la global pelada, el dry-run proponía sacar
9/9 `extra_core` de un tema y el canon de otros dos (−45, −20), y la categoría era un falso
positivo permanente en todo tema de método.
⛔ **Y para una ESTRELLA la query también se DERIVA (#248): `python scripts/query_ads.py <slug>
--probe`.** La tipeada a mano **no es la que corre el ingest** —la real expande las variantes de
espaciado (`HD 40307` ↔ `HD40307`) y suma los alias—, así que se previsualizaba un universo y se
ingestaba otro. Peor que #208: acá el veredicto sale plausible, porque los papers que faltan no
aparecen por ningún lado del reporte.

⛔ **Y queda registrado POR CUÁL puerta entró cada paper (#126): `puertas: [fundacional|astro|manual]` en
el registro.** El `why_excluded` explicaba el **no** y nada explicaba el **sí**. Es la única
metadata que distingue **sin leer el paper** un fundamento de su campo (muy citado, puede no
mencionar astro) de una aplicación astro (tres citas, pero es lo que la bóveda busca) — `role` no
sirve: lo puebla la **extracción**, o sea después de leer. Con la puerta registrada,
`triage.py <slug> --prioridad` agrupa los core por política y el recorte de lectura se decide **una
vez**, declarado con `--extraccion subconjunto --reason`. Lista vacía = no es core; el campo existe
siempre, así que «no consta» y «ninguna puerta» no se confunden. ⛔ **`manual` es la procedencia
de la CURACIÓN y la escriben las dos ramas del merge de `extra_core` (#303)** —la rescatada del
corte y la traída por bibcode—: cuál toca lo decide un accidente de la query, no una diferencia
real, y el `via` que va al registro es siempre el **declarado** en la config.

⚠ **`fundacional_min_citas` no tiene default**: el número depende del campo (30k citas es normal en
ML y muchísimo en astro) y esconderlo sería decidir por el usuario. Sin declararlo la puerta 2 **no
abre** y el motivo va a `why_excluded`. ⛔ **Y compara contra el contador de ADS (#357)**: en un
tema de otra disciplina mide cuánto lo cita astro (ICASSO 2003: 9 en ADS, 284 en OpenAlex); el
probe muestra el rango y avisa. *(Abierta en `docs/decisiones-abiertas.md`.)*

⛔ **La puerta 1 («lo cita tu corpus») PROPONE, no clasifica** (§4.3 del plan): alimenta los
candidatos del triage con `via: citado-por-corpus`, nunca marca core. Si clasificara, ser core
dejaría de ser función de `(paper, lente)` y se rompería INV-24. La sostiene
`scripts/citation_index.py` (índice invertido obra→citadores, lookup **offline**, vive en `build/`),
que se construye aparte porque es caro. Los backends de descubrimiento fuera de ADS son
`scripts/search_arxiv.py` (⚠ **el orquestador `ingest_theme.py` no lo corre solo**: lo alcanza
`discover.cascade`, que es un paso manual del skill —`discover.py --theme <slug>`—, más su CLI de
preview propia. #144: acá decía *«no cableado»* y 19 líneas abajo *«#95 queda cerrado: está
cableado»*; las dos frases usaban «cableado» en sentidos distintos y ninguna lo decía) y
`scripts/openalex.py` (en producción: lo usa `citation_index`); los tres normalizan al **mismo schema de
registro** que `query_ads.to_record`, y esa paridad la fija un test
(`tests/test_backends_schema.py`), no la prosa.

#### A · Descubrimiento multi-backend y anclado (`scripts/discover.py`, #104)

**Un tema de método no se descubre con un solo buscador, y esto es medición, no preferencia.** Los
ocho trabajos canónicos de ICA/BSS están en **ADS 0/8, arXiv 0/8, OpenAlex 8/8** (`author:"Hyvarinen, A"`
en ADS devuelve dos papers sobre gotas de ácido sulfúrico: es otro Hyvärinen). `discover.py` corre
la cascada y **propone**; nunca clasifica.

- **La cascada** (`cascade`, CLI `discover.py --theme <slug>`) corre **los tres** y mergea. Cada
  backend recibe la query **en su propio idioma**, y por eso toma tres argumentos y no uno: ADS el
  Solr crudo de `query:`, arXiv la familia de términos de `aliases:` (su sintaxis no es la de ADS),
  OpenAlex el `topic:` (que no filtra por texto en absoluto). Un solo string querría decir tres
  cosas distintas. ⛔ **Declará `topic:` en `themes.yaml`**: sin él `discover` lo infiere del
  `title`, y si tu bóveda escribe los títulos en castellano la taxonomía inglesa de OpenAlex no
  matchea — no falla en silencio (lo dice en la cobertura), pero perdés el backend que más aporta
  fuera de astro. ⛔ **Y `topic:` acepta una LISTA (#293)**: un tema de método que cruza disciplinas
  tiene su literatura repartida —medido, una sola familia en cinco topics, y el mismo trabajo en
  topics distintos según sea preprint o publicado—, así que obligarlo a elegir uno es pedirle que
  elija qué mitad perder. Se buscan en OR (`topics.id:T1|T2`). ⚠ Lo que **no** pasa —decisión
  abierta, no defecto— es que `ingest_theme.py` corra la cascada por su cuenta: es un paso que el
  skill prescribe a mano (0b).
- **La cobertura distingue tres estados, no dos** (`print_cobertura`): corrió con N, **FALLÓ** (0
  por caída, que no es «no tiene nada») y **NO CORRIÓ** con el motivo. Saltear un backend en
  silencio deja una cascada de tres que corrió una, leída como "los tres miraron". ⛔ **El anclaje
  también, con fila `anclaje` en el registro; y el lint reporta el tema off-ADS/mixto cuya cascada
  nunca corrió, corrió vacía o con backends caídos (#361).** Ídem las citas: arXiv no las publica y
  la columna muestra **`?`, no `0`** (un `0` afirma «no lo cita nadie» sobre lo que nadie miró). ⛔ **Y `--topics` —el PRIMER comando del paso 0b— declara sus dos
  ceros (#290)**: «la taxonomía no tiene nada parecido» (probá una frase más general) y **FALLÓ**
  (volvé a correrlo) piden lo contrario, y salían idénticos.
- **Dedup por DOI, nunca por título** (`ident`/`dedup`): el matcheo por título resolvió 18 de 25 y
  **2 apuntaban a otro trabajo**. Lo que no tiene DOI ni arXiv id se devuelve **aparte, como
  no-deduplicable**. Cada registro acumula `found_in`: la procedencia **enruta**, la lente
  **decide**.
- **Rankear sin filtro estructural amplifica, no filtra** (`topics` antes de `seed`): una frase
  genérica ordenada por citas da **2 de 30** en tema; con `filter=topics.id:` primero, el canon entra
  al top 25. ⚠ El filtro es más laxo que su nombre: T11447 declara 55.210 works y devuelve 169.988.
- **Descubrimiento ANCLADO** (`anchored_records`) — el de más apalancamiento: las **referencias de
  la mitad astro del propio tema**, rankeadas por cuántos de esos papers las citan (la puerta 1
  aplicada a un tema **nuevo**, donde el `citation_index` no existe todavía). Medido sobre 19 papers:
  devolvió los **ocho** del canon sin declarar nada, y alcanza lo que ninguna keyword del tema
  alcanza — los papers del **paso de blanqueo**.
- **La cola especialista SÍ se alcanza, con el eje correcto — y el costo es triage (#107, medido).**
  Esos papers viven entre **11 y 72 citas** dentro de un topic de 169.988 works, así que ningún
  corte por citas los toca; el eje que sí los alcanza es `seed_terms` (**slice de texto por término
  dentro del topic**). Medido: recuperación **7/18 → 13/18**, universo de candidatos **776 → 2521**.
  Ése es el canje —cobertura contra costo de triage—, se decide por tema, y por eso es **opt-in**.
  ⚠ La primera medición era artefacto de un tope de 15 filas del propio agente; hoy `seed_terms`
  **avisa por término**.
  ⛔ **El aviso manda subir una perilla que EXISTE, y el slice se PAGINA (#294):**
  `rows_por_termino` es campo del tema y flag (`--rows-por-termino`); el backend topea en 200 por
  request, así que sin paginar el remedio era un no-op. ⛔ **Y el filtro por topic se decide POR TÉRMINO, con el conteo, y se declara (#293):** su
  valor escala con la **ambigüedad** del término — `HeteroPCA` tiene 9 works en todo OpenAlex (ahí
  el topic sólo puede sacar señal), `gaussian moments` 13.396 (ahí hace usable el ranking).
  Lo que queda fuera del alcance automático es chico y de una forma sola: **capítulos y actas** y
  papers cuyo título/abstract no usa ninguno de los términos del tema. Ahí manda la curación a
  mano, y el framework pide que cada entrada registre **por qué** entró (`extra_core` con
  `via`/`motivo`, o `sources`).
- **Encontrar ≠ conseguir** (`resolve_pdf`): OpenAlex identificó 8/8 canónicos con `pdf_url = None`
  **8/8**. La cascada del archivo es **OpenAlex → Unpaywall → Europe PMC → HAL (#505) → arXiv por título EXACTO**
  (#313/#358, medidos: 2 `pending: paywall` obtenibles, uno en arXiv; 2 de 6 «sin conseguir» open
  access, uno sólo vía Europe PMC) y **propone una URL y para**: no reescribe un `pending:` ni edita
  `sources:`. ⛔ **El carril ADS de `fetch_pdf` la recorre ENTERA al agotar los `esource` (#358)** y
  el residuo distingue «sin copia libre» de «la hubo y el host la bloqueó» (`estado`). ⛔ Nunca por
  título **aproximado**; el motivo enumera **lo consultado**: un `pending` congela la fuente hasta
  que alguien se acuerde.

#### A · Ingest (una fuente → cascada de páginas)

**El camino del texto, de punta a punta** — el mapa canónico de cómo un PDF se vuelve una cita
verificable:

```
1. fetch_pdf          →  raw/pdfs/<slug>/<bib>.pdf     (inmutable, y es LO QUE SE LEE)

2. extract_fulltext   →  pdftotext; si no pasa `is_legible`, OCR con tesseract.
                         Escribe raw/fulltext/<slug>/<bib>.txt — el ÍNDICE DE BÚSQUEDA
                         del corpus, no material de lectura. Una sola vez.

3. make_notes         →  stub de la nota + frontmatter mecánico + `## Abstract` (de ADS).

4. extractor (LLM)    →  lee EL PDF (`Read` lo rasteriza: ve ecuaciones, tablas y
                         figuras) y cita PÁGINA. El `.txt` sólo para ubicar con grep.
                         ⚠ Sin PDF en disco el prompt NO manda leerlo (#255): nombra el
                         `## Abstract` de la nota como fuente y manda declarar
                         `fuente: abstract`. ⛔ «En disco» = bajo CUALQUIER slug (#305),
                         la misma resolución que el cosechador: buscarlo sólo bajo el
                         del sujeto producía la lectura degradada que #207 caza. Sus EJES salen de `relevance.facets` de ESTA
                         bóveda (#254): una faceta que el prompt no nombra no se pregunta,
                         y su silencio se lee como «se miró y no hay nada».
                         Devuelve UNA VISTA (#188): «qué dice sobre {sujeto}», con
                         `vista{sujeto,tipo,txt,fuente}` en el JSON (#207).

5. harvest_views      →  la única compuerta que corre `is_extraction` (INV-103).
                         Estampa la vista (fecha · txt · lente) y la sección de la nota.
                         ⛔ Y cruza cada cita del JSON contra el `.txt` (#359): avisa.

6. verify-citations   →  un subagente por fuente (`verify_fanout.py`, #369) lee el PDF; DOS hashes
                         por par; el hermano lo escribe `write_verif_sidecar.py` (#403 — `--from`
                         repetible, y el ancla muerta se descarta sólo DECLARADA, #428).
```

⛔ **La fuente es el PDF; el `.txt` es el ÍNDICE (#205).** La rama vieja —leer el `.txt` y escalar
al PDF si un detector lo decía— se eliminó: los detectores no discriminaban y el A/B medido dio al
PDF ganando en tokens, tiempo y tools **también en el paper de capa "limpia"**, cuyo `.txt` había
perdido `√`, primas y superíndices con los tres chequeos en verde. **Qué le queda al `.txt`:** el
`grep` sobre el corpus busca **prosa**, que es lo que `pdftotext` extrae bien; y en un **documento
largo** (#80) es imprescindible —700 páginas no se rasterizan: se grepea, se saca la página y se
abren **esas**—. ⛔ **El `.txt` NO se genera con el modelo**: tiene que ser determinista, o las citas
por línea serían inventadas y verificar sería contrastar un modelo contra otro. ⚠ **Consecuencia:**
un `pending_source` es **bloqueo real** — sin PDF no hay de dónde extraer.

⚠ **Excepción nombrada: la fuente WEB.** Un snapshot de `fetch_web` (`source_url` poblado, `pdf:
null`) no tiene PDF **por diseño**: ahí el `.txt` **es la captura** (defuddle, URL + fecha, citada
con `accessed`). Se lee, se cita por **línea**, y su fila de verificación lleva `txt:<sha10>`.

De los tres chequeos de calidad quedan **dos**: `is_legible` dispara el OCR (un escaneo sin capa de
texto deja un `.txt` vacío y el paper invisible al corpus) e `is_garbled` sigue porque la prosa
garbleada degrada el índice. `symbols_lost` y `fulltext_layout` se retiraron (#193/#194);
`cfg.CANALETA_MIN` sigue siendo el contrato para grepear un `.txt` entrelazado.

⛔ **Los tres miden el TEXTO, así que ninguno ve el dato que vive en una IMAGEN (#195)** — casi la
mitad del corpus (medido: 29/65 vistas). El prompt (`extraction_prompt._media_note`) trata los tres
casos:

- **tabla extraída como texto** → se cita por línea, declarando **cómo se verificó la fila** (en una
  tabla multi-objeto la fila equivocada es el modo de falla);
- **tabla-imagen** → el `.txt` no la tiene y el grep vacío **no prueba ausencia**: si el dato
  sostiene algo, se abre el PDF y se cita **página**;
- **figura** → el número existe sólo como curva: **se permite leerla** y el valor viaja con la
  **figura y su página** (`Fig. 3, p. 7`), el **`≈`** y la palabra **lectura de gráfico** en el
  régimen — doctrina de `inferencia`. Es un **permiso, no una obligación**: si la curva no se deja
  leer con confianza, queda como **hueco declarado**;
- **figura que es un CAMPO** (contornos, mapa de color, densidad) → el valor **no existe sin el
  nivel**: se cita `Fig. N, p. M, contorno del X %`. Dos lecturas que no reconcilian son figura
  **subespecificada** antes que dato ilegible (#281).

Por eso la columna de la vista se llama **`Localizador`** y no `Línea`: lleva `L1234`, `p. 271` o
`Fig. 3, p. 7` según de dónde salga el dato (la clave del JSON sigue siendo `linea`).

⛔ **La prosa que va a una CELDA se escapa: `\|` fuera de la matemática, `\vert` adentro (#240);
y el `$` suelto de cualquier prosa que va a una nota, también (`escape_dollars`, #457)** — Obsidian lo
lee como apertura de matemática y se empareja con el siguiente `$` de la nota (medido: la línea de
copyright de IEEE en una nota con 31 `$` más). El span `$…$` bien formado **no se toca**: escaparlo
cambiaría la fórmula.
Un `|` crudo parte la fila y una afirmación citada y verificada queda **invisible para el lector**
mientras el lint cuenta su fila. ⚠ Dentro de `$…$` el escape es `\vert` (en LaTeX `\|` es ‖):
escapar a ciegas cambia filas invisibles por fórmulas equivocadas. Lo hace `escape_cell` en el
cosechador, el único punto de escritura.

**Los DOS hashes del paso 6** responden preguntas distintas: el **ancla** hashea el bloque de la
**ficha** (se dispara si editás la nota) y el **hash de fuente**, el archivo **leído** (desde #205,
el PDF). Las filas viejas con `txt:` siguen válidas y se re-verifican al vencer, no se migran en
masa. ⚠ El PDF es inmutable: esa alarma es rarísima, y la fila anclada al PDF no se vence al
re-extraer el `.txt`.

**La cascada, paso a paso:**

1. Los **orquestadores** corren la cadena mecánica completa (idempotente, no pisa — única excepción
   add-only: el retro-linkeo de abajo): `python scripts/ingest_star.py <slug>` para estrellas,
   `python scripts/ingest_theme.py <slug>` para temas. **El orden canónico vive en el header de su
   orquestador** (fuente de verdad única — puntero, no copia).

1b. **Compuerta de triage (estrellas).** El citation chaining amplía el pool con papers que
   mencionan al sujeto sin hablar de él (18 % de precisión). Sólo entra solo el que lleva el **sujeto
   en el título** (`relevance.chain_autoaccept: titulo`, el default; `never` manda TODO a triage,
   INV-55); el resto queda como **candidato** en `build/<slug>/ads.json` —sin bajarse— y lo juzgás
   por título+abstract (`triage.py <slug>`): aceptado → `extra_core` (mapas
   `{bibcode, via, motivo[, fecha]}`, forma dura D-58; `triage.py` imprime el snippet) + re-correr la
   cadena; descartado → `--drop … --reason` (persiste); **dudoso → al usuario**.

2. **Vos (LLM)** leés el **PDF** y poblás la extracción **de las notas de paper** (`methods`,
   `thesis_links`, `role`, P/K/indicadores). La ficha se escribe **después** del contraste (2b) — no
   saltar de leer a la prosa. ⚠ **Mirá `pdf_source` antes de copiar un número:** con `eprint` el
   documento es el preprint, así que un valor que contradice al ground-truth es candidato a
   **diferencia de versión**. **Cómo anotar cada valor (#103):** con el **localizador** —lo que hace
   **encontrable** la afirmación en el PDF de disco: sección, figura, tabla o ecuación primero
   (sobreviven al cambio preprint→editor) y la página como pista, en la numeración que sea (#500)—,
   **el régimen** en que la fuente lo afirma y —si la fuente lo atribuye a otro trabajo— la marca
   **segunda mano** con la cita a X, porque el número **no es de esta fuente** (el mecanismo de
   error nº 1 medido). ⛔ **Y el cruce que la síntesis levanta se acredita NOMBRANDO al dueño —o se
   FIRMA revisado (#433):** el crédito vale por apellido, `[[bibcode]]` linkeado, nombre propio o
   sigla; lo que el detector no puede decidir va a `segunda_mano_revisada: [{ref, que, motivo}]` en
   el frontmatter de la ficha o el concepto, que el lint lista aparte. Sin salida, la categoría
   medía su tasa de disparo: leídos los 66 hallazgos uno por uno, **48 seguían listados** y 40 eran
   coincidencias numéricas que ninguna prosa puede cerrar. ⛔ **Nada de prosa comparativa en la nota
   de paper**: comparar dos papers es `inferencia` y va al `## Inventario por eje` (2b).

2b. **Contraste cross-paper (#72)** ⚠ *(**3b** en `ingest-star`, **3c** en `ingest-theme`)* — **entre leer los
   papers y escribir la síntesis.** Es el paso con más apalancamiento y el que más fácil se saltea,
   porque su producto no se nota si falta. Produce el **`## Inventario por eje`**: una fila por paper
   para cada **eje** donde los papers **no coinciden** (`Eje | Paper | Dice | Método / baseline`);
   los ejes con acuerdo unánime no entran. ⛔ **Sin columna "valor adoptado" ni "por qué"**: sería
   decidir por el consumidor (regla #0). Sin este paso, tres `P_rot` terminan en una frase con un
   solo `[[bibcode]]` y se evapora que los otros dos existen; el `role` (#73) dice qué operación
   corresponde entre dos filas. **La red de que ocurrió (#101):** el lint reporta la ficha con la
   **fila vacía de la plantilla** y ≥2 papers extraídos citados — ausencia = declarado,
   presente-y-vacío = saltado.
   ⛔ **Y tiene herramienta: `python scripts/contrast.py <slug>` (#314/#317).** Sin ella se improvisa
   un digest, el recorte cae **dentro de la cita** y el modelo la completa (2 fabricadas sobre 139
   pares). Nunca trunca una cita, agrupa por campo, arrastra `linea`/`segunda_mano` y ⛔ **no le
   sirve al 3b lo que `--drop-core` sacó del sujeto (#329)** —declara cuántas excluyó, y
   `--incluir-dropeados` las muestra—. Propone: el inventario lo escribís vos.
   ⛔ **Y para la PROSA, `--cita --grep <re>` (#385):** emite «valor» (loc) [[bibcode]] pegable, con
   las comillas del extractor — es donde vive la mayoría de las citas y se transcribía a mano.
   ⛔ **Agrupar N fuentes bajo un MECANISMO común exige haberlo visto en las N (#370):** la tesis de
   conjunto puede ser cierta y el mecanismo falso para un miembro, y ahí la frase suena bien.
   ⛔ **Al corregir, la primera opción es SACAR la parte equivocada, no reescribirla (#389):** los
   defectos nacidos al corregir llegan con material AGREGADO, y `apply_fixes` lo avisa por bloque.
   ⛔ **La fila de `--filas` sale CON EL VALOR ADENTRO y NO SE RE-TIPEA (#322):** los 12 verdaderos
   positivos medidos eran de **copiado** —6 de atribución, 6 de cola alterada—, y mover una cadena
   entre archivos lo hace perfecto un script y mal un LLM. Vos escribís **la glosa**; **una fila,
   una fuente** (agrupar bibcodes bajo una glosa compartida fabrica atribuciones). ⛔ **Y las
   comillas son las del EXTRACTOR: el script no pone ninguna (#330)** —`valor` llega entre «», con
   «» adentro (glosa) o sin «»—; lo que sale sin comillas NO es verbatim y no se entrecomilla.
   ⛔ **Re-tipear SÓLO la notación sí se permite (#525):** fuera de «…», `10^-3` → `$10^{-3}$` no
   cambia qué dice la fila y es la única salida para una extracción vieja (inmutable, #311); dentro
   de «…» no se toca. El lint lo levanta como backlog (`notacion_cruda`); el prompt del extractor ya
   pide `$…$` y tildes, así que la fila nueva no debería traerla.
   ⛔ **Y la extracción es testigo de lo que el SINTETIZADOR re-tipeó, nunca de lo que la MÁQUINA
   copió de ella (#454/#634):** toda la `## Vista` de una nota de paper (con sus `### Lente`, no
   sólo el bloque de salvedades) la estampa `harvest_views` desde el JSON, así que ahí el testigo y
   el juzgado son el mismo archivo y el paso 2 la aprueba **siempre** —medido: una cita que la
   fuente no dice, publicada con `lint` rc 0 y `contrast --validar` rc 0—. Ahí la extracción **no
   aprueba ni acusa** (ni cola divergente, ni prefijo de PDF reemplazado): sólo enruta, y el único
   juez es el `.txt` de su fuente; si calla, sale **no evaluable con su motivo** y con la marca
   `⚠verificar en el PDF`, nunca «pasa». Por eso en la vista `cita_inventada` es inalcanzable y lo
   que el `.txt` acusa es backlog, nunca cierre (INV-171).
   ⛔ **La cita se verifica contra la EXTRACCIÓN, no contra el `.txt`** (#315/#317): es la
   transcripción hecha leyendo el PDF, y con el `.txt` de juez la señal era 2 de 17 y 0 de 35.
   Bloquea con **evidencia positiva** (#318/#321) —la frase bajo **otro** bibcode (atribución), o un
   prefijo largo con la cola divergente—; el **silencio** no, que la extracción es selectiva (#188)
   y se cita del PDF (#205). ⛔ **Pero PRIMERO se prueba contra el `.txt` de SU fuente, y la regla es
   UNA implementación (`lib_quotes.quote_verdict`, #324):** el `.txt` es índice degradado, no mal
   testigo, así que la cadena que está ahí prueba que la frase es de ese paper — sin ese paso, el
   *boilerplate* que la extracción no transcribió salía «mal atribuido». Duplicada, la regla ya
   divergía (13 contra 12), y desde #323 un falso positivo **frena operaciones**.
   ⛔ **Y el `.txt` también puede ACUSAR, en un dominio acotado (#333):** una cita alterada nacida
   **en la extracción** es invisible para un juez que **es** la extracción, así que si el `.txt` de
   esa misma fuente trae un **prefijo largo** de la cita y **sigue distinto** —en prosa, arrancando
   en un **borde de palabra**, sin tocar `$…$`, una letra griega o un símbolo matemático (#663) ni
   una celda— gana el determinista sobre el LLM. Ese
   borde es la guarda que lo hace usable: `pdftotext` rompe **palabras** (ligadura `ﬁ`, `mix tures`,
   empalme) y un LLM que transcribe mal cambia **palabras**. ⛔ **El EMPALME DE COLUMNAS arranca en borde
   perfecto (#364/#388): no acusa si la cita REANUDA** más adelante; las comillas TeX y las
   ligaduras se pliegan de los dos lados. ⛔ **No bloquea** (el `.txt` es
   índice degradado) y la salida es la **marca `⚠verificar en el PDF`**, que `contrast --validar`
   deja **lista para pegar** y no aplica (#341): cuál lectura gana lo decide quien abra la página, y
   corregir solo iría en la dirección equivocada.
   ⛔ **Y la extracción de un PDF REEMPLAZADO no acusa sola (#437):** «cambiada» se mide contra el
   PDF en disco — verbatim en el `.txt` nuevo pasa, arranque igual y cola distinta en el `.txt`
   nuevo bloquea, silencio marca `⚠verificar en el PDF`.
   ⛔ **Y la cita CORTA (< `QUOTE_MIN`) también se mira, por su propio carril (#586):** sólo en la
   nota de entidad (la de paper copia la extracción; el `log` no afirma), por **palabra entera**
   contra el `.txt` de su fuente y **sin la extracción como testigo** —los dos defectos del caso
   nacieron ahí—. Si sus palabras no son las del `.txt` es **glosa** de la nota y calla; si lo son y
   la frase no está, sale la **marca** `⚠verificar en el PDF`. **No mueve el rc** y la firma
   `cita_revisada` (#516) la calla — en los dos portadores: el lint corre la misma función
   (`short_quote_verdicts`) para no nombrar huérfana esa firma (#587).
   ⛔ **Y alcanza `## Vista` sumando el bibcode de la NOTA a los adyacentes (#373):** ahí el bibcode es
la nota y no un link, así que 3838 transcripciones del PDF no las miraba nadie. ⛔ **El LINT usa esa
regla y esa función (#394), y el bibcode propio SUMA, nunca reemplaza** (`cfg.with_own_bibcode`):
con el vecino de único candidato, 5 de 19 hallazgos de #220 eran del propio paper; con «el adyacente
cede», el falso positivo cambia de dirección.
⛔ **Y ese cruce es PASO DE CIERRE de toda operación que sintetice, ANTES del verify (#323):**
   `python scripts/contrast.py [<slug>] --validar` (sin slug, toda la bóveda; exit ≠ 0, declara
   población y no evaluables). Un `grep` de segundos contra N subagentes leyendo PDFs: verificar con
   LLM lo que el `grep` ya sabe alterado es pagar el caro por lo que el barato sabía. La capacidad
   existía y **no la corría nadie** — la nota que produjo la serie cerró con verify y `lint --cierre`
   en 0 **con 12 citas alteradas adentro**. ⛔ **Y sin slug es además pasada periódica de
   `maintain` (#386)**, registrada en `_citas.yaml` como la de red: el cierre lo corre CON slug y
   eso mira un rincón — medido, 0 acotado contra 1 global.

##### A · El CICLO DE LA LENTE — cómo se encadenan las piezas (#310)

Las seis piezas estaban documentadas por separado y su encadenamiento no, así que el ciclo se
reconstruía hablando en vez de leyendo. En orden, con su consecuencia:

1. **La lente de SUJETO es lo que hace que una vista no sea un resumen** (#188): se pregunta *«qué
   dice sobre {sujeto}»* con los alias pegados. ⚠ En la primera pasada **no puede ser angosta**: lo
   bastante amplia como para que entren las dos mitades del campo, lo bastante enfocada como para
   que ninguna vista sea un resumen.
2. ⛔ **Los EJES no se declaran antes de leer: se DESCUBREN al contrastar.** Un tema se ingesta
   normalmente **porque no se lo conoce**, así que pedir los ejes antes es pedir la respuesta que la
   operación existe para producir — y encima **cierra hallazgos**: los dos más valiosos de una
   ingesta medida salieron de extractores libres de contestar algo que nadie preguntó.
3. **El contraste (2b) es el PRODUCTOR de ejes, no un resumen**: un eje sólo existe al poner las vistas
   una al lado de la otra. Ahí nace el vocabulario del tema (medido: el mismo término nombrando
   cinco objetos distintos, y el alias central significando dos operaciones según la escuela).
4. **El eje descubierto tiene tres destinos**: la **config** del tema (`ejes:`, #307), la
   **re-lectura** con esos ejes (`--enfasis`, #308) y la **próxima búsqueda** (una celda vacía del
   inventario *es* una query). Sin ellos el ciclo queda abierto justo donde el aprendizaje debería
   realimentar.
5. **Los ejes son DEL USUARIO**: viven en `themes.yaml` (versionado, editable), el contraste (2b) los
   **propone y no los escribe** (misma doctrina que `--drop-core` y AUD-160), y sin declarar rigen
   los de `relevance.facets` — los tres estados de D-43.
6. ⛔ **Qué se propaga solo y qué no**: la vista nueva → nota del paper (#239) y el roll-up del
   concepto, **sí**; la vista → **prosa de la ficha**, **NO**, y es deliberado: reescribir un bloque
   **vence las anclas** de los pares que vivían ahí (D-4/D-20) y obliga a re-verificar lo tocado
   (#203), con el agravante de #282 —ese ciclo no converge solo—. Propagar automático convertiría
   cada re-lectura en una cascada de re-verificación.

**El invariante (INV-146):** toda vista declara **los ejes vigentes al leerla** (`vistas[].lente`; con
`enfasis`, los de ESA lente, #372). ⛔ **Y la LENTE PREGUNTADA la escribe el PROMPT (#395):** el
cosechador estampaba los ejes vigentes **al cosechar**, que es otra pregunta —medido, 209 slots
declarando facetas agregadas al objetivo *después* de esas lecturas—; no se deriva de las claves de
`ejes` (ésas son lo **contestado**, y tomarlas encoge el denominador de #270). Migrador:
`make_notes.py --restamp-lente`, que además backfillea el eje preguntado y vacío. Y
cambiar los ejes de un tema produce un **diff computable**, nunca una re-interpretación silenciosa. Una vista leída bajo los ejes A sigue siendo válida bajo los B: lo que cambia es su
**cobertura**, y el detector de #270 pasa de ruido a señal.

2c. **Síntesis a la nota viva**, apoyada en el inventario: la ficha (frontmatter propio, prosa,
   huecos) y los conceptos e hipótesis relacionados; la matriz se re-estampa (`--restamp-matrix`). ⛔ Los campos de
   ground-truth **no se tocan** (espejo de NEA, #70).

3. Re-estampás `index.md` (`--restamp-index`) y appendeás a `log.md`.

> **Retro-linkeo (papers pre-existentes ↔ entidad nueva) — tres capas:** (a) el roll-up de una
> ficha-método junta también por `methods`, pero **no acumula solo**: re-correr `make_notes.py <slug>
> --theme` (el lint reporta la tabla desactualizada); (b) `make_notes` mergea **add-only** los seeds
> del ingest (nunca pisa la extracción LLM); (c) `ingest-theme` incluye el **retro-tag por grep** de
> los `aliases` sobre todo el corpus, con juicio de LLM (uso real, no mención al pasar).

> **Tema fuera de ADS (opt-in — sólo a pedido explícito).** Por default un tema se baja por **ADS**;
> el modo off-ADS existe para los **métodos de otras disciplinas** cuya bibliografía vive fuera de
> ADS: las fuentes se **declaran**, no se descubren por query. La entrada lleva `source: ads | web |
> local-pdfs [+web]` — ⚠ **el nombre engaña (#209): no dice «dónde se busca», dice QUÉ CADENA CORRE
> el orquestador**; el descubrimiento multi-backend es `discover.py --theme <slug>`, un paso aparte
> (0b) que `ingest_theme.py` no llama. Un tema off-ADS puede ser **mixto**, y su mitad astro entra
> por **`query:` poblada** → descubrimiento ADS completo (misma lente y puertas; ⚠ **sin compuerta**:
> en un tema el core del chaining entra solo salvo `chain_autoaccept: never`, INV-49), o **sólo
> `extra_core:`** → sub-cadena acotada a esos bibcodes; los papers con bibcode ADS van siempre en
> `extra_core:`, nunca en `sources:`; **`source: ads` + `query: null` + `extra_core:` = corpus
> declarado (#384)**. Lo inconseguible → `pending: …` (stub `pending_source`), sin frenar.
> **`ingest-star` sigue astro-only.** Papers sin bibcode ADS → clave sintética `AAAA+Autor`; páginas web →
> **snapshot `.txt` determinista** (`fetch_web.py` vía defuddle, que crea además el stub).
> ⛔ **Una `url:` que sirve un PDF NO se snapshotea: se BAJA como PDF (#242)** — `fetch_web` mira el
> `Content-Type`, porque `resolve_pdf` devuelve `pdf_url` por construcción y el framework proponía
> una entrada que su propia cadena rechazaba. La **frontera dura sigue rigiendo**: sólo bibliografía
> citable.

#### A · Registro de ingesta (`vault/config/registro/<slug>.yaml` — versionado, #51/#64)

Cada sujeto ingestado deja un registro que **se commitea y viaja**, con tres secciones de dueños
distintos: **`descubrimientos`** (lo que la cascada de `discover` trajo, **con sus identificadores**
—#231: sin ellos el registro contaba 391 registros y no podía **nombrar ninguno**, así que
declararlos en `sources:` obligaba a re-correr la cascada. Es el simétrico de `busquedas[].bibcodes`
y lo que vuelve **accionable** un descubrimiento en vez de sólo contable—),
**`busquedas`** (lista, una entrada por corrida — **acumulativo**, D-28: antes pisaba, y
la cabecera de la ficha publicaba el embudo de la última corrida como si fuera el universo entero;
el universo del sujeto es la **unión**, no la suma, y cada entrada distingue `n_nuevos` de
`n_ya_estaban`), **`cadena`** (qué pasos corrieron, con fecha, versión, `via: orquestador|suelto` y
las **escotillas** usadas — D-57: **cada script se estampa a sí mismo**, así que un paso corrido a
mano deja rastro en vez de leerse como un corte; el lint compara contra el orden canónico y
**nombra el paso** donde se cortó — ⚠ **sólo para ESTRELLAS** (AUD-209): el orden de un tema depende
de su `source`, y un tema off-ADS no corre `query_ads` ni `fetch_ground_truth`, así que compararlo
contra el orden astro inventaría cortes que no existen. El `cadena` de un tema **se escribe igual**
—la traza vale— pero nadie la contrasta contra un orden canónico, porque no hay uno solo) y **`decisiones`**. Un descarte que se **revierte** (el bibcode
pasa a `extra_core`, la fuente se vuelve a declarar) no queda contradiciendo lo hecho: se **anula**
explícito, con el motivo viejo preservado en `previa` (D-52). Y la compuerta de triage **no se apaga
por flag** (D-48: `--no-triage` se eliminó); su política es `chain_autoaccept` (arriba). La sección
`busquedas` la escribe `query_ads` al cerrar cada corrida: `fecha`, `query` efectiva
—en una estrella la arma `build_query` y antes se tiraba—, **`fq`** (#238/#295: el **resuelto**, o
sea el del tema si lo declara — es la mitad más restrictiva del filtro, y sin él un «0 encontrados»
**no es una medición reproducible**; ⛔ y la pantalla lo imprime SIEMPRE con procedencia, #354),
`rows` (la perilla) y **`traidos`** (lo que VOLVIÓ — #458: ADS topea en 2000 por request, así que
`query_ads` **pagina** con `start`, y sin los dos números el registro dejaba escrito para siempre
«se trajeron 3000» sobre una corrida que trajo 2000), `n_found`, `n_total`, `n_core`,
`n_candidates`, `n_dropped`, `truncated`, `almagesto_version`, **`bibcodes`** —lo que hace posible
la unión de D-28— y **`lente`** —facetas/`require`/`min_facets` vigentes al correr, contra lo que
se detecta la lente desincronizada—) y **`decisiones`** (el juicio de
curación, por clave: `decision`/`motivo`/`fecha`). Las `decisiones` cubren los **dos carriles**:
`triage.py --drop` para el candidato del citation chaining (por bibcode) y `triage.py --drop-source`
para la **fuente declarada** de un tema off-ADS (#81 — clave sintética o url, con `origen:
fuente-declarada` y un `fuente:` que la resuelva; sin `origen` = chaining), que existe porque en
off-ADS `sources:` registra sólo lo aceptado. `ingest_theme` **avisa** —no frena— si un item de
`sources:` lleva una clave ya descartada. El **aceptar** también aterriza ahí cuando la clave off-ADS
ya vive en el `sources:` de otro tema: `triage.py <slug> --accept-key <clave> --reason` escribe
`aceptado` (carril `sujeto`, #583) sin re-declarar el item. Regla de
oro: **`build/` guarda lo regenerable, el registro guarda lo que no lo es.** Un `ads.json` se
recupera pidiéndoselo de nuevo a ADS; el juicio de por qué descartaste un candidato, no.
`busquedas` responde la otra pregunta, la del consumidor: **sobre qué universo de papers afirma esta
ficha, y con qué lente se filtró.** Efectos: (a) `make_notes` estampa en la cabecera **una línea**
con fecha, universo→core, pendientes y la ruta al registro (cirugía idempotente); (b) el lint deja de
dar **falso limpio** sin `build/` — *triage pendiente* y *corpus truncado* caen al registro y
reportan el snapshot **con su fecha**. Migración: el `build/<slug>/triage.json` viejo **ya no se
lee** (el framework no lleva capas de compatibilidad) y se consolida con `triage.py <slug>
--migrate`; mientras exista, el **lint lo bloquea** — que un juicio viejo quede mudo es el bug que
#51 arregló.

#### A · Los cuatro cuadrantes de la curación — quién decidió y por qué (#111)

Toda decisión de curación deja registro **versionado**, en los cuatro casos, y desde #111 no queda
ninguno mudo:

| | Aceptar | Descartar |
|---|---|---|
| **con bibcode ADS** | `extra_core: {bibcode, via, motivo[, fecha]}` (D-58) | candidato del chaining: `triage --drop … --reason` (#51) · **core del sujeto: `triage --drop-core … --reason` (#112)** |
| **fuente off-ADS** | `sources: {…, via, fecha, motivo}` (#111) · ya declarada en otro tema: `triage --accept-key` (#583) | `triage --drop-source … --reason` (#81) |

⛔ **`extra_core` fuerza la ENTRADA; `--drop-core` es su simétrico y faltaba (#112).** Un paper que
la lente dice core **no se podía sacar** (medido: 7 papers off-topic descartados con motivo seguían
siendo core corrida tras corrida). Una decisión de curación que el clasificador ignora en silencio es
peor que no tomarla: queda escrita, se lee como aplicada, y no lo está. Tres propiedades del carril,
cada una cerrando un modo de falla:
- **El carril es `sujeto`, no global.** La exclusión es del par `(paper, sujeto)`: lo que se saca de
  un tema de método por polisemia —"componentes independientes" de un tensor— puede ser legítimamente
  core de otro. Un descarte global decidiría por bóvedas que no son ésta.
- **El paper excluido queda VISIBLE**, con `via: manual-drop` y el motivo en `why_excluded`. Si
  desapareciera del registro, dentro de tres meses se leería como *«la búsqueda nunca lo encontró»*.
- **Los artefactos se borran** (PDF y `.txt`): si quedan, #108 los reporta como extracción pagada
  sin nota **para siempre**; la decisión queda versionada, así que borrar el artefacto no borra el
  juicio. ⛔ **En la nota que SE CONSERVA, `drop_core` re-apunta `pdf:`/`fulltext:` por verdad de
  disco (#217)** —a la copia que sobreviva, o a `null`—: dejarlos apuntando a un archivo que este
  mismo comando borró afirma algo falso sobre el disco. **La vista y la extracción no se tocan**: la
  lectura ocurrió; lo que cambió es que ya no hay contra qué re-verificarla, y **eso el lint lo
  dice** (backlog). La **nota** se borra **sólo si el paper no pertenece a otro sujeto Y no tiene
  extracción**; si no, se avisa por qué. Los `[[wikilink]]` que quedan rotos **no se reparan**:
  sería decidir por el usuario qué decía esa frase (#132).
- **El diff de re-clasificación lo respeta** (`lens_diff_offline`, `reclass_diff`): sin eso, cada
  cambio de lente vuelve a proponer lo que el usuario ya sacó, y la categoría se vuelve ruido que se
  deja de mirar.

INV-24 sigue en pie por la misma razón que con `extra_core`: core es `f(paper, lente)` **módulo
curación declarada**, y la curación es auditable —motivo obligatorio, fechada, versionada, viaja—.
Lo que no sería auditable es que el veredicto cambiara sin que nadie firme. El cuadrante que
faltaba —la fuente off-ADS **aceptada**— es el que más lo necesita: ahí **todo** entra por decisión
de alguien.

⛔ **`via` son DOS vocabularios, uno por carril (#266).** El párrafo que sigue describe el de
**`sources:`** (off-ADS); el de **`extra_core`** (ADS) vive en `lib_config.EXTRA_CORE_VIA`:
`usuario` · `triage` · `citado-por-corpus`. Miden ejes distintos — en off-ADS el eje es *quién
decidió*; en el carril ADS, **por qué mecanismo** entró un paper que la lente no marcó core.
Escribir el valor del otro carril hace que el loader **rechace duro**; lo vigila un test de paridad
doc↔código.

En `sources:`, `via` es **vocabulario cerrado y BINARIO** (#206): `usuario` (lo trajo una persona) ·
`descubrimiento` (lo propuso la cascada de `discover`). Mide **quién decidió**; no hay tercer valor.
De qué documento salió lo lleva **`motivo`**, obligatorio. El lint **bloquea** la entrada sin `via`
o sin `motivo`, el `via` fuera del vocabulario y el valor **retirado**. ⚠ El PDF que cierra un
`pending_source` no necesita `via` propio: ya entró con el suyo. ⛔ **Y lo declarado se CRUZA
contra su `doi` o la primera página del PDF al ingestar (`check_sources`, #353):** autor/año
desmentidos por Crossref **bloquean**, el resto es backlog; registra y no reescribe `sources:`.
⛔ **Y cuando el equivocado es el CATÁLOGO se FIRMA, no se corrige el dato correcto (#463):
`metadata_revisada: [{campo, declarado, catalogo, motivo, fecha}]`**, que
`check_sources.py <slug> --firmar <key> --campo <c> --motivo "<por qué>"` imprime listo para pegar
(propone y no escribe). Las otras tres salidas suponen que el equivocado es el repo y pedían publicar
una **atribución falsa** (`2012Naik`: Crossref perdió «Naik»). ⛔ **El drift `bibtex` ↔ frontmatter
(#397) lleva la MISMA firma, en la nota** (#483), vía `fetch_bibtex.py --paper <bib> --firmar
--campo <c> --motivo`. ⛔ **Cubre un ESTADO, no un campo:** vale mientras `declarado` y `catalogo`
sean los que firmó —si el catálogo se corrige, vuelve— y la firma vieja o rota **no se ignora** (D-4, #71).

⛔ **El carril off-ADS tiene salida hacia la ingesta** (#111): `python scripts/triage.py <slug>
--accept-source <doi> --via <via> --reason "<motivo>"` arma la entrada completa —metadata de
OpenAlex, archivo resuelto o `pending`, y la procedencia— **lista para pegar**; y
**`--promote-source <key> --bibcode <bib>`** migra a `extra_core` la fuente que tenía bibcode ADS,
preservando la curación (#353). Ninguno escribe `themes.yaml`.

#### A · Verify (chequeo claim↔fuente — skill `verify-citations`)

**Extensión propia de esta wiki** (el lint canónico de Karpathy no valida que la fuente respalde la
afirmación — sólo salud estructural). **Cuándo:** paso de cierre de **toda operación que escriba
prosa con `[[bibcode]]`** — antes de lint/commit. **La nota nace 100% verificada (D-5):** *"sin
verificar"* sólo puede aparecer después, por una edición; por eso el caso normal es que el lint
calle, y cuando habla hay algo real. El procedimiento (fan-out, prompts, barrera, resolución) vive
en el skill; acá va el contrato del artefacto.

**Qué hace:** descompone la nota en pares (afirmación, `[[bibcode]]`) —las filas de tabla y los
ítems de lista **heredan la cita del ámbito que los introduce**; las `SECCIONES_ESTAMPADAS` quedan
afuera, y en una `## Vista` también lo que el cosechador estampa sin afirmar nada (los rótulos
`**Ejes:**`/salvedades y el eje `_(sin datos)_`, #640: ninguna cita los respalda; las filas viejas
las descarta `write_verif_sidecar --reanclar`) y lo que predica sobre la NOTA y no sobre el paper
(#641: la línea de estado de la vista sin leer y la salvedad estructurada —`⚙ verificada` o
`(no evaluable: …)`—; la salvedad en PROSA sigue siendo par, y si habla del artefacto su salida es
estructurarla, #452)— y lanza **un subagente por FUENTE (#100)** que lee SÓLO ese PDF, juzga todos los pares que
la citan (grounding-first, prohibido de memoria) y devuelve **dos ejes separados** (D-59): un
`veredicto` de RESPALDO —`soportada|no-soportada|contradice`— y, aparte, la `condición` bajo la que
la fuente lo afirma. Más
**cita textual + nº de PÁGINA del PDF** (obligatoria; sin cita ⇒ no-soportada: tiene que tocar el
**contenido distintivo**, la cercanía temática no alcanza). `no-soportada` = la fuente **calla**;
`contradice` = **afirma lo contrario** → corrección o **disputa** (#71). Cada falla se **resuelve**
(bajar la afirmación a lo que dice la fuente, reasignar la cita, marcar `inferencia`, o taguearla).

⚠ Dos ejes de **grado** se eliminaron y no vuelven: **`parcial`** (1.39.0 — se descompone sin
pérdida en `soportada`+`condición` o `no-soportada`) y la **columna `Score` 0–10** (1.42.0).

⛔ **La condición se CLASIFICA, con vocabulario cerrado: `acota` | `contextualiza` (#221).** El
fan-out la puebla en casi todos los pares, así que *«resolvé cada condición»* sería la nota entera.
Test operativo: ***¿la afirmación queda falsa si se saca la condición?*** → **`acota`** (se resuelve
sí o sí, en un destino de vocabulario cerrado —`bloque` · `siguiente` · `regimen` · `inventario` ·
`huecos`, `lib_blocks.CONDITION_DESTINATIONS`, #576—) / **`contextualiza`** (va al reporte). Y es **columna, no
prosa**: el juez es estable en el eje textual y no exhaustivo en el de régimen, así que absorberla
sin rastro borra lo que hay que poder re-auditar. ⛔ **Clase UNA vez; la resolución la escribe
`write_verif_sidecar --resolver <ancla>[:<bibcode>]=<dónde>` (#427):** duplicada, la fila es
**irresoluble** y su conteo miente para siempre (41 de 957) — su migrador vive en el
tag `v1.411.3` (#624). ⛔ **Y se direcciona por el PAR, no por el ancla (#434):** el ancla
hashea el BLOQUE, así que un bloque que cita dos fuentes tiene dos filas con la misma; con clases
distintas la `acota` no se podía marcar resuelta por ningún medio (medidas: 5 de 20).
⛔ **Y la condición de una ronda posterior tampoco se pierde (#451):** rige el **último eslabón**,
como el veredicto de al lado (#450), y la ronda que trae una condición **distinta** se encadena con
un separador propio —`acota→resuelta: <dónde> · <vieja> ⟂ acota: <nueva>`, y la fila vuelve a contar
como pendiente, que es lo que es—. Comparar por **clase** descartaba cualquier `acota` que cayera
sobre una resuelta: medido, **55 condiciones de una ronda de 425 pares** no llegaron a su fila, una
de ellas diciendo que la nota se contradice consigo misma. El `⟂` es propio a propósito: acá el `→`
ya separa la clase de su resolución. Y el escritor **declara** la condición que no quedó vigente.

El subagente contesta además la **sobre-generalización** (#74: la fuente afirma bajo condiciones
que la nota no dice — no afirma falso, afirma **de más**) y, en transcripciones, la **completitud**
(una tabla truncada sin un solo error vuelve 100% soportada: afirma **de menos**).

⛔ **La TABLA vive en el HERMANO `<nota>.verif.md`, no en la nota (#344).** Medido: una nota de
entidad pesa ~72-75 k tokens y el **71-77 %** de esos bytes es esa tabla —que no es para el lector:
es para el lint y para re-auditar—, contra 16-21 k de contenido. En la nota quedan **la línea de
cabecera** (la afirmación, y lo único que le sirve a quien copia la nota), **las tres
sub-secciones** de hallazgos y un **puntero**. ⚠ Hermano en el mismo directorio, **no** un `.verif/`
con punto: con punto Obsidian lo esconde y el par deja de ser obvio. Las **anclas no cambian**:
hashean bloques **de la nota**. El par es un **iff** (INV-148) y el lint lo vigila con cuatro
categorías: tabla todavía adentro (`schema_retirado`), cabecera
sin hermano, hermano huérfano —las tres bloqueantes— y cabecera desincronizada de su tabla (INV-81
cruzando archivos: R-1, la escribe el paso de cierre). ⛔ **Una sola función resuelve dónde vive**
(`lib_blocks.verif_rows`) para los cuatro consumidores —lint, `make_notes`, `reverify_subset`,
`contrast`—. Un hermano **no es una nota** (`cfg.note_paths` lo saca de todo enumerador), pero sus
`[[bibcode]]` cuentan para los wikilinks rotos y los reescribe todo renombre; es la **séptima capa**
de `entity.py`.

**El bloque `## Verificación de citas`** — una fila por par, en el hermano:
`| # | Afirmación (extracto) | Fuente | Veredicto | Evidencia | Ancla | Hash fuente | Condición | Localizador |`
- ⛔ **Sin fila no hay dónde colgar el ancla**: colapsar las soportadas en prosa deja al lint sin
  distinguir "verificada" de "nunca se miró".
- ⛔ **Sólo `Afirmación (extracto)` se trunca (#226)**; `Evidencia` y `Condición` no, y `Evidencia`
  lleva su localizador **al final y completo** — el corte se lo lleva y apaga el cruce de #122, que
  sin él devuelve un 0 que se lee verde. ⛔ **El corte no cae dentro de `$…$`, `` ` ``, `[[ ]]` ni `«…»`**
  (#274b/#257c/#566: `lib_blocks.truncate_claim` retrocede al límite del bloque; sin borde seguro
  —el extracto que ABRE con `«`— devuelve la celda entera, nunca un `»` inventado). ⛔ **La celda lleva
  PROSA, nunca un `repr()`** (#274a).
- ⛔ **`Hash fuente` declara CONTRA QUÉ ARCHIVO se verificó: `txt:<sha10>` o `pdf:<sha10>` (#117).**
  La decisión la toma el verificador par por par, así que la declara la **fila**. En filas nuevas:
  `pdf:`. Sin prefijo = *no consta* y el lint **bloquea**. Excepción (#223): la fila `no verificable por extracción` **no declara
  archivo**, porque no hay ninguno.
- ⛔ **Documento largo leído del `.txt`: los DOS localizadores (#200)** — `pdf:` mentiría sobre qué
  se abrió y la línea sola rompe #80. ⚠ Desde #205 no se produce en filas nuevas.
- ⛔ **Un veredicto que exige acción NO queda registrado y sin resolver (#91):** `no-soportada` /
  `contradice` **pelados bloquean**. No cuentan `no verificable por extracción` ni la resolución
  anotada en la celda.
- ⛔ **Con DOS RONDAS, la segunda ANOTA, no pisa (#232):** `contradice→corregida`. Si pisara, el
  bloque final publicaría 0 donde hubo 3 `contradice`. Con más rondas la celda encadena (#274c).
  ⛔ **El veredicto VIGENTE es el ÚLTIMO eslabón, y la resolución va DESPUÉS de él (#450):** el
  mismo `→` encadena rondas y anota la resolución, y lo que los distingue es el vocabulario cerrado
  —`soportada→contradice` es una contradicción **abierta**, no una resuelta—. Leyendo *cualquier
  cosa* tras el separador como resolución, el bloqueante se apagaba y la cabecera partía por el
  **primer** veredicto: medido, 5 filas abiertas en 4 notas bajo un «0 contradicen», con
  `lint --cierre` en 0. La partición, los `(N resueltas)` y el re-anclaje de #366 van por el
  vigente; lo que eso dejaría de mostrar se declara (`revertidas`). ⚠ La anotación sigue siendo
  **texto libre**: es cómo se escribe un estado que el vocabulario cerrado no tiene (#316).
- ⛔ **La cabecera la genera el mismo código que lee la tabla** (`lib_blocks.verif_summary`,
  INV-81): los **cuatro** veredictos —que particionan— y, tras un **`—`**, `con_condicion` (eje
  ortogonal). Las **tres sub-secciones** van **aunque digan «ninguna»**: son el único rastro del
  triage de la corrida.
  ⛔ Su línea se lee **normalizada** y el fragmento, por la **plantilla que lo escribe** (#430):
  cruda, la adornada estampaba el placeholder **encima del triage** (10 en 4 notas). Red **por
  SECCIÓN** —la del lector no ve el nombre mal escrito—: nada escrito ahí desaparece sin que rehúse
  nombrándolo. Migrador `--restamp-section`.

**Los dos hashes (el ancla, D-4/D-20)** responden preguntas distintas: el **ancla** hashea el
**bloque markdown normalizado** que contiene la cita —reflowear no la mueve, cambiar un número sí; un
blockquote hard-wrapped es UN bloque (#224: por línea se podía reescribir el medio de una cita sin
vencer el par, y el sub-disparo es la única dirección prohibida); una fila sin `[[bibcode]]` propio
hereda el del caption— y el **hash de fuente** hashea el archivo que se **leyó** (desde #205, el
PDF), lo único que detecta que la fuente cambió sin que nadie tocara la nota. Los calcula
`lib_blocks.py`, el mismo código que después los chequea: **no se escriben a ojo**. ⛔ **Y el bloque escrito se re-parsea antes de publicarse (#284):** `lib_blocks.render_verif_table` escapa cada celda y **rehúsa** devolver un bloque cuya lectura no reproduce lo que se le escribió — sin esa puerta, reescribir una fila leída parte la fila y el ancla se lee de la columna equivocada.

**Salvedades de fuente:** `.txt` con header `source: ocr` → índice con salvedad (erra símbolos;
se cita del PDF, #544). `pdf_source: eprint` → una discrepancia numérica contra un valor
publicado es candidata a **diferencia de versión**, no se "corrige" la nota hacia el preprint. Si
una afirmación no aparece en el `.txt` (ecuación, tabla, escaneo): abrir el PDF; `no verificable
por extracción` es sólo para la fuente sin PDF ni `.txt` (#223/#595). Es **juicio de LLM**, robusto pero no prueba: su tasa de error se mide
con el **auto-benchmark** (`python scripts/bench_verify.py seed` siembra citas falsas deterministas,
el verificador las juzga a ciegas y `score` reporta el recall; nada de eso entra al vault).

**Qué es una `inferencia` y cómo se escribe (D-42).** Una afirmación que la bóveda sostiene y que
**ninguna fuente dice**: sale de combinar dos o más que sí. No es excusa para lo no verificado: es
la declaración de que el respaldo es un razonamiento, para que el consumidor la pese distinto. Se
escribe **nombrando sus premisas** —`(inferencia de [[b1]], [[b2]])`—: sin al menos un `[[bibcode]]`
**el lint la bloquea**. ⚠ El énfasis markdown alrededor no cambia nada (#276); lo que no cuenta es
otra palabra que empiece igual (`inferencial`).

**Regla dura — todo lo apuntable es chequeable:** toda afirmación fáctica va **citada `[[bibcode]]`
o marcada `inferencia`** — nada sin respaldo. ⛔ **Y la cita textual lleva su `[[bibcode]]` PEGADO
(#316/#325):** `«…» [[bib]]`, `«…» (p. 4) [[bib]]`, `«…» ([[bib]], p. 4)` (#488) o, en una fila,
la celda *Fuente*; con prosa en el medio es ambigua (la **mención** posterior robaba la cita: 6/12).
⚠ La matemática **parte** el chequeo como la elipsis (#326). Excepción: los valores de ground-truth (NEA) en
`stars/` no se verifican contra papers (su consistencia la chequea el lint); sólo se verifican
disputas y afirmaciones atribuidas a un paper. El lint reporta como backlog los conceptos e
hipótesis sin ninguna cita.

#### A · Auditoría de una FICHA (skill `audit-note`)

**El eje que ninguna otra capa mira: ¿esta ficha dice la verdad y se sostiene sola?** El lint chequea
salud estructural, `verify-citations` claim ↔ **su propia** fuente par por par, `find-contradictions`
claim ↔ claim **entre** fuentes, y `auditar` el **framework**. Falta el artefacto **completo**, y no
es teórico: sobre un concepto cerrado —`lint --cierre` en 0, 99 pares `soportada`— una pasada ad-hoc
encontró **más de 40 defectos**: la nota no era implementation-ready (y **cuatro de los cinco huecos
estaban en un `.txt` que la bóveda ya tenía**), dos filas **fusionadas** que hacían invisible una
afirmación verificada, una sección que se contradecía con otra 100 líneas después, y una afirmación
**falsa sobre el propio repo**.
**Cuándo:** a pedido explícito, **nunca** como paso de cierre — es caro por diseño y su valor está
en **garantizar** una ficha antes de apoyarse en ella. **Qué hace:** siete frentes en paralelo
—estándar de la nota (con la prueba operativa de *escribir el pseudocódigo desde la nota y anotar
dónde se traba*), la nota contra sí misma, integridad del artefacto, aritmética, cadena de verdad,
coherencia con el mundo declarado, y la nota contra su cadena—, cada uno declarando **su
población**; barrera; corrección **serial** volviendo a la fuente; y **re-verificación de lo
tocado** (#203). ⛔ **Lo que no se pudo cerrar sale
marcado en la nota** con la cuarta marca en línea (abajo), no en un reporte que se pierde.

#### A · Pasada de red (lo que cambia AFUERA — `scripts/sweep_external.py`)

Una bóveda afirma cosas sobre el mundo y el mundo cambia después del ingest. **Seis** cosas
caducan y se miran en **una sola pasada** —cinco desde 1.35.0, la sexta desde 1.46.0—: retracciones,
correcciones, **versiones**
(el preprint salió publicado → otro bibcode para el mismo trabajo, D-19), **snapshot web** (una
fuente web no tiene ni DOI ni bibcode: nada avisa que cambió, y como el archivo local **no** se
toca, el ancla de fuente tampoco se entera — es el modo de caducidad más silencioso),
**ground-truth** (NEA cambia valores entre releases, y el snapshot era un JSON congelado que
**nada** comparaba) y el **conteo de citas de la puerta 2** (#106, ver abajo). Si están repartidas,
se corren cinco y la sexta nunca.
⛔ **El hallazgo de VERSIONES sobrevive a la corrida (#298): `versions_disponible: <bibcode>`
estampado en la nota** (metadata, no un valor que la prosa citó) + backlog del lint con el
`--rename-paper`. Era la única de las seis que no dejaba nada en la bóveda, y **declara su
población** (3 de 138), porque *«cubrió: versiones»* sin denominador se lee como «se miraron todas».
⚠ Su hueco simétrico es backlog aparte: la nota con **bibcode publicado** que igual lee el preprint
(82 de 138) no tiene problema de identidad, así que ningún detector la ve.
⛔ **Y ese backlog se CIERRA con un comando (#436): `python scripts/replace_pdf.py <bibcode>
<ruta.pdf> --source publisher --reason "<motivo>"`.** Todo backlog que el lint nombra tiene que
tener una salida ejecutable, y la de la categoría más grande del repo (161 de 264 notas) mandaba a
`fetch_pdf --force`, que no aplica al caso normal —la copia del editor está tras paywall y la trae
el usuario—. Copia a **todos** los slugs, re-extrae **sólo ese** `.txt` (`extract_fulltext
--bibcode`: con el `--force` del slug entero, cambiar UN archivo vence las anclas de **todos** los
papers del tema), anula `eprint_version` y **emite el alcance de la re-verificación** (medido: 11
reemplazos → 76 pares). ⛔ La extracción queda **marcada** `_paginacion` —sus localizadores son de
un documento que ya no está— y se **re-pagina RELEYENDO el PDF** (`repaginate.py`, #494: el `.txt`
dice dónde ABRIR, la hoja responde), nunca con la página que el `.txt` deduce. ⛔ **Y firma
`pdf_reemplazo` en la nota, add-only, y AVISA si el entrante tiene menos páginas (#437):** la copia
del editor puede ser peor (7 páginas sin Supplementary contra 33 del preprint, con la ficha
citando §S1.1) — aviso y no rehúse, porque el que decide es quien mira.
⛔ **Y los slugs son la UNIÓN de PDF y `.txt` (#448):** D-18 trae el `.txt` sin el PDF, así que el
slug sin copia del PDF recibe el `.txt` regenerado —iterando sólo los PDF, el comando dejaba el
bloqueante D-18/D-20 que existe para cerrar (3 de 31)—.
⛔ **Y el REUSO entre slugs (D-18) deja una pregunta hecha, no una respuesta (#297).** Copiar el
artefacto que ya estaba bajo otro slug es correcto, pero importa a un sujeto nuevo un archivo cuya
**antigüedad nadie chequeó** — y la salida natural («si hubiera versión nueva la búsqueda habría
traído otro bibcode y D-19 los une») es falsa en el caso frecuente: el DOI del preprint identifica el
**depósito**, así que preprint y publicado **no** colisionan (#216). La línea del reuso declara `pdf_source` y fecha y dice que **no se chequeó** —con bibcode de revista
dice en cambio que la pregunta está contestada y lo cubre #298 / `acepta_preprint` (#549)—; el
detector se puede correr acotado (`sweep_external.py --bibcodes b1,b2` — unidades, no el corpus, y
**no** registra la pasada); y el lint lo levanta como backlog, junto con *«`_red.yaml` no existe»*
—una bóveda donde `sweep_external` nunca corrió no tiene **ninguna** de las seis caducidades
chequeadas, y eso no se veía en ningún lado—.
⛔ **Reporta, no aplica solo — con UNA excepción nombrada** (AUD-206): el diff se muestra y se
pregunta antes de tocar nada, porque un snapshot que se actualiza solo cambia valores **bajo los
pies de la prosa que ya los citó**. La excepción es **`retracciones`**: `check_retractions` estampa
`retracted:` / `corrections:` en las notas **sin preguntar**, a propósito — una fuente retractada
citada rompe la frontera dura, así que enterarse tarde es peor que el ruido de diff, y lo que
escribe es una **marca de metadata**, no un valor que la prosa haya citado. Los otros cinco no
escriben: versiones y web proponen el comando, ground-truth pregunta, citas-puerta2 reporta el
cruce. Lo automático es la consecuencia offline: al cambiar un `.txt`, el **ancla de fuente** (D-20)
marca sola los pares verificados contra él. El ground-truth **no** lo cubre esa ancla (no es un
`.txt`): al aplicar se registra `_cambios` en el JSON y el lint pide la marca `⚠desactualizado`. El
renombre preprint→publicado **nunca** es automático (reescribe wikilinks de toda la bóveda): se
propone el comando.
La caducidad se registra **versionada** en `vault/config/registro/_red.yaml` — "cuándo se miró
afuera" es información de la bóveda, no de la máquina. Un detector que **no pudo correr** se
declara y **no** entra en `cubrio`: el registro no puede afirmar haber mirado lo que no miró.

**Fuente retractada citada en prosa (D-47):** la afirmación **no se borra** —puede ser cierta por
otra vía—: se **marca en línea** con `[[bibcode]] ⛔retractada`. Sin la marca el lint **bloquea**. Un
`(retractada)` pelado daría falso positivo con cualquier mención en prosa.

**Ground-truth que cambió bajo la prosa (AUD-42):** el ancla de fuente (D-20) hashea
`raw/fulltext/**/*.txt` y **nunca** `raw/ground_truth/<slug>.json`, así que cuando NEA corrige un
valor la frase que ya lo citaba queda verde y **ninguna fila se entera**. Al aplicar un diff,
`sweep_external` deja `_cambios` en el JSON y el lint **pide la marca** `⚠desactualizado` pegada al
valor: no se borra, se hace visible.

**El conteo de citas que mueve la puerta 2 (#106 / INV-104).** La puerta 2 admite un paper como core
por `citation_count`: metadata del paper —INV-24 sigue en pie, el veredicto es re-derivable offline—
y la única que **cambia sola**: un paper puede volverse core sin que nadie edite nada. ⛔ La regla no es *"core no puede cambiar"* —sería falsa— sino **"todo
cambio de veredicto es visible y fechado"**. Se vigila por los dos lados, cada uno con su alcance:
**`lib_config.puerta2_cruces`** (offline, lo reporta el lint) compara el umbral vigente contra el
que guardó el registro —*"editaste el umbral"*— y **`sweep_external.sweep_citas`** re-consulta los
conteos —*"el mundo se movió"*—. Ninguno aplica nada. El umbral se persiste con
`query_ads.lens_used(meta)` y se compara con `in`, no por truthiness: un `fundacional_min_citas: 0`
(abre para todos) es una decisión y no se lee igual que no declararlo (no abre).

**Lo que no se pudo verificar queda MARCADO en la ficha (#225): `<afirmación> ⚠verificar en el PDF
(<qué se dudó>, <fecha>)`.** La producen `audit-note` y `contrast --validar` (#341) —una sola
definición, `lib_quotes.verificar_pdf_mark`— y tiene las propiedades de las otras: **no
destruye** la afirmación, es **visible**, **la levanta el lint** y **se saca cuando alguien la
verifica**, con la evidencia. El criterio es amplio a propósito: **ante la menor duda se marca** —
una marca de más cuesta abrir un PDF; una de menos deja a la bóveda afirmando algo falso con cara de
verificado. ⚠ No es excusa para no verificar: si
la fuente está en disco, se abre.

⛔ **El `log.md` NO afirma citas textuales (#391).** Una cita es una afirmación **chequeable por
máquina**, y la bitácora es el único lugar de `vault/wiki/` que ninguna capa de verificación audita
—`verify-citations` va nota por nota y no la lee—: medido, una entrada publicaba como cita textual
**con página** una frase que **invierte el sentido** de lo que dice el paper. La cita va **a su
nota**, donde el fan-out y las anclas la cubren; si una entrada necesita mostrarla para explicarla,
va dentro de un **blockquote**, donde es **mención y no afirmación** (#387, el caso reflexivo). Esa
exención es **estructural** —sale de `Block.kind`, no de olfatear un string— y la decide UNA función
(`lib_quotes.log_quote_exempt`) que llaman los dos chequeos (#386, INV-141). Vale **sólo en
`log.md`**: en una nota la corrección se hace editando.

⚠ Hasta 1.215.0 la salida era **marcar** la entrada (`⚠ corregido …`), y eso tenía dos problemas: la
marca era una convención en **texto libre que decidía un chequeo** —cada consumidor nuevo tenía que
aprenderla—, y escribirla *en la entrada vieja* **es editarla**, o sea que la escotilla rompía el
append-only que decía proteger. La marca sobrevive sólo como nota en prosa de que otra entrada
corrige a ésta (`make_notes --fix-key` la imprime lista para pegar, #355); ya no exime nada.

Éstas son las **cuatro únicas marcas en línea** del sistema: `(inferencia de [[bibcode]])`,
`[[bibcode]] ⛔retractada`, `<valor> ⚠desactualizado` y `<afirmación> ⚠verificar en el PDF`. ⚠ La
quinta, `⚠ corregido` en el `log`, **dejó de ser una marca** en #391: no exime ningún chequeo, es
prosa.

#### A · Propuestas (lo que el sistema sugiere y espera una firma — `scripts/proposals.py`)

⛔ **Una PROPUESTA no es deuda, y por eso tiene su propia superficie (#328).** La deuda falta y se
**agenda** —la reporta el lint—; una propuesta el sistema la sugiere y necesita que alguien **firme**.
Envejecen distinto: la deuda persiste hasta que se cierra, la propuesta **se pierde si nadie la lee
cuando aparece** (medido: el pedido de ampliar el `alcance` de un libro quedó en el `hueco` de uno de
43 JSON y lo vio alguien de casualidad). `python scripts/proposals.py [<slug>]` las junta con **su
motivo textual** —no una categoría: en seis meses sirve el motivo—, declara su población y declara
**lo que no puede barrer** (un eje descubierto en 3b vive en la conversación). Reporta y no aplica.
⛔ **Y cada categoría declara DÓNDE aterriza su firma y si el barrido la cruza (#435):** *cruzada*
(la refutación, contra `decisiones` del registro del sujeto), *no cruzable* (el `alcance` de
`themes.yaml` es texto libre — la fila trae el vigente al lado) o *se cierra sola*. Sin eso, una
propuesta ya firmada seguía en pantalla con el mismo `→` que alguien ya corrió —**60 de 62 eran
permanentes**— porque el productor leía un artefacto versionado y **no regenerable** (#311) mientras
la firma aterrizaba en otro lado. Lo firmado se lista **aparte** (AUD-207), nunca silenciado.
**Y la fuente ORIGINAL de un valor de segunda mano que la bóveda no tiene es una propuesta (#590):**
la vista marca «el número es de B» (#103) y el lint obliga a la ficha a decirlo (#279/#433), pero el
valor sólo se verificaba contra A. `missing_owners` resuelve el dueño por `[[bibcode]]` en la celda o
por apellido + año contra `first_author`/`year`, y lista los ausentes **rankeados por cuántos valores
dependen de cada uno** (medido: 1455 de 3388 en una bóveda real). Se cierra sola cuando la nota de B
existe; traerla es curación (`extra_core` / `append-knowledge`), nunca automático. La celda que no
nombra a nadie así es **no evaluable** y se cuenta aparte (D-43). El preprint citado casa con el
publicado si la celda lo **marca** (`submitted`, `in press`, `arXiv`…: año +1/+2) o por el año de un
alias de `versions[]`. ⚠ Sin marca no: «Mayor et al. (2008)» por 2009A&A...493..639M sale ausente
(validado: 3 de 26 en Almagesto-Tesis, 1 cerrado por la marca).
**Y cuando B SÍ está, el número se busca en su texto (`unconfirmed_second_hand`, #590):** las
cantidades específicas del valor de A contra **todos** los números del `.txt` de B, como redondeo
**o truncado** a la precisión con que A cita (3.24 por 3.2357 y 5.36 por 5.366 no son hallazgo).
⚠ El filtro de la celda de A (`lb.quantities`) **no** se aplica a B: borraba `[0.67, 2.97]` como si
fuera una referencia (devuelto por la instancia; 159 → 93 filas en Almagesto-Tesis). Lo que no aparece
es una propuesta —*abrí el PDF de B*—, agrupada por B, y **nunca acusa** (#318): el `.txt` pierde
tablas-imagen (#205), una calibración citada (Noyes 1984 para un $\log R'_{HK}$) no contiene el
valor que A calculó con ella, y apellido + año puede resolver al paper equivocado. **Lo verificado en
el PDF de B se firma en la nota de A (#591):** `segunda_mano_verificada: [{ref, que, valor,
localizador, motivo}]` (forma dura, D-58: sin `localizador` el lint bloquea) — la fila sale de lo pendiente y se
lista aparte (AUD-207), y la firma que no exime ninguna fila se propone sacar (#256). **La firma
cubre el valor que vio (#608):** si el `valor` de la fila cambió, o la firma no lo guarda, la fila
vuelve arriba como «re-firmá»; `que`/`valor` matchean como prefijo sólo con el `…` del corte
(`lib_config.signed_text_matches`, también para `segunda_mano_revisada`). **Sus campos
son texto (#592):** una lista, un mapa o el `<…>` de la plantilla cuentan como faltantes, igual en
las firmas hermanas (`lib_config.signature_text`), y todas —con `extra_core`, `acepta_preprint`,
`aliases_descartados`, `no_vista`, `no_sintetizado` y `cola_tema`— cargan por un solo
`lib_config.load_map_list` (#623).

#### A · Lint (chequeo de salud)

**Cuándo:** paso de cierre de **toda operación que escriba en `vault/wiki/`** (ingest,
append-knowledge, maintain, find-contradictions, query archivada, test de hipótesis), **antes de
commitear** y **después** del verify (resolver una cita no-soportada cambia la prosa); más una
pasada completa periódica. Es barato. Correr `python scripts/lint.py`.

⛔ **El catálogo completo —cada categoría, su severidad y cómo se cierra— vive en `docs/lint.md`.**
El reporte del lint es autodescriptivo (cada categoría nombra su resolución); esta sección fija las
reglas del gate que hay que saber antes de correrlo.

**Tres severidades** — bloqueante (exit ≠ 0), WARN (se revisa a mano) y backlog (deuda declarada;
se trabaja con `maintain`). No existe "informativo" (AUD-207): lo declarado-y-resuelto se reporta
**aparte**, nunca mezclado con la deuda real. Dos reglas del reporte:

- **⛔ No evaluado cuenta para el exit** (D-43): un chequeo que no pudo correr (`objective.yaml`
  ilegible, sin `git`) suprime su categoría normal — un `(0)` que nadie midió se lee como veredicto,
  y ése es el falso limpio que el lint existe para no producir. Misma doctrina en `query_ads`:
  rehúsa clasificar con una lente ilegible en vez de degradar a `{}`.
- **Cada categoría declara su población** (INV-40): `> sobre 412 notas de vault/wiki/`. Un `(0)` no
  distingue *«miré todo y no hay nada»* de *«no miré nada»*.

**Bloqueantes** (0 para cerrar; detalle y migradores en `docs/lint.md`), cada una con su clave:
chequeo que no pudo correr (`not_evaluated`, D-43) · wikilinks rotos (`broken`) · frontmatter no
parseable o con forma inválida (`fm_broken`) · papers retractados (`retracted`) · páginas huérfanas
(`orphans`; el `index.md` y la matriz, estampados, NO cuentan como link entrante, #249) ·
contradicciones ground-truth↔ficha, campo por campo (`contradictions`, #70) · masa inconsistente con
la m·sini implícita (`mass_issues`) · `thesis_links` sin página destino (`dangling_thesis`) ·
`disputes` mal formadas (`bad_disputes`, #71) o con `ref` sin destino (`dangling_disputes`) ·
schemas retirados (`schema_retirado`, #624: `topics:`, `busqueda:`, `bearing`, `symbols_lost`/
`fulltext_layout`, `## Extracción (LLM)` sin `vistas[]`, `planets[].disputes[]`, la tabla de
verificación dentro de la nota o con plantilla vieja, juicio de triage o extracción en `build/`) ·
`role` y todo campo de vocabulario cerrado del paper —`unidad_cita`, `pending_source`,
`pdf_source`/`fulltext_source` (#296)— fuera de su lista (`bad_roles`) · incoherencia `vistas[]` ↔
cuerpo (`vistas_vs_cuerpo`) · fila de tabla con más celdas que su encabezado (`forma_rota`, #227) ·
registro ilegible (`registro_ilegible`, AUD-131) · veredicto `no-soportada`/`contradice` sin
resolver (`verif_sin_resolver`, #91) · `Hash fuente` sin prefijo (`verif_sin_archivo`, #117) ·
duplicado por identidad (`identidad_dup`, D-19) o alias de `versions[]` con nota propia
(`alias_con_nota`, #229) · `inferencia` sin premisas (`infer_sin_premisas`, D-42) · fuente
retractada citada sin la marca `⛔retractada` (`prosa_retractada`, D-47) · `pdf_source` de editor con
`eprint_version` (`pdf_source_contradictorio`, #383) · paper sin `## Abstract` (`sin_abstract`,
#124/#277) · paper sin destino (`sin_destino`, D-23) · `status` de hipótesis fuera del vocabulario
(`bad_status`, D-37) · `decisiones[].decision` del registro fuera del vocabulario
(`bad_decision_value`, #636) · `sources:` sin `via`/`motivo` (`bad_sources`, #111) o con autor/año
que Crossref desmiente (`fuente_metadata_falsa`, #353) · par nota↔`.verif.md` roto (#344: cabecera
sin hermano `verif_sin_hermano`, hermano huérfano `verif_huerfano`; la tabla adentro es schema
retirado) · lente vacía, ningún paper puede ser core (`lente_rota`) · mismo bibcode con `.txt`
distinto entre slugs (`divergent_txt`, D-18/D-20) · driver `merge=ours` registrado (`merge_ours`,
#390) · `bibtex` sin `bibtex_source` (`bibtex_sin_fuente`, #397) o junto a su hueco declarado
(`bibtex_hueco_contradictorio`, #475) — la lista `SEV_BLOQUEANTE` de `scripts/lint.py` (AUD-237): si
agregás una, va acá con su clave (la cruza
`tests/test_conteos_publicados.py::test_la_enumeracion_de_bloqueantes_del_apendice_A_es_SEV_BLOQUEANTE`).

**La fuga de implementación** (regla #0) es **WARN**: heurística de alta señal, cada hit se revisa
a mano. No mira las `SECCIONES_ESTAMPADAS` (#214), y la exención no alcanza a `## Vista — <sujeto>`.

**El cierre toma el SUJETO: `python scripts/lint.py --cierre <slug>` (R-1, #121).** Un solo detector,
dos severidades: sin flag, las seis categorías `SEV_CIERRE` —pares de verificación vencidos
(`stale_pairs`, D-4/D-20), cobertura (`unverified`), cabecera del bloque (`verif_cabecera`),
`cita_inventada` (#318), `par_tema_sin_decidir` (#558) y `acota_abierta` (#651)— reportan como **backlog** (pasada periódica — y la nota «stale» lo es por el **conjunto
de anclas** de sus bloques citables, #445: la línea en blanco que el propio lint pide no dispara);
con `--cierre` **bloquean** — un par sin
verificar significa que no terminaste (D-5: la nota nace 100% verificada, así que "citas sin bloque"
no es deuda vieja). Con el slug, el alcance son las notas del sujeto (ficha/concepto + papers,
incluidos los retro-linkeados); ⚠ dos recortes deliberados: **el reporte no se acota** (la deuda
ajena se lista, marcada *«no frena»*) y **el alcance acota sólo la severidad de cierre** (un
bloqueante cuenta venga de donde venga). Slug inexistente → rehúsa (exit 2). Sin argumento, pasada
de cierre global. Los skills de cierre lo invocan con el flag; la higiene de `maintain`, sin él.

### A · Reglas de método 4-6 (las de operar la bóveda)

⛔ **Las reglas 1-3 (tests, dobles, mutación), la convención de idioma del código y las diez redes
viven en `docs/desarrollo.md` (#465):** se leen al escribir código del framework, que es operación
explícita del template; una instancia no edita framework (#377). La numeración no cambia. Las tres
que siguen rigen **operaciones de bóveda** y por eso se quedan:

4. **Un mapa que atribuye mal es peor que uno vacío**: el vacío se ve, la atribución falsa se lee
   como verdad. Vale para `docs/trazabilidad.md`, `docs/contrato.md` y cualquier tabla estampada.
   ⛔ **Todo chequeo que mire texto de una nota NORMALIZA EL MARKDOWN primero** (#168, #276, #283,
   #309): cuatro veces la misma ceguera —el adorno, el énfasis, el escape— y la cuarta dejaba al
   operador eligiendo entre un bug de renderizado y un backlog permanente.
5. **Cuando dos mediciones no reconcilian y no se puede re-medir, se DECLARA la discrepancia**; elegir en silencio es cómo un documento empieza a mentir.
6. **Fan-out para LEER, aplicador serial para ESCRIBIR, barrera antes de CONSUMIR — y lo escrito se
   RE-VERIFICA.** El aislamiento del fan-out no se toca; lo que no escala es la **escritura**: dos
   correctores sobre el mismo bloque lo corrompen en cadena (#197) y derivar trabajo de una etapa
   que todavía corre deja hallazgos que no mira nadie (#199). **Un solo escritor, y una barrera
   antes de que algo consuma resultados.**
   - ⛔ **El aplicador comparte la definición de «bloque» con quien produce los pares (#222)**: dos
     implementaciones de la misma regla ya costaron pares desaparecidos sin señal — la red barata es
     **contar los pares antes y después y abortar si bajaron**.
   - ⛔ **La cuarta cláusula (#203): el ciclo cierra en *corregir → re-verificar lo tocado*.** Un
     corrector que abrió la fuente escribió igual un valor falso nuevo, y lo cazó el ancla de
     rebote: un aplicador no valida lo que aplica.
   - ⚠ **Y ese ciclo NO CONVERGE solo (#282):** el ancla es de **bloque**, así que cada ronda vence
     los pares vecinos y produce trabajo del tamaño de la anterior. La salida **no es aflojar el
     ancla** (#224: el sub-disparo es la única dirección prohibida): es distinguir la corrección que
     **cambia lo que la afirmación dice** (se re-verifica) de la **derivada de la propia
     verificación** (se re-ancla, no se re-pregunta — salvo la fila que exigía acción,
     `no-soportada`/`contradice` vigente o `acota` sin resolver, que va a re-verificar, #539; y el par
     que un fix **reescribió**, con cualquier veredicto, si se pasa `--fixes <dir>`, #646). Lo emite `python scripts/reverify_subset.py
     <nota> --fixes <dir>` (#257): re-anclables / a re-verificar / filas huérfanas. ⛔ **Propone y no escribe**;
     empareja por **cobertura del extracto** (#226) y **nunca cruza `bibcode`** — llevar un
     veredicto de una fuente a otra sería fabricar la atribución que este framework más persigue.

Corolario que las cruza a todas: **una promesa que el sistema dejó de cumplir en silencio es peor
que una que nunca hizo.** Si al tocar algo se rompe una promesa declarada, eso **se anota**, aunque
no se arregle en el momento.

### A · Token / secretos

El token ADS va en `vault/config/ads_dev_key` (**gitignored** — nunca se commitea) o en la variable de
entorno `ADS_DEV_KEY`.
⛔ **El `mailto` del polite pool es OPT-IN y no sale de `git config user.email`.** OpenAlex, Crossref
y Unpaywall dan un tier de rate-limit más rápido a quien declara un email de contacto. Se declara en
`vault/config/mailto` (gitignored) o en `ALMAGESTO_MAILTO`; **sin declararlo no sale ninguna
dirección** y las tres APIs funcionan igual, en el pool público. Hasta 1.73.0 se tomaba el email de
git —dato personal entregado para autoría, no para egress a tres terceros—: medido el 2026-08-28,
doce llamadas lo llevaron embebido en la URL, y por lo tanto en cualquier `raise_for_status` y en
cualquier log de proxy. Token gratis en <https://ui.adsabs.harvard.edu/user/settings/token>.
`build/` y `outputs/` gitignored. PDFs por git-lfs (`vault/raw/pdfs/**/*.pdf`). El resto de
`vault/config/` **sí se commitea**, incluido `registro/<slug>.yaml` (es el punto: el juicio de
curación y el registro de búsqueda tienen que viajar).
