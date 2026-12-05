#!/usr/bin/env python3
"""Replace a paper's PDF with another copy — the preprint by its published version (#436).

WHY IT EXISTS. `#298` is the largest backlog category of a real vault (161 of 264 paper notes: a
note whose bibcode is the published one while the PDF it reads is the preprint) and its `→` sent the
operator to `fetch_pdf.py <slug> --force`, which **does not apply to the normal case**: the
publisher's copy is behind a paywall and the user brings the file by hand. When the file arrives,
there was no command that installed it — measured replacing 11 preprints, the whole thing ran from a
scratch script that was never versioned, and three of the pieces it had to touch contradicted each
other:

1. the PDF lives under **every slug** that ingested the paper (`2010ApJ...722..937D` under `gj_581`
   AND `rv-doppler`), and nobody enumerated them;
2. re-extracting ONE `.txt` was impossible: `extract_fulltext.py` takes a **slug** and its
   `--force` re-extracts all of it, which expires the source anchors (D-20) of every paper in the
   theme — collateral damage on pairs nobody touched. That is why this needs `--bibcode` (#436);
3. the guard of `#383` (a changed `pdf_sha` nulls `pdf_source`/`eprint_version`) **cannot fire** on
   most of the vault: 247 notes have a PDF and only 25 have a `pdf_sha`, so on the other 222 the
   replacement is invisible and the note keeps saying `pdf_source: eprint` over a publisher's PDF.

⛔ **And the piece that did not exist anywhere: the EXTRACTION keeps the preprint's pages.**
`raw/extraccion/**` is versioned and not regenerable (#311), so after the replacement the vault
holds an extraction citing `p. 5` of a document that is no longer on disk while the new PDF
paginates by volume (Cardoso 1998 starts at 2009; Dawson 2010 at 937). The quoted text stays right —
`contrast --validar` gave **0 alterations** over the five notes touched — but **every locator is
wrong**, and nothing surfaced it. This stamps `_paginacion` on the extraction (metadata, the same
shape `sweep_external` uses for the ground-truth `_cambios`) and the lint reports it.

What it does NOT do, on purpose: it does not re-verify, it does not rewrite a locator, and it does
not touch the prose. It prints the re-verification scope and stops — 11 replacements expired **76**
pairs, ~7 per paper, and extrapolated to the 70 high-priority ones of that vault that is of the
order of **500** pairs. Deciding when to pay that is not this script's call.

    python scripts/replace_pdf.py <bibcode> <ruta.pdf> --source publisher --reason "<motivo>"
    python scripts/replace_pdf.py <bibcode> <ruta.pdf> --source publisher --reason "…" --dry-run
    python scripts/replace_pdf.py <bibcode> <ruta.pdf> --source publisher --slug <slug> --reason "…"
                                                        # primera copia, sin PDF previo (#513)
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import shlex
import subprocess
import sys
from pathlib import Path

import lib_config as cfg
import lib_blocks as lb
import make_notes as mn


class ReplaceError(RuntimeError):
    """A refusal of this script: the replacement does not happen and nothing is written."""


def pdf_copies(bibcode: str) -> list:
    """Every copy of this paper's PDF on disk, one per slug that ingested it (#436).

    ⛔ The unit of the replacement is the PAPER and the unit of storage is the **slug**, so a
    replacement that writes one copy leaves the others reading the old document — and `pdf_slug`
    resolves only ONE (declared precedence, #305), which is right for reading and wrong for
    writing. Measured: 2 of the 11 papers replaced lived under two slugs each — counting slugs of
    the PDF; the `.txt` lives in MORE slugs (D-18), and that side is `cfg.bibcode_slugs` (#448)."""
    stem = cfg.note_stem(bibcode)
    return sorted(cfg.PDFS.glob(f"*/{stem}.pdf")) if cfg.PDFS.exists() else []


def first_pages_text(pdf: Path) -> str:
    """The text of the first pages of a PDF — enough for the arXiv stamp (INV-29).

    `pdftotext -f 1 -l 2`, the same two-page scope `cfg.arxiv_stamp` reads, because the stamp sits
    in the side margin of **every** page and reading further would pick up the `arXiv:` ids of the
    bibliography, which belong to other works. An empty string when `pdftotext` is missing or
    fails: *unknown*, never «there is no stamp»."""
    try:
        r = subprocess.run(["pdftotext", "-layout", "-f", "1", "-l", "2", str(pdf), "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=120)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def check_incoming(bibcode: str, nuevo: Path, source: str) -> list:
    """Refusals BEFORE touching anything: same file, wrong vocabulary, preprint sold as published.

    Three of them, and each one happened in the measured session:
    - the file handed over was **the same preprint** already on disk (equal sha: nothing to
      replace, and going ahead would expire 7 pairs for nothing);
    - `--source` outside the closed vocabulary (#296), which would fall through the `else` of
      every `== "eprint"` in silence;
    - the file carries the **arXiv stamp** in its margin and is being declared `publisher`/`ads`.
      That one is the whole point of `pdf_source` (#57): with `eprint`, a numeric discrepancy
      against a published value is a candidate version difference and the note is NOT «corrected»
      towards the preprint. A document that declares itself a preprint cannot be filed as the
      published one."""
    errores = []
    if not nuevo.exists():
        errores.append(f"{nuevo}: no existe")
        return errores
    if nuevo.read_bytes()[:4] != b"%PDF":
        errores.append(f"{nuevo}: no empieza con el magic `%PDF` — ¿es un PDF?")
        return errores
    if source not in cfg.PDF_SOURCE_OK:
        errores.append(f"`--source {source}` no está en el vocabulario cerrado (#296): "
                       f"{' | '.join(cfg.PDF_SOURCE_OK)}")
    sha_nuevo = lb.sha10(nuevo.read_bytes())
    iguales = [c for c in pdf_copies(bibcode) if lb.sha10(c.read_bytes()) == sha_nuevo]
    if iguales:
        errores.append(f"el archivo entrante es BYTE A BYTE el que ya está en "
                       f"`{iguales[0].parent.name}` (sha {sha_nuevo}): no hay nada que reemplazar, "
                       f"y hacerlo vencería los pares anclados a ese PDF por nada")
    primeras = first_pages_text(nuevo)
    # ⛔ #531 — la carátula de un repositorio (HAL) corre en 1 TODOS los localizadores «p. N»: la
    # página impresa N del artículo queda en la N+1 del archivo, y nada lo avisa después.
    # @inv INV-168
    if (caratula := cfg.repository_cover(text=primeras)):
        errores.append(f"la página 1 del PDF entrante es una CARÁTULA de repositorio "
                       f"(«{caratula}»): instalado así, cada «p. N» queda corrido en 1. "
                       f"Quitala y volvé a correr con el resultado, declarándolo en `--reason`: "
                       f"`{cfg.strip_cover_command(nuevo)}`")
    marca = cfg.arxiv_stamp(primeras)
    if marca is not None and source in ("publisher", "ads"):
        version = f" {marca}" if marca else ""
        errores.append(f"el PDF entrante lleva la marca de arXiv{version} en el margen y se lo "
                       f"está declarando `{source}`: es un PREPRINT. Con `pdf_source: eprint` una "
                       f"discrepancia numérica es candidata a diferencia de versión (#57), así que "
                       f"archivarlo como publicado hace que la nota mande a re-verificar contra el "
                       f"documento equivocado")
    return errores


def drop_from_residue(bibcode: str) -> list:
    """Take `bibcode` out of every subject's `build/<slug>/missing_pdf.json` (#532) → the slugs
    touched. The residue says what is MISSING on disk and is the list the user is asked for (#530):
    only `fetch_pdf` rewrote it, so a PDF installed here stayed listed until the chain re-ran.
    An emptied residue is removed, as `fetch_pdf` does."""
    claves, tocados = {bibcode, cfg.note_stem(bibcode)}, []
    for f in sorted((cfg.ROOT / "build").glob("*/missing_pdf.json")):
        try:
            miss = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        quedan = [m for m in miss if not (isinstance(m, dict) and m.get("bibcode") in claves)]
        if len(quedan) == len(miss):
            continue
        if quedan:
            cfg.write_text_atomic(f, json.dumps(quedan, indent=2, ensure_ascii=False))
        else:
            f.unlink()
        tocados.append(f.parent.name)
    if tocados:
        cfg.print_seguro(f"  → sale del residuo `missing_pdf.json` de: {', '.join(tocados)} (#532)")
    return tocados


def ads_page_count(bibcode: str) -> int | None:
    """ADS's `page_count` of `bibcode`, from any subject's `build/<slug>/ads.json` (#531); `None`
    when no record carries it (an `ads.json` older than v1.340.2, or a paper off ADS)."""
    for f in sorted((cfg.ROOT / "build").glob("*/ads.json")):
        try:
            recs = json.loads(f.read_text(encoding="utf-8")).get("records") or []
        except (OSError, ValueError):
            continue
        for r in recs:
            if r.get("bibcode") == bibcode and r.get("page_count"):
                return int(r["page_count"])
    return None


def ads_page_warning(bibcode: str, nuevo: Path, source: str) -> str | None:
    """A WARNING when a `--source publisher` PDF does not have the pages ADS says the article has
    (#531). A page too MANY at the start shifts every locator; one at the end (a copyright page)
    does not — the count cannot tell which, so whoever installs looks. `eprint` is not crossed: its
    own pagination is expected. Not evaluable is said, never silent (D-43)."""
    if source != "publisher":
        return None
    esperado = ads_page_count(bibcode)
    n, why = cfg.pdf_page_count(nuevo) if esperado is not None else (None, "")
    if n is None:
        return (f"no se pudo cruzar la cantidad de páginas contra ADS "
                f"({why or 'ningún `ads.json` trae su `page_count`'}): revisá a mano que la página 1 "
                f"del PDF sea la primera del artículo")
    if n != esperado:
        return (f"el PDF tiene {n} página(s) y ADS dice {esperado}: si sobra una ADELANTE (carátula, "
                f"hoja de licencia) todos los «p. N» quedan corridos — quitala antes de instalar; "
                f"al final no corre nada")
    return None


def page_warning(saliente: Path, entrante: Path) -> str | None:
    """A WARNING —never a refusal— when the incoming PDF has fewer pages than the one it replaces (#437).

    The one replacement that had to be REVERTED in the measured session passed both refusals: the
    *Science Express* copy of `2014Sci...345..440R` has **7 pages and no Supplementary Materials**,
    the arXiv preprint has **33**, and the note cites **§S1.1** — no arXiv stamp, different sha, and
    the replacement would have left the note citing a section the new document does not contain,
    with 9 expired pairs on top. `pdfinfo` says it for free, and it is the only one of the three
    signals that cannot be reconstructed afterwards: the outgoing PDF is on disk only now.

    ⚠ A warning, on purpose: a shorter publisher's copy can be legitimate (no cover letter, no
    duplicated appendices). Who decides is whoever looks. `None` when both counts are available
    and the incoming is not shorter; a *non-evaluable* line when either count is unknown (D-43:
    «no se pudo contar» is not «no es más corto»)."""
    n_out, why_out = cfg.pdf_page_count(saliente)
    n_in, why_in = cfg.pdf_page_count(entrante)
    if n_out is None or n_in is None:
        return (f"no se pudieron comparar las páginas ({why_out or why_in}): revisá a mano que "
                f"el entrante no pierda material (apéndices, Supplementary)")
    if n_in < n_out:
        return (f"el PDF entrante tiene {n_out - n_in} página(s) MENOS que el que reemplaza "
                f"({n_in} contra {n_out}): si la ficha cita apéndices o Supplementary Materials, "
                f"puede quedar citando una sección que el documento nuevo no contiene")
    return None


def reverification_scope(bibcode: str) -> list:
    """`[(nota, n_filas)]` — the verified pairs that cite this source, per note (#436/D-20).

    The source hash of every one of those rows was taken over the PDF that is being replaced, so
    replacing it expires them: they were verified against a file that no longer exists. This is the
    number that decides when to pay the round (76 pairs over 6 notes for 11 papers, measured), and
    it comes out ready for `verify_fanout --fuentes`."""
    out = []
    for base, patron in ((cfg.STARS, "*.md"), (cfg.CONCEPTS, "*/*.md"),
                         (cfg.QUERIES, "*.md"), (cfg.PAPERS, "*.md")):
        for nota in cfg.note_paths(base, patron):
            filas = lb.verif_rows(nota) or []
            n = sum(1 for f in filas if f.bibcode == bibcode)
            if n:
                out.append((nota, n))
    return sorted(out, key=lambda x: (-x[1], x[0].name))


def stamp_depagination(bibcode: str, sha_viejo: str, sha_nuevo: str, motivo: str,
                       dry_run: bool = False) -> list:
    """Mark every extraction of this bibcode as carrying the OLD document's locators (#436/#311).

    The extraction is versioned and not regenerable, so it is neither rewritten nor deleted: it gets
    `_paginacion` —the same shape `sweep_external` leaves as `_cambios` on the ground-truth JSON
    (AUD-42)— and the lint reports it as backlog. Without this the vault holds `p. 5` of a document
    it no longer has, and no layer looks at a locator: `verify-citations` checks that the source
    says it, `contrast --validar` that the string was not altered, and both are right while the page
    number points nowhere."""
    tocadas = []
    stem = cfg.note_stem(bibcode)
    # ⛔ AUD-422 · la identidad es el `bibcode` de ADENTRO (#374), con la misma regla que
    # `repaginate.open_extractions`: el glob por prefijo `*/{stem}*.json` marcaba también la
    # extracción de OTRO paper cuyo stem extiende éste (`2011Naika` al reemplazar `2011Naik`).
    for f in sorted(cfg.EXTRACCION.glob("*/*.json")) if cfg.EXTRACCION.exists() else []:
        propio = f.stem.split("__")[0] == stem
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if propio:
                cfg.print_seguro(f"  ⚠ {f}: no se pudo leer como JSON — marcala a mano")
            continue
        if not isinstance(data, dict) or not (propio or cfg.extraction_identity(data) == bibcode):
            continue
        # @inv INV-160
        previa = data.get("_paginacion")
        if isinstance(previa, dict) and previa.get("pdf_sha_anterior"):
            # AUD-507 — un segundo reemplazo antes de re-paginar: los localizadores siguen siendo
            # del PRIMER documento, así que su sha, fecha y motivo se conservan; avanza `pdf_sha`
            # y el documento intermedio queda nombrado.
            previa.setdefault("intermedios", []).append(
                {"pdf_sha": previa.get("pdf_sha"), "reemplazo": _dt.date.today().isoformat(),
                 "motivo": motivo})
            previa["pdf_sha"] = sha_nuevo
        else:
            data["_paginacion"] = {
                "reemplazo": _dt.date.today().isoformat(), "pdf_sha_anterior": sha_viejo,
                "pdf_sha": sha_nuevo, "motivo": motivo,
                "aviso": "los localizadores de esta extracción son del documento ANTERIOR: el PDF "
                         "se reemplazó y la paginación cambió (#436)"}
        if not dry_run:
            cfg.write_text_atomic(f, json.dumps(data, ensure_ascii=False, indent=1) + "\n")
        tocadas.append(f)
    return tocadas


def sign_note(nota: Path, *, source: str, sha_anterior: str, sha: str, paginas: str,
              reason: str) -> None:
    """Append one entry to the note's `pdf_reemplazo` history and set the scalars it implies (#437).

    ONE writer for the two paths that leave the trace —the replacement itself and the backfill of
    a replacement done by hand before the command existed (#440)—: `pdf_sha`, `pdf_source`,
    `eprint_version: null` when the new copy is not an eprint, and the add-only list."""
    cfg.set_fm_scalar(nota, "pdf_sha", sha)
    cfg.set_fm_scalar(nota, "pdf_source", source)
    if source != "eprint":
        cfg.set_fm_scalar(nota, "eprint_version", "null", crear=False)
    previos = (cfg.split_fm(nota.read_text(encoding="utf-8")) or {}).get("pdf_reemplazo")
    cfg.stamp_fm_fields(nota, {"pdf_reemplazo": cfg.append_entry(previos, {     # #604
        "fecha": _dt.date.today().isoformat(), "source": source, "sha_anterior": sha_anterior,
        "sha": sha, "paginas": paginas, "motivo": reason})})


def backfill(bibcode: str, source: str, reason: str, sha_anterior: str = "auto",
             dry_run: bool = False) -> dict:
    """Stamp BOTH halves of a replacement that was done by hand before the command existed (#440).

    Measured on the instance that motivated #437: **15** notes replaced by hand on 2026-09-10 with
    `pdf_source: publisher` and nothing else — `pdf_reemplazo` on **0**, `_paginacion` on **0 of
    288** extractions, `extraccion_despaginada` = `(0)`. Both halves of #437 key off `_paginacion`
    in the EXTRACTION, and the migration guide told the operator to backfill the note: the half no
    check reads. The fix was correct and inert exactly where it was measured (D-43: a zero nobody
    measured, read as a verdict).

    Touches no PDF and re-extracts nothing: the document on disk IS the new one. What it stamps is
    what the command would have stamped: `_paginacion` on every extraction of the bibcode and the
    signed `pdf_reemplazo` on the note. `sha_anterior` is `"?"` unless the operator still has it —
    the guide already admits it: it is not invented. ⚠ With `?` the mark is still decidable for
    both readers: the lint keys off its presence and `quote_verdict` off the same; what is lost is
    only the «which document was it» that a real sha would let you check later."""
    stem = cfg.note_stem(bibcode)
    nota = cfg.PAPERS / f"{stem}.md"
    if not nota.exists():
        raise ReplaceError(f"⛔ no hay nota `{nota.name}`: el backfill firma la nota, y sin ella no "
                           f"hay dónde")
    copias = pdf_copies(bibcode)
    if not copias:
        raise ReplaceError(f"⛔ no hay ningún PDF de {bibcode} en `vault/raw/pdfs/**`: el backfill "
                           f"declara que el PDF en disco ES el reemplazo, y no hay ninguno")
    if source not in cfg.PDF_SOURCE_OK:
        raise ReplaceError(f"⛔ `--source {source}` no está en el vocabulario cerrado (#296): "
                           f"{' | '.join(cfg.PDF_SOURCE_OK)}")
    fm = cfg.split_fm(nota.read_text(encoding="utf-8")) or {}
    if cfg.as_list(fm.get("pdf_reemplazo")):
        raise ReplaceError(f"⛔ {nota.name} ya declara `pdf_reemplazo`: el backfill es para el "
                           f"reemplazo hecho ANTES del comando, y éste ya está firmado")
    sha = lb.sha10(copias[0].read_bytes())
    if sha_anterior == "auto":
        # #441 — un dato que el repo ya tiene no se le pide al operador: `raw/` es inmutable y
        # versionado, así que el reemplazo es un commit que modificó el archivo y el padre tiene el
        # pointer de git-lfs (su `oid` es el sha256 del contenido: `sha10` es su prefijo). Medido: 15
        # de 15 recuperados. Y si NO hay modificación en la historia, no hubo reemplazo: se rehúsa
        # en vez de firmar `?`.
        previos = {c.parent.name: cfg.previous_blob_sha10(c) for c in copias}
        fallas = {slug: why for slug, (sh, why) in previos.items() if sh is None}
        if fallas:
            raise ReplaceError("⛔ no se pudo recuperar el sha anterior de git — "
                               + "; ".join(f"{slug}: {why}" for slug, why in fallas.items())
                               + ". Si lo tenés, pasalo con `--sha-anterior <sha10>`; si de "
                                 "verdad se perdió, `--sha-anterior ?`")
        distintos = {sh for sh, _w in previos.values()}
        if len(distintos) > 1:
            raise ReplaceError("⛔ las copias por slug tenían shas DISTINTOS antes del reemplazo ("
                               + ", ".join(f"{slug}: {sh}" for slug, (sh, _w) in previos.items())
                               + "): D-18 vigila que hoy sean iguales, ayer podían no serlo — "
                                 "elegí cuál firmar con `--sha-anterior <sha10>`")
        sha_anterior = distintos.pop()
        if sha_anterior == sha:
            raise ReplaceError(f"⛔ la versión anterior en git tiene el MISMO sha que el PDF actual "
                               f"({sha}): la última modificación no cambió el contenido, no hay "
                               f"reemplazo que firmar")
    n_pag = cfg.pdf_page_count(copias[0])[0]
    paginas = f"? → {n_pag if n_pag is not None else '?'}"
    if not dry_run:
        sign_note(nota, source=source, sha_anterior=sha_anterior, sha=sha, paginas=paginas,
                  reason=reason)
    extracciones = stamp_depagination(bibcode, sha_anterior, sha, reason, dry_run=dry_run)
    return {"bibcode": bibcode, "sha": sha, "sha_anterior": sha_anterior, "paginas": paginas,
            "extracciones": [str(e) for e in extracciones], "slugs": [c.parent.name for c in copias]}


def install_first(bibcode: str, nuevo: Path, source: str, slug: str,
                  dry_run: bool = False) -> dict:
    """Install the FIRST copy of a paper's PDF under `slug`, declaring its provenance (#513).

    ⛔ The exit #512 offers for a published paper the chain could not get —«bring the publisher's
    PDF»— had no command: `replace` refuses without a previous copy and `fetch_pdf` cannot fetch
    what is behind the paywall, so the file was dropped by hand in `raw/pdfs/<slug>/` and the note
    stayed `pdf_source: null` (backlog #415) on exactly the case #512 produces.

    Same refusals as a replacement (`check_incoming`). What it does NOT do, on purpose: no
    `_paginacion` and no `pdf_reemplazo` — there was no previous document, so no locator points at
    one and nothing was replaced. The provenance lands where `stamp_fulltext` reads it
    (`record_pdf_source`) and, durably, on the note (`pdf_source` + `pdf_sha`, which #383 guards)."""
    errores = check_incoming(bibcode, nuevo, source)
    declarado = any(s == slug for s in cfg.load_themes()) or any(
        (m or {}).get("slug") == slug for m in cfg.load_stars().values())
    if not declarado:
        # un typo crearía `raw/pdfs/<typo>/`: una capa colgada de un slug que no existe
        errores.append(f"`--slug {slug}` no está declarado en stars.yaml ni en themes.yaml")
    if errores:
        raise ReplaceError("\n".join(f"⛔ {e}" for e in errores))
    stem = cfg.note_stem(bibcode)
    dest = cfg.PDFS / slug / f"{stem}.pdf"
    nota = cfg.PAPERS / f"{stem}.md"
    txt = cfg.FULLTEXT / slug / f"{stem}.txt"
    if (aviso := ads_page_warning(bibcode, nuevo, source)):
        cfg.print_seguro(f"  ⚠ {aviso} (#531)")
    cfg.print_seguro(f"  {'(dry-run) ' if dry_run else ''}→ {dest} (primera copia)")
    fallidos = []
    if not dry_run:
        cfg.copy_file_atomic(nuevo, dest)
        cfg.record_pdf_source(slug, stem, source)
        proc = subprocess.run([sys.executable, str(Path(__file__).with_name("extract_fulltext.py")),
                               slug, "--bibcode", stem, "--force"], check=False)
        if proc.returncode != 0:
            fallidos.append(txt)                  # AUD-423: el rc decide, no la existencia
        drop_from_residue(bibcode)
        if nota.exists():
            mn.stamp_pdf(nota, stem)
            cfg.set_fm_scalar(nota, "pdf_sha", lb.sha10(nuevo.read_bytes()))
            cfg.set_fm_scalar(nota, "pdf_source", source)
            if source != "eprint":
                cfg.set_fm_scalar(nota, "eprint_version", "null", crear=False)
    if not nota.exists():
        cfg.print_seguro(f"  ⚠ no hay nota `{nota.name}`: "
                         + ("el frontmatter no se podría estampar" if dry_run else
                            "el PDF se instaló y el frontmatter no se pudo estampar")
                         + f" — `{cfg.make_notes_cmd(slug)}` la crea y toma la procedencia "
                           f"de `build/{slug}/pdf_source.json`")
    return {"bibcode": bibcode, "slug": slug, "sha": lb.sha10(nuevo.read_bytes()),
            "txt": str(txt), "txts_fallidos": [str(t) for t in fallidos], "nota": nota.exists()}


def replace(bibcode: str, nuevo: Path, source: str, reason: str,
            dry_run: bool = False) -> dict:
    """Install `nuevo` as this paper's PDF under every slug, and leave the trace (#436).

    Order matters and it is the issue's: refuse first, then copy, then re-extract only that `.txt`
    per slug, then the note (`pdf_sha`, `pdf_source`, `eprint_version: null`, and the signed
    `pdf_reemplazo`), then mark the extraction, then print the scope.

    ⚠ The trace goes in the PAPER's note and not in a subject's registro, which is where the issue
    put it: a PDF is shared by every slug that ingested it, so the registro would hold N copies of
    one fact and the registro is keyed by subject. The note is versioned, travels, and is the
    artefact that the consumer of the claim reads.

    ⛔ #437 — and it is WRITTEN, not just promised: `pdf_reemplazo: [{fecha, source, sha_anterior,
    sha, paginas, motivo}]`, add-only. The v1.256.0 docstring named that field and the code never
    wrote it —one occurrence in the whole repo, the promise— so the `--reason` survived only in
    `_paginacion` of the extraction and in stdout, and the note of the paper (what travels, what
    the consumer of the claim reads) did not say the PDF had been replaced nor why. That motive is
    exactly what was needed when a replacement had to be reverted."""
    errores = check_incoming(bibcode, nuevo, source)
    if errores:
        raise ReplaceError("\n".join(f"⛔ {e}" for e in errores))
    copias = pdf_copies(bibcode)
    if not copias:
        raise ReplaceError(f"⛔ no hay ningún PDF de {bibcode} en `vault/raw/pdfs/**` — esto "
                           f"REEMPLAZA una copia existente; para instalar la PRIMERA, pasá "
                           f"`--slug <slug>` (#513)")
    sha_viejo, sha_nuevo = lb.sha10(copias[0].read_bytes()), lb.sha10(nuevo.read_bytes())
    alcance = reverification_scope(bibcode)         # ANTES de tocar: las filas se leen igual, pero
    slugs = [c.parent.name for c in copias]         # el orden documenta que el número es el de antes
    # #437 — la comparación de páginas va ANTES de copiar, y por el mismo motivo que el alcance: el
    # PDF saliente está en disco sólo ahora, y es la única señal que no se reconstruye después.
    aviso_paginas = page_warning(copias[0], nuevo)
    if (aviso := ads_page_warning(bibcode, nuevo, source)):
        cfg.print_seguro(f"  ⚠ {aviso} (#531)")
    paginas = (cfg.pdf_page_count(copias[0])[0], cfg.pdf_page_count(nuevo)[0])
    for c in copias:
        cfg.print_seguro(f"  {'(dry-run) ' if dry_run else ''}→ {c}")
        if not dry_run:
            # ⛔ ATÓMICA (INV-90): un corte en medio de un `shutil.copy2` al destino final deja un
            # PDF truncado que `if dest.exists()` da por bajado para siempre — el modo de falla
            # que H-07 cerró, y acá el destino es un artefacto de `raw/` que viaja en git-lfs.
            cfg.copy_file_atomic(nuevo, c)
    if not dry_run:
        drop_from_residue(bibcode)
    txts, copiados, fallidos = [], [], []
    stem = cfg.note_stem(bibcode)
    for slug in slugs:
        txt = cfg.FULLTEXT / slug / f"{stem}.txt"
        if not txt.exists():
            continue
        if not dry_run:
            # ⛔ acotado al bibcode (#436): `--force` sobre el slug entero vencería las anclas de
            # fuente de TODOS los papers del tema. Y sí hay que re-extraer: el `.txt` es el índice
            # de búsqueda del corpus y quedó describiendo otro documento.
            proc = subprocess.run([sys.executable,
                                   str(Path(__file__).with_name("extract_fulltext.py")),
                                   slug, "--bibcode", stem, "--force"], check=False)
            # ⛔ AUD-423 · el rc DECIDE: un `.txt` que la re-extracción no regeneró sigue
            # describiendo el PDF anterior, y contarlo como re-extraído es afirmar lo que no pasó
            if proc.returncode != 0:
                fallidos.append(txt)
                continue
        txts.append(txt)
    # ⛔ #448 — los slugs de un bibcode son la UNIÓN de sus copias de PDF y de `.txt`: D-18 trae el
    # `.txt` al slug del sujeto SIN el PDF, así que iterar sólo `copias` dejaba ese `.txt`
    # describiendo el preprint mientras el PDF describía el publicado — el bloqueante D-18/D-20,
    # producido por el comando que existe para cerrar ese backlog (medido: 3 de 31). Sin PDF ahí
    # no hay qué re-extraer: se copia el `.txt` recién regenerado (`pdftotext` es determinista
    # sobre el mismo archivo, así que la copia ES lo que la re-extracción habría dado).
    for slug in sorted(cfg.bibcode_slugs(stem)["txt"] - set(slugs)):
        destino = cfg.FULLTEXT / slug / f"{stem}.txt"
        if dry_run:
            copiados.append(destino)
            continue
        origen = next((t for t in txts if t.exists()), None)
        if origen is None and not fallidos:
            # ningún slug con PDF tenía `.txt`: se extrae en el primero (sin `--force`: no existe)
            # y ése es el origen de la copia
            candidato = cfg.FULLTEXT / slugs[0] / f"{stem}.txt"
            proc = subprocess.run([sys.executable,
                                   str(Path(__file__).with_name("extract_fulltext.py")),
                                   slugs[0], "--bibcode", stem], check=False)
            if proc.returncode != 0:
                fallidos.append(candidato)        # AUD-423: el rc decide, no la existencia
            elif candidato.exists():
                txts.append(candidato)
                origen = candidato
        if origen is not None:
            cfg.copy_file_atomic(origen, destino)
            copiados.append(destino)
        else:
            cfg.print_seguro(f"  ⚠ {destino}: no se pudo regenerar el `.txt` (la re-extracción no "
                             f"dejó ninguno en {', '.join(slugs)}) — queda describiendo el PDF "
                             f"ANTERIOR y el lint lo bloquea (D-18/D-20)")
    nota = cfg.PAPERS / f"{cfg.note_stem(bibcode)}.md"
    if nota.exists() and not dry_run:
        # #383 bloquea `pdf_source` de editor con `eprint_version` (el valor viejo describía el
        # documento que acabamos de sacar de disco); #437 — el rastro FIRMADO, add-only, en la
        # nota que viaja. Un solo escritor con el backfill de #440.
        sign_note(nota, source=source, sha_anterior=sha_viejo, sha=sha_nuevo,
                  paginas=f"{paginas[0] if paginas[0] is not None else '?'} → "
                          f"{paginas[1] if paginas[1] is not None else '?'}", reason=reason)
    elif not nota.exists():
        cfg.print_seguro(f"  ⚠ no hay nota `{nota.name}`: "
                         + ("el frontmatter no se podría estampar" if dry_run else
                            "el PDF se reemplazó y el frontmatter no se pudo estampar")
                         + " (¿`make_notes.py` todavía no la creó?)")
    # ⛔ #449 — el comando cambia los TRES testigos del documento en disco y no puede reescribir la
    # prosa que los cita: medido, 43 salvedades en 31 notas seguían diciendo «el PDF en disco es el
    # PREPRINT» después del reemplazo, y ninguna capa lo miraba (`verify-citations` deja afuera la
    # afirmación sin `[[bibcode]]`, #213). El alcance de re-verificación (#436) no cubre esto, así
    # que se dice acá, al firmar. ⚠ Se AVISA y no se reescribe: la línea conserva un hecho
    # verdadero («esta vista se leyó del preprint …») y cuál mitad se corrige lo decide quien lea.
    prosa = ([ln for clase, ln in cfg.doc_claims_on_disk(nota.read_text(encoding="utf-8"), bibcode)
              if clase == "preprint"] if nota.exists() else [])
    extracciones = stamp_depagination(bibcode, sha_viejo, sha_nuevo, reason, dry_run=dry_run)
    return {"bibcode": bibcode, "slugs": slugs, "sha_anterior": sha_viejo, "sha": sha_nuevo,
            "prosa_preprint": prosa,
            "txts": [str(t) for t in txts], "txts_copiados": [str(t) for t in copiados],
            "txts_fallidos": [str(t) for t in fallidos],
            "extracciones": [str(e) for e in extracciones],
            "alcance": [(str(n), k) for n, k in alcance], "pares": sum(k for _n, k in alcance),
            "aviso_paginas": aviso_paginas, "paginas": paginas}


def print_report(r: dict, source: str, reason: str, dry_run: bool = False) -> None:
    # @inv INV-169
    """What the operator has to do next, with the numbers that decide whether to do it now.

    #657 · AUD-669 — under `--dry-run` it says what WOULD be touched (scope included) and drops the
    steps that follow a write (re-derive, log, commit): no «reemplazado» over a run that wrote nothing."""
    cfg.print_seguro(
        f"\n{'(dry-run) ' if dry_run else ''}{r['bibcode']}: PDF "
        f"{'a reemplazar' if dry_run else 'reemplazado'} en {len(r['slugs'])} slug(s) "
        f"({', '.join(r['slugs'])}) · sha {r['sha_anterior']} → {r['sha']} · "
        f"`pdf_source: {source}`")
    if r.get("aviso_paginas"):
        cfg.print_seguro(f"  ⚠ PÁGINAS: {r['aviso_paginas']} (#437)")
    cfg.print_seguro(f"  · `.txt` {'a re-extraer' if dry_run else 're-extraídos'}: {len(r['txts'])} "
                     f"(acotado al bibcode, #436)"
                     + (f" · {'a copiar' if dry_run else 'copiados'} a {len(r['txts_copiados'])} "
                        f"slug(s) que tienen el `.txt` sin el PDF (D-18, #448): "
                        f"{', '.join(Path(t).parent.name for t in r['txts_copiados'])}"
                        if r.get("txts_copiados") else ""))
    if dry_run:
        cfg.print_seguro(f"  · extracciones a marcar `_paginacion`: {len(r['extracciones'])}")
        if r.get("prosa_preprint"):
            cfg.print_seguro(f"  ⚠ PROSA: {len(r['prosa_preprint'])} línea(s) de la nota dicen que el "
                             f"PDF en disco es el PREPRINT: tras el reemplazo dejan de ser ciertas (#449)")
    else:
        if r.get("txts_fallidos"):
            cfg.print_seguro(f"  ⚠ FALLÓ la re-extracción de {len(r['txts_fallidos'])} `.txt` "
                             f"({', '.join(Path(t).parent.name for t in r['txts_fallidos'])}): siguen "
                             f"describiendo el PDF ANTERIOR y el lint lo bloquea (D-18/D-20) — "
                             f"re-correlo: python scripts/extract_fulltext.py <slug> --bibcode "
                             f"{shlex.quote(cfg.note_stem(r['bibcode']))} --force")
        if r.get("prosa_preprint"):
            cfg.print_seguro(
                f"  ⚠ PROSA: {len(r['prosa_preprint'])} línea(s) de la nota siguen diciendo que el PDF "
                f"en disco es el PREPRINT, y ya no lo es (#449). No lleva `[[bibcode]]`, así que "
                f"`verify-citations` NO la mira — corregila a mano conservando el hecho verdadero "
                f"(«esta vista se leyó del preprint …»):")
            nota = f"vault/wiki/papers/{cfg.note_stem(r['bibcode'])}.md"
            cfg.print_seguro(f"      grep -n 'disco' {shlex.quote(nota)}")
        # #642 — the `⚙ verificada` lines were checked against the OUTGOING file (page count, arXiv
        # mark): they are re-derived from disk, and this is the moment they go stale.
        for slug in sorted({Path(e).parent.name for e in r["extracciones"]}):
            cfg.print_seguro(f"  · re-derivar las `⚙ verificada` de la nota (#642): python "
                             f"scripts/harvest_views.py {slug} --restamp-salvedades "
                             f"--paper {shlex.quote(r['bibcode'])}")
        cfg.print_seguro(f"  · extracciones marcadas `_paginacion`: {len(r['extracciones'])} — sus "
                         f"localizadores son del documento ANTERIOR (#311: no se reescriben)")
    cfg.print_seguro(f"\n  ⚠ ALCANCE DE LA RE-VERIFICACIÓN: {r['pares']} par(es) en "
                     f"{len(r['alcance'])} nota(s) se verificaron contra el PDF que "
                     f"{'se reemplazaría' if dry_run else 'se acaba de reemplazar'} (D-20). "
                     f"{'Tras el reemplazo, listo' if dry_run else 'Listo'} para pegar:")
    for nota, n in r["alcance"]:
        # #657 — a bibcode carries `&` (`2007A&A…`): unquoted, the shell cuts the command there
        cfg.print_seguro(f"      python scripts/verify_fanout.py {shlex.quote(nota)} "
                         f"--fuentes {shlex.quote(r['bibcode'])}    # {n} par(es)")
    if not r["alcance"]:
        cfg.print_seguro("      (ninguno: ninguna nota verificada cita esta fuente)")
    if dry_run:
        cfg.print_seguro("\n  (dry-run) no se escribió nada: re-corré sin `--dry-run` para aplicarlo.")
        return
    cfg.print_seguro(f"\n  → anotá el reemplazo en `vault/wiki/log.md` con su motivo "
                     f"(«{reason}») y commiteá `raw/` junto con las notas: el PDF viaja por "
                     f"git-lfs y la extracción marcada es versionada.")


def main(argv=()) -> int:
    """CLI. Refusals come back as exit 2 with their reason; nothing is written on a refusal."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("bibcode")
    ap.add_argument("pdf", nargs="?", default=None,
                    help="el archivo entrante (el que trajo el usuario); se omite con `--backfill`")
    ap.add_argument("--backfill", action="store_true",
                    help="#440 · el reemplazo se hizo A MANO antes de que existiera el comando: "
                         "estampa las DOS mitades (`_paginacion` en las extracciones y "
                         "`pdf_reemplazo` en la nota) sin tocar el PDF ni re-extraer")
    ap.add_argument("--sha-anterior", default=None, dest="sha_anterior",
                    help="sólo con `--backfill`: `auto` (default, #441) lo lee de git —el padre del "
                         "último commit que modificó el PDF, pointer de git-lfs o blob—; un "
                         "sha10 explícito si lo tenés; `?` sólo si de verdad se perdió")
    ap.add_argument("--source", required=True, metavar="|".join(cfg.PDF_SOURCE_OK),
                    help="procedencia del documento NUEVO (vocabulario cerrado, #296). ⛔ Se "
                         "rehúsa `publisher`/`ads` sobre un PDF que lleva la marca de arXiv.")
    ap.add_argument("--reason", required=True,
                    help="por qué se reemplaza — viaja a la marca `_paginacion` de la extracción "
                         "y al reporte (mismo criterio que el `--reason` del triage)")
    ap.add_argument("--slug", default=None,
                    help="#513 · si el paper NO tiene ninguna copia en disco, instala la PRIMERA "
                         "bajo este slug (el PDF del editor que trajo el usuario, salida de #512); "
                         "con copia previa rehúsa: es un reemplazo, sin `--slug` (#657)")
    ap.add_argument("--dry-run", action="store_true",
                    help="mostrar qué se tocaría (incluido el alcance de re-verificación) sin "
                         "escribir nada")
    args = ap.parse_args(list(argv))
    # @inv INV-169
    # #657 · AUD-649 — each mode reads its own arguments; one it does not read is refused, never
    # ignored: the requested slug and the declared sha used to go nowhere, with rc 0.
    ajenos = ([n for n, v in (("el PDF entrante", args.pdf), ("`--slug`", args.slug)) if v]
              if args.backfill else ["`--sha-anterior`"] if args.sha_anterior is not None else [])
    if ajenos:
        cfg.print_seguro(f"⛔ {' y '.join(ajenos)} no aplica"
                         + (" a `--backfill`" if args.backfill else
                            ": es de `--backfill` (el reemplazo lee el sha del PDF en disco)")
                         + ": rehúso en vez de ignorarlo (#657)")
        return 2
    if args.slug and (copias := pdf_copies(args.bibcode)):
        cfg.print_seguro(f"⛔ `--slug {args.slug}` instala la PRIMERA copia y {args.bibcode} ya tiene "
                         f"en {', '.join(c.parent.name for c in copias)}: esto es un reemplazo de "
                         f"todas, sin `--slug` — rehúso en vez de ignorarlo (#657)")
        return 2
    dry = "(dry-run) " if args.dry_run else ""
    nada = "\n  (dry-run) no se escribió nada: re-corré sin `--dry-run` para aplicarlo."
    try:
        if args.backfill:
            r = backfill(args.bibcode, args.source, args.reason,
                         sha_anterior=args.sha_anterior or "auto", dry_run=args.dry_run)
            cfg.print_seguro(
                f"{dry}{r['bibcode']}: backfill del reemplazo a mano — "
                + ("firmaría `pdf_reemplazo` en la nota" if args.dry_run else
                   "`pdf_reemplazo` firmado en la nota")
                + f" (sha_anterior {r['sha_anterior']}, sha {r['sha']}, páginas {r['paginas']}) y "
                  f"`_paginacion` en {len(r['extracciones'])} extracción(es)."
                + (nada if args.dry_run else
                   " El lint lo levanta en `extraccion_despaginada` y `quote_verdict` deja de juzgar "
                   "con la lectura vieja (#440)"))
            return 0
        if not args.pdf:
            cfg.print_seguro("⛔ falta el PDF entrante (o `--backfill` para el reemplazo hecho a mano)")
            return 2
        if args.slug:
            r = install_first(args.bibcode, Path(args.pdf), args.source, args.slug,
                              dry_run=args.dry_run)
            cfg.print_seguro(
                f"\n{r['bibcode']}: {dry}PRIMERA copia {'a instalar' if args.dry_run else 'instalada'} "
                f"en `{r['slug']}` · sha {r['sha']} · `pdf_source: {args.source}` (#513)"
                + (f"\n  ⚠ FALLÓ la extracción del `.txt`: re-correla con `python scripts/"
                   f"extract_fulltext.py {r['slug']} --bibcode {shlex.quote(cfg.note_stem(r['bibcode']))}`"
                   if r["txts_fallidos"] else "")
                + (nada if args.dry_run else
                   f"\n  → anotá en `vault/wiki/log.md` («{args.reason}») y commiteá `raw/` con la nota."))
            return 0
        r = replace(args.bibcode, Path(args.pdf), args.source, args.reason, dry_run=args.dry_run)
    except ReplaceError as e:
        cfg.print_seguro(str(e))
        return 2
    print_report(r, args.source, args.reason, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    cfg.stdout_tolerante()
    cfg.cli_exit(lambda: main(sys.argv[1:]))
