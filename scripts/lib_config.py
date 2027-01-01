"""Configuración compartida de los scripts de ingesta de la bóveda.

- Resuelve rutas del repo (sin asumir cwd).
- Lee el token ADS de vault/config/ads_dev_key o de la variable de entorno ADS_DEV_KEY.
- Carga vault/config/stars.yaml, vault/config/themes.yaml y vault/config/objective.yaml.
"""
from __future__ import annotations

import contextlib
import copy
import datetime as _dt
import html
import json
import os
import re
import shlex
import unicodedata
import sys
from pathlib import Path

import yaml

# Versión del framework Almagesto — ÚNICA fuente de versión del repo (bump MANUAL + tag git
# `vX.Y.Z` al bumpear). La consumen: el frontmatter `generator` de cada nota que genera make_notes
# (provenance: con qué versión se armó la ficha) y los User-Agent de los fetchers (no hardcodear
# "Almagesto/x" en ningún otro lado — lo vigila un test). Semver: 1.0.0 = contrato estable
# (schema de frontmatter/config/cadena); un cambio que rompa ese contrato exige major bump.
ALMAGESTO_VERSION = "1.420.2"

# PLACEHOLDER de `name` que trae el template en vault/config/objective.yaml. Es un placeholder
# explícito (no un nombre de ejemplo plausible: un objetivo real que coincida con el del ejemplo
# daría WARN permanente sin forma de apagarlo). El lint AVISA (WARN) mientras `name` siga siendo
# este string — la instancia no definió su objetivo (skill `setup`) y clasifica "core" con la
# regex del ejemplo. Mantener en sync con el YAML del template.
DEFAULT_OBJECTIVE_NAME = "<definir con el skill setup>"

ROOT = Path(__file__).resolve().parent.parent  # raíz del repo (andamiaje + bóveda)
VAULT = ROOT / "vault"                          # la bóveda: contenido (config/wiki/raw); Obsidian abre acá
CONFIG = VAULT / "config"
STARS_YAML = CONFIG / "stars.yaml"
THEMES_YAML = CONFIG / "themes.yaml"
OBJECTIVE_YAML = CONFIG / "objective.yaml"
ADS_KEY_FILE = CONFIG / "ads_dev_key"
MAILTO_FILE = CONFIG / "mailto"
# Registro de ingesta por sujeto (#51/#64): VERSIONADO (se commitea) porque guarda las dos cosas
# que `build/` no puede guardar. (a) `decisiones`: el juicio del triage —qué candidato del chaining
# se descartó y POR QUÉ—, que no es regenerable (un ads.json sí: se le vuelve a pedir a ADS; tu
# juicio sobre título+abstract, no). (b) `busquedas`: el registro reproducible
# de la búsqueda (query efectiva, fecha, límites y conteos — los 16 ítems de PRISMA-S llevados a lo
# que esta cadena hace), que antes no se escribía en ningún lado: la query de una estrella se armaba
# en memoria y se tiraba. Simetría que faltaba: los candidatos ACEPTADOS ya persistían en config
# (`extra_core`), los rechazados no.
# #80 · por qué una fuente declarada todavía NO está en disco. Vocabulario CERRADO y validado:
# se escribía verbatim en la nota, así que un typo entraba mudo y el lint lo listaba como
# precondición legítima — la familia de `role` y de `via`.
# Los tres primeros describen un FALLO de adquisición o de extracción; `adquisicion` describe algo
# distinto y que antes entraba forzado como `paywall`: un libro que el usuario va a conseguir no
# falló, tiene otra latencia. Todos llevan MOTIVO libre obligatorio — mismo argumento que el
# `--reason` del triage: lo que sirve en seis meses es el motivo, no la categoría.
PENDING_OK = ("paywall", "scan", "unextractable", "adquisicion")

# #80 · CÓMO se apunta dentro de una fuente. Vocabulario CERRADO; default `linea`.
# Todo el contrato de `verify-citations` asume un `.txt` que un subagente lee ENTERO y del que
# devuelve cita textual + nº de línea. Un libro de 700 páginas revienta ese fan-out, y «línea 18443»
# no es una referencia utilizable: la unidad tiene que ser página o sección. Es un eje distinto del
# `txt:`/`pdf:` de #117 —aquél dice QUÉ ARCHIVO se leyó, éste CÓMO se apunta adentro— y hacen falta
# los dos: el `.txt` de un libro tampoco se cita por línea.
UNIDAD_CITA_OK = ("linea", "pagina", "seccion")

# #296 · DE QUÉ DOCUMENTO salió la lectura, y CÓMO se extrajo el índice. Vocabularios CERRADOS —la
# familia de `role`/`pending`/`unidad_cita`— y hasta ahora los únicos dos declarados cerrados en
# `CLAUDE.md` que nadie validaba. No es cosmético: el campo DECIDE LECTURAS —`eprint` dice que las
# citas son contra el preprint, así que una discrepancia numérica es candidata a diferencia de
# versión— y un valor fuera de vocabulario cae por el `else` de todo `== "eprint"` en silencio.
# ⚠ #363: hasta 1.111.0 ese `else` eximía además del chequeo de cita textual; #275 la sacó y nueve
# lugares (éste incluido) siguieron afirmándola 59 versiones menores.
# ⚠ `null`/ausente es el valor legítimo para **desconocido**, que NO es «publicado» (#57).
PDF_SOURCE_OK = ("eprint", "ads", "publisher", "web")
FULLTEXT_SOURCE_OK = ("pdftotext", "ocr", "web")

# D-37 · en qué quedó una hipótesis. Vocabulario CERRADO: `status` es lo ÚNICO que un consumidor lee
# para decidir si se apoya en ella, y en prosa libre no dice nada.
#
# ⚠ Vive acá, no en `lint.py`, desde #175: el GENERADOR (`make_notes.write_concept_note`) escribía
# `active` mientras el VALIDADOR tenía la lista, así que toda hipótesis nueva nacía con un
# bloqueante que la máquina se fabricaba sola. Con una sola declaración eso no se puede repetir.
HYP_STATUS = ("abierta", "sostenida", "disputada", "refutada")
HYP_STATUS_INICIAL = HYP_STATUS[0]      # una hipótesis recién planteada no está sostenida ni refutada

# #73 · qué TIPO de aporte es el paper. Chico y cerrado a propósito: el rol define QUÉ OPERACIÓN de
# contraste corresponde entre dos papers, y un valor libre no la determina.
ROLES = ("fundacional", "aplicacion", "arbitro")

# #636 · `decisiones[].decision` del registro (D-52). Cerrado: los lectores comparan contra
# `descartado`, así que un typo (`descartada`) deja la curación muda y el paper vuelve a ser core.
# La escribe `save_decisiones` (rehúsa el valor fuera de lista) y la valida el lint (bloquea).
DECISIONES = ("descartado", "aceptado", "anulada")
DESCARTADO, _ACEPTADO, ANULADA = DECISIONES

REGISTRO = CONFIG / "registro"

# raw/ = fuentes inmutables (el LLM lee, no modifica) | wiki/ = el LLM escribe y mantiene
RAW = VAULT / "raw"
WIKI = VAULT / "wiki"
# build/ y outputs/ son scratch del tooling (gitignored, regenerable): viven en la raíz del
# repo, FUERA de vault/, para no contaminar la bóveda de Obsidian. Resolver vía cfg.ROOT.

PDFS = RAW / "pdfs"
FULLTEXT = RAW / "fulltext"
#: #311 · las EXTRACCIONES del fan-out. Viven en `raw/` —versionadas, viajan— y no en `build/`,
#: porque la regla de oro del scratch es «`build/` guarda lo REGENERABLE» y una extracción no lo es
#: en ese sentido: un `ads.json` se recupera con una llamada HTTP, una extracción cuesta volver a
#: leer el PDF con un LLM. Convive con
#: `fulltext/`, que también lo produce esta cadena y también es inmutable una vez escrito.
EXTRACCION = RAW / "extraccion"
GROUND_TRUTH = RAW / "ground_truth"

# Marcas de provenance en la PRIMERA línea de un .txt de fulltext/ — las escriben
# extract_fulltext (OCR) y fetch_web (snapshot); las lee make_notes para estampar
# `fulltext_source` en la nota (ocr|web; sin marca = pdftotext). Un solo lugar de verdad:
# si cambia el header, cambia acá.
FULLTEXT_OCR_MARK = "# Almagesto — fulltext por OCR"
FULLTEXT_WEB_MARK = "# Almagesto — snapshot web"

# Marca que arXiv estampa en el margen de CADA página del PDF que sirve
# ("arXiv:2201.01234v3 [astro-ph.EP] 5 Jan 2022"; los IDs viejos son "astro-ph/0601123v2").
# Es la señal de DISCO de que el .txt salió del **eprint** y no de la versión publicada (#57):
# no depende de que el fetcher haya dejado registro, así que funciona retroactivamente sobre un
# corpus ya bajado. Importa porque `verify-citations` promete que la cita textual son "las palabras
# reales del paper" y un v1 pre-referato puede decir otra cosa que el publicado.
# ⛔ #511 — el SELLO del margen lleva FECHA detrás del id (`arXiv:1306.6074v1 [astro-ph.EP] 26 Jun
# 2013`; los viejos `astro-ph/0209466 … 23 Sep 2002`, sin categoría); una cita de la bibliografía
# (`2013, arXiv:1111.5019v2`) no. En un documento de ≤2 páginas el alcance es el documento entero y
# la primera cita se leía como sello: `pdf_source: eprint` falso y el `arxiv_id` de OTRO paper.
ARXIV_STAMP_RE = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?"
                            r"(?=\s*(?:\[[^\]]+\])?\s*\d{1,2}\s+[A-Z][a-z]{2}\s+\d{4})",
                            re.I)
ARXIV_STAMP_SCAN_CHARS = 4000     # piso: la marca está en el margen, y `pdftotext` la ubica donde
ARXIV_STAMP_SCAN_PAGES = 2        # quiera dentro de la página — ver `arxiv_stamp`


def bare_doi(doi: str | None) -> str | None:
    """`https://doi.org/10.1/A` or `doi:10.1/A` → `10.1/a`: the form in which two DOIs compare."""
    if not doi:
        return None
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", doi.strip(), flags=re.I).lower()


def arxiv_stamp(text: str) -> str | None:
    """The eprint version ("v3", or "" when the stamp carries none) if `text` shows the arXiv stamp
    in its first pages; None otherwise.

    ⚠ AUD-164 / INV-29 — the scope is defined by **page**, not by a fixed character budget. The
    stamp sits in the side margin and `pdftotext` emits it wherever it falls inside that page's
    flow: a two-column paper's first page comfortably exceeds 4000 characters, and there the fixed
    cut left a **preprint** classified as `publisher` — which is exactly the distinction #57 exists
    to draw, because with `eprint` a numeric discrepancy is a candidate version difference rather
    than an error in the note.

    The scope is still bounded, on purpose: the stamp appears on **every** page, so two are plenty,
    and reading the whole paper would pick up the `arXiv:` ids of the bibliography — which belong
    to OTHER works and would turn any paper into an eprint. The 4000-character floor covers a
    `.txt` with no page breaks (a single-page OCR, a web snapshot)."""
    m = _arxiv_stamp_match(text)
    return (m.group(2) or "") if m else None


def _arxiv_stamp_match(text: str):
    """The stamp's match inside its scope (see `arxiv_stamp`): ONE scope for both readers (#697)."""
    alcance = "\f".join(text.split("\f")[:ARXIV_STAMP_SCAN_PAGES])
    if len(alcance) < ARXIV_STAMP_SCAN_CHARS:
        alcance = text[:ARXIV_STAMP_SCAN_CHARS]
    return ARXIV_STAMP_RE.search(alcance)


def arxiv_stamp_id(text: str) -> str | None:
    """The arXiv ID of the stamp (`2306.11263`), from the SAME match as `arxiv_stamp` (#426).

    ⛔ The regex captured two groups and the reader returned only the second, so the very disk read
    that stamps `pdf_source: eprint` + `eprint_version` had the `arxiv_id` in hand and threw it
    away; the id is recoverable from the note's own `.txt`, with no network.

    What makes the id as trustworthy as the version is that they come from the same match: the
    two-page scope (AUD-164 / INV-29) exists precisely so the `arXiv:` ids of the bibliography —
    which belong to OTHER works — are never read. If that guarantee is enough for
    `eprint_version`, it is enough for the id.

    ⚠ Kept as a separate reader on purpose: `arxiv_stamp` returns `""` for a stamp with no version
    and `None` for no stamp, and that distinction decides `pdf_source`. Folding both into one
    return would make every caller re-derive it."""
    m = _arxiv_stamp_match(text)
    return m.group(1) if m else None


def _snapshot_header(path, patron: str) -> str | None:
    """Group 1 of the first of the 8 header lines of a web snapshot matching `patron`, or `None`
    (missing file, or the header does not carry it). The header is written by `fetch_web`."""
    try:
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[:8]:
            m = re.match(patron, line)
            if m:
                return m.group(1)
    except OSError:
        pass
    return None


def snapshot_url(path) -> str | None:
    """`source_url` del header de un snapshot web, o `None`. Gemelo de `snapshot_retrieved`: el
    header lo escribe `fetch_web` y el parser vive acá, un solo lugar de verdad. Lo necesita el
    quinto detector de la pasada de red (D-41): para saber si la página cambió hay que saber **qué
    página era**, y esa URL está en el `.txt`, no en la nota (que puede no existir)."""
    return _snapshot_header(path, r"source_url\s*:\s*(\S+)")


def snapshot_retrieved(path) -> str | None:
    """Fecha `retrieved` (AAAA-MM-DD) del header de un snapshot web de fulltext/, o None si el
    archivo no existe o no la trae. El header lo escribe fetch_web (FULLTEXT_WEB_MARK); el parser
    vive acá —un solo lugar de verdad, como las marcas— porque lo comparten fetch_web (reuso de
    la fecha al re-correr sin --force) y make_notes (#34: la nota debe estampar `accessed` = la
    fecha del snapshot en disco, no la de hoy)."""
    return _snapshot_header(path, r"retrieved\s*:\s*(\d{4}-\d{2}-\d{2})")

# ── secciones ESTAMPADAS por la máquina (D-11 / INV-81) ──────────────────────────────────────────
# No son prosa: son metadata materializada. Vive acá y no en cada consumidor porque son TRES los
# módulos que necesitan el mismo recorte —`lint` (proxies y cobertura), `make_notes` (¿está citado
# en esta ficha?) y `lib_blocks` (el fan-out de verify-citations)— y hasta 1.38.1 cada uno tenía su
# propia copia, con listas DISTINTAS: la de `make_notes` no incluía `## Planetas` ni
# `## Verificación de citas`, y `lib_blocks` no tenía ninguna. Es la red #2 aplicada: si N módulos
# prometen la misma forma, se declara una vez.
#
# El modo de falla que cierran: un artefacto que se mide a sí mismo siempre da el resultado que su
# propia existencia produce: sin el recorte, `lib_blocks.pairs_of` cuenta las filas de tabla como
# pares (afirmación, bibcode) y `verify-citations` lanza subagentes sobre metadata.
SECCIONES_ESTAMPADAS = ("## Planetas", "## Papers", "## Métodos aplicados a esta estrella",
                        # #250 — la sección de indicadores es ESTAMPADA: sin esto `solo_prosa` no
                        # la descuenta, sus `[[links]]` cuentan como citas de prosa y contaminan el
                        # proxy de «planeta discutido» — el falso limpio permanente que el lint
                        # documenta para `## Planetas`.
                        "## Indicadores de actividad esperados",
                        "## Papers que tocan este tema (auto)", "## Excluidos por el filtro",
                        "## Verificación de citas",
                        # #425 — el roll-up de datos públicos (#424). La elección es EXPLÍCITA y es
                        # la que su propio contrato ya declaraba: el hecho se afirma —y se
                        # verifica— en la nota del PAPER, contra su PDF; acá sólo se agrega. Fuera
                        # de la tupla, el `[[bibcode]]` que el propio estampado escribe hacía que
                        # `_estado_paper` reportara `sintetizado` sin una línea de prosa y
                        # **silenciaba la red de #75** en esa
                        # población; además cada fila pedía verificación propia en la ficha, con un
                        # ancla que se vence en cada re-estampado.
                        "## Datos públicos",
                        # #429 — el CUARTO roll-up estampado: la matriz método × estrella, que hasta
                        # ahora prometía «la mantiene el LLM» sobre algo que no era derivable. Cada
                        # celda es un `[[bibcode]]` que escribió la máquina desde `methods`, no una
                        # afirmación de la bóveda: fuera de la tupla, sus filas pedirían un par de
                        # verificación cada una —con un ancla que se vence en cada re-estampado— y
                        # el scan de fuga las miraría (#214).
                        "## Matriz método × estrella",
                        # #124 · las ayudas de lectura de una nota de paper: el original de la
                        # fuente y su traducción. Ninguna es una afirmación de la bóveda, así que el
                        # fan-out no tiene qué contrastar. ⛔ La regla que las acompaña: **son ayuda
                        # de lectura, nunca fuente de la que citar** — si citás, citás del original
                        # con su página.
                        # ⚠ Las traducciones se llaman `## Traducción …` y NO `## Abstract (es)`:
                        # ese nombre volvía a `## Abstract` un **prefijo** del suyo, y
                        # `section_start` tolera a propósito un sufijo que arranca con puntuación
                        # (lo necesita para `## Vista — X (2026-08-27)`). Con
                        # sólo la traducción presente, el guard del verbatim la daba por el original
                        # y no lo estampaba **nunca** — dejando a `note_lens_text` sin abstract para
                        # siempre. Es la trampa de prefijo de #176, instanciada en el vocabulario
                        # propio del framework; se saca renombrando, no aflojando el cortador.
                        # ⚠ Los nombres van COMPLETOS (#214): con `## Traducción` pelado, el
                        # sufijo del encabezado real (« del abstract») empieza con letra y la regla
                        # de sufijo de INV-98 lo rechaza — así que las traducciones NO quedaban
                        # exentas en `_es_estampada`, mientras el `startswith` pelado de
                        # `lib_blocks` (la regla vieja) sí las eximía. Dos copias de la misma regla
                        # con semánticas opuestas: cada consumidor veía un conjunto distinto de
                        # secciones estampadas, que es exactamente el bug de la regla de método nº2.
                        "## Abstract", "## Conclusiones",
                        "## Traducción del abstract", "## Traducción de las conclusiones")


def _es_estampada(linea: str) -> bool:
    """¿Este encabezado es de una sección que estampa la máquina?

    ⛔ **Misma regla de sufijo que `section_start`, no un `startswith` pelado.** Ésta era una copia
    con la regla vieja: `## Papers` es prefijo de `## Papers relevantes para el método`, así que una
    sección PROPIA con ese nombre se saltaba entera: la nota perdía toda su
    prosa, lo que (a) apagaba en silencio el gate R-1 —`unverified` mira si hay citas en prosa— y
    (b) además reportaba algo **falso**: *«concepto sin citas `[[bibcode]]`»* sobre una nota que sí
    las tiene. Es la trampa de #176, que se arregló dentro de `section_start` y no llegó acá.

    Un sufijo es puntuación, nunca más palabras: `## Papers (25 · 16 sintetizados)` sí,
    `## Papers relevantes…` no. Y nunca `-`/`_` pegados (#506): `## Papers-clave` es otro nombre
    (#659 — esta copia no lo aplicaba; ahora las dos llaman a `_header_suffix_ok`).
    """
    #  @inv INV-98
    return any(linea.startswith(h) and _header_suffix_ok(linea[len(h):])
               for h in SECCIONES_ESTAMPADAS)


# ── INV-63 · el schema de cada tipo de nota, declarado UNA vez ────────────────────────────────────
#
# Hasta 1.74.0 el schema vivía en la prosa de `CLAUDE.md` y se chequeaba campo por campo, ad-hoc:
# no había forma de preguntar «¿esta nota cumple el schema de su tipo?», que es la mitad del P0 que
# faltaba (la otra —la forma que EVADE los chequeos— ya bloquea vía `fm_broken`).
#
# ⚠ Lo que se exige es que la CLAVE esté, no que tenga valor. Un `null` es el caso normal y a
# propósito: el espejo #70 deja en `null` lo que la autoridad no trae, y rellenarlo con literatura
# está prohibido. Exigir valor convertiría el chequeo en lo contrario de lo que el contrato manda.
#
# La lista es exactamente la que ESCRIBEN los writers de `make_notes`, no una copia de la prosa: así
# el enunciado «toda nota generada lo cumple» es verdadero por construcción y lo que el detector
# encuentra son notas anteriores al campo, que es deuda real. Backlog, no bloqueante (decidido con
# el usuario, 2026-08-28): el corpus viejo tiene notas incompletas por diseño y un bloqueante nace
# en rojo sobre trabajo correcto — el falso positivo que erosiona la categoría entera.
#: #124/#277 · lo que va en `## Abstract` cuando el catálogo no devolvió ninguno. La sección es
#: OBLIGATORIA aunque el contenido falte: es la capa auditable del cuerpo, y su ausencia y su vacío
#: se arreglan distinto (una nota sin la sección no se puede re-clasificar offline; una con el
#: placeholder está esperando que el cosechador la complete desde el PDF).
#: #205/#269 · dónde se apunta un valor. Vive una sola vez porque la escriben DOS artefactos —el
#: prompt de extracción y la plantilla de la vista que se estampa en la nota— y divergieron: el
#: stub siguió mandando citar por nº de línea del `.txt` durante 40 versiones después de que #205
#: hiciera del PDF la fuente, publicando dentro del vault la doctrina retirada.
#: #496 · y esa página no siempre es un ENTERO: A&A Letters imprime `L43`, ApJL `L24`, MNRAS
#: Letters `L1`. Se escribe como la muestra la hoja, con su prefijo — plegarlo a `45` sería citar
#: otra página del mismo documento (A&A numera el cuerpo y las Letters por separado).
#: #500 · PARA QUÉ existe el localizador, que es lo que decide su forma: para que quien chequea la
#: afirmación la ENCUENTRE en el PDF que hay en disco. #492 lo fijó en la página **impresa**
#: razonando sobre un consumidor que copia el número a su `\citep[p.~N]` — ese consumidor no
#: existe en el campo de la bóveda (en astronomía se cita el paper, y a lo sumo la sección o la
#: figura), y la convención cobró deuda sobre el uso que sí ocurre. Por eso manda lo que
#: sobrevive al cambio preprint→editor —sección,
#: figura, tabla, ecuación— y la página queda como pista, en la numeración que sea.
REGLA_LOCALIZADOR = (
    "el **localizador** es lo que hace **encontrable** la afirmación en el PDF que hay en disco — "
    "**sección, figura, tabla o ecuación primero** (sobreviven al cambio preprint→editor) y la "
    "**página** como pista, en la numeración que sea —la que muestra la hoja o el índice del PDF—, "
    "con su **prefijo** si lo lleva (`p. L45` en Letters, #496) y, si querés, diciendo cuál "
    "(`p. 7 [índice del PDF]`, #500); `L1234` sólo en fuente web o documento "
    "largo (#80/#200), y `Fig. N, p. M` en lectura de gráfico (#195). El `grep -n` sobre el `.txt` "
    "sirve para **ubicar** dónde mirar, no para citar")

ABSTRACT_PLACEHOLDER = "_(no disponible)_"
#: #639 — the catalogue copy that arrives AFTER classification, in a note declaring `sin_abstract`
#: (history, AUD-203: never removed). Same explanation as the harvester's #416 line, for the
#: catalogue lane. Goes AFTER the abstract: #216 deduplicates by the section's opening.
CATALOGO_SIN_ABSTRACT = (
    "_(copia de catálogo llegada después de clasificar: el frontmatter sigue declarando "
    "`sin_abstract` porque así se **clasificó** el paper.)_")


def catalog_abstract(abstract: str, fm: dict) -> str:
    """The catalogue abstract to write into an existing note, explained if it declares `sin_abstract` (#639)."""
    return f"{abstract}\n\n{CATALOGO_SIN_ABSTRACT}" if fm.get("sin_abstract") else abstract

SCHEMA_NOTA = {
    # #272 — `mass_msun` es el campo con más consecuencias aguas abajo después de `planets[]`:
    # m·sini ∝ M★^(2/3), así que el rango 0,699–0,78 M☉ que la literatura publica mueve cada masa
    # mínima un 7,6 %. NEA ya lo arbitra (`_autoridad.mass_msun`), y sin lugar en el frontmatter la
    # ficha declaraba un HUECO de arbitraje sobre un campo para el que su propia autoridad tiene
    # valor. Rige el espejo puro (#70): lo copia el script, `null` si NEA calla, y no se rellena con
    # literatura. `Vmag`/`ra_deg`/`dec_deg` NO entran: no cambian ninguna lectura de una señal RV.
    "star": ("name", "slug", "aliases", "simbad_id", "spectral_type", "teff_K", "dist_pc",
             "P_rot_days", "mass_msun",
             "activity_indicators_expected", "planets", "disputes", "data_local",
             "methods_applied", "tags"),
    "paper": ("bibcode", "title", "first_author", "n_authors", "year", "arxiv_id", "doi",
              "bibstem", "stars", "facets", "keywords", "methods", "thesis_links", "role",
              "citation_count", "pdf", "fulltext", "fulltext_source", "pdf_source",
              "tags"),
    "concept": ("name", "aliases", "disputes", "tags"),
    "hypothesis": ("name", "status", "tags"),
}


def missing_schema_fields(tipo: str, fm: dict) -> list:
    """Keys that `tipo`'s schema declares and this note does not carry.  @inv INV-63

    Presence, not value: see the comment on `SCHEMA_NOTA`. An unknown type returns `[]` — there is
    no schema to measure it against, and inventing one would be worse than not checking."""
    return [k for k in SCHEMA_NOTA.get(tipo, ()) if k not in fm]


_TABLE_SEP_RE = re.compile(r"^\s*\|[\s:\-|]+\|\s*$")


def _unfenced_lines(body: str) -> list:
    """The lines of `body` with every fenced block (```, fences included) blanked out, same count.

    ⛔ ONE rule of «what is a table» for the two INV-149 checks (AUD-410): a pipe table inside ```
    is an example, not an artefact. `split_table_rows` skipped it and `table_shape_issues` did not,
    so the same example blocked through one and passed through the other."""
    out, fenced = [], False
    for ln in body.split("\n"):
        if ln.strip().startswith("```"):
            fenced = not fenced
            out.append("")
            continue
        out.append("" if fenced else ln)
    return out


def split_table_rows(body: str) -> list:
    """Runs of `|`-rows with NO separator line under their first one: a SPLIT table (#486).
    `[(line_no, n_rows)]`, 1-based over the whole file (the `grep -n` convention, #29).

    ⛔ A table is a table because of its HEADER. A blank line in the middle leaves the rows below
    without one, so they stop rendering: the reader sees a paragraph with literal pipes. And no
    layer saw it, because every table check compares each row **against its header** (#227) and
    there is none — `split_blocks` still labels them `kind='fila'`, so the anchor, `verif_rows` and
    the blocking check of #227 all take them for good rows — an `acota` can be marked RESOLVED
    pointing at rows the reader cannot read.

    Fenced blocks are skipped: a pipe table inside ``` is an example, not an artefact.

    @inv INV-149"""
    out, i = [], 0
    lineas = _unfenced_lines(body)
    while i < len(lineas):
        if not lineas[i].strip().startswith("|"):
            i += 1
            continue
        j = i
        while j < len(lineas) and lineas[j].strip().startswith("|"):
            j += 1
        bloque = lineas[i:j]
        # ⛔ Una corrida de UNA sola fila también es huérfana: es el caso de la fila suelta que
        # quedó del otro lado de la línea en blanco, no un encabezado al que le falta el separador.
        if not (len(bloque) > 1 and _TABLE_SEP_RE.match(bloque[1].strip())):
            out.append((i + 1, len(bloque)))
        i = j
    return out


#: #487 — el motivo que `query_ads --extra-only` escribe en el `ads.json`. Vive acá, al lado del
#: predicado que lo lee, para que la clave y su texto no queden en dos archivos: el productor la
#: escribiría igual con otro nombre y el lector se volvería mudo sin que nada fallara.
ADS_PARCIAL_KEY = "parcial"
ADS_PARCIAL_EXTRA_ONLY = ("`--extra-only`: sólo los bibcodes de `extra_core`, NO el universo "
                          "del tema")


def ads_parcial(data) -> str:
    """Why this `ads.json` is NOT the subject's universe, or `""` (#487).

    ⛔ A PARTIAL run cannot erase the snapshot of a complete one. `--extra-only` re-fetches only the
    bibcodes of `extra_core`, so its `ads.json` is legitimate and its universe is **not** the
    theme's: the next `make_notes` re-stamped `## Excluidos por el filtro` **empty** and the note
    lost the only in-note channel for catching a false negative of the lens.

    The guard of #481 cannot see it, and that is not a bug of its own: it compares
    `busquedas[-1].n_total` against the file's records, i.e. it catches *«this `ads.json` is from
    ANOTHER run»*. Here both numbers are the same —the partial run agrees with itself— so what is
    missing is **declared** in the file instead of inferred from a count.

    One predicate, two readers (`excluded_table` does not publish a partial snapshot as if it were
    the universe; `stamp_excluded` does not erase the one already there)."""
    if not isinstance(data, dict):
        return ""
    return str(data.get(ADS_PARCIAL_KEY) or "").strip()


class UnreadableAds(RuntimeError):
    """`build/<slug>/ads.json` exists but is broken (#678, #683).  @inv INV-172"""


def load_ads(slug: str) -> dict | None:
    """The subject's `build/<slug>/ads.json`: `None` when there is no file, the mapping otherwise.

    ⛔ #678 — ABSENT is not CORRUPT. Absent is a legitimate state (`build/` is scratch: each reader
    decides what «no run» means for it); a file cut by a Ctrl-C halfway is not an empty corpus, so
    it raises `UnreadableAds`, which `cli_exit` turns into a clean refusal. Eleven readers used to
    build the path and `json.loads` by hand: the broken file reached them as a traceback, or —where
    someone guarded it— as «nothing there».

    #683 — broken also means «an object without a `records` list», the minimum shape every reader
    uses: it passed as healthy, `triage` read it as «0 core, nothing pending» and the fetchers died
    with `KeyError`. Every sweep over `build/*/ads.json` reads through here too.  @inv INV-172"""
    f = ROOT / "build" / slug / "ads.json"
    if not f.exists():
        return None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        why = ("" if isinstance(data, dict) and isinstance(data.get("records"), list)
               else "no trae `records` como lista" if isinstance(data, dict)
               else f"es un {type(data).__name__}, no un objeto")
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        why = type(exc).__name__
    if why:
        raise UnreadableAds(f"`build/{slug}/ads.json` no se puede leer ({why}): no es un corpus "
                            f"vacío, es un archivo roto. Re-corré `{query_ads_cmd(slug)}`.")
    return data


def table_shape_issues(body: str) -> list:
    """Table rows with MORE cells than their header (#227, AUD-409). `[(line_no, got, want)]`.
    Fenced blocks are skipped, as in `split_table_rows` (AUD-410).

    @inv INV-149

    ⛔ **The artefact is what travels.** A row with more cells than its header does not render —
    GFM drops the excess— so the content is lost *in the reader's view* while still being there
    for every tool that parses the file — a verified pair can certify a claim its own artefact
    does not show.

    Nothing looked at this. The lint parsed table cells in exactly two places, both counting
    content, never shape; `verify-citations` checked the fused row's text without noticing the row
    does not render.

    Line numbers are 1-based over the WHOLE file, the `grep -n` convention of this repo (#29).
    """
    out, header, sep = [], None, False
    for i, raw in enumerate(_unfenced_lines(body), 1):
        ln = raw.strip()
        if not ln.startswith("|"):
            header, sep = None, False
            continue
        n = _n_cells(ln)
        if header is None:
            header, sep = n, False
            continue
        if not sep:                     # la línea de separación `|---|---|`
            sep = True
            continue
        # AUD-409 — sólo MÁS celdas: GFM completa las que faltan, así que la fila corta se
        # renderiza y bloquearla describía una pérdida que no ocurre.
        if n > header:
            out.append((i, n, header))
    return out


def _n_cells(row: str) -> int:
    """Cells of a markdown table row, honouring the escaped pipe (INV-99).

    Splitting on a bare `|` is the bug INV-99 already paid for once: a cell that legitimately
    carries an escaped pipe —a quotation that includes a table row of the paper— would be counted
    as two, and this detector would report every such row as malformed."""
    cuerpo = row.strip().strip("|")
    return len(re.split(r"(?<!\\)\|", cuerpo))


def headings_glued_to_table(body: str) -> list:
    """`## ` headings with no blank line after a table row: `[(line_no, heading)]` (#260).

    Sibling of `table_shape_issues`, same doctrine —**the artefact is what travels**— and a
    different mechanism. GFM (markdown-it, what Obsidian is closest to) breaks the table at the
    heading and renders both correctly, so this is invisible where the vault is normally read.
    Python-Markdown + `tables` —MkDocs and much of the static-export chain— does NOT: the `## …`
    line becomes **one more row of the table above**, and the heading vanishes from the outline.

    What disappears with the heading is the very metadata this framework added so a roll-up cannot
    under-declare its universe in silence — the D-10 counts, the method count, and the four INV-81
    counts in the verification block's header.

    Backlog and not blocking, deliberately: unlike a fused row, GFM does not drop anything here, so
    the damage is renderer-dependent. The producer was `_reemplazar_seccion`, fixed in the same
    change; this is the net that keeps a third splice site from re-introducing it.

    Only a **table row** counts as the previous line. A heading right after a paragraph or a code
    fence is ugly and parses as a heading everywhere, so reporting it would be noise — and a
    high-signal category that cries wolf stops being read.

    Line numbers are 1-based over the WHOLE file, the `grep -n` convention of this repo (#29).
    """
    out, lines = [], _unfenced_lines(body)     # #697: a table inside ``` is an example (AUD-410)
    for i, raw in enumerate(lines):
        if i == 0 or not raw.startswith("## "):
            continue
        prev = lines[i - 1].strip()
        if prev.startswith("|") and prev.endswith("|"):
            out.append((i + 1, raw.strip()))
    return out


_ESCAPADO_RE = re.compile(r"\\+[`$]")


def _drop_escaped(texto: str) -> str:
    """Text with markdown-ESCAPED markers removed, so they neither open nor close (#309).

    ⛔ Fourth time this repo pays for the same blindness (#168 the markdown ornament, #276 the
    `inferencia` mark under emphasis, #283 `condition_kind` against `**contextualiza**`, this one).
    An escaped dollar is the CORRECT fix for a literal one —Obsidian renders it and does not open
    math— and
    the detector kept reporting it, so the operator's options were a real rendering bug, a
    permanent backlog entry, or deleting the character from a verbatim transcription. The framework
    ASKS for verbatim transcriptions (`## Abstract`, textual quotes, artefact caveats), so a price,
    a `$PATH` or a currency was going to collide sooner or later. An even number of backslashes
    escapes the backslash, not the marker, so only the odd case is dropped."""
    return _ESCAPADO_RE.sub(lambda m: "" if len(m.group(0)) % 2 == 0 else m.group(0)[:-2] + m.group(0)[-1],
                            texto)


def unclosed_markers(body: str) -> list:
    """Inline markers left open in a paragraph: `[(line_no, marker, line_no del impar)]` (#227).

    Backtick and `$…$` are the two that swallow the rest of the note when left open; a spliced edit
    produces them and no other check sees it.

    ⛔ Counted per **paragraph** (contiguous non-empty lines), never per line: notes here are
    hard-wrapped at ~100 columns, so a formula or an inline-code legitimately straddles a line
    break. Per-line counting fires in false on every wrapped `$…$`, and a high-signal category that
    cries wolf is one that stops being
    read. Fenced code blocks are skipped whole.

    Line numbers are 1-based over the WHOLE file, the `grep -n` convention of this repo (#29).
    """
    out, fenced, ini, acc = [], False, 0, []

    def cerrar():
        """Close the paragraph being accumulated and report the markers left open in it.

        #309 — reports TWO line numbers: the paragraph that stays open and the line where the count
        turns odd. With six-bullet paragraphs, sending the operator to the paragraph's first line is
        making them hand-search what the detector already knows."""
        if not acc:
            return
        for marca in ("`", "$"):
            # `$$` de bloque va en línea propia y no abre inline; `\$` está escapado y no abre (#309)
            def _n(t):
                limpio = _drop_escaped(t)
                return (limpio.replace("$$", "") if marca == "$" else limpio).count(marca)
            if sum(_n(t) for t in acc) % 2 == 0:
                continue
            impar, corridos = ini, 0
            for offset, t in enumerate(acc):
                corridos += _n(t)
                if corridos % 2:
                    impar = ini + offset
                    break
            out.append((ini, marca, impar))

    for i, raw in enumerate(body.split("\n"), 1):
        ln = raw.strip()
        if ln.startswith("```"):
            cerrar(); acc = []
            fenced = not fenced
            continue
        if fenced:
            continue
        if not ln:
            cerrar(); acc = []
            continue
        if not acc:
            ini = i
        acc.append(ln)
    cerrar()
    return out


def duplicate_paragraphs(body: str) -> list:
    """Paragraphs that appear more than once in the same note: `[(line_no, first_line)]` (#227).

    A spliced edit duplicates a paragraph and nothing notices — possibly with two different endings
    and another section's intro in between, leaving that section with no prose at all.

    Only paragraphs long enough to identify themselves (`_DUP_MIN`): a short line repeated is
    normal (a table separator, a `—`, a heading-like bullet), and reporting those would drown the
    real case. Fenced blocks and stamped sections are skipped: a roll-up legitimately repeats.

    ⛔ Each **view** is its own scope (#349). A note with several views (#239) has every view write
    the same structural line —`- **<axis>:** _(sin datos)_` for an axis its lens asked and the
    source did not answer, `- ⚙ verificada: …` for its checked salvedad— and those are identical BY
    CONSTRUCTION. Counting inside
    `## Vista — <subject>` (and each of its `### Lente — <emphasis>`) kills them without a list of
    exempt prefixes to maintain, which would miss the next stamped shape (`- PREPRINT: …`). A
    paragraph repeated **inside** one view
    is still the finding, and so is one repeated across ordinary prose sections: the note-level
    scope is unchanged, which is what keeps the #227 case (two copies with a different section's
    intro between them) alive.
    """
    vistos, out, fenced, ini, acc, saltando = {}, [], False, 0, [], False
    vista = ambito = ""

    def cerrar():
        """Close the paragraph being accumulated and check whether its opening was already seen."""
        if not acc or saltando:
            return
        texto = " ".join(acc)
        if len(texto) < _DUP_MIN:
            return
        # ⛔ Se compara el ARRANQUE, no el texto entero: el caso medido es un párrafo duplicado por
        # un empalme **con dos finales distintos**, y exigir igualdad exacta lo pierde justo donde
        # la edición fallida es más probable. Es el mismo criterio con que #216 compara abstracts.
        clave = (ambito, texto[:_DUP_CLAVE])
        if clave in vistos:
            out.append((ini, acc[0][:70]))
        else:
            vistos[clave] = ini

    for i, raw in enumerate(body.split("\n"), 1):
        ln = raw.strip()
        if ln.startswith("```"):
            cerrar(); acc = []
            fenced = not fenced
            continue
        if fenced:
            continue
        if ln.startswith("## "):
            cerrar(); acc = []
            saltando = is_stamped_section(ln)
            # El ámbito se fija DESPUÉS de cerrar: el párrafo que venía acumulándose pertenece al
            # ámbito donde vivía, no al que abre este encabezado.
            vista = ambito = ln if _VISTA_HEAD.match(ln) else ""
            continue
        if ln.startswith("### ") and vista:
            # `### Lente — <énfasis>` es una SEGUNDA lectura del mismo sujeto (#239): otra vista,
            # otro ámbito. Fuera de una `## Vista` un `###` es prosa normal y no corta nada.
            cerrar(); acc = []
            ambito = f"{vista}\n{ln}"
            continue
        if not ln:
            cerrar(); acc = []
            continue
        if not acc:
            ini = i
        acc.append(ln)
    cerrar()
    return out


#: Largo mínimo (normalizado) para que un párrafo repetido cuente como duplicado. Por debajo, la
#: repetición es normal —un `—`, un bullet corto, una celda— y reportarla ahogaría el caso real.
_DUP_MIN = 120
#: Cuántos caracteres del arranque identifican al párrafo. Ver el comentario de arriba: un empalme
#: duplica el párrafo y suele dejarle otro final, así que la igualdad exacta no lo ve.
_DUP_CLAVE = 100


#: #234 · señales de que una salvedad en prosa está haciendo una afirmación DECIDIBLE sobre un
#: archivo — o sea, una que `SALVEDAD_TIPOS` podría chequear con un `grep` o un `pdfinfo` en vez de
#: dejarla como juicio. Heurística de alta señal, como el detector de fuga: cada hit se mira a mano.
_SALVEDAD_DECIDIBLE = re.compile(
    r"(?:`?\.txt`?|pdftotext).{0,80}?(?:no (?:lo |los |la |las )?(?:contiene|trae|tiene)|pierde|"
    r"perdi[óo]|falta|renderiza)|(?:tiene|son|de)\s+\d+\s+p[áa]ginas", re.I)


#: #236 · largo hasta el cual un token alfabético de una faceta necesita frontera de palabra. Por
#: encima, la probabilidad de que caiga dentro de otra palabra es despreciable; por debajo es alta
#: (`expres` → *Venus Express*, `neid` → *Schneider*).
FACETA_TOKEN_CORTO = 8


def facet_tokens_without_boundary(patron: str) -> list:
    """Alternatives of a facet regex that are short, alphabetic and carry **no word boundary** (#236).

    A facet is a regex over title + abstract + keywords, so a short acronym without `\b` matches
    **inside** another word (`expres` → *Venus Express*, `neid` → *Schneider*); under a
    `require:` that facet is the only gate, so the leak makes papers core by accident.

    ⛔ Why this needs a detector and not just care: a facet's **false positive leaves no trace** —
    the paper enters, is downloaded, read and synthesised. It is the mirror of the false negative
    the contract already warns about (*what the lens discards is never downloaded, so it leaves no
    trace*), and only one of the two had a net (`propose_facets`).

    Returns the offending alternatives, in order. Case and the `(?i)` flag are irrelevant here."""
    fuera = []
    for alt in re.split(r"(?<!\\)\|", str(patron or "")):
        t = alt.strip()
        if not t or len(t) > FACETA_TOKEN_CORTO:
            continue
        if not t.replace(" ", "").isalpha():        # tiene dígitos, clases o metacaracteres
            continue
        if "\\b" in alt or "\\B" in alt:
            continue
        fuera.append(t)
    return fuera


def reuse_note(bibcode: str, origen) -> str:
    """The D-18 reuse line, saying WHAT WAS NOT CHECKED about the artefact it imports (#297).

    `↺ … copiado sin ir a la red` reads as *"we saved a download"*, and what also happened is
    *"a subject just inherited an artefact whose age nobody checked"*. The framework HAS the
    version detector (`sweep_external`, one of the six expiries) and the ingest chain does not run
    it, which is coherent — the chain only checks the subject at hand — except that the moment of
    reuse is exactly when an old artefact enters a new subject. And the answer one would expect
    («if there were a newer version the search would have returned ANOTHER bibcode, and D-19 joins
    them») is false in the frequent case: the preprint's DOI identifies the *deposit*, so #216
    **guarantees** preprint and published never collide.

    So the line declares the two facts the operator needs and stops there (INV-87: what was NOT
    looked at is stated). It does not go to the network: the reuse must stay cheap."""
    fecha = ""
    try:
        fecha = _dt.date.fromtimestamp(Path(origen).stat().st_mtime).isoformat()
    except (OSError, ValueError, TypeError):
        pass
    nota = PAPERS / f"{bibcode}.md"
    src = None
    if nota.exists():
        try:
            src = split_fm(nota.read_text(encoding="utf-8")).get("pdf_source")
        except OSError:
            src = None
    detalle = ", ".join(filter(None, [f"en disco desde {fecha}" if fecha else "",
                                      f"pdf_source: {src}" if src else "pdf_source: no consta"]))
    # #549 — with a journal bibcode the question is answered (it WAS published); what stays open is
    # whether the preprint is the one being read, which #298 / `acepta_preprint` already carry.
    cola = ("bibcode publicado: si se lee el preprint, lo cubre #298 / `acepta_preprint`"
            if has_published_version(bibcode) else "no se chequeó si hay versión publicada")
    return (f"  ↺ {bibcode}: ya estaba bajo `{Path(origen).parent.name}` — copiado sin ir "
            f"a la red (D-18; {detalle}) — {cola}")


def facet_alternatives(patron: str) -> list:
    """A facet regex → its **level-0** alternatives, groups kept whole (#291).

    ⚠ This is NOT `patron.split("|")`. A naive split cuts INSIDE
    groups: with it, `line-by-line` shows up twice — it lives in two different `(...)` groups — and
    reads as a duplicate; deduping on that breaks `(telluric|line-by-line|stellar activity)` and
    the reclassification diff comes out **−1** (one real paper leaves the core). A check that
    exists to look after the lens cannot be the thing that breaks it.

    ⚠ It is deliberately NOT shared with `facet_tokens_without_boundary`, whose naive split is
    correct for ITS question: a short token without `\b` leaks whether or not it sits inside a
    group, so that detector wants the inner alternatives too. Same string, two questions."""
    fuera, actual, depth, in_class, esc = [], [], 0, False, False
    for ch in str(patron or ""):
        if esc:
            actual.append(ch)
            esc = False
            continue
        if ch == "\\":
            actual.append(ch)
            esc = True
            continue
        if in_class:
            actual.append(ch)
            if ch == "]":
                in_class = False
            continue
        if ch == "[":
            in_class = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "|" and depth == 0:
            fuera.append("".join(actual))
            actual = []
            continue
        actual.append(ch)
    fuera.append("".join(actual))
    return [a for a in (x.strip() for x in fuera) if a]


def facet_dead_alternatives(patron: str, textos) -> list:
    """Alternatives of a facet that match **nothing** in `textos` (#291), as `(alternativa, motivo)`.

    #236 built the machinery to audit a facet alternative by alternative and covered ONE direction
    —the alternative that matches too much—, leaving open the quieter one: **the alternative that
    matches nothing**. A dead alternative is never seen. The facet still compiles, the cut still
    prints a plausible number, the registry stores the lens as current, and the term simply does
    not participate — indistinguishable from "that term does not appear in the literature".

    A dead alternative can be a term that DEFINES the theme (a lost `|` turns two terms into one
    literal phrase), and then it never classifies anybody.

    The caller must declare the population: over 0 notes this is **not evaluable**, not "all dead"
    (D-43). An alternative that does not compile on its own is reported as such rather than
    silently skipped — a `(0)` nobody measured reads as a verdict."""
    fuera = []
    for alt in facet_alternatives(patron):
        try:
            rx = re.compile(alt, re.I)
        except re.error as exc:
            fuera.append((alt, f"no compila por separado ({exc}) — no se pudo evaluar"))
            continue
        if not any(rx.search(str(t or "")) for t in textos):
            fuera.append((alt, "no matchea NINGUNA nota del sujeto"))
    return fuera


def facet_duplicated_alternatives(patron: str) -> list:
    """Alternatives repeated verbatim within the same facet (#291). Harmless, and the cheap signal
    that the chain was hand-edited blind — which is how the dead alternative above got there."""
    vistos, repetidas = set(), []
    for alt in facet_alternatives(patron):
        clave = alt.casefold()
        if clave in vistos and alt not in repetidas:
            repetidas.append(alt)
        vistos.add(clave)
    return repetidas


def facet_token_leaks(token: str, textos) -> list:
    """The distinct WORDS a short facet token matched inside, over an already-downloaded corpus (#236).

    The token alone is a suspicion; this turns it into evidence. Without it the operator reads
    `«rv»` in a probe and cannot know it was `Schneider`. Returns at most `_LEAK_MAX` examples,
    which is enough to recognise the leak and short enough to fit one report line."""
    rx = re.compile(r"\w*" + re.escape(token) + r"\w*", re.I)
    fuera, vistos = [], set()
    for t in textos:
        for m in rx.finditer(str(t or "")):
            palabra = m.group(0)
            if palabra.lower() == token.lower():
                continue                       # matcheó la palabra entera: es el uso legítimo
            if palabra.lower() not in vistos:
                vistos.add(palabra.lower())
                fuera.append(palabra)
                if len(fuera) >= _LEAK_MAX:
                    return fuera
    return fuera


#: Cuántas palabras-ejemplo alcanzan para reconocer una fuga de faceta sin inflar el reporte.
_LEAK_MAX = 4


# ── Verificación de citas: vive en `lib_quotes.py` (AUD-306); se re-exporta abajo ──────────
# Las cachés viven ACÁ (estado del proceso que los tests parchean por `cfg.`); lib_quotes las usa por `cfg.`.
#: #320 · caché de `extraction_texts`, por bibcode. Misma asimetría que #275 arregló en
#: `_source_readings`: el chequeo corre **por cita**, así que sin caché el mismo JSON de ~25 KB se
#: leía, recorría y normalizaba decenas de veces en la pasada que `CLAUDE.md` describe como barata.
#: ⚠ La clave incluye el DIRECTORIO, no sólo el bibcode: `EXTRACCION` se re-apunta (los tests lo
#: hacen por fixture), y una caché por bibcode pelado devolvería la extracción de otra bóveda.
_EXTRACCION_CACHE: dict = {}
_EXTRACTION_INDEX: dict = {}
_FULLTEXT_CACHE: dict = {}
#: #492 · lo mismo por PÁGINA, para el chequeo del localizador: el `.txt` se parte por
#: form feed y cada página se normaliza, o sea el mismo costo de `_FULLTEXT_CACHE` otra vez,
#: y el chequeo corre por cita.
_PAGINAS_CACHE: dict = {}


def fm_key_span(lines: list, field: str, desde: int = 0) -> tuple | None:
    """`(i, j)` — the frontmatter lines that BELONG to that key: its own plus every continuation.

    ⛔ One definition of «the block of a key», because the repo has now paid four times for having
    it implicit (#244 el borrado, `_set_lista_de_mapas` el renombre, #306 la lista flow envuelta,
    #327 el reemplazo). A YAML scalar wraps: `alcance: caps. 2-3 (…)` runs on to an indented second
    line, so touching only the first one leaves the continuation orphaned under the NEXT key, the
    frontmatter stops parsing, and the note then evades every check of its type.

    #327: an `alcance` says which chapters of a book are in, so it is long **by definition** and
    always wraps — the re-stamp refused it every time. The guard of #244 held (nothing was
    corrupted); what did not work was the operation, and the note kept asserting that material does
    not enter while its view published it.

    A continuation is an indented non-empty line, or a `- ` item of a block list —plus the blank
    lines BETWEEN two continuations (AUD-413: a literal block `clave: |` with an empty line inside
    was cut there), and a column-0 comment between two items (#728)—. ⛔ And, **inside a
    QUOTED scalar, also an empty one** (#474): `yaml.safe_dump` of a value that ends in `\n` emits
    `clave: '…\n\n  '`, so the blank line is part of the value and the rule «indented non-empty»
    stopped one line short of the closing quote — the Crossref rail, whose BibTeX export arrives as
    one line with a trailing newline, could not have its `bibtex` removed without breaking the
    frontmatter. The quote is followed to its close;
    an unterminated one falls back to the conservative span rather than swallowing the rest of the
    frontmatter, because a file that is already broken must not be made worse.

    Returns `None` when the key is absent — «no está» is not «está vacía»."""
    #  @inv INV-147
    for i in range(desde, len(lines)):
        if lines[i].startswith(f"{field}:"):
            if (cierre := _quoted_scalar_end(lines, i)) is not None:
                return i, cierre
            def _cont(k):
                """Whether `lines[k]` continues the key: indented non-empty, or a `- ` item."""
                return lines[k].startswith("- ") or (lines[k][:1] in (" ", "\t")
                                                     and lines[k].strip())
            j = i + 1
            while j < len(lines):
                if _cont(j):
                    j += 1
                    continue
                # AUD-413 — la línea en blanco es del valor si el valor SIGUE abajo: un escalar de
                # bloque (`clave: |`) con una línea vacía adentro se cortaba ahí, el resto quedaba
                # huérfano y toda operación sobre la clave se rehusaba.
                k = j
                while k < len(lines) and (not lines[k].strip() or lines[k].startswith("#")):
                    k += 1
                if k == j or k == len(lines) or not _cont(k):
                    break
                j = k
            return i, j
    return None


def _closes_quote(texto: str, q: str) -> bool:
    """Whether `texto` closes a scalar opened with `q` (#474).

    YAML escapes the delimiter by doubling it inside `'…'` and with a backslash inside `"…"`, so
    «contains the character» is not the question: the scan has to walk the string. Used for the
    opening line (the part after the delimiter) and for each continuation line."""
    i = 0
    while i < len(texto):
        c = texto[i]
        if q == "'" and c == "'":
            if texto[i + 1:i + 2] == "'":
                i += 2                          # `''` es una comilla literal, no cierra
                continue
            return True
        if q == '"':
            if c == "\\":
                i += 2
                continue
            if c == '"':
                return True
        i += 1
    return False


def _quoted_scalar_end(lines: list, i: int) -> int | None:
    """`j` — the line AFTER the one that closes the quoted scalar opened at `lines[i]`, or `None`
    when that line does not open one that stays open (#474).

    `None` means «this is not the case»: the caller then applies the ordinary continuation rule. An
    unterminated quote also returns `None` on purpose — the frontmatter is already malformed and
    the block of the key is not knowable, so the conservative span is the safe answer.

    ⚠ `q not in ("'", '"')` is a TYPE guard, and `mutar.py --guardas` reports it as the one clause
    of this pair no test can distinguish — correctly, and it is declared here rather than covered
    by a test that would not measure it. Neutralising it sends a non-quoted value down the scalar
    path with a `q` that is not a delimiter, and `_closes_quote` answers `False` for every such
    `q`, so the search never closes and the result is `None` either way. The guard says what the
    code means and saves the scan; it cannot change an answer."""
    valor = lines[i].split(":", 1)[1].lstrip() if ":" in lines[i] else ""
    q = valor[:1]
    if q not in ("'", '"') or _closes_quote(valor[1:], q):
        return None
    for j in range(i + 1, len(lines)):
        if _closes_quote(lines[j], q):
            return j + 1
    return None


def lfs_oid(data: bytes) -> str | None:
    """The sha256 of the real content when `data` is a git-lfs pointer, else `None` (#718)."""
    if not data.startswith(b"version https://git-lfs"):
        return None
    m = re.search(rb"^oid sha256:([0-9a-f]{64})", data, re.M)
    return m.group(1).decode() if m else None


def unfetched_pdf(bibcode: str, prefiere: str | None = None) -> str | None:
    """The refusal when this source's PDF is a git-lfs pointer, or `None` (#718).

    A clone without `git lfs pull` has a three-line text file where the PDF goes: it exists, so every
    «is there a PDF?» said yes and the reader was sent to read it. Not a hole of the vault — the PDF
    is one command away— so it refuses instead of falling back to the abstract."""
    stem = note_stem(bibcode)
    if (slug := pdf_slug(stem, prefiere)) is None:
        return None
    path = PDFS / slug / f"{stem}.pdf"
    with path.open("rb") as f:
        if lfs_oid(f.read(1024)) is None:
            return None
    rel = path.relative_to(ROOT).as_posix()
    return (f"`{rel}` es un puntero de git-lfs, no el PDF: no está bajado. Corré "
            f"`git lfs pull --include {shlex.quote(rel)}` (o `git lfs pull` para todos).")


def previous_blob_sha10(path) -> tuple:
    """`(sha10, motivo)` of the version of `path` BEFORE its last modification in git (#441).

    A replacement of an immutable `raw/` artefact is a commit that modifies the file, so «what was
    there before» is in the repo and is not asked of the operator. With git-lfs the blob is a
    pointer and the framework's `sha10` is the **prefix of its `oid`** —both are sha256 of the
    content—, so the pointer alone answers, even when the LFS object is not local; a plain blob is
    hashed.

    The three `None`s are distinct and say so: no modification history (the file was ADDED as it
    is now — that is not a replacement, and the caller must not sign one), `git` unavailable or
    the path outside the repo, and a parent blob that is neither a pointer nor readable."""
    import subprocess
    try:
        rel = Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return None, f"{path}: fuera del repo, no hay historia que consultar"
    def _git(*args, binario=False):
        """stdout of one `git` call at the repo root, or `None` on a non-zero exit."""
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, timeout=30,
                           **({} if binario else {"text": True, "encoding": "utf-8",
                                                   "errors": "replace"}))
        return r.stdout if r.returncode == 0 else None
    try:
        commit = (_git("log", "-1", "--diff-filter=M", "--format=%H", "--", rel) or "").strip()
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"no se pudo consultar `git` ({e.__class__.__name__})"
    if not commit:
        return None, (f"`{rel}` no tiene ninguna modificación en git: se agregó como está ahora, "
                      f"o sea que NO hubo reemplazo que firmar")
    try:
        anterior = _git("show", f"{commit}^:{rel}", binario=True)
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"no se pudo leer la versión anterior ({e.__class__.__name__})"
    if anterior is None:
        return None, f"`git show {commit[:10]}^:{rel}` falló: no se pudo leer la versión anterior"
    if oid := lfs_oid(anterior):
        return oid[:10], ""
    import hashlib
    return hashlib.sha256(anterior).hexdigest()[:10], ""


#: #531 · what a repository's own cover page says on page 1 (HAL prepends one to the publisher's
#: PDF). ponytail: only HAL's wording; add another repository's when one shows up.
REPOSITORY_COVER_RE = re.compile(r"HAL Id\s*:|archives-ouvertes\.fr|To cite this version", re.I)


def repository_cover(pdf=None, *, text: str | None = None) -> str | None:
    # @inv INV-168
    """The marker of a repository COVER PAGE on page 1, or `None` (#531) — of `pdf` (read with
    `pdftotext`), or of `text` already extracted (only up to its first form feed: page 1).

    HAL prepends its own page («HAL Id … To cite this version») to the publisher's PDF: installed
    as is, printed page N of the article is page N+1 of the file and every «p. N» locator (vista,
    verify, `repaginate`) is off by one — silently. ONE decision for the three places a PDF is
    judged (`fetch_pdf`, `replace_pdf`, the lint over the `.txt`). `None` also when `pdftotext`
    cannot run: this is a refusal trigger, not a certificate."""
    if text is None:
        import subprocess
        try:
            text = subprocess.run(["pdftotext", "-f", "1", "-l", "1", str(pdf), "-"],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=60).stdout
        except (OSError, subprocess.SubprocessError):
            return None
    m = REPOSITORY_COVER_RE.search((text or "").split("\f")[0])
    return m.group(0) if m else None


def strip_cover_command(pdf, out=None) -> str:
    """The command that drops page 1 of `pdf` (#531) — printed, never run: the user installs the
    result, and the `--reason` says the cover was removed. The paths go quoted (#659): a local PDF
    may live under a folder with spaces; without `out`, the `<salida.pdf>` placeholder."""
    n, _ = pdf_page_count(pdf)
    salida = shlex.quote(str(out)) if out else "<salida.pdf>"
    return f"mutool merge -o {salida} {shlex.quote(str(pdf))} 2-{n or 'N'}"


def pdf_page_count(pdf) -> tuple:
    """`(pages, motivo)` — how many pages a PDF has, by `pdfinfo`; `None` + why when it cannot say.

    ONE implementation (#437): the `pdf_paginas` salvedad of the harvester counted pages inline, and
    the PDF replacement needs the same number for the other side of the same question — the
    incoming copy can be WORSE than the one it replaces (fewer pages, e.g. without the
    Supplementary Materials the note cites; no arXiv stamp and a different sha let it through).

    `pdfinfo` (poppler) and not a new library: the same system dependency `requirements.txt`
    already declares for `pdftotext`, so the check adds no failure mode of its own. `None` is
    *unknown* —missing binary, failed run, no `Pages:` line— never «zero pages» (D-43)."""
    import shutil
    import subprocess
    if shutil.which("pdfinfo") is None:
        return None, "sin `pdfinfo` (poppler-utils) no se pueden contar las páginas"
    try:
        r = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, timeout=30)
        m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"no se pudo correr `pdfinfo` ({e.__class__.__name__})"
    if not m:
        return None, "`pdfinfo` no devolvió el número de páginas"
    return int(m.group(1)), ""


#: El ancla de la cabecera estampada de toda nota (#69/#247): el blockquote que la contiene lo
#: escribe `make_notes` y lo reconocen sus cirugías Y el lint. Vive acá porque `make_notes` importa
#: `lib_config` y no al revés, y la definición tiene que ser UNA (#444).
GENERATOR_LINE = "> _Generado con Almagesto v"
#: Los OTROS textos que `make_notes` estampa en la cabecera, y por los que también se la reconoce
#: (#444, devuelto): el aviso de capa LLM, la línea de estado (D-12) y la de ground-truth (D-1). Una
#: nota anterior al backfill de #247 tiene el aviso y NO el generador — y `header_block` anclado
#: sólo en `GENERATOR_LINE` devolvía `None` de ese lado, así que `prose_changed_since` eximía la
#: cabecera nueva y no la vieja, y el diff era el blockquote entero: 4 «stale» falsos, otra vez.
AVISO_LLM_MARCA = "Capa LLM"
#: #709 · how to read a value that belongs to ANOTHER work. It goes in the stamped header, not next to
#: each value: it defines the forms the prose already uses, so no verified block is edited and no
#: anchor expires. `make_notes` writes it, `check_headerless` asks for it.
AVISO_DATO_AJENO_MARCA = "Dato de otro trabajo"
AVISO_DATO_AJENO = f"""> ⚠ **{AVISO_DATO_AJENO_MARCA}.** Donde dice «según X», «de X et al.», «atribuido a X», «citado por»
> o «segunda mano», el dato es de X y no del paper citado. Salvo que la nota lo diga, **no se verificó
> en X**: abrí el original antes de usarlo. «Según la fuente» y «según los autores» son el paper citado."""
HEADER_MARKS = (GENERATOR_LINE, "> ⚠ **" + AVISO_LLM_MARCA, "> _Estado — ", "> _Ground-truth — ")


def header_block(text: str) -> tuple | None:
    """`(inicio, fin)` of the stamped header blockquote — the one holding ANY of `HEADER_MARKS` (#444).

    ⛔ Anchored on any stamped line, not on `GENERATOR_LINE` alone: a note from before the #247
    backfill carries the LLM-layer warning and no generator line, and a recogniser that needs the
    generator says «no header» on that side. `prose_changed_since` then exempts the new header and
    not the old one, and the diff it sees is the whole blockquote — the shape of #440 (a mark that
    exists after the command that stamps it, used over a version from before).

    ONE definition of «this is the stamped header» for its two consumers: the header surgeries of
    `make_notes` (`stamp_estado`, `stamp_ground_truth_line`, INV-15) and `lint.prose_changed_since`
    (#431), which used to count the header as prose: `--restamp-headers` turned notes «stale»
    without a single claim having changed. The header is a blockquote with no `[[bibcode]]`: surgery on it cannot move any
    claim or any anchor, so it is exactly what `SECCIONES_ESTAMPADAS` exempts, only that it is not a
    section. The block is the run of contiguous `>` lines around the anchor."""
    lineas = text.split("\n")
    n = next((k for k, ln in enumerate(lineas) if any(ln.startswith(m) for m in HEADER_MARKS)), None)
    if n is None:
        return None
    ini = n
    while ini > 0 and lineas[ini - 1].startswith(">"):
        ini -= 1
    fin = n
    while fin + 1 < len(lineas) and lineas[fin + 1].startswith(">"):
        fin += 1
    return (sum(len(x) + 1 for x in lineas[:ini]),
            sum(len(x) + 1 for x in lineas[:fin + 1]))


def write_fm_blocks(path, bloques: dict, *, crear: bool = True) -> bool | None:
    """Replace each key's whole block with `bloques[key]` (already rendered `key: …` text), in
    place; append the absent ones when `crear`. THE frontmatter key writer (#625).

    Edits the TEXT (never re-serialises the whole YAML), so comments, order and the LLM extraction
    survive byte for byte; the block of a key is `fm_key_span`'s (continuations, #244/#474), the
    frontmatter is `fm_bounds`'s (BOM, `---` with trailing space, AUD-147), and several keys go in
    ONE atomic write (`retracted` + `retraction`). Carries the guard of #244/#222: re-parse, and
    nothing is written if the YAML stopped parsing.

    Three answers, because «nothing to change» and «could not» are different facts (AUD-200):
    `True` wrote · `False` nothing to change (or absent key with `crear=False`) · `None` could
    not — no frontmatter, or the result would not parse."""
    # @inv INV-173
    text = Path(path).read_text(encoding="utf-8")
    lim = fm_bounds(text)
    if lim is None:
        return None
    ini, end = lim
    lines = text[ini:end].split("\n")
    nuevos = []
    for field, bloque in bloques.items():
        span = fm_key_span(lines, field)
        if span is not None:
            viejo = lines[span[0]:span[1]]
            # #728 — a comment written by hand BETWEEN two items: cutting there duplicated the items
            # below on every run, and replacing the block lost it. Same value → the block stays as it
            # is; a new one → the comments go above the key, where the next run does not see them.
            sin = [ln for n, ln in enumerate(viejo) if not n or not ln.lstrip().startswith("#")]
            valor = parse_fm_block("\n".join(viejo))[0]
            notas = [ln.strip() for ln in viejo[1:] if ln.lstrip().startswith("#")
                     and ln not in bloque.split("\n")] \
                if viejo[0].strip() == f"{field}:" and parse_fm_block("\n".join(sin))[0] == valor else []
            if notas and valor == parse_fm_block(bloque)[0]:
                continue
            lines[span[0]:span[1]] = notas + bloque.split("\n")
        elif crear:
            nuevos.extend(bloque.split("\n"))
    if nuevos:
        while lines and not lines[-1].strip():
            lines.pop()
        lines.extend(nuevos)
    head = "\n".join(lines)
    if head == text[ini:end]:
        return False                                   # idempotente por contenido
    nuevo = text[:ini] + head + text[end:]
    # #244/#222 — el lector, antes de escribir: una operación no puede dejar la nota PEOR de lo que
    # la encontró. ⚠ La condición es la de #244 y no `is None`: `split_fm` devuelve `{}` tanto para
    # «no parsea» como para «no hay», así que se compara contra el ANTES (si antes parseaba y ahora
    # no, se rompió). Con `is None` la guarda no dispararía nunca — el falso limpio de siempre.
    if split_fm(text) and not split_fm(nuevo):
        print_seguro(f"  ⛔ {Path(path).name}: escribir {', '.join(f'`{k}`' for k in bloques)} "
                     f"dejaría el frontmatter sin parsear → NO se escribe (una nota así evade "
                     f"todos los chequeos de su tipo)")
        return None
    write_text_atomic(Path(path), nuevo)
    return True


def set_fm_scalar(path, field: str, value: str, *, crear: bool = True) -> bool:
    """Set a frontmatter SCALAR already rendered (`value`); True when the file changed (#436).

    ⚠ `crear` is what the callers genuinely disagree about, so it is a parameter and not a
    second function: `_set_campo` updates fields the stub already wrote (an absent key there means
    the note is of another kind, and appending would invent schema), while the PDF replacement has
    to CREATE `pdf_source`/`pdf_sha` on a note that predates them."""
    # @inv INV-173
    return bool(write_fm_blocks(path, {field: f"{field}: {value}"}, crear=crear))


def _yaml_block_item(v) -> str:
    """`v` written as a BLOCK-context scalar, so that PyYAML reads back the very same value.

    AUD-145: the list surgery edits the frontmatter as TEXT, so a value carrying YAML punctuation
    —a `: ` (which turns the item into a mapping), a leading `#`, a quote— was re-read as something
    else, and «add-only» re-added it on every run. ⚠ Block context only: a comma is legal inside a
    plain block scalar and NOT inside a flow one, so a flow list is dumped whole instead."""
    return yaml.safe_dump(v, default_flow_style=False, allow_unicode=True).strip().removesuffix("...").strip()


def edit_fm_list(path, field: str, fn) -> tuple:
    """Rewrite the frontmatter LIST `field` as `fn(current)`, by surgery on its block (#677).

    THE list surgery: adding (the retro-link), removing and renaming (`entity`) are each one `fn`.
    The list is read PARSED (a quoted item is the value, not its text; a flow list wrapped over
    several lines is one list, #306) and written back in its own style: a flow list is re-emitted
    whole by the dumper, unwrapped (AUD-145: a comma inside an item); a block list keeps the lines
    of every item that stays, renders only the new ones (a renamed value where its old item was, an
    added one after the last item) and leaves every line that is no item's —a comment, a blank
    line— where it was (#685). A `fn` that reorders a block list is refused: no line would have a
    place. The write is `write_fm_blocks`'s, with the #244 guard.

    `(True, "")` wrote · `(False, "")` nothing to change — also an absent field when `fn` adds
    nothing, so walking every paper is mute · `(None, motivo)` could not (no frontmatter, broken or
    non-map YAML, not a list, absent field that `fn` would grow, unrecognised shape) — the caller
    says it (INV-139)."""
    # @inv INV-147, INV-173
    text = Path(path).read_text(encoding="utf-8")
    lim = fm_bounds(text)
    if lim is None:
        return None, "la nota no tiene frontmatter delimitado por dos líneas `---`"
    head = text[lim[0]:lim[1]]
    data, motivo = parse_fm_block(head)
    if data is None:
        return None, motivo
    current = data.get(field) or []
    if not isinstance(current, list):
        return None, f"`{field}` no es una lista (es {type(current).__name__})"
    new = list(fn(list(current)))
    if new == current:
        return False, ""                               # the one mute negative: idempotent
    lines = head.split("\n")
    span = fm_key_span(lines, field)
    if span is None:
        return None, f"`{field}` no está en el frontmatter — no se inventa la posición"
    i, j = span
    rest = lines[i][len(field) + 1:].strip()
    if rest.startswith("["):
        bloque = [f"{field}: " + yaml.safe_dump(new, default_flow_style=True, allow_unicode=True,
                                                width=10 ** 6).strip()]
    elif rest == "" or rest.startswith("#") or data.get(field) is None:
        # block list (or null). Each line has an OWNER: an item (`- ` at the indent of the first
        # one, #327: a wrapped quoted item can continue on a deeper line that starts with `- `), its
        # continuations (deeper and not a comment, or anything while its quote is open), or NOBODY
        # — a comment or a blank line, which stays where it is whatever happens to the items around
        # it (#685: it used to belong to the item above and left with it).
        cuerpo, dueno, items, indent, q = lines[i + 1:j], [], [], None, ""
        for n, ln in enumerate(cuerpo):
            sangria = ln[:len(ln) - len(ln.lstrip())]
            if ln.lstrip().startswith("- ") and indent in (None, sangria) and not q:
                indent = sangria
                items.append(n)
                v = ln.lstrip()[2:].lstrip()
                q = v[:1] if v[:1] in ("'", '"') and not _closes_quote(v[1:], v[:1]) else ""
                dueno.append(len(items) - 1)
            elif q:
                q = "" if _closes_quote(ln, q) else q
                dueno.append(len(items) - 1)
            elif items and len(sangria) > len(indent) and not ln.lstrip().startswith("#"):
                dueno.append(len(items) - 1)
            else:
                dueno.append(None)
        for n, ln in enumerate(cuerpo):     # a blank line BETWEEN two lines of one item is its
            if not ln.strip() and dueno[n] is None:          # value (AUD-413); else nobody's
                prev = next((dueno[m] for m in range(n - 1, -1, -1) if cuerpo[m].strip()), None)
                sig = next((dueno[m] for m in range(n + 1, len(cuerpo)) if cuerpo[m].strip()), None)
                dueno[n] = prev if prev == sig else None
        if len(items) != len(current):
            return None, "forma no reconocida (ítems de la lista en bloque sin un `- ` por valor)"
        indent = indent or ""
        # every value that stays keeps its item; a value that left frees its item, which the first
        # value still unplaced takes (a rename lands where the old item was); the rest are appended
        destino, usados, nuevos = {}, set(), []
        for v in new:
            k = next((n for n, c in enumerate(current) if n not in usados and c == v), None)
            if k is None:
                nuevos.append(v)
            else:
                usados.add(k)
                destino[k] = None
        for k in (n for n in range(len(current)) if n not in usados):
            if nuevos:
                destino[k] = nuevos.pop(0)
        orden = [current[k] if destino[k] is None else destino[k] for k in sorted(destino)] + nuevos
        if orden != new:
            return None, "forma no reconocida (el cambio reordena la lista en bloque)"
        bloque = [lines[i] if not rest or rest.startswith("#") else f"{field}:"]
        ultimo = max((n for n, d in enumerate(dueno) if d is not None), default=-1)
        for n, (ln, d) in enumerate(zip(cuerpo, dueno)):
            if d is None or (d in destino and destino[d] is None):
                bloque.append(ln)
            elif d in destino and n == items[d]:
                bloque.append(f"{indent}- {_yaml_block_item(destino[d])}")
            if n == ultimo:
                bloque += [f"{indent}- {_yaml_block_item(v)}" for v in nuevos]
        if ultimo < 0:
            bloque += [f"{indent}- {_yaml_block_item(v)}" for v in nuevos]
    else:
        return None, "forma no reconocida (escalar con valor) — no se toca"
    ok = write_fm_blocks(path, {field: "\n".join(bloque)}, crear=False)
    return (ok, "") if ok is not None else (None, "escribirla dejaría el frontmatter sin parsear")


# #271 — el markup que los catálogos meten en título y abstract. La lista original cubría seis
# etiquetas y dejaba afuera buena parte de las ocurrencias reales: `<ASTROBJ>` deja
# el nombre del objeto INVISIBLE en un renderer que no escapa, `<A href>` convierte una copia
# verbatim en un link vivo, y `<P />`/`<BR />` parten el párrafo, así que la estructura publicada no
# es la del abstract de catálogo. Y el comportamiento depende del parser —markdown-it y pandoc
# escapan, Python-Markdown no—, o sea que la capa que el contrato declara **auditable** dice cosas
# distintas según quién la abra.
# ⚠ El `(?=[\s/>])` no es cosmético: sin él, `A` matchea el arranque de `<Author>` y la limpieza
# se come texto que no es markup.
_CATALOG_TAG_RE = re.compile(
    r"</?(?:SUB|SUP|SUP1|I|B|BR|P|A|ASTROBJ|INLINE-FORMULA|MML:[A-Z]+)(?=[\s/>])[^<>]*>", re.I)


def clean_catalog_markup(s: str) -> str:
    """Catalog text (title, abstract) with ADS's HTML markup resolved (#230).

    ADS returns `Ca II H&amp;K`, `H<SUB>2</SUB>O`, `m s<SUP>-1</SUP>` verbatim, and nobody
    normalised them: the string went into the note's `title:`, got published in every roll-up, and
    broke any title↔text cross-check —which is what the alias grep, the lens diff and the duplicate
    detector all do—. Entities are unescaped and the sub/superscript tags dropped: the digit stays,
    which is what a plain-text index needs, and no attempt is made to render `₂` (guessing a
    typographic form the source did not send would be inventing).
    """
    if not isinstance(s, str) or not s:
        return s
    # ⛔ Dos pasadas, y el orden importa (#271): con `unescape` PRIMERO y una sola pasada, un
    # `&lt;P /&gt;` que el catálogo mandó escapado se convertía en un `<P />` **vivo** — la función
    # fabricaba el markup que existe para sacar. Se limpia el crudo, se desescapan las entidades
    # (`&amp;` → `&`, que es lo que se quiere ver), y se limpia otra vez lo que haya aparecido.
    return _CATALOG_TAG_RE.sub("", html.unescape(_CATALOG_TAG_RE.sub("", s)))


_MATH_SPAN_RE = re.compile(r"\$[^$\n]*\$")


def escape_cell(texto: str) -> str:
    r"""Prose safe to put in a markdown table CELL: every `|` neutralised (#240).

    The extractor writes prose into the cells of the view table —an equation, the transcribed
    columns of a table in the paper, a `grep` alternation— and a raw `|` there SPLITS THE ROW: the
    extra cells do not render, so a cited and verified claim becomes invisible to the reader while
    the lint still counts its row.
    The rule existed (INV-99) and lived only in the `verify-citations` skill, for the other table.

    ⛔ Inside `$…$` the escape is ``\\vert``, NOT ``\\|``: in LaTeX ``\\|`` is the DOUBLE bar ‖, so escaping
    blindly would silently change the formula — invisible rows turned into wrong equations,
    which is worse (the invisible row is noticed; the altered formula is not).
    """
    if "|" not in str(texto or ""):
        return texto
    out, i = [], 0
    for m in _MATH_SPAN_RE.finditer(texto):
        out.append(texto[i:m.start()].replace("|", r"\|"))
        out.append(m.group(0).replace("|", r"\vert "))
        i = m.end()
    out.append(texto[i:].replace("|", r"\|"))
    # `\vert ` necesita el espacio para no pegarse a la letra siguiente; cuando ya venía uno,
    # quedaban dos y el diff se llenaba de ruido invisible.
    return re.sub(r"\\vert\s+", r"\\vert ", "".join(out))


#: AUD-476 · what `escape_dollars` leaves as math: `$$…$$`, or a `$…$` whose opener is followed by a
#: non-space, and whose closer — the NEXT `$`, never a later one — is preceded by a non-space and not
#: followed by a digit (pandoc's rule). With the bare `$[^$]*$`, `US$20 y $x$` paired the currency
#: with the opener of `$x$` and escaped the formula's closer instead.
#: ⛔ #588 · the opener MAY be glued to a word: units write `m s$^{-1}$`, and escaping it rewrote
#: caveats nobody touched. Currency (`US$20`, `04$20.00`) never closes: a digit follows its `$`.
_DOLLAR_MATH_RE = re.compile(r"\$\$[^$]+\$\$|(?<![\\$])\$(?=[^\s$])[^$\n]*(?<=[^\s\\])\$(?![\d$])")
#: #588 · the same pair with its closer REJECTED by the digit (`$\lambda$1176`): that closer may not
#: reopen, or `C III($\lambda$1176 Å)/C III($\lambda$977 Å)` paired `$1176 Å)/C III($` as math.
_DOLLAR_REJECTED_RE = re.compile(r"(?<![\\$])\$(?=[^\s$])[^$\n]*(?<=[^\s\\])\$(?=\d)")


def escape_dollars(texto: str) -> str:
    r"""Prose safe to put in a note: every `$` that is NOT a math delimiter neutralised (#457).

    Sibling of `escape_cell` (#240) one character over, and the same failure: Obsidian reads `$` as
    the opening of inline math, so a lone one pairs up with the next `$` in the note and drags
    everything in between into math mode (e.g. an IEEE copyright line, `…/04$20.00 © 2004 IEEE`).

    ⛔ A well-formed `$…$` span is NOT touched —that one IS math, and escaping it would silently
    change the formula, the same argument `escape_cell` makes for `\vert`— and neither is a `$`
    that already comes escaped: re-escaping it would render a literal backslash."""
    # ⚠ Sin un `if "$" not in texto` adelante, a propósito: sin ningún `$` el bucle no itera y
    # `_escape_dollar_run` devuelve el trozo intacto, así que ese atajo no decidía nada (#319 — su
    # mutación sobrevivía). A diferencia de `escape_cell`, devuelve SIEMPRE `str`.
    texto, out, i, pos = str(texto or ""), [], 0, 0
    while (m := _DOLLAR_MATH_RE.search(texto, pos)):
        if _is_rejected_closer(texto, i, m.start()):  # #588: a rejected closer is not an opener
            pos = m.start() + 1
            continue
        out.append(_escape_dollar_run(texto[i:m.start()]))
        out.append(m.group(0))
        i = pos = m.end()
    out.append(_escape_dollar_run(texto[i:]))
    return "".join(out)


def _is_rejected_closer(texto: str, desde: int, k: int) -> bool:
    """#588 · whether the `$` at `k` closes a `$…$` rejected by the digit after it, walking every `$`
    from `desde` (the end of the last span kept) left to right: a `$` already consumed as a closer —
    of a kept span or of a rejected one — never counts as that pair's opener."""
    previo = None
    for d in re.finditer(r"(?<!\\)\$", texto[:k + 1]):
        if d.start() < desde:
            continue
        r = _DOLLAR_REJECTED_RE.match(texto, previo) if previo is not None else None
        rechazado = bool(r) and r.end() - 1 == d.start()
        if d.start() == k:
            return rechazado
        previo = None if rechazado else d.start()
    return False


def _escape_dollar_run(trozo: str) -> str:
    r"""The `$` of a fragment with no math span, escaped once — never twice (#457)."""
    return re.sub(r"(?<!\\)\$", r"\\$", trozo)


#: #525 · what is NOT notation to render: math spans, «quotes» (verbatim from the source), inline
#: code, wikilinks and URLs. ⚠ The math span pairs each `$` with the NEXT one, glued or not:
#: `H$\alpha$` renders in Obsidian, and `_DOLLAR_MATH_RE` (pandoc's stricter rule, built to protect
#: currency) left it out.
#: ⛔ AUD-510 · an escaped `\$` (what `escape_dollars` writes, #457) is a literal, never a delimiter.
_NOTATION_MASK_RE = re.compile(r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$[^$\n]+(?<!\\)\$"
                               r"|«[^»]*»|`[^`]*`|\[\[[^\]]*\]\]|https?://\S+")
#: #525 · raw math outside `$…$`, only the unambiguous forms: a superscript (`10^-3`, `y^3`), a braced
#: subscript (`sum_{i=1}`) or a LaTeX command; `sigma`, `<=` or `A_b` alone are left out because
#: they are prose too.
RAW_NOTATION_RE = re.compile(
    r"[\w)\]]\^[-−+\w{(]|\w_\{"
    r"|\\(?:sigma|alpha|beta|frac|sqrt|lambda|Delta|delta|sum|pm|times|approx|sim|leq|geq)\b")


def raw_notation(texto: str) -> str | None:
    """The first word carrying math written OUTSIDE `$…$` (Obsidian shows `10^-3` literally), or None."""
    visible = _NOTATION_MASK_RE.sub(" ", str(texto or ""))
    if not (m := RAW_NOTATION_RE.search(visible)):
        return None
    ini = visible.rfind(" ", 0, m.start()) + 1
    fin = visible.find(" ", m.end())
    return visible[ini:fin if fin >= 0 else None]


#: An item of a scope list (D-34, #342): `slug` or `slug(N)` — the second one declares that only N
#: papers of that slug entered the scope, not every `.txt` under it (#579).
_SCOPE_ITEM_RE = re.compile(r"^(.*?)\s*\(\s*(\d+)\s*\)$")


def scope_item(raw: str) -> tuple[str, int | None]:
    """`(slug, N)` for one item of a `temas: […]` / `estrellas: […]` scope list (#579).

    `N` is `None` for a bare slug (the whole directory) and an int for `slug(N)`, the declared
    SUBSET. ⛔ One parser for the two that read the list: the lint, which re-counts it, and
    `entity.py rename`, which rewrites the slug as an element — a rename that missed `tau_ceti(15)`
    would leave a phantom slug behind."""
    s = str(raw or "").strip()
    m = _SCOPE_ITEM_RE.match(s)
    return (m.group(1).strip(), int(m.group(2))) if m else (s, None)


def method_key(nombre) -> str:
    r"""A method name reduced to its comparison key: casefold, NFKD, non-alphanumerics to `-` (#243).

    `methods` is populated by the EXTRACTION —one LLM per paper— with an open vocabulary and no
    normalisation, so the same method arrives spelled several ways (`PCA`/`pca`). Comparing the raw
    string, a roll-up under-declares its own universe in silence, which is what D-10 exists to
    prevent.

    ⛔ Normalising at COMPARISON time, never at write time: the spelling the extractor chose is
    information about how the paper names it, and rewriting it would destroy that.
    """
    return _slugify(nombre)


def _slugify(texto) -> str:
    """casefold + NFKD + non-alphanumerics to `-`. The transformation, without anybody's rule.

    Two callers want the same string and mean opposite things by it: `method_key` normalises at
    COMPARISON time and must never write it back, while `lens_filename` (#371) normalises precisely
    in order to WRITE a file name. Sharing the function keeps one regex; sharing `method_key` would
    have smuggled its contract into a writer."""
    s = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.casefold()).strip("-")


def lens_filename(bibcode: str, enfasis: str = "") -> str:
    """The extraction file for a reading: `<bibcode>.json`, or `<bibcode>__<lens>.json` (#371).

    ⛔ The prompt of a second reading said at the top *«the previous view is NOT overwritten»* and
    eighty lines below told the extractor to write to `<bibcode>.json` — the first lens's own file.
    What #239 protects is the view in the NOTE; what was left unprotected is the **extraction**,
    which #311 declares versioned and not regenerable: overwriting it throws away the reading of the
    paper. And it fails silently — valid JSON at a valid path, harvested without complaint.

    Overwriting leaves the quotes that rest on the extraction unverifiable while the gate of #323
    keeps saying ✅.

    ⚠ Ordering matters: this can only ship after #374 (identity by the `bibcode` INSIDE the file),
    or every second lens falls out of that gate's population and `--filas` emits wikilinks that do
    not resolve."""
    return f"{bibcode}__{_slugify(enfasis)}.json" if str(enfasis or "").strip() else f"{bibcode}.json"


def concept_alias_index() -> dict:
    """`{method_key(name): stem}` for every ingested concept: its own stem **and** its `aliases`.

    The canonical name of a method IS the stem of its note, and `aliases` is the synonym table the
    schema already asks for — and nobody read it: the roll-up and the lint compared only against the
    stem, so `bisector span` and `bis` were two different methods. What fills that backlog is the
    extractor SEEING the list before inventing a spelling, not the index alone.

    ⛔ The stem wins over a foreign alias: if `pca.md` exists and another note claims `pca` as an
    alias, the destination is `pca`. An index that picked by glob order would not be deterministic.
    ⚠ An alias↔alias collision is **not resolved here**: the first stem in alphabetical order wins
    and `alias_collisions` reports it — choosing in silence would decide for the user which concept
    a name denotes."""
    if not CONCEPTS.exists():
        return {}
    stems = sorted(p_.stem for p_ in note_paths(CONCEPTS, "*/*.md"))
    idx: dict = {}
    for nota in note_paths(CONCEPTS, "*/*.md"):   # los alias primero: el stem los pisa después
        try:
            fm = split_fm(nota.read_text(encoding="utf-8")) or {}
        except OSError:
            continue
        for alias in as_list(fm.get("aliases")):
            idx.setdefault(method_key(alias), nota.stem)
    for stem in stems:                       # el stem SIEMPRE gana
        idx[method_key(stem)] = stem
    return {k: v for k, v in idx.items() if k}


def alias_collisions() -> list:
    """`[(alias, [stems])]` — aliases claimed by more than one concept (#245).

    The alias is reported with the SPELLING the note wrote, not its comparison key: the user has to
    find it in a YAML, and `senal-comun` is not what is written there.

    Reported, never resolved: which concept a name denotes is curation, and picking one in silence
    is deciding for the user (regla de método 5)."""
    if not CONCEPTS.exists():
        return []
    por_clave: dict = {}
    for nota in note_paths(CONCEPTS, "*/*.md"):
        try:
            fm = split_fm(nota.read_text(encoding="utf-8")) or {}
        except OSError:
            continue
        for alias in as_list(fm.get("aliases")):
            if (k := method_key(alias)):
                por_clave.setdefault(k, []).append((nota.stem, str(alias).strip()))
    return [(pares[0][1], [st for st, _ in pares])
            for _k, pares in sorted(por_clave.items())
            if len({st for st, _ in pares}) > 1]


def name_index(nombres) -> dict:
    """`{method_key(n): n}` — a universe of DECLARED names, keyed for comparison (#243/#348).

    The companion of `declared_name`: whoever owns the universe (the note stems, the `concept` of
    every declared theme) builds the index once, and every lookup then costs one `method_key`.
    Two names colliding on one key resolve to the FIRST in alphabetical order —the same tie-break
    as `concept_alias_index`—: built over a `set`, the winner depended on iteration order and the
    universe stopped being auditable. Empty keys are dropped: a blank name denotes nothing, and
    letting it in makes `""` match every blank claim."""
    idx: dict = {}
    for name in sorted(nombres, key=str):
        if (key := method_key(name)):
            idx.setdefault(key, str(name))
    return idx


def declared_name(nombre, index: dict) -> str | None:
    """Which declared name of `index` does `nombre` denote, or `None`? Compared by `method_key`.

    ⛔ The single implementation of «does this name denote a declared concept/theme?» (#348). The
    question was re-implemented with the RAW string three times in `lint.py` alone, and one of them
    —`thesis_links` without a destination page— is a BLOCKING category: a paper writing `PCA` for
    the note `pca.md` was reported as dangling while `make_notes.theme_membership`, which already
    compared by key, said it is the same concept. The framework contradicting itself, and the half
    that blocks being the wrong one.

    ⛔ Normalising at COMPARISON time, never at write time (#243): the spelling the extractor chose
    is information about how the paper names it. The value returned is the DECLARED name, not the
    claim: what the caller needs downstream is the canonical subject."""
    return index.get(method_key(nombre))


def method_target(nombre, index: dict | None = None) -> str | None:
    """The concept note this method name denotes (stem), or `None` (#245)."""
    return declared_name(nombre, concept_alias_index() if index is None else index)


_GLOSA_FINAL = re.compile(r"\s*\([^()]*\)\s*$")


def indicator_key(nombre) -> str:
    """`method_key` after dropping the trailing parenthetical GLOSS (#250).

    `activity_indicators_expected` is prose written for a human —`BIS (bisector de la CCF)`,
    `S-index (Ca II H&K)`— so comparing it raw against concept stems makes **every** entry dangle,
    and a backlog that is born 100 % false is one nobody looks at again. ⛔ Only the trailing
    parenthesis, and only when COMPARING: the field itself is never rewritten (same doctrine as
    `method_key`)."""
    return method_key(_GLOSA_FINAL.sub("", str(nombre or "").strip()))


def method_matches(concepto: str, nombres) -> bool:
    """Does any of those method names denote `concepto`? Compared by `method_key` (#243)."""
    clave = method_key(concepto)
    return bool(clave) and any(method_key(n) == clave for n in as_list(nombres))


def looks_decidable(salvedad: str) -> bool:
    """Does this prose caveat make a claim a script could settle? (#234)

    The measured failure of #213 is a caveat that **invents** a defect of the artefact — «the
    `.txt` lost this symbol» — published under the very heading a consumer reads to decide how much
    to trust the extraction. #213 gave that claim a structured form and a `grep`; what it did not
    give is anything that makes the extractor USE it.

    High-signal heuristic, same contract as the implementation-leak detector: it points at caveats
    worth restating as `SALVEDAD_TIPOS`, it does not judge them.

    ⛔ #452 — the THIRD decidable one is «which document was read», and it goes through the SAME
    anchor as the #449 detector (`_DOC_EN_DISCO_RE`, one implementation): the three witnesses of
    `doc_on_disk` settle it, so in prose it is debt. Structured (`pdf_leido`) the bibcode is inside
    the caveat and nothing has to be guessed about whose PDF the sentence is about — which is the
    whole reason #449 came back at 0/5 precision."""
    texto = str(salvedad or "")
    return bool(_SALVEDAD_DECIDIBLE.search(texto) or _DOC_EN_DISCO_RE.search(texto))


def is_stamped_section(heading: str) -> bool:
    """Public entry point for the stamped-section test (#214).

    `solo_prosa` was the only consumer, so the predicate stayed private — but a second detector
    needs it **keeping line numbers**, which `solo_prosa` cannot give (it drops lines). Exposing
    the predicate is the fix; re-implementing the heading match at the call site is exactly the
    duplicated-rule bug that method rule nº 2 is about."""
    return _es_estampada(heading)


def stamped_scope(line: str, dentro: bool) -> bool:
    """Am I inside a stamped section after reading `line`? The ONE implementation of that rule.

    ⛔ #432 — the scope of a stamped section ends at the **next `## `**, never at any `#`. It had
    two implementations with different semantics: `solo_prosa` skipped to the next `## `, while
    `lib_blocks.split_blocks` re-evaluated on EVERY heading, so a `###` **inside**
    `## Verificación de citas` turned the exclusion off and its items came back as citable blocks —
    `pairs_of` would emit a pair from inside the very block that judges it, the self-referential
    loop this module's docstring says it avoids, and a pair nobody can resolve.

    Latent (the #344 template writes the three sub-sections as paragraphs, not
    `###`), and nothing forbids titling one with `###`: the failure mode is phantom pairs inside
    the block that audits them. Same family as #214 — one rule, one function."""
    s = line.strip()
    return is_stamped_section(s) if s.startswith("## ") else dentro


# ── Note-shape regexes: ONE definition each (AUD-277/AUD-278) ──────────────────────────────────
# Method rule nº 4: every check that looks at note text normalizes the markdown first — and with
# the same regex living in two modules the next fix (#176/#224-style) lands on one copy. These
# were duplicated literally across `lib_blocks`, `lint`, `make_notes`, `bench_verify` and
# `fetch_web`; those modules keep their historical names as aliases of the constants below.
#
# `[[target]]` — demands a delimiter (`]`, `|` or `#`) after the target and stops at the newline:
# without that, an unclosed `[[` swallowed the NEXT link and its destination was reported orphan.
LINK_RE = re.compile(r"\[\[([^\]\|#\n]+)(?=[\]\|#])")
#: "looks like a bibcode / citekey": 4 digits + letter. Decides which link targets count as
#: citations (coverage, orphans, bench) and which citekeys `fetch_web` accepts (INV-27).
BIBCODE_LIKE_RE = re.compile(r"^\d{4}[A-Za-z]")
#: `|---|---|` — table structure, never content.
SEP_ROW_RE = re.compile(r"^\|[\s\-:|]+\|?$")
#: #188 · the body mark of a paper note: `## Vista — <sujeto>`, one per lens. The dash is
#: accepted in its three forms: `make_notes` writes the long one, but a hand-edited note with `-`
#: has its view done and a strict detector would report it missing — a false positive on real
#: work, the worst currency for a blocking gate.
VISTA_RE = re.compile(r"^##\s+Vista\s*[—–-]\s*(.+?)\s*$", re.M)
_VISTA_HEAD = VISTA_RE
_EJES_HEAD = re.compile(r"^\*\*Ejes:\*\*\s*$", re.M)
_EJE_BULLET = re.compile(r"^-\s+\*\*(.+?):\*\*", re.M)
#: #239/#395c · la sub-sección de una SEGUNDA lectura del mismo sujeto, dentro de su `## Vista`.
_LENTE_HEAD = re.compile(r"^###\s+Lente\s+—\s+(.+?)\s*$", re.M)


def view_axes(text: str) -> dict:
    """`{(subject, emphasis): {axes answered}}` — the bullets of each view's `**Ejes:**` block (#270).

    #254 made the prompt derive its axes from `relevance.facets` and left no net: nothing compares
    the axes a view **answers** against the lens it **declares**.

    ⚠ Only bullets INSIDE the `**Ejes:**` block count: `- **Aporte:**`, `- **Métodos:**` and
    `- **Hueco:**` are not axes, and a plain bold-bullet regex would count them. Headings inside a
    code fence are skipped, same as `lint.vistas_en_cuerpo` (AUD-178).

    ⛔ The key is the PAIR `(subject, emphasis)`, and each `### Lente — <emphasis>` sub-section is
    read on its own (#395c). Keyed by subject alone, and taking only the FIRST `**Ejes:**` of the
    section, a second reading of the same subject (#239) was compared against the first lens's
    answers, and came out as *"answers NONE of its axes"* with them answered right there. It is the shape of #373 in another consumer — the parser not going
    in where the content lives. The base view (no emphasis) keys on `""`."""
    out: dict = {}
    for sujeto, enfasis, ini, fin in view_lens_spans(text):    # #697: one partition, not two
        if (ejes := _axes_of_chunk(text[ini:fin])):
            out.setdefault((sujeto, enfasis), set()).update(ejes)
    return out


def view_lens_spans(text: str) -> list:
    """`[(subject, emphasis, start, end)]` — one span per reading, offsets into `text` (#395).

    The same partition `view_axes` reads, exposed for whoever has to WRITE inside one reading
    (the `--restamp-lente` backfill): the axes of a second lens live in its `### Lente — …`
    sub-section, and a writer that cannot see that boundary would append them to the wrong one."""
    dentro = _offsets_en_fence(text)
    encabezados = [(m.start(), m.group(1).strip()) for m in _VISTA_HEAD.finditer(text)
                   if m.start() not in dentro]
    out = []
    for i, (ini, sujeto) in enumerate(encabezados):
        fin = encabezados[i + 1][0] if i + 1 < len(encabezados) else len(text)
        if (corte := re.search(r"\s+[^\w\s]", sujeto)):
            sujeto = sujeto[:corte.start()].strip()
        out += [(sujeto, enf, ini + a, ini + b) for enf, a, b in _lens_chunks(text[ini:fin])]
    return out


def _lens_chunks(seccion: str) -> list:
    """`[(emphasis, start, end)]` — a view section split at its `### Lente — <emphasis>` headings.

    What comes before the first sub-heading is the base reading and carries `""`; a section without
    sub-headings yields exactly one chunk, so the caller has no special case (#395c)."""
    heads = [(m.start(), m.group(1).strip()) for m in _LENTE_HEAD.finditer(seccion)]
    if not heads:
        return [("", 0, len(seccion))]
    out = [("", 0, heads[0][0])]
    for j, (ini, enfasis) in enumerate(heads):
        out.append((enfasis, ini, heads[j + 1][0] if j + 1 < len(heads) else len(seccion)))
    return out


def axes_block_end(trozo: str):
    """Offset in `trozo` where its `**Ejes:**` block ends (`None` if it has none) — the ONE
    definition of that boundary, shared by the reader (`view_axes`) and the writer that inserts
    there (`make_notes._backfill_axes`, #565).

    El bloque son los bullets que siguen al encabezado: se saltean las líneas en blanco iniciales
    (el escritor deja una) y se corta en el primer blanco. Sin cortar en el blanco,
    `- **Aporte al tema:**` —que vive más abajo y NO es un eje— entraba al conjunto y tapaba el
    hueco que el detector busca. ⛔ Un valor MULTILÍNEA no corta (#565): una línea no vacía pegada
    a un bullet es su continuación, sangrada (como la escribe `axis_bullet`) o no (las notas
    escritas antes, que markdown lee igual como continuación «perezosa»); tras un blanco, sigue
    sólo si la próxima línea no vacía está SANGRADA (el párrafo siguiente del mismo ítem)."""
    m_ejes = _EJES_HEAD.search(trozo)
    if not m_ejes:
        return None
    lineas = trozo[m_ejes.end():].split("\n")
    pos, arranco = m_ejes.end(), False
    for i, linea in enumerate(lineas):
        if not linea.strip():
            sigue = next((x for x in lineas[i + 1:] if x.strip()), "")
            if arranco and not sigue[:1].isspace():
                break
        elif not (arranco or linea.strip().startswith("- ")):
            break
        else:
            arranco = True
        pos += len(linea) + 1
    return min(pos, len(trozo))


#: #270 · what is stamped on an axis the extraction answered EMPTY (lives here: `lib_blocks` reads it, #640).
SIN_DATOS = "_(sin datos)_"


def axis_bullet(eje: str, valor: str) -> str:
    """`- **eje:** valor`, with the continuation lines of a multi-line value INDENTED (#565): the
    bullet stays one markdown list item, and `axes_block_end` reads it as one."""
    import textwrap
    return f"- **{eje}:** " + textwrap.indent(str(valor).strip(), "  ").lstrip()


def _axes_of_chunk(trozo: str) -> set:
    """The axis names of the `**Ejes:**` block of one chunk (`set()` if it has none) — the bullets
    up to `axes_block_end` (#565)."""
    if (fin := axes_block_end(trozo)) is None:
        return set()
    bloque = trozo[_EJES_HEAD.search(trozo).end():fin]
    return {m.group(1).strip() for m in _EJE_BULLET.finditer(bloque)}


def solo_prosa(body: str) -> str:
    """El cuerpo SIN las secciones que estampa la máquina — lo que alguien escribió de verdad."""
    out, saltando = [], False
    for ln in body.split("\n"):
        saltando = stamped_scope(ln, saltando)      # #432 — una sola implementación de la regla
        if not saltando:
            out.append(ln)
    return "\n".join(out)


def _offsets_en_fence(text: str) -> set:
    """Offsets de comienzo de línea que caen DENTRO de un ```code fence```.

    ⛔ `section_start` matcheaba un encabezado de ejemplo dentro de un fence. Medido el 2026-08-28:
    una nota con el bloque de verificación ilustrado en un fence y el bloque **real** más abajo hacía
    que `parse_verif_table` leyera **el del ejemplo** — devolvía una sola fila, la del fence, con su
    `no-soportada` de muestra (bloqueante) mientras **todos los pares reales caían a «sin
    verificar»**.

    Es una asimetría dentro del mismo framework: `lib_blocks.split_blocks` excluye los fences **a
    propósito** y este cortador no. La doc del repo está llena de bloques de ejemplo en fences, así
    que la población existe.
    """
    #  @inv INV-98
    dentro, fenced, off = set(), False, 0
    for ln in text.split("\n"):
        if ln.lstrip().startswith("```"):
            fenced = not fenced
            dentro.add(off)
        elif fenced:
            dentro.add(off)
        off += len(ln) + 1
    return dentro


#: #506 · characters that, glued right after a header, continue a subject slug (never a suffix).
_SLUG_CONT = ("-", "_")


def _header_suffix_ok(cola: str) -> bool:
    """INV-98 — may `cola` (the rest of the line after a header) follow it and still be that
    header? Nothing, or punctuation (#176) that does not continue the name (#506). ONE rule for
    `section_start` and `_es_estampada` (#659: the second copy had lost #506)."""
    if cola[:1] in _SLUG_CONT:
        return False
    resto = cola.strip()
    return not resto or not resto[0].isalnum()


def section_start(text: str, header: str) -> int:
    """Index where the `header` section starts, anchored to a line break, or -1 if absent.

    A bare `str.find(header)` also matches a mention **inside** a line — and pointing the reader at
    a section from prose is exactly what a well-written note does: ``Valores en `## Inventario por
    eje` ``. The bare find takes that mention, the caller slices up to the real header, and the
    section comes back empty.

    With the bare find, the #101 detector accused a filled inventory of *"the cross-paper contrast
    left no trace"* — the very step that did run. A map that misattributes is worse than an empty
    one.

    Trailing text after the header is allowed on purpose: real headers carry suffixes
    (`## Papers (25 · 16 sintetizados…)`, `## Verificación de citas (2026-08-25)`). What is NOT
    allowed is anything before it on the same line — that is the whole point.

    A suffix is punctuation, never more words (#176). `## Papers` is a **prefix** of
    `## Papers que tocan este tema (auto)`, so the loose match had `stamp_papers_table` overwrite
    the concept roll-up and `stamp_concept_rollup` return `False` forever — silently, and taking
    D-24's *Entró por* column with it. Any two sections where one names a prefix of the other hit
    the same trap, so the rule lives here and not at the call site.

    ⛔ And the suffix never CONTINUES the name (#506): a subject name may itself carry
    punctuation, so `## Vista — ica` matched `## Vista — ica-ruido` (the stripped rest `-ruido`
    starts with punctuation): the harvester refused to write the `ica` view because it saw the
    `ica-ruido` prose, and `--force` would have overwritten it. A glued
    alphanumeric, `-` or `_` continues a slug; the tolerated suffix is the one that does not.
    """
    #  @inv INV-98
    dentro = _offsets_en_fence(text)
    for i in ([0] if text.startswith(header) else []) + _header_hits(text, header):
        if i in dentro:
            continue        # el encabezado vive dentro de un ```code fence```: es un EJEMPLO
        if _header_suffix_ok(text[i + len(header):].split("\n", 1)[0]):
            return i        # #506: `-`/`_` continue a subject name (`ica` vs `ica-ruido`)
    return -1


def section_span(text: str, header: str) -> tuple[int, int] | None:
    """`(start, end)` of the section opening at `header`, up to the next `## ` (or EOF).

    Lives here, next to `section_start`, because it has TWO consumers (the stamper of the reading
    aids and the duplicate detector of #216) and "where does a section end" is exactly the kind of
    rule that grows a second, subtly different copy at the second call site — the failure this repo
    already paid for twice (`section_start` itself, and `_es_estampada`)."""
    inicio = section_start(text, header)
    if inicio < 0:
        return None
    nxt = text.find("\n## ", inicio + 1)
    return inicio, (len(text) if nxt < 0 else nxt + 1)


def section_text(text: str, header: str) -> str:
    """The section opening at `header`, cut BEFORE the `\n` of the next `## ` (or EOF); `""` if
    absent. Same cut as `section_span`, without its trailing newline (#625)."""
    span = section_span(text, header)
    if span is None:
        return ""
    ini, fin = span
    return text[ini:fin - 1 if fin < len(text) else fin]


def _header_hits(text: str, header: str) -> list[int]:
    """Every line-anchored occurrence of `header`, in order. Plural because the first one may be a
    longer heading that only *starts* with it (#176) and the real section comes later."""
    out, j = [], text.find("\n" + header)
    while j >= 0:
        out.append(j + 1)
        j = text.find("\n" + header, j + 1)
    return out


STARS = WIKI / "stars"
PAPERS = WIKI / "papers"
CONCEPTS = WIKI / "concepts"
QUERIES = WIKI / "queries"
MATRICES = WIKI / "matrices"
INDEX = WIKI / "index.md"
LOG = WIKI / "log.md"
STATUS = VAULT / "STATUS.md"        # #302: estado vigente de la instancia (se REESCRIBE, no se appendea)

# ── #344 · el hermano de auditoría: `<nota>.verif.md` ────────────────────────────────────────────
#
# El bloque `## Verificación de citas` es la mayor parte de una nota de entidad y **no es para el
# lector** —es para el lint y para re-auditar—.
# La tabla se va al hermano; la nota conserva la línea de cabecera (que es la afirmación), las tres
# sub-secciones de hallazgos y un puntero.
#
# ⚠ Hermano en el MISMO directorio, no un `.verif/` oculto: con punto Obsidian lo esconde y el par
# deja de ser obvio.
VERIF_SUFFIX = ".verif.md"


def is_verif_sidecar(path) -> bool:
    """Is this file a verification sidecar rather than a note? (#344)"""
    return Path(path).name.endswith(VERIF_SUFFIX)


def verif_sidecar(note) -> Path:
    """The sidecar that holds this note's verification table (#344).

    ⛔ **The one implementation of «where does this note's table live».** Four consumers read that
    table (`lint`, `make_notes`, `reverify_subset`, `contrast`) and this repo has paid seven times
    in one day for the same rule written twice (#215, #324, #331, #335, #339, #346, #347)."""
    p = Path(note)
    return p.with_name(p.stem + VERIF_SUFFIX)


def note_paths(base, pattern: str = "*.md") -> list:
    """Note files under `base`, in a stable order and **without the sidecars** (#344).

    Every enumerator globs `*.md`, and a sidecar matches: without this it would be swept as a note
    —no frontmatter, no type, and a stem (`ica.verif`) no wikilink names—, so it would report as
    broken frontmatter and get stamped as if it were content. What it holds is the audit trail of
    its note, not a note."""
    base = Path(base)
    if not base.exists():
        return []
    return sorted(p for p in base.glob(pattern) if not is_verif_sidecar(p))


def iter_extractions(slug: str | None = None):
    """`(path, data)` for every extraction JSON under `raw/extraccion/<slug or *>/`, in path order.

    ⛔ ONE walk of the directory (#675): six readers carried their own copy of it. `data` is `None`
    when the file is not a readable JSON object, so the reader that must SAY so (`replace_pdf`, about
    the paper it is replacing) still can; the rest skip it. Identity is `extraction_identity(data)`
    (#374), never the file name."""
    for f in sorted(EXTRACCION.glob(f"{slug or '*'}/*.json")) if EXTRACCION.exists() else []:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        yield f, (data if isinstance(data, dict) else None)


def get_mailto() -> str:
    """Contact email for the polite pools of OpenAlex, Crossref and Unpaywall — **opt-in**.

    Reads `ALMAGESTO_MAILTO` or `vault/config/mailto`, and returns `""` when neither is set. The
    three services work without it; the address only buys a faster rate-limit tier.

    ⛔ It is NOT taken from `git config user.email` any more. That address is the operator's personal
    data, offered to git for authorship — not for egress to three third parties on every run, with
    no opt-in and no way to turn it off, embedded in the URL and therefore in any
    `raise_for_status` message and any proxy log. Sending
    a personal identifier is a decision that belongs to whoever owns the address, so it is declared
    once, in a gitignored file, exactly like the ADS token.
    """
    #  @inv INV-67
    v = os.environ.get("ALMAGESTO_MAILTO")
    if v and v.strip():
        return v.strip()
    if MAILTO_FILE.exists():
        return MAILTO_FILE.read_text(encoding="utf-8").strip()
    return ""


def get_ads_token() -> str:
    """Token ADS desde env ADS_DEV_KEY o vault/config/ads_dev_key (gitignored — nunca se commitea)."""
    tok = os.environ.get("ADS_DEV_KEY")
    if tok:
        return tok.strip()
    if ADS_KEY_FILE.exists():
    #  @inv INV-67
        return ADS_KEY_FILE.read_text().strip()
    raise RuntimeError(
        "No hay token ADS. Poné vault/config/ads_dev_key o exportá ADS_DEV_KEY. "
        "Token gratis en https://ui.adsabs.harvard.edu/user/settings/token"
    )


def require_field(meta: dict, key: str, entry: str, yaml_name: str, hint: str = ""):
    """Campo OBLIGATORIO de una entrada de config: si falta o está vacío, salida amigable
    (qué entrada, qué campo, en qué archivo) en vez de un KeyError crudo con traceback.
    Para los índices duros que los scripts acceden a pelo (`ads_object`/`simbad` en stars,
    `query` en themes) — un campo olvidado al cargar la entrada a mano es el caso típico."""
    val = meta.get(key)
    if val in (None, ""):
        raise SystemExit(
            f"la entrada '{entry}' no tiene `{key}` en vault/config/{yaml_name} — "
            "agregalo (ver el ejemplo comentado del YAML)." + (f" {hint}" if hint else ""))
    return val


_RUN_PARSES: dict | None = None     # {path: (data, exc, tb)} while `config_read_once` is active


@contextlib.contextmanager
def config_read_once():
    """Within this scope every config YAML is parsed ONCE (#396, #667).

    The lint asked for `stars.yaml`, `themes.yaml`, `objective.yaml` and each registro hundreds of
    times per run, through helpers that each re-parse: 81 % of `collect` on the Tesis. Scoped to ONE
    run on purpose, like `lint.alias_index_cache` — a module cache would answer about a vault that
    already changed — and with no mtime key: ONE snapshot per run, so wrap only code that writes no
    config (the lint writes only `outputs/`); `_publicar` refuses a `vault/config/` write inside the
    scope (#689), so that precondition is watched, not just stated. Every caller gets a deep COPY
    (`save_decisiones` mutates what `load_registro` returns), and a read or parse error is re-raised
    to EVERY caller, so each consumer still declares its own «not evaluated» (D-43).
    Usable as a decorator (`contextlib` builds a fresh scope per call); nested scopes share the outer
    one.  @inv INV-174"""
    global _RUN_PARSES
    outer = _RUN_PARSES
    _RUN_PARSES = {} if outer is None else outer
    try:
        yield
    finally:
        _RUN_PARSES = outer


def _parse_config(path: Path):
    """`yaml.safe_load` of a config file, raising whatever reading or parsing raises — once per
    path inside `config_read_once` (see there for the copy and the error). The cached error is
    re-raised with its ORIGINAL traceback: re-raising the same object appended each caller's frames
    to the last one's (#689: 17 → 19 → 21 frames).  @inv INV-80, INV-174"""
    if _RUN_PARSES is None:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    key = Path(path)
    if key not in _RUN_PARSES:
        try:
            with open(key, encoding="utf-8") as fh:
                _RUN_PARSES[key] = (yaml.safe_load(fh), None, None)
        except Exception as exc:                    # noqa: BLE001 — re-raised below, to every caller
            _RUN_PARSES[key] = (None, exc, exc.__traceback__)
    data, exc, tb = _RUN_PARSES[key]
    if exc is not None:
        raise exc.with_traceback(tb)
    return copy.deepcopy(data)


def load_stars() -> dict:
    """dict {nombre_canonico: {slug, simbad, ads_object, aliases, data_local}}. Un YAML vacío
    (instancia recién creada / sólo comentarios) parsea a None → {} para que star_by_slug dé su
    KeyError amigable y no un AttributeError (mismo guard que load_themes)."""
    return _parse_config(STARS_YAML) or {}


def star_by_slug(slug: str) -> tuple[str, dict]:
    """Devuelve (nombre_canonico, meta) buscando por slug. Lanza KeyError si no existe."""
    for name, meta in load_stars().items():
        if isinstance(meta, dict) and meta.get("slug") == slug:
            return name, meta
    raise KeyError(f"slug desconocido: {slug!r}. Definilo en vault/config/stars.yaml")


def load_themes() -> dict:
    """dict {slug: {title, area, concept, query, aliases}} (registro de temas, análogo a stars)."""
    if not THEMES_YAML.exists():
        return {}
    return _parse_config(THEMES_YAML) or {}


def theme_by_slug(slug: str) -> tuple[str, dict]:
    """Devuelve (slug, meta) del tema. La clave del YAML ES el slug. KeyError si no existe."""
    themes = load_themes()
    if slug in themes:
        return slug, themes[slug]
    raise KeyError(f"tema desconocido: {slug!r}. Definilo en vault/config/themes.yaml")


def all_subjects() -> list[tuple[str, str, str, dict]]:
    """Every subject the vault declares, as `(kind, slug, name, meta)` — stars first, then themes.

    The single implementation of «sweep the subjects and get each one's slug», because the two
    configs answer that differently: a star's slug is a FIELD of its entry, a theme's slug is the
    KEY of the YAML (`theme_by_slug`: «la clave del YAML ES el slug»). Asking a theme entry for
    `slug` returns `None` and drops the subject **in silence** — written twice inside `lint.py`
    and wrong the second time: `extraccion_no_declarada` (INV-83) `continue`d on every theme, so
    the silent reading cut that D-13/D-15 exists to catch was unwatched for 2 of the 3 subjects of
    a real vault (#346). Same shape as #215/#324/#331/#335/#339.

    `name` is how a paper NAMES this subject in `stars`/`thesis_links`: the canonical key for a
    star, the slug for a theme (whose `concept` may add a second name, which is the caller's
    business — this function does not guess which one a claim used).

    An unreadable config contributes nothing instead of raising: every caller is a detector that
    reports broken YAML in its own category (`stars_error`/`themes_error`), and a sweep that dies
    on one config would report nothing about the half that is fine. A star entry with no
    resolvable slug is dropped for the reason both call sites already drop it: with no slug there
    is no note and no registro to point at.  @inv INV-83"""
    out: list[tuple[str, str, str, dict]] = []
    for name, meta in ({} if stars_error() else load_stars()).items():
        if isinstance(meta, dict) and meta.get("slug"):
            out.append(("star", str(meta["slug"]), str(name), meta))
    for slug, meta in ({} if themes_error() else load_themes()).items():
        out.append(("theme", str(slug), str(slug), meta if isinstance(meta, dict) else {}))
    return out


def subject_kinds(slug: str) -> tuple[str, ...]:
    """Which subject configs define `slug`: `("star",)`, `("theme",)`, both, or empty (#331).

    The single implementation of «is this slug a star or a theme?», the question every "next step"
    hint has to answer before printing a command: `make_notes.py <slug>` reads `stars.yaml` and
    needs `--theme` to read `themes.yaml`. Answering it again at each call site is the shape of
    #215/#324 — the same rule written twice and already diverged.

    A tuple, not a single winner: with both configs defining the slug there is no precedence to
    invent, and the caller asks about the kind it needs (`"star" in subject_kinds(slug)`). An
    unreadable config answers "not defined here" rather than raising: this feeds messages, and a
    hint that crashes is worse than a hint that is short — the strict loaders (`star_by_slug`,
    `themes_error`) are what report a broken YAML.  @inv INV-141"""
    kinds = []
    for kind, lookup in (("star", star_by_slug), ("theme", theme_by_slug)):
        try:
            lookup(slug)
        except (KeyError, RuntimeError, OSError, yaml.YAMLError, UnicodeDecodeError):
            continue
        kinds.append(kind)
    return tuple(kinds)


def entity_slug(path) -> str | None:
    """The subject slug this entity note belongs to, or `None` if it is not one (#233).

    A star note is named after its slug; a concept is named after the `concept` its theme declares,
    which is **not** the slug — hence the lookup through `themes.yaml` instead of the filename.
    Returns `None` for papers, queries and matrices: those carry no state line.
    Lives here since #550: `write_verif_sidecar` re-stamps the state line too."""
    p = Path(path).resolve()                 # a CLI hands a relative path; the lint an absolute one
    nombre = p.stem
    if STARS.resolve() in p.parents:
        return nombre
    if CONCEPTS.resolve() not in p.parents:
        return None
    if themes_error():
        return None
    for slug_t, meta in (load_themes() or {}).items():
        if str(as_map(meta).get("concept") or slug_t) == nombre:
            return slug_t
    return None


def entity_note(slug: str) -> Path | None:
    """The star or concept note of `slug`, found through `entity_slug` (its inverse), or `None`."""
    return next((p for p in [*note_paths(STARS), *note_paths(CONCEPTS, "*/*.md")]
                 if entity_slug(p) == slug), None)


def make_notes_cmd(slug: str) -> str:
    """The `make_notes.py` invocation that actually runs for `slug` — with `--theme` when it is a
    theme (#331).

    Two scripts printed this command with the slug interpolated and no flag, so on a theme they
    told the operator to run something that died with a raw `KeyError` blaming `stars.yaml` for a
    slug correctly defined in `themes.yaml`. A slug
    defined in both configs, or in neither, gets the bare form: that is the invocation `make_notes`
    resolves (or refuses) — never a flag guessed on its behalf."""
    return _subject_cmd("make_notes.py", slug)


def query_ads_cmd(slug: str) -> str:
    """The `query_ads.py` invocation that regenerates `build/<slug>/ads.json`, with `--theme` on a
    theme (#683): the bare form dies on a theme with a `KeyError` blaming `stars.yaml`."""
    return _subject_cmd("query_ads.py", slug)


def _subject_cmd(script: str, slug: str) -> str:
    """`python scripts/<script> <slug>`, plus `--theme` only when `slug` is a theme alone (#331)."""
    theme_only = subject_kinds(slug) == ("theme",)
    return f"python scripts/{script} {slug}" + (" --theme" if theme_only else "")


def subject_refusal(slug: str, expected: str, consequence: str,
                    remedy: str | None = None) -> str | None:
    """Why this invocation cannot run on `slug`, or `None` when it can (#331, lifted by #343).

    Three scripts resolve their subject through `star_by_slug`/`theme_by_slug` on the way in, so a
    theme slug without `--theme` died with a raw `KeyError` telling the operator to define in
    `stars.yaml` a slug that is correctly defined in `themes.yaml` — following that instruction
    adds a fake star to the config. #331 fixed it in `make_notes` only.

    D-43: a step that cannot run **declares it**. It neither degrades (the `--theme` is not guessed
    on the operator's behalf: a concept is a different operation) nor blows up halfway, and the
    message names **both** configs.

    The rule lives here once and not copied per script — the shape of #215/#324/#335, already
    diverged three times in this repo. What each caller supplies is only what it alone knows: the
    `consequence` (what did not happen) and the `remedy`, which is **not** always "you forgot the
    flag": a theme has no ground-truth at all, so `fetch_ground_truth` offers no command rather than
    sending the operator to run something that does not exist.  @inv INV-141"""
    kinds = subject_kinds(slug)
    if expected in kinds:
        return None
    # AUD-217 — con el YAML del tipo pedido ROTO, el sujeto puede estar definido y no leerse:
    # «definilo ahí» sería la receta que fabrica una estrella duplicada. Se dice el error real
    # (INV-80), que es lo que hay que arreglar.
    _err = stars_error() if expected == "star" else themes_error()
    if _err:
        return (f"⛔ no se puede resolver '{slug}': {_err} — arreglá el YAML antes de correr este "
                f"paso ({consequence}).")
    que = {"star": "una estrella (`vault/config/stars.yaml`)",
           "theme": "un tema (`vault/config/themes.yaml`)"}
    if kinds:
        linea = f"⛔ '{slug}' es {que[kinds[0]]}, no {que[expected]} — {consequence}."
        return linea + (f"\n   {remedy}" if remedy else "")
    return (f"⛔ slug desconocido: '{slug}' — no está en `vault/config/stars.yaml` ni en "
            f"`vault/config/themes.yaml`, así que {consequence}. Definilo ahí antes de correr "
            f"este paso.")


def load_objective() -> dict:
    """El OBJETIVO de la bóveda (vault/config/objective.yaml): name/short/description y el
    clasificador de relevancia (`relevance.facets`, `relevance.noise_doctypes`). Es
    lo que define qué papers son 'core'.

    Un YAML inválido degrada a `{}` (no propaga `YAMLError`/`OSError`): el skill `setup` hace que
    el agente escriba REGEX dentro de YAML —un `:` sin comillas dentro de un patrón es el error más
    probable de toda la config— y `load_objective` lo llama el lint, que es la compuerta de CI y
    cuyo contrato es "ante una bóveda rara reporta, no se muere". El archivo AUSENTE sigue siendo
    un error duro (`RuntimeError` explícito): no hay ejemplo del template que copiar por default,
    así que ahí sí conviene frenar en vez de seguir con un objetivo vacío."""
    if not OBJECTIVE_YAML.exists():
        raise RuntimeError(
            "Falta vault/config/objective.yaml. Es el archivo que define el objetivo de la "
            "bóveda y el clasificador de relevancia. Partí del ejemplo del template."
        )
    try:
        data = _parse_config(OBJECTIVE_YAML)
    except (yaml.YAMLError, UnicodeDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


# Lente del BUSCADOR (`fq` de Solr): acota el universo de toda query de DESCUBRIMIENTO
# **server-side, antes de traer nada**. Vive acá y no en `query_ads` desde 1.166.0 (#351) porque el
# lint resuelve la misma cascada para el aviso del tema de método y no puede importar ese módulo
# (arrastraría `requests`) — dos implementaciones de esta regla es cómo un `null` termina
# significando cosas distintas según quién lo lea.
ASTRO_FQ = "database:astronomy"          # default histórico; la instancia puede declarar otro


def fq_value(v, archivo: str, donde: str) -> str | None:
    """A declared `search_fq:` → the `fq` that gets sent, or `None` for the deliberate `null`.

    Shared by both levels (objective and theme) on purpose: two implementations of the same rule is
    how a `null` ends up meaning different things depending on who reads it."""
    if v is None or v == "":
        return None                       # `null` declarado: no acotar, a propósito (#85)
    # AUD-182 / INV-119 — `str(v)` sobre una lista manda el **`repr` de Python** a Solr
    # (`['a', 'b']`), que no es una query: ADS devuelve otra cosa (o nada) y el corpus queda
    # filtrado por un `fq` que nadie escribió, con el registro guardando ese repr como la lente
    # vigente. La forma se valida como el resto de la config: falla ruidoso.
    if not isinstance(v, str):
        raise RuntimeError(
            f"{archivo}: {donde} → search_fq tiene que ser un string con el `fq` "
            f"de Solr y es {type(v).__name__} ({v!r}). Si querés varias condiciones, escribilas en "
            f"un solo string (`database:astronomy AND property:refereed`); una lista se manda como "
            f"su repr de Python y filtra el corpus con una regla que nadie escribió."
        )
    return v


def objective_search_fq() -> str | None:
    """The searcher lens declared in `objective.yaml`, with its three states (#85, D-43).

    Undeclared → `ASTRO_FQ`; declared with a value → that one; declared **`null`** → `None`, i.e.
    search all of ADS on purpose. `query_ads.search_fq` calls it for the objective level, and the
    lint calls it to know what a theme that declares none of its own inherits (#351).

    @inv INV-119"""
    rel = as_map(load_objective().get("relevance"))
    if "search_fq" not in rel:
        return ASTRO_FQ
    return fq_value(rel.get("search_fq"), "vault/config/objective.yaml", "relevance")


def theme_inherited_fq(meta: dict | None) -> str | None:
    """The global `fq` a METHOD theme silently inherits by not declaring its own (#351).

    A theme that declares its own `facet:` is by definition a **method theme** (D-26: the global
    lens is *«activamente dañina»* there). If it also leaves `search_fq` undeclared it inherits the
    objective's — `database:astronomy` in an astro vault — which excludes its own literature
    **server-side, before anything is fetched**, and no `facet:` can recover it: the facet
    classifies what was already brought in — with `database:astronomy` the fundacional gate never
    opens, and a theme can close without its canon.

    Returns the inherited `fq` when it is worth a warning, `None` otherwise. Three ways to stay
    silent, each a real case: no `facet:` of its own (not a method theme); `search_fq` declared —
    **`null` included**, which is a decision and does not read like not declaring anything; and an
    objective that itself narrows nothing (there is no exclusion to warn about). It warns and
    decides nothing: the three states of `search_fq` are unchanged."""
    tema = as_map(meta)
    if not tema.get("facet") or "search_fq" in tema:
        return None
    return objective_search_fq()


def has_destination(fm: dict) -> bool:
    """Does this paper note belong to some ENTITY (D-23)? Any of `stars`, `thesis_links`, `methods`
    populated. ONE rule for the lint's `sin_destino` and `entity.delete`'s orphan warning (#700):
    they disagreed on a loose scalar (`methods: pca`), whose form the lint blocks elsewhere.
    @inv INV-94"""
    fm = as_map(fm)
    return any(fm.get(k) for k in ("stars", "thesis_links", "methods"))


def year_of(v) -> int | None:
    """Four-digit year inside a `year` value (`2011`, `"2011a"`, `2011-12-12`), or `None` — ONE
    rule for the lint and `check_sources` (#700): three copies, one anchored at the start, two
    bounded by `\b`, which no letter ends (`"2011a"` gave `None`). Bounded by a non-digit."""
    m = re.search(r"(?<!\d)(1[5-9]\d\d|20\d\d)(?!\d)", str(v or ""))
    return int(m.group(1)) if m else None


def note_has_reading(fm: dict) -> bool:
    """Did anyone READ this paper (extraction paid)? `methods` populated is sufficient but not
    necessary (#188/#207): a view with `fecha` says the reading happened even when the method
    was not the theme's. ONE rule for every deleter (`triage.drop_core`,
    `make_notes._consolidar_duplicado`): AUD-223 measured the second one still using the proxy the
    first had already declared insufficient, and deleting a note with a dated view."""
    fm = as_map(fm)
    return bool(as_list(fm.get("methods"))) or bool(read_subjects(fm))


def read_subjects(fm: dict) -> set:
    """The subjects this note was READ for: every `vistas[]` entry with a non-blank `fecha` (#188).

    ONE rule of «a reading» for `note_has_reading`, `note_read_for` and `load_no_vista` (#697): it
    was written three times —with and without `strip`, before and after `load_vistas`— and the same
    one-subject note came out `extraida` without a subject and `stub` with it. A malformed entry
    (a `tipo` typo) is the lint's finding: the dated reading still happened."""
    return {str(v.get("sujeto") or "").strip() for v in as_list(as_map(fm).get("vistas"))
            if isinstance(v, dict) and str(v.get("fecha") or "").strip()}


def note_stem(bibcode: str) -> str:
    """The file stem of a bibcode's artefacts (note, PDF, `.txt`, extraction): `/` is the only
    character a bibcode carries that a path cannot (`astro-ph/9605059` → `astro-ph_9605059`).
    ONE rule for the eight layers `entity.py` moves (AUD-273: three `safe_name` defs plus ten
    inline `replace("/", "_")` copies — if the rule ever changes, it changes here)."""
    return bibcode.replace("/", "_")


NOTE_ABSENT, NOTE_STUB, NOTE_READ = "sin_nota", "stub", "extraida"


def note_state(bibcode: str, subject: str | None = None) -> str:
    """Where a paper note stands: `sin_nota` (no file), `stub` (exists, no reading) or `extraida`
    (a reading was paid for). ONE definition with the #189 semantics (AUD-286: `query_ads` called
    «extraída» any note with `methods` populated — which `make_notes` merges add-only WITHOUT
    reading — while `triage` demanded a DATED view).

    Without `subject` the question is «did anyone read it?» and the rule is `note_has_reading`.
    With `subject` it is «was it read FOR this subject?»: only a view of that subject with a
    `fecha` counts — the stub is born with the subject's view and no date precisely because the
    reading has not happened yet. A malformed `vistas[]` is the lint's finding, not this one's:
    an entry that is not a map is no reading on record; a dated one is (`read_subjects`)."""
    dest = PAPERS / f"{note_stem(bibcode)}.md"
    if not dest.exists():
        return NOTE_ABSENT
    fm = split_fm(dest.read_text(encoding="utf-8"))
    if subject is None:
        return NOTE_READ if note_has_reading(fm) else NOTE_STUB
    return NOTE_READ if note_read_for(fm, {subject}) else NOTE_STUB


def note_read_for(fm: dict, subjects) -> bool:
    """Was this paper READ for one of `subjects` — a view of that subject with a `fecha`? (#574)

    The per-subject half of `note_has_reading`, ONE rule for `note_state` and the roll-up's
    `make_notes._estado_paper`: a ficha that cites a paper never read through its lens publishes
    `sintetizado` with no witness in the chain for those claims. The rule is `read_subjects`."""
    return bool(read_subjects(fm) & set(subjects))


def wikilink_re(stem: str):
    """`[[stem]]`, `[[stem|alias]]`, `[[stem#section]]` and `[[stem^block]]`, without matching a
    stem that merely prefixes it (AUD-168 / INV-84). ONE definition for the two renamers
    (`make_notes.rename_paper`, `entity.rename`): AUD-218 measured the copy in `entity` still
    missing the two anchor forms after the fix landed in `make_notes`. And `[[stem\\|alias]]`, the
    escaped pipe a link carries inside a table row (#697: the lint's `## Régimen` reader had its own
    regex for it, without `^`)."""
    return re.compile(r"\[\[" + re.escape(stem) + r"(\\?\||\]\]|#|\^)")


def rewrite_wikilinks(viejo: str, nuevo: str) -> list:
    """`[[viejo]]` / `[[viejo|alias]]` / `[[viejo#…]]` → `[[nuevo…]]` across `vault/`. Returns the
    files it rewrote. ONE rewriter for the two renamers (`entity.rename`, `make_notes.rename_paper`,
    #675): two paths that rewrite links with different rules is where the bug lives.

    The scope is `vault/`, not `wiki/` (AUD-218): `STATUS.md` links entities too. Sidecars
    (`.verif.md`, #344) are included on purpose: their `Fuente` column carries each row's
    `[[bibcode]]`, the only artefact that exists to re-audit. Both ends go through `note_stem`: the
    note is created under the sanitised stem, and so is every wikilink the repo writes. The bare
    name in prose is NOT touched — a text mentioning a star is not a link to its note."""
    rx, destino = wikilink_re(note_stem(viejo)), note_stem(nuevo)
    tocadas = []
    for f in sorted(VAULT.rglob("*.md")):
        texto = f.read_text(encoding="utf-8")
        nuevo_texto = rx.sub(lambda m: f"[[{destino}{m.group(1)}", texto)
        if nuevo_texto != texto:
            write_text_atomic(f, nuevo_texto)
            tocadas.append(f)
    return tocadas


def theme_inherited_axes(meta: dict | None) -> list | None:
    """The global reading axes a METHOD theme silently inherits by not declaring `ejes:` (#360).

    The literal mirror of `theme_inherited_fq` (#351): same signal of "method theme" (its own
    `facet:`), same three states (D-43). #307: a statistics theme asked the axes of an astro vault
    gets them back empty, and the axes it needs are never asked, scattered across `aporte` with no
    key to compare by. `search_fq` got its warning; `ejes:` got none, and
    a theme closed with every gate green without ever proposing its axes.

    Returns the inherited axis names when worth a warning, `None` otherwise: no `facet:` of its own
    (not a method theme), or `ejes:` declared — **`[]` included**, the explicit decision not to ask
    axes. Warns and decides nothing: the three states of `theme_axes` are unchanged."""
    tema = as_map(meta)
    if not tema.get("facet") or "ejes" in tema:
        return None
    return list(as_map(as_map(load_objective().get("relevance")).get("facets")))


def yaml_error(path: Path, que: str) -> str | None:
    """Motivo por el que `path` no se puede usar como registro de sujetos, o `None` si está sano.

    Hermano de `objective_error` para `stars.yaml`/`themes.yaml`. D-6 cerró la puerta de la lente
    y dejó estas dos abiertas: `load_stars`/`load_themes` **propagan** el `yaml.YAMLError`, así que
    un `:` sin comillas en un título hace morir a `lint.py` con traceback — que no es "reportar
    como bloqueante", es llevarse puestos los otros chequeos sin dejar reporte. Un chequeo que no
    puede correr tiene que decirlo (INV-87), no tumbar al que lo llama.  @inv INV-80"""
    if not path.exists():
        return None                      # ausente es legítimo: una bóveda puede no tener temas
    try:
        data = _parse_config(path)
    except yaml.YAMLError as exc:
        return f"{path} no parsea como YAML: {' '.join(str(exc).split())} ({que})"
    except OSError as exc:
        return f"{path} no se pudo leer: {exc}"
    if data is not None and not isinstance(data, dict):
        return f"{path} parsea, pero no a un mapa (es {type(data).__name__}) — {que}"
    return None


def stars_error() -> str | None:
    """@inv INV-80"""
    return yaml_error(STARS_YAML, "cada clave es una estrella")


def themes_error() -> str | None:
    """@inv INV-80"""
    return yaml_error(THEMES_YAML, "cada clave es un tema")


def objective_error() -> str | None:
    """Motivo por el que `objective.yaml` no se puede usar como lente, o `None` si está sano.

    `load_objective` colapsa tres estados en dos: archivo ausente (`RuntimeError`) y **todo lo
    demás** (YAML roto, YAML válido con forma equivocada, objetivo legítimamente vacío) en el mismo
    `{}` mudo. Esa fusión es INV-80: el clasificador seguía corriendo con una regla
    que nadie escribió, el registro guardaba esa lente vacía como si fuera la vigente, y el lint no
    decía nada.

    Esta función separa los estados **para el llamador estricto** —`query_ads`, que rehúsa operar,
    y el lint, que lo reporta como *no evaluado*— sin cambiarle la firma a `load_objective`: sus
    llamadores tolerantes siguen igual, que es lo que hace que el lint no se muera ante una bóveda
    rara.  @inv INV-80"""
    if not OBJECTIVE_YAML.exists():
        return f"{OBJECTIVE_YAML} no existe (es el archivo que define el objetivo de la bóveda)"
    try:
        data = _parse_config(OBJECTIVE_YAML)
    except yaml.YAMLError as exc:
        motivo = " ".join(str(exc).split())
        return (f"{OBJECTIVE_YAML} no parsea como YAML: {motivo}. El error más probable es un `:` "
                "sin comillas dentro de una regex de `relevance.facets` — entrecomillá el patrón.")
    except OSError as exc:
        return f"{OBJECTIVE_YAML} no se pudo leer: {exc}"
    if data is None:
        return f"{OBJECTIVE_YAML} está vacío — no hay lente con la que clasificar"
    if not isinstance(data, dict):
        return (f"{OBJECTIVE_YAML} parsea, pero no a un mapa (es {type(data).__name__}) — la lente "
                "tiene que ser un mapa con `name`/`relevance`")
    return None


# Línea delimitadora de frontmatter: `---` SOLA en su propia línea (con espacio final tolerado).
# `re.MULTILINE` para que `^`/`$` anclen a cada línea, no a los bordes del string entero.
_FM_DELIM_RE = re.compile(r"^---[ \t]*$", re.MULTILINE)
#  U+FEFF al principio del archivo. Un editor de Windows lo escribe sin avisar y **rompe el ancla**:
#  `matches[0].start() != 0`, así que `frontmatter_span` devolvía `None`, `split_fm` `{}` y
#  `lint.fm_error` tampoco lo veía (chequea `text.startswith("---")`). La nota evadía **todos** los
#  chequeos de su tipo —incluido `retracted`— sin una línea de reporte. Medido el 2026-08-28.
#  Se saca al leer, no en cada consumidor: todos abren con `utf-8`, no con `utf-8-sig`.
BOM = "\ufeff"


def fm_bounds(text: str) -> tuple[int, int] | None:
    """`(ini, fin)` — the offsets of the YAML block inside `text`, for a surgery that rebuilds the
    note as `text[:ini] + nuevo_head + text[fin:]`.

    ⛔ AUD-147 — eleven surgeries in `make_notes` located the frontmatter with
    `startswith("---\n")` + `find("\n---\n", 4)` while `frontmatter_span` (the parser everything
    else uses) matches the delimiter as a **line**: `^---[ \t]*$`. So a note whose closing `---`
    carries a trailing space parses perfectly for `split_fm` and every one of those eleven
    surgeries turns into a **silent no-op** — the stamper reports «nothing to do» over a note it
    could not read. A leading BOM does the same to the opening one (AUD-116, one layer down): here
    `text[:ini]` carries it through instead of dropping it on rebuild.

    Same delimiter rule as `frontmatter_span`, and that is the point: one locator, not two."""
    if (d := _fm_delims(text)) is None:
        return None
    off, apertura, cierre = d
    return off + apertura.end() + 1, off + cierre.start() - 1


def _fm_delims(text: str):
    """`(bom_len, opening, closing)` — the two delimiter-line matches over `text` WITHOUT its BOM
    (offsets into the stripped text), or `None`. THE frontmatter locator behind `fm_bounds` and
    `frontmatter_span` (#625, #697)."""
    cuerpo = text.lstrip(BOM)
    matches = list(_FM_DELIM_RE.finditer(cuerpo))
    if len(matches) < 2 or matches[0].start() != 0:
        return None
    return len(text) - len(cuerpo), matches[0], matches[1]


#: #397 · de dónde salió el BibTeX de una ficha. Vocabulario CERRADO, como `pdf_source` y
#: `fulltext_source` (#296): el campo dice si la cita que va a terminar impresa en un paper es una
#: exportación oficial o un bloque que escribió alguien, y un valor fuera de la lista cae por el
#: `else` de cualquier chequeo **en silencio**. `doi` es el tercer estado honesto del carril del
#: resolver: se bajó de `doi.org` y la agencia de registro no se pudo determinar (D-43).
#: #238/#391 · la nota en prosa con la que una entrada del `log` declara que otra la corrige. Vive
#: acá y no en `lib_quotes` desde #391: dejó de ser una exención del chequeo de citas —era una
#: convención en TEXTO LIBRE que decidía un chequeo, y por eso cada consumidor nuevo tenía que
#: aprenderla— y volvió a ser lo que parece, una línea que dice «esto quedó corregido por aquello».
#: Su usuario vivo es `make_notes --fix-key`, que la imprime lista para pegar (#355).
#: #399 · longitud EXACTA de un bibcode de ADS. `BIBCODE_LIKE_RE` es la heurística laxa que usan
#: los wikilinks (`^\d{4}[A-Za-z]`) y matchea también una clave sintética `AAAA+Autor`, que es
#: justo lo que no hay que mandarle a ADS.
ADS_BIBCODE_LEN = 19


#: #460 · el comando TeX que denota un CARÁCTER se pliega a ESE carácter, no a vacío. `\alpha` no
#: tiene par en el catálogo (`method_key` descarta la `α` por no ser alfanumérica ASCII, así que
#: borrar los dos lados es simétrico), pero `\textquotedblleft` **es** `“` y `\textasciitilde`
#: **es** `~`: borrarlo deja `Comment on Stellar` contra `Comment on “Stellar`, y abajo
#: `method_key` colapsa lo no-alfanumérico a `-`, así que sobra un separador y la comparación dice
#: «distinto». La simetría que este plegado busca sólo se cumple para el comando que representa
#: NADA. ⛔ Lista CERRADA, por el mismo argumento que `_TEX_ACENTO_RE`: con set abierto se adivina.
_TEX_SIMBOLOS = {
    "textquotedblleft": "\u201c", "textquotedblright": "\u201d",
    "textquoteleft": "\u2018", "textquoteright": "\u2019",
    "textasciitilde": "~", "textasciicircum": "^", "textbackslash": "\\",
    "textendash": "\u2013", "textemdash": "\u2014", "textbar": "|", "textless": "<",
    "textgreater": ">", "textdegree": "\u00b0", "textpm": "\u00b1", "texttimes": "\u00d7",
    "ldots": "\u2026", "dots": "\u2026", "textperiodcentered": "\u00b7",
}
# ⚠ `(?![a-zA-Z])` y no `\b`: TeX termina un comando en el primer NO-LETRA, así que
# `\textasciitilde581` es el comando seguido de `581` — y entre `e` y `5` no hay borde de palabra,
# por lo que `\b` no matcheaba justo el caso real (`Gl\raisebox{-0.5ex}\textasciitilde581`).
_TEX_SIMBOLO_RE = re.compile(
    r"\\(" + "|".join(sorted(_TEX_SIMBOLOS, key=len, reverse=True)) + r")(?![a-zA-Z])")
#: #460 · el comando con ARGUMENTO DE LAYOUT: se come el nombre **y su argumento**. `\raisebox`
#: borrado a secas dejaba su medida como texto (`Gl\raisebox{-0.5ex}~581` → `gl-0-5ex581`), que es
#: peor que el símbolo perdido: agrega caracteres que ninguna de las dos fuentes dice.
_TEX_LAYOUT_RE = re.compile(r"\\(?:raisebox|hspace|vspace|rule|kern|mbox|makebox|scalebox)\*?"
                            r"(?:\{[^{}]*\}|\[[^\[\]]*\])*")
#: #459 · y CUALQUIER otro comando, que es puro formato o un símbolo sin par en el catálogo.
_TEX_CMD_RE = re.compile(r"\\[a-zA-Z]+(?![a-zA-Z])")
#: #459 · el acento de BibTeX (`{\'e}`, `\"o`, `\~n`): la barra y el diacrítico se van y queda la
#: letra, que es lo que `method_key` normaliza igual del lado del catálogo. ⛔ La lista de
#: diacríticos es CERRADA y no «cualquier no-alfanumérico»: `\&` es un ESCAPE, no un acento, y con
#: el set abierto `H\&K` perdía el `&` junto con la barra. Los acentos que son COMANDO (`\c{c}`,
#: `\v{s}`) los resuelve `_TEX_CMD_RE`.
_TEX_ACENTO_RE = re.compile(r"""\\(['"~^`=.])\s*\{?([a-zA-Z])\}?""")
_TEX_ESC_RE = re.compile(r"\\([&%$#_{}])")


def fold_tex(s: str) -> str:
    """A BibTeX title folded to plain text, just enough to COMPARE it (#400).

    Not a TeX renderer: it drops the sub/superscript delimiters keeping the digit —the same choice
    `clean_catalog_markup` makes for ADS's `<SUB>`— and unescapes the characters BibTeX escapes.
    Without it, the same title written in two markups —HTML from the ADS catalog against TeX from
    the export— is a finding, so **every** title with a
    subscript or an `&` was a permanent finding.

    ⚠ Symmetry is the point: the two sides get folded, so neither markup wins. What it cannot
    resolve —an unknown macro— is left as is, and then the comparison says «distinto», which is the
    safe direction: a false positive is read once, a silence is never read."""
    # `isinstance` y no truthiness: lo que no es un string haría reventar el primer `sub`. La
    # cadena VACÍA no necesita cláusula propia —las regex la devuelven igual— y agregarla sería una
    # guarda que no decide nada (red 8).
    if not isinstance(s, str):
        return s
    out = _TEX_ACENTO_RE.sub(r"\2", s)
    # El orden es el que decide: primero el que se come su ARGUMENTO, después el que deja un
    # CARÁCTER, y recién al final el borrado genérico — al revés, el genérico se lleva el nombre y
    # deja el argumento suelto, que es el defecto de #460.
    out = _TEX_LAYOUT_RE.sub("", out)
    out = _TEX_SIMBOLO_RE.sub(lambda m: _TEX_SIMBOLOS[m.group(1)], out)
    out = _TEX_CMD_RE.sub("", out)
    out = re.sub(r"\$([_^])\{?([^${}]*)\}?\$", r"\2", out)      # $_2$ · $^{-1}$ → 2 · -1
    out = re.sub(r"[_^]\{([^{}]*)\}", r"\1", out)                # _{2} → 2
    out = _TEX_ESC_RE.sub(r"\1", out)                            # \& → &
    return out.replace("{", "").replace("}", "").replace("$", "").strip()


def catalog_compare_key(s: str) -> str:
    """The comparison key of a catalog title, with the markup of BOTH worlds folded first (#400).

    `method_key` alone compares `H<SUB>2</SUB>O` against `H$_2$O` and says they differ, because it
    only strips non-alphanumerics. This resolves ADS's HTML (#271) and BibTeX's TeX before that."""
    return method_key(fold_tex(clean_catalog_markup(s or "")))


def is_ads_bibcode(clave) -> bool:
    """¿`clave` tiene forma de bibcode de ADS? (#399)

    Un bibcode de ADS son **19 caracteres exactos**; una clave sintética `AAAA+Autor` —la que el
    framework le da a una fuente off-ADS— pasa la heurística laxa de `BIBCODE_LIKE_RE` pero no esto.
    Mandar una sintética al export de ADS devuelve 404 para el lote entero, y la corrida lo
    anunciaba como caída de red sobre papers que sí se habían evaluado bien.

    #583: el largo tampoco alcanza — `1999HyvarinenSurvey` tiene 19. El último carácter de un
    bibcode es la inicial del primer autor en mayúscula, o `.`."""
    clave = str(clave or "").strip()
    return (len(clave) == ADS_BIBCODE_LEN and bool(BIBCODE_LIKE_RE.match(clave))
            and (clave[-1].isupper() or clave[-1] == "."))


BIBTEX_SOURCES = ("ads", "crossref", "datacite", "doi", "arxiv", "venue", "institucional")

#: #484/#503 — los carriles que pega una PERSONA: exigen `bibtex_url` (la página de donde se copió)
#: y ningún carril de la cascada los re-baja, ni con `--force`. `institucional` (#503) es la
#: exportación que publica la INSTITUCIÓN de los autores —Pure, DSpace, la página del laboratorio—
#: cuando el venue no publica ninguna (actas sin sitio, revistas extintas). ⚠ Es MENOS autoridad
#: que las otras: la exporta quien escribió el paper, no quien lo publicó; declararla `venue`
#: publicaría una procedencia falsa. Como `venue`, no se post-procesa (#473): sus defectos se
#: nombran, no se corrigen.
BIBTEX_PEGADO_A_MANO = ("venue", "institucional")

#: #484 — `venue`: la exportación oficial que publica el SITIO del venue (JMLR, NeurIPS, PMLR),
#: referencia canónica de los papers SIN DOI ni arXiv id —la población que cae al hueco de #467—.
#: Es el único carril que pega una persona, así que exige `bibtex_url` (la página de donde se
#: copió): sin ella vuelve a ser «un bloque que escribió alguien» y el lint la bloquea.
#:
#: ⛔ #485 — `(nombre, regex sobre bibstem, dónde, desde_anio)`. La COBERTURA se declara y se compara
#: contra el `year` de la nota, **nunca contra el volumen**: un `bibstem` es texto libre de catálogo
#: y casi nunca lo trae, mientras que el año está siempre en el frontmatter. `desde_anio` es lo
#: MEDIDO índice por índice, no lo estimado (ver `docs/mediciones.md`): si mañana un venue
#: retro-publica, el campo miente hacia el lado seguro (manda a mirar de más, no de menos).
BIBTEX_VENUES = (
    ("JMLR", r"(?i)\bjmlr\b|journal of machine learning research", "jmlr.org/papers", 2005),
    ("NeurIPS", r"(?i)\bn(eur)?ips\b|neural information processing", "proceedings.neurips.cc", 1987),
    ("PMLR", r"(?i)\bpmlr\b|\baistats\b|\bicml\b|\bcolt\b|\buai\b", "proceedings.mlr.press", 2007),
)

#: #485 — los CUATRO estados del aviso, vocabulario cerrado. No son grados: son cuatro cosas
#: distintas que el motivo tenía colapsadas de a dos en cada extremo: afirmar de más (mandar a una
#: página que no lo tiene) y callar (un `bibstem` vacío salía idéntico a «ese venue no lo publica»).
BIBTEX_VENUE_ESTADOS = ("publica", "fuera_de_cobertura", "no_evaluado", "no_consta")


def bibtex_venue(bibstem, year=None) -> tuple:
    """`(state, reason)` on whether the venue named by `bibstem` publishes its own BibTeX (#485).

    ⛔ Returns a STATE, never a binary, and NEVER silence. This is D-43 one level down: on the text
    somebody is going to act on. The four (`BIBTEX_VENUE_ESTADOS`):

    * `publica` — in the table and the year falls inside its coverage → the URL, the actionable bit.
    * `fuera_de_cobertura` — in the table, year outside. Saying «publishes» here sends the reader to
      an empty page: they spend the trip and come back unsure whether they searched wrong.
    * `no_evaluado` — an input is missing (`bibstem`, or the `year` that decides coverage): it
      COULD NOT BE LOOKED AT, which is not a verdict. Without this state the silence reads as «does
      not publish».
    * `no_consta` — `bibstem` declared and no entry matches. ⛔ The table is the list of venues this
      framework KNOWS, **not** the list of those that publish: `Kybernetika`, `ICA'99` or
      `MIT Press` are not in it, and that says nothing about them. Staying silent here turns *I do
      not know it* into *it does not publish it* — harmless while the whole notice was optional, and
      a claim about the world as soon as the other three are written.

    The rule lives HERE and nowhere else: whoever composes the hole's reason (`fetch_bibtex`)
    decides nothing, or the next consumer repeats the collapse from the other side."""
    b = str(bibstem or "").strip()
    if not b or b.lower() == "null":
        return "no_evaluado", ("no se pudo mirar si el venue publica su BibTeX: la nota no declara "
                               "`bibstem` → declaralo (o `venue:` en el item de `sources:`) y "
                               "re-corré (#485)")
    for nombre, patron, donde, desde in BIBTEX_VENUES:
        if not re.search(patron, b):
            continue
        anio = re.search(r"\b(1[89]\d\d|20\d\d)\b", str(year or ""))
        if not anio:
            return "no_evaluado", (f"{nombre} publica su BibTeX desde {desde}, y no se pudo mirar "
                                   f"si este trabajo entra: la nota no declara `year` (#485)")
        if int(anio.group(1)) < desde:
            return "fuera_de_cobertura", (f"{nombre} publica el BibTeX oficial desde {desde} y este "
                                          f"trabajo es de {anio.group(1)}: fuera de la cobertura "
                                          f"conocida, no hay `.bib` que pegar (#485)")
        return "publica", (f"{nombre} publica el BibTeX oficial en {donde}: pegalo con "
                           f"`bibtex_source: venue` y `bibtex_url` (#484)")
    return "no_consta", (f"no consta si «{b[:40]}» publica su BibTeX: no está en la tabla de venues "
                         f"conocidos, que NO es la lista de los que publican (#485)")

#: #471 — `journal = {\\aap}`: la revista como macro de AASTeX. Es lo que ADS exporta por defecto
#: (`journalformat: 1`), y sin `aas_macros.sty` el campo compila VACÍO. Un bloque con macro no es
#: pegable, o sea que no está cerrado: `fetch_bibtex` lo cuenta como pendiente y el lint lo nombra.
BIBTEX_JOURNAL_MACRO_RE = re.compile(r"(?im)^\s*journal\s*=\s*[{\"]\s*(\\[A-Za-z]+)\s*[}\"]\s*,?\s*$")


#: #473 — los meses que BibTeX define como macro. `month = jul` se pega; `month = July` es una
#: macro que ningún `.bst` define, así que `bibtex` avisa `string name "july" is undefined` y el
#: mes SE PIERDE. ⚠ `month = {July}` es una cadena literal y está bien: la diferencia está en los
#: delimitadores, o sea que este chequeo mira el valor CRUDO y no puede usar `bibtex_fields`, que
#: los desenvuelve.
BIBTEX_MESES = ("jan", "feb", "mar", "apr", "may", "jun",
                "jul", "aug", "sep", "oct", "nov", "dec")

BIBTEX_MONTH_RE = re.compile(r"(?i)(?:^|[,{])\s*month\s*=\s*([A-Za-z]+)\s*(?=[,}]|$)")

#: #473 — las clases de bloque NO PEGABLE, y **qué hay que hacer con cada una**, que es lo único
#: que las distingue. Los tres valores no son grados de un mismo eje: son tres consecuencias.
#:
#: * `pendiente` — el bloque SIRVE (lleva autor, título, volumen; lo único roto es un campo) y
#:   pedirlo de nuevo lo arregla. Se guarda, cuenta como NO cerrado, y re-correr la cadena
#:   idempotente cierra la deuda que el lint nombra.
#: * `descartable` — el bloque NO imprime nada, así que guardarlo es peor que el hueco: la cascada
#:   sigue al carril siguiente y, si ninguno trae una referencia, se declara `sin_bibtex` con el
#:   motivo. Un hueco lo ve el lint; una cita vacía se cuela al PDF.
#: * `residuo` — es lo que la exportación oficial da y re-pedirlo es un **no-op**. Se guarda, se
#:   NOMBRA para quien pega el `.bib`, y **no** cuenta como pendiente.
#:
#: ⛔ Llamar `pendiente` a un residuo fabrica una deuda que ninguna corrida puede cerrar: la nota se
#: re-baja en cada pasada, vuelve idéntica, y su línea queda en pantalla para siempre — la forma de
#: ruido de #435 (propuestas permanentes) dentro del chequeo que #471 creó
#: para que el backlog se cerrara re-corriendo. Y llamar `descartable` a un `pendiente` borra un
#: bloque bueno por un campo roto, que es el barrido que #453 pagó cuatro devoluciones.
BIBTEX_NO_PEGABLE = {"macro_revista": "pendiente",
                     "sin_autor_ni_titulo": "descartable",
                     "mes_no_estandar": "residuo"}


def bibtex_journal_macro(entry: str) -> str:
    """The AASTeX macro (`\\aap`) in the `journal` field of a BibTeX entry, or `""` (#471).

    Detail of `bibtex_no_pegable`, which is the ONE function the two readers call (#473). The rule:
    the export is requested in the form in which it is PASTED, never post-processed — a macro →
    name table in the repo would be a field of the citation written here, which is what #397
    forbids. Only a field that is EXACTLY a macro counts: `{\\aap}` yes, `{Astronomy and
    Astrophysics}` no, and a journal whose name merely contains a backslash somewhere is not this
    defect."""
    m = BIBTEX_JOURNAL_MACRO_RE.search(entry or "")
    return m.group(1) if m else ""


def bibtex_mes_no_estandar(entry: str) -> str:
    """The non-standard month macro of a BibTeX entry, or `""` (#473).

    Crossref exports `month=July`, and the twelve macros a `.bst` defines are `jan`…`dec`: `bibtex`
    reports `Warning--string name "july" is undefined` and the month disappears from the printed
    reference. ⚠ Only an UNDELIMITED value is this defect — `month = {July}` is a literal string and
    prints fine — so the raw entry is what gets read, never `bibtex_fields` (which unwraps `{…}`
    and would turn a correct entry into a finding). A concatenation (`month = jan # "~1"`) does not
    match either: the value has to run to the comma that closes the field."""
    m = BIBTEX_MONTH_RE.search(entry or "")
    if not m:
        return ""
    return "" if m.group(1).casefold() in BIBTEX_MESES else m.group(1)


def bibtex_no_pegable(entry: str) -> list:
    """`[(class, detail)]` — why this `bibtex` block does NOT paste as is (#471/#473).

    ⛔ ONE function for the readers that decide whether a block is CLOSED —`fetch_bibtex`
    (`bibtex_closed`, plus the cascade that discards a shell) and the lint (its two categories)—
    because the rule is a single one: **the export is requested in the form in which it is PASTED,
    and a block that does not paste is not closed** (#471). #471 implemented it against ONE symptom
    —the journal macro of the ADS rail— and therefore treated the Crossref rail as closed, which
    arrives unpasteable in two other ways.

    The three classes, and what `bibtex` prints for each:

    * `macro_revista` — `journal = {\\aap}`: the field compiles EMPTY without `aas_macros.sty`.
    * `sin_autor_ni_titulo` — `@book{2010, ISBN={…}, publisher={Elsevier}, year={2010}}` is a shell
      with identifiers and no reference, so `bibtex` says `empty author and editor` · `empty title`
      · `to sort, need author, editor, or key` and **the citation prints EMPTY**. That is worse
      than the declared hole: the lint sees a hole, while an empty citation reaches the PDF. It is
      case 4 of the #397 cascade —a book— with a shell on top.
    * `mes_no_estandar` — the month is lost; a **residue**, because it is what Crossref gives.

    ⛔ The conjunction in `sin_autor_ni_titulo` is deliberately narrow: `author` **and** `editor`
    **and** `title` all missing, which are exactly the three the `.bst` needs to print anything. A
    block with a title and no author prints an incomplete reference, not an empty one, and deleting
    there would be the sweep that reverts good work (the return #453 paid for four times)."""
    entrada = str(entry or "").strip()
    if not entrada:
        return []
    out = []
    if (macro := bibtex_journal_macro(entrada)):
        out.append(("macro_revista", f"`journal = {{{macro}}}` es una macro de AASTeX: sin "
                                     f"`aas_macros.sty` el campo compila VACÍO"))
    campos = bibtex_fields(entrada)
    if not any(str(campos.get(c) or "").strip() for c in ("author", "editor", "title")):
        out.append(("sin_autor_ni_titulo", "el bloque no trae `author` ni `editor` ni `title`: "
                                           "`bibtex` no tiene con qué imprimir la referencia y la "
                                           "cita sale VACÍA"))
    if (mes := bibtex_mes_no_estandar(entrada)):
        out.append(("mes_no_estandar", f"`month = {mes}` es una macro que ningún `.bst` define "
                                       f"(los estándar son `jan`…`dec`): el mes se PIERDE al "
                                       f"compilar. Se pega agregando `@string{{{mes.casefold()} = "
                                       f'"{mes}"}}` al `.bib`, o cambiando el valor a mano — acá '
                                       f"no se redacta un campo de la cita (#397)"))
    return out


def bibtex_citekey(entry: str) -> str:
    """The citation key of a BibTeX entry (`@article{Hyv_rinen_1998,` → `Hyv_rinen_1998`), or `""`
    (#473).

    It exists because in a `.bib` the key IS the identifier and **two entries cannot share one**:
    `bibtex` reports `Repeated entry … I'm skipping whatever remains of this entry` and the second
    one **disappears in silence**. The contract already says a block is pasteable «changing
    only the key», so this does not block: it NAMES it, which is the difference between a silent
    loss and a decision by whoever pastes."""
    cabeza = str(entry or "").strip().split("{", 1)
    if len(cabeza) < 2 or not cabeza[0].lstrip().startswith("@"):
        return ""
    return cabeza[1].split(",", 1)[0].strip().rstrip(",").strip()


def bibtex_no_pegable_clase(entry: str, accion: str) -> list:
    """The classes of `bibtex_no_pegable` whose action is `accion` (#473).

    ⛔ The filter goes through the TABLE (`BIBTEX_NO_PEGABLE`), never through a list of classes
    enumerated by the caller: a fourth class is then covered on its own in every consumer, which is
    the lesson of #455 (fix without enumerating paths)."""
    return [(c, d) for c, d in bibtex_no_pegable(entry)
            if BIBTEX_NO_PEGABLE.get(c) == accion]


def _bibtex_chunks(body: str) -> list:
    """The `campo = valor` chunks of an entry, split on the commas at brace depth ZERO (#418).

    ⛔ Not line-anchored, which is what the first implementation was: ADS and DataCite export one
    field per line and **Crossref exports the whole entry on ONE line**, so the regex returned `{}`
    for every Crossref entry — and `check_paper_bibtex` reads an empty parse as agreement («what
    one of the two does not say is not a discrepancy»), so the drift check of #397 was blind on the
    whole Crossref population — the falso limpio of D-43 inside the check created to avoid
    producing one. The `}` that closes the entry ends the scan; quotes are honoured so a `,` inside
    `"…"` does not split."""
    out, buf, depth, quoted = [], [], 0, False
    for ch in body:
        if quoted:
            quoted = ch != '"'
        elif ch == '"' and depth == 0:     # #697: inside braces `"` is TeX (`{\"a}`), not a quote
            quoted = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            if depth == 0:
                break                     # el `}` que cierra la entrada
            depth -= 1
        elif ch == "," and depth == 0:
            out.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    out.append("".join(buf))
    return [c for c in (x.strip() for x in out) if c]


def bibtex_fields(entry: str) -> dict:
    """`{campo en minúsculas: valor}` de una entrada BibTeX — lo justo para cruzarla contra el
    frontmatter (#397), no un parser de BibTeX.

    Devuelve el valor **desenvuelto** de `{…}`, `"…"` o pelado (un año va sin llaves), **con su
    agrupamiento interno intacto**. ⛔ #460 — las llaves de protección (`author = {{Mayor}, Michel}`)
    las sacaba ACÁ, y eso le destruía el markup a `fold_tex`, que las necesita para saber dónde
    termina un comando: sin `}`, `\textquotedblleftStellar` es un comando de 25 letras y el borrado
    genérico se lleva `Stellar` con él. **Un plegador de
    markup se aplica sobre el markup INTACTO; el normalizado que borra delimitadores va después,
    nunca antes** — y hoy ese pelado es el último paso de `fold_tex`, que es el único que lo hace.

    Es la regla de método nº 2 en su forma más pura: los tests del fold le pasaban cadenas **con**
    llaves y el único productor real le pasaba cadenas **sin** llaves; el bug vivía exactamente en
    esa diferencia.

    No resuelve macros ni concatenación con `#`: lo que no entienda sale como está, y el chequeo que
    lo consume compara **normalizado** o no compara."""
    out: dict = {}
    cuerpo = entry.split("{", 1)[1] if "{" in entry else entry
    for chunk in _bibtex_chunks(cuerpo):
        if "=" not in chunk:
            continue                      # la citekey (`@article{Yang_2007,`) no es un campo
        campo, valor = chunk.split("=", 1)
        campo, valor = campo.strip().casefold(), valor.strip().rstrip(",").strip()
        if not campo or not campo[0].isalpha():
            continue
        if campo in out:
            continue                      # la primera gana: una entrada bien formada no repite
        if valor[:1] in ("{", '"') and valor[-1:] in ("}", '"'):
            valor = valor[1:-1]
        out[campo] = valor.strip()
    return out


def data_pointer_gaps(d) -> list:
    """What a `data_availability` entry lacks to be followed and checked (#424): `doi|url`, `que`,
    `localizador`. ONE definition for the lint, which reports it, and the harvester (#726)."""
    if not isinstance(d, dict):
        return ["doi|url", "que", "localizador"]
    return ([] if signature_text(d, "doi") or signature_text(d, "url") else ["doi|url"]) + [
        k for k in ("que", "localizador") if not signature_text(d, k)]


def stamp_fm_fields(path, fields: dict) -> bool | None:
    """Stamp frontmatter keys from Python values, dumped in block style, in ONE write (#625).

    `write_fm_blocks` does the surgery (in place, AUD-419; same state → no rewrite; re-parse guard
    #244). There is no re-serialising fallback any more: it dropped comments, and fed a whole note
    as `body` it duplicated the frontmatter."""
    return write_fm_blocks(path, {k: yaml.safe_dump({k: v}, sort_keys=False, allow_unicode=True,
                                                    default_flow_style=False).rstrip("\n")
                                  for k, v in fields.items()})


def frontmatter_span(text: str) -> tuple[str, str] | None:
    """Ubica el frontmatter por DELIMITADOR DE LÍNEA, no por búsqueda textual de la subcadena
    `---` (H-11). Un `text.split("---")`/`text.split("---", 2)` corta también dentro de un
    escalar entrecomillado que lleva un `---` adentro (p. ej. `title: "Un titulo con ---
    adentro"`, YAML perfectamente válido): el split textual parte el valor a la mitad y el
    frontmatter que resulta ya no es el YAML real de la nota. Acá una línea sólo cuenta como
    delimitador si, ELLA SOLA (salvo espacio en blanco final), es `---`; un `---` en medio de una
    línea con más contenido no cuenta.

    Devuelve `(bloque_yaml, resto_del_texto)` recortados entre la primera línea delimitadora
    (debe estar en la posición 0 del texto) y la segunda, o `None` si no hay esa apertura en la
    posición 0 o no hay una segunda línea delimitadora (frontmatter sin cerrar) — en ambos casos
    el llamador decide qué reportar (nota sin frontmatter vs. frontmatter roto)."""
    if (d := _fm_delims(text)) is None:
        return None
    off, apertura, cierre = d
    return text[off + apertura.end():off + cierre.start()], text[off + cierre.end():]


def split_fm(text: str) -> dict:
    """Frontmatter YAML de una nota (dict vacío si no hay o no parsea — el lint reporta aparte las
    notas cuyo YAML está roto). Compartido: lo usan el lint y el dry-run de re-clasificación."""
    # @inv INV-36
    span = frontmatter_span(text)
    if span is None:
        return {}
    return parse_fm_block(span[0])[0] or {}


def parse_fm_block(head: str) -> tuple:
    """`(dict, None)` for a frontmatter YAML block that parses to a map (an empty block is `{}`),
    or `(None, motivo)` — the one strict parse of the frontmatter (#677).

    ⛔ A YAML **valid but not a map** —`---\\n- a\\n- b\\n---`, a loose sentence, `42`— is refused
    like a broken one: `safe_load(...) or {}` let a list through to the caller's `.get`, which died
    with `AttributeError` instead of refusing (six readers did it). `isinstance`, not `or {}`: a
    truthy scalar does not fall into the `or`. `Exception`, not `YAMLError`: an impossible date
    (`2020-13-01`) raises `ValueError` from the constructor. Takes the BLOCK, not the note, because
    the surgeries keep `fm_bounds`'s offsets to rebuild the text; the motive is the one
    `lint.fm_error` publishes."""
    # @inv INV-36
    try:
        fm = yaml.safe_load(head)
    except Exception as e:
        first = (str(e).splitlines() or [e.__class__.__name__])[0]
        return None, f"YAML inválido: {first[:80]}"
    if fm is None:
        return {}, None
    if not isinstance(fm, dict):
        return None, (f"el frontmatter parsea pero NO es un mapa (es {type(fm).__name__}): sin "
                      f"pares `clave: valor` la nota evade todos los chequeos de su tipo")
    return fm, None


def as_map(v) -> dict:
    """`v` si es un dict; `{}` si no. El idioma `X.get(k) or {}` asume que `X` tiene la forma
    esperada, pero `X` sale seguido de YAML/JSON editado a mano o de disco ajeno: si el valor es un
    escalar o una lista, ese `or {}` NO salva nada (un escalar truthy no cae en el `or`) y el
    `.get`/`[...]` siguiente revienta con `AttributeError`/`TypeError`. La auditoría encontró el
    mismo guard faltante repetido en 59 líneas de los scripts — centralizarlo acá evita un chequeo
    por sitio (y el que se olvida)."""
    return v if isinstance(v, dict) else {}


def stdout_tolerante() -> None:
    """Hace que **todo** lo que salga por stdout/stderr degrade en vez de matar el proceso en una
    consola no-UTF8 (`ascii`, `cp1252`).

    `print_seguro` cubre los `print` propios, pero **no lo que escribe argparse**: el texto de
    `--help` (con sus `⚠`, `→` y acentos) va directo a `sys.stdout`, así que un `--help` seguía
    saliendo con **exit 1** en los 11 CLIs del repo. Es el mismo modo de falla —un exit code que
    miente— por la única puerta que el helper no podía tapar.

    Se llama desde cada `main()`, no al importar: reconfigurar el stdout del proceso es correcto
    para un CLI, pero sería un efecto colateral inaceptable en una librería que los tests importan
    (rompería la captura de `capsys`)."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")     # 3.7+; no-op si ya es UTF-8
        except (AttributeError, ValueError, OSError):
            pass                                     # stream reemplazado por un test o no reconfigurable


VERIF_HEAD_RE = re.compile(r"^##\s+Verificaci[oó]n de citas\b(.*)$", re.M)
_VERIF_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
# #617 — `ronda parcial` is the same declarant for a round that judged PART of the pairs: it keeps
# the note's verification date and carries the rest, so for the comparison it is a carry too.
_REANCHOR_RE = re.compile(r"·\s*(re-anclado|ronda parcial)\s+(\d{4}-\d{2}-\d{2})")


def verification_date(text: str) -> tuple[bool, str | None]:
    """(does the note carry a `## Verificación de citas` block?, date of the most recent one).

    The date lives in the heading by the skill's convention (`## Verificación de citas
    (AAAA-MM-DD)`): it is the only thing that says whether what was verified is still current or
    fell behind a later edit. A note can accumulate **several** blocks — successive passes over
    different sections — so currency is the **maximum** date,
    not the first one: keeping the first leaves the note stale forever no matter how often it is
    re-verified.

    ⛔ AUD-136 — this rule had two implementations that disagreed: the lint took the maximum and
    `make_notes.estado_line` took the FIRST, so the header a note publishes and the verdict the
    lint computes about that same note could name different dates. One rule, one function.
    @inv INV-31"""
    heads = VERIF_HEAD_RE.findall(text)
    if not heads:
        return False, None
    vigente = _current_verif_head(heads)
    return True, vigente[0] if vigente else None


def _current_verif_head(heads: list) -> tuple | None:
    """`(date, heading)` of the verification block in force —the latest date—, or `None`: ONE
    selection for `verification_date` and `reanchor_suffix` (#499, #697)."""
    fechados = [(m.group(0), h) for h in heads if (m := _VERIF_DATE_RE.search(h))]
    return max(fechados, key=lambda p: p[0]) if fechados else None


def reanchor_date(text: str) -> str | None:
    """Date the most recent verification block was RE-ANCHORED on, or `None` (#499).

    The suffix `## Verificación de citas (2026-09-20 · re-anclado 2026-09-22)` is the declarant the
    framework asks for and did not have. `--reanclar` (#480) carries every row with its anchor
    recalculated and **keeps** the verification date on purpose (#395: re-anchoring is not
    re-verifying), so `lint.check_stale_verif` —which decides by DATE, comparing the note's prose
    against the committed version at the block's date— kept firing forever on exactly the case #480
    exists to support: the correction DERIVED from the verification itself (#282/#257) — the
    sibling was already in sync and what was missing was the signature.

    Re-dating the block would have swapped a false backlog for a false date in the artefact that
    travels (D-12/INV-82), so the two dates are kept apart: `verification_date` still reads the
    FIRST date of each heading (its verdict does not change) and this one reads the suffix of the
    heading `verification_date` picked. A fan-out round erases it: a new verification supersedes the
    carry.  @inv INV-82"""
    suf = reanchor_suffix(text)
    return suf.rsplit(" ", 1)[1] if suf else None


def reanchor_suffix(text: str) -> str | None:
    """The declarant itself —`re-anclado AAAA-MM-DD` or `ronda parcial AAAA-MM-DD` (#617)— of the
    heading `verification_date` picked, or `None`. The writers that re-stamp without verifying
    carry it as is: re-labelling a partial round as a re-anchor would misstate what happened.
    @inv INV-82"""
    vigente = _current_verif_head(VERIF_HEAD_RE.findall(text))
    m = _REANCHOR_RE.search(vigente[1]) if vigente else None
    return f"{m.group(1)} {m.group(2)}" if m else None


def ratchet_raises(rel_path: str, fields, root: Path | None = None) -> list | None:
    """Which ceilings of `rel_path` went UP since HEAD without a declared escape hatch.

    Returns a list of `(field, before, now)`, `[]` when nothing rose (or every rise is justified),
    and **`None` when the check could not run** — no git, file not in HEAD, unreadable YAML. `None`
    is *not evaluated*, never *did not rise*: saying so is the difference between «I looked and it
    is fine» and «I did not look» (D-43).

    ⛔ AUD-139 — this guard existed only for `docs/trazabilidad-ratchet.yaml`, hardcoded inside
    `trace_invariants`. The repo has four ratchets and all four carry the same written promise
    («the ceiling only goes down»); on three of them that promise was held up by human review
    alone, so nothing stopped raising the ceiling in the very commit that broke the coverage — the
    exact hole #96 closed for the fourth one.

    The escape hatch is a `# ratchet-sube: <field> <before>→<now> — <reason>` comment in the YAML,
    with a **mandatory reason** (same criterion as `triage.py --reason`: a gate is never loosened
    in silence) and **bound to the concrete transition**. The second half matters as much as the
    first: a generic hatch would sit in the file forever and disable the check from then on, with
    the next rise riding for free on the previous one's reason. Requiring an explicit `2→3` makes
    the justification **expire by itself**.

    ⛔ AUD-408 — against `HEAD`, a rise already committed is invisible, and CI only sees what was
    committed. So the reference is `$ALMAGESTO_RATCHET_BASE` when set (CI declares the branch base:
    the pre-push SHA or `origin/<base>` of the PR) and `HEAD` otherwise (local, before committing).
    An unresolvable base returns `None`, like every other «could not look».  @inv INV-140"""
    import subprocess
    base = root or ROOT
    path = base / rel_path
    ref = os.environ.get("ALMAGESTO_RATCHET_BASE") or "HEAD"
    try:
        r = subprocess.run(["git", "show", f"{ref}:{rel_path}"],
                           cwd=base, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    try:
        antes_doc = yaml.safe_load(r.stdout) or {}
        ahora_doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        texto = path.read_text(encoding="utf-8")
    except (yaml.YAMLError, OSError, UnicodeDecodeError):
        return None
    if not isinstance(antes_doc, dict) or not isinstance(ahora_doc, dict):
        return None
    subidas = []
    for campo in fields:
        antes, ahora = _ratchet_value(antes_doc, campo), _ratchet_value(ahora_doc, campo)
        if antes is None or ahora is None or ahora <= antes:
            continue
        patron = re.compile(
            rf"#\s*ratchet-sube:.*\b{re.escape(campo)}\b\s*{antes}\s*(?:→|->)\s*{ahora}\s*[—:-]\s*\S")
        if not patron.search(texto):
            subidas.append((campo, antes, ahora))
    return subidas


def _ratchet_value(doc: dict, campo: str) -> int | None:
    """The ceiling named `campo`, at top level or under `techos:`; None when absent or not a number."""
    v = doc.get(campo)
    if v is None and isinstance(doc.get("techos"), dict):
        v = doc["techos"].get(campo)
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def gate2_threshold(meta) -> tuple[int | None, str | None]:
    """The theme's `fundacional_min_citas` as `(threshold, why it is unusable)`.

    ⛔ AUD-142 — three call sites implemented this rule with three different contracts:
    `classify_theme` and `puertas_abiertas` took `isinstance(umbral, int)` while `puerta2_cruces`
    took `(int, float)`. So a `fundacional_min_citas: 30000.0` — or the far likelier
    `"30000"`, a quoted number in hand-edited YAML — closed gate 2 for the classifier and left it
    open for the drift detector, and the classifier's motive then said *«el tema no declara
    `fundacional_min_citas`»*, which is **false**: it declares it. A wrong reason is worse than no
    reason (the audit's rule of method #4), and here it sends the operator to add a key that is
    already there.

    Absent is legitimate and returns `(None, None)`: D-26 deliberately gives the threshold no
    default —30k citations is normal in ML and enormous in astro— so the gate stays shut and the
    `why_excluded` says so. Anything present but unusable returns the reason, which the caller
    publishes instead of inventing one. A `bool` is rejected on purpose: in Python it *is* an
    `int`, so `fundacional_min_citas: yes` would silently become a threshold of 1.  @inv INV-141"""
    v = as_map(meta).get("fundacional_min_citas") if isinstance(meta, dict) else None
    if v is None:
        return None, None
    if isinstance(v, bool):
        return None, ("`fundacional_min_citas: {}` es un booleano, no un número de citas — en YAML "
                      "`yes`/`no`/`true` parsean como bool y en Python un bool ES un int, así que "
                      "sin este chequeo el umbral valdría 1".format(v))
    if isinstance(v, int):
        return v, None
    if isinstance(v, float):
        if v.is_integer():
            return int(v), None
        return None, f"`fundacional_min_citas: {v}` tiene decimales — un conteo de citas es entero"
    return None, (f"`fundacional_min_citas: {v!r}` no es un número (es {type(v).__name__}) — si lo "
                  f"escribiste entre comillas en `themes.yaml`, sacáselas")


_YAML_KEY_RE = re.compile(r"^(\s*)([A-Za-z_][\w.-]*):")


def gate2_open(citas, umbral) -> bool:
    """Gate 2 of D-26 («fundacional en su campo»): `citas >= umbral`, and ONLY when both are known.

    `None` on either side is «no sé», not «pocas»: arXiv does not publish the count, and a theme
    without `fundacional_min_citas` has the gate switched off (D-26 refuses a hidden default).
    Treating either as 0 would be the invented zero INV-87 forbids."""
    return umbral is not None and citas is not None and citas >= umbral


def theme_core(facet_ok: bool, core_global: bool, citas, umbral) -> bool:
    """The core rule of a METHOD theme (D-26 / INV-88): `facet propia ∧ (puerta 2 ∨ lente global)`.

    ⛔ ONE implementation (#447). `query_ads.classify_theme` had it, and the two OFFLINE readers of
    a theme's cut —`lens_diff_offline` (what the lint prints as *Lente desincronizada*) and
    `query_ads.reclass_diff` (the `--dry-run` screen of `maintain` sub-mode D)— applied the GLOBAL
    lens instead: the dry-run proposed dropping papers that are core by their own facet or by
    gate 2, and the lint category was a permanent false positive on every method theme. The facet match and the global
    verdict are computed by the caller (each has its own text pipeline); the COMBINATION lives
    here, so it cannot drift again."""
    return bool(facet_ok) and (bool(core_global) or gate2_open(citas, umbral))


def reattach_yaml_comments(original: str, nuevo: str) -> tuple[str, list[str]]:
    """Put back into `nuevo` the YAML comments that `original` carried. `(head, huérfanos)`.

    ⛔ AUD-169 / INV-139 — `sync_mirror` re-serializes the whole frontmatter
    with `yaml.safe_dump`, which **silently drops every comment**. The framework explicitly tells
    people to hand-edit these files («el `P_rot` lo puso el usuario a mano», «sacá la entrada de
    `decisiones`»), so those comments are curation: a stamper that erases them destroys work nobody
    can reconstruct, and does it while reporting success.

    Two shapes are restored, which are the two people write: the **standalone block** above a key
    (re-anchored to that key, so it survives a reordering) and the **trailing comment** on a key's
    own line. Anything whose anchor key no longer exists comes back in `huérfanos` for the caller to
    report — never dropped in silence, which is the whole point.

    Deliberately naive about nesting: it anchors by `(indent, key)` on the first match. A frontmatter
    with the same key at the same indentation twice (two planets with a commented `K_ms`) puts the
    comment on the first one. Better a comment slightly out of place than a comment deleted."""
    bloque: list[str] = []
    pendientes: list[tuple[str, str, list[str]]] = []     # (indent, key, comment lines)
    trailing: dict[tuple[str, str], str] = {}
    for ln in original.split("\n"):
        desnudo = ln.strip()
        if desnudo.startswith("#"):
            bloque.append(ln)
            continue
        m = _YAML_KEY_RE.match(ln)
        if m:
            if bloque:
                pendientes.append((m.group(1), m.group(2), bloque))
                bloque = []
            resto = ln[m.end():]
            if (i := _trailing_comment_at(resto)) is not None:
                trailing[(m.group(1), m.group(2))] = resto[i:]
        elif desnudo:
            bloque = []                                   # el bloque colgaba de algo que no es clave
    huerfanos = list(bloque)                              # comentarios al final, sin clave abajo
    lineas = nuevo.split("\n")
    for indent, clave, comentario in pendientes:
        idx = next((i for i, ln in enumerate(lineas)
                    if (m := _YAML_KEY_RE.match(ln)) and (m.group(1), m.group(2)) == (indent, clave)),
                   None)
        if idx is None:
            huerfanos.extend(comentario)
            continue
        lineas[idx:idx] = comentario
    for (indent, clave), comentario in trailing.items():
        for i, ln in enumerate(lineas):
            m = _YAML_KEY_RE.match(ln)
            if m and (m.group(1), m.group(2)) == (indent, clave) and \
                    _trailing_comment_at(ln[m.end():]) is None:
                lineas[i] = ln.rstrip() + comentario
                break
        else:
            huerfanos.append(f"{clave}:{comentario}")
    return "\n".join(lineas), huerfanos


def _trailing_comment_at(resto: str) -> int | None:
    """Offset of the ` #` that opens a trailing comment in `resto`, or None. Quote-aware: a `#`
    inside a quoted scalar (`title: "a # b"`) is content, not a comment."""
    comilla = ""
    for i, c in enumerate(resto):
        if comilla:
            if c == comilla:
                comilla = ""
        elif c in "\"'":
            comilla = c
        elif c == "#" and (i == 0 or resto[i - 1] in " \t"):
            j = i
            while j > 0 and resto[j - 1] in " \t":   # el espaciado antes del `#` es parte del
                j -= 1                                # comentario: sin él queda pegado al valor
            return j
    return None


def print_seguro(texto: str, file=None) -> None:
    """`print` tolerante a consolas no-UTF8. Compartido (nace en `lint.py` como `_print_seguro`,
    6ª pasada de auditoría; se midió después que otros 10 scripts mueren por el mismo motivo —
    quedan acá para que los usen).

    Los mensajes de esta bóveda llevan `⛔`/`⚠`/`→` y están en español: en una consola
    `ascii`/`cp1252` (CI mal configurado, alguna terminal Windows) el encode del stream por
    defecto tira `UnicodeEncodeError` y el proceso muere con exit 1 — indistinguible de "hay
    hallazgos" en un script que usa el exit code como compuerta — aunque el artefacto en disco
    (que se escribe aparte, siempre en UTF-8) haya quedado perfecto. El exit code es la salida
    real de una compuerta de CI; el texto lindo en pantalla es el lujo. Si el stream no puede con
    los caracteres, se degrada el texto en vez de dejar morir la corrida."""
    stream = file if file is not None else sys.stdout
    try:
        print(texto, file=stream)
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "ascii"
        print(texto.encode(enc, errors="replace").decode(enc), file=stream)


#: #422 · prefijos de TIPO que SIMBAD antepone a un identificador. No son parte del nombre: los
#: papers escriben `AU Mic`, `eps Eri`, `Proxima Cen`, y SIMBAD `V* AU Mic`, `V* eps Eri`,
#: `NAME Proxima Cen`; con el prefijo, la query de ADS no matchea nada.
SIMBAD_TYPE_PREFIXES = ("NAME-IAU", "NAME", "V*", "*", "**", "Cl*", "Ass*", "Cl", "EM*")


def norm_simbad_id(x) -> str:
    """A SIMBAD identifier or a declared alias, comparable (#422).

    ⛔ Strips the TYPE PREFIX first, then everything that is not alphanumeric. There were two
    implementations of this and both failed, in different ways: `lint._norm_alias` dropped the `*`
    but not the `V`, so `V* HO Lib` became `vholib`; `fetch_ground_truth._norm_id` dropped neither.
    Each fed one side of the SAME check (#82), so the same identifier came out at once as MISSING
    (backlog: «SIMBAD knows it and `stars.yaml` does not declare it») and as FOREIGN (WARN: «SIMBAD
    does not list it — it may pull another object's papers»), with no declaration able to silence
    both — and AU Mic and eps Eri, the examples this framework documents itself with, carry one.

    And the action the backlog proposed made things worse: `aliases:` feeds `build_query`, so
    adding `V* AU Mic` writes a clause that matches nothing in ADS."""
    t = str(x or "").strip()
    for pref in SIMBAD_TYPE_PREFIXES:
        if t.upper().startswith(pref.upper() + " ") or (
                t.upper().startswith(pref.upper()) and len(t) > len(pref)
                and not t[len(pref)].isalnum()):
            t = t[len(pref):].strip()
            break
    return re.sub(r"[^a-z0-9]", "", t.lower())


def crossref_years(msg: dict) -> list:
    """Every year Crossref publishes for the record, PRINT first (#414).

    ⛔ `issued` is not the citation year: Crossref sets it to the EARLIER of print and online, so
    for any online-first article it hands back the online year while the citation —and the
    journal's own volume— carry the print one, and the rail called the correct declaration false.

    All of them are returned, not just the preferred one, because a declaration matching ANY of
    them is right: which of the two a citation uses is the editor's convention, not something this
    repo gets to decide for the consumer (regla #0)."""
    out = []
    for clave in ("published-print", "published-online", "issued", "published"):
        partes = as_list(as_map(msg.get(clave)).get("date-parts"))
        if partes and as_list(partes[0]) and (y := _crossref_year(as_list(partes[0])[0])):
            if y not in out:
                out.append(y)
    return out


def _crossref_year(v) -> int | None:
    """`1997` from `1997`, `"1997"`, `"1997-06"`; `None` from anything that is not a year."""
    m = re.match(r"\s*(\d{4})", str(v or ""))
    return int(m.group(1)) if m and 1500 <= int(m.group(1)) <= 2200 else None


def append_entry(previas, entrada) -> list:
    # @inv INV-53
    """`previas` (as a list) plus `entrada`: the append to an accumulative list of the registro or
    the note, keeping EVERY earlier entry (#604). Filtering `isinstance(x, dict)` on the way pruned
    a hand-written entry in silence; what is odd stays visible where it was. A loose scalar
    (`vistas: "texto"`) is an entry too (#662)."""
    return as_entries(previas) + [entrada]


def as_entries(v) -> list:
    """The entries a writer must keep of a field the schema declares a list: the list itself, `[]`
    for `None`, and `[v]` for anything else (#662). `as_list` gives `[]` for a loose scalar, which
    is right for computing and wrong for writing back: the hand-written value vanished. The lint
    still blocks the form (`load_vistas`); the writer just does not destroy its evidence."""
    return v if isinstance(v, list) else [] if v is None else [v]


#: what separates the first author from the rest. The Spanish «y» only lowercase: `Y.`/`Y` is an
#: INITIAL (`Y. Bengio`, `A. Y. Ng`), and cutting there emptied the surname (#684, AUD-707)
AUTHOR_SEP = r"&|;|\band\b|\bet al\b|(?-i:\by\b)"


def author_surname(author) -> str:
    """The first author's SURNAME as written (#392, #612): `Hyvärinen, A.` → `Hyvärinen`, `Al
    Moulla, Khaled` → `Al Moulla`, `Gautam V. Pendse` → `Pendse`, `Rasmussen & Williams` →
    `Rasmussen`. ONE extraction for the lint's `autor_ajeno`, `contrast.autor` and `check_sources`:
    the lint split on the comma only and took «Nombre Apellido» whole, a false WARN (AUD-608).
    Spelling kept —it is pasted into prose—; comparing normalises on its own side. `""` if none."""
    chunk = re.split(AUTHOR_SEP, str(author or ""), maxsplit=1, flags=re.I)[0].strip()
    if "," in chunk:
        return chunk.split(",")[0].strip()
    tokens = [t for t in chunk.split() if not t.endswith(".")] or chunk.split()
    return tokens[-1] if tokens else ""


#: letters NFKD does not decompose, which an ASCII catalogue spells plain («Adalı» / «Adali»).
#: Lowercase only: `fold_key` casefolds BEFORE translating, so no case can go missing (#684: `Đ`).
#: Eth and thorn stay out: in `pdftotext` output `ð`/`Þ`/`þ` are glyph-substituted `(` `)` `+`
#: (measured, 60 of 970 `.txt` of one instance) and folding them to letters glues the next word
_SIN_DESCOMPONER = str.maketrans({"ı": "i", "ø": "o", "ł": "l", "đ": "d", "æ": "ae", "ß": "ss"})


def fold_key(s) -> str:
    """Comparison form of a name or a title: accents and folded letters plain, casefolded,
    non-alphanumerics collapsed to one space (#675). ONE normaliser for `check_sources`, the lint
    and `proposals`, which carried three that disagreed on the same surname.

    Standalone modifier symbols go too: `pdftotext` renders «Hyvärinen» as `Hyv¨arinen` (a bare
    diaeresis before the vowel), measured on 6 of 7 first pages of one author. Letters NFKD does
    not decompose (`ı ø ł đ ß`, either case) are folded the way an ASCII catalogue spells them, and a digit glued
    to a word is split off (`Herrero1`: the affiliation superscript)."""
    t = "".join(ch for ch in str(s or "") if unicodedata.category(ch) != "Sk")   # `¨` suelto
    t = unicodedata.normalize("NFKD", t.casefold().translate(_SIN_DESCOMPONER))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = t.encode("ascii", "ignore").decode()
    t = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", t)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t.casefold()).split())


def as_list(v) -> list:
    """`v` si es una lista; `[]` si no. Hermano de `as_map` para el otro lado del mismo defecto: un
    campo que el schema declara lista (`planets`, `thesis_links`, `posiciones`) pero que llega
    escalar o `None` desde un YAML editado a mano — iterarlo a pelo itera caracteres de un string o
    revienta con `TypeError` en vez de comportarse como la lista vacía que es el caso degenerado
    correcto."""
    return v if isinstance(v, list) else []


# Áreas de vault/wiki/concepts/ RESERVADAS (siempre válidas): `methods` es universal;
# `hypotheses` es estructural (schema name/status + roll-up ESTAMPADO). Desde D-10/D-11
# ningún roll-up es Dataview: `make_notes` los materializa, porque un bloque ```dataview```
# le muestra a un agente que abre el `.md` el código de la query, no sus resultados (#180).
# Ver CLAUDE.md.
RESERVED_CONCEPT_AREAS = ("methods", "hypotheses")


def load_downstream() -> list:
    """Nombres propios de los **consumidores** de la bóveda, declarados en `downstream: []` de
    `objective.yaml`. Insumo del detector de fuga (D-50), NO de la clasificación.

    Existe porque la mitad más frecuente de la fuga de la frontera dura no es un `w_j` suelto: es
    la **auto-referencia** — la nota explicando para qué le sirve el dato a quien la consume ("los
    scripts de ICA lo usan para…"). Los marcadores genéricos (`nuestro pipeline`, `downstream`) se
    detectan sin declarar nada; el nombre propio del repo consumidor no se puede adivinar, y
    hardcodear uno metería el nombre del consumidor en el framework, que es exactamente lo que la
    regla #0 prohíbe.

    **Vacío o ausente = esa mitad está APAGADA, sin WARN de ausencia** (a diferencia de
    `concept_areas`): declarar a quién le sirve la bóveda es opcional por diseño — el flujo es
    unidireccional y una bóveda sin consumidor nombrado es el caso normal, no una config a medias.
    Un escalar (`downstream: ICA`) se toma como un solo elemento: perder la curación por no poner
    corchetes es el defecto que R1/R13/R16 ya midieron."""
    # @inv INV-04
    raw = load_objective().get("downstream")
    if isinstance(raw, list):
        return [str(x) for x in raw if str(x).strip()]
    return [str(raw)] if raw and str(raw).strip() else []


def load_concept_areas() -> list:
    """Lista de REFERENCIA de áreas de vault/wiki/concepts/ (para el typo-check; NO restringe — las
    áreas son abiertas). Salen de `concept_areas` en objective.yaml, más las reservadas
    (methods, hypotheses). Devuelve los nombres en orden, deduplicados.

    **`[]` = typo-check APAGADO**: el objetivo no declara la lista. Antes había un modo tolerante
    (inferir las áreas de las carpetas existentes) para instancias pre-feature; se sacó junto con las
    demás capas de compatibilidad — inferir la lista de lo que hay en disco convierte cualquier typo
    ya cometido en "área declarada", que es lo contrario de lo que el chequeo hace. El lint reporta
    la lista ausente para que se declare."""
    # @inv INV-47
    declared = load_objective().get("concept_areas") or []
    # `isinstance(list)`: un `concept_areas: indicators` (escalar, el caso natural de una bóveda de
    # un área) se desempaquetaba CARÁCTER POR CARÁCTER y el typo-check se invertía — marcaba como
    # no declarada justo el área recién declarada. Un escalar = lista no declarada: chequeo apagado.
    if not isinstance(declared, list) or not declared:
        return []
    return list(dict.fromkeys([*[str(a) for a in declared], *RESERVED_CONCEPT_AREAS]))


# ── orden de listas de papers (política única, #79) ──────────────────────────
# La cadena decide RELEVANCIA sin mirar citas (`classify()` es regex sobre el contenido), pero
# ORDENA por citas en varios lados, y la cuenta cruda de citas está sesgada por la EDAD del paper:
# los viejos tuvieron más tiempo de acumularlas (*ageing bias*). Donde el orden decide qué se ve —o
# qué sobrevive a un corte— eso empuja lo reciente al fondo, justo lo que los rescates existen para
# recuperar. La política vive acá, en un solo lugar, porque hay varias listas que ordenar en
# archivos distintos y si se cambia una las otras quedan viejas sin que nadie lo note.

def citation_rate(rec: dict, now_year: int | None = None) -> float:
    """Citas por año desde la publicación — el orden que no castiga a lo reciente.

    La tasa cruda tiene el sesgo simétrico (un paper de dos meses con 1 cita tendría una tasa
    enorme), así que la edad se cuenta en años **cumplidos incluyendo el de publicación** y nunca
    baja de 1: lo publicado este año se compara a 1 año, no a una fracción. Es simple y auditable;
    el estándar bibliométrico normaliza por percentil dentro de la cohorte del año, que necesita
    la distribución completa y no la tenemos acá.

    Un `year` ausente, no numérico o futuro (in-press) vale edad 1: no lo premiamos con una tasa
    inventada ni lo castigamos mandándolo al fondo.

    ⚠ `citation_count` se coerce igual que `year`. Un `ads.json` con tipos torcidos es un estado
    alcanzable —`make_notes.excluded_table` tiene un test que lo siembra a propósito y promete
    **nunca lanzar**—, así que la política compartida no puede ser el eslabón que revienta: si acá
    saltara un `TypeError`, la cadena moriría DESPUÉS de gastar la red, y encima en la función que
    varios llamadores usan justamente para no duplicar el criterio."""
    try:
        cites = float(rec.get("citation_count") or 0)
    except (TypeError, ValueError):
        cites = 0.0
    try:
        year = int(rec.get("year") or 0)
    except (TypeError, ValueError):
        year = 0
    now = now_year if now_year is not None else _dt.date.today().year
    edad = max(1, now - year + 1) if 0 < year <= now else 1
    return cites / edad


def sort_by_citation_rate(recs, now_year: int | None = None) -> list:
    """Lista ordenada por citas/año descendente, DETERMINISTA: ante empate de tasa desempata la
    cuenta cruda y después el bibcode, para que dos corridas sobre el mismo `ads.json` impriman lo
    mismo (los listados se comparan a ojo entre corridas)."""
    def _cuenta(r) -> float:
        try:                                  # mismo motivo que en `citation_rate`: el desempate
            return float(r.get("citation_count") or 0)   # no puede ser el que revienta la cadena
        except (TypeError, ValueError):
            return 0.0

    return sorted(recs, key=lambda r: (-citation_rate(r, now_year), -_cuenta(r),
                                       str(r.get("bibcode") or "")))


# ── registro de ingesta por sujeto (#51/#64) ─────────────────────────────────

# ── escritura atómica: el ÚNICO writer del repo (D-53 / INV-90) ──────────────────────────────────

def write_text_atomic(path: Path, text: str) -> None:
    """Publica `text` en `path` sin dejarlo nunca a medio escribir.  @inv INV-90

    Se escribe primero a un temporal en el **mismo directorio** (mismo filesystem, condición para
    que el rename sea atómico en POSIX) y se publica con `os.replace`, que sustituye el archivo de
    una sola vez: o está el viejo entero, o el nuevo entero, nunca la mitad.

    ⚠ Por qué NO alcanza "respaldar el original y restaurar en el `except`": ese patrón sólo cubre
    el corte que llega como **excepción**. Ante un `SIGKILL` o un corte de energía no corre ningún
    `except` y el archivo queda truncado igual.

    El `try/finally` limpia el temporal cuando el fallo ocurre **antes** de publicar — el caso que
    los writers viejos no cubrían: `save_registro` escribía el tmp fuera de todo `try`, así que un
    disco lleno a mitad de esa escritura dejaba un `.tmp<pid>` huérfano en `vault/config/`. El
    archivo real nunca se corrompía; era basura de disco, pero basura que se commitea.

    Un `write_text` directo cortado deja la nota truncada, con parte de la extracción LLM —lo
    MENOS regenerable de la bóveda— desaparecida sin aviso.

    `os.replace` se llama como atributo del módulo `os` para que un test pueda interceptarlo."""
    _publicar(path, lambda tmp: tmp.write_text(text, encoding="utf-8"))


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Gemela binaria de `write_text_atomic` (PDFs).  @inv INV-90

    H-07: un `dest.write_bytes(...)` directo cortado a la mitad deja un PDF TRUNCADO en el destino
    FINAL, y el único chequeo de idempotencia de la cadena es `dest.exists()`: ese
    PDF roto cuenta como "ya bajado" para siempre, sin forma de reintentarlo salvo borrarlo a mano."""
    _publicar(path, lambda tmp: tmp.write_bytes(data))


def copy_file_atomic(src: Path, dest: Path) -> None:
    """Copia un archivo AL DESTINO FINAL de forma atómica, preservando mtime (`copy2`).  @inv INV-90

    Misma garantía que `write_bytes_atomic`, para el caso en que el origen es otro archivo y no un
    buffer en memoria. Existe porque `shutil.copy2(src, dest)` directo tiene **exactamente** el modo
    de falla que H-07 cerró para `write_bytes`: escribe en el destino final, así que un corte deja un
    PDF truncado que `if dest.exists()` da por bajado para siempre. El guard estático de
    `tests/test_lib_config.py` no lo veía porque buscaba `.write_text(`/`.write_bytes(`."""
    import shutil
    _publicar(dest, lambda tmp: shutil.copy2(src, tmp))


def _publicar(path: Path, llenar) -> None:
    """tmp en el mismo directorio → `llenar(tmp)` → `os.replace`. Limpia el temporal ante cualquier
    fallo, en las dos mitades (llenando el tmp, y publicando).

    Inside `config_read_once` it refuses to write `vault/config/` (#689): the run reads ONE snapshot,
    so a config written mid-run would be invisible to every later reader of that run.  @inv INV-174"""
    path = Path(path)
    if _RUN_PARSES is not None and any(path.resolve().is_relative_to(d.resolve())
                                       for d in (CONFIG, REGISTRO)):
        raise RuntimeError(f"{path}: config write inside `config_read_once` (#689) — the run reads "
                           "one snapshot of `vault/config/`; write it outside the scope")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    try:
        llenar(tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def registro_path(slug: str) -> Path:
    return REGISTRO / f"{slug}.yaml"


#: #126 · CLOSED vocabulary of the D-26 gates, in evaluation order. AUD-208: THREE, not two —
#: `manual` is not a D-26 gate (no rule about the paper decides it) but it is a **provenance** the
#: code writes into the same field («entered because the user put it in `extra_core`»). Written by
#: `query_ads.puertas_abiertas`, read by `triage --prioridad`, and checked by the lint against
#: `build/<slug>/ads.json` (AUD-283: a closed vocabulary that nothing validates catches no typo).
PUERTAS = ("fundacional", "astro", "manual")


#: The network-sweep register (D-46 / R-4): «when was the outside world last checked», versioned
#: with the vault. ONE name (AUD-282): `sweep_external` writes it, the lint reads it, and both used
#: to spell the file separately — a rename would have left the #297 backlog firing forever.
RED_FILE = "_red.yaml"


def red_path() -> Path:
    """`vault/config/registro/_red.yaml` — not a subject's registro (its stem starts with `_`)."""
    return REGISTRO / RED_FILE


def load_red_pass() -> dict:
    """The `ultima_pasada_red` map of `_red.yaml`, or `{}` when the sweep never ran or the file
    does not parse. Tolerant like `load_registro`: the lint reports the missing pass (#297) and
    must not die on a hand-edited file."""
    f = red_path()
    if not f.exists():
        return {}
    try:
        data = _parse_config(f)
    except (yaml.YAMLError, UnicodeDecodeError, OSError):
        return {}
    return as_map(as_map(data).get("ultima_pasada_red"))


def load_registro(slug: str) -> dict:
    """Registro versionado del sujeto ({} si no existe o si no es legible).

    **Tolerante a la edición a mano, que el framework instruye explícitamente** (el aviso de #81
    manda "sacá la entrada de `decisiones`"): un YAML roto o que no parsea a mapa devuelve `{}` en
    vez de tumbar a sus tres lectores (lint, triage, query_ads). No es una capa de compatibilidad
    —no hay dos schemas— sino la misma política que el frontmatter: ante una bóveda rara se reporta
    y se sigue. El lint reporta el registro ilegible como hallazgo."""
    f = registro_path(slug)
    if not f.exists():
    #  @inv INV-25
        return {}
    try:
        data = _parse_config(f)
    except (yaml.YAMLError, UnicodeDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


class UnreadableRegistro(RuntimeError):
    """The subject's registro exists on disk but cannot be parsed into a mapping.

    Raised by `load_decisiones` so that no curation consumer can silently fall back to «no
    decisions at all». See its docstring for why the tolerant `{}` of `load_registro` is a hole on
    this particular path.  @inv INV-139"""


def cli_exit(main_fn) -> None:
    """Run a script's `main()` and turn the framework's declared refusals into a clean exit.

    Single wrapper instead of one `try/except` per script: the audit's most expensive pattern is
    «the fix was applied to one site and not to its twin», and a refusal that reaches the terminal
    as a traceback reads like a crash of the tool rather than like the guard it is.  @inv INV-139"""
    try:
        sys.exit(main_fn())
    except (UnreadableRegistro, UnreadableAds) as exc:
        sys.exit(f"⛔ {exc}")


def registro_error(slug: str) -> str | None:
    """Reason why `<slug>.yaml` cannot be used as this subject's registro, or `None` if healthy.

    Sibling of `objective_error` / `yaml_error`, and it exists for the same reason (INV-80): the
    tolerant loader collapses three states into one `{}` — file absent (legitimate: a subject may
    never have been ingested), broken YAML, and valid YAML with the wrong shape — and the strict
    callers need to tell them apart. An absent file is **not** an error.  @inv INV-139"""
    return _read_registro(slug)[1]


def _read_registro(slug: str) -> tuple:
    """`(data, error)` from ONE parse of `<slug>.yaml`: `data` is a dict or None, `error` is what
    `registro_error` reports. The strict path (`load_decisiones`) used to parse twice —once to
    judge, once to read— and #536 put it on the lint's per-star path (the parse budget that
    `test_escala` gates)."""
    f = registro_path(slug)
    try:
        data = _parse_config(f)
    except FileNotFoundError:
        return None, None                # ausente es legítimo: el sujeto puede no estar ingestado
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        return None, (f"{f} no parsea como YAML: {' '.join(str(exc).split())} — es el archivo que "
                      f"guarda la curación del sujeto (`decisiones`) y el universo de sus búsquedas")
    except OSError as exc:
        return None, f"{f} no se pudo leer: {exc}"
    if data is not None and not isinstance(data, dict):
        return None, (f"{f} parsea, pero no a un mapa (es {type(data).__name__}) — el registro es "
                      f"un mapa con `decisiones`/`busquedas`/`cadena`")
    return data, None


def save_registro(slug: str, data: dict) -> None:
    """Escribe el registro. Punto único por el que pasan `save_decisiones` y `save_busqueda` — las
    dos garantías de abajo cubren a los dos.

    **No pisa un registro existente que no se pudo leer.** El registro es, por definición del
    repo, lo que NO es regenerable (#51/#64: `busqueda` — sobre qué universo de papers afirma la
    ficha — y `decisiones` — el juicio de curación). `load_registro` degrada un YAML roto a `{}`
    para no tumbar a sus lectores (lint, triage, query_ads); pero si ESE `{}` tolerante después se
    guarda acá, el archivo original se pierde en silencio. Y el framework instruye editar este
    archivo a mano (`ingest_theme.py` avisa "sacá la entrada de `decisiones`"), así que un YAML
    roto es un estado alcanzable, no una hipótesis: mejor frenar con un mensaje accionable que
    perder curación que nadie puede reconstruir.

    **Escritura atómica.** `write_text` directo deja el archivo torn si el proceso muere a mitad de
    la escritura. Se escribe a un temporal en el MISMO directorio (mismo filesystem, para que
    el rename sea atómico en POSIX) y se publica con `os.replace`, que sustituye el archivo de una
    sola vez — un fallo antes del `replace` deja el original intacto."""
    REGISTRO.mkdir(parents=True, exist_ok=True)
    f = registro_path(slug)
    #  @inv INV-53
    # #697 — «¿se puede usar?» es `registro_error` (`_read_registro`), la misma regla con que el lint
    # lo juzga: un registro vacío o sólo con comentarios es sano y se escribe; uno que no parsea, o
    # que parsea a otra cosa que un mapa, no se pisa (AUD-192: incluido el `UnicodeDecodeError`).
    if (err := registro_error(slug)):
        raise RuntimeError(
            f"{err} — no lo piso a ciegas: se perderían `busqueda` y las `decisiones` de curación "
            "que tiene adentro, y no son regenerables. Arreglalo a mano (es un archivo que el "
            "framework instruye editar directamente) y volvé a correr la operación.")
    write_text_atomic(
        f, yaml.safe_dump(data, sort_keys=False, allow_unicode=True, default_flow_style=False))


def subject_slug(nombre: str) -> str | None:
    """The slug of the subject a note CLAIMS by name, or `None` (#435).

    The inverse of `triage.subject_name`, and it is needed because the two halves of the vault speak
    different languages: a claim (`stars[]`, `thesis_links[]`, `vistas[].sujeto`, `refuta`) carries
    the NAME, while the registro, the config key and `--drop-core` take the SLUG. Anything that
    wants to cross a claim against curation has to cross that gap, and crossing it by hand is how
    `refuta: ["GJ 581"]` failed to find the decision signed in `gj_581.yaml`.

    Resolves, casefolded: a star by `name`, by any of its `aliases` or by its slug; a theme by its
    `concept`, its `title`, any of its `aliases` or its slug (#695). A star with no `slug` is not a
    subject (`all_subjects`), so its name resolves to nothing rather than to itself. A subject's OWN
    names (key, slug, `name`, `concept`, `title`) win over another's alias: a theme slug can be an
    alias of its hub (`icasso` of `ica`, measured in a real vault), and alias-first gave the radio's
    papers to the hub. A name two subjects share at the same level resolves to the first declared —
    the vault cannot have it both ways, and the lint reports a foreign alias (#82)."""
    n = norm_text(nombre)
    if not n:
        return None
    # ⛔ #435 (devuelto por la instancia) — la clave de `stars.yaml` es el NOMBRE canónico y el slug
    # es un CAMPO (`star_by_slug` es la implementación canónica de «clave ≠ slug»); `themes.yaml`
    # sí está indexado por slug. Devolver la clave hacía que `subject_slug('GJ 581')` diera
    # `'GJ 581'`, `dropped_signature` buscara `registro/GJ 581.yaml`, y la propuesta firmada el
    # 09-10 siguiera pendiente: el mismo estado permanente que el issue vino a cerrar. El test no lo
    # vio porque su doble estaba indexado por slug — regla de método nº 2.
    sujetos = []                                    # (slug, own names, aliases)
    for nombre_clave, meta in (load_stars() or {}).items():
        m = as_map(meta)
        if m.get("slug"):           # #695 — no slug, no subject (`all_subjects`): the NAME is not a slug
            sujetos.append((str(m["slug"]), [nombre_clave, m["slug"], m.get("name")], m.get("aliases")))
    for slug, meta in (load_themes() or {}).items():
        m = as_map(meta)
        sujetos.append((str(slug), [slug, m.get("concept"), m.get("title")], m.get("aliases")))
    for nivel in (1, 2):
        for slug, propios, aliases in sujetos:
            nombres = propios if nivel == 1 else as_list(aliases)
            if n in {norm_text(x) for x in nombres if x}:
                return slug
    return None


def declared_scopes() -> dict:
    """`{key: (alcance, unidad_cita, origen)}` for every source that DECLARES a scope (#312/#382).

    One enumeration of the two legs the authority lives in —`sources[]` of a theme and the
    `extra_core` entries of themes and stars— so that the re-stamp and any reader of «what scope is
    in force» cannot disagree. `restamp_scope` enumerated them inline, and a second copy in the
    proposals surface would be the duplicated-rule family this repo measures as its largest."""
    out: dict = {}
    for k, item, origen in config_items():          # #479: la enumeración es UNA
        if origen.startswith("sources[]") or item.get("alcance") or item.get("unidad_cita"):
            out[k] = (item.get("alcance"), item.get("unidad_cita"), origen)
    return out


def load_decisiones(slug: str) -> dict:
    """Decisiones de triage del sujeto, **del registro versionado y nada más**.


    ⛔ **REHÚSA operar sobre un registro ilegible** (AUD-131 / INV-139). `load_registro` degrada un
    YAML roto a `{}` a propósito —el framework instruye editar el archivo a mano, y sus lectores
    tolerantes (el lint) tienen que reportar en vez de morirse—, pero en ESTE camino ese `{}`
    significa *«no hay ninguna decisión»*, que es exactamente lo contrario de lo que el archivo
    dice: los `--drop` dejan de aplicarse, los `--drop-core` vuelven a ser core, `fetch_pdf` los
    baja de nuevo y el triage los re-propone **sin el motivo**. O sea el bug que #51 cerró, más el
    que #112 cerró, disparados por un `:` sin comillas y sin que nada lo diga. Es la misma doctrina
    que la lente ilegible de INV-80: una config que no parsea rehúsa operar, no degrada en
    silencio.  @inv INV-139"""
    data, err = _read_registro(slug)
    if err:
        raise UnreadableRegistro(
            f"{err}\n   ⛔ No se puede aplicar la curación de `{slug}`: un registro ilegible se "
            f"leería como «no hay ninguna decisión» y los papers descartados volverían a entrar.")
    d = (data or {}).get("decisiones") or {}
    if not isinstance(d, dict):
        return {}
    # una entrada que no es mapa (edición a mano: `2006R: descartado`) se descarta en vez de
    # reventar a los lectores con AttributeError; el lint la reporta.
    return {k: v for k, v in d.items() if isinstance(v, dict)}


# Los DOS CARRILES de curación viven en las mismas `decisiones` (#51 chaining, #81 fuente
# declarada) y se distinguen por `origen`. Sin `origen` = chaining (las decisiones anteriores a #81).
def es_del_carril(d: dict, carril: str) -> bool:
    """¿Esta decisión es del carril pedido? Sin este filtro `origen` es **decorativo**: el gate de
    candidatos del chaining se comía los rechazos de fuentes declaradas (y al revés), que es
    justamente la distinción que #81 introdujo."""
    return (d.get("origen") or "chaining") == carril


def dropped_from_subject(slug: str) -> dict:
    """Papers the user declared OUT of THIS subject: ``{bibcode: motivo}`` (#112, carril `sujeto`).

    Canonical implementation, and it is canonical for a reason. The same comprehension lived
    copy-pasted in four places —`query_ads.excluidos_del_sujeto`, the roll-up of `make_notes`, the
    lens diff here— and the fourth consumer, the one that decides WHICH paper notes get written,
    simply never got a copy. That gap resurrected a dropped paper as an empty stub on top of the
    extraction that `--drop-core` had just deleted: a curation decision ignored in silence, which
    is the very bug #112 closed one layer above.

    The `sujeto` rail is deliberate (the exclusion is of the PAIR paper-subject), and the
    `decision == "descartado"` guard matters just as much: `origen: sujeto` alone also matches
    decisions that are not discards."""
    return {b: (d.get("motivo") or "(sin motivo)")
            for b, d in load_decisiones(slug).items()
            if d.get("decision") == "descartado" and es_del_carril(d, "sujeto")}


#: Fields of a `sources:` item that `check_sources` compares against a catalogue (#353), and the
#: closed vocabulary of `metadata_revisada[].campo` (#463): the signature can only cover a field
#: some check actually judges. A typo would leave the signature mute for its only consumer.
#: ⛔ #593 — `pages` is judged too: the `bibtex` export against a SECOND authority
#: (`bibtex_segunda_autoridad`, stamped by `fetch_bibtex`), because the frontmatter drift compares
#: ADS against ADS and a catalogue error is coherent with itself.
METADATA_CAMPOS = ("author", "year", "title", "pages")


def first_page(pages) -> str:
    """First page of a `pages` value (`81--84`, `81-84`, `81–84` → `81`), casefolded (#593): the
    unit the second-authority cross compares. Crossref may give a whole volume's range where ADS
    gives the paper's, so only the start locates the work."""
    return re.split(r"[-–—]+", str(pages or "").strip(), maxsplit=1)[0].strip().casefold()

#: Keys of one `metadata_revisada` entry. `motivo` is mandatory for the same reason as the triage
#: `--reason`: in six months the reason is what helps, not the category.
METADATA_REVISADA_CLAVES = ("campo", "declarado", "catalogo", "motivo", "fecha")


def drop_fm_keys_from_block(yaml_block: str, claves) -> list:
    """Frontmatter lines with those keys removed, **continuation lines included** (#244).

    Filtering by `startswith` alone deletes the first line of a block scalar and leaves the
    indented continuation orphaned, so the YAML stops parsing — and the note then evades every
    per-type check. Not a rare case: `pending_motivo` is mandatory free text (#80), so any motive
    over ~90 characters serialises multi-line.

    THE deletion (#244/#467): it lives here, next to `fm_key_span`, because a second copy is how
    this shape gets paid for a fifth time.
    """
    lines = yaml_block.split("\n")
    fuera: set = set()
    for clave in claves:
        i = 0
        while (span := fm_key_span(lines, str(clave).rstrip(":"), i)):
            fuera.update(range(*span))
            i = span[1]
    return [ln for k, ln in enumerate(lines) if k not in fuera]


def drop_fm_keys(path, *claves) -> bool:
    """Remove those frontmatter keys from the note at `path`; `True` if anything changed (#467).

    Carries the guard of #244/#222: the frontmatter is **re-parsed** and nothing is written if it
    stopped parsing — an operation may not leave the note worse than it found it.
    """
    path = Path(path)
    texto = path.read_text(encoding="utf-8")
    lim = fm_bounds(texto)                 # AUD-147: BOM y `---` con espacio final
    if lim is None:
        return False
    ini, fin = lim
    head = texto[ini:fin]
    nuevo = "\n".join(drop_fm_keys_from_block(head, claves))
    if nuevo == head:
        return False
    salida = texto[:ini] + nuevo + texto[fin:]
    # #244/#222 — el lector antes del escritor. ⚠ La condición se compara contra el ANTES y NO es
    # `is None`: `split_fm` devuelve `{}` tanto para «no parsea» como para «no hay», así que con
    # `is None` esta guarda no dispararía nunca (el falso limpio de siempre). Mismo criterio que
    # `write_fm_blocks`, que es la otra mitad de esta regla.
    if split_fm(texto) and not split_fm(salida):
        print_seguro(f"  ⛔ {path.name}: sacar {list(claves)} dejaría el frontmatter sin parsear "
                     f"(#244): no se escribió nada")
        return False
    write_text_atomic(path, salida)
    return True


def yaml_scalar(v, *, flow: bool = False) -> str:
    """One-line YAML scalar, quoted only when the value needs it (#463).

    Lives here because two rails print pasteable YAML —`triage._set_campo` and the
    `metadata_revisada` snippet— and `lib_config` cannot import `triage`. Writing the quoting by
    hand is how a `motivo` with a colon silently becomes a broken block.

    ⛔ `flow=True` for a value that goes INSIDE `{…}`/`[…]` (#571): the block form leaves `,` `{`
    `}` bare, and in a flow mapping they cut it (`$S_{HK}$ de Keck, con error` → ParserError).
    The plain form is kept only if it re-parses to the same value there; else JSON, which is
    valid flow YAML. ⛔ The block form gets the SAME check (#603): a multiline value dumps to
    several lines and its first one was a scalar with the quote left open."""
    plano = yaml.safe_dump(v, allow_unicode=True, width=10 ** 6).split("\n")[0]
    try:
        if yaml.safe_load(f"{{k: {plano}}}" if flow else f"k: {plano}") == {"k": v}:
            return plano
    except yaml.YAMLError:
        pass
    return json.dumps(v, ensure_ascii=False)


def paste_yaml(key: str, entries: list, *, indent: str = "", flow: bool = False,
               comments: dict | None = None) -> str:
    """`key:` + a block sequence of maps, ready to PASTE (#626) — the one generator of every
    «pegar en …» snippet that carries its values (an inline template with `<…>` holes, like the
    reviewed-quote signature, has none to re-parse, #659). Each value goes through `yaml_scalar`;
    `flow=True` writes each entry as
    `- {k: v, …}` on one line. `comments={k: text}` renders a `None` value as an empty key with a
    help comment (`pdf_source:   # …`, #479), which re-parses to `None`.

    ⛔ It re-parses what it emits and RAISES if that is not `{key: entries}`: a snippet the user
    copies and the next run rejects is worse than none (#463/#571/#610)."""
    comments = comments or {}
    lines = [f"{key}:"]
    for e in entries:
        if flow:
            lines.append("  - {" + ", ".join(f"{k}: {yaml_scalar(v, flow=True)}"
                                             for k, v in e.items()) + "}")
            continue
        for i, (k, v) in enumerate(e.items()):
            val = f"   # {comments[k]}" if v is None and k in comments else f" {yaml_scalar(v)}"
            lines.append(f"  {'  ' if i else '- '}{k}:{val}")
    out = "\n".join(lines)
    if yaml.safe_load(out) != {key: list(entries)}:
        raise ValueError(f"el snippet de `{key}` no re-parsea al valor que lleva:\n{out}")
    return "\n".join(indent + ln for ln in lines) + "\n"


def _metadata_val(v) -> str:
    """Comparison form for a signed value: `None`/absent and the empty string are the SAME state
    («the catalogue has nothing here»), and surrounding blanks never decide a verdict."""
    return "" if v is None else " ".join(str(v).split())


def metadata_review(item, campo: str, declarado, catalogo, quien: str = "`sources:`") -> tuple:
    """Does a signed `metadata_revisada` entry cover THIS disagreement? (#463)

    Returns one of three states —never two— because each asks for a different action (D-43):

    - `("firmada", entrada)` — somebody signed that the CATALOGUE is the wrong one, for this field
      and for exactly this pair of values. The finding drops to declared backlog.
    - `("vencida", motivo)` — there is a signature for the field, but what it signed is no longer
      what is on the table: the declared value changed, or the catalogue now says something else
      (it was corrected, or a different rail answered). A signature covers a STATE, not a category
      — same doctrine as the verification anchor (D-4) and `if_version`: what nobody looked at
      again is not covered. The finding comes back, naming what moved, at the SEVERITY IT HAS
      WITHOUT a signature (AUD-429): a stale signature on a backlog finding (a title, a year off
      by one) is backlog, never an escalation to the blocking «Crossref contradicts» category.
    - `(None, None)` — nothing signed for this field.

    ⛔ Malformed entries are NOT ignored: they come back as `("rota", motivo)` — same severity rule
    as «vencida». A signature that the reader skips in silence is worse than an error (same rule
    as the old `disputes` schema, #71) — it reads as «this was reviewed» while covering nothing.
    A signature that no finding of today consults is read too, by `metadata_review_unused`
    (AUD-472). `campo=""` judges only the FORM of every entry.

    The rule lives HERE and nowhere else: `lint` reads the verdict offline from the registry and
    `check_sources` prints the snippet, and two implementations of one rule already cost this repo
    a measured defect (#324). ⛔ #483: the SAME rule carries the `bibtex` ↔ frontmatter drift of
    #397 — `item` is then the paper note's frontmatter, `declarado` its field and `catalogo` the
    field inside the `bibtex` export; `quien` names the side in the «vencida» message.
    """
    campo = str(campo or "").strip()
    # AUD-472 — `as_list` devuelve `[]` para un mapa suelto: la firma escrita sin el guion entraba
    # MUDA, que es exactamente lo que este lector existe para no hacer.
    _raw = as_map(item).get("metadata_revisada")
    if _raw not in (None, [], "") and not isinstance(_raw, list):
        return "rota", (f"`metadata_revisada` no es una lista (es {type(_raw).__name__}): "
                        f"escribila `- {{campo, declarado, catalogo, motivo, fecha}}`")
    # ⛔ La FORMA se juzga sobre TODAS las entradas, no sobre la que matchea el campo pedido: un
    # `campo: autor` (typo) no matchea ninguna consulta, así que mirando sólo la que matchea el
    # typo entra MUDO — y una firma que nadie lee se lee como «esto se revisó». Es el modo de falla
    # del `role` fuera de vocabulario (#73) y del schema viejo de `disputes` (#71).
    entradas = as_list(as_map(item).get("metadata_revisada"))
    for e in entradas:
        if not isinstance(e, dict):
            return "rota", f"una entrada de `metadata_revisada` no es un mapa (`{type(e).__name__}`)"
        _c = str(e.get("campo") or "").strip()
        if _c not in METADATA_CAMPOS:
            return "rota", (f"`campo: {_c or '(vacío)'}` fuera del vocabulario "
                            f"({', '.join(METADATA_CAMPOS)})")
        # #592 — `declarado`/`catalogo` pueden ser listas (autores): sólo el respaldo exige texto.
        faltan = [k for k in METADATA_REVISADA_CLAVES
                  if not (signature_text(e, k) if k in ("motivo", "fecha")
                          else _metadata_val(e.get(k)).strip())
                  and not (k == "catalogo" and "catalogo" in e)]
        if faltan:
            return "rota", f"la firma de `{_c}` no declara {faltan}"
    for e in entradas:
        if str(e.get("campo") or "").strip() != campo:
            continue
        if _metadata_val(e.get("declarado")) != _metadata_val(declarado):
            return "vencida", (f"la firma de `{campo}` dice que se declaraba "
                               f"«{_metadata_val(e.get('declarado'))}» y hoy {quien} declara "
                               f"«{_metadata_val(declarado)}»")
        if _metadata_val(e.get("catalogo")) != _metadata_val(catalogo):
            return "vencida", (f"la firma de `{campo}` dice que el catálogo devolvía "
                               f"«{_metadata_val(e.get('catalogo'))}» y hoy devuelve "
                               f"«{_metadata_val(catalogo)}»")
        return "firmada", e
    return None, None


def metadata_review_unused(item, consultados, juzgable: bool = True) -> list:
    """Messages for the `metadata_revisada` entries that NO finding of today consulted (AUD-472).

    `metadata_review` is only called from inside a disagreement, so a broken signature — or an old
    one on an item whose cross today is `ok` — was read by nobody, while CLAUDE.md promises «the
    old or broken signature is not ignored». Same doctrine as the orphans of #433: a signature that
    covers nothing is said, not skipped. `consultados` = the fields a finding already asked about
    (their «rota»/«vencida» was reported there); `juzgable=False` when today's finding cannot be
    known (never crossed, or the declaration changed): then only the FORM is judged."""
    if as_map(item).get("metadata_revisada") in (None, [], ""):
        return []
    estado, det = metadata_review(item, "", None, None)
    if estado == "rota":
        return [] if consultados else [f"la firma `metadata_revisada` está ROTA: {det}"]
    if not juzgable:
        return []
    return [f"la firma `metadata_revisada` de `{c}` no corresponde a ningún hallazgo de hoy → o el "
            f"catálogo se corrigió (sacá la entrada) o el campo no es el que el chequeo compara "
            f"(la firma no exime nada)"
            for c in dict.fromkeys(str(e.get("campo") or "").strip()
                                   for e in as_list(as_map(item).get("metadata_revisada")))
            if c not in consultados]


def metadata_revisada_snippet(key: str, campo: str, declarado, catalogo, motivo: str,
                              fecha: str, destino: str | None = None) -> str:
    """The `metadata_revisada:` block ready to paste into that `sources:` item (#463) — or, with
    `destino`, into the frontmatter of the paper note `key` (#483: the `bibtex` drift is of the
    note, not of a config item, so the signature lives there, at column 0).

    Printed, never written: `sources:` is curated, versioned config and the framework reports on it
    without rewriting it (same doctrine as `triage --accept-source`). The two values come from the
    REGISTRY —what the check actually compared—, never from memory (#392)."""
    sangria = "" if destino else "    "
    cabecera = (f"# pegar en el frontmatter de {destino}" if destino else
                f"# pegar DENTRO del item `key: {key}` de `sources:` en vault/config/themes.yaml")
    return cabecera + "\n" + paste_yaml("metadata_revisada", [{
        "campo": campo, "declarado": _metadata_val(declarado), "catalogo": _metadata_val(catalogo),
        "motivo": motivo, "fecha": fecha}], indent=sangria).rstrip("\n")


# Vocabulario CERRADO de `via` en `extra_core` (D-58): de dónde salió la aceptación de ese paper.
# Cerrado por el mismo motivo que `role` (#73): un typo deja el campo mudo para el único consumidor
# que existe —la columna Origen de la ficha—, y un campo mudo se lee como "no se sabe".
EXTRA_CORE_VIA = ("usuario", "triage", "citado-por-corpus")
# #206/#266 · y el de `sources[].via` (carril off-ADS): BINARIO, **quién decidió** — una persona o
# la cascada de `discover`. Lo que un reporte agregaba (de qué documento salió) lo lleva `motivo`.
# #628 — una sola definición, la que leen `triage` (choices, mensaje) y el lint; tupla, ordenada.
SOURCES_VIA = ("usuario", "descubrimiento")


#: Placeholder `motivo` of the pasted `extra_core:` block — the user rewrites it (D-58 makes it
#: mandatory). And how many records the snippet lists: the cap is DECLARED in the output (#107),
#: never silent — `query_ads --sweep` used to truncate at 10 without a word (AUD-285).
EXTRA_CORE_MOTIVO_PLACEHOLDER = "<por qué es core para este sujeto>"
EXTRA_CORE_SNIPPET_TOPE = 10


def extra_core_snippet(recs, via: str = "usuario", *, indent: str = "",
                       fields: dict | None = None) -> str:
    """El bloque `extra_core:` listo para pegar, en la forma DURA de D-58 (#161).

    Una sola implementación para los dos carriles que lo imprimen. `query_ads --sweep` dictaba
    `extra_core: [<bibcode>, …]` con `via: manual`, y las dos mitades **abortan**: D-58 rechaza el
    escalar y la lista de strings, y `manual` no está en `EXTRA_CORE_VIA`. Un script que le dicta al
    usuario una forma que el propio framework bloquea es peor que no decir nada: el usuario copia,
    pega, y la corrida siguiente muere.

    El `via` sale de `EXTRA_CORE_VIA` y se valida acá, así que un typo revienta al generar el
    snippet y no seis pasos después, al cargar la config.

    `fields` overrides/extends every entry (#626): `promote_source` passes the REAL `motivo` and the
    `pdf_source`/`unidad_cita`/`alcance` of the `sources:` item, never the placeholder."""
    if via not in EXTRA_CORE_VIA:
        raise ValueError(f"`via: {via}` no está en el vocabulario ({' | '.join(EXTRA_CORE_VIA)})")
    hoy = _dt.date.today()
    recs = list(recs)
    entradas = [{"bibcode": r["bibcode"], "via": via, "fecha": hoy,
                 "motivo": EXTRA_CORE_MOTIVO_PLACEHOLDER, "pdf_source": None, **(fields or {})}
                for r in recs[:EXTRA_CORE_SNIPPET_TOPE]]
    out = paste_yaml("extra_core", entradas, indent=indent, comments={
        "pdf_source": f"{'|'.join(PDF_SOURCE_OK)} — mirá la portada del PDF que trajiste (#479); "
                      f"vacío = desconocido"})
    if len(recs) > EXTRA_CORE_SNIPPET_TOPE:
        out += (f"{indent}  # … {len(recs) - EXTRA_CORE_SNIPPET_TOPE} candidato(s) más (snippet "
                f"acotado a los {EXTRA_CORE_SNIPPET_TOPE} primeros del orden en que se listaron)\n")
    return out


def load_extra_core(meta: dict, *, entry: str = "?") -> list:
    """`extra_core` en su forma canónica: lista de mapas `{bibcode, via, motivo[, fecha, pdf_source]}`.

    **R-2 (decidida con el usuario, 2026-08-24): forma dura con detector**, no lector tolerante.
    Hasta 1.26.0 el atajo `extra_core: [2020X]` (y hasta el escalar `extra_core: 2020X`) se aceptaba
    vía `_listify_curado`. El costo no es de estilo: una aceptación así no dice **quién** la aceptó
    ni **por qué**, que es exactamente el dato no regenerable que #51 persiste para el carril del
    **descarte**. Los dos carriles de curación tienen que registrar lo mismo, o el registro cuenta
    media historia — y era la mitad optimista: lo que se dejó afuera, con motivo; lo que se metió,
    a ciegas.

    El costo de UX quedó acotado porque `triage.py` imprime el snippet ya estructurado para pegar:
    sólo se siente al agregar un bibcode 100% a mano, que es cuando más importa saber por qué está.

    Aborta con el snippet correcto en el mensaje ante cualquier forma vieja — un detector que no
    muestra la salida obliga a leer la doc, y ahí es donde la gente inventa una tercera forma."""
    #  @inv INV-60, INV-48
    v = load_map_list(meta, "extra_core", ("bibcode", "via", "motivo"), entry=entry, raw=True,
                      exc=SystemExit, error=lambda m, ids: _extra_core_error(entry, ids, m),
                      shape="`extra_core` ya no acepta un bibcode suelto ni una lista de strings "
                            "(D-58): sin `via` y `motivo` el registro no dice quién aceptó ese "
                            "paper ni por qué")
    for x in v:
        if x["via"] not in EXTRA_CORE_VIA:
            sys.exit(_extra_core_error(
                entry, [x["bibcode"]],
                f"`via: {x['via']}` no está en el vocabulario ({' | '.join(EXTRA_CORE_VIA)})"))
        # #382 — a LONG source with an ADS bibcode (a thesis, a book) lives here by contract and
        # could not declare itself long: `unidad_cita`/`alcance` (#80) were read from `sources:`
        # only. Same vocabulary, same rule, same function (#697).
        if (err := citation_unit_error(x, f"'{entry}': {x['bibcode']}")):
            sys.exit(err)
    return v


def citation_unit_error(item: dict, quien: str) -> str | None:
    """Why a source's `unidad_cita`/`alcance` pair is unusable, or `None` (#80, #382).

    ONE rule for the two rails a source is declared by (`sources[]`, `extra_core`, #697): the unit
    is closed vocabulary (default `linea`), and a unit that is not the line is a long document whose
    `alcance` is mandatory — without it the prompt does not branch and completeness cannot tell a
    deliberate cut from an omission. `quien` names the item in the message."""
    unidad = str(item.get("unidad_cita") or "linea").strip()
    if unidad not in UNIDAD_CITA_OK:
        return (f"{quien}: `unidad_cita: {unidad}` fuera del vocabulario ({' | '.join(UNIDAD_CITA_OK)}). "
                f"Un typo deja al verificador sin saber cómo citar esta fuente.")
    if unidad != "linea" and not str(item.get("alcance") or "").strip():
        return (f"{quien}: `unidad_cita: {unidad}` sin `alcance`. Si la unidad no es la línea es un "
                f"documento largo, y casi nunca entra entero: declará qué parte entró (p. ej. "
                f"`alcance: caps. 2-3`), o el chequeo de completitud de verify-citations lee un "
                f"recorte deliberado como omisión (#80/#382).")
    return None


#: #512 · what follows the year in a bibcode that has NO published version to prefer: the arXiv
#: deposit itself (`2023arXiv…`, old `1999astro.ph…`) and a thesis (`PhDT`/`MsT`), whose eprint IS
#: the document. ponytail: the other pre-2007 arXiv categories (`gr.qc`, `hep.th`…) are not listed;
#: add them when a vault ingests one.
PREPRINT_ONLY_PREFIXES = ("arxiv", "astro.ph", "phdt.", "mst.")


def has_published_version(bibcode) -> bool:
    """Whether `bibcode` names a published version (a journal, proceedings, book) rather than the
    preprint itself or a thesis (#512, the rule #298 already used in the lint).

    ONE decision for the fetchers that ADOPT the reading document and for the lint that reports the
    eprint read over a published bibcode: two copies of «is this an arXiv bibcode» drift."""
    return not str(bibcode or "")[4:].lower().startswith(PREPRINT_ONLY_PREFIXES)


def signature_text(x: dict, k: str) -> str:
    """The value of a required signature field as text, or `""` when it is not one (#592).

    `str(x.get(k) or "")` let a list or a map through (`[7]` → `"[7]"`): a signature «verified at
    `[7]`» says nowhere, and an identity field converted that way matched nothing and came out as an
    orphan with the wrong diagnosis. Text, a number (`pagina: 7`) or a YAML date pass; anything
    else, and the unfilled `<…>` of the canonical form, read as missing."""
    v = x.get(k)
    if k == "motivo":           # AUD-567: a `motivo` is read as a motive (INV-167), not just as text;
        return declared_motive(v)   # a number says no WHY either (#623)
    if isinstance(v, bool) or not isinstance(v, (str, int, float, _dt.date)):
        return ""
    t = str(v).strip()
    return "" if t.startswith("<") and t.endswith(">") else t


def load_acepta_preprint(meta: dict, *, entry: str = "?") -> list:
    """`acepta_preprint: [{bibcode, motivo, fecha}]` — the user's explicit decision to read the
    PREPRINT of a paper that has a published version (#512). Same HARD FORM as `extra_core` (D-58):
    a bare bibcode, a list of strings or a map missing any of the three keys ABORTS with the
    canonical form, because an acceptance that does not say why nor when cannot tell «the preprint
    was accepted» from «nobody looked for the published one» — which is the whole point."""
    return load_map_list(
        meta, "acepta_preprint", ("bibcode", "motivo", "fecha"), entry=entry, raw=True,
        exc=SystemExit, shape="`acepta_preprint` no acepta un bibcode suelto ni una lista de strings",
        error=lambda m, ids: (
            f"'{entry}': {m}. `acepta_preprint` es una lista de mapas con `bibcode`, `motivo` y "
            f"`fecha`, los tres obligatorios (#512): sin motivo ni fecha el registro no distingue «se "
            f"aceptó el preprint» de «nadie buscó el publicado». Forma canónica:\n\n"
            + acepta_preprint_snippet(ids or ["<bibcode>"], "<por qué se lee el preprint>")))


def acepta_preprint_snippet(bibcodes, motivo: str) -> str:
    """The `acepta_preprint:` block ready to paste (#512) — printed by `triage.py --acepta-preprint`
    and by the loader's error; the config is curated and versioned, so nothing writes it."""
    hoy = _dt.date.today().isoformat()
    return paste_yaml("acepta_preprint",
                      [{"bibcode": b, "motivo": motivo, "fecha": hoy} for b in bibcodes])


def acepta_preprint_bibcodes() -> dict:
    """`{bibcode: origen}` of every `acepta_preprint` declared in `stars.yaml` and `themes.yaml`.

    ⚠ Per BIBCODE, not per (paper, subject): the PDF is one file reused across slugs (D-18) and the
    note is one per bibcode, so the reading document is a property of the paper — accepting it under
    any subject accepts it everywhere. An unreadable config contributes nothing (its loader is what
    reports it, INV-80). First declaration wins."""
    out: dict = {}
    for archivo, error, load in (("stars.yaml", stars_error, load_stars),
                                 ("themes.yaml", themes_error, load_themes)):
        if error():
            continue
        for clave, meta in (load() or {}).items():
            slug = str(as_map(meta).get("slug") or clave) if archivo == "stars.yaml" else clave
            for x in load_acepta_preprint(as_map(meta), entry=slug):
                out.setdefault(str(x["bibcode"]).strip(), f"acepta_preprint de `{slug}` ({archivo})")
    return out


def preprint_allowed(bibcode, aceptados: dict | None = None) -> bool:
    # @inv INV-165
    """May the chain adopt the PREPRINT as the reading document of `bibcode`? (#512)

    Yes when there is no published version (arXiv-only, thesis: the eprint IS the source) or when
    the user declared `acepta_preprint` for it; otherwise the chain goes publisher-first and never
    falls back to the eprint in silence. `aceptados` lets a caller that asks N times load the config
    once."""
    if not has_published_version(bibcode):
        return True
    return str(bibcode).strip() in (acepta_preprint_bibcodes() if aceptados is None else aceptados)


def abstract_pending(text: str) -> bool:
    """The note has the `## Abstract` section and it still holds the placeholder (#413).

    Same guard as the harvester's: the section EXISTS (so it is not the pre-#277 schema, which is
    `--restamp-abstracts`' job) and its head still carries `ABSTRACT_PLACEHOLDER`. A real abstract
    already in place is never touched."""
    i = section_start(text, "## Abstract")
    return i >= 0 and ABSTRACT_PLACEHOLDER in text[i:i + 200]


def solo_abstract_motivo(fm: dict) -> str:
    # @inv INV-167
    """The declared motive that this source IS its abstract (#520), or `""`.

    A conference abstract has no paper behind it: the verbatim `## Abstract` is the whole source,
    so every check that asks for a PDF or a `.txt` asks for a document that does not exist. The
    hatch is declared with its motive (same criterion as `sin_conclusiones` / `no_vista`); without
    a motive it does not apply — nor with a boolean or the unfilled `<motivo>` of the template
    (AUD-541): neither says WHY, which is what makes the exemption auditable (D-58)."""
    return declared_motive((fm or {}).get("solo_abstract"))


def conclusions_owed(fm: dict, text: str, pdf_on_disk: bool) -> bool:
    """Does the lint ask this paper note for `## Conclusiones`? (#124, #611)

    ONE predicate for the lint (`check_paper_reading_aids`) and for whoever proposes the
    `sin_conclusiones` hatch (`harvest_views.conclusions_hatch_proposal`): a hand copy diverged
    (`seccion`, `sin_conclusiones: true`, PDF on disk, every view from the abstract — AUD-590).
    Owed when no hatch is declared, the source is not a long document (`unidad_cita: pagina`), its
    PDF is on disk, it was not read from the abstract alone, and the section is not written."""
    fm = fm or {}
    vistas = [v for v in as_list(fm.get("vistas")) if isinstance(v, dict)]
    solo_abstract = bool(solo_abstract_motivo(fm)) or bool(vistas) and all(
        str(v.get("fuente") or "") == "abstract" for v in vistas)
    return ("sin_conclusiones" not in fm and not long_document(fm)
            and pdf_on_disk and not solo_abstract and section_start(text, "## Conclusiones") < 0)


def long_document(fm: dict) -> bool:
    """A source cited by page (`unidad_cita: pagina`, #80): a book, a handbook — no conclusions
    section to transcribe (#124). ONE rule for the lint's `conclusions_owed` and the harvester that
    stamps the reading aids (#611, #697: `seccion` was long for one and not for the other)."""
    return str((fm or {}).get("unidad_cita") or "").strip() == "pagina"


def declared_motive(value) -> str:
    """The motive an escape hatch declares, or `""` when it declares none (#545).

    ONE reader for every hatch that requires a motive (`sin_bibtex`, `sin_abstract_motivo`,
    `sin_conclusiones`, `pending_motivo`, `no_sintetizado`, `no_vista[].motivo`,
    `corpus_sin_probe`, `solo_abstract`): the motive is what makes the exemption auditable (D-58),
    and `true` says THAT something was exempted, not WHY. A non-string, an empty string, a bare
    affirmative or the unfilled `<motivo>` of the template is no motive. Each reader used to write
    its own `str(x or "").strip()`, which accepts all four."""
    # @inv INV-167
    v = value.strip() if isinstance(value, str) else ""
    if v.startswith("<") and v.endswith(">") or v.lower() in ("true", "false", "sí", "si", "yes", "no"):
        return ""
    return v


def load_map_list(meta: dict, field: str, keys: tuple, *, entry: str, shape: str, error,
                  raw: bool = False, exc: type = None) -> list:
    # @inv INV-167
    """ONE loader for every «list of maps with required keys and a motive» (#623, D-58).

    Absent → `[]`. A bare scalar or a list of strings raises `exc(error(shape, ids))`; an entry
    missing a key —read by `signature_text`, so the `motivo` goes through `declared_motive`: a
    boolean or the unfilled `<…>` of the canonical form is no motive— raises
    `exc(error(<what is missing>, ids))`. `ids` are the loose strings, or the first key of the
    failing entry, for the message to print the canonical form ready to paste. Returns the entries
    normalized (`dict(x, **keys as text)`), or the list as written with `raw=True` (`extra_core`
    keeps a YAML `fecha` a date). What is proper to each field —a vocabulary, the #581 crossing of
    `no_vista`, `unidad_cita`— stays in the caller. Before #623 `extra_core` and
    `aliases_descartados` read the keys truthy, and took the placeholder their own snippet prints."""
    exc = exc or VistasError
    v = (meta or {}).get(field)
    if v is None:
        return []
    if not isinstance(v, list) or any(not isinstance(x, dict) for x in v):
        raise exc(error(shape, [v] if isinstance(v, str) else
                        [x for x in as_list(v) if isinstance(x, str)]))
    out = []
    for x in v:
        campos = {k: signature_text(x, k) for k in keys}
        if (faltan := [k for k, val in campos.items() if not val]):
            raise exc(error(f"a una entrada de `{field}` le falta {', '.join(faltan)} (o quedó el "
                            f"`<…>` de la plantilla)", [i] if (i := campos[keys[0]]) else []))
        out.append(dict(x, **campos))
    return v if raw else out


def config_items() -> list:
    """`[(key, item, origen)]` — every config item that carries per-source fields (#479).

    ONE enumeration of the two rails a source enters the vault by: the `sources[]` of a theme
    (off-ADS, keyed by `key`) and the `extra_core[]` of themes and stars (ADS bibcode, hard form
    D-58). #415 gave `pdf_source` to the first rail only and left the second —the PDF the user
    drops in `raw/pdfs/` because the fetcher could not get it— with no place to declare it. Any
    reader of «what does the
    config say about this source» enumerates through here, so the two rails cannot disagree."""
    out: list = []
    themes = load_themes() or {}
    for slug, meta in themes.items():
        for item in as_list(as_map(meta).get("sources")):
            if isinstance(item, dict) and (k := str(item.get("key") or "").strip()):
                out.append((k, item, f"sources[] de `{slug}`"))
    for archivo, sujetos in (("themes.yaml", themes), ("stars.yaml", load_stars() or {})):
        for clave, meta in sujetos.items():
            # #435 — en `stars.yaml` la clave es el nombre y el slug un campo: la procedencia se
            # escribe con el slug, como en el tema.
            slug = str(as_map(meta).get("slug") or clave) if archivo == "stars.yaml" else clave
            for x in load_extra_core(as_map(meta), entry=slug):
                out.append((str(x["bibcode"]).strip(), x, f"extra_core de `{slug}` ({archivo})"))
    return out


def config_rail(key: str) -> str | None:
    """Where the config declares this source (`origen` of `config_items`), or None (#479)."""
    return next((origen for k, _, origen in config_items() if k == key), None)


def declared_pdf_sources() -> dict:
    """`{key: pdf_source}` declared in the `sources:` of every theme (#415) and in the
    `extra_core[]` of themes and stars (#479). First declaration wins.

    ⛔ `pdf_source` DECIDES READINGS —with `eprint` a numeric discrepancy against a published value
    is a candidate version difference, not an error of the note— and the `sources:` rail was the
    one lane that could not declare it: no fetcher runs for a PDF the user brought, and there is no
    arXiv stamp on a publisher's copy, so `pdf_source_info` returned `None` (= UNKNOWN) forever.
    The value is not re-derivable for them — nobody can recover it except by opening the file and
    looking at the cover.

    It is the versioned half of the rule, which is why it lives in the config and not in `build/`:
    «`build/` holds what is regenerable, the registry holds what is not». Values off
    `PDF_SOURCE_OK` are dropped with a warning rather than written: a value outside the vocabulary
    falls through every `== "eprint"` in silence (#296)."""
    out: dict = {}
    for k, item, origen in config_items():
        if not (v := str(item.get("pdf_source") or "").strip()):
            continue
        if v not in PDF_SOURCE_OK:
            print_seguro(f"  ⚠ {origen} / `{k}`: `pdf_source: {v}` fuera del vocabulario "
                         f"({'|'.join(PDF_SOURCE_OK)}) — se ignora (#296)")
            continue
        out.setdefault(k, v)
    return out


def extra_core_scope(meta: dict, *, entry: str = "?") -> dict:
    """`{bibcode: (alcance, unidad_cita)}` for the `extra_core` entries that declare either (#382):
    what `make_notes` stamps on the ADS stub and `--restamp-alcance` re-syncs, the same leg the
    off-ADS lane already had from `sources:`."""
    return {x["bibcode"]: (x.get("alcance"), x.get("unidad_cita"))
            for x in load_extra_core(meta, entry=entry)
            if x.get("alcance") or x.get("unidad_cita")}


def _extra_core_error(entry: str, bibcodes: list, motivo: str) -> str:
    """El mensaje del detector, con la forma nueva ya escrita para pegar."""
    ejemplo = "\n".join(
        f"  - bibcode: {b}\n    via: usuario        # {' | '.join(EXTRA_CORE_VIA)}\n"
        f"    fecha: AAAA-MM-DD\n    motivo: <por qué este paper es core>"
        for b in (bibcodes or ["<bibcode>"]))
    return (f"'{entry}': {motivo}. Forma canónica:\n\nextra_core:\n{ejemplo}\n")


def load_discarded_aliases(meta: dict, *, entry: str = "?") -> list:
    """`aliases_descartados: [{id, motivo}]` — a SIMBAD identifier CONSIDERED AND REJECTED (#252).

    WHY IT EXISTS. The `aliases` rail was the only curation rail with no way to record the NO.
    The #82 check compares what SIMBAD knows against what `stars.yaml` declares, and its own
    message tells you to leave the machine-catalogue identifiers (`Gaia DR3`, `2MASS J`) out — so
    it **instructs you to discard and then reports the discard as debt**, forever.
    Even with the curation done and documented identifier by identifier, they are reported anyway.
    Not a rare case — SIMBAD returns machine-catalogue ids
    for every star — so the category stayed permanently red, and a category that cries wolf stops
    being read: precisely the one whose own text says that a missing alias is a paper that never
    shows up, silently.

    Same contract as its siblings (`--drop`, `no_vista`, `no_sintetizado`): **motive required**,
    versioned, travels in git. And the same HARD FORM as `extra_core` (D-58): a bare scalar and a
    list of strings **abort**, because an identifier without a motive cannot say whether anyone
    looked at it.

    What this field is NOT: a pattern filter. Excluding `Gaia DR3`/`2MASS J` from code would be the
    framework curating for the user, and the real cut depends on the field (a `TYC` can be useful
    in older material). The framework **proposes**, curation **decides and signs**.

    @inv INV-142"""
    return load_map_list(
        meta, "aliases_descartados", ("id", "motivo"), entry=entry, raw=True, exc=SystemExit,
        error=lambda m, ids: _discarded_alias_error(entry, ids, m),
        shape="`aliases_descartados` no acepta un identificador suelto ni una lista de strings: sin "
              "`motivo` no se distingue «lo miré y no sirve» de «no lo miró nadie», que es toda la "
              "información que el campo aporta")


def _discarded_alias_error(entry: str, ids: list, motivo: str) -> str:
    """The detector's message, with the canonical form already written out to paste.  @inv INV-142"""
    ejemplo = "\n".join(
        f"  - id: {i}\n    motivo: <por qué NO sirve para buscar este sujeto>"
        for i in (ids or ["<identificador de SIMBAD>"]))
    return (f"'{entry}': {motivo}. Forma canónica:\n\naliases_descartados:\n{ejemplo}\n")


# ── #188 · `vistas[]`: extraction is a reading WITH A LENS ───────────────────────────────────────
#
# The extraction prompt never asks "what does this paper say?" but "what does it say ABOUT {name}?",
# with the greps built from that subject's aliases and the bullets branched by subject type (#76).
# The note, though, is ONE per bibcode with a single `## Extracción (LLM)` and no scope — so a note
# that says nothing about an axis is indistinguishable from "somebody looked and there is nothing".
# That is the same false clean D-34 chases in hypotheses (*"no evidence" is not "no evidence
# exists"*) and the one `discover`'s coverage report solves by telling "ran with N" from "DID NOT
# RUN" — and a paper claimed by 2+ subjects is the frequent case, not the exception.
#
# `vistas[]` are READINGS; `stars` / `thesis_links` / `methods` stay CLAIMS (`make_notes` merges
# those add-only without reading anything). Only the extraction writes a view — never the retro-link.
VISTA_TIPOS = ("star", "theme")
# De QUÉ documento se construyó la vista (#207). Vocabulario cerrado: leyendo el PDF (el caso normal
# desde #205) o sólo el abstract, que es lo único que queda cuando el PDF no se pudo conseguir.
# Ausente = **no consta**, igual que `fecha`: no se rellena, porque un `pdf` inventado sería peor
# que el silencio. Una vista `abstract` es legítima y declarada; lo que el lint pide es el PDF.
VISTA_FUENTES = ("pdf", "abstract")

#: #213 · vocabulario CERRADO de las salvedades ESTRUCTURADAS — las que hacen una afirmación
#: **decidible sobre un archivo**, o sea las que un script chequea y ningún LLM tiene que juzgar.
#: Existe porque una salvedad inventada no la miraba nadie: `verify-citations` descompone la nota en
#: pares (afirmación, `[[bibcode]]`) y una salvedad del tipo *«el `.txt` perdió este símbolo»* no
#: lleva bibcode —es una afirmación sobre el ARTEFACTO, no sobre el paper— así que se cae del
#: fan-out por construcción: una degradación del `.txt` inventada por el extractor no la ve nadie.
#: ⚠ Cerrado y chico a propósito: lo que no es decidible por un script no entra acá — se escribe
#: como salvedad de prosa y la nota la marca **NO VERIFICADA**, que es la otra mitad del arreglo.
#: #453 · la marca con la que el cosechador publica una salvedad YA ESTRUCTURADA cuyo chequeo no
#: pudo correr (D-43). La escribe `harvest_views.split_salvedades` y la lee el lint para NO contarla
#: como deuda: estructurarla es exactamente lo que la categoría pide, y listarla igual deja un
#: backlog que ninguna acción cierra.
NO_EVALUABLE_MARCA = "(no evaluable:"

SALVEDAD_TIPOS = {
    "txt_pierde": "cadena",      # el `.txt` NO contiene `cadena` (la fuente sí): un grep lo decide
    "pdf_paginas": "n",          # el PDF tiene `n` páginas: lo decide el propio PDF
    # #452 · QUÉ DOCUMENTO se leyó (`documento`, vocabulario de `PDF_SOURCE_OK`, #296), con
    # `bibcode` opcional cuando la salvedad habla del PDF de OTRA fuente. Lo deciden los tres
    # testigos de `doc_on_disk`, así que es la más decidible que escribe el extractor — y era la
    # única que quedaba en prosa libre: sobre prosa, el detector de #449 tiene que ADIVINAR de
    # quién habla la oración. Estructurada,
    # el bibcode va adentro y no hay nada que adivinar.
    "pdf_leido": "documento",
    # #497 · la CUARTA clase de artefacto sobre el que un extractor escribe salvedades: la bóveda
    # misma (`literal` + `presente: bool`). Es la MÁS decidible de las cuatro —el archivo está a un
    # `grep`— y era la única que ningún chequeo miraba: `verify-citations` la saltea por
    # construcción (no lleva `[[bibcode]]`), el gate de citas también (no es una cita de la fuente)
    # y `check_salvedad` sólo evaluaba los tres de arriba. ⛔ Y envejece por construcción, que es lo
    # que la distingue: el extractor anota «la nota todavía publica X» PORQUE X está mal, la
    # operación siguiente lo arregla, y la extracción es inmutable y versionada (#311) — así que la
    # nota queda estampando para siempre una afirmación falsa SOBRE SÍ MISMA.
    "nota_estado": "literal",
}

#: #456 · el SEGUNDO eje de `pdf_leido`, opcional: de qué documento se construyó la VISTA. No lo
#: decide el disco —lo declara la lectura— y su testigo es la firma del reemplazo
#: (`pdf_reemplazo.sha_anterior`/`fecha`, #441). Existe porque en un PDF reemplazado las dos cosas
#: NO coinciden y entonces el tipo de una sola pregunta no tiene valor correcto: el campo diría
#: `publisher` (lo que hay en disco) y la evidencia dice *preprint* (lo que se leyó). Las dos mitades son ciertas sobre cosas distintas.
SALVEDAD_CAMPO_LEIDO = "leido"


class VistasError(RuntimeError):
    """Raised by `load_vistas` on a malformed `vistas[]`.

    NOT a `SystemExit`, unlike `load_extra_core`'s abort, and the difference is the caller: that one
    lives in config and is read by a CLI script, so dying is the whole point. `vistas[]` lives in a
    note's frontmatter and its main reader is the LINT, which walks every note — one broken note has
    to be REPORTED, not take the run down with it. `SystemExit` does not inherit from `Exception`,
    so an `except Exception` around the walk would not even catch it."""


def vista_fecha_str(vista: dict) -> dict:
    """The view with `fecha` (and `previa.fecha`) as an ISO **string** (#481).

    YAML parses an unquoted `fecha: 2026-08-30` as a `date`, and every writer that round-trips the
    block through `yaml.safe_dump` keeps it unquoted, so any `== '2026-08-30'` (the offline lens diff, D-49) left it out. ONE normaliser, applied by the
    reader (`load_vistas`) and by the writer (`harvest_views.upsert_view`)."""
    out = dict(vista)
    if isinstance(out.get("previa"), dict):
        out["previa"] = dict(out["previa"])
    for m in (out, out.get("previa")):
        if isinstance(m, dict) and isinstance(m.get("fecha"), (_dt.date, _dt.datetime)):
            m["fecha"] = m["fecha"].isoformat()
    return out


def load_vistas(meta: dict, *, entry: str = "?") -> list:
    """`vistas` in canonical form: a list of maps `{sujeto, tipo[, fecha, txt, lente]}`.

    Hard form with a detector, same rule and same reason as `extra_core` (D-58, R-2): `vistas:
    [eps Eridani]` would be the very claim↔reading conflation this field exists to end, only under a
    new name. `sujeto` and `tipo` are required — without both, the entry does not say from which
    lens the paper was read; `fecha`, `txt` and `lente` are optional and are NOT filled in, because
    absence means "not stated" and an invented `None` would read like a `null` the migrator declared
    on purpose.

    `tipo` is declared, not derived (user's call, 2026-08-27): it duplicates what
    `stars.yaml`/`themes.yaml` already know, and that is accepted so the lint can catch the typo —
    the same trade every other closed vocabulary of this schema makes.

    `fuente` (#207) says WHAT the view was built from: the PDF, or only the abstract when no PDF
    could be obtained. Optional like `fecha` — absent means *not stated* — but closed when present.
    Without it a view written from eight lines of abstract is indistinguishable from one written
    reading the paper, which is D-34's false clean applied to reading; and the abstract is precisely
    where the source overclaims (generalization bias), so it has to be visible.

    Returns fresh dicts (`sujeto`/`tipo` stripped, `lente` listified); never mutates `meta`."""
    v = meta.get("vistas")
    if v is None:
        return []
    if not isinstance(v, list) or any(not isinstance(x, dict) for x in v):
        sueltos = [v] if isinstance(v, str) else [x for x in as_list(v) if isinstance(x, str)]
        raise VistasError(_vistas_error(
            entry, sueltos,
            "`vistas` no acepta un sujeto suelto ni una lista de strings: sin `tipo` la entrada no "
            "dice desde qué lente se leyó el paper, que es todo lo que este campo declara"))
    out = []
    for x in v:
        sujeto, tipo = str(x.get("sujeto") or "").strip(), str(x.get("tipo") or "").strip()
        faltan = [k for k, val in (("sujeto", sujeto), ("tipo", tipo)) if not val]
        if faltan:
            raise VistasError(_vistas_error(entry, [sujeto or "<sujeto>"],
                                            f"a una entrada de `vistas` le falta {', '.join(faltan)}"))
        if tipo not in VISTA_TIPOS:
            raise VistasError(_vistas_error(
                entry, [sujeto],
                f"`tipo: {tipo}` no está en el vocabulario ({' | '.join(VISTA_TIPOS)})"))
        # `fuente` es OPCIONAL (ausente = no consta) pero, si está, cerrada: un typo la dejaría muda
        # justo para la pregunta que existe para contestar —¿esta vista salió del paper o de ocho
        # líneas de abstract?—, que es la distinción que #207 vino a hacer visible.
        #  @inv INV-138
        if (fuente := str(x.get("fuente") or "").strip()) and fuente not in VISTA_FUENTES:
            raise VistasError(_vistas_error(
                entry, [sujeto],
                f"`fuente: {fuente}` no está en el vocabulario ({' | '.join(VISTA_FUENTES)})"))
        # #239 — `enfasis` OPCIONAL: la segunda lectura del mismo sujeto con otra lente. Sin él,
        # `vistas[]` se indexa por sujeto a secas y la segunda lectura no tiene dónde ir — peor, el
        # cosechador PISABA la anterior en silencio. Ausente = la lectura por default del sujeto.
        enfasis = str(x.get("enfasis") or "").strip()
        nueva = vista_fecha_str(dict(x, sujeto=sujeto, tipo=tipo))
        if enfasis:
            nueva["enfasis"] = enfasis
        elif "enfasis" in nueva:
            # presente y vacío es «no consta», no una lente distinta: se saca para que la CLAVE de
            # las dos formas coincida y no convivan dos entradas que son la misma lectura.
            nueva.pop("enfasis")
        if "lente" in nueva:
            # NOT `as_list`: that one drops a scalar to `[]`, and a `lente: rv` written by hand
            # would vanish in silence — the informational field would then read as "no lens
            # recorded", which is the failure this whole issue is about.
            lente = nueva["lente"]
            nueva["lente"] = lente if isinstance(lente, list) else ([] if lente in (None, "") else [lente])
        out.append(nueva)
    return out


def alias_bibcodes() -> set:
    """Bibcodes some note declares as an ALIAS of itself in `versions[]` (D-19).

    The preprint and the published paper are two bibcodes for the **same work**: there is one
    canonical note and the old bibcodes live in `versions[]`. Nothing told the fetchers, so after a
    `--rename-paper` the next run of the chain **re-downloaded the preprint under its old bibcode** —
    a byte-identical copy of a PDF already on disk, which the lint then reports as a hanging
    artefact **for ever** (it has no note, and it cannot have one: #229 blocks the second note).

    ⚠ A bibcode that HAS its own note is not returned: that case is the blocking one of #229 and
    must not be silently skipped by a fetcher."""
    if not PAPERS.exists():
        return set()
    stems = {f.stem for f in note_paths(PAPERS)}
    out = set()
    for f in note_paths(PAPERS):
        try:
            fm = split_fm(f.read_text(encoding="utf-8")) or {}
        except OSError:
            continue
        out |= version_bibcodes(fm) - stems
    return out


def version_bibcodes(fm: dict) -> set:
    """The alias bibcodes one note lists in `versions[]` (D-19). An entry is a map `{bibcode, …}`, or
    a bare string (INV-53): reading only one of the two forms loses the alias in silence."""
    bibs = {str((v.get("bibcode") if isinstance(v, dict) else v) or "").strip()
            for v in as_list(as_map(fm).get("versions"))}
    return bibs - {""}


def vista_key(vista: dict) -> tuple:
    """The identity of a view: `(sujeto, enfasis)` (#239).

    A paper read twice for the same subject **with a different lens** is two readings, not one: the
    second used to have nowhere to go, and the harvester overwrote the first in silence. The
    emphasis defaults to `""`, so a view without one keeps the identity it always had."""
    return (str((vista or {}).get("sujeto") or "").strip(),
            str((vista or {}).get("enfasis") or "").strip())


def load_no_vista(meta: dict, *, entry: str = "?") -> list:
    """`no_vista` in canonical form: a list of maps `{sujeto, motivo}`.

    The escape hatch for a subject that claims the paper and was never read from: the view of a
    subject that only feeds a roll-up is OPTIONAL — what it cannot be is SILENT. Same rule and same
    argument as `no_sintetizado` (#75) and the triage's `--reason`: no curating in silence.

    Per subject, not the bare `no_vista: <motivo>` of the issue: a paper three subjects claim gets
    skipped for a different reason in each, and a hatch without a subject would exempt all three.
    `motivo` is required — a hatch that turns the finding off and leaves nothing in its place is
    exactly what `--reason` exists to prevent.

    ⛔ #256 — this field was parsed and its result consumed by nobody: the lint read it inside the
    `reclamos - declaradas` branch, which the stub seeding of #188 leaves ALWAYS empty (one
    `vistas[]` entry per claim), so no note could reach it. The hatch
    now decides over the DATELESS view, which is where a pending claim actually lives.

    @inv INV-145"""
    out = load_map_list(
        meta, "no_vista", ("sujeto", "motivo"), entry=entry,
        error=lambda m, _: _no_vista_error(entry, m),
        shape="`no_vista` no acepta un motivo suelto ni una lista de strings: sin `sujeto` la "
              "escotilla no dice de QUÉ reclamo se declara, y en un paper compartido eximiría a todos")
    # #581 — `no_vista` says the subject was NOT read; a DATED view of the same subject says it was.
    # The two together are a form error, not two facts: the dateless stub entry is the designed
    # companion of the hatch (#256), the dated one contradicts it. The harvester drops the hatch
    # when it stamps the reading (`harvest_views.upsert_view`), so this only catches a hand edit.
    leidos = read_subjects(meta)
    if (ambos := sorted(leidos & {x["sujeto"] for x in out})):
        raise VistasError(_no_vista_error(
            entry, f"`no_vista` declara sin leer a {', '.join(ambos)} y `vistas[]` tiene una "
                   f"lectura FECHADA del mismo sujeto: si se leyó, sacá la entrada de `no_vista`; "
                   f"si no, la `fecha` afirma una lectura que no ocurrió"))
    return out


def load_no_sintetizado(meta: dict, *, entry: str = "?") -> list:
    """`no_sintetizado: [{sujeto, motivo}]` — the paper extracted and deliberately not synthesised,
    PER SUBJECT (#553). Same form and reason as `no_vista`: the hatch belongs to the pair (paper,
    subject), and the scalar of #75 let the motive one subject wrote («HD 40307 is a row…») rule
    over every other subject sharing the paper.

    ⛔ No tolerant reader: the scalar raises and the lint blocks it (`fm_broken`)."""
    return load_map_list(
        meta, "no_sintetizado", ("sujeto", "motivo"), entry=entry,
        error=lambda m, _: f"'{entry}': {m} (#553)",
        shape=f"`no_sintetizado` es una lista de `{{sujeto, motivo}}`: el motivo suelto no dice para "
              f"QUÉ sujeto vale, y en un paper compartido eximía a todos → reescribila como "
              f"`[{{sujeto, motivo}}]`, una entrada por sujeto")


def load_cola_tema(meta: dict, *, entry: str = "?") -> list:
    """`cola_tema: [{tema, fecha, motivo}]` — the pair (paper, theme) left PENDING in that theme's
    synthesis, declared and dated (#558). The other destination of a paper that reaches a theme
    through a star's ingest is `no_sintetizado` (does not contribute); nothing stays undecided.

    Same hard form as `no_vista`: without the date the queue cannot age, and without the motive
    it is the silent debt this exists to end."""
    return load_map_list(meta, "cola_tema", ("tema", "fecha", "motivo"), entry=entry,
                         error=lambda m, _: f"'{entry}': {m} (#558)",
                         shape="`cola_tema` es una lista de `{tema, fecha, motivo}`")


def no_sintetizado_subjects(meta: dict, *, entry: str = "?") -> set:
    """The subjects `no_sintetizado` declares, read by its loader (#700): ONE answer for the roll-up,
    the lint and the harvester's proposals, which read the field by hand and disagreed on an entry
    without `motivo`. Malformed → `set()`: the chain goes on and the lint reports the field."""
    try:
        return {v["sujeto"] for v in load_no_sintetizado(meta, entry=entry)}
    except VistasError:
        return set()


def cola_tema_subjects(meta: dict, *, entry: str = "?") -> set:
    """The themes `cola_tema` queues the paper for — same contract as `no_sintetizado_subjects`."""
    try:
        return {v["tema"] for v in load_cola_tema(meta, entry=entry)}
    except VistasError:
        return set()


def load_reviewed_second_hand(meta: dict, *, entry: str = "?") -> list:
    """`segunda_mano_revisada: [{ref, que, motivo}]` — a second-hand crossing REVIEWED AND REJECTED.

    WHY IT EXISTS (#433). The second-hand detector (#279/#350) is recall-only on purpose, and that
    was fine until someone read a whole category one by one: numeric collisions —the block does
    not take its value from anybody— leave **nothing anyone can write to close them**, and the note
    had no way to record that someone had checked. A category that cannot reach zero measures the
    firing
    rate of the detector, not the debt of the vault, and the first time it cries wolf the whole
    category stops being read.

    Same contract as its six siblings (`--drop`/`--drop-core`/`--drop-source` with `--reason`,
    `no_vista`, `no_sintetizado`, `aliases_descartados`): **motive required**, versioned, travels in
    git, and the lint lists it in its OWN category (*«considerado y rechazado: visible, no es
    deuda»*), never mixed with real debt (AUD-207). Same HARD FORM as `extra_core` (D-58): a bare
    scalar and a list of strings abort.

    The identity of a declaration is the pair **`(ref, que)`** — the bibcode whose view marked the
    value plus the row's *qué* — and NOT the anchor of the block. An anchor hashes a block, so it
    would expire on any reflow (D-4) and the signature would have to be renewed for a review that
    is still valid; that pair is stable under editing and is exactly what the finding names.
    It is scoped to the note that declares it: the same crossing in another note is another review.

    @inv INV-142"""
    return load_map_list(
        meta, "segunda_mano_revisada", ("ref", "que", "motivo"), entry=entry,
        error=lambda m, _: _reviewed_second_hand_error(entry, m),
        shape="`segunda_mano_revisada` no acepta un motivo suelto ni una lista de strings: sin `ref` "
              "y `que` la escotilla no dice QUÉ cruce se revisó, y apagaría todos los de la nota")


def load_verified_second_hand(meta: dict, *, entry: str = "?") -> list:
    """`segunda_mano_verificada: [{ref, que, valor, localizador, motivo}]` — a second-hand value CONFIRMED in
    the PDF of its owner B (#591).

    `proposals.unconfirmed_second_hand` (#590) proposes *open B's PDF* for every value whose number
    B's `.txt` does not show, and the silence does not accuse: the `.txt` loses tables-as-image, B
    may give the value in another unit (3846 d for A's 10.5 yr), the owner may be a calibration.
    Without a place to sign the check, the row came back on every run — the shape of #435, where
    permanent proposals made the category stop being read.

    Sibling of `segunda_mano_revisada` (#433): identity `(ref, que)` matched by
    `reviewed_second_hand`, scoped to the note of A, HARD FORM (D-58). `localizador` is required
    because the signature claims B says it: it has to say WHERE (#205: the page seen).

    ⛔ The signature covers a STATE (INV-167, #608): `valor` keeps the row's value as it was signed
    (like `metadata_revisada` keeps `declarado`/`catalogo`, #463) and `proposals` compares it — if
    A's value changes, the row comes back. Optional at load so an older signature does not break the
    note: without it the row comes back as «re-firmá» instead of staying silent."""
    forma = (f"'{entry}': {{}}. Forma canónica:\n\nsegunda_mano_verificada:\n"
             f"  - ref: <el bibcode de B, el dueño del valor>\n"
             f"    que: <el `qué` de la fila, como lo imprime proposals.py>\n"
             f"    valor: <el valor de la fila, como lo imprime proposals.py>\n"
             f"    localizador: <dónde lo dice B: p. 14, Tabla 2>\n"
             f"    motivo: <qué se vio: «3846 d = 10.53 yr»>\n")
    return load_map_list(
        meta, "segunda_mano_verificada", ("ref", "que", "localizador", "motivo"), entry=entry,
        error=lambda m, _: forma.format(m),
        shape="`segunda_mano_verificada` no acepta un motivo suelto ni una lista de strings: sin "
              "`ref` y `que` no dice QUÉ se verificó")


#: #502 — las WARN cuyo hit decide una PERSONA leyéndolo (regla #0, #408, #406). Las de higiene
#: (objetivo, áreas, Obsidian, PDF ↔ disco) no llevan juicio: se cierran arreglando.
WARN_REVISABLE = ("impl_leaks", "bloque_con_varios_hechos", "costura_unidad",
                  "agregacion_sin_inferencia",                     # #556
                  "autor_ajeno")                                   # #594


def load_reviewed_warn(meta: dict, *, entry: str = "?") -> list:
    # @inv INV-167
    """`warn_revisada: [{categoria, ancla, motivo}]` — a WARN hit REVIEWED AND DISCARDED (#502).

    The sibling of `segunda_mano_revisada` (#433) and `metadata_revisada` (#463) for the three WARN
    that are «reviewed by hand»: without a place to sign the review, the hit somebody read and
    discarded is listed exactly like the one nobody looked at, and the category measures its firing
    rate. ⛔ The identity is `(categoria, ancla)` and the anchor hashes the BLOCK the hit lives in
    (`lib_blocks.warn_anchor`): the signature covers a STATE, so if the prose changes the hit comes
    back — unlike #433, whose `(ref, que)` survives a reflow, here the thing judged IS the prose.
    Same hard form as its siblings (D-58): no motive or a category outside `WARN_REVISABLE` aborts."""
    forma = (f"'{entry}': {{}}. Forma canónica:\n\nwarn_revisada:\n"
             f"  - categoria: <{' | '.join(WARN_REVISABLE)}>\n"
             f"    ancla: <la que el lint imprime al final del hit>\n"
             f"    motivo: <por qué NO es deuda>\n")
    out = load_map_list(
        meta, "warn_revisada", ("categoria", "ancla", "motivo"), entry=entry,
        error=lambda m, _: forma.format(m),
        shape="`warn_revisada` no acepta un motivo suelto ni una lista de strings: sin `categoria` y "
              "`ancla` no dice QUÉ hit se revisó")
    for x in out:
        if x["categoria"] not in WARN_REVISABLE:
            raise VistasError(forma.format(f"`warn_revisada` declara la categoría "
                                           f"`{x['categoria']}`, que no es una WARN de juicio"))
    return out


def _reviewed_second_hand_error(entry: str, motivo: str) -> str:
    """The detector's message, with the canonical form already written out to paste.  @inv INV-142"""
    return (f"'{entry}': {motivo}. Forma canónica:\n\nsegunda_mano_revisada:\n"
            f"  - ref: <el bibcode cuya vista marcó el valor de segunda mano>\n"
            f"    que: <el `qué` de la fila, como lo nombra el hallazgo del lint>\n"
            f"    motivo: <por qué NO es deuda: coincidencia numérica, el bloque no toma ese "
            f"valor, …>\n")


def reviewed_second_hand(declaraciones: list, ref: str, que: str) -> str | None:
    """The motive with which this note declared the crossing `(ref, que)` reviewed, or `None` (#433).

    ⛔ ONE function decides the match, for the same reason `method_key` does: the declaration is
    written by a person copying the finding the lint printed, and that finding **truncates** the
    *qué* (`truncate_claim(_q, 80)`, at a word boundary with a trailing `…` — #481). So the comparison
    is normalised and a declared `que` ending in that `…` matches as a PREFIX (`signed_text_matches`,
    #608: only with the `…`, never any prefix): otherwise the canonical way of signing
    (paste what the report says) would produce a hatch that silently matches nothing, which is the
    #256 failure mode (a field parsed and consumed by nobody).

    The stale declaration is not silence either: the lint reports the one that matches no finding,
    because a hatch that exempts nothing is a claim about the vault that is false.

    @inv INV-142"""
    for d in declaraciones or []:
        if (norm_text(d.get("ref")) == norm_text(ref)
                and signed_text_matches(d.get("que"), que)):
            return str(d.get("motivo") or "").strip()
    return None


def signed_text_matches(declared, actual) -> bool:
    """Does a signed text (`que`, `valor`) still name `actual`? (#433, #481, #608)

    Normalised —whitespace collapsed, casefolded—; equal, or a PREFIX only when the declared text
    ends in the `…` the report's cut leaves (#481): a bare prefix with no floor let a short `que`
    («P») silence every row of its `ref` and never come out orphan (AUD-604). Empty never matches.
    A bare text of exactly `LEGACY_CUT` chars is the pre-#481 cut (`_q[:80]`, no `…`) and still
    matches as a prefix: live signatures carry that cut."""
    d, a = norm_text(declared), norm_text(actual)
    if d.endswith("…") or len(str(declared or "").strip()) == LEGACY_CUT:
        d = d.rstrip("…").rstrip()
        return bool(d) and a.startswith(d)
    return bool(d) and d == a


#: the lint's cut of a second-hand *qué* before #481 (`_q[:80]`, with no `…`)
LEGACY_CUT = 80


def norm_text(t) -> str:
    """A name or signed text as it is compared: whitespace collapsed, casefolded (#433, #608, #697;
    a claimed subject name too, #435/#700)."""
    return " ".join(str(t or "").split()).casefold()


def _no_vista_error(entry: str, motivo: str) -> str:
    return (f"'{entry}': {motivo}. Forma canónica:\n\nno_vista:\n  - sujeto: <el mismo nombre "
            f"que usan stars[]/thesis_links[]>\n    motivo: <por qué este reclamo no se leyó>\n")


def _vistas_error(entry: str, sujetos: list, motivo: str) -> str:
    """The detector's message, with the canonical form already written out to paste."""
    ejemplo = "\n".join(
        f"  - sujeto: {s}\n    tipo: {VISTA_TIPOS[0]}          # {' | '.join(VISTA_TIPOS)}\n"
        f"    fecha: AAAA-MM-DD\n    txt: <slug del .txt que se leyó>\n"
        f"    lente: [<facetas vigentes al leer>]"
        for s in (sujetos or ["<sujeto>"]))
    return (f"'{entry}': {motivo}. Forma canónica:\n\nvistas:\n{ejemplo}\n")


# Costo de leer un paper, en tokens de fulltext. Mediana medida sobre el corpus real (T-3): sirve
# para proyectar el costo del ingest desde el conteo core, que es la otra mitad de la decisión que
# el probe existe para tomar.
TOKENS_POR_PAPER = 24_000


# ── D-1 / INV-76: autoridad por campo del ground-truth ───────────────────────────────────────────
#
# Cada campo del espejo tiene UNA autoridad declarada. Si esa autoridad calla, el campo es `null`
# **aunque la otra tenga el dato** — porque el contrato promete que el frontmatter es la capa
# auditable, y un valor cuya procedencia depende de quién contestó primero no lo es: el consumidor
# no puede distinguirlo de uno con una sola fuente.
#
# `spectral_type` ← SIMBAD porque es su dominio (clasificación espectral curada); el resto ← NEA
# (pscomppars), que es la autoridad del sistema planetario. Hasta 1.27.0 `spectral_type` salía de
# NEA y SIMBAD sólo rellenaba el hueco, sin registrar cuál ganó.
#
# La declaración vive acá y no en cada script porque la comparten tres consumidores
# (`fetch_ground_truth` escribe, `make_notes` la publica en la cabecera de la ficha, `lint` la
# vigila): repetirla es cómo se desincronizan.
# @inv INV-14
AUTORIDAD_CAMPO = {
    "spectral_type": "simbad",
    "teff_K": "nea",
    "dist_pc": "nea",
    "st_rotp_days": "nea",   # clave del JSON; en la ficha es `P_rot_days`
    "mass_msun": "nea",
    "Vmag": "nea",
    "ra_deg": "nea",
    "dec_deg": "nea",
}

# Nombre legible de cada autoridad, para la cabecera de la ficha.
AUTORIDAD_NOMBRE = {"nea": "NASA Exoplanet Archive (pscomppars)", "simbad": "SIMBAD"}

# Cómo se llama cada campo del JSON EN LA FICHA. La cabecera nombra lo que el lector ve en el
# frontmatter, no la clave interna del ground-truth (`st_rotp_days` no aparece en ninguna ficha).
CAMPO_EN_FICHA = {"st_rotp_days": "P_rot_days"}

#: #272 · qué campos del ground-truth el frontmatter de la ficha PUBLICA. La cabecera prometía
#: autoridad NEA sobre cuatro que la nota no tiene dónde mostrar (`Vmag`, `ra_deg`, `dec_deg` y
#: —hasta que entró al schema— `mass_msun`): el consumidor leía la promesa, bajaba al frontmatter y
#: no los encontraba, en la línea que existe justamente para que el artefacto viaje solo.
CAMPO_EN_FRONTMATTER = frozenset({"spectral_type", "teff_K", "dist_pc", "st_rotp_days", "mass_msun"})


def theme_axes(meta) -> list | None:
    """The theme's own reading axes (`ejes:` in themes.yaml), or `None` when it does not declare
    them (#307). `[]` is a DECLARED decision: do not ask for axes.

    ⛔ D-26 made a method theme classify with its **own facet** because the global lens is
    *"actively harmful"* there; #254 then derived the extractor's reading axes from the lens — the
    **global** one. Nobody did the symmetric half, so a statistics theme was asked the axes of an
    astronomy vault: the global axes come back empty outside its astro sources, while the axes the
    theme actually needs are **never asked**, so they come back scattered across
    `aporte` with no key to compare them by. That is #254's own argument one level down: a key the
    view does not carry is indistinguishable from *"somebody looked and there is nothing"*.

    Three states, like the rest of the lens (D-43): absent → the global facets; declared → those;
    declared empty → no axes, on purpose.

    @inv INV-146"""
    m = as_map(meta)
    if "ejes" not in m:
        return None
    v = m.get("ejes")
    if v is None:
        return []
    return [str(e).strip() for e in as_list(v) if str(e).strip()]


def pdf_slug(stem: str, prefiere: str | None = None) -> str | None:
    """Which slug actually holds this paper's PDF, or `None` when no copy exists (#305).

    ⛔ **One resolution, two halves of #207.** The extractor's prompt asked
    `(PDFS / slug / f"{bib}.pdf").exists()` —only the subject's slug— while the harvester's
    `pdf_on_disk` globbed `**/`, and the harvester's docstring says why its criterion is the right
    one: *"is there a PDF of this bibcode under ANY slug? truth of disk"*. So the prompt told the
    extractor *"there is no PDF, declare `fuente: abstract`"* about a paper that IS on disk under
    another slug, and the harvester accepted it because `abstract` is always a legal value: #207
    inverted — instead of catching a degraded reading, the framework produced one.

    It bites exactly the retro-tagged population, which is by definition the paper that was already
    in the corpus under **another** subject — often the founding core, including books whose
    `alcance` says to read by index and cite by page, unreadable from an abstract.

    Declared precedence, same as `artefacto_en_otro_slug`: the preferred slug first (that is where
    the chain put it), then the lexicographically smallest, so the answer does not depend on ingest
    order."""
    return _slug_holding(PDFS, stem, "pdf", prefiere)


def copies(base, stem: str, ext: str) -> list:
    """Every copy of `<stem>.<ext>` under the slugs of `base` (`PDFS`, `FULLTEXT`), sorted by slug."""
    base = Path(base)
    return sorted(base.glob(f"*/{stem}.{ext}")) if base.exists() else []


def _slug_holding(base, stem: str, ext: str, prefiere: str | None) -> str | None:
    """The declared precedence of `pdf_slug`/`txt_slug`: the preferred slug, then the smallest."""
    if prefiere and (Path(base) / prefiere / f"{stem}.{ext}").exists():
        return prefiere
    otros = copies(base, stem, ext)
    return otros[0].parent.name if otros else None


def txt_slug(stem: str, prefiere: str | None = None) -> str | None:
    """Which slug actually holds this paper's `.txt`, or `None` when no copy exists (#405).

    The twin of `pdf_slug`, for the same population and the same reason: #305 fixed the PDF
    resolution across slugs and left the `.txt` resolved under the SUBJECT's slug only, so the
    extraction prompt said «there is no index, no grep to run» about a paper whose `.txt` sat under
    another slug. The
    extractor still reads the PDF (#205), but loses the index it uses to LOCATE, and in a long paper
    that is the difference between grepping a term and walking 30 pages.

    ⛔ Pointing at another slug's copy is safe ONLY because D-18/D-20 already guard it: the lint
    BLOCKS the same bibcode with a different `.txt` between slugs, so whichever copy resolves is
    the same text. Declared precedence, same as `pdf_slug`: the preferred slug first, then the
    lexicographically smallest, so the answer does not depend on ingest order."""
    return _slug_holding(FULLTEXT, stem, "txt", prefiere)


#: #449 · la prosa que afirma QUÉ DOCUMENTO hay en disco. La escribe el extractor casi siempre
#: («El PDF en disco es el PREPRINT de arXiv …, coherente con `pdf_source: eprint`») y es la
#: afirmación más decidible de una nota —tres testigos máquina-legibles— que quedó en prosa libre.
#:
#: ⛔ El ancla es **el documento, no la palabra** (#449, devuelto). `\bdisco\b` suelto decide una
#: población que en una bóveda astro es de dominio —disco de debris, disco delgado/grueso de la
#: Galaxia, disco circunestelar— y `publicad[oa]` pelado es ubicuo en prosa científica («valores
#: publicados», «su disco ya estaba publicado»). El cruce de las dos no dice nada sobre qué archivo
#: hay en disco. Lo que
#: distingue a los verdaderos es que la frase **predica sobre el archivo**: un sustantivo de
#: documento, `en disco`, y una cópula. «(en disco desde el 2026-09-12)» no la tiene.
_DOC_NOMBRE = r"(?:pdf|documento|copia|archivo|fuente|versi[oó]n)"
_DOC_EN_DISCO_RE = re.compile(
    # el documento, pegado al disco: «el PDF (que está) en disco …»
    r"(?i)\b" + _DOC_NOMBRE + r"\s+(?:que\s+(?:est[aá]|hay|tenemos)\s+)?en\s+disco\b"
    # o separado, pero PREDICANDO: «la copia … en disco es …»
    r"|\b" + _DOC_NOMBRE + r"\b[^.\n;,]{0,40}?\ben\s+disco\b[^.\n;,]{0,15}?"
    r"\b(?:es|son|sigue\s+siendo|fue|era)\b"
    r"|\ben\s+disco\s+(?:es|hay|tenemos|qued[oó])\s+(?:el|la|un|una)\b")
_NO_PREPRINT_RE = re.compile(r"(?i)\bno\s+(?:es\s+)?(?:el\s+)?(?:pre-?print|e-?print)\b")
_PREPRINT_RE = re.compile(r"(?i)\b(?:pre-?print|e-?print)\b")
_PUBLICADO_RE = re.compile(r"(?i)(?:versi[oó]n\s+publicada|copia\s+del\s+editor|del\s+editor|"
                           r"publicad[oa]|tipografiad[oa])")
#: #452 · la NEGACIÓN del lado *publicado*, que faltaba. Existía sólo `_NO_PREPRINT_RE`, y la
#: asimetría tenía dos efectos opuestos sobre el mismo corpus: **invertía** la salvedad que dice
#: «es la versión de los autores para la web …, NO el tipografiado del editor» (clasificada
#: *publicado*), y **perdía** la forma más común —«es el PREPRINT de arXiv …, no la versión
#: publicada en A&A»—, que nombra las dos y por eso salía ambigua.
_NO_PUBLICADO_RE = re.compile(
    r"(?i)\bno\s+(?:es\s+)?(?:el|la|lo)?\s*(?:versi[oó]n\s+|copia\s+)?"
    r"(?:publicad[oa]|tipografiad[oa]|del\s+editor)(?:\s+del\s+editor)?"
    r"(?:\s+(?:en|de)\s+[\wÁÉÍÓÚÑáéíóúñ&.]+)?")
#: #452 · el tercer documento que una salvedad nombra y `pdf_source` ya sabe decir: `web`. Ningún
#: testigo del disco lo decide (un snapshot no lleva marca de arXiv ni firma de reemplazo), así que
#: es **no evaluable** — pero clasificarlo como *publicado* era peor: invertía la salvedad.
_WEB_RE = re.compile(
    r"(?i)(?:manuscrito\s+(?:del?|de\s+l[oa]s)\s+autor(?:es)?|"
    r"versi[oó]n\s+(?:de\s+l[oa]s\s+autor(?:es)?|(?:de(?:l)?\s+autor(?:es)?)|para\s+la\s+web)|"
    r"author(?:\u2019s|\'s)?\s+manuscript)")
#: #452 · la CLÁUSULA: la clase se decide sobre la oración que el ancla matcheó, no sobre el bloque.
#: El bloque sigue siendo la unidad de la **negación vecina** (#224) —por eso se une antes de
#: partir: un hard-wrap no es un límite de oración—, pero no del vocabulario: la clase de una
#: salvedad la decidía una mención lejana, sobre una cláusula que dice literalmente lo contrario.
#: #643 — the dot of an abbreviation is not a sentence end: «SIAM J. Math. Data Sci. 2023» was cut
#: at «J.» and the tail of the proposed `evidencia` became a loose caveat. A `;` always closes; a
#: dot does not after a capitalised token of ≤4 letters, nor when what follows is a lowercase
#: letter, a digit or `(` («pp. 4», «Statist. 2020», an author list before its year).
_CLAUSULA_SEP = re.compile(r"(?<=;)\s+|(?<=\.)(?<!\b[A-Z]\.)(?<!\b[A-Z][a-z]\.)"
                           r"(?<!\b[A-Z][a-z]{2}\.)(?<!\b[A-Z][a-z]{3}\.)\s+(?![a-z0-9(])")


def _clause_class(clausula: str) -> str | None:
    """`«preprint» | «publicado» | «web» | None` for ONE clause (#452).

    ⛔ The negation is applied on BOTH sides; the asymmetry failed twice on the same corpus, in
    opposite directions: with only the preprint half, «it is the authors' web version …,
    NOT the publisher's typeset one» came out *publicado* —the caveat inverted— and the corpus's
    most common shape, «it is the arXiv PREPRINT …, not the version published in A&A», named both
    and was dropped as ambiguous.

    ⚠ `web` is checked first and on purpose: an author's manuscript is neither of the other two, no
    witness on disk decides it (`pdf_source: web` is a snapshot), and calling it *publicado* is how
    the caveat ended up inverted."""
    limpio = _NO_PUBLICADO_RE.sub(" ", _NO_PREPRINT_RE.sub(" ", clausula))
    if _WEB_RE.search(limpio):
        return "web"
    pre, pub = _PREPRINT_RE.search(limpio), _PUBLICADO_RE.search(limpio)
    if pre and pub:
        return None
    return "preprint" if pre else ("publicado" if pub else None)


def deciding_clause(linea: str, clase: str) -> str:
    """The CLAUSE of this line that anchored and produced `clase`, or the line itself (#462).

    ⛔ The screen where something gets signed shows the evidence that produced the decision, not the
    start of the text. `doc_claims_on_disk` emits the LINE, and a caveat's bullet is one long line:
    correct proposals read as contradictory because the clause that decided the class sits far
    after the opening, past where the extract is cut. It is #289
    on another surface: the operator could not tell «the clause decided it» from «the detector got
    it wrong» without opening the JSON.

    Same partition as the classifier (`_CLAUSULA_SEP` + `_clause_class`): a second reader of «which
    clause decided this» is how the two end up disagreeing about what the proposal is based on."""
    for cl in _CLAUSULA_SEP.split(str(linea or "")):
        if _DOC_EN_DISCO_RE.search(cl) and _clause_class(cl) == clase:
            return cl.strip()
    return str(linea or "").strip()


def doc_claims_on_disk(text: str, stem: str = "") -> list:
    """`[(«preprint»|«publicado», the line)]` — every line of the note that asserts WHICH document
    is on disk (#449).

    ⛔ A claim about the FILE carries no `[[bibcode]]`, so `verify-citations` leaves it out by
    construction (#213) and `contrast --validar` looks at quotes, not at prose about the disk. It
    is also the most decidable claim a note makes —`pdf_source`, `pdf_reemplazo` and the arXiv mark
    in the `.txt` are three machine-readable witnesses— and it survived a replacement that changed
    all three, still saying the PDF on disk was the preprint after `replace_pdf` put the
    publisher's copy there.

    ⛔ **Four narrowings, one per false positive the instance showed** — the condition to return
    the first version was literally «it fires on a coherent note»:

    - the **frontmatter** and the `SECCIONES_ESTAMPADAS` are not prose of the vault (#214): the
      worst of the five was a YAML comment, and another lived in a stamped translation;
    - the unit of judgement is the **block, not the line** (#224): a negation hard-wrapped one line
      below used to be invisible, and that is what makes the YAML-comment case decidable;
    - a block naming a `[[bibcode]]` other than this note's is **ambiguous and skipped**: it
      asserts something about ANOTHER paper's PDF, and this function has no notion of whose
      document it is. ⚠ A surname is NOT checked: «is this word the author of another paper?» is
      not decidable from the note, and guessing would trade these false positives for new ones;
    - and the anchor is the document, never the bare word (see `_DOC_EN_DISCO_RE`).

    A negated mention does not count, and a block that ends up naming both versions is ambiguous
    and skipped: over-reporting on a correct note is the worst currency a detector has."""
    span = frontmatter_span(text or "")
    cuerpo = span[1] if span else (text or "")
    propio = (stem or "").strip()
    out = []

    def _cerrar(b: list) -> None:
        """Judge ONE block and emit the lines of it that carry the claim, or nothing."""
        if not b:
            return
        junto = " ".join(b)
        if any(m.strip() != propio for m in LINK_RE.findall(junto)):
            return          # it is about ANOTHER paper's PDF: ambiguous, skipped
        # #452 — el bloque se UNE (el hard-wrap no es un límite de oración: eso es #224) y recién
        # ahí se parte en cláusulas: la clase la decide la que el ancla matcheó.
        clases = {c for cl in _CLAUSULA_SEP.split(junto) if _DOC_EN_DISCO_RE.search(cl)
                  and (c := _clause_class(cl)) is not None}
        if len(clases) != 1:
            return          # ninguna cláusula lo dice, o dos se contradicen: ambigua
        clase = clases.pop()
        out.extend((clase, ln.strip()) for ln in b if _DOC_EN_DISCO_RE.search(ln))

    bloque, dentro = [], False
    for ln in cuerpo.split("\n"):
        if ln.lstrip().startswith("#"):
            _cerrar(bloque); bloque = []
            dentro = stamped_scope(ln, dentro)
            continue
        if not ln.strip():
            _cerrar(bloque); bloque = []
            continue
        if not dentro:
            bloque.append(ln)
    _cerrar(bloque)
    return out


def signed_replacement(fm: dict, stem: str, slug: str | None = None) -> str | None:
    """The `source` that `replace_pdf` SIGNED (`pdf_reemplazo`, #437), if it still describes the
    PDF on disk — else None (#446). The ONE rule for both readers (AUD-433): `make_notes` stamping
    `pdf_source` and `doc_on_disk` deciding which document is on disk.

    The guard is the hash: the signature is trusted only if `pdf_sha` is the sha of the PDF under
    `slug` (or, without one there, of the copy under the smallest slug — `make_notes.best_pdf`'s
    tie-break). A signature over a file that changed again describes nothing on disk. Only the
    LAST entry counts (the list is add-only) and only inside the closed vocabulary (#296)."""
    firmas = [x for x in as_list((fm or {}).get("pdf_reemplazo")) if isinstance(x, dict)]
    src = str(firmas[-1].get("source") or "").strip() if firmas else ""
    sha = str((fm or {}).get("pdf_sha") or "").strip()
    if src not in PDF_SOURCE_OK or not sha:
        return None
    pdf = PDFS / (slug or "") / f"{stem}.pdf"
    if not (slug and pdf.is_file()):
        cands = sorted(PDFS.glob(f"*/{stem}.pdf"), key=lambda p: p.parent.name) if PDFS.exists() else []
        if not cands:
            return None
        pdf = cands[0]
    import lib_blocks                                # lazy: lib_blocks imports this module
    return src if lib_blocks.sha10(pdf.read_bytes()) == sha else None


def doc_on_disk(fm: dict, stem: str) -> tuple:
    """`(«preprint»|«publicado»|None, por qué)` — which document is on disk, by its witnesses (#449).

    Precedence, and it is the one `pdf_source` already declares: the **arXiv mark** in the `.txt`
    (truth of the artefact, #57), then the signature of the replacement (`pdf_reemplazo`, #446),
    then the field. `None` is «nobody can tell», and then there is nothing to contrast.

    ⛔ #645 — the witnesses describe a FILE, so without the file they describe nothing: `pdf_source`
    outlives the PDF on purpose (#230, provenance of the reading that happened), and after a
    `--drop-core` it made `pdf_leido` come out «verified: the published copy is on disk» next to a
    `pdf_paginas` that said «no PDF on disk». A check that cannot run is not evaluable (D-43)."""
    if pdf_slug(stem) is None:
        return None, "no hay PDF en disco"
    for t in sorted(FULLTEXT.glob(f"*/{stem}.txt")) if FULLTEXT.exists() else []:
        if arxiv_stamp(t.read_text(encoding="utf-8", errors="replace")) is not None:
            return "preprint", f"la marca de arXiv está en `{t.parent.name}/{t.name}`"
    firma = signed_replacement(fm, stem)          # AUD-433: sólo si describe el PDF en disco
    if firma in ("publisher", "ads"):
        fecha = as_list(fm.get("pdf_reemplazo"))[-1].get("fecha") or "s/f"
        return "publicado", f"`pdf_reemplazo` firma `{firma}` ({fecha})"
    campo = str((fm or {}).get("pdf_source") or "").strip().lower()
    if campo in ("publisher", "ads"):
        return "publicado", f"`pdf_source: {campo}`"
    if campo == "eprint":
        return "preprint", "`pdf_source: eprint` (sin marca en el `.txt`)"
    return None, "ningún testigo lo dice"


def disk_doc_conflict(text: str, fm: dict, stem: str) -> str | None:
    """The note's prose asserts a document on disk that its witnesses contradict, or `None` (#449).

    The rule —*every claim a note makes about WHICH file is on disk is crossed against the disk*—
    with its one implementation. `replace_pdf` changes the three witnesses and cannot rewrite the
    prose, so this is what keeps the two halves from drifting.

    ⚠ The prose is read FIRST, on purpose: the witnesses cost a `.txt` read per note looking for the
    arXiv mark, and the population that claims anything is small (43 lines in 31 notes of a real
    vault). Asking the disk first duplicated the read that `is_legible`/`source_hash` share and
    `tests/poblada/test_escala.py` caught it — 666 extra reads, 77 % of the lint's cost."""
    # #452 — `web` sale de la clasificación pero NINGÚN testigo del disco lo decide, así que no
    # puede contradecir a nadie: se descuenta antes de cruzar, no se cuenta como desacuerdo.
    dicho = {c for c, _ln in doc_claims_on_disk(text, stem)} - {"web"}
    if not dicho:
        return None
    disco, porque = doc_on_disk(fm, stem)
    if disco is None or disco in dicho:
        return None
    return (f"la prosa dice que el PDF en disco es el **{'/'.join(sorted(dicho))}** y los testigos "
            f"dicen **{disco}** ({porque}) — corregí la mitad equivocada: la salvedad conserva el "
            f"hecho verdadero («esta vista se leyó del …») y el campo se arregla con "
            f"`replace_pdf.py {shlex.quote(stem)} --backfill --source <{'|'.join(PDF_SOURCE_OK)}> "
            f"--reason \"<motivo>\"` (AUD-447: sin los dos obligatorios argparse la rechaza) o "
            f"`extract_fulltext.py <slug> --bibcode {shlex.quote(stem)}`. "
            f"⛔ Y emitila ESTRUCTURADA (#452): `{{tipo: pdf_leido, documento: …}}` en las "
            f"`salvedades` de la extracción — en prosa este detector tiene que adivinar de quién "
            f"habla la oración, y ése es su modo de falla medido")


def bibcode_slugs(stem: str) -> dict:
    """The slugs holding this paper's artefacts, by artefact: `{"pdf": {slugs}, "txt": {slugs}}` (#448).

    ⛔ The two sets are NOT the same set, and every writer that acts on «the copies of a bibcode»
    has to take the UNION: D-18 brings the `.txt` to the subject's slug WITHOUT the PDF, so a
    paper can have its PDF under one slug and its `.txt` under two. `replace_pdf` enumerated the
    slugs from the PDFs and re-extracted only there, leaving the other `.txt` describing the
    preprint while the PDF described the published copy — the exact invariant D-18/D-20 makes
    BLOCKING, produced by the command that exists to close that backlog. `pdf_slug`/`txt_slug`/`best_pdf` resolve ONE copy for READING and
    are right to; this is the enumeration for WRITING."""
    return {"pdf": ({c.parent.name for c in PDFS.glob(f"*/{stem}.pdf")} if PDFS.exists() else set()),
            "txt": ({c.parent.name for c in FULLTEXT.glob(f"*/{stem}.txt")} if FULLTEXT.exists()
                    else set())}


def artefacto_en_otro_slug(base: Path, slug: str, stem: str, sufijo: str):
    """El mismo artefacto (`<stem><sufijo>`) ya bajado bajo OTRO slug, o `None` (D-18).

    Un paper relevante para dos sujetos se bajaba dos veces. El archivo es idéntico (mismo bibcode), y la red es a la vez el recurso caro y el que
    puede fallar: re-bajarlo no agrega nada y agrega un modo de falla. Se devuelve la ruta para
    que el llamador copie (no symlink: `raw/` viaja en git-lfs y un enlace roto es peor que una
    copia).

    Determinista: si hay varias, gana la primera en orden alfabético de slug.

    ⛔ AUD-161 — un PDF se valida por su **magic `%PDF`** antes de proponerlo. Los dos fetchers
    copiaban lo que hubiera bajo el otro slug sin mirarlo, así que un archivo truncado por un corte
    —el caso exacto que `--force` existe para reparar— se **propagaba** al slug nuevo y encima
    salía de `pendientes`: el paper quedaba "bajado" con un PDF que no se puede abrir, y la verdad
    de disco (que es la regla del framework acá) pasaba a mentir en dos lugares en vez de uno."""
    for candidato in sorted(base.glob(f"*/{stem}{sufijo}")):
        if candidato.parent.name == slug:
            continue
        if sufijo == ".pdf":
            try:
                if not candidato.open("rb").read(5).startswith(b"%PDF"):
                    print_seguro(f"  ⚠ {candidato} no empieza con `%PDF` (¿truncado?) — NO lo copio "
                                 f"a `{slug}`: propagar un PDF roto lo deja 'bajado' y sin abrir",
                                 file=sys.stderr)
                    continue
            except OSError:
                continue
        return candidato
    return None


def load_extraccion(slug: str) -> dict:
    """Qué declaró el ingest sobre lo que leyó (D-13/D-14): `{subconjunto, criterio, fecha}`."""
    return as_map(load_registro(slug).get("extraccion"))


def save_extraccion(slug: str, *, subconjunto: bool, criterio: str) -> None:
    """Declara.  @inv INV-83 que este ingest leyó (o no) todos los core, y con qué criterio recortó.

    El contrato dice que el ingest lee **todos** los core; la reconciliación anticipa que el
    subconjunto va a ser el caso normal (≈6M tokens por estrella si no). Lo que no puede pasar es
    que el recorte sea **invisible**: la ficha se presenta como snapshot del universo, y un lector
    no tiene forma de saber que se sintetizó desde 8 de 42 papers. El criterio declarado es la
    pieza que más se va a leer — por eso es texto libre y obligatorio, no un booleano."""
    data = load_registro(slug)
    data.setdefault("slug", slug)
    data["extraccion"] = {"subconjunto": bool(subconjunto), "criterio": criterio,
                          "fecha": _dt.date.today().isoformat()}
    save_registro(slug, data)


def save_sintesis(slug: str, *, n_papers: int | None = None, nota: str = "") -> None:
    """Declara CUÁNDO se sintetizó el sujeto — la tercera fecha de INV-82.  @inv INV-82

    El contrato promete tres fechas distinguibles (búsqueda, síntesis, verificación) que pueden
    divergir **sin que ninguna mienta**, y había dos: la de búsqueda la escribe `query_ads` y la de
    verificación sale del encabezado del bloque de citas, pero **la síntesis no dejaba rastro**. El
    efecto es el que INV-82 existe para impedir: refrescar el corpus movía la fecha de búsqueda y la
    ficha se leía como re-sintetizada, cuando la prosa era la de tres meses atrás.

    No se puede derivar: `git` da la fecha del último toque al ARCHIVO (una cirugía de cabecera
    cuenta igual que reescribir el resumen) y fuera de un repo no da nada. Así que se **declara**,
    como el recorte de lectura — mismo canal (`triage.py --sintesis`) y mismo criterio: lo que la
    máquina no puede medir, alguien lo dice y queda versionado."""
    data = load_registro(slug)
    data.setdefault("slug", slug)
    entrada = {"fecha": _dt.date.today().isoformat(), "version": ALMAGESTO_VERSION}
    if n_papers is not None:
        entrada["n_papers"] = int(n_papers)
    if nota:
        entrada["nota"] = nota
    data["sintesis"] = entrada
    save_registro(slug, data)


def anular_decision(slug: str, clave: str, *, por: str, carril: str = "chaining") -> bool:
    """Anula un descarte que se está revirtiendo, preservando el juicio viejo adentro (D-52).

    El problema que cierra: al re-aceptar un bibcode que estaba descartado —agregándolo a
    `extra_core`, o volviendo a declarar la fuente en `sources:`— la decisión vieja **se quedaba
    ahí contradiciendo lo que se hizo**. El registro decía "descartado por ruido" sobre un paper
    que está ingestado, y el consumidor no tiene forma de saber cuál de las dos afirmaciones vale.
    `query_ads` sólo lo salteaba y `ingest_theme` sólo avisaba: ninguno tocaba el registro.

    Anular no es borrar. El motivo viejo queda en `previa`, porque es exactamente el dato **no
    regenerable** que #51 existe para conservar: por qué alguien miró ese paper y dijo que no. La
    entrada nueva agrega quién la revirtió y cuándo.

    Respeta los dos carriles (#51 chaining, #81 fuente declarada): anular un descarte de fuente
    declarada no toca el del chaining con la misma clave. Devuelve `True` si anuló algo."""
    decisiones = load_decisiones(slug)
    d = decisiones.get(clave)
    if not d or d.get("decision") != DESCARTADO or not es_del_carril(d, carril):
        return False
    decisiones[clave] = {
        "decision": ANULADA,
        "fecha": _dt.date.today().isoformat(),
        "anulada_por": por,
        "origen": d.get("origen") or "chaining",
        "previa": dict(d),
    }
    save_decisiones(slug, decisiones)
    return True


def save_decisiones(slug: str, decisiones: dict) -> None:
    """Persiste las decisiones preservando `busqueda` (la escribe query_ads, no el triage).

    Rehúsa un `decision` fuera de `DECISIONES` (#636): el typo no llega al registro."""
    for clave, d in decisiones.items():
        if isinstance(d, dict) and d.get("decision") not in DECISIONES:
            raise ValueError(f"decisión `{clave}`: `decision: {d.get('decision')}` fuera del "
                             f"vocabulario ({' | '.join(DECISIONES)})")
    data = load_registro(slug)
    data.setdefault("slug", slug)
    data["decisiones"] = decisiones
    save_registro(slug, data)


def pending_candidates(slug: str, data: dict | None) -> list:
    """The `candidates` of an `ads.json` that nobody has decided yet (#712) — THE triage-pending filter.

    `--drop` writes the registro and leaves `ads.json` as the last run wrote it, so its raw list keeps
    showing what is already decided. An `anulada` decision (D-52) is pending again."""
    dec = load_decisiones(slug)
    return [c for c in as_list(as_map(data).get("candidates")) if isinstance(c, dict)
            and as_map(dec.get(c.get("bibcode"))).get("decision") not in (DESCARTADO, _ACEPTADO)]


def refresh_pending_count(slug: str) -> None:
    """Bring `n_candidates` of the last search up to date after a triage (#712): the note's header, the
    lint without `build/` and `prisma` publish that number, and it stayed at what the run found."""
    data, ads = load_registro(slug), load_ads(slug)
    ultima = next((b for b in reversed(as_list(data.get("busquedas"))) if isinstance(b, dict)), None)
    if ads is not None and ultima is not None and "n_candidates" in ultima:
        ultima["n_candidates"] = len(pending_candidates(slug, ads))
        save_registro(slug, data)


def load_busquedas(slug: str) -> list:
    """Las búsquedas del sujeto, en orden cronológico de corrida (D-28).  @inv INV-89

    Lector ESTRICTO: sólo entiende `busquedas: []` (INV-13)."""
    return [b for b in as_list(load_registro(slug).get("busquedas")) if isinstance(b, dict)]


def universo_acumulado(slug: str) -> int:
    """Cuántos papers distintos vio el sujeto en TODAS sus búsquedas — unión, no suma (INV-89).

    Sumar los `n_total` cuenta dos veces los papers que ya estaban: con dos corridas solapadas de 3
    papers cada una que comparten 2, la suma dice 6 y la verdad es 4. Cuando una entrada trae
    `bibcodes` la unión es exacta; si alguna no los trae (registro viejo, o una corrida que no los
    guardó) esa entrada sólo puede aportar **cardinalidad**, y ahí se toma el MÁXIMO: es la cota
    inferior honesta del universo. Nunca la suma."""
    vistos: set = set()
    tope = 0
    for b in load_busquedas(slug):
        bibs = as_list(b.get("bibcodes"))
        if bibs:
            vistos.update(bibs)
        tope = max(tope, int(b.get("n_total") or 0))
    return max(len(vistos), tope)


def registro_universe(slug: str, meta: dict) -> tuple[set, bool]:
    """Every key a curation record of this subject covers (#582): the bibcodes of all its searches
    (D-28) ∪ `extra_core` ∪ the `sources:` keys (raw and as note stem) ∪ the keys of `decisiones`.

    A paper outside this set entered the subject's roll-up by retro-link (`stars`/`thesis_links`
    add-only) and has no decision on record — #111/INV-24 promise one. `(keys, complete)`:
    `complete` is False when a search with papers did not store its `bibcodes`, so a paper outside
    `keys` may still be covered — the caller declares that case not evaluated (D-43), never a hit."""
    out: set = set()
    completo = True
    for b in load_busquedas(slug):
        bibs = as_list(b.get("bibcodes"))
        completo = completo and bool(bibs or not int(b.get("n_total") or 0))
        out.update(str(x) for x in bibs)
    out.update(str(x["bibcode"]) for x in load_extra_core(as_map(meta), entry=slug))
    for s in as_list(as_map(meta).get("sources")):
        if k := str(as_map(s).get("key") or "").strip():
            out.update({k, note_stem(k)})
    for k in as_map(load_registro(slug).get("decisiones")):
        out.update({str(k), note_stem(str(k))})    # #583: same key/stem pair as `sources:`
    return out, completo


def save_barrido(slug: str, barrido: dict) -> None:
    """APPENDEA una corrida del barrido full-text a `barridos: []` (#88).

    `--sweep` era un **preview puro de stdout**: cuando la terminal scrollea no queda nada. Es el
    mismo modo de falla que #55 cerró para el triage —el aviso vivía sólo en la corrida— y acá pesa
    más, porque el barrido es **el único camino** para el punto ciego de la query directa: los
    surveys de muestra grande que TABULAN la estrella sin nombrarla en el abstract y que además no
    están en el grafo de citas. Sin registro no se sabe si esa segunda red se tendió.

    ⚠ Se registra **también cuando no encontró nada**: un barrido vacío dice que la red se tendió y
    volvió sin nada, que no es lo mismo que no haberlo corrido — la distinción de D-43. Acumulativo
    como `busquedas` (D-28), y no toca `decisiones`.

    ⛔ #251 — «acumulativo como `busquedas`» era, hasta 1.97.0, sólo la parte de appendear: la
    entrada se guardaba **tal cual**, sin el `n_nuevos`/`n_ya_estaban` que ES D-28 («traje 40» vs
    «traje 40 y 38 ya estaban»): entradas idénticas sumaban hallazgos donde no los hubo. El
    `n_nuevos` que escribía el llamador era además **redundante con `len(bibcodes)`**,
    así que redefinirlo con la semántica de D-28 no pierde información.

    @inv INV-118"""
    data = load_registro(slug)
    data.setdefault("slug", slug)
    previos = [b for b in as_list(data.get("barridos")) if isinstance(b, dict)]
    conocidos: set = set()
    for b in previos:
        conocidos.update(as_list(b.get("bibcodes")))
    entrada = dict(barrido)
    bibs = as_list(entrada.get("bibcodes"))
    entrada["n_nuevos"] = len([b for b in bibs if b not in conocidos])
    entrada["n_ya_estaban"] = len([b for b in bibs if b in conocidos])
    data["barridos"] = append_entry(data.get("barridos"), entrada)   # #604: no prune
    save_registro(slug, data)


def _append_registro(slug: str, clave: str, entrada: dict) -> None:
    """APPEND `entrada` to the `clave` list of the subject's registro, touching no other section."""
    data = load_registro(slug)
    data.setdefault("slug", slug)
    data[clave] = append_entry(data.get(clave), entrada)
    save_registro(slug, data)


def save_descubrimiento(slug: str, entrada: dict) -> None:
    """APPENDEA una corrida de la cascada multi-backend a `descubrimientos: []` (#77).

    Un tema off-ADS no tenía cómo responder «sobre qué universo afirma esta nota y con qué se
    buscó»: la cascada imprimía y no escribía. Lo que se guarda incluye la **cobertura por
    backend** con sus tres estados —corrió con N, FALLÓ, NO CORRIÓ y por qué—, no un total: un
    backend caído y uno que corrió sin traer nada se leen igual en una suma.

    Acumulativo, y no toca `decisiones` ni `busquedas`.  @inv INV-121"""
    _append_registro(slug, "descubrimientos", entrada)


def save_probe(slug: str, entrada: dict) -> None:
    # @inv INV-59
    """APPENDS a `--probe --registrar` run to `probes: []` of the subject's registro (#524).

    A declared corpus (`query: null` + `extra_core`, #384) is often a hand cut of a probe: without
    this the registro kept only the chosen bibcodes, and the query, the `fq`, the lens, the core
    universe it was cut from and the cut criterion lived in stdout and comments. Accumulative, and
    it touches no other section."""
    _append_registro(slug, "probes", entrada)


# ── El carril del `aparente` de `find-contradictions` (#63) ──────────────────────────────────────
#
# El fan-out de `find-contradictions` gasta un subagente por par y devuelve tres veredictos. `real`
# tiene carril —se convierte en `disputes[]` de la nota, que el consumidor lee y el lint vigila—;
# `aparente` y `no-concluyente` NO tenían ninguno: el skill los reportaba al chat y ahí morían. La
# consecuencia es doble y las dos son caras: cada auditoría vuelve a pagar el mismo par para
# reconstruir la misma conclusión, y el motivo por el que aquel desacuerdo no era desacuerdo
# —distinto régimen, distinta definición, distinta época— no lo tiene nadie. Es el mismo agujero
# que #51 cerró para el triage (el juicio de descarte vivía en `build/`, gitignored) y #81 para las
# fuentes declaradas: de los cuadrantes de la curación, éste era el que faltaba del lado de la
# REVISIÓN. Por eso vive en el registro versionado, que es el artefacto que viaja.

# Vocabulario CERRADO, por el mismo motivo que `role` (#73) y `status` (D-37): el único consumidor
# de este campo es el filtro del barrido, y un valor fuera de la lista lo deja mudo. `real` NO está
# acá a propósito — ver `save_no_disputa`.
VEREDICTOS_NO_DISPUTA = ("aparente", "no-concluyente")


def par_key(bib_a: str, bib_b: str, eje: str) -> str:
    """Clave SIMÉTRICA del par juzgado: `par_key(A, B, eje) == par_key(B, A, eje)`.

    El barrido no controla en qué orden le tocan A y B —salen del `glob` de notas—, así que una
    clave orientada haría que el mismo par juzgado al revés no matchee: la persistencia quedaría
    decorativa, que es peor que no tenerla (parece que hay red y no la hay).

    Y **distingue el eje**: los mismos dos papers pueden coincidir en `P_rot` y discrepar en `K`.
    Una clave sólo por bibcodes silenciaría el segundo desacuerdo con el juicio del primero — un
    falso «ya lo miramos» sobre algo que nadie miró, que es el falso limpio de D-43.

    ⚠ AUD-180 / INV-125 — las tres partes se **escapan** antes de unirlas. El `eje` es texto libre
    (`b.K`, `existencia de la señal c`), así que un `::` adentro corría el separador y hacía que dos
    pares distintos colapsaran en la misma clave: exactamente el falso «ya lo miramos» que el
    docstring de arriba dice evitar, por la puerta del formato en vez de por la del eje."""
    a, b = sorted((str(bib_a), str(bib_b)))
    return "::".join(_par_esc(x) for x in (a, b, str(eje)))


def _par_esc(x: str) -> str:
    """`x` with no raw `:` or `%`, so that the `::` of `par_key` is a real separator."""
    return x.replace("%", "%25").replace(":", "%3A")


def _par_de(entrada: dict) -> str:
    """La clave de una entrada de `no_disputas`, recalculada desde `bibcodes` + `eje` si hace falta.

    Se re-deriva en vez de confiar en el campo `par` guardado porque el registro es un archivo que
    el framework instruye editar a mano: un `par` escrito a ojo con los bibcodes al revés dejaría
    la entrada fuera del índice sin que nadie se entere. Si la entrada no trae dos bibcodes, se cae
    al `par` textual, que es lo único que hay."""
    bibs = [b for b in as_list(entrada.get("bibcodes")) if b]
    if len(bibs) == 2:
        return par_key(bibs[0], bibs[1], entrada.get("eje") or "")
    return str(entrada.get("par") or "")


def load_no_disputas(slug: str) -> dict:
    """Los pares ya juzgados como NO-disputa, indexados por `par_key` — `{}` si nunca se auditó.

    Devuelve un **índice**, no la lista: el consumidor es el filtro del barrido, que pregunta
    «¿este par ya se juzgó?» una vez por par, dentro de un bucle que ya es O(N²) sobre el corpus.

    Ante el mismo par juzgado dos veces gana **el último** (A6): el registro es historial
    acumulativo —un par puede volver a juzgarse cuando cambió la evidencia— y el juicio viejo no se
    borra, queda en la lista para que la historia sea reconstruible."""
    idx: dict = {}
    malas = 0
    for entrada in as_list(load_registro(slug).get("no_disputas")):
        if not isinstance(entrada, dict) or not (clave := _par_de(entrada)):
            # AUD-180 / INV-125 — esto era un `continue` MUDO. El registro se edita a mano, así que
            # una entrada rota (o sin `bibcodes` ni `par`) es alcanzable, y descartarla en silencio
            # deja el par fuera del índice: el barrido lo vuelve a proponer **sin el motivo** por el
            # que alguien ya lo había juzgado no-disputa. Es el bug de #51 en el otro registro.
            malas += 1
            continue
        idx[clave] = entrada
    if malas:
        print_seguro(f"  ⚠ {malas} entrada(s) de `no_disputas` de `{slug}` con forma inválida (sin "
                     f"`bibcodes`/`par`, o no son un mapa) → no entran al índice y esos pares se "
                     f"van a re-proponer sin su motivo; arreglá {registro_path(slug)}",
                     file=sys.stderr)
    return idx


def save_no_disputa(slug: str, entrada: dict) -> None:
    """APPENDEA un par juzgado NO-disputa a `no_disputas: []`. Acumulativo, atómico, sin pisar nada.

    Dos abortos, y ninguno es formalismo:

    · **`motivo` vacío aborta.** Mismo criterio que el `--reason` obligatorio del triage
      (#51/#111): en seis meses lo que sirve es el motivo, no la categoría. Un `aparente` pelado
      tira la única información no regenerable —por qué el desacuerdo no era desacuerdo— y encima
      **bloquea el par para siempre**: el barrido lo saltea y ya nadie revisa el juicio. Peor que no
      persistirlo, que al menos se vuelve a mirar.
    · **`real` aborta.** Su carril es `disputes[]` de la nota, que es otro artefacto y otro dueño
      (contenido de la bóveda que el usuario aprobó, contra bitácora de la revisión). Dejarlo entrar
      acá lo **entierra**: el barrido siguiente lo saltea por «ya juzgado» y la disputa real nunca
      llega a la bóveda.

    Se valida ANTES de tocar el registro: un abort que igual escribe deja el archivo con la entrada
    que acaba de rechazar. La `fecha` la estampa esta función si el llamador no la trae (A3), como
    `save_sintesis` y `save_extraccion`; si la trae, se respeta.

    No toca `decisiones`, `busquedas`, `barridos` ni `descubrimientos`: el registro tiene dueños
    distintos por sección y es el único artefacto no regenerable de la bóveda (INV-53).

    @inv INV-125"""
    if not isinstance(entrada, dict):
        raise RuntimeError("una entrada de `no_disputas` tiene que ser un mapa")
    veredicto = (entrada.get("veredicto") or "").strip()
    if veredicto not in VEREDICTOS_NO_DISPUTA:
        raise RuntimeError(
            f"veredicto {veredicto!r} fuera del vocabulario de `no_disputas` "
            f"({' | '.join(VEREDICTOS_NO_DISPUTA)}). Un `real` NO va acá: se taguea como "
            "`disputes[]` en la nota, que es el carril que el consumidor lee y el lint vigila.")
    motivo = declared_motive(entrada.get("motivo"))
    if not motivo:
        raise RuntimeError(
            "una entrada de `no_disputas` sin `motivo` no se persiste: bloquearía el par en el "
            "barrido sin dejar por qué (mismo criterio que el `--reason` del triage).")

    nueva = dict(entrada)
    nueva["veredicto"] = veredicto
    nueva["motivo"] = motivo
    nueva["par"] = _par_de(nueva) or nueva.get("par")
    nueva.setdefault("fecha", _dt.date.today().isoformat())

    _append_registro(slug, "no_disputas", nueva)


def save_captura_web(slug: str, entrada: dict) -> None:
    """APPEND to `capturas_web: []` the capture a re-capture is about to replace.  @inv INV-30

    ⛔ INV-30 — `fetch_web --force` re-fetches the page and **overwrites** the previous snapshot, so
    the earlier capture vanished without a trace, in the one lane of the vault where the source IS
    the capture (there is no PDF behind it to re-extract from). The invariant asks that re-capturing
    «not destroy the previous one without leaving a trace», and what is stored is the **trace**, not
    the file: date, URL and `sha256` of the replaced `.txt`.

    Why the file is not versioned (decided with the user, 2026-08-28): a `<key>.<date>.txt` next to
    it would enter EVERY `grep` over the corpus — `query-corpus`, `test-hypothesis`, the alias
    retro-tag, the hypothesis scope count — and the lint's population, so `verify-citations` could
    end up quoting an obsolete capture. Losing the old text is a real cost and a bounded one: what
    the vault **asserts** about that source stays anchored by hash (D-20), so a pair verified against
    the old capture expires by itself when the file changes."""
    _append_registro(slug, "capturas_web", entrada)


def save_busqueda(slug: str, busqueda: dict) -> None:
    """APPENDEA una corrida a `busquedas: []`, preservando `decisiones` (las escribe triage.py).

    D-28: antes esto PISABA. Cada corrida borraba la anterior, así que el registro sólo sabía de la
    última y la cabecera de la ficha publicaba SU embudo como si fuera el universo entero — una
    ficha refrescada tres veces mostraba el recorte de la tercera corrida y nada de las otras dos.

    La entrada nueva se estampa con `n_nuevos` / `n_ya_estaban` contra el conjunto ya conocido del
    sujeto (los `bibcodes` de las corridas previas): es lo que distingue "traje 40 papers" de
    "traje 40 papers de los cuales 38 ya estaban", que es la pregunta real de un refresh."""
    # @inv INV-51
    data = load_registro(slug)
    data.setdefault("slug", slug)
    crudas = as_entries(data.get("busquedas"))       # #604/#662: what is WRITTEN keeps every entry
    previas = [b for b in crudas if isinstance(b, dict)]
    conocidos: set = set()
    for b in previas:
        conocidos.update(as_list(b.get("bibcodes")))
    entrada = dict(busqueda)
    bibs = as_list(entrada.get("bibcodes"))
    if bibs:
        entrada["n_nuevos"] = len([b for b in bibs if b not in conocidos])
        entrada["n_ya_estaban"] = len([b for b in bibs if b in conocidos])
    data["busquedas"] = append_entry(crudas, entrada)
    save_registro(slug, data)


# Orden canónico de la cadena de ESTRELLAS. Fuente de verdad del orden: el header de
# `ingest_star.py` (y su constante `CHAIN`); acá vive la copia que el lint usa para nombrar el paso
# donde se cortó, con `check_retractions` y `fetch_bibtex` (#397) al final: el orquestador los
# corre aparte, fuera de `CHAIN`, y `fetch_bibtex` es el último.
CADENA_ESTRELLA = ("query_ads", "fetch_arxiv", "fetch_pdf", "fetch_ground_truth",
                   "make_notes", "extract_fulltext", "check_retractions", "fetch_bibtex")

# Variable que el orquestador exporta al lanzar cada paso, para que el propio paso sepa si lo
# corrió la cadena o una mano. No es un flag porque tiene que atravesar el `subprocess.run`.
VIA_ENV = "ALMAGESTO_VIA"
# Las escotillas del ORQUESTADOR (INV-44). `save_paso` estampa los flags del PASO, y cada script se
# estampa a sí mismo — pero el `--yes` que saltea la guardia de expansión es del orquestador, no de
# ningún paso, así que no llegaba a ninguna entrada: la escotilla que más cambia lo que la cadena
# hizo era la única sin traza. Viaja por entorno, como `VIA_ENV`, porque tiene que atravesar el
# `subprocess.run` sin tocarle el CLI a cada script. Se estampan con prefijo `orquestador:` para
# que no se confundan con los del paso.
FLAGS_ENV = "ALMAGESTO_FLAGS"


def load_cadena(slug: str) -> list:
    """Los pasos que corrieron para este sujeto, en orden (D-57).  @inv INV-91"""
    return [p for p in as_list(load_registro(slug).get("cadena")) if isinstance(p, dict)]


#: `--theme` is not a hatch: it selects WHICH chain runs (star vs theme), it does not change what
#: a run did, so it never enters `cadena[].flags`. Was a hidden default `ignorar=("theme",)` that
#: no caller varied (AUD-285); now a named rule.
FLAGS_NOT_HATCHES = ("theme",)


def flags_usados(args, ap=None) -> list:
    """Los flags NO-DEFAULT de esta corrida, para `cadena:` del registro (D-48/D-57).  @inv INV-44

    Implementación **única**: vivía copiada en siete scripts (seis idénticas y una con
    `chr(95)/chr(45)` en vez de los literales), y las siete tenían el mismo agujero — sólo miraban
    `v is True`, así que **`--limit` (salió en #678) no se registraba**, que era justamente el flag
    que más cambiaba lo que la corrida hizo: con `--limit 1` sobre cuatro pendientes, tres papers no
    se intentaron siquiera, y la traza decía "corrió fetch_pdf" igual que una corrida completa. Red #2: si N
    módulos prometen la misma forma, se prueba **una vez parametrizada**, no con prosa en N
    docstrings.

    Con `ap` (el `ArgumentParser`) se incluyen además los flags **con valor** que difieren de su
    default, como `--rows=5000`. Sin `ap` no se puede saber qué es default y qué lo
    pusieron a mano, así que sólo salen los booleanos — degradar a "todos los valores" llenaría la
    traza de ruido constante y degradar a "ninguno" es el agujero que esto cierra."""
    # Los POSICIONALES no son flags: `--slug=tau-cet` salía en TODA corrida de los seis scripts
    # cuyo posicional se llama `slug`, que es el ruido constante que este docstring dice evitar
    # (AUD-44). `FLAGS_NOT_HATCHES` lista `theme` — la exclusión era intencional y se perdió para el
    # resto. Con `ap` se derivan del parser en vez de enumerarlos.
    posicionales = set()
    if ap is not None:
        posicionales = {a.dest for a in ap._actions if not a.option_strings}
    out = []
    for k, v in vars(args).items():
        if k in FLAGS_NOT_HATCHES or k in posicionales:
            continue
        nombre = f"--{k.replace('_', '-')}"
        if v is True:
            out.append(nombre)
        elif ap is not None and v is not None and not isinstance(v, bool):
            default = ap.get_default(k)
            if v != default and not isinstance(v, (list, dict)):
                out.append(f"{nombre}={v}")
    return sorted(out)


# Regla de COMBINACIÓN de facetas — declarativa (objective.yaml), no hardcodeada (#15). El default
# histórico es OR (≥1 faceta cualquiera), calibrado para el pool chico de la query directa; el
# citation chaining amplía el pool a "todo lo que el grafo conecta y menciona al sujeto", mucho más
# ruidoso, y ahí una faceta laxa deja de discriminar.
# La palanca es la OBLIGATORIEDAD, no podar regex. Cada instancia declara cuáles de SUS facetas son
# load-bearing sin tocar el framework:
#   relevance.require:    [faceta, ...]  → AND: TODAS deben matchear
#   relevance.min_facets: N              → al menos N facetas cualesquiera (default 1)
# Sin nada declarado (require=[], min_facets=1) se recupera exactamente el comportamiento de hoy.
def combination_rule(rel: dict, topic_names) -> tuple[list[str], int]:
    """(require, min_facets) validados desde relevance. `require` debe ⊆ facets: una faceta
    obligatoria inexistente filtraría TODO a no-core en silencio → falla ruidoso."""
    # @inv INV-55
    raw_require = rel.get("require")
    # A diferencia de `extra_core`/`aliases`/`noise_doctypes`, ACÁ no conviene adivinar un solo
    # elemento: `require: rv` (escalar) truthy no caía en el `or []` y `list("rv")` lo desarmaba
    # CARÁCTER POR CARÁCTER (`['r','v']`) — el módulo abortaba igual (ninguna letra sola es una
    # faceta real) pero el RuntimeError de abajo culpaba a `['r', 'v']`, un valor que el usuario
    # nunca escribió (R4). `as_list` de un escalar da `[]`; si la forma cruda era truthy y el
    # resultado quedó vacío, es que no era una lista — se rechaza con el valor REAL, no sus letras.
    require = as_list(raw_require)
    if raw_require and not require:
        raise RuntimeError(
            f"vault/config/objective.yaml: relevance.require debe ser una lista — aunque sea de "
            f"un solo elemento, [{raw_require!r}] — no un escalar suelto: {raw_require!r}."
        )
    unknown = [t for t in require if t not in topic_names]
    if unknown:
        raise RuntimeError(
            f"vault/config/objective.yaml: relevance.require nombra facetas ausentes de "
            f"relevance.facets: {unknown}. Una faceta obligatoria que no existe filtraría TODO a "
            f"no-core en silencio."
        )
    # AUD-143 — `min_facets` no se validaba y es la otra mitad exacta del mismo argumento que
    # justifica el chequeo de `require`: un `min_facets: 99` sobre tres facetas deja TODO el corpus
    # no-core **en silencio**, y un `min_facets: 0` (o un string) hace core a todo. Falla ruidoso,
    # igual que arriba. `or 1` tapaba el 0 y el string: los dos son decisiones que alguien escribió.
    raw_min = rel.get("min_facets")
    if raw_min is None:
        min_facets = 1
    elif isinstance(raw_min, bool) or not isinstance(raw_min, int) or raw_min < 1:
        raise RuntimeError(
            f"vault/config/objective.yaml: relevance.min_facets tiene que ser un entero ≥ 1 y es "
            f"{raw_min!r}. Un valor menor a 1 haría core a todo el corpus y uno inválido se leería "
            f"como el default."
        )
    else:
        min_facets = raw_min
    if topic_names and min_facets > len(topic_names):
        raise RuntimeError(
            f"vault/config/objective.yaml: relevance.min_facets = {min_facets} y sólo hay "
            f"{len(topic_names)} faceta(s) declarada(s) — ningún paper puede alcanzar ese mínimo, "
            f"así que TODO el corpus quedaría no-core en silencio."
        )
    # Y la faceta VACÍA es el simétrico: `re.search("", texto)` matchea siempre, así que una regex
    # en blanco (un `rv:` sin valor en el YAML) hace core al corpus entero, también en silencio.
    vacias = sorted(n for n, pat in as_map(rel.get("facets")).items()
                    if not str(pat if pat is not None else "").strip())
    if vacias:
        raise RuntimeError(
            f"vault/config/objective.yaml: relevance.facets con regex vacía: {vacias}. Una regex "
            f"en blanco matchea SIEMPRE — haría core a todo el corpus."
        )
    rotas = []
    for nombre, pat in as_map(rel.get("facets")).items():
        try:
            re.compile(str(pat))
        except re.error as exc:
            rotas.append(f"{nombre} ({exc})")
    if rotas:
        raise RuntimeError(
            f"vault/config/objective.yaml: relevance.facets que no compilan: {'; '.join(rotas)}. "
            f"Una faceta que no compila no matchea nunca, o sea que se lee como «este paper no "
            f"habla del tema» sobre un paper que nadie clasificó."
        )
    return require, min_facets


def listify_curado(v, campo: str):
    """Normaliza un campo de CURACIÓN MANUAL (`extra_core`, `aliases`, `noise_doctypes`) que el
    framework instruye editar a mano en YAML. Un `campo: <valor>` sin corchetes es la forma natural
    de declarar UN solo elemento y es YAML válido — a diferencia de `cfg.as_list` (que trataría el
    escalar como forma inválida y lo degradaría a `[]`), acá conviene PRESERVAR la intención: la
    curación del usuario no se pierde por no poner corchetes (gemelo de R1/R13/R16 — perder un
    `extra_core`/alias/doctype escalar en silencio es justo el defecto que esto reemplaza). Reporta
    igual, para que la forma se corrija en origen."""
    if isinstance(v, list):
        return v
    if v:
        print_seguro(
            f"  ⚠ `{campo}` está escrito como escalar ({v!r}) en vez de lista — se toma como un "
            f"solo elemento; para declarar más de uno usá `{campo}: [{v!r}, ...]`."
        )
        return [v]
    return []


# ── D-49: la lente desincronizada, por ficha y OFFLINE ────────────────────────────────────────────
#
# ⚠ Vive en `lib_config` y NO en `query_ads` aunque la lente sea de éste: es lógica de **config y
# regex pura**, sin una sola llamada de red, y su consumidor es el **lint** — que corre offline y
# cuyo único requisito declarado es `pyyaml`. Cuando esto vivía en `query_ads`, importarlo arrastraba
# `requests` y el lint **fallaba en CI**, donde ese paquete no se instala: el chequeo que existe para
# no producir falsos limpios se volvía él mismo un falso rojo por una dependencia que no necesita.
# `busquedas[].lente` guarda la regla con la que se clasificó CADA corrida (#64). Cambiar una regex
# de `relevance.facets` mueve el corte core/no-core **sin mover `almagesto_version`**: el corpus ya
# ingestado queda clasificado con una lente que ya no es la vigente, y nada lo dice. `reclass_diff`
# ya medía ese delta, pero **necesita `build/<slug>/ads.json`** — scratch gitignored: en otra
# máquina, post-clone o después de limpiar, el chequeo no puede correr justo cuando más falta.
# De ahí el "offline": el insumo son las NOTAS, que sí viajan (título + abstract + `keywords`, D-17).
#
# ⚠ Alcance declarado — este diff evalúa la mitad TEXTUAL de la lente (`facets`/`require`/
# `min_facets`) y **no** `noise_doctypes`: la nota de paper no guarda `doctype`. No es una omisión
# que se pueda tapar con un default —"asumir no-ruido" inventaría entradas al core— así que cuando
# lo único que cambió son los doctypes de ruido el diff se declara **no evaluable** en vez de
# devolver un cero (D-43). En los demás casos el término del doctype es el MISMO de los dos lados
# de la comparación y se cancela.
# Dos lentes con nombres distintos porque son dos hechos distintos, y confundirlos es un mapa que
# atribuye mal: `lens_used` es la que ESTE proceso compiló y con la que de verdad clasificó (lo que
# el registro tiene que guardar: si el YAML se editó a mitad de corrida, guardar la de disco haría
# que el registro atribuyera a la corrida un filtro que no usó); `lens_current` es la VIGENTE en
# disco, releída, que es contra la que el lint compara. Coinciden salvo edición concurrente, y esa
# paridad la fija un test — no la prosa (red #3: un doble con distinto contrato que el real esconde
# el bug en la diferencia).
def lens_shape(rel: dict) -> dict:
    """Un `relevance:` → la forma canónica de `busquedas[].lente`. Punto único: si la corrida
    guardara una forma y el diff leyera otra, toda lente se vería 'cambiada' (o ninguna)."""
    facets = {name: str(pat) for name, pat in as_map(rel.get("facets")).items()}
    try:
        require, min_facets = combination_rule(rel, facets)
    except RuntimeError:
        # `require` nombrando una faceta inexistente aborta la CLASIFICACIÓN (con razón: filtraría
        # todo a no-core en silencio), pero acá sólo se está describiendo la regla para compararla.
        # Reventar dejaría al lint sin la categoría entera por una config que él mismo va a reportar.
        require, min_facets = as_list(rel.get("require")), (rel.get("min_facets") or 1)
    return {"facets": facets,
            "require": list(require),
            "min_facets": min_facets,
            "noise_doctypes": sorted(listify_curado(rel.get("noise_doctypes"), "relevance.noise_doctypes"))}


def puerta2_cruces(slug: str) -> tuple[list, list, int]:
    """Quiénes cruzarían el umbral de la puerta 2 si se re-clasificara hoy: `(entran, salen, sin_dato)`.

    POR QUÉ EXISTE (#106). La puerta 2 admite un paper por `citation_count`, que es metadata del
    paper —así que INV-24 se sostiene: el veredicto sigue siendo función de `(metadata, lente)` y el
    conteo vive en el frontmatter, o sea que es re-derivable offline—. Lo que la distingue es que
    esa metadata **cambia sola**: la función es estable y su entrada deriva. Era la única
    dependencia del mundo del framework sin detector; las otras cinco (retracciones, correcciones,
    versiones, snapshot web, ground-truth) tienen el suyo en `sweep_external`, y en ninguna la
    respuesta fue congelar el dato: detectar, reportar, no aplicar solo.

    **Alcance declarado, y es la mitad del problema:** esto compara el umbral VIGENTE de
    `themes.yaml` contra el conteo que la nota tiene guardado, así que ve *"editaste el umbral"* y
    **no** *"el mundo se movió"*. Lo segundo necesita red y vive en `sweep_external.sweep_citas`.
    Devolver `sin_dato` (notas sin `citation_count`) es parte del contrato: un `entran: 0` sobre
    notas que nadie pudo evaluar se lee como "no cambia nada"."""
    # @inv INV-104
    try:
        _, meta = theme_by_slug(slug)
    except (KeyError, RuntimeError):
        return [], [], 0
    # AUD-142: la forma del umbral la decide `gate2_threshold`, la misma que usa el clasificador.
    # Acá se aceptaba `(int, float)` y allá sólo `int`, así que un `30000.0` dejaba la puerta
    # abierta para este detector y cerrada para el que decide qué es core.
    umbral, _mal = gate2_threshold(meta)
    if umbral is None:
        return [], [], 0            # no declarada, o declarada con forma inválida (lo dice el lint)
    guardado = None
    for b in load_busquedas(slug):
        regla = as_map(as_map(b.get("lente")).get("regla_tema"))
        if "umbral" in regla:
            guardado = regla.get("umbral")
    if guardado == umbral:
        return [], [], 0            # el caso normal, y es gratis
    entran, salen, sin_dato = [], [], 0
    for stem, fm, _text in notes_of_subject(slug):
        n = fm.get("citation_count")
        if not isinstance(n, (int, float)):
            sin_dato += 1
            continue
        era = isinstance(guardado, (int, float)) and n >= guardado
        ahora = n >= umbral
        if ahora and not era:
            entran.append((stem, n))
        elif era and not ahora:
            salen.append((stem, n))
    return sorted(entran), sorted(salen), sin_dato


def lens_current(slug: str | None = None) -> dict:
    """La lente VIGENTE en `objective.yaml`, **releída en cada llamada**. El lint corre en un
    proceso que importó `query_ads` antes de saber qué bóveda va a auditar: comparar contra las
    constantes del import haría que toda lente se viera igual a sí misma — el chequeo entero
    devolvería un cero que nadie midió.

    Con `slug` de un TEMA suma su `regla_tema` (#106), y hace falta para que la comparación sea
    entre iguales: el registro de un tema **sí** la guarda, así que sin esto `lens_delta` veía
    "estaba y ya no" y reportaba `facet` cambiada y `fundacional_min_citas → sin declarar` sobre un
    tema que las declara las dos. **Los tests unitarios no lo vieron**
    porque cubrían "ninguno de los dos lados la trae", no "sólo uno"."""
    lente = lens_shape(as_map(load_objective().get("relevance")))
    if slug:
        try:
            _, tmeta = theme_by_slug(slug)
        except (KeyError, RuntimeError):
            return lente                      # una estrella no tiene regla de tema: no es un cambio
        regla = {"facet": as_map(tmeta).get("facet")}
        # #295 — espeja `query_ads.lens_used`: el `fq` propio del tema es la mitad MÁS restrictiva
        # de su lente. Se resuelve acá sin importar `query_ads` (arrastraría `requests` al lint):
        # es la misma cascada de tres estados, y el caso "declarado null" no se lee como ausente.
        if "search_fq" in as_map(tmeta):
            v = as_map(tmeta).get("search_fq")
            regla["search_fq"] = None if v in (None, "") else v
        if "fundacional_min_citas" in as_map(tmeta):
            regla["umbral"] = gate2_threshold(tmeta)[0]
        lente["regla_tema"] = regla
    return lente


def lens_stored(slug: str) -> dict | None:
    """La lente de la ÚLTIMA corrida del sujeto, o `None` si esa corrida no la guardó.

    Se mira la última y sólo la última: es la que dejó los `relevance:` que hay hoy en las notas.
    Heredar la lente de una corrida anterior le atribuiría a esta un filtro que no usó — un mapa
    que atribuye mal es peor que uno vacío. `None` ≠ `{}`: la ausencia es *no evaluado*, no
    'lente sin facetas'."""
    bs = load_busquedas(slug)
    lente = bs[-1].get("lente") if bs else None
    return lente if isinstance(lente, dict) else None


def lens_delta(stored: dict, current: dict) -> list[str]:
    """Qué cambió entre dos lentes, en prosa corta y determinista. Lista vacía = son la misma regla.

    `require` se compara como CONJUNTO (reordenarlo no cambia el corte: todas son obligatorias) y
    `facets` textualmente por regex (cambiar un patrón sí lo mueve). Devuelve la lista, no un bool,
    porque el reporte tiene que decir QUÉ cambió: 'la lente cambió' no es accionable."""
    delta = []
    fa, fb = as_map(stored.get("facets")), as_map(current.get("facets"))
    for name in sorted(set(fa) | set(fb)):
        if name not in fb:
            delta.append(f"faceta `{name}` eliminada")
        elif name not in fa:
            delta.append(f"faceta `{name}` nueva")
        elif fa[name] != fb[name]:
            delta.append(f"faceta `{name}`: regex cambiada")
    ra, rb = set(as_list(stored.get("require"))), set(as_list(current.get("require")))
    if ra != rb:
        delta.append(f"require {sorted(ra) or '[]'} → {sorted(rb) or '[]'}")
    ma, mb = stored.get("min_facets") or 1, current.get("min_facets") or 1
    if ma != mb:
        delta.append(f"min_facets {ma} → {mb}")
    da, db = set(as_list(stored.get("noise_doctypes"))), set(as_list(current.get("noise_doctypes")))
    if da != db:
        delta.append(f"noise_doctypes {sorted(da)} → {sorted(db)}")
    # Regla del tema (#106): la faceta propia y el umbral de la puerta 2 mueven el corte igual que
    # una faceta global, y hasta ahora no se comparaban — un tema podía quedar clasificado con un
    # umbral que ya nadie usa sin que nada lo dijera. Se comparan sólo si ALGUNA de las dos lentes
    # la trae: un sujeto que es estrella no tiene regla de tema y su ausencia no es un cambio.
    ta, tb = as_map(stored.get("regla_tema")), as_map(current.get("regla_tema"))
    if ta or tb:
        if ta.get("facet") != tb.get("facet"):
            delta.append("`facet` del tema: regex cambiada")
        # `in`, no truthiness: pasar de "sin declarar" (la puerta NO abre) a `0` (abre para todos)
        # es el cambio más grande que este campo admite, y con `or None` los dos se leían igual.
        # #295 — mismo criterio de presencia: pasar de "hereda el global" a `search_fq: null`
        # cambia el universo entero del tema, y con `or None` los dos se leerían igual.
        fa_, fb_ = ("search_fq" in ta, ta.get("search_fq")), ("search_fq" in tb, tb.get("search_fq"))
        if fa_ != fb_:
            def _fmt_fq(par):
                return (str(par[1]) if par[1] is not None else "null (no acota)") if par[0] \
                    else "sin declarar (hereda el objetivo)"
            delta.append(f"`search_fq` del tema {_fmt_fq(fa_)} → {_fmt_fq(fb_)}")
        ua, ub = ("umbral" in ta, ta.get("umbral")), ("umbral" in tb, tb.get("umbral"))
        if ua != ub:
            def _fmt(par):
                return str(par[1]) if par[0] else "sin declarar (puerta 2 cerrada)"
            delta.append(f"fundacional_min_citas {_fmt(ua)} → {_fmt(ub)}")
    return delta


# Prefijos de delta que el diff offline NO puede evaluar re-clasificando notas:
#   · `noise_doctypes` — la nota de paper no guarda `doctype`.
#   · `fundacional_min_citas` — es la puerta 2, y NO es un cambio textual: `lens_diff_offline`
#     re-clasifica con la lente GLOBAL, así que sobre un tema de método devolvía "saldrían los 17
#     papers del tema" —que es cierto de la lente global y no tiene NADA que ver con el umbral que
#     se movió—. Su diff propio es `puerta2_cruces`, que el lint reporta aparte.
_DELTA_NO_TEXTUAL = ("noise_doctypes ", "fundacional_min_citas ")


def lens_textual_changed(delta: list[str]) -> bool:
    """¿El delta toca la mitad que una nota PUEDE evaluar re-clasificando su texto?

    Los cambios que no la tocan tienen que quedar afuera o el reporte **atribuye mal**: dice
    "saldrían N" sobre una comparación que no es la que cambió, y un mapa que atribuye mal es peor
    que uno vacío (regla de método #4)."""
    return any(not d.startswith(_DELTA_NO_TEXTUAL) for d in delta)


_FACETAS_ROTAS: set = set()   # AUD-163: para avisar una sola vez por patrón


def lens_core_text(lens: dict, text: str, citas=None) -> bool:
    """¿`text` es core bajo `lens`, por la mitad TEXTUAL de la regla? Espeja la precedencia de
    `exclusion_reason` (sin tópico → require → min_facets) salteando el doctype, que no está en la
    nota. Compila las regex de la lente GUARDADA, que puede tener facetas que ya no existen.

    ⛔ #447 — y si la lente trae `regla_tema` (la de un TEMA DE MÉTODO, D-26), el veredicto global
    es sólo la puerta 3: `core = facet propia ∧ (puerta 2 ∨ global)`, con `citas` (el
    `citation_count` de la nota) contra el `umbral` guardado — UNA combinación, `theme_core`.
    Aplicar la global pelada sobre un tema devolvía «saldría» el canon entero del tema."""
    core_global = _lens_core_global(lens, text)
    regla = as_map(lens.get("regla_tema"))
    if not regla.get("facet"):
        return core_global
    try:
        facet_ok = re.search(str(regla["facet"]), text, re.I) is not None
    except re.error as exc:
        if ("facet", str(regla["facet"])) not in _FACETAS_ROTAS:
            _FACETAS_ROTAS.add(("facet", str(regla["facet"])))
            print_seguro(f"  ⚠ `facet` del tema no compila ({exc}) — no clasifica: se cuenta como "
                         f"«no matchea», que NO es lo mismo", file=sys.stderr)
        facet_ok = False
    umbral = regla.get("umbral") if "umbral" in regla else None
    return theme_core(facet_ok, core_global, citas, umbral)


def _lens_core_global(lens: dict, text: str) -> bool:
    """The GLOBAL half of `lens_core_text`: facets → require → min_facets (no doctype)."""
    facets = []
    for name, pat in as_map(lens.get("facets")).items():
        try:
            if re.search(pat, text, re.I):
                facets.append(name)
        except (re.error, TypeError) as exc:
            # AUD-163 — esto era un `continue` mudo, y «no compila» se contaba igual que «no
            # matchea»: el diff de lente devolvía un veredicto sobre una faceta que nadie evaluó.
            # No revienta (la lente GUARDADA puede traer facetas viejas y este chequeo no puede
            # volverse él mismo un falso rojo), pero lo dice — una sola vez por patrón.
            if (name, str(pat)) not in _FACETAS_ROTAS:
                _FACETAS_ROTAS.add((name, str(pat)))
                print_seguro(f"  ⚠ faceta `{name}` de la lente guardada no compila ({exc}) — no "
                             f"clasifica: se cuenta como «no matchea», que NO es lo mismo",
                             file=sys.stderr)
            continue
    if not facets:
        return False
    if any(t not in facets for t in as_list(lens.get("require"))):
        return False
    return len(facets) >= (lens.get("min_facets") or 1)


def note_lens_text(fm: dict, body: str) -> str:
    """El texto que la lente lee, reconstruido desde la NOTA — mismo insumo que `classify`:
    título + abstract + keywords, en minúsculas. El abstract vive en el cuerpo (`## Abstract`),
    no en el frontmatter, así que se recorta esa sección; `_(no disponible)_` es el marcador que
    `write_paper_notes` deja cuando ADS no lo devolvió y no es texto del paper."""
    m = re.search(r"^##\s+Abstract\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S)
    abstract = (m.group(1).strip() if m else "")
    if abstract == ABSTRACT_PLACEHOLDER:
        abstract = ""
    return " ".join(filter(None, [
        " ".join(map(str, as_list(fm.get("title")) or ([fm["title"]] if fm.get("title") else []))),
        abstract,
        " ".join(str(k) for k in as_list(fm.get("keywords"))),
    ])).lower()


def notes_of_subject(slug: str) -> list:
    """Las notas de paper del sujeto, leyendo el frontmatter con el MISMO parser que el tooling
    (`split_fm`) y no por grep: `stars: [tau Cet]` en flow style y en bloque conviven en el mismo
    corpus, y el matcheo textual confunde `GJ 71` con `GJ 710`. Estrella → `stars`;
    tema → `thesis_links` (el concepto que `ingest_theme` siembra)."""
    try:
        name, _ = star_by_slug(slug)
        campo = "stars"
    except (KeyError, RuntimeError):
        try:
            _, tmeta = theme_by_slug(slug)
        except (KeyError, RuntimeError):
            return []
        name, campo = tmeta.get("concept"), "thesis_links"
    if not name:
        return []
    out = []
    for f in note_paths(PAPERS):
        text = f.read_text(encoding="utf-8")
        fm = split_fm(text)
        if name in as_list(fm.get(campo)):
            out.append((f.stem, fm, text))
    return out


def curated_bibcodes(slug: str) -> set:
    """The bibcodes a subject (star OR theme) forces core by hand — its `extra_core` (#447).

    `extra_core` is the user's judgement and overrides any classifier (#68/#39); every reader of a
    subject's cut has to exempt it by BIBCODE (#303: the `via` string is written differently by the
    two merge branches, so `via == "manual"` misses half of them). Empty set when the slug is
    neither a star nor a theme."""
    extra: set = set()
    for lookup in (star_by_slug, theme_by_slug):
        try:
            _, meta = lookup(slug)
        except (KeyError, RuntimeError):
            continue
        extra |= {str(e.get("bibcode") if isinstance(e, dict) else e)
                  for e in listify_curado(as_map(meta).get("extra_core"), "extra_core")}
    return extra


def lens_diff_offline(slug: str) -> tuple[list[str], list[str]]:
    """Delta de re-clasificación **sin `build/`**: `(salen, sin_nota)`.

    - `salen`:  notas del sujeto (toda nota es core: el no-core no la deja, #629/#699) que la lente
      vigente dejaría fuera — menos las de
      `extra_core`, que son core por decisión del usuario y la regla no las toca (igual que el
      `via: manual` de `classify_record`).
    - `sin_nota`: bibcodes del universo acumulado del sujeto (`busquedas[].bibcodes`) que no tienen
      nota en disco. Es el **techo declarado** del chequeo, no un descarte: lo que la lente nueva
      haría entrar vive ahí, y offline no se puede evaluar."""
    # @inv INV-58
    # AUD-144 — sólo miraba `star_by_slug`, así que en un TEMA el `extra_core` no se excluía y el
    # diff volvía a proponer «saldrían» para siempre lo que el usuario ya decidió meter a mano. Y
    # los temas son justo donde `extra_core` se usa más: en el modo off-ADS y en la mitad ADS de un
    # tema mixto es la vía normal de entrada. Una categoría que repite lo ya resuelto se vuelve
    # ruido y se deja de mirar — el mismo argumento por el que #112 la respeta.
    extra = curated_bibcodes(slug)
    lens = lens_current(slug)
    # #112: un paper EXCLUIDO del sujeto por decisión no puede volver a proponerse como "entra" en
    # cada cambio de lente — la decisión ya se tomó, con motivo y fecha. Sin esto, el diff repite
    # para siempre lo que el usuario ya sacó, y la categoría se vuelve ruido que se deja de mirar.
    excluidos = set(dropped_from_subject(slug))
    salen = []
    con_nota = set()
    for stem, fm, text in notes_of_subject(slug):
        con_nota.add((fm.get("bibcode") or stem))
        if (fm.get("bibcode") or stem) in excluidos:
            continue
        citas = fm.get("citation_count")
        core_ahora = lens_core_text(lens, note_lens_text(fm, text),
                                    citas if isinstance(citas, (int, float)) and not
                                    isinstance(citas, bool) else None)
        if not core_ahora and (fm.get("bibcode") or stem) not in extra:
            salen.append(stem)
    universo: set = set()
    for b in load_busquedas(slug):
        universo.update(as_list(b.get("bibcodes")))
    return sorted(salen), sorted(universo - con_nota)


def save_paso(slug: str, paso: str, flags=()) -> None:
    """Estampa un paso de la cadena en `cadena:` del registro.  @inv INV-91

    **R-6 (decidida con el usuario, 2026-08-24): cada script se estampa a sí mismo** al salir 0.
    La alternativa —estampar sólo desde `ingest_theme.run()`, un único punto de escritura— dejaba
    invisible el paso corrido a mano, y entonces el lint reportaba "se cortó en `fetch_pdf`" sobre
    un paso que **sí corrió**. Un falso positivo así erosiona la categoría entera: la primera vez
    que alguien la ve mentir, deja de mirarla.

    `via` sale de la variable de entorno que exporta el orquestador (`orquestador`) o vale
    `suelto`. Es la distinción que hace legible la traza: una cadena entera corrida de una vez se
    lee distinto de seis pasos sueltos a lo largo de una semana.

    **Idempotente (D-54):** si ya hay una entrada de ese paso con la misma fecha, los mismos flags
    y la misma vía, no se re-escribe — re-correr un paso el mismo día no debe generar ruido de
    diff. Lo que cambia sustantivamente (otros flags) sí entra."""
    data = load_registro(slug)
    data.setdefault("slug", slug)
    previos = [p for p in as_list(data.get("cadena")) if isinstance(p, dict)]
    entrada = {
        "paso": paso,
        "fecha": _dt.date.today().isoformat(),
        "version": ALMAGESTO_VERSION,
        "via": os.environ.get(VIA_ENV) or "suelto",
        "flags": list(flags) + [f"orquestador:{f}" for f in
                                (os.environ.get(FLAGS_ENV) or "").split() if f],
    }
    if any(p == entrada for p in previos):
        return                       # misma corrida, mismo día: sin ruido de diff
    data["cadena"] = append_entry(data.get("cadena"), entrada)   # #604: no prune
    save_registro(slug, data)


CADENA_SIN_TRAZA = "«el registro no tiene `cadena`»"


def cadena_cortada(slug: str, canonica=CADENA_ESTRELLA) -> str | None:
    """First step of `canonica` missing from the registro, or `None` when they all ran.

    It names the step rather than counting them: "it stopped at `fetch_ground_truth`" is
    actionable, "4 steps missing" is not.

    ⛔ **Three states, three values** (AUD-149 / INV-139). A registro with no `cadena` at all — a
    subject older than D-57, or a chain that never stamped anything — used to return `None`, the
    very value that means *«every step ran»*: the degraded case read as the good one and the
    subject left the check through the green door. It now returns `CADENA_SIN_TRAZA`, which the
    lint reports as *no consta* — the D-43 doctrine that keeps «measured, and it is zero» apart
    from «could not measure»."""
    corridos = {p.get("paso") for p in load_cadena(slug)}
    if not corridos:
        return CADENA_SIN_TRAZA
    return next((paso for paso in canonica if paso not in corridos), None)


def record_pdf_source(slug: str, stem: str, source: str) -> None:
    """Deja constancia de QUÉ rama entregó el PDF de un paper (#57): `eprint` (arXiv), `ads`
    (escaneo alojado por ADS) o `publisher`. Vive en `build/<slug>/pdf_source.json` —scratch a
    propósito: es un puente dentro de la MISMA corrida de la cadena (fetch_* → make_notes), y lo
    durable termina en el frontmatter de la nota, que se commitea. La señal fuerte igual es la
    marca de arXiv en el .txt (verdad de disco, retroactiva); esto cubre lo que la marca no
    distingue (ads vs publisher, y un eprint sin marca)."""
    f = ROOT / "build" / slug / "pdf_source.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    if f.exists():
        try:
            data = json.loads(f.read_text(encoding="utf-8")) or {}
        except ValueError:
            data = {}
    data[stem] = source
    write_text_atomic(f, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True))

# ── re-export del cluster de citas (AUD-306): `cfg.quote_verdict` & co. siguen resolviendo ───
from lib_quotes import (  # noqa: E402,F401
    BOUNDARY_SPACES_MIN,
    CANALETA_MIN,
    CITA_COLA_MIN,
    CITA_PREFIJO,
    GUTTER,
    PAGE_EDGE_LINES,
    PAGE_LOC_RE,
    PAGE_OFFSET_MIN,
    QUOTE_FRAG_MIN,
    QUOTE_MIN,
    QUOTE_SHORT_MIN,
    VERIFICAR_PDF_MARK,
    _HYPHEN_BREAK_RE,
    _LIGATURE_SUBS,
    _MATH_DELIMS,
    _QUOTE_ELLIPSIS_RE,
    _QUOTE_MARKUP_RE,
    _QUOTE_RE,
    _QUOTE_SUBS,
    _SOURCE_MARKUP_RE,
    _TOKEN_RUIDO,
    _column_boundary,
    _common_prefix_len,
    _extraction_index,
    _gutter_runs,
    _normalize_text,
    _split_at_boundary,
    deinterleave_columns,
    extraction_identity,
    extraction_texts,
    PAGINATION_OPEN_MARKS,
    REPLACED_DOC_MARKS,
    REFUTED_MARK,
    refuted_in,
    extraction_depaginated,
    extraction_pagination_open,
    fulltext_pagination,
    abstract_source,
    fulltext_readings,
    log_quote_exempt,
    normalize_quote,
    normalize_source_text,
    note_own_bibcode,
    is_paper_note,
    page_label,
    PAGE_LABEL,
    page_locators,
    adjacent_locators,
    page_locators_after,
    page_number_candidates,
    page_number_evidence,
    page_parts,
    page_span,
    printed_page_offset,
    printed_pages,
    quote_found,
    quote_found_degraded,
    quote_fragments,
    quote_page_verdict,
    quote_pages,
    quote_position,
    quote_variants,
    quote_from_stamped_block,
    quote_verdict,
    extraction_witnessed,
    QUOTE_REVIEWABLE,
    REVIEWED_QUOTE_KEYS,
    load_reviewed_quotes,
    quote_pdf_sha,
    reviewed_quote,
    reviewed_quote_entry,
    quotes_in,
    short_quote_verdict,
    short_quote_verdicts,
    short_quotes_in,
    source_texts,
    SALVEDAD_MARCA_LEGACY,
    SALVEDAD_MARCAS,
    SALVEDAD_MARCAS_LEIDAS,
    txt_accuses,
    quote_fragment,
    verificar_pdf_mark,
    with_own_bibcode,
    walk_quotes,
    QuoteHit,
)


def refuse_dry_run(ap, modo: str) -> None:
    # @inv INV-169
    """Refuse `--dry-run` in a mode that does not honour it: argparse's exit 2, never ignore it (#507).

    A script that declares `--dry-run` promises it writes nothing IN EVERY MODE. A mode either
    threads the flag through its writers or calls this; ignoring it reads as «nothing was written»
    over a run that wrote."""
    ap.error(f"`--dry-run` no está soportado en este modo ({modo}): rehúso en vez de escribir (#507)")


def refuse_unhonored(ap, pairs) -> None:
    # @inv INV-169
    """Refuse every modifier given without the mode that reads it: argparse's exit 2 (#666).

    `pairs` are `(flag, given, mode, honored)`: `mode` names who reads the flag, `honored` says
    whether that mode is the one running; `None`/`False` mean «not given» (a flag whose default
    is `""` passes `bool(...)`: `--eje` with no value is `""` and IS given). Two exclusive modes go
    in `add_mutually_exclusive_group`; this is the other half of the rule — a knob no mode reads
    used to do nothing with rc 0. A flag with a real default (`--via usuario`, `--rows 2000`) is
    declared WITHOUT one and resolved after this call (#682): with the default in the parser it
    never looks given, and it was dropped with rc 0 in every mode that does not read it."""
    ajenos = [f"`{flag}` (va con {mode})" for flag, given, mode, honored in pairs
              if given is not None and given is not False and not honored]
    if ajenos:
        ap.error(f"{', '.join(ajenos)}: este modo no lo lee; rehúso en vez de ignorarlo (INV-169)")
