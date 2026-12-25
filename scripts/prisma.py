#!/usr/bin/env python3
"""Selection flow of ONE subject, PRISMA style (#706): identified → screened → read → synthesised.

READ-ONLY: it prints a markdown table and writes nothing. Every number is recomputed from what the
vault already keeps (the registro, `extra_core`/`sources:` and the paper notes), so there is no
stored copy to go stale; whoever publishes it copies it with its date.

⛔ It crosses BIBCODES, never the stored counters. `n_dropped` counts candidates of the citation
chaining and of the sweep, which never entered `busquedas[].bibcodes`: subtracting one counter from
another gives more exclusions than papers. Here each paper falls in exactly ONE box (`flow`), so
the boxes add up to the identified total by construction.

    python scripts/prisma.py <slug>            # star or theme
"""
from __future__ import annotations

import argparse
import datetime as _dt
import sys
from collections import Counter

import lib_config as cfg
import make_notes as mn

_DESCARTADO, ACEPTADO, _ANULADA = cfg.DECISIONES

LENTE = "excluido por la lente"
CRIBADO = "excluido a mano, sin lectura registrada"
LEIDO_FUERA = "excluido después de leerlo para este sujeto"
LEIDO_OTRO = "excluido, leído pero no para este sujeto"
INCLUIDO = "en la síntesis"
SIN_JUZGAR = "sin juzgar"
SIN_NOTA = "aceptado o declarado, sin nota"
SIN_PDF = "sin PDF"
SIN_LEER = "con PDF, sin leer"
SIN_SINTESIS = "leído para este sujeto, sin sintetizar"
SIN_SINTESIS_OTRO = "leído pero no para este sujeto, sin sintetizar"
#: The order in which the boxes are printed; `PENDIENTES` are pending work, not exclusions.
ETAPAS = (LENTE, CRIBADO, LEIDO_OTRO, LEIDO_FUERA, INCLUIDO)
PENDIENTES = (SIN_JUZGAR, SIN_NOTA, SIN_PDF, SIN_LEER, SIN_SINTESIS_OTRO, SIN_SINTESIS)
CAJAS = ETAPAS + PENDIENTES


def _motive(loader, fm: dict, stem: str, sujetos: set) -> str:
    """The verbatim motive a pair hatch (`no_vista`, `no_sintetizado`) declares for this subject.
    `papers_universe` already parsed the field to give the state, so it cannot be malformed here."""
    return next(v["motivo"] for v in loader(fm, entry=stem) if v["sujeto"] in sujetos)


def _excluded(fm: dict, sujetos: set) -> str:
    """Which exclusion box: read for THIS subject, read but not for it, or no reading on record.
    A paper read for a star and set aside by a theme was never read for the theme: one shared box
    published 173 readings for a theme that had 5."""
    if cfg.note_read_for(fm, sujetos):
        return LEIDO_FUERA
    return LEIDO_OTRO if cfg.note_has_reading(fm) else CRIBADO


def _note_box(row: dict, fm: dict, sujetos: set, dropeados: dict) -> tuple:
    """`(box, motive)` of a paper WITH a note of this subject, from its `papers_universe` state."""
    stem, estado = row["stem"], row["estado"]
    if estado == mn.ESTADO_DROPEADO:
        return _excluded(fm, sujetos), dropeados[stem]
    if estado in mn.ESTADOS_SINTETIZADOS:
        return INCLUIDO, ""
    if estado == mn.ESTADO_SIN_VISTA:
        return _excluded(fm, sujetos), _motive(cfg.load_no_vista, fm, stem, sujetos)
    if estado == mn.ESTADO_NO_SINTETIZADO:
        return _excluded(fm, sujetos), _motive(cfg.load_no_sintetizado, fm, stem, sujetos)
    if estado == mn.ESTADO_SIN_EXTRAER:
        return (SIN_LEER, "") if fm.get("pdf") else (SIN_PDF, str(fm.get("pending_source") or ""))
    return (SIN_SINTESIS if cfg.note_read_for(fm, sujetos) else SIN_SINTESIS_OTRO), ""


def flow(slug: str, kind: str) -> dict:
    """Every paper of the subject in one box: `{cajas: {stem: (box, motive)}, busqueda, duplicados,
    sin_vista, abstract}`. `busqueda` = the stems some recorded search brought; `duplicados` = the
    bibcodes that turned out to be another version of a paper already counted (`versions[]`, D-19)."""
    name, meta = cfg.star_by_slug(slug) if kind == "star" else cfg.theme_by_slug(slug)
    meta = cfg.as_map(meta)
    sujetos = {slug, str(name if kind == "star" else meta.get("concept") or slug)}
    reg = cfg.load_registro(slug)
    fms = mn.papers_fm_index()
    alias = {cfg.note_stem(v): stem for stem, fm in fms.items() for v in cfg.version_bibcodes(fm)}

    vistos: set = set()

    def canon(keys) -> set:
        stems = {cfg.note_stem(str(k)) for k in keys}
        vistos.update(stems)
        return {alias.get(s, s) for s in stems}

    def bibcodes(clave: str) -> set:
        return canon(b for e in cfg.as_list(reg.get(clave))
                     for b in cfg.as_list(cfg.as_map(e).get("bibcodes")))

    busqueda, barrido = bibcodes("busquedas"), bibcodes("barridos")
    declarados = canon([e["bibcode"] for e in cfg.load_extra_core(meta, entry=slug)]
                       + [s["key"] for s in map(cfg.as_map, cfg.as_list(meta.get("sources")))
                          if s.get("key")])
    decisiones = {next(iter(canon([k]))): d for k, d in cfg.load_decisiones(slug).items()}
    dropeados = {next(iter(canon([k]))): m for k, m in cfg.dropped_from_subject(slug).items()}
    filas = {r["stem"]: r for r in mn.papers_universe(slug, kind, fms)}

    cajas: dict = {}
    for stem in busqueda | barrido | declarados | set(decisiones) | canon(filas):
        d = cfg.as_map(decisiones.get(stem))
        if stem in filas:
            cajas[stem] = _note_box(filas[stem], fms[stem], sujetos, dropeados)
        elif d.get("decision") == cfg.DESCARTADO:
            # the note may survive under another subject with the reading that refuted this one (#212)
            cajas[stem] = _excluded(cfg.as_map(fms.get(stem)), sujetos), str(d.get("motivo") or "")
        elif stem in declarados or d.get("decision") == ACEPTADO:
            cajas[stem] = SIN_NOTA, ""
        elif stem in busqueda:
            cajas[stem] = LENTE, ""
        else:                                   # swept, or a discard that was reverted (D-52)
            cajas[stem] = SIN_JUZGAR, ""
    incluidos = [s for s, (c, _m) in cajas.items() if c == INCLUIDO]
    return {"cajas": cajas, "busqueda": busqueda, "duplicados": len(vistos) - len(cajas),
            "sin_vista": sum(filas[s]["estado"] == mn.ESTADO_SINTETIZADO_SIN_VISTA
                             for s in incluidos),
            # per subject, not per view: a later reading of the PDF settles it (#519)
            "abstract": sum({v.get("fuente") for v in map(cfg.as_map, cfg.as_list(fms[s].get("vistas")))
                             if v.get("sujeto") in sujetos and v.get("fecha")} == {"abstract"}
                            for s in incluidos)}


def caveats(slug: str, f: dict) -> list:
    """What this flow cannot measure, declared (D-43), and how it differs from PRISMA proper."""
    reg, bs = cfg.load_registro(slug), cfg.load_busquedas(slug)
    out = ["No es PRISMA completo: criba un solo revisor asistido por un LLM, no dos independientes."]
    if not any(b.get("query") for b in bs):
        out.append("Corpus declarado: el registro no tiene ninguna búsqueda con query.")
    if any(b.get("truncated") for b in bs):
        out.append("Alguna búsqueda quedó truncada: el catálogo tenía más papers de los que se trajeron.")
    if any(b.get("n_total") and not b.get("bibcodes") for b in bs):
        out.append("Alguna búsqueda no guardó sus bibcodes: sus papers pueden faltar en el total.")
    if bs and bs[-1].get("n_candidates"):
        out.append(f"La última búsqueda dejó {bs[-1]['n_candidates']} candidatos sin juzgar; el "
                   f"registro guarda cuántos, no cuáles, así que pueden no estar en el total.")
    if n := sum(int(cfg.as_map(d).get("n_records") or 0)
                for d in cfg.as_list(reg.get("descubrimientos"))):
        out.append(f"`discover.py` propuso {n} registros (sumando corridas) que no se cruzan acá.")
    if any(c == LENTE for c, _m in f["cajas"].values()):
        out.append("«Excluido por la lente» es todo lo que trajo una búsqueda y no tiene nota ni "
                   "decisión: el registro no guarda el motivo de cada uno.")
    if f["sin_vista"]:
        out.append(f"{f['sin_vista']} de los incluidos están citados sin una lectura para este sujeto.")
    if f["abstract"]:
        out.append(f"{f['abstract']} de los incluidos se leyeron sólo por el abstract.")
    return out


def report(slug: str, kind: str) -> str:
    """The markdown: the funnel, the exclusions by verbatim motive, and what was not measured."""
    f = flow(slug, kind)
    n = Counter(c for c, _m in f["cajas"].values())
    total, buscados = len(f["cajas"]), len(f["busqueda"])
    pend = sum(n[c] for c in PENDIENTES)
    fechas = [str(b["fecha"]) for b in cfg.load_busquedas(slug) if b.get("fecha")]
    out = [f"## Flujo de selección — {slug} ({_dt.date.today().isoformat()})", "",
           f"Última búsqueda: {max(fechas) if fechas else 'ninguna registrada'}.", "",
           "| Etapa | Papers |", "|---|---|",
           f"| **Identificados**, sin duplicados | **{total}** |",
           f"| · por búsqueda en el catálogo | {buscados} |",
           f"| · por otras vías (citas, barrido de texto completo, a mano) | {total - buscados} |",
           f"| Duplicados unificados (otra versión del mismo paper) | {f['duplicados']} |"]
    out += [f"| {'**' + c.capitalize() + '**' if c == INCLUIDO else c.capitalize()} "
            f"| {'**' + str(n[c]) + '**' if c == INCLUIDO else n[c]} |" for c in ETAPAS]
    out.append(f"| Pendientes | {pend} |")
    out += [f"| · {c} | {n[c]} |" for c in PENDIENTES if n[c]]
    for caja in (CRIBADO, LEIDO_OTRO, LEIDO_FUERA, SIN_PDF):
        motivos = Counter(" ".join(m.split()) or "(sin motivo)"
                          for c, m in f["cajas"].values() if c == caja)
        if motivos:
            out += ["", f"**{caja.capitalize()}, por motivo:**", ""]
            out += [f"- {k} — {m}" for m, k in motivos.most_common()]
    return "\n".join(out + ["", "**Alcance:**", ""] + [f"- {c}" for c in caveats(slug, f)])


def main(argv=()) -> int:
    """CLI: print the selection flow of a star or theme. Unknown slug → exit 2."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("slug", help="estrella o tema")
    args = ap.parse_args(list(argv))
    kinds = cfg.subject_kinds(args.slug)
    if not kinds:
        cfg.print_seguro(f"⛔ `{args.slug}` no es una estrella ni un tema declarado")
        return 2
    for kind in kinds:
        cfg.print_seguro(report(args.slug, kind))
    return 0


if __name__ == "__main__":
    cfg.stdout_tolerante()
    cfg.cli_exit(lambda: main(sys.argv[1:]))
