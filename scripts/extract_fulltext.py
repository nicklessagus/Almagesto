"""Convierte los PDFs de una estrella a texto plano: el ÍNDICE de búsqueda del corpus (#205), no material de lectura.

Uso:
    python scripts/extract_fulltext.py <slug> [--force] [--ocr]

vault/raw/pdfs/<slug>/<bibcode>.pdf  →  vault/raw/fulltext/<slug>/<bibcode>.txt

Al cerrar estampa en las notas de paper (cirugía de make_notes.stamp_fulltext, nunca sobre la
extracción LLM): `fulltext`, `fulltext_source` (pdftotext|ocr|web) y `pdf_source` (#57: de qué
DOCUMENTO salió el texto — eprint|ads|publisher|web — leyendo la marca que arXiv estampa en el
propio .txt). Por eso re-correrlo es el **backfill** de un corpus ya bajado —no re-baja ningún
PDF, sólo re-lee lo que ya está en disco—: de `pdf_source`, y también de la marca de **garble**
(#104), que hasta ahora sólo corría sobre texto recién extraído, así que un .txt escrito antes de
que ese chequeo existiera se quedaba `pdftotext` para siempre (el camino de skip lo re-leía sólo
para preguntarle si era ILEGIBLE, y un escaneo del editor es perfectamente legible).

El .txt se commitea (es liviano, greppable y permite `git grep` sobre todo el corpus, además
de re-preguntar al corpus cuando cambia el pipeline sin re-parsear el PDF). Requiere `pdftotext`
(poppler-utils). Idempotente: no re-extrae salvo --force.

Chequeo de legibilidad: un PDF escaneado sin capa de texto o con fuentes Type3/custom sin
ToUnicode produce un .txt vacío o mojibake — inservible para grep y para `verify-citations`
(que necesita las palabras reales). Cada .txt recién extraído se valida con `is_legible()`
(determinista: mínimo de chars no-espacio + densidad por página + fracción de imprimibles ASCII).
La densidad por página (#50) agarra el escaneo cuya única capa de texto es la **marca de agua** de
ADS —el bibcode repetido por página—: pasa el mínimo global y antes se contaba como extraído.

Rescate por OCR (opt-in por instalación): si el texto de `pdftotext` NO es legible y hay
`tesseract` (+ `pdftoppm`, de poppler) instalado, se cae SOLO a OCR (pdftoppm 300 dpi + tesseract
por página) y el .txt queda marcado con un header `source: ocr` — **índice con salvedad**: el OCR
puede errar símbolos/ligaduras/notación matemática, y como toda capa de texto sirve para ubicar,
no para citar (#544: se cita del PDF). `--ocr` fuerza la vía OCR aunque la capa de texto pase el umbral (con --force
re-extrae también los existentes). Un .txt viejo ilegible se re-extrae solo cuando aparece
tesseract (upgrade automático; un .txt ya-OCR ilegible no se reintenta). Si el rescate por OCR
RINDE ALGO (texto, aunque siga sin pasar `is_legible` — p. ej. mojibake u OCR de baja calidad), se
AVISA sin frenar la cadena (el lint lo surfacea); el rescate restante es un PDF con capa de texto
sana o marcar la fuente `pending` en `sources:`.

Distinto es el caso de **cero contenido rescatable** (ni pdftotext ni, si corresponde, OCR
devuelven nada usable — típicamente un PDF corrupto/ilegible como archivo, no sólo "sin capa de
texto"): ESE sí hace que `main()` devuelva 1 y frene la cadena (issue H-04). Es deliberado, no un
resabio: sin ningún .txt que dejar como evidencia no hay nada que el lint pueda surfacear después
—al contrario que el caso ilegible-pero-con-contenido de arriba—, así que la única forma de que un
humano se entere es que la cadena pare y lo diga. El mensaje en pantalla explica qué hacer: un
re-run sin cambiar nada no arregla esto (no es transitorio); hace falta reemplazar el PDF,
instalar/arreglar OCR, o marcar la fuente `pending` en `sources:`.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import lib_config as cfg
import make_notes

FULLTEXT = cfg.FULLTEXT

OCR_DPI = 300                                   # rasterizado pdftoppm (probado: rescate ~99% ASCII)
OCR_MARK = cfg.FULLTEXT_OCR_MARK                # primera línea de un .txt OCR (verify/make_notes la leen)

# Umbrales de legibilidad (issue #7): deterministas y laxos a propósito — un paper sano da
# ~99% ASCII imprimible (los acentos/símbolos raros no llegan a 15%); el mojibake cae a ~0%.
LEGIBLE_MIN_RATIO = 0.85   # fracción mínima de chars imprimibles ASCII entre los no-espacio
LEGIBLE_MIN_CHARS = 200    # mínimo de chars no-espacio (un escaneo sin capa de texto da ~0)
LEGIBLE_MIN_CHARS_PAGE = 200   # mínimo de chars no-espacio POR PÁGINA (issue #50): un escaneo cuya
                               # única capa de texto es la MARCA DE AGUA de ADS (el bibcode repetido
                               # por página) pasaba el mínimo global y se contaba como extraído
                               # (medido: Baranne+1996, 378 bytes en ~20 páginas ≈ 19 chars/página;
                               # un paper sano da miles). Conservador: 10× arriba de la marca de agua
                               # y 10× abajo de una página de texto real.


def is_legible(text: str) -> tuple[bool, str]:
    """(ok, motivo) — ¿el texto extraído sirve para grep/verify? Determinista. Falla por
    (a) casi sin contenido (escaneo sin capa de texto: pdftotext devuelve sólo espacios/form
    feeds), (b) contenido sólo de marca de agua (densidad por página bajísima) o (c) mojibake
    (fuentes sin ToUnicode: mayoría de chars fuera de ASCII imprimible)."""
    # @inv INV-28
    content = [c for c in text if not c.isspace()]
    if len(content) < LEGIBLE_MIN_CHARS:
        return False, f"casi sin texto ({len(content)} chars no-espacio) — ¿escaneo sin capa de texto?"
    pages = text.count("\f") or 1          # pdftotext deja un form feed por página (OCR las une igual)
    if pages >= 2 and len(content) / pages < LEGIBLE_MIN_CHARS_PAGE:
        return False, (f"~{int(len(content) / pages)} chars no-espacio por página ({pages} páginas) — "
                       "¿escaneo sin capa de texto, con sólo la marca de agua del bibcode?")
    ratio = sum(1 for c in content if " " <= c <= "~") / len(content)
    if ratio < LEGIBLE_MIN_RATIO:
        return False, f"mojibake: {ratio:.0%} de chars legibles (<{LEGIBLE_MIN_RATIO:.0%}) — ¿fuentes sin ToUnicode?"
    return True, ""


# Umbral de GARBLE (#104): la capa de texto existe y es ASCII limpio, pero es OCR del EDITOR
# (un escaneo con su propia capa de texto). `is_legible` no lo ve: mide *extraible*, no *correcto*.
# Importa porque `verify-citations` promete "las palabras reales del paper", y una cita de
# `Coni~nunicatedby` no lo es. Medido sobre 787 .txt de dos bovedas reales: 749 dan exactamente 0,
# p99 = 0.19, y los dos unicos escaneos conocidos dan 5.55 (Bell&Sejnowski 1995) y 2.13
# (Comon 1994); el no-escaneo mas alto da 0.61. El umbral es la media geometrica de ese hueco.
GARBLE_MAX_PER_KWORD = 1.2
# Tilde DENTRO de un token palabra-como y largo. El corte en 8 chars sin digitos es lo que separa
# `Coni~nunicatedby` (dano) de `e~ql` / `e~a2(t~t0)` (matematica mal extraida, falso positivo real
# medido en 1999ApJ...510..986K).
_GARBLE_TOK = re.compile(r"[A-Za-z~]{8,}")
# Runs de letras aisladas: `m a x i m u m`, `n p u t`. SOLO minusculas y con >=3 letras distintas:
# en mayusculas son titulos con tracking tipografico (`D U C T I O N`, estilo MNRAS) y con una sola
# letra son relleno de tabla (`o o o o o`, `T T T T T`) — los tres, falsos positivos medidos.
_GARBLE_RUN = re.compile(r"\b(?:[a-z] ){3,}[a-z]\b")


def garble_score(text: str) -> tuple[float, int, int]:
    """(hits por 1000 palabras, n_tokens_con_tilde, n_runs) — densidad de dano tipico de OCR.
    Determinista. Ver GARBLE_MAX_PER_KWORD para la calibracion."""
    palabras = max(len(text.split()), 1)
    tok = [m for m in _GARBLE_TOK.findall(text) if "~" in m]
    run = [m for m in _GARBLE_RUN.findall(text) if len(set(m.replace(" ", ""))) >= 3]
    return (len(tok) + len(run)) * 1000.0 / palabras, len(tok), len(run)


def is_garbled(text: str) -> tuple[bool, str]:
    """(si, motivo) — la capa de texto del PDF es OCR del editor, no texto nativo.
    Complementa `is_legible`: aquel decide si el .txt SIRVE; este, si sus palabras son las del
    paper. No frena nada — hace que la salvedad OCR viaje."""
    # @inv INV-28
    score, tok, run = garble_score(text)
    if score < GARBLE_MAX_PER_KWORD:
        return False, ""
    return True, (f"{score:.1f} marcas de OCR por 1000 palabras "
                  f"(>={GARBLE_MAX_PER_KWORD}; {tok} palabras con tilde interna, "
                  f"{run} runs de letras sueltas) — la capa de texto parece OCR del editor")


#: #544/#659 — the caveat both OCR headers write. The `.txt` is an INDEX, never a citation source:
#: it said «citable CON SALVEDAD … la cita textual vale para prosa» until #659. Only `OCR_MARK` is
#: read back (a prefix, by `make_notes`), so the `.txt` written with the old wording stay OCR.
_OCR_ROTULO = "indice con salvedad (se cita del PDF)"
_OCR_SALVEDAD = ("# salvedad  : el OCR puede errar simbolos/ligaduras/notacion matematica; como\n"
                 "#             toda capa de texto sirve para ubicar, no para citar: se cita\n"
                 "#             del PDF (#544, ver verify-citations).\n")


def scanned_header(why: str) -> str:
    """Header del .txt cuya CAPA DE TEXTO ya era OCR (escaneo del editor). Arranca con la misma
    marca que `ocr_header` a proposito: `make_notes` la lee para estampar `fulltext_source: ocr`,
    y la salvedad de citabilidad es exactamente la misma. Lo que cambia es de donde salio el OCR
    — el editor, no tesseract — asi que no se re-OCRea: el texto del PDF ya es el mejor que hay
    (para forzar el rescate con tesseract esta `--ocr`)."""
    return (
        f"{OCR_MARK}: {_OCR_ROTULO}\n"
        "# source    : ocr (capa de texto del PDF; OCR del editor, no tesseract)\n"
        f"# motivo    : {why}\n"
        f"{_OCR_SALVEDAD}"
        "# ---- contenido (capa de texto del PDF) ----\n\n"
    )


def backfill_scanned_mark(prev: str) -> str | None:
    """Motivo si hay que estampar `source: ocr` sobre un `.txt` ya escrito, `None` si no.

    El chequeo de garble sólo corría al extraer, así que un `.txt` escrito antes se quedaba
    `pdftotext` para siempre — el camino de skip lo re-leía sólo para preguntarle si era ILEGIBLE, y
    un escaneo del editor es perfectamente legible. Medido sobre una bóveda real: 3 de los 42 `.txt`
    de un tema, y uno de ellos un paper cuya ecuación la nota había transcrito con un subíndice
    equivocado por el OCR.

    No re-extrae: para un escaneo del editor la capa de texto del PDF ya es el mejor texto que hay
    (ver `scanned_header`), así que es un estampado de header — e idempotente, porque un `.txt` que
    ya lleva la marca no se vuelve a puntuar.
    """
    # @inv INV-28
    if prev.startswith(OCR_MARK) or not is_legible(prev)[0]:
        return None
    garbled, why = is_garbled(prev)
    return why if garbled else None


def ocr_available() -> bool:
    # @inv INV-70
    return shutil.which("tesseract") is not None and shutil.which("pdftoppm") is not None


def tesseract_version() -> str:
    """Primera línea de `tesseract --version` (provenance del header OCR)."""
    try:
        r = subprocess.run(["tesseract", "--version"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=30)
        return (r.stdout or r.stderr).splitlines()[0].strip()
    except Exception:
        return "tesseract (versión desconocida)"


def ocr_header(why: str) -> str:
    """Header del .txt OCR: marca la provenance (`source: ocr`) y la salvedad de citabilidad,
    para que verify-citations (y cualquier lector) sepa que el texto puede errar en símbolos."""
    return (
        f"{OCR_MARK}: {_OCR_ROTULO}\n"
        f"# source    : ocr ({tesseract_version()}; pdftoppm {OCR_DPI} dpi)\n"
        f"# motivo    : {why}\n"
        f"{_OCR_SALVEDAD}"
        "# ---- contenido OCR ----\n\n"
    )


def ocr_pdf(pdf: Path) -> str | None:
    """PDF → texto por OCR: `pdftoppm -r 300 -png` por página + `tesseract` a stdout, con un form
    feed DESPUÉS de cada página (la misma forma que emite `pdftotext`, de la que depende el conteo
    de páginas de `is_legible`). Determinista para una misma versión de tesseract. None si falla."""
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run(["pdftoppm", "-r", str(OCR_DPI), "-png", str(pdf), str(Path(td) / "p")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            print(f"    ! pdftoppm falló: {r.stderr.strip()[:120]}")
            return None
        pages = sorted(Path(td).glob("p*.png"))
        if not pages:
            print("    ! pdftoppm no produjo páginas")
            return None
        out = []
        for pg in pages:
            r = subprocess.run(["tesseract", str(pg), "stdout", "--dpi", str(OCR_DPI)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode:
                print(f"    ! tesseract falló en {pg.name}: {r.stderr.strip()[:120]}")
                return None
            out.append(r.stdout)
        # AUD-165 / INV-28 — un form feed DESPUÉS de cada página, como emite `pdftotext`. El `join`
        # dejaba N−1, así que un OCR de 2 páginas contaba **una** y la puerta anti-marca-de-agua
        # (`pages >= 2`) se desactivaba justo en la población que el OCR existe para rescatar: un
        # escaneo cuya única capa es la marca del bibcode repetida por página volvía «legible».
        return "".join(pg_txt + "\f" for pg_txt in out)



def select_pdfs(srcdir: Path, bibcodes) -> tuple[list, list]:
    """`(pdfs to extract, requested bibcodes that are NOT there)` — the `--bibcode` scope (#436).

    ⛔ It REFUSES instead of degrading to «nothing to do»: a bibcode that is not under this slug is
    an error of whoever asked for it (a typo, or the wrong slug), and running silently over zero
    files reads as success. Same criterion as `lint --cierre <slug>` with a slug that does not
    exist.

    Without `--bibcode` the universe is the whole slug, which is the historical behaviour."""
    todos = sorted(srcdir.glob("*.pdf"))
    if not bibcodes:
        return todos, []
    pedidos = {str(b).strip() for b in bibcodes}
    pdfs = [f for f in todos if f.stem in pedidos]
    return pdfs, sorted(pedidos - {f.stem for f in pdfs})


def stamp_targets(outdir: Path, bibcodes) -> list:
    """The `.txt` files whose notes this run re-stamps: the whole slug, or only the `--bibcode`
    ones (#446).

    ⛔ The stamping is what closes the machine contract for stubs born before their `.txt`, so the
    whole-slug pass stays the default. But a run scoped to one bibcode (#436) is the replacement
    path, and re-stamping the neighbours from there re-applied `build/` over every note of the
    subject — including the ones a signature had just corrected."""
    todos = sorted(outdir.glob("*.txt"))
    if not bibcodes:
        return todos
    pedidos = {str(b).strip() for b in bibcodes}
    return [t for t in todos if t.stem in pedidos]


def main() -> int:
    cfg.stdout_tolerante()  # Tolera encoding no-UTF8 en argparse --help
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("slug")
    ap.add_argument("--force", action="store_true",
                    help="RE-EXTRAE el `.txt` aunque ya exista. ⚠ Es uno de los tres únicos "
                         "casos en que el `.txt` se reescribe, y reescribirlo VENCE las anclas "
                         "de fuente de `verify-citations` (D-20): los pares verificados contra "
                         "ese archivo quedan marcados. Usar sólo cuando el texto en disco está "
                         "mal, no para 'refrescar'.")
    ap.add_argument("--ocr", action="store_true",
                    help="extraer por OCR (tesseract) en vez de pdftotext; sin este flag el OCR "
                         "corre solo como fallback cuando la capa de texto no es legible")
    ap.add_argument("--bibcode", action="append", default=None, metavar="BIB",
                    help="acotar a ESTE bibcode del slug (repetible, #436). ⛔ Es lo que hace "
                         "usable el `--force`: sin esto re-extraer UN archivo obliga a re-extraer "
                         "el slug entero, y eso vence las anclas de fuente (D-20) de TODOS los "
                         "papers del tema — daño colateral sobre pares que nadie tocó.")
    args = ap.parse_args()

    if args.ocr and not ocr_available():
        sys.exit(
            "--ocr pide `tesseract` (+ `pdftoppm`, de poppler), y falta alguno:\n"
            "  Debian/Ubuntu: sudo apt install tesseract-ocr   ·  macOS: brew install tesseract\n"
            "  Fedora: sudo dnf install tesseract               ·  Windows: conda install -c conda-forge tesseract"
        )

    if shutil.which("pdftotext") is None:
        sys.exit(
            "Falta `pdftotext` (paquete poppler), necesario para extraer texto de los PDFs:\n"
            "  Debian/Ubuntu: sudo apt install poppler-utils   ·  macOS: brew install poppler\n"
            "  Fedora: sudo dnf install poppler-utils           ·  Windows: conda install -c conda-forge poppler"
        )

    srcdir = cfg.PDFS / args.slug
    if not srcdir.exists():
        print(f"No hay PDFs en {srcdir}")
        return 1
    outdir = FULLTEXT / args.slug
    outdir.mkdir(parents=True, exist_ok=True)

    pdfs, faltan = select_pdfs(srcdir, args.bibcode)
    if faltan:
        cfg.print_seguro(f"⛔ no hay PDF de {', '.join(faltan)} bajo `{args.slug}` "
                         f"({srcdir}) — ¿el bibcode o el slug?")
        return 2
    done = ocred = skipped = failed = illegible = backfilled = 0
    for pdf in pdfs:
        out = outdir / (pdf.stem + ".txt")
        if out.exists() and not args.force:
            # Upgrade automático: un .txt viejo ILEGIBLE se re-extrae por OCR apenas hay tesseract
            # (instalarlo + re-correr alcanza). Un .txt ya-OCR que sigue ilegible no se reintenta.
            prev = out.read_text(encoding="utf-8", errors="replace")
            if not (ocr_available() and not prev.startswith(OCR_MARK) and not is_legible(prev)[0]):
                gwhy = backfill_scanned_mark(prev)
                if gwhy is not None:
                    cfg.write_text_atomic(out, scanned_header(gwhy) + prev)
                    print(f"  {pdf.name}: {gwhy} → marcado `source: ocr` (backfill)")
                    backfilled += 1
                    continue
                skipped += 1
                continue
            print(f"  {pdf.name}: .txt existente ilegible → reintento con OCR")
        # D-18: el mismo bibcode ya extraído bajo otro slug es el MISMO texto — copiarlo evita
        # re-correr pdftotext/OCR (el paso más caro después de la red). Se reusa sólo si la copia
        # es LEGIBLE: una copia mojibake no ahorra nada, sólo propaga el problema a otro slug.
        # `not args.ocr`: el atajo D-18 copia el `.txt` que otro slug ya extrajo, y ese `.txt` es de
        # **pdftotext**. Con `--ocr` (que existe justamente para forzar la vía OCR aunque la capa de
        # texto pase el umbral) el atajo lo dejaba sin correr, sin header `source: ocr` y con
        # `fulltext_source: pdftotext`: la escotilla no hacía nada y no lo decía.
        if not args.force and not args.ocr and not out.exists():
            otro = cfg.artefacto_en_otro_slug(cfg.FULLTEXT, args.slug, pdf.stem, ".txt")
            if otro is not None:
                prev = otro.read_text(encoding="utf-8", errors="replace")
                if is_legible(prev)[0]:
                    cfg.write_text_atomic(out, prev)
                    print(f"  ↺ {pdf.stem}: ya extraído bajo `{otro.parent.name}` — copiado (D-18)")
                    done += 1
                    continue
        text, why = None, "forzado con --ocr"
        # #728 — `--force` replaces a good `.txt` only with something usable: on a machine without
        # tesseract, re-extracting a scan already rescued by OCR emptied it, or deleted it.
        conserva = out.exists() and is_legible(out.read_text(encoding="utf-8", errors="replace"))[0]
        if not args.ocr:
            # -layout preserva columnas/tablas razonablemente; quitarlo si molesta
            r = subprocess.run(["pdftotext", "-layout", str(pdf), "-"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode == 0 and r.stdout:
                text = r.stdout
                ok, why = is_legible(text)
                if ok and not text.startswith(OCR_MARK):
                    garbled, gwhy = is_garbled(text)
                    if garbled:
                        print(f"  {pdf.name}: {gwhy} → marcado `source: ocr`")
                        text = scanned_header(gwhy) + text
                if not ok and ocr_available():
                    print(f"  {pdf.name}: capa de texto ilegible ({why}) → fallback OCR")
                    text = None                      # cae al OCR de abajo
            else:
                print(f"  ! fallo pdftotext {pdf.name}: {r.stderr.strip()[:120]}")
                why = "pdftotext falló o no devolvió texto"
        via_ocr = text is None
        if via_ocr:
            if not ocr_available():
                failed += 1
                if not conserva:
                    out.unlink(missing_ok=True)  # no dejar un .txt vacío/a medias que la idempotencia congele
                # H-04: antes este caso quedaba MUDO (sólo el "! fallo pdftotext" de arriba, si
                # aplicaba) y `main()` devuelve 1 más abajo — frena la cadena de ingest a propósito
                # (ver docstring del módulo), pero sin este aviso el operador no tenía ninguna
                # pista de QUÉ hacer, y "corregí y re-corré" (mensaje del orquestador) es ambiguo:
                # un re-run sin cambiar nada repite el mismo fallo para siempre.
                cfg.print_seguro(
                    f"  ⛔ {pdf.name}: SIN contenido rescatable (pdftotext no devolvió texto usable "
                    "y no hay tesseract instalado) — un re-run SIN cambiar nada no arregla esto: "
                    "instalá tesseract-ocr, reemplazá el PDF, o marcá la fuente `pending` en sources:.")
                continue
            ocr_text = ocr_pdf(pdf)
            if ocr_text is None:
                failed += 1
                if not conserva:
                    out.unlink(missing_ok=True)
                cfg.print_seguro(
                    f"  ⛔ {pdf.name}: SIN contenido rescatable (pdftotext falló y el propio OCR "
                    "también falló técnicamente — ver el error de pdftoppm/tesseract arriba) — un "
                    "re-run SIN cambiar nada no arregla esto: reemplazá el PDF o marcá la fuente "
                    "`pending` en sources:.")
                continue
            ok, _why2 = is_legible(ocr_text)
            text = ocr_header(why) + ocr_text        # header source: ocr → índice con salvedad (#544)
            why = _why2
        if conserva and not ok:
            failed += 1
            cfg.print_seguro(f"  ⛔ {pdf.name}: la re-extracción salió ILEGIBLE ({why}) y el `.txt` que había "
                             f"es legible → se CONSERVA el anterior (#728). Si el PDF cambió, describe "
                             f"al viejo: instalá tesseract-ocr y re-corré.")
            continue
        cfg.write_text_atomic(out, text)
        if ok:
            done += 1
            ocred += 1 if via_ocr else 0
        else:
            # No frena la cadena (degradar limpio, issue #7): el .txt queda como evidencia y el
            # lint lo surfacea. Rescate: OCR (si falta tesseract), PDF sano, o `pending` en sources.
            illegible += 1
            print(f"  ⚠ {pdf.name}: fulltext ILEGIBLE — {why}"
                  + (" (ni con OCR)" if via_ocr else ""))
            print("     no sirve para grep/verify-citations; "
                  + ("reemplazá el PDF o marcá la fuente `pending` en sources:"
                     if via_ocr else
                     "instalá `tesseract-ocr` para rescatarlo por OCR (ver docs/operacion.md), "
                     "reemplazá el PDF, o marcá la fuente `pending` en sources:")
                  + " (el lint lo lista como precondición)")

    print(f"{args.slug}: {done} extraídos" + (f" ({ocred} por OCR)" if ocred else "")
          + f", {skipped} ya estaban, {failed} fallaron"
          + (f", {backfilled} marcados `source: ocr` (backfill)" if backfilled else "")
          + (f", {illegible} ilegibles (⚠ ver arriba)" if illegible else "")
          + f" → {outdir}")

    # Contrato máquina: estampar `fulltext:`/`fulltext_source:`/`pdf_source:` en las notas de paper
    # para TODOS los .txt del slug (recién extraídos, viejos y snapshots web) — el stub nace antes
    # que el .txt (make_notes corre primero en la cadena), así que este paso cierra el contrato; de
    # paso un re-run idempotente migra notas pre-contrato sin los campos (es el backfill de
    # `pdf_source` en un corpus ya bajado, #57: la marca de arXiv ya está en el .txt, no hay que
    # re-bajar ningún PDF). Cirugía de make_notes: nunca toca la extracción LLM.
    # ⛔ #446 — con `--bibcode` se estampan SÓLO las notas cuyo `.txt` se tocó: re-estampar el slug
    # entero desde una corrida acotada volvía a pasar `build/` por encima de todo el tema (medido:
    # 9 notas firmadas `publisher` de vuelta a `eprint` en una sesión de cuatro reemplazos).
    txts = stamp_targets(outdir, args.bibcode)
    stamped = sum(make_notes.stamp_fulltext(cfg.PAPERS / f"{t.stem}.md", t.stem, args.slug)
                  for t in txts)
    if stamped:
        print(f"  notas: {stamped} con fulltext:/fulltext_source:/pdf_source: estampados "
              "(contrato máquina)")
    if not failed:
        cfg.save_paso(args.slug, "extract_fulltext", flags=cfg.flags_usados(args, ap))
    return 1 if failed else 0


if __name__ == "__main__":
    cfg.cli_exit(main)
