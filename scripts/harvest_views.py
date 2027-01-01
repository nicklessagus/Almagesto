#!/usr/bin/env python3
"""Harvest the extraction fan-out: `vault/raw/extraccion/<slug>/*.json` → the paper notes (#188 / #191).

Until 1.68.0 this step **did not exist**. Each subagent wrote its JSON and nobody read it: the
harvest was manual, and `extraction_prompt.is_extraction` — the P0 guard that tells an extraction
apart from any other JSON carrying a `bibcode` (INV-103) — had no production caller at all. The
defect it exists for is measured: a hand-written harvest that accepted any JSON with a `bibcode`
picked up 13 `verify-citations` outputs from ANOTHER star and overwrote 13 finished notes, with
perfectly valid JSON — that is, in silence.

    python scripts/harvest_views.py <slug> [--theme] [--force] [--paper BIB] [--dry-run]

What it writes, per paper:
  · the VIEW in the frontmatter (#188) — `sujeto`/`tipo` from the JSON, plus the three fields the
    subagent cannot know for sure: `fecha` (the reading happened), `txt` (which copy was read —
    the source anchor of D-18) and `lente` (the axes that were ASKED, so D-49 can diff at reading
    level: first the `lente` the extraction declares, written by `extraction_prompt` — #395 —, and
    only without it the axes in force; harvest time is another question);
  · `methods` / `thesis_links` / `role`, add-only — never overwriting what is already there;
  · the `## Vista — <sujeto>` section, only while it still is the stub template. Redacted prose is
    never overwritten without `--force`: it may already carry verification anchors.

What it checks before touching a note, and only WARNS about (#359): every quote in the JSON's
`ground_truth[].valor` is crossed against the `.txt` of its source (`cfg.txt_accuses`, the one
implementation, #324). A long prefix that then diverges means two readings of the same PDF —
the extractor's and pdftotext's — and the verdict belongs to whoever opens the page: the `.txt`
is a degraded index (#205), so it accuses and never rejects. It is the only moment a quote
mis-transcribed while READING is seen before it feeds N subjects.

It also brings the `.txt` to the subject's slug (D-18) so a retro-tagged paper's view is runnable:
without that, `extraction_prompt.py <theme> <bib>` exits `⛔ no existe` and the remedy it suggests
does not apply either, because the PDF is not under that slug.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import difflib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

import extraction_prompt as ep
import lib_blocks as lb
import lib_config as cfg
import make_notes as mn
import repaginate as rp


# Un `[[…]]` en markdown es un WIKILINK. Una extracción trae matrices escritas igual
# —`C_U = [[r11, r12],[r12, r22]]`— y escribirlas tal cual **fabrica wikilinks rotos**, que son
# bloqueantes: medido, 14 de una sola cosecha, sobre notas que nadie escribió a mano. Se neutraliza
# lo que NO parece un bibcode; la cita de segunda mano dentro de la vista sobrevive intacta.
# Misma heurística de target que usa el lint (`^\d{4}[A-Za-z]`), para que las dos puntas coincidan.
# Se mira la APERTURA, no el par completo: una matriz anidada —`[[r11, r12],[r12, r22]]`— no tiene
# un `]]` que cierre el primer `[[`, así que un patrón de par no la ve. Un `[[` sobrevive sólo si lo
# que sigue arranca como bibcode.
_APERTURA = re.compile(r"\[\[(?!\d{4}[A-Za-z][^\]\n]*\]\])")


def _safe_links(texto: str) -> str:
    """Deja el `[[bibcode]]` y desarma el `[[` que en realidad era notación."""
    return _APERTURA.sub("[", texto)


#: #270 · lo que se estampa en un eje que la extracción contestó vacío.
SIN_DATOS = cfg.SIN_DATOS


def pdf_on_disk(bibcode: str) -> bool:
    """¿Hay un PDF de este bibcode bajo cualquier slug? Verdad de disco, no frontmatter.

    El cruce de #207 tiene que mirar el archivo: el campo `pdf` de la nota puede estar en drift (es
    justo lo que el WARN `pdf_issues` del lint reporta), y usarlo acá haría que un drift se leyera
    como «la vista miente»."""
    return cfg.pdf_slug(mn.safe_name(bibcode)) is not None   # #305: una sola resolución


#: #452 · qué documento declara cada valor de `PDF_SOURCE_OK` en el eje que los TESTIGOS deciden.
_DOC_DE_FUENTE = {"eprint": "preprint", "ads": "publicado", "publisher": "publicado"}

#: #478 · el complemento DECLARADO de la tabla de arriba. `web` no tiene testigo —un snapshot no
#: lleva marca de arXiv ni firma de reemplazo—, así que sale **no evaluable con su motivo**, que es
#: la tercera respuesta y no la segunda (D-43). ⛔ Vive acá y no en un comentario porque la unión de
#: las dos tiene que ser `PDF_SOURCE_OK` **entero** y eso lo cruza un test: sin él, el día que el
#: vocabulario gane un quinto valor ese valor cae por el mismo `.get()` y no hay cómo distinguir
#: «deliberadamente no evaluable» de «se olvidaron» — la confusión que D-43 existe para no
#: producir, dentro del código que la predica.
_SIN_TESTIGO = ("web",)


def _leido_detalle(leido: str, doc: str, fm: dict, data: dict | None = None) -> str:
    """What the caveat's SECOND axis adds to the detail: which document the VIEW was built from (#456).

    ⛔ The two axes are not the same question, and in a REPLACED PDF they do not coincide — that is
    the population #436 created. `documento` is decided by the three witnesses on disk;
    `leido` is declared by the reading and its witness is the replacement's signature
    (`pdf_reemplazo`, #441). Without it there was **no correct value**: measured, 27 caveats whose
    field would say `publisher` (what is on disk) and whose own evidence says *preprint* (what was
    read) — and declaring `eprint` got the caveat REJECTED, so the true fact «this view was read
    from the preprint» was not expressible in the type at all.

    The useful thing it lets the check say is the one `_paginacion` (#436) already marks on the
    extraction side: **the view predates the replacement, so its locators are of the old document.**

    #584: that holds while the debt is OPEN. `data` is the extraction of THIS view (per file, not
    per bibcode: with two slugs only one may be repaginated); once `repaginate` closed it
    (`_repaginado`, no `PAGINATION_OPEN_MARKS`, no loose debt #535) the locators were re-read against the new PDF."""
    if not leido:
        return ""
    if leido == doc:
        return f"; y la vista se leyó de ese mismo documento (`{leido}`)"
    firmas = [x for x in cfg.as_list((fm or {}).get("pdf_reemplazo")) if isinstance(x, dict)]
    cuando = f" del {firmas[-1].get('fecha')}" if firmas and firmas[-1].get("fecha") else ""
    data = data or {}
    repag = cfg.as_map(data.get("_repaginado"))
    if (firmas and repag and not any(cfg.as_map(data.get(m)) for m in cfg.PAGINATION_OPEN_MARKS)
            and not rp.loose_debt(data)):          # #535: sueltos sin releer = deuda abierta
        el = f" el {repag.get('fecha')}" if repag.get("fecha") else ""
        return (f"; la vista se leyó del **{leido}**, o sea ANTES del reemplazo{cuando}: sus "
                f"localizadores eran del documento viejo y se repaginaron releyendo el PDF{el} (#494)")
    if firmas:
        return (f"; la vista se leyó del **{leido}**, o sea ANTES del reemplazo{cuando}: sus "
                f"localizadores son del documento viejo (#456)")
    return (f"; la vista se leyó del **{leido}** y en disco hay otro documento, pero la nota no "
            f"declara `pdf_reemplazo` — no consta cuándo cambió (#441)")


def _check_pdf_leido(stem: str, item: dict, data: dict | None = None) -> tuple[bool | None, str]:
    """Check the caveat that says WHICH DOCUMENT was read, against the disk (#452).

    ⛔ The three witnesses are `cfg.doc_on_disk`'s, in its declared precedence (the arXiv mark in
    the `.txt` → the `pdf_reemplazo` signature → the `pdf_source` field): this branch calls it, it
    does not re-implement it. That is the whole reason the structured caveat is worth having — the
    prose version of the same claim forced the #449 detector to GUESS whose PDF a sentence was
    talking about, and it scored 5 findings at 0/5 precision over 268 notes.

    ⚠ `bibcode` is the field that closes the measured false positive: «the comparison is against
    the published copy of [another paper] (on disk since …)» is TRUE and is about somebody else's
    PDF. Declared, there is nothing to guess; absent, the caveat is about this note's own PDF."""
    doc = str(item.get("documento") or "").strip().lower()
    if doc not in cfg.PDF_SOURCE_OK:
        return None, (f"`documento: {doc or '(vacío)'}` fuera del vocabulario "
                      f"({'|'.join(cfg.PDF_SOURCE_OK)}, #296)")
    leido = str(item.get(cfg.SALVEDAD_CAMPO_LEIDO) or "").strip().lower()
    if leido and leido not in cfg.PDF_SOURCE_OK:
        return None, (f"`{cfg.SALVEDAD_CAMPO_LEIDO}: {leido}` fuera del vocabulario "
                      f"({'|'.join(cfg.PDF_SOURCE_OK)}, #296)")
    de = mn.safe_name(str(item.get("bibcode") or "").strip() or stem)
    dicho = _DOC_DE_FUENTE.get(doc)
    if dicho is None:
        return None, f"`documento: {doc}` no lo deciden los testigos del disco (#452)"
    nota = cfg.PAPERS / f"{de}.md"
    fm = cfg.split_fm(nota.read_text(encoding="utf-8")) if nota.exists() else {}
    disco, porque = cfg.doc_on_disk(fm, de)
    if disco is None:
        return None, f"ningún testigo dice qué documento hay en disco para `{de}`: {porque}"
    de_otro = f" (el PDF de `{de}`)" if de != stem else ""
    detalle = (f"en disco está el **{disco}**{de_otro} ({porque}); la salvedad declara `{doc}`"
               + _leido_detalle(leido, doc, fm, data))
    return dicho == disco, detalle


def _note_without_caveats(texto: str) -> str:
    """The note's own text with its CAVEAT blocks cut out (#497).

    A `nota_estado` caveat is stamped into the very note it talks about, so grepping the whole file
    would find the literal inside the caveat's own bullet —or inside the `evidencia` that quotes
    it— and every such claim would come out true: the check would be approving itself. The cut is
    structural, not a guess: the marker lines plus what `lb.in_caveats` calls the block —ONE
    definition (#654): a copy here skipped no indented continuation, so a wrapped bullet ended the
    cut and the caveat below it approved itself."""
    dentro = lb.in_caveats(texto)
    return "\n".join(ln for i, ln in enumerate(texto.split("\n"), 1)
                     if not dentro(i) and ln.strip() not in cfg.SALVEDAD_MARCAS_LEIDAS)


def _check_note_state(bibcode: str, item: dict) -> tuple[bool | None, str]:
    """Check a caveat about the NOTE itself: does it still publish `literal`? (#497)

    `presente` is what the caveat CLAIMS, so both directions are checkable: «the note still says X»
    and «the note does not say X yet» are the same kind of decidable statement about the same file.
    It is required and boolean — without it the caveat does not say what it asserts, and guessing
    from the prose is what #452 measured at 0/5."""
    literal = str(item.get("literal") or "")
    if not literal:
        return None, "sin `literal`: no hay qué buscar"
    if not isinstance(item.get("presente"), bool):
        return None, "sin `presente` booleano: la salvedad no dice QUÉ afirma sobre la nota"
    nota = cfg.PAPERS / f"{cfg.note_stem(bibcode)}.md"
    if not nota.exists():
        return None, "no hay nota en disco contra la cual chequear"
    hay = literal in _note_without_caveats(nota.read_text(encoding="utf-8", errors="replace"))
    dicho = bool(item["presente"])
    dice = f"la nota {'SÍ' if hay else 'NO'} publica `{literal}`"
    if hay == dicho:
        return True, dice
    return False, f"{dice} — la salvedad dice que {'sí' if dicho else 'no'}: es FALSA"


def check_salvedad(bibcode: str, item: dict, data: dict | None = None) -> tuple[bool | None, str]:
    """Check one STRUCTURED caveat against the file it talks about (#213).

    Returns `(veredicto, detalle)`: `True` it holds, `False` it is FALSE, `None` it could not be
    evaluated — and the third is not the second (D-43). `detalle` is the human-readable evidence,
    which is what ends up in the note so the reader sees HOW it was checked and not just that
    someone said so.

    This exists because a caveat about the ARTEFACT (`the .txt lost this symbol`, `the PDF is an
    unreadable scan`) carries no `[[bibcode]]`, so `verify-citations` drops it from the fan-out by
    construction — it decomposes a note into (claim, bibcode) pairs. Measured: an extractor claimed
    a `.txt` degradation that did not exist, quoting #205 for authority, and what caught it was an
    ACCIDENTAL duplicate of the extraction. The claim was one `grep` away from being decidable.

    ⛔ Machine, not LLM: the whole point is that these claims are decidable, and paying a subagent
    to judge what `grep` settles is both more expensive and less reliable."""
    tipo = str(item.get("tipo") or "").strip()
    if tipo not in cfg.SALVEDAD_TIPOS:
        return None, f"`tipo: {tipo}` fuera del vocabulario ({' | '.join(cfg.SALVEDAD_TIPOS)})"
    stem = mn.safe_name(bibcode)
    if tipo == "pdf_leido":
        return _check_pdf_leido(stem, item, data)
    if tipo == "nota_estado":
        return _check_note_state(bibcode, item)
    if tipo == "txt_pierde":
        cadena = str(item.get("cadena") or "")
        if not cadena:
            return None, "sin `cadena`: no hay qué buscar"
        txts = cfg.copies(cfg.FULLTEXT, stem, "txt")
        if not txts:
            return None, "no hay `.txt` en disco contra el cual chequear"
        # #641 — NFC on both sides: `pdftotext` writes `ŝ` as `s` + U+0302 and the byte compare
        # called the symbol lost with 32 occurrences in the file.
        nfc = lambda x: unicodedata.normalize("NFC", x)                      # noqa: E731
        presente = any(nfc(cadena) in nfc(t.read_text(encoding="utf-8", errors="replace"))
                       for t in txts)
        return (not presente,
                (f"el `.txt` NO contiene `{cadena}`" if not presente
                 else f"el `.txt` SÍ contiene `{cadena}` — la salvedad es FALSA"))
    # pdf_paginas
    try:
        n_dicho = int(item.get("n"))
    except (TypeError, ValueError):
        return None, "sin `n` numérico: no hay qué comparar"
    pdfs = cfg.copies(cfg.PDFS, stem, "pdf")
    if not pdfs:
        return None, "no hay PDF en disco contra el cual chequear"
    # #437 — UNA implementación del conteo (`cfg.pdf_page_count`): el reemplazo de PDF necesita el
    # mismo número para la otra mitad de la misma pregunta, y la copia inline acá era el molde de
    # la segunda.
    n_real, motivo = cfg.pdf_page_count(pdfs[0])
    if n_real is None:
        return None, motivo
    return n_dicho == n_real, f"el PDF tiene {n_real} página(s) (la salvedad dice {n_dicho})"


def split_salvedades(bibcode: str, data: dict) -> tuple[list, list, list]:
    """`(verificadas, sin_verificar, falsas)` — las tres poblaciones de #213.

    A caveat is either **structured** (a map with a `tipo` from `SALVEDAD_TIPOS`: decidable, so it
    gets checked) or **prose** (a string: not decidable, so it is published marked NOT VERIFIED).
    Publishing both at the same visual level is what let a fabricated defect read as a measured
    fact, in the very section a consumer reads to decide how much to trust the extraction."""
    verificadas, prosa, falsas = [], [], []
    for item in cfg.as_list(data.get("salvedades")):
        if isinstance(item, dict):
            ok, detalle = check_salvedad(bibcode, item, data)
            # ⛔ #453 — `evidencia` es lo que el lector VIO («marca de agua en el margen de la
            # p. 1») y el chequeo no la re-deriva: re-deriva el veredicto. Estructurar una salvedad
            # sin campo donde ponerla obligaba a tirar esa prosa, sobre un artefacto versionado y
            # no regenerable (#311) que es justamente el registro de la lectura.
            ev = str(item.get("evidencia") or "").strip()
            if ok is True:
                verificadas.append(f"⚙ verificada: {detalle}" + (f" — {ev}" if ev else ""))
            elif ok is False:
                falsas.append(detalle)
            else:
                # No evaluable NO es «verificada» ni «falsa» (D-43): se publica como prosa marcada.
                prosa.append(f"{item.get('nota') or ev or item.get('tipo')} "
                             f"{cfg.NO_EVALUABLE_MARCA} {detalle})")
        elif str(item).strip():
            prosa.append(str(item).strip())
    return verificadas, prosa, falsas


def split_subject_slugs(valores: list, slug: str) -> tuple[list, list]:
    """`(métodos, slugs)` — what the extractor wrote in `methods` that is NOT a method (#404).

    The prompt asks «what does this paper say about {sujeto}» naming the subject by its SLUG, and
    the extractor hands the slug back as if it were a method of the paper. Measured on a real
    corpus: 19 of 206 extractions, across four themes — not an accident of one run. It matters
    because `methods` is «how the PAPER names it» (that is why it is normalised on compare and
    never on write, #243), and no paper writes `harps-drs`; and because the lint then reports «el
    mismo método con 2 grafías» and proposes unifying the spelling, which CONTRADICTS #243 — the
    operator is left choosing between two rules of the framework.

    ⛔ Compared by LITERAL equality against the subject's slug, never by `method_key` (#410). The
    normalised key was the first implementation and it applied the rule BACKWARDS on every theme
    whose slug IS the method's name: `method_key('ICA') == method_key('ica')`, so in the theme
    `ica` it threw away `ICA` — which is exactly how the paper writes it. Measured on the real
    corpus: 24 legitimate spellings discarded against 19 real defects, and the falses included
    `HARPS DRS` in `harps-drs`, the very theme that produced the issue. It is the same trap #243
    names: the key normalises on COMPARE, and here comparing decides what gets written, so
    normalising is writing. Literal equality separates the 19 from the 24 with no false positive.
    ⚠ NOT against the stems of `concepts/`, which the issue also suggested: a
    `methods: [pca]` that resolves to `concepts/methods/pca.md` is not a defect, it is the roll-up
    doing its job (#245 links `[[método]]` exactly when that note exists) — filtering it would
    silently disconnect every paper from every method concept it names. What no paper names is the
    subject's own identifier, and that is the measured population. ⛔ The JSON is not touched: it
    is versioned and not regenerable without re-reading the PDF (#311). The filter lives here, at
    the one gate that WRITES the note."""
    metodos, slugs = [], []
    for v in valores:
        (slugs if str(v) == slug else metodos).append(v)
    return metodos, slugs


def render_view(sujeto: str, data: dict) -> str:
    """The `## Vista — <sujeto>` section built from one extraction JSON.

    Deterministic on purpose: the same JSON has to render byte-identical, or the idempotence rule
    of the framework (`corré dos veces y hasheá`) cannot hold for this step."""
    # #239 — con `enfasis`, la lectura va en una SUB-sección dentro de la vista del sujeto. Se
    # eligió así y no partiendo el encabezado (`## Vista — X · <énfasis>`) porque `section_start` y
    # `vistas_en_cuerpo` recortan a propósito el sufijo que arranca con puntuación (AUD-178, para
    # tolerar `## Vista — X (2026-08-27)`): las dos secciones colapsarían al mismo sujeto y el
    # chequeo de coherencia pasaría **en verde** con una vista invisible.
    enfasis = str((data or {}).get("enfasis") or "").strip()
    out = [f"## Vista — {sujeto}", ""]
    if enfasis:
        out += [f"### Lente — {enfasis}", ""]
    # AUD-470 — el `$` suelto de TODA prosa que va a la nota se escapa (#457), no sólo el de las
    # salvedades: se empareja con el siguiente `$` de la nota. El span `$…$` no se toca.
    if (aporte := cfg.escape_dollars(_safe_links(str(data.get("aporte") or "").strip()))):
        out += [f"**Aporte:** {aporte}", ""]
    ejes = {k: cfg.escape_dollars(_safe_links(str(v).strip()))
            for k, v in (cfg.as_map(data.get("ejes")) or {}).items()}
    if ejes:
        # #270 — el eje contestado en VACÍO se estampa igual, con `_(sin datos)_`. Filtrándolo,
        # «se preguntó y no hay nada» era indistinguible de «nunca se preguntó», que es el mismo
        # falso limpio que #188 cierra un nivel más arriba — y sin esta línea el detector de ejes
        # faltantes nace con centenares de ítems permanentes.
        # #565 — el valor multilínea sale con la continuación SANGRADA (`cfg.axis_bullet`).
        out += ["**Ejes:**", ""] + [cfg.axis_bullet(k, str(v).strip() or SIN_DATOS)
                                    for k, v in ejes.items()] + [""]
    filas = [f for f in cfg.as_list(data.get("ground_truth")) if isinstance(f, dict)]
    if filas:
        # «Localizador», no «Línea» (#195): la columna ya no lleva sólo un nº de línea del `.txt`.
        # Un valor levantado de una tabla-imagen se cita por PÁGINA del PDF y una lectura de
        # gráfico por `Fig. N, p. M` — llamar «Línea» a eso es la misma mentira de encabezado que
        # #200 corrige en el bloque de verificación. La CLAVE del JSON sigue siendo `linea`: el
        # artefacto vive en `build/` y renombrarla dejaría mudas las extracciones en vuelo.
        out += ["| " + " | ".join(lb.VISTA_COLS) + " |", "|" + "---|" * len(lb.VISTA_COLS)]
        for f in filas:
            # #240 — `cfg.escape_cell` ANTES de armar la fila: la prosa del extractor trae `|`
            # todo el tiempo (matemática, columnas transcritas de una tabla del paper, una
            # alternación de `grep`) y un `|` crudo PARTE la fila — las celdas de más no se
            # renderizan, así que una afirmación citada y verificada queda invisible para el lector
            # mientras el lint sigue contando su fila. Medido: 19 filas en 13 notas de un tema.
            # ⚠ `escape_cell` PRIMERO: con el `$` ya escapado su regex de span emparejaría el `\$`.
            celdas = [cfg.escape_dollars(cfg.escape_cell(_safe_links(str(f.get(k) or "—").strip())))
                      or "—"
                      for k in ("que", "valor", "linea", "regimen", "segunda_mano")]
            out.append("| " + " | ".join(celdas) + " |")
        out.append("")
    if (hueco := cfg.escape_dollars(_safe_links(str(data.get("hueco") or "").strip()))):
        out += [f"**Hueco:** {hueco}", ""]
    # #213 — dos bloques, no uno: la salvedad CHEQUEADA contra el archivo y la que es juicio del
    # extractor no pueden publicarse al mismo nivel visual. Ésta es la sección que el consumidor lee
    # para saber cuánto confiar en la extracción, y un defecto inventado ahí le dice que la fuente
    # está rota donde no lo está. Las FALSAS no se publican: las filtró el cosechador y las gritó.
    out += render_salvedades(data)
    return "\n".join(out).rstrip("\n") + "\n"


#: #453 · las dos marcas que abren el bloque de salvedades en la nota. Son el límite del
#: re-estampado acotado, así que el que las escribe y el que las busca son el MISMO literal — y
#: desde #454 también las leen los dos gates de citas, así que viven en `lib_quotes`.
SALVEDAD_MARCAS = cfg.SALVEDAD_MARCAS


def render_salvedades(data: dict) -> list:
    """The two caveat blocks of a view, as lines (#213). ONE implementation (#453).

    Split out of `render_view` because the acotado re-stamp needs exactly this and nothing else:
    a second renderer of «how a caveat looks in the note» is how the two drift, and here they would
    drift into the note the lint reads."""
    verificadas, prosa, _falsas = split_salvedades(str(data.get("bibcode") or ""), data)
    out = []
    # #457 — el `$` suelto se escapa, como el `|` de una celda (#240): Obsidian lo lee como apertura
    # de matemática y se empareja con el siguiente `$` de la nota. Medido: la línea de copyright de
    # IEEE (`1070-9908/04$20.00 © 2004 IEEE`) en una nota con 31 `$` más.
    def _bullet(x):
        """One caveat as a list item, with its links kept and its stray `$` escaped (#457)."""
        return f"- {cfg.escape_dollars(_safe_links(x))}"
    if verificadas:
        out += [SALVEDAD_MARCAS[0], ""] + [_bullet(s) for s in verificadas] + [""]
    if prosa:
        out += [SALVEDAD_MARCAS[1], ""] + [_bullet(s) for s in prosa] + [""]
    return out


def _norm(texto: str) -> str:
    return "\n".join(ln.rstrip() for ln in texto.strip().splitlines() if ln.strip())


# #216 — la implementación vive en `lib_config` (dos consumidores: esto y el detector de
# duplicados). El nombre local se conserva para no tocar a sus llamadores.
section_span = cfg.section_span


#: #124 — la mitad SIEMPRE cierta: este `## Abstract` lo transcribió el modelo del PDF, no es la
#: copia de catálogo, y el contrato hace descansar en esa distinción que la sección sea la capa
#: auditable del cuerpo (AUD-203 / INV-110).
TRANSCRITO = "_(transcrito del PDF por la extracción — no es la copia de catálogo.)_"
#: La segunda mitad sólo vale si el campo ESTÁ (#416).
TRANSCRITO_SIN_ABSTRACT = (
    "_(transcrito del PDF por la extracción — no es la copia de catálogo; el frontmatter sigue "
    "declarando `sin_abstract` porque así se **clasificó** el paper.)_")


def transcribed_note(fm: dict) -> str:
    """The line above a PDF-transcribed `## Abstract`, with its second half CONDITIONED (#416).

    The distinction it draws is real and always true: a transcription is not the catalogue copy.
    What was not true is the clause that followed it — «the note still declares `sin_abstract`» —
    stamped unconditionally over a field the note almost never has. Measured on a real vault: of
    the 27 notes carrying the line, **26 had no `sin_abstract` in their frontmatter**, and the
    whole vault had exactly one note with the field populated.

    The reason is structural: `sin_abstract` is written by the DISCOVERY lane (`query_ads`,
    `openalex`, `search_arxiv`, copied into the stub by `make_notes` only when it comes), while the
    line is stamped by the HARVEST lane, which never read it — and in an off-ADS theme declared
    through `sources:` none of those three ever runs, so the field cannot exist and the line
    invoked it anyway. A sentence that asserts something about the note's OWN frontmatter is the
    easiest kind to believe without checking, which is what makes it worse than an empty map."""
    return TRANSCRITO_SIN_ABSTRACT if fm.get("sin_abstract") else TRANSCRITO


def stamp_reading_aids(dest: Path, data: dict, *, force: bool = False) -> bool:
    """`## Traducción del abstract`, `## Conclusiones` y su traducción — las ayudas de lectura (#124).

    ⚠ **Las traducciones NO se llaman `## Abstract (es)`.** Ese nombre hacía de `## Abstract` un
    **prefijo** del suyo, y `section_start` tolera a propósito un sufijo que arranca con puntuación
    —lo necesita para `## Vista — tau Ceti (2026-08-27)`—. Medido el 2026-08-28: con sólo la
    traducción en la nota, el guard del verbatim la daba por el original y **no lo estampaba nunca**,
    dejando a `note_lens_text` (el insumo del diff de lente offline, D-49) sin abstract para siempre.
    Es la trampa de prefijo de #176 instanciada en el vocabulario propio del framework: se saca
    renombrando, no aflojando el cortador.

    POR QUÉ. La **vista** es lenteada: dice qué aporta el paper *a ese sujeto*. Las conclusiones son
    lo que el paper afirma **sin lente**, y por eso no son redundantes — son lo que hace barata una
    **segunda vista** cuando otro sujeto reclama el mismo paper, que no es un caso raro: medido
    (#188), **141 de 908** notas las reclaman 2+ sujetos y ninguna tiene una segunda extracción.
    Y desde #205 pesa más, porque abrir el PDF es lo caro: tener las afirmaciones del paper en la
    nota evita re-abrirlo.

    ⛔ **Son ayuda de lectura, nunca fuente de la que citar.** Van en `SECCIONES_ESTAMPADAS`, así que
    `verify-citations` no las mira — una traducción no es una afirmación de la bóveda y no hay qué
    contrastar contra la fuente. La red está aguas abajo: lo que de acá llegue a una **ficha** sí se
    verifica contra el PDF, así que un error propagado desde una mala traducción se caza ahí. Si
    citás, citás del original con su página.

    ⚠ **El original no se pisa.** El `## Abstract` verbatim es la capa auditable del cuerpo (copia
    de catálogo) y `cfg.note_lens_text` lo lee para el diff de lente offline (D-49); la traducción
    va **al lado**, en su propia sección.

    ⚠ **Documento largo: sin conclusiones.** Una fuente `unidad_cita: pagina` —un libro, un
    handbook— no tiene "conclusiones" como sección, y transcribir algo que no existe fabricaría una
    sección con contenido inventado. Es una exclusión estructural, no un umbral de largo (que sería
    un corte sin calibrar, y de eso este repo ya se quemó tres veces).

    Idempotente y quirúrgico: cada sección se escribe sola y sin tocar el resto. ⛔ **Completa, no
    pisa (#569):** una sección ya escrita sólo se reemplaza con `force` (`--paper --force`)."""
    texto_nota = dest.read_text(encoding="utf-8")
    fm = cfg.split_fm(texto_nota)
    largo = cfg.long_document(fm)
    piezas = []
    # `## Abstract` verbatim: el abstract tiene DOS fuentes y nada más (decidido con el usuario,
    # 2026-08-28) — **ADS**, que lo estampa `make_notes` como copia de máquina, o **el PDF**, vía el
    # extractor. No se pisa un abstract de catálogo con una transcripción del modelo.
    # Se rellena en dos casos: la sección **falta** (nota off-ADS, que no tiene catálogo del que
    # copiar) o está con el **placeholder** `_(no disponible)_` (ADS no lo devolvió). Sin el segundo
    # caso el placeholder sería permanente, porque el guard vería la sección y no la tocaría nunca.
    # ⛔ El guard de «todavía tiene el placeholder» lo decide `cfg.abstract_pending`, que es la
    # ÚNICA implementación de esa regla (#413): acá y en `--fill-abstracts` estaba escrito dos
    # veces, que es la familia que la red 10 caza.
    _ini = cfg.section_start(texto_nota, "## Abstract")
    if _ini < 0 or cfg.abstract_pending(texto_nota):
        # ⛔ AUD-203 / INV-110 — el abstract que llega por acá lo **transcribió el modelo del PDF**,
        # no es la copia de catálogo, y el contrato hace descansar en esa distinción que
        # `## Abstract` sea la capa **auditable** del cuerpo. Sin decirlo, las dos se leen igual y
        # el lector no tiene cómo saber cuál está mirando. Y el frontmatter sigue declarando
        # `sin_abstract: true` —que es historia y NO se toca: describe con qué se **clasificó** el
        # paper (título + keywords y nada más), no qué tiene la nota hoy—, así que sin esta línea la
        # nota se contradice a sí misma a la vista.
        if (_abs := cfg.escape_dollars(str(data.get("abstract") or "").strip())):
            _abs = f"{transcribed_note(fm or {})}\n\n{_abs}"
        piezas.append(("## Abstract", _abs))
    piezas.append(("## Traducción del abstract", data.get("abstract_es")))
    if not largo:
        piezas += [("## Conclusiones", data.get("conclusiones")),
                   ("## Traducción de las conclusiones", data.get("conclusiones_es"))]
    toco = False
    for header, texto in piezas:
        # Ausente = no consta: no se crea una sección vacía. Un `## Conclusiones` en blanco se
        # leería como «el paper no concluye nada», que no es lo mismo que «nadie las transcribió».
        if not (limpio := str(texto or "").strip()):
            continue
        # AUD-470 — prosa que va a la nota: el `$` suelto se escapa (#457). El `## Abstract` que
        # llega ACÁ lo transcribió el modelo del PDF, no es el verbatim de catálogo; y escapar no
        # cambia lo que se ve. Idempotente: el `\$` ya escapado no se re-escapa.
        limpio = cfg.escape_dollars(limpio)
        # @inv INV-160
        # ⛔ #600 — the same guard as the view (#526): text a verification refuted does not come
        # back into the note through the reading aids either, with or without `--force`.
        if (_ref := cfg.refuted_in(data, limpio)):
            cfg.print_seguro(f"  ⛔ {dest.stem}: `{header}` NO se escribe — la extracción lleva "
                             f"texto refutado (`_refutado`): "
                             + "; ".join(f"«{e.get('texto')}» por {e.get('por')}" for e in _ref))
            continue
        # ⛔ #569 — the aids are ONE per note, the readings are many (one per subject and lens, and
        # the same paper read from several themes). Replacing on every harvest made the last JSON
        # harvested win: measured, re-harvesting four unchanged themes rewrote 17 notes (+94/−188),
        # a 45-line `## Conclusiones` down to 11. So a section already written is filled, never
        # replaced, unless `--force` (which requires `--paper`, like the dated reading, #395).
        if (not force and header != "## Abstract"   # its own guard above fills the placeholder
                and (_sp := section_span(texto_nota, header)) is not None):
            _ya = texto_nota[_sp[0]:_sp[1]].split("\n", 1)[1:]
            if _ya and _ya[0].strip():
                if _ya[0].strip() != limpio:
                    cfg.print_seguro(f"  ⚠ {dest.stem}: `{header}` ya está escrita y esta lectura "
                                     f"trae otra — no se pisa (#569); con --paper --force, sí")
                continue
        if upsert_section(dest, header, f"{header}\n{limpio}\n"):
            toco = True
    return toco


def conclusions_hatch_proposal(texto_nota: str, data: dict, stem: str) -> str | None:
    """The `sin_conclusiones` line to paste when the reading came back without conclusions (#538).

    Proposes, never writes: whether the source really lacks the section is the reader's call, and
    the escape hatch needs a motive a person writes. Exactly when the lint asks for it: the same
    predicate, `cfg.conclusions_owed` (#611); `stem` names the PDF looked for on disk."""
    pdf = cfg.pdf_slug(stem) is not None
    if str(data.get("conclusiones") or "").strip() or not cfg.conclusions_owed(
            cfg.split_fm(texto_nota) or {}, texto_nota, pdf):
        return None
    return 'sin_conclusiones: "<motivo: p. ej. Letter que cierra en la discusión>"'


#: #546 — how an extractor says the source has no conclusions section (the prompt asks it to name
#: the closing section in `salvedades`): «cierra con la Discusión», «sin sección de conclusiones».
#: ⚠ The ABSENCE phrase, not the word: measured on a real vault, bare `conclusi` also caught 10
#: caveats about conclusions that overstate the body (the prompt's conclusions-vs-body check).
_SIN_CONCLUSIONES_RE = re.compile(
    r"(?:no tiene|sin|carece de)\s+(?:una\s+)?secci[oó]n\s+(?:de\s+)?conclusi"
    r"|\b(?:cierra|termina)\s+(?:con|en)\s+(?:la\s+)?secci[oó]n", re.I)


def conclusions_conflict(texto_nota: str, data: dict) -> str | None:
    """The caveat of a reading that says «no conclusions» while the note publishes them (#546).

    #538 only looked forward (no `## Conclusiones` yet). An older reading may have copied the
    Discussion there; a new one that comes back empty AND says so in `salvedades` contradicts it,
    and nobody saw. The empty field alone is not the signal —a reader may skip re-transcribing what
    the note has— so it takes the declaration. Proposes, never writes: which reading is right is
    decided looking at the PDF."""
    fm = cfg.split_fm(texto_nota) or {}
    if (cfg.long_document(fm) or "sin_conclusiones" in fm
            or str(data.get("conclusiones") or "").strip()
            or cfg.section_start(texto_nota, "## Conclusiones") < 0):
        return None
    return next((str(x).strip() for x in cfg.as_list(data.get("salvedades"))
                 if isinstance(x, str) and _SIN_CONCLUSIONES_RE.search(x)), None)


def theme_decision_proposals(fm: dict, data: dict, hoy: str, texto_nota: str = "") -> list:
    """`(key, entry)` to paste for each theme the reader said the paper touches and nobody decided
    yet (#558): the `- {…}` line goes UNDER that frontmatter key (#610). `aporta: false` → `no_sintetizado`, `true` → `cola_tema` dated today. Proposes,
    never writes: the decision is the user's, the reader only saw one paper. The line carries the
    indentation of the list already in `texto_nota`, so it pastes as is (#632, #626)."""
    decididos = cfg.no_sintetizado_subjects(fm) | cfg.cola_tema_subjects(fm)
    out = []
    for t in cfg.as_list(data.get("temas")):
        t = cfg.as_map(t)
        tema, motivo = str(t.get("tema") or "").strip(), cfg.declared_motive(t.get("motivo"))
        if not tema or not motivo or tema in decididos or not isinstance(t.get("aporta"), bool):
            continue
        clave, e = (("cola_tema", {"tema": tema, "fecha": hoy, "motivo": motivo}) if t["aporta"]
                    else ("no_sintetizado", {"sujeto": tema, "motivo": motivo}))
        # #610: the ENTRY alone, named with its key — `clave: - {…}` on one line does not parse,
        # and re-printing the key would duplicate it in a note that already has the list
        out.append((clave, _list_indent(texto_nota, clave)
                    + cfg.paste_yaml(clave, [e], flow=True).split("\n")[1].strip()))
    return out


def _list_indent(texto_nota: str, clave: str) -> str:
    """The indentation of the `- ` items under `clave:` in the note's frontmatter, or `""`."""
    m = re.search(rf"^{re.escape(clave)}:[ \t]*\n([ \t]*)- ", (cfg.frontmatter_span(texto_nota)
                                                            or ("",))[0], re.M)
    return m.group(1) if m else ""


def upsert_section(dest: Path, header: str, cuerpo: str) -> bool:
    """Reemplaza la sección `header` si existe; si no, la agrega **antes de la primera `## Vista`**.

    El orden importa para leer: las ayudas de lectura van arriba de la vista, no al final después
    del bloque de verificación. Si no hay vista todavía, va al final."""
    text = dest.read_text(encoding="utf-8")
    span = section_span(text, header)
    if span is not None:
        ini, fin = span
        # #379 — REHÚSA si el span a descartar contiene algo que no es de esta sección. Reemplazaba
        # de `ini` a `fin` sin mirar qué se llevaba, y cuando un backfill anterior dejó la cabecera
        # ADENTRO (#378) se la llevó puesta: 6 de 169 notas en UNA corrida, sin aviso y con el lint
        # en exit 0. La doctrina ya estaba escrita dos veces —#244 y #284— y ninguna cubría el
        # cuerpo de la nota; el modo de falla es el que la regla de método declara peor: una promesa
        # que el sistema deja de cumplir en silencio. Grita con el archivo, como #213 con la
        # salvedad falsa, en vez de escribir y callar.
        # ⚠ `find_header_line` se corre sobre la NOTA ENTERA y después se mira si su span cae
        # adentro: sobre el fragmento devuelve None siempre (necesita el frontmatter para acotar),
        # y ahí la guarda no dispararía nunca — un detector que no puede fallar se lee como
        # cobertura. La fuente de verdad de «qué es la cabecera» sigue siendo una (#48).
        cab = mn.header_line_anywhere(text)
        descarta = text[ini:fin]
        ajeno = ("la línea de cabecera" if cab and ini <= cab[0] < fin
                 else "un blockquote" if any(ln.lstrip().startswith(">")
                                             for ln in descarta.splitlines()) else "")
        if ajeno:
            cfg.print_seguro(f"  ⛔ {dest.name}: `{header}` contiene {ajeno} — reemplazarla la "
                             f"borraría. NO se escribe: movela a su lugar a mano (fuera de "
                             f"`{header}`) y volvé a cosechar (#379)")
            return False
        nuevo = text[:ini] + cuerpo.rstrip("\n") + "\n\n" + text[fin:]
    else:
        corte = text.find("\n## Vista — ")
        punto = len(text) if corte < 0 else corte + 1
        nuevo = text[:punto].rstrip("\n") + "\n\n" + cuerpo.rstrip("\n") + "\n\n" + text[punto:]
    if nuevo == text:
        return False
    cfg.write_text_atomic(dest, nuevo)
    return True


def _lens_span(seccion: str, enfasis: str) -> tuple | None:
    """Span of the `### Lente — <énfasis>` sub-section inside a view section, or `None` (#239)."""
    # #506: the shared cutter, not a bare `find` — `ruido` is a prefix of `ruido-rosa`
    ini = cfg.section_start(seccion, f"### Lente — {enfasis}")
    if ini < 0:
        return None
    fin = seccion.find("\n### ", ini + 1)
    return (ini, len(seccion) if fin < 0 else fin + 1)


def _write_lens_subsection(dest: Path, text: str, sujeto: str, enfasis: str, cuerpo: str, *,
                           force: bool) -> bool:
    """Write one `### Lente — <énfasis>` inside `## Vista — <sujeto>`, without touching the rest.

    The view section is created if missing; an existing sub-section with prose is NOT overwritten
    without `force` — same rule as the whole section, one level down."""
    span = section_span(text, f"## Vista — {sujeto}")
    if span is None:
        nuevo = text.rstrip("\n") + "\n\n" + cuerpo.rstrip("\n") + "\n"
    else:
        ini, fin = span
        seccion = text[ini:fin]
        sub = _lens_span(seccion, enfasis)
        # el cuerpo trae el `## Vista — X` arriba; acá se escribe SÓLO la sub-sección
        solo_sub = cuerpo[cuerpo.find(f"### Lente — {enfasis}"):] if f"### Lente — {enfasis}" in cuerpo else cuerpo
        if sub is None:
            seccion_nueva = seccion.rstrip("\n") + "\n\n" + solo_sub.rstrip("\n") + "\n"
        else:
            s_ini, s_fin = sub
            if not force and _norm(seccion[s_ini:s_fin]) != _norm(solo_sub):
                cfg.print_seguro(
                    f"  ⚠ {dest.name}: `### Lente — {enfasis}` de «{sujeto}» ya tiene prosa → NO se "
                    f"pisa (usá --force; sus anclas de verificación se vencen)")
                return False
            seccion_nueva = seccion[:s_ini] + solo_sub.rstrip("\n") + "\n" + seccion[s_fin:]
        sep = "\n" if fin < len(text) else ""
        nuevo = text[:ini] + seccion_nueva.rstrip("\n") + "\n" + sep + text[fin:]
    if nuevo == text:
        return False
    cfg.write_text_atomic(dest, nuevo)
    return True


def write_view_section(dest: Path, sujeto: str, cuerpo: str, *,
                       force: bool = False, enfasis: str = "") -> bool:
    """Escribe la sección de la vista. Devuelve True si tocó el archivo.

    ⛔ Sólo pisa mientras la sección sigue siendo **la plantilla del stub** (se compara contra
    `make_notes.vista_block`, la misma fuente que la escribió). Prosa ya redactada no se toca sin
    `--force`: puede estar verificada, y sus anclas cuelgan del texto exacto.

    #239 — con `enfasis`, la unidad que se escribe es la **sub-sección** `### Lente — <énfasis>`
    DENTRO de la vista del sujeto: dos lecturas del mismo sujeto con lentes distintas conviven, y
    ninguna pisa a la otra. Una sub-sección con prosa tampoco se pisa sin `--force`."""
    text = dest.read_text(encoding="utf-8")
    if enfasis:
        return _write_lens_subsection(dest, text, sujeto, enfasis, cuerpo, force=force)
    span = section_span(text, f"## Vista — {sujeto}")
    if span is None:
        nuevo = text.rstrip("\n") + "\n\n" + cuerpo
    else:
        ini, fin = span
        actual = text[ini:fin]
        # #581 — the status line (`mn.vista_block`) is overwritable: the reading being written now
        # makes it false.
        if not force and not mn.is_view_status_line(text, sujeto):
            # AUD-200: esto se contaba como «sin cambios». Es una NEGATIVA —la sección ya tiene
            # prosa redactada, cuyas anclas cuelgan del texto exacto— y el operador tiene que
            # saber que la vista nueva NO quedó escrita; si no, la cosecha se lee como completa.
            cfg.print_seguro(
                f"  ⚠ {dest.name}: `## Vista — {sujeto}` ya tiene prosa redactada → NO se pisa "
                f"(usá --force si la querés reemplazar; sus anclas de verificación se vencen)")
            return False
        # #260: mismo splice, mismo hazard — `section_span` devuelve el fin EN el `## ` siguiente.
        sep = "\n\n" if fin < len(text) else "\n"
        nuevo = text[:ini] + cuerpo.rstrip("\n") + sep + text[fin:]
    if nuevo == text:
        return False
    cfg.write_text_atomic(dest, nuevo)
    return True


class ViewUpsertError(RuntimeError):
    """The view could not be declared in `vistas[]` — the note's frontmatter is unusable.

    Distinct from «nothing to change», which is the normal idempotent case.  @inv INV-139"""


#: #420 · los campos de una vista que dicen que la LECTURA ocurrió — los únicos cuyo reemplazo
#: bajo `--force` se declara en `previa`. `lente` y `enfasis` describen lo que se PREGUNTÓ, y
#: corregirlos es una migración (#395), no una lectura nueva.
CAMPOS_DE_LECTURA = ("fecha", "fuente", "txt")


def _same_txt(stem: str, a: str, b: str) -> bool:
    """Whether slugs `a` and `b` both hold this paper's `.txt` with identical bytes (#567).

    Two `txt` values that name the same text are the same reading: the slug only says WHICH copy,
    and D-18 copies the `.txt` between slugs on purpose."""
    pa, pb = cfg.FULLTEXT / a / f"{stem}.txt", cfg.FULLTEXT / b / f"{stem}.txt"
    return pa.is_file() and pb.is_file() and pa.read_bytes() == pb.read_bytes()


def upsert_view(dest: Path, vista: dict, *, force: bool = False, derived: tuple = ()) -> bool:
    """Mergea `vista` en `vistas[]` del frontmatter, por `(sujeto, enfasis)`. True si modificó.

    #567 · `derived` names the keys the CALLER fabricated (`fecha` = the harvest day, `lente`
    recomputed when the extraction does not declare one) rather than read from the extraction:
    without `force`, an already-written value of those keys wins and is not a clash — re-running
    the harvester on the same reading is «nothing to change». A `txt` naming another slug whose
    `.txt` is byte-identical is not a clash either (`_same_txt`).

    Reescribe **sólo el bloque `vistas:`**, dejando el resto del frontmatter byte a byte — mismo
    criterio que `merge_frontmatter_list`: ahí abajo hay campos que tocó la extracción LLM.

    ⛔ **Un `False` significa una sola cosa: no había nada que cambiar** (AUD-200 / INV-139). Los
    tres estados de *no pude* —sin frontmatter, frontmatter sin cerrar, YAML roto— levantan
    `ViewUpsertError`, porque el llamador los contaba como «sin cambios» y **escribía igual la
    sección del cuerpo**: la nota quedaba con `## Vista — X` y sin la entrada en `vistas[]`, que es
    justo la incoherencia que el lint bloquea. Declarar la lectura y escribirla son una operación,
    no dos."""
    text = dest.read_text(encoding="utf-8")
    lim = cfg.fm_bounds(text)                   # AUD-147: BOM y `---` con espacio final
    if lim is None:
        raise ViewUpsertError("el frontmatter no cierra con `---`"
                              if text.lstrip(cfg.BOM).startswith("---\n")
                              else "la nota no arranca con frontmatter")
    data, motivo = cfg.parse_fm_block(text[lim[0]:lim[1]])
    if data is None:
        raise ViewUpsertError(motivo)
    # @inv INV-53
    # #654 — an entry that is not a map stays where it was: the lint blocks it (`load_vistas`), and
    # writing back only the maps erased it together with the evidence of that blocker.
    previas = cfg.as_entries(data.get("vistas"))     # #662: a loose scalar is kept too
    nuevas, visto = [], False
    for v in previas:
        if not isinstance(v, dict):
            nuevas.append(v)
            continue
        # #239 — la identidad de una vista es `(sujeto, enfasis)`, no el sujeto a secas. Con la
        # clave vieja, una segunda lectura del mismo sujeto con OTRA lente entraba por esta rama y
        # `{**v, **vista}` **pisaba la anterior en silencio**: no es que la segunda lectura no
        # estuviera soportada, es que era destructiva.
        if cfg.vista_key(v) == cfg.vista_key(vista):
            # Y aun con la MISMA clave el merge es add-only: completa lo que falta (`fecha`, `txt`)
            # y **rehúsa** cambiar un valor ya escrito. Un valor distinto bajo la misma clave es
            # otra lectura mal declarada, y resolverla en silencio es lo que este issue arregla.
            choques = [k for k, nuevo in vista.items()
                       if k in v and str(v[k] or "").strip()
                       and str(nuevo or "").strip() != str(v[k] or "").strip()
                       and not (k == "txt" and _same_txt(dest.stem, str(v[k]).strip(),
                                                         str(nuevo or "").strip()))
                       and (force or k not in derived)]
            if choques and not force:
                raise ViewUpsertError(
                    f"la vista de «{vista['sujeto']}»"
                    + (f" (lente «{vista['enfasis']}»)" if vista.get("enfasis") else "")
                    + f" ya declara otro valor en {', '.join(sorted(choques))}: si es otra lectura, "
                      f"declarala con su propio `enfasis`; si querés reemplazarla, --force")
            # ⛔ Sólo los campos que dicen que la LECTURA ocurrió (D-18). Un `lente` reemplazado
            # es una migración de lo que se PREGUNTÓ (#395, `--restamp-lente`), no una lectura
            # nueva: marcarlo con `previa` afirmaría un reemplazo que no hubo, en 209 slots.
            reemplazo = [k for k in choques if k in CAMPOS_DE_LECTURA]
            if force and reemplazo:
                # ⛔ #420 — el reemplazo se DECLARA, no se pisa en silencio. El caso que lo pide es
                # el ascenso que #207 prescribe: una vista `fuente: abstract` es una lectura
                # degradada Y DECLARADA, así que cerrar esa degradación —conseguir el PDF y
                # re-leer— tiene que quedar dicho, con la fecha vieja al lado. Sin esto, la única
                # huella de que hubo una lectura anterior es que la fecha cambió, y eso es
                # indistinguible de un re-estampado espurio (D-18: la fecha dice que la lectura
                # OCURRIÓ).
                # ⚠ Guarda el estado inmediatamente anterior, no una historia: un ascenso
                # abstract → pdf pasa una vez, y la traza larga vive en el `log`.
                nuevas.append({**v, **vista, "previa": {k: v[k] for k in sorted(reemplazo)}})
            else:
                nuevas.append({**v, **vista} if force else {**vista, **v})
            visto = True
        else:
            nuevas.append(v)
    if not visto:
        nuevas = cfg.append_entry(nuevas, vista)
    nuevas = [cfg.vista_fecha_str(v) if isinstance(v, dict) else v   # #481: la fecha como str
              for v in nuevas]
    # @inv INV-145
    # ⛔ #602 — a dated reading closes its subject's `no_vista` (#581, `_drop_no_vista`), and the
    # judgement it carried is not lost: the view that closes it keeps the motive in
    # `previa_no_vista` (D-52, the `previa` of an annulled triage decision). A hatch is a DECISION;
    # the bibtex and source hatches describe a STATE that stopped being true and are just dropped.
    if str(vista.get("fecha") or "").strip():
        if (_cierra := [str(x.get("motivo") or "").strip() for x in cfg.as_list(data.get("no_vista"))
                        if isinstance(x, dict)
                        and str(x.get("sujeto") or "").strip() == vista["sujeto"]]):
            nuevas = [{**v, "previa_no_vista": "; ".join(_cierra)}
                      if isinstance(v, dict) and cfg.vista_key(v) == cfg.vista_key(vista) else v
                      for v in nuevas]
    if nuevas == previas:
        return False
    # #625 — el escritor único: reemplaza el bloque `vistas:` en su lugar y re-parsea antes de
    # escribir. Si el resultado no parsearía, NO se escribió: es un «no pude», y el llamador no
    # puede escribir la sección del cuerpo (AUD-200).
    if cfg.stamp_fm_fields(dest, {"vistas": nuevas}) is None:
        raise ViewUpsertError("escribir `vistas` dejaría el frontmatter sin parsear")
    if str(vista.get("fecha") or "").strip():
        _drop_no_vista(dest, vista["sujeto"], data.get("no_vista"))
    return True


def _drop_no_vista(dest: Path, sujeto: str, no_vista) -> None:
    """The reading just stamped closes the `no_vista` hatch of its subject (#581).

    `no_vista` says «not read from here» and the dated view says the opposite; leaving both re-creates
    the form error `load_no_vista` rejects. The writer of the reading is the one that knows, so it
    drops the hatch and prints the motive it carried — the decision was about a reading that now
    exists. Only the maps of THIS subject go: any other entry, a malformed one included, stays
    (#654)."""
    entradas = cfg.as_list(no_vista)
    resto = [x for x in entradas
             if not isinstance(x, dict) or str(x.get("sujeto") or "").strip() != sujeto]
    if len(resto) == len(entradas):
        return
    if resto:
        cfg.stamp_fm_fields(dest, {"no_vista": resto})
    elif not cfg.drop_fm_keys(dest, "no_vista"):
        return          # #475: refused (it says why); the lint then blocks the pair (#581)
    for x in entradas:
        if x not in resto:
            cfg.print_seguro(f"  → {dest.name}: la lectura de «{sujeto}» cierra su `no_vista` "
                             f"(«{str(x.get('motivo') or '').strip()}») — se saca (#581)")


def bring_fulltext(slug: str, bibcode: str, *, dry_run: bool = False) -> bool:
    """Trae el `.txt` del paper al slug del sujeto si ya está bajo otro (D-18). True si copió
    (con `dry_run`, si copiaría: #507)."""
    destino = cfg.FULLTEXT / slug / f"{bibcode}.txt"
    if destino.exists():
        return False
    origen = cfg.artefacto_en_otro_slug(cfg.FULLTEXT, slug, bibcode, ".txt")
    if origen is None:
        return False
    if dry_run:
        return True
    destino.parent.mkdir(parents=True, exist_ok=True)
    # Atómico (D-53 / INV-90), como el mismo atajo en `extract_fulltext`: un `shutil.copy2` al
    # destino final deja un `.txt` torn si el proceso muere a mitad, y `raw/` es inmutable — el
    # archivo roto se queda. El guard de escrituras directas lo caza, y acá cazó esto.
    cfg.write_bytes_atomic(destino, origen.read_bytes())
    return True


def merge_data_pointers(dest, data: dict) -> bool:
    """Add to the note the public data its paper publishes (`data_availability`, #424/#726).

    Add-only: a dataset already in the note —same DOI or URL— is not touched, whoever wrote it. An
    entry that cannot be followed or checked is named and left out: the extraction keeps it."""
    actuales = cfg.as_list(cfg.split_fm(dest.read_text(encoding="utf-8")).get("data_availability"))

    def ref(d):
        """What identifies a dataset: its bare DOI, or its URL."""
        return (cfg.bare_doi(cfg.signature_text(d, "doi")) or cfg.signature_text(d, "url")
                if isinstance(d, dict) else None)
    vistos, nuevos = {ref(d) for d in actuales}, []
    for d in cfg.as_list(data.get("data_availability")):
        if faltan := cfg.data_pointer_gaps(d):
            cfg.print_seguro(f"  ⚠ {dest.stem}: entrada de `data_availability` sin "
                             f"{', '.join(faltan)}: no se agrega (#424)")
        elif ref(d) not in vistos:
            vistos.add(ref(d))
            nuevos.append({k: cfg.signature_text(d, k) for k in ("doi", "url", "que", "localizador")
                           if cfg.signature_text(d, k)})
    return bool(nuevos) and bool(cfg.stamp_fm_fields(dest, {"data_availability": actuales + nuevos}))


def harvest(slug: str, *, theme: bool = False, force: bool = False,
            paper: str | None = None, dry_run: bool = False) -> dict:
    """Cosecha las extracciones de `slug` —o sólo la de `paper`—. Devuelve los contadores.

    ⛔ `force` es destructivo por definición (reemplaza `fecha`/`fuente` de una lectura que ya
    ocurrió), así que tiene alcance por UNIDAD (#420): sin `paper` re-estamparía todas las vistas
    del slug, incluidas las verificadas — medido, 36/45/21 vistas con fecha en los tres slugs donde
    hacía falta ascender una sola. Es el mismo alcance que ya tenían `fetch_bibtex --paper` y
    `check_retractions --paper`.

    The source directory is NOT a parameter (AUD-284): this is the only gate that runs
    `is_extraction` (INV-103), and an external `src` would let it harvest from an unversioned
    directory — exactly what #311 forbids. No caller ever passed one.

    ⛔ `dry_run` (#507) writes NOTHING: every writer runs on a scratch COPY of the note, so the
    preview announces exactly what a real run would write (same writers, same guards), and prints
    the line delta of each extraction (one scratch copy per note, so a second lens of the same
    bibcode runs on what the first wrote, AUD-505). Until #507 the flag reached only `--restamp-salvedades` and a
    «preview» of the harvest wrote 5 files, +177 lines."""
    src = cfg.EXTRACCION / slug              # #311: versionadas, no en `build/`
    n = {"cosechadas": 0, "rechazadas": 0, "sin_nota": 0, "sin_cambios": 0, "txt_traidos": 0,
         "slug_en_methods": 0, "excluidas": 0}
    if not src.exists():
        cfg.print_seguro(f"  (sin {src}; nada que cosechar)")
        return n
    # #307 — la `lente` de la vista guarda LOS EJES QUE SE PREGUNTARON, que es lo que hace posible
    # el diff de D-49 a nivel de lectura. Con ejes propios del tema, registrar las facetas globales
    # describiría una lectura que no ocurrió.
    _tmeta = None
    try:
        _tmeta = cfg.theme_by_slug(slug)[1] if theme else None
    except (KeyError, RuntimeError):
        _tmeta = None
    lente = cfg.theme_axes(_tmeta)
    if lente is None:
        lente = mn.objective_lens()[0]
    hoy = _dt.date.today().isoformat()
    refutados: list = []               # #212 · (bibcode, [sujetos]) — para el aviso de cierre
    salvedades_falsas: list = []       # #213 · (bibcode, detalle) — chequeadas y desmentidas
    citas_dudosas: list = []           # #359 · (bibcode, cita) — el `.txt` contradice a la extracción
    # #371 — la identidad de una VISTA es el par `(sujeto, enfasis)`, y desde que el nombre del
    # archivo sale de la lente puede haber varios JSON del mismo bibcode. Dos que declaren el mismo
    # par compiten por la misma sub-sección y el cosechador escribiría una y después la otra sin
    # decir nada. AVISA y no rechaza: las dos son artefactos caros (#311) y cuál gana lo decide
    # quien las produjo.
    vistos_par: dict = {}
    archivos = list(cfg.iter_extractions(slug))     # #693: one walk (#675)
    if paper:
        # #693 — by the bibcode INSIDE (#374), like `restamp_salvedades`: the file name is not the
        # identity. A `--paper` that matches nothing SAYS so (D-43) instead of harvesting zero.
        archivos = [(a, d) for a, d in archivos if d and cfg.extraction_identity(d) == paper]
        if not archivos:
            cfg.print_seguro(f"  (sin extracción de `{paper}` en {src}; nada que cosechar)")
            return n
    scratch = tempfile.TemporaryDirectory(prefix="harvest-dry-run-") if dry_run else None
    dropeados = cfg.dropped_from_subject(slug)
    for archivo, data in archivos:
        if data is None:
            n["rechazadas"] += 1
            cfg.print_seguro(f"  ⛔ {archivo.name}: no parsea como objeto JSON")
            continue
        # INV-103 — la identidad es la FORMA, no el `bibcode`: la salida de `verify-citations`
        # también lo trae. Ésta es la comprobación que faltaba tener en producción.
        if not ep.is_extraction(data):
            n["rechazadas"] += 1
            cfg.print_seguro(f"  ⛔ {archivo.name}: no es una extracción (¿salida de verify?) — "
                             f"no se toca ninguna nota")
            continue
        vista = cfg.as_map(data.get("vista"))
        sujeto, tipo = str(vista.get("sujeto") or "").strip(), str(vista.get("tipo") or "").strip()
        if not sujeto or tipo not in cfg.VISTA_TIPOS:
            n["rechazadas"] += 1
            cfg.print_seguro(f"  ⛔ {archivo.name}: sin `vista` válida (`sujeto` + `tipo` en "
                             f"{' | '.join(cfg.VISTA_TIPOS)}) — de quién es la lectura no se adivina")
            continue
        # #228/#374 — la identidad es el `bibcode` DE ADENTRO, y la resuelve la MISMA función
        # que usan los otros lectores de `raw/extraccion/`: con una copia por consumidor ya
        # divergieron una vez, y el que quedó atrás dio un gate en verde sobre 309 citas.
        bib = cfg.extraction_identity(data)
        # #713 — the extraction survives `--drop-core` (#311); harvesting it brought back the `.txt`
        # the drop had deleted, and could re-write the claim. The registro is the decision (#112).
        if bib in dropeados:
            n["excluidas"] += 1
            cfg.print_seguro(f"  · {bib}: excluido de `{slug}` con `--drop-core` "
                             f"({dropeados[bib]}) — no se cosecha")
            continue
        par = (bib, sujeto, str(vista.get("enfasis") or "").strip())
        if par in vistos_par:
            cfg.print_seguro(f"  ⚠ {archivo.name}: declara el mismo par (bibcode, sujeto, lente) "
                             f"que `{vistos_par[par]}` — «{par[0]}» sobre «{par[1]}»"
                             + (f", lente «{par[2]}»" if par[2] else " (sin lente)")
                             + ": son dos lecturas compitiendo por la misma sub-sección (#371)")
        vistos_par.setdefault(par, archivo.name)
        dest = cfg.PAPERS / f"{mn.safe_name(bib)}.md"
        if not dest.exists():
            n["sin_nota"] += 1
            # #331 — con el slug pelado, en un tema el remedio que se imprime no corre (`KeyError`).
            cfg.print_seguro(f"  ⚠ {bib}: no hay nota en papers/ — corré "
                             f"`{cfg.make_notes_cmd(slug)}`")
            continue
        real = dest
        if scratch is not None:
            dest = Path(scratch.name) / real.name
            if not dest.exists():     # AUD-505: a 2nd extraction of the bib sees what the 1st wrote
                cfg.copy_file_atomic(real, dest)
            antes = dest.read_text(encoding="utf-8")
        # #207 · de QUÉ se construyó la vista. Lo DECLARA el extractor (es el único que sabe qué
        # abrió) y acá se CRUZA contra el disco: `fuente: pdf` sin PDF es una contradicción, y
        # estamparla dejaría una vista de ocho líneas de abstract leyéndose como lectura del paper.
        # Fuera del vocabulario o incoherente ⇒ se rechaza el JSON entero, no se corrige a mano:
        # adivinar cuál de las dos mitades miente es exactamente lo que este campo evita.
        #  @inv INV-138
        fuente = str(vista.get("fuente") or "").strip()
        if fuente and fuente not in cfg.VISTA_FUENTES:
            n["rechazadas"] += 1
            cfg.print_seguro(f"  ⛔ {archivo.name}: `fuente: {fuente}` fuera del vocabulario "
                             f"({' | '.join(cfg.VISTA_FUENTES)})")
            continue
        if fuente == "pdf" and not pdf_on_disk(bib):
            n["rechazadas"] += 1
            cfg.print_seguro(f"  ⛔ {archivo.name}: declara `fuente: pdf` y no hay PDF en "
                             f"`raw/pdfs/**/{bib}.pdf` — la vista diría que se leyó el paper")
            continue
        # #359 — el cruce contra el `.txt` corría sobre la NOTA, así que una cita mal transcrita AL
        # LEER EL PDF pasaba por acá sin que nadie la mirara y sólo se cazaba si llegaba a una ficha
        # (medido: 2 de 265 valores de una ingesta, las dos nacidas en la extracción). Importa dónde
        # se caza: una extracción no se regenera (#311) y alimenta a N sujetos, así que verla en el
        # origen es verla UNA vez en lugar de una por nota. ⛔ Se LLAMA a la regla, no se
        # re-implementa (#324), y AVISA sin rechazar: el `.txt` es índice degradado (#205) y
        # rechazar produciría falsos negativos sobre extracciones correctas — la misma asimetría
        # que #213 ya eligió para la salvedad falsa.
        # ⛔ Va ANTES de tocar la nota, y eso lo decidió una bóveda real: abajo del estampado,
        # el `continue` del rechazo de la vista corre primero, así que en una bóveda donde
        # todas las extracciones se rechazan —187 con `vista.fecha` vacía: el cosechador
        # propone la de hoy y la vista estampada dice otra— el cruce NO SE ALCANZA NUNCA.
        # El cruce compara la EXTRACCIÓN con su `.txt` y no mira la nota: su población es
        # «toda extracción admisible», no «toda nota que cambió».
        _lecturas = cfg.fulltext_readings(bib)
        for _v in cfg.as_list(data.get("ground_truth")):
            for _q in (cfg.quotes_in(str(cfg.as_map(_v).get("valor") or "")) if _lecturas else []):
                # ⚠ Sin guarda de «ya está en el `.txt`»: una cita presente ENTERA no puede acusar
                # —el prefijo común la cubre toda y termina en letra, así que la corta el borde de
                # palabra—, y un condicional que no decide nada es una regla escrita a medias
                # (#319). En `contrast` el orden sí decide, porque ahí el veredicto es otro.
                _ac = cfg.txt_accuses(_q, _lecturas)
                if _ac:
                    citas_dudosas.append((bib, _q))
                    cfg.print_seguro(
                        f"  ⚠ {bib}: el `.txt` trae el arranque de {cfg.quote_fragment(_q, 60)} y sigue "
                        f"distinto ({cfg.quote_fragment(_ac['cola_txt'], 60, lead=True)}). Son DOS lecturas del mismo PDF y la fuente es "
                        f"el PDF: andá a la página antes de propagar esta cita (#359/#333)")
        # #230 — `txt` se CRUZA contra el disco, igual que `fuente` dos líneas más arriba. Se
        # estampaba lo que el extractor dijera (o el slug, por default), así que 9 notas de una
        # bóveda real declaraban `txt: ica` sin que existiera `raw/fulltext/ica/<bib>.txt` — el
        # contrato lo llama «el ancla de fuente cuando el mismo bibcode vive bajo varios slugs», y
        # un ancla que apunta a un archivo inexistente no ancla nada.
        #
        # ⚠ NO se rechaza la extracción, y la asimetría con `fuente: pdf` es deliberada: desde #205
        # se lee el PDF, así que una vista `fuente: pdf` puede no tener `.txt` en absoluto y
        # rechazarla tiraría una lectura buena. Se degrada declarando: si el `.txt` declarado no
        # está pero existe bajo otro slug, se apunta ahí; si no existe en ningún lado, la clave NO
        # se escribe —«no consta», que es distinto de un puntero falso— y se avisa.
        # #372 — la lente de una vista son los ejes que se PREGUNTARON. `theme_axes` se resolvía una
        # vez antes del bucle, así que una SEGUNDA lente con `--ejes` propios (#308) quedaba
        # declarando los del tema, que nadie le preguntó: medido, 13 de 13 vistas, solapamiento 0 de
        # 7. Rompe INV-146 en su enunciado literal, y con eso el diff de D-49 describe otra lectura.
        # ⛔ El discriminante es `enfasis`, no «qué trae el JSON»: con una lectura normal las claves
        # del JSON son lo CONTESTADO —el extractor puede dejar afuera las que no aplican— y tomarlas
        # como lente encogería el denominador del detector de ejes sin contestar (#254/#270), que
        # pasaría de medir cobertura a no poder medirla. `enfasis` es la marca DECLARADA de que esta
        # lectura se pidió con otra lente, así que ahí sus claves sí son lo preguntado.
        # #395 — y la fuente PRIMERA es la lente que la extracción DECLARA: `extraction_prompt` es
        # el único que sabe con certeza qué ejes preguntó, y desde #395 los escribe en `lente`. Sin
        # eso el cosechador estampaba los ejes vigentes AL COSECHAR —otra pregunta—: medido, 209
        # slots declarando tres facetas que la instancia agregó a `objective.yaml` después de esas
        # lecturas, sobre papers donde nadie las preguntó. Rompe INV-146 y con él el diff de D-49,
        # y encima el detector de #270 lee esa declaración como verdad y pide re-leer 209 veces.
        _propios = cfg.as_map(data.get("ejes"))
        _declarada = [str(x).strip() for x in cfg.as_list(data.get("lente")) if str(x).strip()]
        if _declarada:
            lente_vista = _declarada
        else:
            lente_vista = list(_propios) if (vista.get("enfasis") and _propios) else list(lente)
        entrada = {"sujeto": sujeto, "tipo": tipo, "fecha": hoy, "lente": lente_vista}
        # #239 — la lente con la que se leyó, si la extracción declara una. Ausente = la lectura
        # por default del sujeto; presente = una segunda lectura que CONVIVE con la anterior.
        if (_enfasis := str((cfg.as_map(data.get("vista")) or {}).get("enfasis") or "").strip()):
            entrada["enfasis"] = _enfasis
            data["enfasis"] = _enfasis
        # #567 — the `.txt` comes to the subject's slug BEFORE resolving `txt`: resolved first, the
        # first harvest stamped another slug's copy and the re-run, now finding it here, clashed.
        txt_decl = str(vista.get("txt") or slug)
        traido = bring_fulltext(slug, mn.safe_name(bib), dry_run=dry_run)
        n["txt_traidos"] += traido
        # #507: under dry-run nothing was copied; preview what the real run stamps.
        txt_real = (slug if dry_run and traido and txt_decl == slug
                    else cfg.txt_slug(bib, txt_decl))
        if txt_real:
            entrada["txt"] = txt_real
        else:
            cfg.print_seguro(f"  ⚠ {archivo.name}: no hay `raw/fulltext/**/{bib}.txt` en disco — la "
                             f"vista se estampa SIN `txt:` (no consta) en vez de apuntar a un "
                             f"archivo que no existe")
        if fuente:
            entrada["fuente"] = fuente
        # #212 — el único canal en la dirección que faltaba: la lectura puede REFUTAR el reclamo que
        # la trajo. `stars`/`thesis_links` son reclamos sembrados ANTES de leer, y el merge es
        # add-only (bien: protege la extracción de que un re-seed la pise), así que un reclamo falso
        # era INFALSIFICABLE por la lectura — la nota quedaba con `thesis_links: [ica]` y una vista
        # adjunta diciendo, textual, que el paper no tiene nada que ver con ICA. #188 daba dos
        # salidas para un reclamo SIN vista (hacerla, o declarar `no_vista`) y ninguna para el
        # tercer caso: hice la vista y el reclamo es FALSO.
        # ⛔ Se REGISTRA, no se aplica: borrar el reclamo sería un LLM editando curación en
        # silencio, y además la decisión es del par (paper, sujeto) —el paper puede ser core de
        # otro—. Mismo patrón que `triage --accept-source`: arma la decisión, no la toma.
        refuta = sorted({str(x).strip() for x in cfg.as_list(data.get("refuta")) if str(x).strip()})
        if refuta:
            entrada["refuta"] = refuta
            refutados.append((bib, refuta))
        # @inv INV-160
        # ⛔ #526 — lo que una verificación refutó sigue en el JSON (#311, add-only): re-escribirlo
        # en la nota —la vía es `--force`— deshace la corrección. Se decide ANTES de declarar la
        # vista: rehusar la sección y re-fechar `vistas[]` igual afirmaba una lectura que no se
        # escribió (#395; devuelto por el validador).
        _refutados = cfg.refuted_in(data, render_view(sujeto, data))
        try:
            toco = False if _refutados else upsert_view(
                dest, entrada, force=force,
                derived=("fecha",) if _declarada else ("fecha", "lente"))   # #567
        except ViewUpsertError as exc:
            # AUD-200 / INV-139 — si la vista no se puede DECLARAR, la sección del cuerpo tampoco
            # se escribe: una `## Vista — X` sin su entrada en `vistas[]` es la incoherencia que el
            # lint bloquea, y dejarla sería cambiar un fallo visible por uno que hay que descubrir.
            n["rechazadas"] += 1
            cfg.print_seguro(f"  ⛔ {archivo.name}: no se pudo declarar la vista de «{sujeto}» "
                             f"({exc}) → la nota queda sin tocar")
            continue
        for campo in ("methods", "thesis_links", "role"):
            valores = [str(x).strip() for x in cfg.as_list(data.get(campo)) if str(x).strip()]
            if campo == "methods":
                valores, _slugs = split_subject_slugs(valores, slug)
                for _s in _slugs:
                    n["slug_en_methods"] += 1
                    cfg.print_seguro(f"  ⚠ {bib}: `{_s}` en `methods` es el SLUG del sujeto, no "
                                     f"un método que el paper nombre — no se publica (#404)")
            if valores and mn.merge_frontmatter_list(dest, campo, valores):
                toco = True
        if merge_data_pointers(dest, data):
            toco = True
        # #213 — la salvedad estructurada que NO resiste su propio chequeo no se publica, y se
        # GRITA: es una afirmación fabricada sobre el artefacto, justo en la sección que el
        # consumidor lee para saber cuánto confiar. ⚠ No se rechaza la extracción entera (a
        # diferencia de `fuente: pdf` sin PDF, #207): aquello es una contradicción sobre QUÉ se
        # abrió —no se puede saber cuál mitad miente— y esto es un campo secundario que se puede
        # descartar sin tirar la lectura, que es la mitad más cara de la cadena.
        for _detalle in split_salvedades(bib, data)[2]:
            salvedades_falsas.append((bib, _detalle))
            cfg.print_seguro(f"  ⛔ {bib}: salvedad FALSA, no se publica — {_detalle}")
        _enf = str(data.get("enfasis") or "").strip()
        _cuerpo = render_view(sujeto, data)
        if _refutados:
            cfg.print_seguro(f"  ⛔ {bib}: la vista NO se re-escribe — la extracción lleva texto "
                             f"refutado (`_refutado`): "
                             + "; ".join(f"«{e.get('texto')}» por {e.get('por')}"
                                         for e in _refutados))
        elif write_view_section(dest, sujeto, _cuerpo, force=force, enfasis=_enf):
            toco = True
        if stamp_reading_aids(dest, data, force=force):
            toco = True
        if (_sc := conclusions_hatch_proposal(dest.read_text(encoding="utf-8"), data, dest.stem)):
            cfg.print_seguro(f"  → {bib}: la lectura volvió sin conclusiones; si la fuente no tiene "
                             f"esa sección, declaralo en la nota (#538, no se escribe solo): {_sc}")
        _txt = dest.read_text(encoding="utf-8")
        for _clave, _prop in theme_decision_proposals(cfg.split_fm(_txt) or {}, data,
                                                      _dt.date.today().isoformat(), _txt):
            cfg.print_seguro(f"  → {bib}: el lector propone decidir el par (paper, tema) (#558, no "
                             f"se escribe solo) — pegá bajo `{_clave}:` del frontmatter:\n{_prop}")
        if (_cc := conclusions_conflict(dest.read_text(encoding="utf-8"), data)):
            cfg.print_seguro(f"  ⚠ {bib}: esta lectura dice que la fuente no tiene conclusiones "
                             f"(«{_cc}») y la nota publica `## Conclusiones` de otra lectura. Mirá "
                             f"el PDF: si no las tiene, sacá la sección y declará "
                             f"`sin_conclusiones: <motivo>` (#546, no se escribe solo)")
        n["cosechadas" if toco else "sin_cambios"] += 1
        if scratch is not None and toco:
            _a = antes.splitlines()
            _d = [ln for ln in difflib.unified_diff(_a, dest.read_text(encoding="utf-8").splitlines(),
                                                    lineterm="", n=0)
                  if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
            cfg.print_seguro(f"  (dry-run) {real.name}: "
                             f"+{sum(ln[0] == '+' for ln in _d)}/-{sum(ln[0] == '-' for ln in _d)} "
                             f"línea(s)")
    cfg.print_seguro(
        f"  vistas: {n['cosechadas']} cosechadas, {n['sin_cambios']} sin cambios"
        + (f", {n['rechazadas']} RECHAZADAS" if n["rechazadas"] else "")
        + (f", {n['excluidas']} excluidas por `--drop-core`" if n["excluidas"] else "")
        + (f", {n['sin_nota']} sin nota destino" if n["sin_nota"] else "")
        + (f", {n['txt_traidos']} .txt traídos al slug" if n["txt_traidos"] else "")
        + (f", {n['slug_en_methods']} slug(s) filtrados de `methods` (#404)"
           if n["slug_en_methods"] else "")
        + (" — dry-run: no se escribió nada (#507)" if dry_run else ""))
    if scratch is not None:
        scratch.cleanup()
    if salvedades_falsas:
        cfg.print_seguro(f"\n⛔ {len(salvedades_falsas)} salvedad(es) ESTRUCTURADAS resultaron "
                         f"FALSAS contra el archivo y NO se publicaron (#213). Una afirmación "
                         f"fabricada sobre el artefacto le dice al próximo lector que la fuente "
                         f"está rota donde no lo está:")
        for bib, detalle in salvedades_falsas:
            cfg.print_seguro(f"  - {bib}: {detalle}")
    if refutados:
        # El comando queda listo para pegar, con el motivo puesto: sin él la decisión se toma igual
        # pero el registro no dice por qué, que es lo único que sirve dentro de seis meses.
        cfg.print_seguro(f"\n⚠ {len(refutados)} lectura(s) REFUTAN el reclamo que las trajo (#212). "
                         f"La vista lo deja registrado; sacar el paper del sujeto lo decidís vos "
                         f"(puede ser core de OTRO sujeto):")
        for bib, sujetos in refutados:
            cfg.print_seguro(f"  - {bib} → refuta: {', '.join(sujetos)}")
            cfg.print_seguro(f"      python scripts/triage.py {slug} --drop-core {shlex.quote(bib)} "
                             f"--reason \"la vista del paper no sostiene el reclamo de "
                             f"{', '.join(sujetos)}\"")
    return n


#: #452 · de la clase que lee la prosa al valor de `pdf_source` que declara la salvedad. `publicado`
#: NO tiene valor único —`publisher` o `ads`— y ahí el proponente no elige (#296).
_VALOR_DE_CLASE = {"preprint": "eprint", "web": "web"}


def _view_without_lenses(seccion: str) -> int:
    """Where a view section ends if its `### Lente` sub-sections are left out (#457).

    The symmetric of #239: with `enfasis` the unit is the sub-section, so without it the unit has to
    be the view MINUS them — otherwise the same view has two caveat blocks and nothing can address
    either."""
    i = seccion.find("\n### ")
    return len(seccion) if i < 0 else i + 1


def salvedades_span(scope: str) -> tuple | None:
    """Span of the caveat blocks inside a view scope, or `None` if it has none (#453).

    `render_view` always emits them LAST, so the region runs from the first marker to the end of
    the scope. ⛔ It is only a span while everything in it is a marker or what `lb.in_caveats` calls
    the block —ONE definition (#662): bullets with their indented continuation, or blank—: a
    re-stamp that finds anything else REFUSES and names the note instead of destroying prose
    somebody wrote by hand."""
    # ⛔ #453 — se RECONOCE también el bloque pelado pre-#213: si no, el re-estampado no lo
    # encuentra, cae en la rama que AGREGA y la nota queda con los dos bloques y cada bullet
    # repetido (medido: 25 notas en un barrido). Reconocerlo es el migrador; escribirlo sería
    # reintroducir el schema que #213 retiró, y `render_salvedades` sigue emitiendo sólo los dos
    # marcados.
    idx = [scope.find(m) for m in cfg.SALVEDAD_MARCAS_LEIDAS if scope.find(m) >= 0]
    if not idx:
        return None
    ini = min(idx)
    dentro = lb.in_caveats(scope)
    primera = scope.count("\n", 0, ini) + 1
    for i, ln in enumerate(scope.split("\n")[primera - 1:], primera):
        if ln.strip() and ln.strip() not in cfg.SALVEDAD_MARCAS_LEIDAS and not dentro(i):
            return None
    return ini, len(scope)


def _bullet_groups(texto: str) -> list:
    """`texto` as groups of lines: each bullet with its indented continuation, any other line
    alone (#662). The prose guard compares a bullet WITH its continuation, the shape `in_caveats`
    reads: by its first line alone, a wrapped bullet looked rewritten and what a continuation
    added by hand was dropped on re-render."""
    grupos: list = []
    for ln in texto.split("\n"):
        if grupos and ln.strip() and ln[:1].isspace() and grupos[-1][0].strip().startswith("- "):
            grupos[-1].append(ln)
        else:
            grupos.append([ln])
    return grupos


def _bullet_text(grupo: list) -> str:
    """One bullet group as one line (#662)."""
    return " ".join(ln.strip() for ln in grupo)


def _bullets_prosa(scope: str) -> set:
    """The bullets of the NOT-VERIFIED caveat block, as written (#453).

    Only that block: the `⚙ verificada` one is re-derived from disk by `check_salvedad`, so a
    different text there is the check's new answer and not somebody's edit. This one is the extractor's
    prose — and the place where a correction made by hand lives."""
    # ⚠ `partition` y no `find` + guarda: sin la marca la cola es `""` y el set sale vacío por
    # construcción, así que el `if i < 0` no decidía nada (#319 — su mutación sobrevivía).
    # #453 — el bloque pelado pre-#213 es TODO juicio del extractor (no había chequeo), así que
    # cuenta como el de prosa: sin esto sus bullets no se comparan y la guarda de reescritura no
    # protege la corrección a mano que viva ahí.
    aperturas = [i for i in (scope.find(m) for m in (SALVEDAD_MARCAS[1],
                                                     cfg.SALVEDAD_MARCA_LEGACY)) if i >= 0]
    cola = scope[min(aperturas):] if aperturas else ""
    return {_bullet_text(g) for g in _bullet_groups(cola) if g[0].strip().startswith("- ")}


def _estructurada(bullet: str, data: dict) -> bool:
    """Did this prose bullet go away because it was STRUCTURED, rather than deleted? (#453)

    ⛔ The hatch that keeps #452 payable. Cobrar a proposal is exactly *quitar la prosa y agregar la
    estructurada*, so a rule that refuses every deletion would refuse the one operation the command
    exists for. What tells the two apart is decidable and has nothing to do with semantics: the
    text is still in the note, inside the structured caveat (`evidencia`, `nota`, `cadena`). What
    has no counterpart anywhere is a deletion — measured, −41 bullets over 29 notes, among them two
    curation records #112 wants visible and five corrections of #449."""
    texto = lb.normalize_ws(bullet.lstrip("-* ")).strip().lower()
    if not texto:
        return False
    for item in cfg.as_list((data or {}).get("salvedades")):
        if not isinstance(item, dict):
            continue
        for v in item.values():
            if isinstance(v, str) and texto in lb.normalize_ws(v).strip().lower():
                return True
    return False


def _n_verificadas(scope: str) -> int:
    """How many `⚙ verificada` lines this scope publishes (#453)."""
    return sum(1 for ln in scope.splitlines() if ln.strip().startswith("- ⚙ verificada"))


def restamp_exact_text(paper: str, cambios: list, *, dry_run: bool = False) -> dict:
    """Swap a caveat's text in the note for the one #494 just wrote in its JSON — EXACT match only.

    ⛔ Why this and not `restamp_salvedades`: changing the locator INSIDE a prose caveat **is**
    rewriting prose already written, and that re-stamp refuses it by design (#453, fourth return —
    «agregar pasa; reescribirla y borrarla se rehúsan»). So the operation that repaginates cannot
    close its own last step through it: measured in the real repagination of the instance, the
    re-stamp refused and the notes had to be fixed with an exact substitution outside the tool —
    90 caveats over 35 notes.

    The guard that keeps #453's promise is the exactness: the old text is replaced **only if it
    appears exactly once**. Twice or none means somebody edited it by hand, and then the note is
    listed and left alone (the instance measured 18 of those). Nothing is rendered from the JSON,
    so no other line of the block can move."""
    nota = cfg.PAPERS / f"{mn.safe_name(paper)}.md"
    if not nota.exists():
        return {"nota": nota, "cambiados": 0, "fuera": [(paper, "la nota del paper no existe")]}
    text = nota.read_text(encoding="utf-8")
    nuevo, cambiados, fuera = text, 0, []
    for viejo, nueva in cambios:
        n = nuevo.count(viejo)
        if n != 1:
            fuera.append((viejo[:60], f"el texto aparece {n} vez/veces en la nota (se esperaba 1): "
                                      f"editado a mano → NO se toca"))
            continue
        nuevo = nuevo.replace(viejo, nueva)
        cambiados += 1
    if not dry_run and nuevo != text:
        cfg.write_text_atomic(nota, nuevo)
    return {"nota": nota, "cambiados": cambiados, "fuera": fuera}


def restamp_view_locators(slug: str, *, paper: str, cambios: list, dry_run: bool = False) -> dict:
    """Re-stamp ONLY the page locators of a view's table, from the pages #494 just re-read.

    ⛔ Same doctrine as `restamp_salvedades` (#453): what a script stamped from an artefact gets an
    ACOTADO re-stamp. The alternative was `--force`, which **re-dates the reading** (#395), and
    leaving it alone means the JSON is right and the table still points at the replaced document —
    ~1653 cells to fix by hand, which is what #494 exists not to do.

    `cambios` is `[(ancla, viejo, nuevo)]`: the anchor is the text the locator sits next to (the
    quote, or the row's value), and the swap happens **only if the token there is still `viejo`**.
    A cell corrected by hand does not match, so it is listed and left alone — the same rule that
    keeps somebody's correction from being overwritten. It does NOT touch `vistas[]` and does not
    re-date anything."""
    nota = cfg.PAPERS / f"{mn.safe_name(paper)}.md"
    fuera = [(paper, "la nota del paper no existe")] if not nota.exists() else []
    if fuera:
        return {"nota": nota, "cambiados": 0, "fuera": fuera}
    text = nota.read_text(encoding="utf-8")
    # #693 — the paper's extractions by the bibcode INSIDE (#374), over the one walk (#675): the
    # file-name prefix also took `<paper>B.json`, and an unreadable JSON raised
    sujetos = [str(cfg.as_map(data.get("vista")).get("sujeto") or "").strip()
               for _j, data in cfg.iter_extractions(slug)
               if data and cfg.extraction_identity(data) == paper]
    nuevo, cambiados = text, 0
    for ancla, viejo, nueva_pag in cambios:
        hecho = False
        for sujeto in [x for x in sujetos if x]:
            span = section_span(nuevo, f"## Vista — {sujeto}")
            if span is None:
                continue
            ini, fin = span
            seccion = nuevo[ini:fin]
            pos = seccion.find(ancla)
            if pos < 0:
                continue
            # el ancla es la cita con sus «» o el `valor` pelado: la adyacencia se mide desde el
            # texto de adentro, igual que en el gate (#504)
            spans = cfg.adjacent_locators(seccion, pos + ancla.startswith("«"),
                                          pos + len(ancla) - ancla.endswith("»"))
            if not spans or seccion[spans[0][0]:spans[0][1]] != viejo:
                continue
            a, b = ini + spans[0][0], ini + spans[0][1]
            nuevo = nuevo[:a] + nueva_pag + nuevo[b:]
            cambiados += 1
            hecho = True
            break
        if not hecho:
            fuera.append((ancla[:60], f"el localizador `{viejo}` ya no está adyacente en la vista: "
                                      f"corregido a mano o la prosa cambió — NO se toca"))
    if not dry_run and nuevo != text:
        cfg.write_text_atomic(nota, nuevo)
    return {"nota": nota, "cambiados": cambiados, "fuera": fuera}


def restamp_salvedades(slug: str, *, paper: str | None = None, dry_run: bool = False) -> dict:
    """Re-stamp ONLY the caveat block of each view, from its extraction JSON (#453).

    ⛔ The rule this closes: *what a script stamps from an artefact gets an ACOTADO re-stamp; to
    update one section you do not regenerate the whole unit.* It is the doctrine of the
    `make_notes --restamp-*` family and of `write_verif_sidecar --restamp-section`, and this block
    was the exception — so cobrar a structured caveat (#452) meant re-harvesting the view, and
    `--force` **re-dates the reading**: measured, `fecha` and `lente` of a view read on 2026-08-31
    rewritten to 2026-09-13 with the lens of today, over a reading that did not happen again. That
    is INV-146 broken from the other side (#395).

    So: it does NOT touch `vistas[]`, does NOT touch the view's prose, and the caveats are checked
    exactly as always (`check_salvedad`) — the false one still is not published. Idempotent (red 6),
    declares its population, and `--dry-run` writes nothing."""
    tocadas, sin_bloque, rehusadas, perdidas, agregadas, revisadas = [], [], [], [], [], 0
    solo_ok: list = []
    for j, data in cfg.iter_extractions(slug):
        if data is None:
            continue
        bib = cfg.extraction_identity(data)
        if not bib:                               # #374: never guessed from the file name
            sin_bloque.append((j.name, "la extracción no declara `bibcode`: no se adivina su nota "
                                       "por el nombre del archivo (#374)"))
            continue
        if paper and bib != paper:
            continue
        nota = cfg.PAPERS / f"{mn.safe_name(bib)}.md"
        vista = cfg.as_map(data.get("vista"))
        sujeto = str(vista.get("sujeto") or "").strip()
        if not nota.exists() or not sujeto:
            continue
        revisadas += 1
        text = nota.read_text(encoding="utf-8")
        span = section_span(text, f"## Vista — {sujeto}")
        if span is None:
            sin_bloque.append((bib, f"la nota no tiene `## Vista — {sujeto}`"))
            continue
        ini, fin = span
        seccion, off = text[ini:fin], 0
        if (enf := str(data.get("enfasis") or "").strip()):
            sub = _lens_span(seccion, enf)
            if sub is None:
                sin_bloque.append((bib, f"la vista no tiene `### Lente — {enf}`"))
                continue
            off, seccion = sub[0], seccion[sub[0]:sub[1]]
        else:
            # ⛔ #457 — el simétrico de #239: SIN `enfasis`, la sección de la vista es la vista
            # **menos** sus sub-secciones de lente. `section_span` devuelve hasta el próximo `## `,
            # así que incluía el `### Lente` y `salvedades_span` encontraba DOS bloques: devolvía
            # `None`, había marcas, y el re-estampado rehusaba la nota culpando a una «prosa que no
            # escribió el cosechador» que sí había escrito él. Medido: 2 notas, las dos con la misma
            # forma, y son las dos únicas propuestas de `--propose-pdf-leido` que no se podían
            # cobrar por ningún camino.
            seccion = seccion[:_view_without_lenses(seccion)]
        bloque = "\n".join(render_salvedades(data)).rstrip("\n")
        if cfg.refuted_in(data, bloque):          # #526 — lo refutado no vuelve a la nota
            rehusadas.append((bib, "el bloque lleva texto refutado (`_refutado`) → NO se re-estampa"))
            continue
        # ⚠ Sin repetir `dentro is None` en las dos ramas, a propósito: «hay marcas» ya implica
        # que `salvedades_span` no devolvió `None` por ausencia, así que un `and dentro is None`
        # adelante no decidiría nada (#319).
        dentro = salvedades_span(seccion)
        if dentro is None:
            if any(m in seccion for m in cfg.SALVEDAD_MARCAS_LEIDAS):
                rehusadas.append((bib, "el bloque de salvedades tiene prosa que no escribió el "
                                       "cosechador → NO se pisa, revisala a mano"))
                continue
            nueva = seccion.rstrip("\n") + ("\n\n" + bloque + "\n" if bloque else "\n")
        else:
            s_i, s_f = dentro
            nueva = seccion[:s_i].rstrip("\n") + ("\n\n" + bloque + "\n" if bloque else "\n") \
                + seccion[s_f:]
        # #641 — the blank line(s) that closed the section are kept: `rstrip` + one `\n` glued the
        # last bullet to the next `## ` heading.
        cola = seccion[len(seccion.rstrip("\n")):] or "\n"
        texto_nuevo = (text[:ini] + text[ini:ini + off] + nueva.rstrip("\n") + cola
                       + text[ini + off + len(seccion):])
        if texto_nuevo == text:
            continue
        # ⛔ #453, devuelto — la guarda de arriba mira la FORMA del bloque (¿están los marcadores?)
        # y no su CONTENIDO, así que la prosa CORREGIDA A MANO dentro de un bloque bien formado le
        # es invisible. Y el JSON es inmutable por diseño (#311), o sea que puede ser MÁS VIEJO que
        # la nota: medido en un barrido de 144 notas, 27 pasaron a afirmar un documento que sus
        # propios testigos desmienten —la corrección de #449 revertida— y 50 `⚙ verificada`
        # desaparecieron sin que nada lo dijera. Es la misma familia que el proponente de #452 antes
        # de v1.264.1: se cruza el disco ANTES de escribir, con la misma función.
        # ⛔ #453, devuelto por SEGUNDA vez — y es la regla que faltaba, porque el cruce de abajo
        # comparte ANCLA con el detector de #449, así que sólo protege las frases que ese detector
        # sabe mirar: la corrección real está redactada *«Esta vista se leyó del PREPRINT …»*, que
        # NO ancla (no dice «en disco»), así que pasaba limpia y encima quedaba invisible — el texto
        # falso no dispara `doc_en_disco`. Medido sobre un barrido de 65 notas: **28 salvedades
        # reescritas**, 22 de ellas las correcciones del 09-12, una de ellas una CITA TEXTUAL
        # cambiada por otra que la fuente no dice (y que no caza nadie: una salvedad no lleva
        # `[[bibcode]]`, o sea el agujero de #213 que este módulo existe para tapar).
        #
        # La regla es ESTRUCTURAL, no semántica, y por eso no depende de ningún ancla: **una
        # salvedad en prosa que ya está escrita NO SE PIERDE**. Agregar pasa; reescribirla y
        # BORRARLA se rehúsan; borrar una `⚙ verificada` pasa avisando (abajo).
        #
        # ⛔ #453, devuelto por CUARTA vez — el simétrico, y salía de esta misma regla: con el
        # bloque marcado, la corrección a mano queda como línea distinta → reescritura → se rehúsa
        # (anduvo 56 veces); con el bloque PELADO no tiene contraparte en el render, así que no hay
        # par similar, no es reescritura, y **se borraba**. Medido en el barrido: **−41 bullets /
        # +0** sobre 29 notas, entre ellos 2 registros de curación que #112 pide visibles
        # («⚠ ARTEFACTOS BORRADOS … triage.py --drop-core») y 5 correcciones de #449 —las mismas
        # que la vuelta anterior protegía—. Y el bloque pelado es por definición anterior a #213,
        # o sea la población con MÁS prosa que nadie volvió a escribir en ningún JSON: justo donde
        # borrar duele más.
        #
        # ⚠ Sólo el bloque de PROSA: el de `⚙ verificada` lo re-deriva `check_salvedad` del disco,
        # así que ahí un texto distinto es la respuesta nueva del chequeo, no una edición de nadie
        # (y su pérdida ya se avisa abajo).
        viejos, nuevos = _bullets_prosa(seccion), _bullets_prosa(nueva)
        # ⛔ La escotilla, y es la que mantiene vivo el cobro de #452: el bullet que se va PORQUE se
        # estructuró no es un borrado — su texto sigue en la nota, adentro de la salvedad
        # estructurada (`evidencia`). Lo que no tiene contraparte en ninguna parte, sí lo es.
        se_van = {x for x in viejos - nuevos if not _estructurada(x, data)}
        # @inv INV-162
        if se_van:
            verbo = "REESCRIBIRÍA" if nuevos - viejos else "BORRARÍA"
            # ⛔ #642 — the prose block is the note's and stays VERBATIM; the `⚙` block is re-derived
            # from disk and nobody's edit, so it is refreshed alone. Refusing both left a `⚙
            # verificada` stating a page count the replaced PDF no longer has, with no way out.
            vieja = seccion[dentro[0]:]
            corte = min(i for i in (vieja.find(m) for m in (SALVEDAD_MARCAS[1],
                                                            cfg.SALVEDAD_MARCA_LEGACY)) if i >= 0)
            suya = "\n".join(ln for g in _bullet_groups(vieja[corte:].rstrip("\n"))
                             if not (g[0].strip().startswith("- ")
                                     and _estructurada(_bullet_text(g), data))
                             for ln in g)
            mixto = "\n\n".join(x for x in (bloque.split(SALVEDAD_MARCAS[1])[0].rstrip("\n"),
                                            suya) if x)
            nueva = seccion[:dentro[0]].rstrip("\n") + "\n\n" + mixto + "\n"
            texto_nuevo = (text[:ini] + text[ini:ini + off] + nueva.rstrip("\n") + cola
                           + text[ini + off + len(seccion):])
            if texto_nuevo == text:
                rehusadas.append((bib, f"el re-estampado {verbo} {len(se_van)} salvedad(es) en "
                                       f"prosa ya escritas → agregar pasa, perderlas no: si el "
                                       f"texto es de la nota, pasalo al JSON (o a `evidencia` de "
                                       f"su estructurada)"))
                continue
            solo_ok.append((bib, len(se_van)))
            nuevos = viejos                       # nothing was added to the prose block
        fm = cfg.split_fm(text)
        if (conf := cfg.disk_doc_conflict(texto_nuevo, fm, mn.safe_name(bib))):
            previo = cfg.disk_doc_conflict(text, fm, mn.safe_name(bib))
            rehusadas.append((bib, (f"el re-estampado {'dejaría' if previo else 'INTRODUCE'} una "
                                    f"afirmación que los testigos desmienten ({conf.split(' — ')[0]})"
                                    f" → corregí la prosa del JSON, que es la vieja")))
            continue
        # ⚠ Y que una salvedad CHEQUEADA deje de serlo es un cambio de estado (el PDF se reemplazó y
        # el conteo de páginas ya no da), no ruido de diff: se avisa, con su número.
        antes_ok, ahora_ok = _n_verificadas(seccion), _n_verificadas(nueva)
        if ahora_ok < antes_ok:
            perdidas.append((bib, antes_ok - ahora_ok))
        # #641 — «agregar pasa», pero se DICE: el JSON puede ser más viejo que la nota, y lo que
        # una corrección borró a mano vuelve como agregado.
        if (n_mas := len(nuevos - viejos)):
            agregadas.append((bib, n_mas))
        tocadas.append(bib)
        if not dry_run:
            cfg.write_text_atomic(nota, texto_nuevo)
    return {"revisadas": revisadas, "tocadas": tocadas, "sin_bloque": sin_bloque,
            "rehusadas": rehusadas, "perdidas": perdidas, "agregadas": agregadas,
            "solo_verificadas": solo_ok}


def print_restamp_salvedades(r: dict, slug: str, dry_run: bool) -> None:
    """What changed, over how many, and what was refused — the three, always (D-43)."""
    verbo = "se re-estamparía" if dry_run else "re-estampado"
    cfg.print_seguro(f"{verbo} el bloque de salvedades de {len(r['tocadas'])} nota(s) "
                     f"sobre {r['revisadas']} extracción(es) de `{slug}`")
    for bib in r["tocadas"]:
        cfg.print_seguro(f"  · {bib}")
    for bib, motivo in r["rehusadas"]:
        cfg.print_seguro(f"  ⚠ {bib}: {motivo}")
    for bib, n in r.get("perdidas") or []:
        cfg.print_seguro(f"  ⚠ {bib}: {n} salvedad(es) `⚙ verificada` DEJARON de estarlo — "
                         f"¿cambió el archivo? (un reemplazo de PDF cambia el conteo de páginas)")
    for bib, n in r.get("solo_verificadas") or []:
        cfg.print_seguro(f"  ⚠ {bib}: sólo el bloque `⚙` (se re-deriva del disco); la prosa NO se "
                         f"tocó — {n} salvedad(es) de la nota difieren del JSON (#642)")
    for bib, n in r.get("agregadas") or []:
        cfg.print_seguro(f"  ⚠ {bib}: {n} salvedad(es) en prosa AGREGADA(S) desde el JSON — si una "
                         f"corrección de la nota la había borrado, sacala del JSON")
    for bib, motivo in r["sin_bloque"]:
        cfg.print_seguro(f"  — {bib}: {motivo}")
    cfg.print_seguro("⚠ NO toca `vistas[]` ni la prosa de la vista: la lectura no volvió a "
                     "ocurrir, así que su `fecha` y su `lente` no cambian (INV-146, #395).")


def propose_pdf_leido(slug: str | None = None) -> list:
    """`[(json, bibcode, prosa, documento, motivo)]` — the prose caveats that could be `pdf_leido`,
    with the entry ready to paste, or the reason there is none (#452).

    ⛔ **Proposes, never rewrites.** The caveat lives in `raw/extraccion/<slug>/<bib>.json`, which
    is versioned and NOT regenerable without re-reading the PDF (#311) — the same reason
    `split_subject_slugs` filters at the note and leaves the JSON alone.

    ⛔ **It crosses the disk before proposing** (`cfg.doc_on_disk`), and that is not belt and
    braces: the JSON is immutable by design, so it can predate a `replace_pdf`. Measured on the
    instance, 1 of 6 proposals was an `eprint` over a note whose `pdf_reemplazo` signs `publisher`
    — its own check rejected it in the same run. When the witnesses contradict the JSON's prose the
    finding is *«the caveat went stale: the published copy is on disk»*, which is useful, instead
    of an entry that gets refused.

    ⛔ **A note with no PDF is skipped**: there is no document to talk about, and the caveat there
    says the opposite —«there is no file on disk to look for a watermark»— so proposing a value
    would assert a document that does not exist (measured: `pdf: null`, 1 of 6).

    ⚠ The parse goes through `cfg.doc_claims_on_disk`, the ONE anchor of #449 (method rule nº 2): a
    second reader of «which document does this sentence claim» is exactly how that rule ends up
    with two semantics."""
    out = []
    for j, data in cfg.iter_extractions(slug):
        if data is None:
            continue
        bib = cfg.extraction_identity(data)
        if not bib:                           # #374: never guessed from the file name
            cfg.print_seguro(f"  ⚠ {j.parent.name}/{j.name}: la extracción no declara "
                             f"`bibcode` — no se adivina su nota por el nombre del archivo (#374)")
            continue
        stem = mn.safe_name(bib)
        if cfg.pdf_slug(stem) is None:
            continue        # sin PDF no hay documento del que hablar (#305: una resolución)
        nota = cfg.PAPERS / f"{stem}.md"
        fm = cfg.split_fm(nota.read_text(encoding="utf-8")) if nota.exists() else {}
        campo = str(fm.get("pdf_source") or "").strip().lower()
        for item in cfg.as_list(data.get("salvedades")):
            if not isinstance(item, str):
                continue
            # ⛔ #462 — la CLÁUSULA que decidió la clase se conserva: es la evidencia de la
            # propuesta, y se estaba tirando una línea antes de imprimirse. Sin ella la
            # pantalla muestra el arranque del bullet, que 400 caracteres antes de la cláusula
            # dice lo contrario: medido, **10 de 37** propuestas correctas se leen como
            # contradictorias («la evidencia dice preprint y el `documento` dice publisher»).
            hits = cfg.doc_claims_on_disk(item)
            clases = {c for c, _ln in hits}
            if len(clases) != 1:
                continue
            clase = clases.pop()
            item = cfg.deciding_clause(next(ln for c, ln in hits if c == clase), clase)
            # ⚠ Los testigos se consultan acá y no arriba: `doc_on_disk` lee el `.txt` buscando
            # la marca de arXiv, y la población que afirma algo es chica (51 salvedades sobre
            # 268 notas) — preguntarle al disco por cada extracción duplicaba esa lectura, que
            # es el 77 % del costo del lint que #449 ya midió.
            disco, porque = cfg.doc_on_disk(fm, stem)
            if disco is not None and clase in ("preprint", "publicado") and clase != disco:
                # ⛔ #456 — la prosa dice de qué se LEYÓ y el disco qué hay HOY: en un PDF
                # reemplazado los dos son ciertos y distintos, y ahí la salvedad se escribe
                # ENTERA (los dos ejes) en vez de quedar sin valor correcto. Sólo cuando la
                # nota declara el reemplazo: sin firma no consta cuándo cambió.
                leido = _VALOR_DE_CLASE.get(clase) or ""
                if leido and cfg.as_list(fm.get("pdf_reemplazo")):
                    doc = campo if campo in ("publisher", "ads") else ""
                    out.append((j, bib, item.strip(), doc, "", leido))
                    continue
                out.append((j, bib, item.strip(), "",
                            f"la salvedad quedó VIEJA: en disco está el {disco} ({porque})", ""))
                continue
            doc = _VALOR_DE_CLASE.get(clase) or (campo if campo in ("publisher", "ads") else "")
            out.append((j, bib, item.strip(), doc,
                        "" if doc else "la nota no declara `pdf_source`: elegí vos cuál", ""))
    return out


def print_pdf_leido(props: list) -> None:
    """The proposal, with its population declared and the entry ready to paste (D-43)."""
    cfg.print_seguro(f"{len(props)} salvedad(es) en prosa que dicen QUÉ DOCUMENTO se leyó (#452)")
    for j, bib, texto, doc, motivo, leido in props:
        cfg.print_seguro(f"\n  {j.parent.name}/{j.name} · {bib}\n    «{texto[:120]}»")
        # #456 — los DOS ejes cuando no coinciden: qué hay en disco y de qué se leyó la vista.
        _eje2 = f', "{cfg.SALVEDAD_CAMPO_LEIDO}": "{leido}"' if leido else ""
        if doc:
            cfg.print_seguro(f'    → {{"tipo": "pdf_leido", "documento": "{doc}"{_eje2}}}')
        elif leido:
            cfg.print_seguro(f'    → {{"tipo": "pdf_leido", "documento": "publisher|ads"'
                             f'{_eje2}}} — la nota no declara `pdf_source`: elegí vos cuál')
        elif motivo.startswith("la salvedad quedó VIEJA"):
            # ⛔ Los testigos desmienten la prosa del JSON, que es inmutable (#311) y puede ser
            # anterior a un `replace_pdf`: proponer el valor viejo daría una entrada que el propio
            # chequeo rechaza. El hallazgo ÚTIL es la caducidad.
            cfg.print_seguro(f"    ⚠ {motivo} — corregí la salvedad, no la estructures tal cual")
        else:
            # ⛔ `publicado` no distingue `publisher` de `ads` y la nota tampoco lo dice: el valor
            # lo pone quien sepa. Proponer uno sería inventar la procedencia que #296 cerró.
            cfg.print_seguro('    → {"tipo": "pdf_leido", "documento": "publisher|ads"} — ' + motivo)
    if props:
        cfg.print_seguro("\n⚠ Se PROPONE y no se escribe: la extracción es versionada y no "
                         "regenerable sin volver a leer el PDF (#311).")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("slug")
    ap.add_argument("--theme", action="store_true", help="el slug es un tema, no una estrella")
    ap.add_argument("--force", action="store_true",
                    help="reescribe la sección de la vista aunque ya tenga prosa redactada, y "
                         "reemplaza los valores que chocan en `vistas[]` (pedí --paper); con --paper "
                         "reemplaza además `## Traducción …` y `## Conclusiones` (#569)")
    ap.add_argument("--paper", default=None, metavar="BIBCODE",
                    help="acota la cosecha a esa extracción — el alcance por unidad que `--force` "
                         "necesita para no re-estampar las vistas ya verificadas del slug (#420)")
    ap.add_argument("--dry-run", action="store_true", help="no escribe: dice qué cambiaría")
    # #666 — one mode per run: the cascade below ran the first and dropped the other with rc 0.
    # #682 · AUD-717 — the modes are declared CONTIGUOUS so `usage:` prints them as `[--a | --b]`.
    modos = ap.add_mutually_exclusive_group()
    modos.add_argument("--restamp-salvedades", action="store_true",
                    help="re-estampa SÓLO el bloque de salvedades de cada vista desde su JSON "
                         "(#453). No toca `vistas[]` ni la prosa: la lectura no volvió a ocurrir.")
    modos.add_argument("--propose-pdf-leido", action="store_true",
                    help="lista las salvedades en PROSA que dicen qué documento se leyó, con la "
                         "entrada estructurada lista para pegar (#452). No escribe nada.")
    args = ap.parse_args()
    cosecha = not (args.restamp_salvedades or args.propose_pdf_leido)
    # #682 · AUD-698 — neither re-stamp mode reads `--theme`: it was accepted with rc 0.
    cfg.refuse_unhonored(ap, [("--force", args.force, "la cosecha", cosecha),
                              ("--theme", args.theme, "la cosecha", cosecha),
                              ("--paper", args.paper, "la cosecha o --restamp-salvedades",
                               not args.propose_pdf_leido)])
    if args.restamp_salvedades:
        print_restamp_salvedades(
            restamp_salvedades(args.slug, paper=args.paper, dry_run=args.dry_run),
            args.slug, args.dry_run)
        return 0
    if args.propose_pdf_leido:
        print_pdf_leido(propose_pdf_leido(None if args.slug == "*" else args.slug))
        return 0
    if args.force and not args.paper:
        # `--force` reemplaza la `fecha` de una lectura que OCURRIÓ (D-18/#188), así que a nivel
        # slug falsifica la procedencia de todo lo demás. No se prohíbe: se pide el alcance.
        ap.error("--force sin --paper re-estamparía TODAS las vistas del slug, incluidas las "
                 "verificadas: acotá con --paper <bibcode>")
    harvest(args.slug, theme=args.theme, force=args.force, paper=args.paper,
            dry_run=args.dry_run)
    if args.dry_run:
        return 0
    cfg.save_paso(args.slug, "harvest_views",
                  flags=([f"--paper {args.paper}"] if args.paper else [])
                        + (["--force"] if args.force else []))
    return 0


if __name__ == "__main__":
    cfg.stdout_tolerante()
    cfg.cli_exit(main)
