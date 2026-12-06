"""Cross what a `sources:` item DECLARES against its DOI, a `.bib` beside it, its PDF or its web snapshot (#353/#392).

An off-ADS source declares its metadata by hand (`title`/`author`/`year`) and nothing checked it:
measured in a real vault, a note published the author and title of ANOTHER paper — the synthetic
key, `first_author`, `title` and even the `motivo` in `themes.yaml` were all derived from the PDF's
FILE NAME (`RAICAR-N.pdf`), not from the document, whose first page names the real authors. Only
the `doi` and the PDF were right. It survived because the paper was never read (`sin vista`); the
first view would have propagated the false attribution into prose. Rule of method 4: a map that
attributes wrongly is worse than an empty one.

Four evidence rails, all already at hand, tried in this order (the first that answers wins):
- **`doi`** → Crossref (the same call `check_retractions` makes): first author, year, title. A DOI
  Crossref does not register (`10.48550/arXiv.*`, 5 of 32 in one vault) falls through.
- **a `.bib` in the directory of the DECLARED `pdf:` path** (#392): the user's own library, matched
  by DOI, by the PDF's file name in the entry's `file`, or by normalised title — never by author,
  which is what is being checked (`bib_match`) — structured and offline; in the measured case it held the four right
  answers nobody consulted. Same comparison as Crossref.
- **a PDF** → its FIRST PAGE via `pdftotext -f 1 -l 1`: author surname and year must appear there
  (title is not judged from a page: too many layout artefacts).
- **a `url:` source without PDF** → the head of the snapshot `fetch_web` wrote (#392): same weak
  test as the PDF page.
None of the four → `no-evaluable`, with the reason (D-43): never green.

It REPORTS and never rewrites `sources:` (curated, versioned config — same doctrine as
`triage --accept-source`). The verdict is PERSISTED in the versioned registry
(`fuentes_chequeadas`) together with a snapshot of what was declared, so the lint —offline by
contract— can report it: `autor`/`anio` block (a published false attribution), `titulo` and
`no-evaluable` are backlog, and a source whose declaration changed since the check counts as
unchecked. `ingest_theme` runs it at declare time; `python scripts/check_sources.py <slug>` runs
it on demand (`--dry-run` measures without writing).

⛔ And when the wrong one is the CATALOGUE there is a fourth way out (#463): `--firmar <key>
--campo <c> --motivo "<why>"` prints the `metadata_revisada` block that drops the blocking finding
to declared backlog. Without it the three prescribed fixes all ask for a FALSE attribution to be
published — measured on `2012Naik`, whose Crossref record splits the name as `given: Ganesh,
family: R.` and loses «Naik» — and the only way to a green exit was `--no-verify` on every commit.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import lib_config as cfg
import check_retractions as cr

VEREDICTOS = ("ok", "autor", "anio", "titulo", "no-evaluable")
_SPLIT_AUTHORS = re.compile(r",|&|;|\band\b|\bet al\b|\by\b", re.I)


def norm(s) -> str:
    """Comparison form: accents stripped, casefolded, non-alphanumerics collapsed to one space.

    Combining marks AND standalone modifier symbols go: `pdftotext` renders «Hyvärinen» as
    `Hyv¨arinen` (a bare diaeresis before the vowel), measured on 6 of 7 first pages of one
    author, and the surname was reported missing from every one of them."""
    t = "".join(ch for ch in str(s or "") if unicodedata.category(ch) != "Sk")   # `¨` suelto
    t = unicodedata.normalize("NFKD", t)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    t = t.encode("ascii", "ignore").decode()
    t = re.sub(r"(?<=[A-Za-z])(?=\d)", " ", t)          # `Herrero1`: el superindice de afiliacion
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t.casefold()).split())


def family_match(declared_author, found_family) -> bool:
    """Does the declared author name the same surname Crossref/the page gives? Compound surnames
    (`Le Bihan`, `van der Baan`, `Gomez-Herrero`) compare with spaces collapsed, and a declared
    LAST token (`Bihan`) matches a compound found surname: the last token alone was blocking
    correct entries (measured by the instance with the module, not among its 52 sources)."""
    nd, nf = norm(declared_family(declared_author)), norm(found_family)
    nd_full = norm(_SPLIT_AUTHORS.split(str(declared_author or ""), maxsplit=1)[0])
    if not nd or not nf:
        return False
    return nd == nf or nd_full.replace(" ", "") == nf.replace(" ", "") or nd == nf.split()[-1]


def declared_family(author) -> str:
    """The first author's SURNAME from a hand-written `author` field, normalised. Accepts
    `Hyvärinen, A.`, `Pendse et al.`, `Rasmussen & Williams`, `Gautam V. Pendse`."""
    apellido = cfg.author_surname(author).split()      # #612: one extraction for every reader
    return norm(apellido[-1]) if apellido else ""


def declared_of(item: dict) -> dict:
    """The snapshot of what the item declares — what the verdict was computed against."""
    return {"author": str(item.get("author") or "").strip(),
            "year": _year(item.get("year")),
            "title": str(item.get("title") or "").strip()}


def _year(v) -> int | None:
    """Four-digit year inside a hand-written value (`2011`, `"2011a"`, `2011-12-12`), or `None`."""
    m = re.search(r"\b(1[5-9]\d\d|20\d\d)\b", str(v or ""))
    return int(m.group(1)) if m else None


def datacite_meta(doi: str) -> dict | None:
    """`{family, year, title}` for a DOI that Crossref does not register, or `None` (#400).

    The rail that was missing, and it was not theoretical: measured on a real vault, the only net
    that caught a note carrying **another paper's title and author** —declared from memory, the
    failure #392 is about— was the official BibTeX of #397, because this check falls through on a
    `10.48550/arXiv.*` DOI and Crossref does not register those. `10.48550` is DataCite's arXiv
    prefix, and 5 of 32 DOIs of that vault are one.

    It reuses the content negotiation `fetch_bibtex` already does —one call, one implementation—
    and reads the entry with the same minimal parser the lint uses."""
    import fetch_bibtex as fb
    entrada, _fuente, _sin_medir = fb.doi_bibtex(doi)   # #468: el tercero es «no contestó»
    if not entrada:
        return None
    campos = cfg.bibtex_fields(entrada)
    # #460 — `bibtex_fields` ya no pela las llaves de protección (`{{Mayor}, Michel}`): se las
    # dejaba a `fold_tex`, que las necesita para saber dónde termina un comando. Acá el pelado se
    # pide por el MISMO plegador, que además resuelve el acento de un apellido (`Cram{\'e}r`).
    autor = cfg.fold_tex(campos.get("author") or "")
    # BibTeX escribe `Apellido, Nombre and Otro, Otra`: el primer autor es lo que hay antes del
    # primer ` and `, y su apellido lo que hay antes de la coma (o la última palabra si no hay).
    primero = autor.split(" and ")[0].strip()
    familia = primero.split(",", 1)[0].strip() if "," in primero else (
        primero.split()[-1] if primero.split() else "")
    return {"family": familia, "year": _year(campos.get("year")),
            "title": cfg.fold_tex(campos.get("title") or "")}


def crossref_meta(msg: dict) -> dict:
    """`{family, year, title}` from a Crossref `message` (double derived from a real response)."""
    autores = [cfg.as_map(a) for a in cfg.as_list(msg.get("author"))]
    primero = next((a for a in autores if str(a.get("sequence") or "") == "first"),
                   autores[0] if autores else {})
    años = crossref_years(msg)
    titulo = cfg.as_list(msg.get("title"))
    return {"family": str(primero.get("family") or ""), "year": años[0] if años else None,
            "years": años, "title": str(titulo[0]) if titulo else ""}


def crossref_years(msg: dict) -> list:
    """Delegates to `cfg.crossref_years`, the single implementation of the rule (#414)."""
    return cfg.crossref_years(msg)


def compare_crossref(declared: dict, found: dict, fuente: str = "Crossref") -> tuple[str, str]:
    """Verdict of declared-vs-a-structured-record (Crossref, or the user's `.bib`, #392). Author
    and year are decidable and block; the title is compared normalised and is backlog
    (punctuation and case vary legitimately)."""
    if not found.get("family") and not found.get("year"):
        return "no-evaluable", f"{fuente} no trae autor ni año para esta fuente"
    if declared.get("author") and found.get("family") and not family_match(declared["author"], found["family"]):
        return "autor", f"declarado «{declared['author']}», {fuente} dice «{found['family']}»"
    años = found.get("years") or ([found["year"]] if found.get("year") else [])
    if declared.get("year") and años and declared["year"] not in años:
        return "anio", (f"declarado {declared['year']}, {fuente} dice "
                        f"{' / '.join(str(y) for y in años)}")
    if declared.get("title") and found.get("title") and norm(declared["title"]) != norm(found["title"]):
        return "titulo", f"declarado «{declared['title']}», {fuente} dice «{found['title']}»"
    return "ok", ""


# ── the user's own `.bib` next to the PDFs (#392, point 3) ──────────────────────────────────────
_BIB_ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.S)
_BIB_FIELD = re.compile(r"(\w+)\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|\"[^\"]*\"|[^,\n]+)", re.S)


_TEX_ACCENT_BRACED = re.compile(r"\{\\[\"'`^~=.uvHrcdb]\s*([A-Za-z])\}")      # {\"a}
_TEX_ACCENT = re.compile(r"\\[\"'`^~=.uvHrcdb]\s*\{?\s*([A-Za-z])\s*\}?")   # \"a · \"{a}


def _untex(v: str) -> str:
    """Fold TeX accent commands (`Hyv{\\"a}rinen`, `Mars, J\\'er\\^ome`) to the bare letter: the
    comparison strips accents anyway, and the detail line should not print them raw."""
    return _TEX_ACCENT.sub(r"\1", _TEX_ACCENT_BRACED.sub(r"\1", v))


def bib_entries(path: Path) -> list:
    """Entries of a BibTeX file as `{tipo, clave, <fields lowercased>}`; braces/quotes stripped,
    one level of nested braces tolerated. Small on purpose (no dependency): the fields this rail
    reads are `author`, `year`, `title`, `doi`, `file`."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    out = []
    for m in _BIB_ENTRY.finditer(text):
        ini = m.end()
        fin = text.find("\n@", ini)
        cuerpo = text[ini:fin if fin > 0 else len(text)]
        campos = {"tipo": m.group(1).lower(), "clave": m.group(2)}
        for f in _BIB_FIELD.finditer(cuerpo):
            v = f.group(2).strip().strip(",").strip()
            if v[:1] in "{\"":
                v = v[1:-1]
            campos[f.group(1).lower()] = " ".join(_untex(v).replace("{", "").replace("}", "").split())
        out.append(campos)
    return out


def bib_meta(entry: dict) -> dict:
    """`{family, year, title}` from a `.bib` entry: the first author's surname (`Last, First and
    …` or `First Last and …`), the four-digit year, the title without braces."""
    primero = re.split(r"\s+and\s+", str(entry.get("author") or ""), maxsplit=1)[0].strip()
    family = primero.split(",")[0].strip() if "," in primero else (primero.split() or [""])[-1]
    return {"family": family, "year": _year(entry.get("year")), "title": str(entry.get("title") or "")}


def bib_match(item: dict, entries: list) -> dict | None:
    """The `.bib` entry for this `sources:` item: by DOI, else by the PDF's file name inside the
    entry's `file` field, else by normalised title. Never by author (that is what is being checked)."""
    doi = str(item.get("doi") or "").strip().casefold()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi)
    if doi:
        for e in entries:
            if re.sub(r"^https?://(dx\.)?doi\.org/", "", str(e.get("doi") or "").strip().casefold()) == doi:
                return e
    nombre = Path(str(item.get("pdf") or "")).name
    if nombre:
        for e in entries:
            if nombre in str(e.get("file") or ""):
                return e
    titulo = norm(item.get("title"))
    if titulo:
        for e in entries:
            if norm(e.get("title")) == titulo:
                return e
    return None


def bib_files_near(item: dict) -> list:
    """`*.bib` in the directory of the DECLARED `pdf:` path (the user's library, not the vault
    copy): that is where the spreadsheet with the four right answers was sitting (#392)."""
    decl = str(item.get("pdf") or "").strip()
    if not decl:
        return []
    p = Path(decl).expanduser()
    d = (p if p.is_absolute() else cfg.ROOT / p).parent
    return sorted(d.glob("*.bib")) if d.is_dir() else []


def web_snapshot(item: dict, slug: str) -> str | None:
    """Body of the web snapshot `fetch_web` wrote for a `url:` source, or `None` (#392, point 4)."""
    key = str(item.get("key") or "").strip()
    f = cfg.FULLTEXT / slug / f"{cfg.note_stem(key)}.txt"
    if not key or not f.is_file():
        return None
    text = f.read_text(encoding="utf-8", errors="replace")
    if cfg.FULLTEXT_WEB_MARK not in text.split("\n", 1)[0]:
        return None
    marca = "# ---- contenido extraído (defuddle) ----"
    i = text.find(marca)
    return text[i + len(marca):] if i >= 0 else text


def compare_pdf(declared: dict, page: str, donde: str = "la primera página del PDF") -> tuple[str, str]:
    """Verdict of declared-vs-a-page of text (PDF first page, or the head of a web snapshot): the
    surname and the year must be ON it. Weak evidence: never blocks (see the lint)."""
    texto = norm(page)
    if not texto.strip():
        return "no-evaluable", f"{donde} no tiene texto (¿escaneo sin OCR?)"
    import extract_fulltext
    ok, motivo = extract_fulltext.is_legible(page)
    if not ok:
        # Measured on the instance: four PDFs of one author render as glyphs (fonts without
        # ToUnicode) and the rail said «the surname is missing». Illegible is not evaluable.
        return "no-evaluable", f"{donde} ilegible ({motivo}) — abrila a ojo"
    fam = declared_family(declared.get("author"))
    fam_full = norm(_SPLIT_AUTHORS.split(str(declared.get("author") or ""), maxsplit=1)[0]).replace(" ", "")
    if fam and not re.search(rf"\b{re.escape(fam)}\b", texto) and fam_full not in texto.replace(" ", ""):
        return "autor", f"declarado «{declared['author']}» y el apellido no está en {donde}"
    if declared.get("year") and not re.search(rf"\b{declared['year']}\b", texto):
        # ⛔ AUSENCIA ≠ CONTRADICCIÓN (#414). Una portada que no imprime el año declarado no lo
        # DESMIENTE: no consta. Medido sobre las 21 fuentes con PDF de una bóveda real, el
        # veredicto `anio` por esta vía salió 13 veces y fue falso las 13 — preprints y actas cuya
        # p.1 lleva la fecha de OTRA cosa: el sello de arXiv, la fecha de envío, el número de un
        # programa de becas, el identificador `1907.02579` y hasta la dirección postal
        # `2015 Neil Avenue`. Ninguna de esas páginas afirma un año de publicación distinto. Con
        # el mismo ⛔ que un año desmentido por Crossref, la categoría enterraba su único hallazgo
        # verdadero entre falsos, que es el modo de falla de la regla de método nº 4.
        # ⚠ Lo que la volvería decidible es exigir el año en CONTEXTO de publicación (©, «Vol.»,
        # «Received»); no se implementa porque no hay un solo verdadero positivo contra el que
        # medirlo, y una guarda afinada a ciegas es la que después nadie sabe por qué está.
        # El apellido SÍ discrimina y se queda: es lo que cazó la atribución fabricada de #353.
        return "no-evaluable", (f"declarado {declared['year']} y ese año no está en {donde}: no "
                                f"consta (una portada que no lo imprime no lo desmiente)")
    if not fam and not declared.get("year"):
        return "no-evaluable", "el item no declara `author` ni `year`: no hay nada que cruzar"
    return "ok", ""


def pdf_first_page(pdf: Path) -> str | None:
    """Text of page 1 via `pdftotext -f 1 -l 1`; `None` when the tool or the file is missing."""
    if shutil.which("pdftotext") is None or not pdf.is_file():
        return None
    r = subprocess.run(["pdftotext", "-f", "1", "-l", "1", str(pdf), "-"],
                       capture_output=True, text=True, errors="replace")
    return r.stdout if r.returncode == 0 else None


def resolve_pdf_path(item: dict, slug: str) -> Path | None:
    """The vault copy first (`raw/pdfs/<slug>/<key>.pdf`), else the declared `pdf:` path."""
    key = str(item.get("key") or "").strip()
    copia = cfg.PDFS / slug / f"{cfg.note_stem(key)}.pdf"
    if copia.is_file():
        return copia
    decl = str(item.get("pdf") or "").strip()
    if not decl:
        return None
    p = Path(decl).expanduser()
    return p if p.is_absolute() else cfg.ROOT / p


def check_item(item: dict, slug: str) -> dict:
    """One item → its record: `{key, fecha, via, doi, declarado, encontrado, veredicto, detalle}`."""
    key = str(item.get("key") or "").strip()
    declared = declared_of(item)
    rec = {"key": key, "fecha": dt.date.today().isoformat(), "doi": item.get("doi") or None,
           "declarado": declared, "encontrado": {}, "via": None}
    doi = str(item.get("doi") or "").strip()
    sin_crossref = ""
    if doi:
        msg, estado = cr.crossref_message(doi, cr._ua())
        if msg is not None:
            rec["via"] = "crossref"
            found = crossref_meta(msg)
            rec["encontrado"] = found
            rec["veredicto"], rec["detalle"] = compare_crossref(declared, found)
            return rec
        # #400 — el DOI que Crossref no registra (`10.48550/arXiv.*`, 5 de 32 en una bóveda) tiene
        # su propio carril ANTES de caer al PDF: DataCite, por la misma content negotiation que ya
        # hace `fetch_bibtex`. Medido: la única red que cazó una nota con el título y el autor de
        # OTRO paper —declarados de memoria, el fallo de #392— fue el BibTeX oficial de #397,
        # porque acá el DOI de DataCite caía en silencio hasta el carril débil del PDF.
        if (dc := datacite_meta(doi)) is not None:
            rec["via"] = "datacite"
            rec["encontrado"] = dc
            rec["veredicto"], rec["detalle"] = compare_crossref(declared, dc, fuente="DataCite")
            return rec
        sin_crossref = f"Crossref: {estado} para {doi}; DataCite tampoco lo resolvió; "
    # #392 (3): the user's own `.bib` next to the PDFs — structured, offline, and in the measured
    # case it held the four right answers nobody consulted. Same comparison as Crossref.
    for bib in bib_files_near(item):
        e = bib_match(item, bib_entries(bib))
        if e is not None:
            rec["via"] = "bib"
            rec["encontrado"] = {**bib_meta(e), "bib": bib.name, "clave": e.get("clave")}
            rec["veredicto"], rec["detalle"] = compare_crossref(declared, bib_meta(e), fuente=f"`{bib.name}`")
            return rec
    pdf = resolve_pdf_path(item, slug)
    page = pdf_first_page(pdf) if pdf else None
    rec["via"] = "pdf"
    if page is None:
        # #392 (4): a `url:` source has no PDF; the head of the snapshot `fetch_web` wrote is the
        # page to look at (defuddle puts the page title first). Weak evidence, like the PDF rail.
        cuerpo = web_snapshot(item, slug)
        if cuerpo is not None:
            rec["via"] = "web"
            rec["encontrado"] = {"snapshot": " ".join(cuerpo.split())[:200]}
            rec["veredicto"], rec["detalle"] = compare_pdf(declared, "\n".join(cuerpo.split("\n")[:60]),
                                                           donde="el arranque del snapshot web")
            return rec
        rec.update(veredicto="no-evaluable",
                   detalle=sin_crossref
                   + ("sin PDF legible en disco" if pdf is None or not pdf.is_file()
                      else "`pdftotext` no está o falló") + " — no hay contra qué cruzar")
        return rec
    rec["encontrado"] = {"primera_pagina": " ".join(page.split())[:200]}
    rec["veredicto"], rec["detalle"] = compare_pdf(declared, page)
    return rec


def run(slug: str, dry_run: bool = False) -> dict:
    """Check every `sources:` item of `slug`; persist to the registry unless `dry_run`."""
    _, meta = cfg.theme_by_slug(slug)
    items = [s for s in cfg.as_list(meta.get("sources")) if isinstance(s, dict) and s.get("key")]
    records = {}
    for it in items:
        r = check_item(it, slug)
        records[r["key"]] = r
        marca = {"ok": "✓", "no-evaluable": "?"}.get(r["veredicto"], "⛔" if r["veredicto"] in ("autor", "anio") else "⚠")
        cfg.print_seguro(f"  {marca} {r['key']} [{r['via']}] {r['veredicto']}"
                         + (f": {r['detalle']}" if r["detalle"] else ""))
    n = {v: sum(1 for r in records.values() if r["veredicto"] == v) for v in VEREDICTOS}
    cfg.print_seguro(f"check_sources `{slug}`: {len(records)} fuente(s) — "
                     + " · ".join(f"{k} {v}" for k, v in n.items() if v)
                     + (" (dry-run: el registro NO se escribe)" if dry_run else ""))
    if not dry_run and records:
        data = cfg.load_registro(slug)
        data.setdefault("slug", slug)
        prev = cfg.as_map(data.get("fuentes_chequeadas"))
        prev.update(records)
        data["fuentes_chequeadas"] = prev
        cfg.save_registro(slug, data)
        cfg.print_seguro(f"  → registrado en {cfg.registro_path(slug)} (`fuentes_chequeadas`)")
    return records


#: The fields this check crosses and can sign; `pages` is in `cfg.METADATA_CAMPOS` only for
#: `fetch_bibtex` (#593), which is the one that compares it (AUD-625).
SIGNABLE = tuple(c for c in cfg.METADATA_CAMPOS if c != "pages")


def firmar(slug: str, key: str, campo: str, motivo: str) -> int:
    """Print the `metadata_revisada` block for `key` — the fourth way out, when the CATALOGUE is
    the wrong one (#463).

    PROPOSES and does not write: `sources:` is curated, versioned config (same doctrine as
    `triage --accept-source`). The two values come from the REGISTRY —what the check actually
    compared— and never from memory (#392): a signature typed by hand would cover a state nobody
    measured, and then it covers nothing the day the catalogue moves.
    """
    if campo not in SIGNABLE:
        cfg.print_seguro(f"⛔ `--campo {campo}` fuera del vocabulario ({', '.join(SIGNABLE)})")
        return 2
    if not str(motivo or "").strip():
        cfg.print_seguro("⛔ `--motivo` vacío: la firma sin motivo no es auditable (#463)")
        return 2
    rec = cfg.as_map(cfg.as_map(cfg.load_registro(slug).get("fuentes_chequeadas")).get(key))
    if not rec:
        cfg.print_seguro(f"⛔ `{key}` no tiene cruce registrado en {cfg.registro_path(slug)}: corré "
                         f"primero `python scripts/check_sources.py {slug}` — una firma sobre un "
                         f"veredicto que nadie midió no cubre nada")
        return 2
    v = str(rec.get("veredicto") or "")
    esperado = {"autor": "author", "anio": "year", "titulo": "title"}.get(v)
    if esperado != campo:
        cfg.print_seguro(f"⛔ el cruce del {rec.get('fecha')} para `{key}` dice `{v}`, no un "
                         f"desacuerdo de `{campo}`: no hay nada que firmar en ese campo")
        return 2
    declarado = cfg.as_map(rec.get("declarado")).get(campo)
    hallado = cfg.as_map(rec.get("encontrado"))
    catalogo = hallado.get("family" if campo == "author" else campo)
    # ⛔ Si ya hay firma, decir CUÁL de los tres estados es: «ya está firmada» y «la firma quedó
    # vieja» piden acciones opuestas —no tocar nada contra re-firmar—, y una firma rota pide
    # arreglar la que está, no agregar otra abajo. Lo decide la misma función que el lint (#463).
    item = next((s for s in cfg.as_list(cfg.as_map(cfg.theme_by_slug(slug)[1]).get("sources"))
                 if isinstance(s, dict) and str(s.get("key") or "").strip() == key), {})
    estado, detalle = cfg.metadata_review(item, campo, declarado, catalogo)
    if estado == "firmada":
        cfg.print_seguro(f"✓ `{key}`/`{campo}` YA está firmada el {detalle.get('fecha')}: "
                         f"{detalle.get('motivo')}\n  → no hay nada que hacer; el lint ya la "
                         f"reporta como declarada")
        return 0
    if estado in ("vencida", "rota"):
        cfg.print_seguro(f"⚠ hay una firma que NO cubre el hallazgo de hoy: {detalle}\n"
                         f"  → reemplazá esa entrada por la de abajo (no agregues una segunda)\n")
    cfg.print_seguro(f"Cruce del {rec.get('fecha')} [{rec.get('via')}]: {rec.get('detalle')}\n")
    cfg.print_seguro(cfg.metadata_revisada_snippet(key, campo, declarado, catalogo, motivo,
                                                   dt.date.today().isoformat()))
    cfg.print_seguro("\n⚠ Se PROPONE y no se escribe: `sources:` es config curada. Pegalo, y el "
                     "lint baja el hallazgo a backlog declarado.")
    return 0


def main(argv=None) -> int:
    """CLI: `check_sources.py <slug> [--dry-run | --firmar KEY --campo C --motivo M]`."""
    cfg.stdout_tolerante()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("slug")
    ap.add_argument("--dry-run", action="store_true", help="mide y no escribe el registro")
    ap.add_argument("--firmar", metavar="KEY",
                    help="firma que el equivocado es el CATÁLOGO para esa fuente (#463): imprime "
                         "el bloque `metadata_revisada` listo para pegar, no lo escribe")
    ap.add_argument("--campo", choices=SIGNABLE, help="qué campo firma `--firmar`")
    ap.add_argument("--motivo", help="por qué el catálogo se equivoca (obligatorio con `--firmar`)")
    args = ap.parse_args(argv)
    cfg.refuse_unhonored(ap, [(f, getattr(args, f[2:]), "--firmar", args.firmar)
                              for f in ("--campo", "--motivo")])
    if args.firmar:
        if not args.campo:
            ap.error("`--firmar` necesita `--campo` (el chequeo compara campo por campo)")
        return firmar(args.slug, args.firmar, args.campo, args.motivo or "")
    run(args.slug, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    cfg.cli_exit(main)
