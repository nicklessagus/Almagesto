#!/usr/bin/env python3
"""Emit the re-verification subset of a note, and the re-anchoring proposal for the rest (#257, #282).

⛔ **Nothing here writes the note.** It reports and proposes; the writing is a separate, serial step.
Same doctrine as `--drop-core` and `triage --accept-source`: a script that edits curated content on
its own turns a decision into a side effect (#212).

Why it exists. `verify-citations` leaves a block of one row per (claim, `[[bibcode]]`) pair, anchored
to the **normalised markdown block**. Correcting a claim therefore expires **every pair of its
paragraph**, so the cycle of #203 —correct → re-verify— produces a new subset the size of the last
one. Measured on a real star note during a full `audit-note`: **63 → 76 → 78**. Nobody emitted that
subset either: it had to be scripted by hand each time (#257).

The fix is not another round. It is telling apart two things that expire identically today:

  · the correction that **changes what the claim says** → the verdict is void, it must be re-verified;
  · the correction **derived from the verification itself** —the new wording is the verifier's own
    quote, with its page— → the text ended up *more* anchored to the source than before, and asking
    the judge to confirm its own ruling is not verification.

Measured in the same pass: of 78 expired pairs, **72 were of the second kind**.

⚠ The split is a **proposal**, not a verdict: `match_rows_to_pairs` compares how much of the row's
(truncated, #226) extract survives in the current block. A high score means the claim is still
recognisably the same one; it does **not** prove the correction was faithful. Whoever accepts it
declares it in the block: the `· re-anclado AAAA-MM-DD` suffix of the heading, which
`write_verif_sidecar --reanclar` stamps (#499) — not a line written by hand.
"""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_blocks as lb          # noqa: E402
import lib_config as cfg         # noqa: E402


def touched_pairs(pares: list, fix_dir: Path) -> tuple[set, list]:
    """`(pairs a correction rewrote, [(bibcode, n) of fixes that matched no pair])` (#646).

    A replacement fix from source B rewrote the block(s) of its `nuevo`: the pair (that block, B) is
    the claim the correction was about, whatever verdict its row had. A `_fusionados` fix speaks for
    several correctors, so every pair of its blocks counts — and so does a fix whose `bibcode` is no
    source of the block: a hand corrector keyed by the note's slug, or the bibcode a `retira` took
    out. A `nuevo` given as a list splits the block (#408): every block it leaves counts (AUD-652).
    Inserted blocks are new pairs (already without a row) and a move keeps the bytes, so
    neither is listed. A fix that matches no pair is
    returned, not dropped: a silent miss would re-anchor exactly the claim this exists to re-judge.
    @inv INV-82"""
    import apply_fixes
    fixes, _rech = apply_fixes.load_fixes(fix_dir)
    # the originals a hand-merged fix replaced were skipped by `apply`: same rule, same key
    fusion = {apply_fixes.claim_key(x[2], x[5], x[6]) for x in fixes if x[0] == apply_fixes.MERGED}
    tocadas, sin_par = set(), []
    for bib, n, old, new, _ret, after, verb in fixes:
        if bib != apply_fixes.MERGED and apply_fixes.claim_key(old, after, verb) in fusion:
            continue
        nuevos = [lb.normalize_ws(e) for e in (new if isinstance(new, list) else [new])
                  if isinstance(e, str) and e.strip()]
        if verb != "replace" or not nuevos:
            continue
        bloques = {p for p in pares if any(lb.normalize_ws(p.block.text) in e for e in nuevos)}
        hits = {p for p in bloques if bib == apply_fixes.MERGED or p.bibcode == bib}
        # a `bibcode` that is no source of the block (a hand-written corrector keyed by the note's
        # slug, the one a `retira` took out) does not say WHICH pair it fixed: all of them, like `_fusionados`
        hits = hits or bloques
        tocadas |= hits
        if not hits:
            sin_par.append((bib, n))
    return tocadas, sin_par


def classify(nota: Path, text: str, umbral: float, fixes: Path | None = None) -> dict:
    """The three buckets: the pairs from the note's text, the rows from its sidecar (#344).

    A note with no evaluable block sends **every** pair to the subset and says so: that is not
    "zero expired pairs", it is a block nobody can evaluate, and reporting it as clean would be the
    invented zero D-43 exists to forbid. Since #344 «no evaluable» also covers *the sibling is not
    there*, and `lb.verif_rows` is the single place that knows where to look.

    `fixes` is the `apply_fixes` directory of the correction just applied (#646): every pair one of
    its fixes rewrote goes to re-verify even if its row was `soportada` and the extract still covers
    it — the verifier also asks for corrections on supported rows (locator, completeness), and a
    correction changes what the claim says."""
    pares = lb.note_pairs(nota, text)
    tocadas, fixes_sin_par = touched_pairs(pares, fixes) if fixes else (set(), [])
    filas = lb.verif_rows(nota)
    if filas is None:
        # D-43: a note with no block (or with the pre-1.54.0 template) is NOT "zero expired pairs".
        # It is a note nobody can evaluate, and saying otherwise is the invented zero the lint exists
        # not to produce. Every pair goes to the subset, and the caller is told why.
        return {"sin_bloque": True, "pares": pares, "asignado": {}, "sin_fila": pares, "huerfanas": [],
                "corregidas": [], "fixes_sin_par": fixes_sin_par}
    asignado, sin_fila, huerfanas = lb.match_rows_to_pairs(pares, filas, umbral=umbral)
    # #539 — la fila corregida por un veredicto que exigía acción NO se re-ancla: va a re-verificar
    # aunque la cobertura pase el umbral. Sigue emparejada (no es huérfana), sólo no se lleva.
    # #646 — tampoco la que un fix reescribió, tenga el veredicto que tenga (el ancla ya movida:
    # la fila re-juzgada en una ronda anterior lleva el ancla nueva y no vuelve).
    corregidas = [p for p, (fila, _s) in asignado.items()
                  if lb.carry_needs_reverify(p, fila) or (p in tocadas and fila.anchor != p.anchor)]
    for p in corregidas:
        del asignado[p]
    return {"sin_bloque": False, "pares": pares, "asignado": asignado,
            "sin_fila": sin_fila + corregidas, "huerfanas": huerfanas, "corregidas": corregidas,
            "fixes_sin_par": fixes_sin_par}


#: #285 · por debajo de esta cobertura el re-anclaje se lista para revisar a mano. En el caso
#: medido (86 propuestas) 0,85 marcaba exactamente los dos malos y dos más, los cuatro revisables en
#: un minuto. NO es un umbral de aceptación: lo que cae debajo se revisa, no se descarta.
BANDA_REVISION = 0.85


def reanchor_list(r: dict) -> list:
    """The proposed re-anchoring, one entry per pair, sorted by score (#285).

    This is the group the command used to keep to itself: it printed how many were re-anchorable and
    never which row went to which pair. It is also the only group where an error **transfers a
    verdict to a different pair** — a real, verified quote published under the wrong claim, which is
    indistinguishable from a good row for any reader."""
    out = []
    for par, (fila, score) in r.get("asignado", {}).items():
        out.append({"fila": fila.n, "bibcode": par.bibcode, "score": round(score, 3),
                    "ancla_vieja": fila.anchor, "ancla_nueva": par.anchor,
                    "veredicto": fila.verdict, "extracto": fila.claim,
                    "texto": par.block.text})
    return sorted(out, key=lambda x: x["score"])


def _by_source(pares: list) -> dict:
    """Group pairs by bibcode, preserving order. The fan-out is one agent per source (#100)."""
    out: dict = {}
    for p in pares:
        out.setdefault(p.bibcode, []).append(p)
    return out


def main() -> int:
    """CLI. Reports the three buckets; `--json` writes the subset to re-verify, grouped by source.

    Exit 0 always when the note exists: this is a **report**, not a gate. The gate is
    `lint --cierre <slug>`, which is where an un-verified pair has to stop the close."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("nota", help="ruta de la nota (p. ej. vault/wiki/stars/hd_40307.md)")
    ap.add_argument("--umbral", type=float, default=0.60,
                    help="cobertura mínima del extracto para proponer re-anclaje (default 0.60)")
    ap.add_argument("--banda", type=float, default=BANDA_REVISION,
                    help=f"por debajo de esta cobertura el re-anclaje sale listado para REVISAR A "
                         f"MANO (default {BANDA_REVISION}); no lo descarta")
    ap.add_argument("--json", dest="salida",
                    help="escribe las TRES listas: subconjunto a re-verificar (por fuente), "
                         "re-anclaje propuesto con su score, y filas huérfanas")
    ap.add_argument("--fixes", type=Path, metavar="DIR",
                    help="el directorio que `apply_fixes --write` acaba de aplicar: todo par que un "
                         "fix reescribió va a re-verificar, aunque su fila fuera `soportada` (#646)")
    args = ap.parse_args()

    nota = Path(args.nota)
    if not nota.exists():
        # Rehusar, no degradar: un subconjunto vacío sobre una nota inexistente se lee como «no hay
        # nada que re-verificar», que es el falso limpio de D-43.
        print(f"⛔ no existe: {nota}", file=sys.stderr)
        return 2
    if args.fixes and not args.fixes.is_dir():
        print(f"⛔ `--fixes` no es un directorio: {args.fixes}", file=sys.stderr)
        return 2
    text = nota.read_text(encoding="utf-8")
    r = classify(nota, text, args.umbral, fixes=args.fixes)

    print(f"{nota}: {len(r['pares'])} pares en el cuerpo")
    for bib, n in r["fixes_sin_par"]:
        print(f"  ⚠ fix {bib} #{n}: su `nuevo` no coincide con ningún bloque de la nota — ese par "
              f"no se pudo marcar como tocado; buscalo a mano (#646)")
    if r["sin_bloque"]:
        print(f"⛔ sin tabla de verificación evaluable en `{cfg.verif_sidecar(nota).name}` "
              f"(ausente, o plantilla anterior a 1.54.0): NO es «cero vencidos», es un bloque que "
              f"nadie puede evaluar (D-43).")
    else:
        print(f"  ✅ re-anclables (el veredicto se lleva, el ancla se recalcula) … {len(r['asignado']):4}")
        print(f"  ⛔ A RE-VERIFICAR (sin fila que llevar) ……………………………… {len(r['sin_fila']):4}")
        if r["corregidas"]:
            print(f"     de ésos, {len(r['corregidas'])} con fila parecida que no se lleva: su veredicto "
                  f"exigía acción (#539), la corrección cambió un objeto, un autor o un número "
                  f"(#554, aunque la cobertura sea alta) o un fix de `--fixes` la reescribió (#646)")
        print(f"  ⚠ filas huérfanas (la afirmación ya no está en el cuerpo) … {len(r['huerfanas']):4}")

    if r["sin_fila"]:
        print("\n  a re-verificar, por fuente:")
        for bib, ps in sorted(_by_source(r["sin_fila"]).items(), key=lambda kv: -len(kv[1])):
            print(f"    {bib:28} {len(ps):3} par(es)")
    for row in r["huerfanas"]:
        print(f"  ⚠ huérfana · {row.bibcode} · {(row.claim or '')[:70]}…")

    # #285 — la BANDA de revisión. El grupo re-anclable es el más grande y el único donde un error
    # **transfiere un veredicto de un par a otro**; medido, 2 de 86 propuestas eran a la fila
    # equivocada, las dos apenas sobre el umbral (0,60 y 0,67) y las dos **dentro del mismo
    # bibcode**, o sea donde la guarda de «nunca cruza bibcode» no ve nada. Sub-reportar acá es
    # barato; sobre-reportar, también. ⚠ NO se sube el umbral: eso convierte re-anclajes buenos en
    # trabajo de fan-out, que es el costo que #282 bajó.
    dudosos = [x for x in reanchor_list(r) if x["score"] < args.banda]
    if dudosos:
        print(f"\n  ⚠ re-anclajes por debajo de {args.banda:.2f} — REVISAR A MANO "
              f"({len(dudosos)} de {len(r['asignado'])}): el veredicto se lleva a otra fila, y un "
              f"error acá publica una cita real bajo la afirmación equivocada")
        for x in dudosos:
            print(f"    {x['score']:.2f} · fila {x['fila']} · {x['bibcode']}")
            print(f"           fila: «{x['extracto'][:80]}»")
            print(f"           par : «{x['texto'][:80]}»")

    if args.salida:
        datos = {"nota": str(nota),
                 "umbral": args.umbral, "banda": args.banda,
                 "re_verificar": {bib: [{"ancla": p.anchor, "texto": p.block.text} for p in ps]
                                  for bib, ps in _by_source(r["sin_fila"]).items()},
                 "re_anclaje": reanchor_list(r),
                 "huerfanas": [{"fila": row.n, "bibcode": row.bibcode, "extracto": row.claim,
                                "veredicto": row.verdict} for row in r["huerfanas"]]}
        Path(args.salida).write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\n→ {args.salida}")

    if not r["sin_bloque"]:
        print("\n⚠ El re-anclaje es una PROPUESTA: dice que la afirmación sigue siendo reconociblemente\n"
              "  la misma, no que la corrección haya sido fiel. Quien lo acepte lo declara en el bloque:\n"
              "  el sufijo `· re-anclado AAAA-MM-DD` del encabezado, que estampa `--reanclar` (#499) y\n"
              "  contra el que compara el lint — la fecha de verificación no se mueve (#395).")
        if not r["sin_fila"]:
            # #480 — con 0 a re-verificar, la escritura tiene comando; con alguno, primero el fan-out
            con = f" --fixes {shlex.quote(str(args.fixes))}" if args.fixes else ""
            print(f"  → sin pares a re-verificar: `python scripts/write_verif_sidecar.py {shlex.quote(str(nota))} "
                  f"--reanclar{con}` lleva las {len(r['asignado'])} filas con el ancla recalculada "
                  f"(#480; el par que un fix reescribió sólo lo ve con `--fixes`, #646)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
