#!/usr/bin/env python3
"""The pending PROPOSALS of the vault, gathered in one place (#328).

WHY IT EXISTS, measured. While synthesising a theme, the extractor of an 824-page book answered:
*«the chapter on contrasts is ch. 3 and FastICA/negentropy live in ch. 6 — both OUTSIDE the declared
scope. Left in `hueco` as an explicit request to widen it.»* That is the most valuable output the
chain produces —**the system asking permission to grow**, with the motive written and without having
grown on its own (#241 forbids that, rightly)— and it lived inside the `hueco` field of one of 43
JSONs. Nobody sees it unless somebody happens to read the subagent's answer at the exact moment it
occurs, which is how this one was found.

⛔ **A proposal is not debt, and that is the whole point.** Debt is something missing that has to be
done, and the lint reports it well; a proposal is something the system suggests and that **needs
somebody to sign**. Two different queues: one gets scheduled, the other gets decided. And they age
differently — debt stays in the report until it is closed, while a proposal nobody reads **is lost**:
the JSON stays on disk but stops appearing anywhere anyone opens.

⚠ Each row carries the **verbatim motive** its author wrote, never a category: in six months what
helps is *«ch. 3 is Contrasts and the theme needs it»*, not *«scope widening»*. Same argument as the
mandatory `--reason` of the triage.

It REPORTS: it never widens a scope, drops a claim or edits a config — those are the decisions this
exists to surface. Exit is always 0: it is a surface, not a gate.

    python scripts/proposals.py                # toda la bóveda
    python scripts/proposals.py <slug>         # las de un sujeto
"""
from __future__ import annotations

import argparse
import bisect
import re
import sys

import lib_config as cfg
import lib_blocks as lb

#: #328 · lo que este barrido NO puede juntar, declarado (D-43). Un eje descubierto en el paso 3b
#: vive en la respuesta del agente y no toca el disco: decir «0 propuestas» sin nombrar esta ausencia
#: convertiría un hueco conocido en un veredicto.
NO_BARRIBLE = (
    ("ejes descubiertos en el paso 3b (#307/#310)",
     "viven en la conversación, no en disco — el agente los propone y los escribe el usuario en "
     "`themes.yaml`"),
)


def scope_requests(slug: str | None = None) -> tuple:
    """Requests to widen a source's `alcance`, as the extractor wrote them (#241/#328).

    `hueco` is where the prompt tells the extractor to leave what the declared scope kept it from
    reading: the framework refuses to widen the scope on its own, so the request has nowhere else to
    go.

    Returns `([(bibcode, subject, verbatim motive, context)], population, signed)` — every producer
    returns those three, and a row is four columns wide so the verbatim motive stays verbatim
    (#328) while the context —here, the scope in force— travels next to it. The population is the
    number of extractions actually read, because a `0` without a denominator does not tell «I
    looked at everything» from «there was nothing to look at» (INV-40).

    ⛔ #402 — three things this used to get wrong, and the first was a FALSE CLEAN with a declared
    population: (1) `hueco` is a **string** in the schema every extractor receives
    (`"hueco":""` in the prompt's output block) and this read it with `as_list`, which turns a
    scalar into `[]` — so the loop never ran and the screen printed a zero over 206 non-empty
    fields; (2) the prompt tells the extractor to leave the scope request in `salvedades`, which
    this never read; and (3) the population is **long sources** — the category is about widening
    the declared scope of a long source, and the gap field of an 11-page paper is a general-purpose
    field the prompt asks to fill always, not a request to widen anything. Counting those would
    list every extraction in the vault as a proposal, which is the noise that makes a category
    stop being read.

    So: population = extractions whose paper note declares `unidad_cita` other than `linea`; a
    request is any non-empty `hueco` (string, or list — both are tolerated on READ, never
    normalised on write) or any PROSE `salvedades` item (a string, or a map without `tipo`: the
    structured ones are decidable facts about the artefact, not requests).

    ⛔ #435 — the signature of this one lands in `alcance:` of `themes.yaml` (the authority, #312)
    and it is **free text**, so nobody can decide whether THIS request is the one that was granted.
    The row therefore carries the scope IN FORCE next to the request —which is what lets a person
    decide in one line— and `report` declares the cross as NOT decidable instead of showing a
    signed proposal as pending forever (D-43). The queue is not filtered on a guess: a filter that
    guesses wrong loses the request, and a request nobody reads is lost by definition (#328)."""
    out, poblacion = [], 0
    alcances = cfg.declared_scopes()
    # #693 — one walk (`iter_extractions`) and the identity INSIDE (#374): with `f.stem`, a reading
    # under a lens (`<bib>__<lente>.json`) found no note and fell out of the population unannounced
    for f, data in cfg.iter_extractions(slug):
        bib = cfg.extraction_identity(data) if data else ""
        if not bib or not is_long_source(bib):
            continue
        poblacion += 1
        alc = str((alcances.get(bib) or (None, None, None))[0] or "").strip()
        for texto in scope_request_texts(data):
            # ⚠ el motivo va VERBATIM (#328) y el alcance vigente viaja en su propia columna:
            # concatenarlo adentro rompería justo la propiedad que esta superficie promete.
            out.append((bib, f.parent.name, texto,
                        f"alcance vigente: {alc or 'NO DECLARADO'}"))
    return out, poblacion, []


def is_long_source(bibcode: str) -> bool:
    """Does this paper's note declare it is cited by page/section, i.e. a LONG source (#80)?

    Read from the note's frontmatter, which is where `unidad_cita` lives (the extraction JSON does
    not carry it). A missing note or `linea` (the default) is «not long»."""
    nota = cfg.PAPERS / f"{cfg.note_stem(bibcode)}.md"
    if not nota.exists():
        return False
    fm = cfg.split_fm(nota.read_text(encoding="utf-8")) or {}
    unidad = str(fm.get("unidad_cita") or "").strip()
    return bool(unidad) and unidad != "linea"


def scope_request_texts(data: dict) -> list:
    """The verbatim requests one extraction JSON carries: its `hueco` and its prose `salvedades`.

    `hueco` may arrive as a string (the schema) or a list (tolerated); a `salvedades` item is
    prose when it is a string or a map with no `tipo` — the structured ones (`SALVEDAD_TIPOS`) are
    decidable facts about the artefact, which the harvester checks, not requests to a person."""
    textos: list = []
    hueco = data.get("hueco")
    for h in (hueco if isinstance(hueco, list) else [hueco]):
        texto = h if isinstance(h, str) else str(h.get("hueco") or "") if isinstance(h, dict) else ""
        if texto.strip():
            textos.append(texto.strip())
    for s in cfg.as_list(data.get("salvedades")):
        if isinstance(s, str) and s.strip():
            textos.append(s.strip())
        elif isinstance(s, dict) and not s.get("tipo") and str(s.get("nota") or "").strip():
            textos.append(str(s["nota"]).strip())
    return textos


def refutations(slug: str | None = None) -> tuple:
    """Claims a READING retracted (`vistas[].refuta`, #212) — the one channel that runs backwards.

    `stars`/`thesis_links` are seeded **before** reading and `harvest_views` merges add-only, so a
    false claim used to be unfalsifiable by the reading itself. The harvester records it and
    **proposes**; applying it would be an LLM editing curation in silence. Returns
    `(pending, population, signed)`, the population being the paper notes read.

    ⛔ #435 — the signature lands in `decisiones` of the SUBJECT's registro (that is what
    `triage --drop-core` writes) and the artefact this reads is versioned and, by #311, not
    regenerable: `refuta` cannot be taken out without re-paying the reading, and `harvest_views`
    merges add-only. So without this cross the proposal was **permanent** — measured on a real
    vault, 60 of its 62 proposals were, and the case that found it had been signed and still
    printed the same `→` that had already been run.

    The cross is `cfg.dropped_from_subject`, the canonical implementation of the `sujeto` rail, and
    it needs `cfg.subject_slug` because a claim carries the NAME (`refuta: ["GJ 581"]`) while the
    registro is keyed by slug (`gj_581`). A subject whose name resolves to nothing stays PENDING —
    an unresolvable claim is not a signed one."""
    out, firmadas, poblacion = [], [], 0
    for f in cfg.note_paths(cfg.PAPERS):
        poblacion += 1
        fm = cfg.split_fm(f.read_text(encoding="utf-8")) or {}
        for v, suj, s_slug, estado, firma in refutation_states(f.stem, fm):
            if slug and suj != slug and s_slug != slug:
                continue
            if estado == REFUTA_PENDIENTE:
                out.append((f.stem, suj, str(v.get("motivo") or v.get("enfasis") or ""), ""))
            else:
                firmadas.append((f.stem, suj, f"ya descartado de `{s_slug}`: {firma}"
                                 + (" (el reclamo ya no está)" if estado == REFUTA_SIN_RECLAMO
                                    else ""), ""))
    return out, poblacion, firmadas


#: #628 · los estados de un `refuta` (#212), los MISMOS en las dos superficies (lint y propuestas).
REFUTA_PENDIENTE = "pendiente"
REFUTA_FIRMADA = "firmada"
REFUTA_SIN_RECLAMO = "firmada sin reclamo"


def refutation_states(stem: str, fm: dict) -> list:
    """`[(vista, refutado, slug, estado, firma)]` for every `refuta` of a paper note — THE rule (#628).

    Three states: **pendiente** (the claim is still in `stars`/`thesis_links` and nobody signed),
    **firmada** (`--drop-core` signed it, #435/#543 — the claim stays on purpose, #116) and
    **firmada sin reclamo** (signed and the claim also removed: still listed apart, AUD-207 — a
    signature is never silenced). Unsigned with the claim gone is resolved BY HAND (the second exit
    the lint offers) and is not returned: listing it would be the permanent proposal of #435.

    The lint and `refutations` used to compute this twice and diverged on a real vault (the lint
    required the claim, so the signed pair whose claim was removed vanished from it)."""
    reclamados = {str(x).strip() for x in
                  cfg.as_list(fm.get("stars")) + cfg.as_list(fm.get("thesis_links"))}
    out = []
    for v in cfg.as_list(fm.get("vistas")):
        if not isinstance(v, dict):
            continue
        for suj in cfg.as_list(v.get("refuta")):
            suj = str(suj)
            s_slug = cfg.subject_slug(suj)
            firma = dropped_signature(s_slug, stem) if s_slug else None
            presente = suj.strip() in reclamados
            if firma is not None:
                out.append((v, suj, s_slug, REFUTA_FIRMADA if presente else REFUTA_SIN_RECLAMO,
                            firma))
            elif presente:
                out.append((v, suj, s_slug, REFUTA_PENDIENTE, None))
    return out


def dropped_signature(slug: str, bibcode: str) -> str | None:
    """The motive with which `--drop-core` signed the pair `(bibcode, slug)`, or `None` (#435).

    `cfg.dropped_from_subject` is the canonical implementation of the `sujeto` rail (#112) — this
    only adds the tolerance this surface needs: an **unreadable** registro leaves the proposal
    PENDING instead of reading as «nobody signed». That is the safe direction here (the proposal
    stays visible, which is the whole point of #328) and it is not silent anywhere else: the lint
    blocks the unreadable registro as a finding of its own (AUD-131/INV-139)."""
    try:
        return cfg.dropped_from_subject(slug).get(bibcode)
    except cfg.UnreadableRegistro:
        return None


#: #328 · una celda vacía del inventario **es** una query: el eje existe y esa fuente no lo dice.
_VACIA = re.compile(r"^[\s\-–—.·]*$")


def empty_axis_cells(slug: str | None = None) -> tuple:
    """Empty cells of a `## Inventario por eje`: the next search, written down (#310 §4).

    The contrast table has one row per paper for each axis where the papers DISAGREE, so a cell with
    nothing in it is not a formatting defect: it says *this source has not been asked about this
    axis*. Returns `(rows, population, signed)` — `signed` is always empty **and that is the point**
    (#435): this is the one producer that reads the NOTE, so the proposal disappears on its own when
    the cell gets filled. It is the counterexample that shows what a closable proposal looks like."""
    out, poblacion = [], 0
    notas = [p for p in cfg.note_paths(cfg.STARS)
             + cfg.note_paths(cfg.CONCEPTS, "*/*.md")
             if not slug or p.stem == slug]
    for f in sorted(notas):
        texto = f.read_text(encoding="utf-8")
        corte = cfg.section_start(texto, "## Inventario por eje")
        if corte < 0:                    # `section_start` devuelve -1, no None
            continue
        poblacion += 1
        cuerpo = []
        for ln in texto[corte:].split("\n")[1:]:
            if ln.startswith("## "):
                break                    # hasta el próximo encabezado de nivel 2
            cuerpo.append(ln)
        for ln in cuerpo:
            if not ln.lstrip().startswith("|"):
                continue
            celdas = lb.split_row(ln)
            if len(celdas) < 3 or set(celdas[0]) <= set("-: ") or celdas[0].lower() == "eje":
                continue
            if any(_VACIA.match(c) for c in celdas[1:]):
                out.append((f.stem, celdas[0], celdas[1], ""))
    return out, poblacion, []


#: #590 · el dueño de un valor de segunda mano en posición de cita: apellido (con su «et al.», «and
#: X» o «& X» opcional) seguido de un año. Sólo se usa el ÚLTIMO token del apellido como clave, que
#: es lo que empareja «van Leeuwen (2007)» con `first_author: van Leeuwen, F.`.
_OWNER_RE = re.compile(
    r"([A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü'\-]+)(?:\s+et\s+al\.?|(\s+(?:and|&|y)\s+[A-ZÁÉÍÓÚÑÜ][\w'\-]+))?"
    r",?\s*\(?((?:19|20)\d\d)")


def _cell_owners(celda: str) -> list:
    """`[(key, two_authors)]` of a *Segunda mano* cell. `two_authors` (#707): the cell names exactly
    two, «X & Y (year)» — after a comma it may be the tail of «A, B & C», and nothing is claimed."""
    return [(_owner_key(m.group(1), m.group(3)),
             bool(m.group(2)) and not celda[:m.start()].rstrip().endswith(","))
            for m in _OWNER_RE.finditer(celda)]
#: Cuántos dueños ausentes se listan; el resto se DECLARA en una fila final, nunca se calla.
#: ponytail: tope fijo, flag `--todos` si alguien necesita la cola entera.
MISSING_OWNERS_TOP = 25


class _Rest(tuple):
    """The «… y K más» row a capped list ends with: it stands for `k` proposals, not one (#614)."""
    k = 0


def _rest(k: int, *cols: str) -> _Rest:
    """The tail row of a capped list, carrying the `k` rows it stands for (#614)."""
    row = _Rest(cols)
    row.k = k
    return row


def _count(filas) -> int:
    """How many proposals `filas` holds — the capped tail counts what it hides (#614 · AUD-634)."""
    return sum(f.k if isinstance(f, _Rest) else 1 for f in filas)
#: La celda que cita un trabajo NO publicado todavía: su año es el del preprint, y el publicado sale
#: uno o dos años después (medido en Almagesto-Tesis: «Bonfils et al. (2011, submitted)» es
#: 2013A&A...549A.109B). Sólo con esta marca se acepta el corrimiento: sin ella, `Bonfils 2008` se
#: confundiría con un `Bonfils 2007` real y la propuesta se perdería.
_PREPRINT_RE = re.compile(r"submitted|in press|accepted|en prensa|enviado|aceptado|arxiv|preprint",
                          re.I)


def _owner_key(surname: str, year) -> tuple:
    """`(last surname token, year)` — the join key between a *Segunda mano* cell and a note (#590)."""
    toks = cfg.fold_key(surname).split()
    return (toks[-1] if toks else "", str(year or "").strip()[:4])


def _second_hand_owners(slug: str | None = None):
    """Every second-hand row of the vault with its owner RESOLVED (#590), one shared definition.

    Yields `(A, qué, valor, celda, dueños, claves)`: `dueños` is the set of note stems the cell
    resolves to —empty when the owner is ABSENT, `None` when the cell names nobody resolvable (not
    evaluable, D-43)— and `claves` the join keys that were tried. By `[[bibcode]]` in the cell, else
    by surname + year against `first_author`/`year` and the years of `versions[]` (D-19), with the
    preprint shift only when the cell marks it (`_PREPRINT_RE`)."""
    notas = cfg.note_paths(cfg.PAPERS)
    fms = {f.stem: cfg.split_fm(f.read_text(encoding="utf-8")) or {} for f in notas}
    # #697 (#536) — a paper the user took OUT of this subject (`--drop-core`) keeps its `stars:`;
    # unreadable registro: nothing subtracted, same tolerance as `dropped_signature`
    try:
        fuera = {cfg.note_stem(b) for b in cfg.dropped_from_subject(slug)} if slug else set()
    except cfg.UnreadableRegistro:
        fuera = set()
    indice: dict = {}
    for stem, fm in fms.items():
        if fm.get("first_author"):
            for y in [fm.get("year")] + [v[:4] for v in sorted(cfg.version_bibcodes(fm))]:
                indice.setdefault(_owner_key(cfg.author_surname(fm["first_author"]), y), set()).add(stem)
    for f in notas:
        fm = fms[f.stem]
        if slug and (f.stem in fuera or slug not in {
                cfg.subject_slug(str(s)) for s in
                cfg.as_list(fm.get("stars")) + cfg.as_list(fm.get("thesis_links"))}):
            continue
        for q, v, de in lb.second_hand_rows(f.read_text(encoding="utf-8")):
            if (bibs := lb._bibcodes(de)):
                claves = list(bibs)
                duenos = {cfg.note_stem(b) for b in bibs} & fms.keys()
            else:
                citados = _cell_owners(de)
                claves = [k for k, _ in citados]
                if not claves:
                    yield f.stem, q, v, de, None, []
                    continue
                if _PREPRINT_RE.search(de):
                    citados += [((a, str(int(y) + d)), dos) for (a, y), dos in citados
                                if y.isdigit() for d in (1, 2)]
                # a paper with another author count is another paper; an unknown count decides nothing
                duenos = {s for k, dos in citados for s in indice.get(k, ())
                          if not dos or str(fms[s].get("n_authors") or 2) == "2"}
            yield f.stem, q, v, de, duenos, claves


def missing_owners(slug: str | None = None) -> tuple:
    """The OWNERS of second-hand values that the vault does not have, ranked by how many values
    depend on each one (#590).

    #103 marks «this number is B's» and #279/#433 make the star note say so, but the value is only
    ever verified against A, the paper that repeated it. Measured on a real vault: 1455 of 3388
    second-hand values point to a paper with no note. Each row is one owner, with how many values
    and which papers lean on it: the list of primary sources worth fetching, decided by curation
    (`extra_core` / `append-knowledge`) — never ingested on its own, since many are catalogues or
    calibrations outside the lens.

    The owner is resolved by a `[[bibcode]]` in the cell (present iff its note exists) or by
    surname + year against `first_author`/`year` of every paper note. A cell naming no one that way
    («Tabla 1 compila de la literatura») is NOT EVALUABLE and is counted apart (D-43): it is not a
    missing owner, and it is not a present one either.

    Returns `(rows, population, signed, no_evaluables)`; `signed` is empty because the proposal
    closes on its own when the owner's note appears."""
    faltan: dict = {}          # clave → [celda tal cual, n valores, {papers}]
    poblacion = no_eval = 0
    for a, _q, _v, de, duenos, claves in _second_hand_owners(slug):
        poblacion += 1
        if duenos is None:
            no_eval += 1
        elif not duenos:
            # la celda va TAL CUAL (la primera que nombró a este dueño): es lo que se busca
            e = faltan.setdefault(claves[0], [lb.truncate_claim(de.strip(), 80), 0, set()])
            e[1] += 1
            e[2].add(a)
    orden = sorted(faltan.values(), key=lambda e: (-e[1], e[0]))
    filas = [(cita, f"{n} valor(es) en {len(ps)} paper(s)", "",
              "lo citan: " + ", ".join(sorted(ps)[:3]) + (f" (+{len(ps) - 3})" if len(ps) > 3 else ""))
             for cita, n, ps in orden[:MISSING_OWNERS_TOP]]
    if (resto := orden[MISSING_OWNERS_TOP:]):
        filas.append(_rest(len(resto), f"… y {len(resto)} dueño(s) más",
                           f"{sum(e[1] for e in resto)} valor(es)", "", ""))
    return filas, poblacion, [], no_eval


def _decimales(token: str) -> int:
    """How many decimals a quantity token carries — the precision A quotes it with (#590)."""
    return len(token.split(".")[1]) if "." in token else 0


def _numbers_of(text: str) -> list:
    """EVERY number of B's text, sorted — no filter (#590, devuelto por la instancia).

    ⛔ `lb.quantities` is the filter for A's CELL (it drops references, locators and short integers
    so a cell does not cross by accident), and applied to B it erased what had to be found: the
    `[0.67, 2.97]` of an interval read as a reference bracket, the `5.366` after `P [days]`. B's
    side is a haystack, so it keeps everything; only the TeX decimal (`4{,}31`) is undone."""
    plano = lb._TEX_ESPACIO_RE.sub("", lb._TEX_DECIMAL_RE.sub(r"\1", text))
    return sorted(float(m.group(0).replace(",", ".")) for m in lb._NUM_RE.finditer(plano))


def _quoted_from(token: str, numeros: list) -> bool:
    """Does B carry a number that A's `token` is a rounding OR a truncation of? (#590)

    The window is `[x − ½·10⁻ᵈ, x + 10⁻ᵈ)` at the `d` decimals A quotes: it holds B's `3.2357` for
    A's `3.24` (rounded) and B's `5.366` for A's `5.36` (truncated), at any number of decimals — a
    fixed set of roundings topped at four and lost every value quoted with five (`8.46321`)."""
    x, paso = float(token), 10.0 ** -_decimales(token)
    i = bisect.bisect_left(numeros, x - paso / 2 - 1e-12)
    return i < len(numeros) and numeros[i] < x + paso - 1e-12


def _verified_of(a: str) -> list:
    """The `segunda_mano_verificada` of paper A, or `[]` — an invalid form is the lint's (`fm_broken`)."""
    try:
        return cfg.load_verified_second_hand(cfg.split_fm(
            (cfg.PAPERS / f"{a}.md").read_text(encoding="utf-8")) or {}, entry=a)
    except cfg.VistasError:
        return []


def unconfirmed_second_hand(slug: str | None = None) -> tuple:
    """Second-hand values whose owner B IS in the vault but whose number is not in B's text (#590).

    The second half of #590: the value was verified against A, the paper that repeated it, and B
    sat on disk unread. Each value's specific quantities (`lb.quantities`) are looked for in B's
    `.txt` as a rounding or a truncation at the precision A quotes (`_quoted_from`) — A citing
    `3.24 d` for B's `3.2357 d` is the normal case, not a finding.

    ⛔ The silence does NOT accuse (#318): the `.txt` loses tables-as-image and equations without
    warning (#205), and a surname + year can resolve to the wrong paper. So this is a PROPOSAL
    —*open B's PDF*— never a lint finding. Not evaluable, counted apart: a value with no specific
    quantity, B without `.txt`, or B being A itself. Rows are grouped by B, so one PDF opened
    settles all of its rows. Returns `(rows, population, signed, no_evaluables)`."""
    numeros: dict = {}         # B → todos los números de su texto, ordenados
    filas, poblacion, no_eval = [], 0, 0
    firmadas, firmas, usadas = [], {}, set()   # #591: A → sus `segunda_mano_verificada`
    refirmar: list = []                        # #608: firma vigente cuyo valor no es el de hoy
    vistos: set = set()                        # las A en alcance: dónde puede haber una huérfana
    for a, q, v, _de, duenos, _claves in _second_hand_owners(slug):
        vistos.add(a)
        if not duenos:
            continue
        poblacion += 1
        if duenos == {a}:      # #614 · AUD-610 — B es A misma: no evaluable, contado aparte
            no_eval += 1
            continue
        cantidades = lb.quantities(v)
        for b in duenos - numeros.keys():
            s = cfg.txt_slug(stem := cfg.note_stem(b))
            numeros[b] = (_numbers_of((cfg.FULLTEXT / s / f"{stem}.txt").read_text(
                encoding="utf-8", errors="replace")) if s else [])
        if not cantidades or not any(numeros[b] for b in duenos):
            no_eval += 1
        elif not any(_quoted_from(x, numeros[b]) for x in cantidades for b in duenos):
            if a not in firmas:
                firmas[a] = _verified_of(a)
            firma = next(((b, d) for b in sorted(duenos) for d in firmas[a]
                          if cfg.reviewed_second_hand([d], b, q) is not None), None)
            valor = lb.truncate_claim(v.strip(), 80)
            if firma:
                usadas.add((a, id(firma[1])))
                # #608 — the signature covers the VALUE it saw: changed or not kept, it comes back
                firmado = cfg.signature_text(firma[1], "valor")
                if cfg.signed_text_matches(firmado, v.strip()):
                    firmadas.append((firma[0], a, f"verificado en {firma[1]['localizador']}: "
                                                  f"{firma[1]['motivo']}", ""))
                    continue
                refirmar.append((firma[0], a, valor, "⟲ re-firmá: " + (
                    f"el valor cambió desde la firma («{firmado}»)" if firmado else
                    "la firma no guarda `valor`") + f" — `que: {lb.truncate_claim(q.strip(), 60)}`"
                    f" (#608)"))
            else:
                filas.append((", ".join(sorted(duenos)), a, valor, lb.truncate_claim(q.strip(), 60)))
    # #256 — la firma que no exime ninguna fila es una afirmación falsa sobre la bóveda: se propone
    # sacarla (el número ya aparece, o el `ref`/`que` no es el que esta superficie imprime)
    for a in (vistos if slug else {f.stem for f in cfg.note_paths(cfg.PAPERS)}) - firmas.keys():
        firmas[a] = _verified_of(a)
    # ⛔ las huérfanas (y las de re-firmar, #608) van ARRIBA y fuera del tope (devuelto por la instancia): ordenadas entre las
    # pendientes caían en el «… y N más» y la firma falsa no se veía nunca
    huerfanas = sorted((d["ref"], a, f"`segunda_mano_verificada` huérfana: ninguna fila corresponde "
                                     f"a «{lb.truncate_claim(d['que'], 60)}» → sacala", "")
                       for a, decl in firmas.items() for d in decl if (a, id(d)) not in usadas)
    filas.sort()
    if len(filas) > MISSING_OWNERS_TOP:
        k = len(filas) - MISSING_OWNERS_TOP
        filas = filas[:MISSING_OWNERS_TOP] + [_rest(k, f"… y {k} valor(es) más", "", "", "")]
    return huerfanas + sorted(refirmar) + filas, poblacion, sorted(firmadas), no_eval


#: #435 · DÓNDE aterriza la firma de cada categoría, y si el barrido puede cruzarla. Los tres
#: estados de D-43, porque las dos formas de no poder cerrarse piden cosas opuestas: una se arregla
#: cruzando (y se cruzó), la otra sólo se puede DECLARAR — y mostrarlas iguales es lo que dejó 60 de
#: 62 propuestas permanentes en una bóveda real.
FIRMA_CRUZADA = "cruzada"
FIRMA_NO_CRUZABLE = "no cruzable"
FIRMA_SE_CIERRA_SOLA = "se cierra sola"


def report(slug: str | None = None) -> int:
    """Print every pending proposal with its verbatim motive, and DECLARE what it could not sweep."""
    #  @inv INV-147
    ambito = f"`{slug}`" if slug else "toda la bóveda"
    cfg.print_seguro(f"# Propuestas pendientes — {ambito}\n")
    total = 0
    *duenos, no_eval = missing_owners(slug)
    *sin_confirmar, no_eval_b = unconfirmed_second_hand(slug)
    for titulo, (filas, poblacion, firmadas), unidad, como, firma in (
        ("📐 Ampliar el `alcance` de una fuente larga (#241)", scope_requests(slug), "extracciones",
         "editá `sources[].alcance` en `themes.yaml` y corré `make_notes.py --restamp-alcance`",
         (FIRMA_NO_CRUZABLE, "la firma es el `alcance` de `themes.yaml` (#312) y es TEXTO LIBRE: "
                             "nadie puede decidir si ESTE pedido es el que se concedió. Cada fila "
                             "trae el alcance vigente al lado para que lo decidas en una línea")),
        ("↩ La lectura REFUTA el reclamo que la trajo (#212)", refutations(slug), "notas de paper",
         "`triage.py <slug> --drop-core <bibcode> --reason \"<motivo>\"`",
         (FIRMA_CRUZADA, "`decisiones` del registro del sujeto, carril `sujeto` (#112)")),
        ("🔍 Celda vacía del `## Inventario por eje` = la próxima query (#310)",
         empty_axis_cells(slug), "notas con inventario",
         "buscá ese eje en esa fuente, o declaralo hueco",
         (FIRMA_SE_CIERRA_SOLA, "lee la NOTA: la celda llena desaparece de la tabla")),
        ("📎 Fuente ORIGINAL de un valor de segunda mano que la bóveda no tiene (#590)",
         tuple(duenos), f"valores de segunda mano ({no_eval} sin dueño identificable: no evaluables)",
         "si querés confirmarlos en su fuente: `extra_core` + cadena, o `append-knowledge`",
         (FIRMA_SE_CIERRA_SOLA, "el dueño desaparece de la lista cuando su nota existe")),
        ("🔎 Valor de segunda mano que el texto de su dueño B no muestra — verificalo en el PDF (#590)",
         tuple(sin_confirmar), f"valores con dueño en la bóveda ({no_eval_b} no evaluables)",
         "abrí el PDF de B: si lo dice, firmalo en la nota de A (`segunda_mano_verificada`); si dice "
         "otro número, corregí la vista de A",
         (FIRMA_CRUZADA, "`segunda_mano_verificada: [{ref, que, valor, localizador, motivo}]` en la nota "
                         "de A (#591); el silencio del `.txt` NO acusa (#318), así que la fila trae "
                         "B · A · valor · qué para ir directo al PDF")),
    ):
        estado, porque = firma
        cfg.print_seguro(f"## {titulo} — {_count(filas)}")
        cfg.print_seguro(f"  > sobre {poblacion} {unidad} · firma: {estado} — {porque}")
        for a, b, motivo, contexto in filas:
            cfg.print_seguro(f"  · {a} · {b}" + (f" — «{motivo}»" if motivo else "")
                             + (f" · {contexto}" if contexto else ""))
        cfg.print_seguro(f"  → {como}\n" if filas else "  (ninguna)\n")
        # AUD-207 — lo FIRMADO se lista aparte y no se mezcla con la deuda real, igual que el
        # «considerado y rechazado» del lint. No se silencia: sin esto, la propuesta ya decidida
        # seguía en pantalla con el mismo `→` que alguien ya corrió.
        if firmadas:
            cfg.print_seguro(f"  ✓ {len(firmadas)} ya FIRMADA(s) — visible, no espera nada:")
            for a, b, por, _ctx in firmadas:
                cfg.print_seguro(f"      {a} · {b} — {por}")
            cfg.print_seguro("")
        total += _count(filas)
    cfg.print_seguro("## ⚠ NO BARRIBLE — se declara, no se cuenta como cero (D-43)")
    for que, porque in NO_BARRIBLE:
        cfg.print_seguro(f"  · {que}: {porque}")
    cfg.print_seguro(f"\n> {total} propuesta(s) esperando una decisión. ⛔ Esto NO es la deuda del "
                     f"lint: una propuesta necesita que alguien **firme**, no que alguien la agende.")
    return total


def main(argv=()) -> int:
    """CLI: lista las propuestas pendientes de la bóveda (o de un sujeto). Siempre sale 0."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("slug", nargs="?", help="acotar a un sujeto")
    # `argv` por defecto VACÍO, no `sys.argv`: un test que llama `main([])` leería los argumentos de
    # **pytest** (el mismo cuidado que documenta `lint.main`). El `__main__` pasa los reales.
    args = ap.parse_args(list(argv))
    report(args.slug)
    return 0


if __name__ == "__main__":
    cfg.stdout_tolerante()
    cfg.cli_exit(lambda: main(sys.argv[1:]))
