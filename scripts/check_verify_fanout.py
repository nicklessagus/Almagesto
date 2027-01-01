#!/usr/bin/env python3
"""Valida la salida del fan-out de `verify-citations` ANTES de derivar trabajo de ella (#259).

    python scripts/check_verify_fanout.py <dir> [--esperados N]

POR QUÉ EXISTE. El skill fijaba **qué campos** devolver y no **la forma del archivo**. Medido al
cerrar `hd_40307` (2026-08-29, 8 rondas y ~60 subagentes, el mismo prompt salvo el bibcode): la
clave de la lista llegó en **tres** formas (`pares`, `veredictos`, `resultados`) y el identificador
del par en **dos** (`ancla`, `n`); el consumidor reventó **dos veces con `KeyError`** con 60
lecturas de PDF ya pagadas, y terminó en un lector tolerante
(`data.get('pares') or data.get('veredictos') or …`) que este repo prohíbe: el productor nunca se
entera y la forma sigue derivando. ⛔ Y el `KeyError` es el modo **benigno**: un consumidor menos
paranoico lee **0 veredictos de un archivo que sí los tiene** y sigue —el falso limpio, sobre la
capa que existe para no producirlos—.

Este comando es la barrera de §2b del skill hecha máquina. Cuatro chequeos, todos baratos:

  · **forma** — cada `*.json` contra `lib_blocks.VERIF_FANOUT_SCHEMA`, **nombrando el archivo y la
    clave**. Con un directorio de sesenta archivos, «salida malformada» no dice cuál re-correr.
  · **vocabulario** — `veredicto` y `localizador` fuera de lo que el fan-out puede emitir
    (`verdict_errors`, AUD-480/#594/#595).
  · **anclas** — las anclas que devolvió cada fuente contra las que el plan le mandó, como
    multiconjuntos (`anchor_errors`, AUD-494).
  · **conteo** (`--esperados N`, o el manifiesto del plan) — los pares del directorio contra los pares que se mandaron a
    juzgar; si no coinciden, **aborta**. Es la red barata de #222 (contar antes y después, como la
    guarda «los pares no bajaron» de `apply_fixes`) aplicada al otro extremo de la cadena: un
    subagente que devolvió la mitad de sus pares produce un archivo perfectamente válido.

⛔ **No repara nada y no escribe nada** (misma doctrina que `--drop-core` y `reverify_subset`):
reporta y rehúsa. Un directorio inexistente sale con **rc 2** en vez de un cero limpio (D-43): «0
archivos malformados» sobre un directorio que nadie miró se lee como veredicto.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_blocks as lb  # noqa: E402
import lib_config as cfg  # noqa: E402


def check_dir(directory: Path) -> tuple[dict, list[str]]:
    """Every `*.json` of `directory` against the schema. `(pairs per file, errors)`.

    A file that does not even parse is a violation like any other and is named as such: the fan-out
    writes JSON by hand, and a truncated one is the same class of defect as a renamed key.

    Files are read in sorted order so that two runs over the same directory report in the same
    order — a report whose lines move around gets diffed by nobody.
    """
    # @inv INV-161
    pairs, errors = {}, []
    for f in fanout_files(directory):
        name = f.name
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            errors.append(f"{name}: no parsea como JSON — {exc}")
            continue
        errs = lb.fanout_errors(data, entry=name)
        if not errs:
            errs = verdict_errors(data, name)
        errors += errs
        if not errs:
            pairs[name] = len(data["pares"])
    return pairs, errors


MANIFEST = "_esperado.json"
CLASS_OUT = "_clase.json"
#: los `*.json` que `verify_fanout` escribe en el directorio y NO son salida del fan-out: el
#: manifiesto (#369) y la salida de `--segunda-clase` (#615)
NOT_OUTPUT = frozenset({MANIFEST, CLASS_OUT})


def fanout_files(directory: Path) -> list:
    """The fan-out's output files of `directory`, sorted — every `*.json` but `NOT_OUTPUT` (#615).

    The ONE place both readers (this barrier and `write_verif_sidecar.load_fanout`) decide what
    counts as output: skipping only the manifest let `_clase.json` reject the whole round."""
    return [f for f in sorted(directory.glob("*.json")) if f.name not in NOT_OUTPUT]


def source_unreadable(bib: str) -> bool:
    """The source has NO PDF nor `.txt` on disk under any slug (#223, #595): nothing for a judge to
    read, so its verdict is `lb.VERDICTS_WITHOUT_SOURCE`. One definition for the generator that
    writes that verdict (`verify_fanout.write_round`) and the barrier that checks it (#661)."""
    # @inv INV-161
    return cfg.pdf_slug(bib) is None and cfg.txt_slug(bib) is None


def verdict_errors(data: dict, name: str) -> list[str]:
    """Verdicts of one shape-valid file outside what the fan-out may emit (AUD-480).

    `fanout_errors` checks presence and shape, never the value, so a typo or a verdict with
    another meaning reached the cell. The judge emits `lb.VERDICTS_FANOUT`; `no verificable por
    extracción` means the source has NO PDF nor `.txt` on disk (#223), so it passes only there —
    over a source with a file it is the judge's «illegible scan», a different claim nobody reads
    back as such."""
    # @inv INV-161
    bib = str(data["bibcode"])
    sin_archivo = source_unreadable(bib)
    out = []
    for i, par in enumerate(data["pares"], 1):
        v = str(par["veredicto"]).strip()
        if v in lb.VERDICTS_FANOUT:
            if sin_archivo:   # #595 — there was nothing to read: the judge improvised
                out.append(f"{name}: `pares[{i}]` dice `{v}` y la fuente no tiene PDF ni `.txt` en "
                           f"disco: el veredicto es `{lb.VERDICTS_WITHOUT_SOURCE[0]}` (#223, #595)")
            continue
        if v in lb.VERDICTS_WITHOUT_SOURCE:
            if sin_archivo:
                continue
            out.append(f"{name}: `pares[{i}]` dice `{v}` y la fuente tiene PDF o `.txt` en disco: "
                       f"ese veredicto es sólo para la fuente sin archivo (#223) — re-juzgá con "
                       f"{' | '.join(lb.VERDICTS_FANOUT)}")
            continue
        out.append(f"{name}: `pares[{i}]` trae `veredicto` «{v}», fuera del vocabulario del "
                   f"fan-out ({' | '.join(lb.VERDICTS_FANOUT)})")
    # #594 — the locator axis is closed too; absent or `—` = not evaluated, which passes.
    for i, par in enumerate(data["pares"], 1):
        loc = str(par.get("localizador") or "").strip()
        if loc in ("", "—", "-"):
            continue
        if loc not in lb.LOCATOR_VERDICTS:
            out.append(f"{name}: `pares[{i}]` trae `localizador` «{loc}», fuera del vocabulario "
                       f"({' | '.join(lb.LOCATOR_VERDICTS)}) (#594)")
        elif str(par.get("veredicto") or "").strip() != "soportada":   # AUD-605
            out.append(f"{name}: `pares[{i}]` trae `localizador` «{loc}» con `veredicto` "
                       f"«{par.get('veredicto')}»: el localizador es sólo con `soportada`; si no, «—» (#594)")
        elif loc in ("vecina", "otro_lugar") and not str(par.get("localizador_real") or "").strip():
            out.append(f"{name}: `pares[{i}]` dice `localizador: {loc}` sin `localizador_real`: "
                       f"falta dónde está el hecho (#594, AUD-635)")
    return out


def manifest_errors(pairs: dict, manifest: dict, expected: int | None) -> list[str]:
    """What the directory is missing against the PLAN the generator wrote (#369).

    Until now `--esperados` came from the operator reading «TOTAL 60 en 16 fuentes» and typing it —
    the same class of hand count the barrier exists to catch. Measured: 15 subagents launched for
    16 sources, `--esperados 60`; the count caught «faltan 1» and naming the missing source took an
    ad-hoc script. With the manifest the barrier (a) refuses an `--esperados` that contradicts the
    plan — a miscount in the same direction as a missing source would pass ✅ — and (b) names the
    source, which is what the count cannot."""
    out = []
    # @inv INV-161
    plan = manifest.get("fuentes") or {}
    if expected is not None and expected != manifest.get("pares"):
        out.append(f"⛔ `--esperados {expected}` contradice el manifiesto ({manifest.get('pares')} pares "
                   f"en {len(plan)} fuentes): el plan lo escribió el generador, no se transcribe")
    devueltas = {Path(n).stem for n in pairs}
    for bib, n in plan.items():
        if bib not in devueltas:
            out.append(f"⛔ falta la fuente `{bib}` ({n} par(es)): nunca se lanzó, o su subagente no "
                       f"escribió el JSON")
        elif pairs.get(f"{bib}.json") != n:
            out.append(f"⛔ `{bib}.json` devuelve {pairs.get(f'{bib}.json')} par(es) y el plan le "
                       f"mandó {n}")
    return out


def pair_count_errors(pairs: dict, expected: int) -> list[str]:
    """Does the directory hold the pairs that were sent out to be judged? (#222)

    Only files that passed the schema check are counted, and the message says so: a malformed file
    contributes an unknown number of pairs, so folding it in as zero would turn one loud finding
    into a quieter, wrong one.
    """
    # @inv INV-161
    total = sum(pairs.values())
    if total == expected:
        return []
    falta = expected - total
    detalle = (f"faltan {falta}" if falta > 0 else f"sobran {-falta}")
    return [f"⛔ pares devueltos: {total}, esperados {expected} ({detalle}). Un subagente que "
            f"devolvió de menos escribe un archivo VÁLIDO: la forma no lo ve, el conteo sí. "
            f"Contado sobre los {len(pairs)} archivo(s) que cumplen el schema."]


def plan_errors(directory: Path, pairs: dict, expected: int | None = None) -> tuple:
    """`(manifest, errors)`: the directory's pairs counted against the PLAN in it (#369/#222).

    ONE implementation for the two consumers — the barrier's CLI and the sidecar writer (AUD-478:
    the writer re-ran only the shape, so with a source deleted it wrote 1 row out of 2 pairs and
    the net was `lint --cierre` alone). `manifest` is `None` with no plan in the directory and `{}`
    when it does not parse; with no plan, `expected` (the hand count) is the only count there is."""
    path = directory / MANIFEST
    if not path.is_file():
        return None, (pair_count_errors(pairs, expected) if expected is not None else [])
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return {}, [f"{MANIFEST}: no parsea — {exc}"]
    # AUD-495 — un plan PRESENTE que no se lee como plan no se cumple: `{}` salía ✅ sin contar
    # nada (y sin el aviso «sin manifiesto») y `[1]` reventaba. Sólo el directorio SIN plan se exime.
    if not (isinstance(manifest, dict) and isinstance(manifest.get("fuentes"), dict)
            and isinstance(manifest.get("pares"), int)):
        return {}, [f"{MANIFEST}: no es el plan del generador (hace falta un objeto con `fuentes` "
                    f"y `pares`) — regenerá la ronda con `scripts/verify_fanout.py`"]
    return manifest, (manifest_errors(pairs, manifest, expected)
                      + pair_count_errors(pairs, manifest["pares"])
                      + anchor_errors(directory, pairs, manifest))


def anchor_errors(directory: Path, pairs: dict, manifest: dict) -> list[str]:
    """The anchors each source returned against the anchors the plan sent it (AUD-494).

    The count alone passes a file that judged one pair twice and another never: same number, and
    the writer collapses the repeat and leaves the missing pair out. Compared as MULTISETS, because
    two identical blocks citing the same source are two pairs with one anchor. Only files that
    passed the shape are read; a manifest without `anclas` (older generator) is not crossed, and
    the CLI says so."""
    # @inv INV-161
    plan = manifest.get("anclas")
    if not isinstance(plan, dict):
        return []
    out = []
    for name in sorted(pairs):
        bib = Path(name).stem
        if bib not in plan:
            continue                    # la fuente que el plan no mandó ya la cuenta el conteo
        data = json.loads((directory / name).read_text(encoding="utf-8"))
        devueltas = Counter(str(p.get("ancla") or "") for p in data["pares"])
        esperadas = Counter(str(a) for a in plan[bib])
        if devueltas != esperadas:
            de_mas = sorted((devueltas - esperadas).elements())
            faltan = sorted((esperadas - devueltas).elements())
            out.append(f"⛔ `{name}` no devuelve las anclas que el plan le mandó"
                       + (f" — de más/repetidas: {', '.join(de_mas)}" if de_mas else "")
                       + (f" — faltan: {', '.join(faltan)}" if faltan else ""))
    return out


def scope_line(manifest: dict, pairs: dict) -> str:
    """What this round covers, in the manifest's own words (#407).

    A scoped round used to read as a full one that came back short («faltan 114»); with the scope
    in the manifest the barrier can say what is IN and what is OUT — and that the pairs outside
    are re-anchored, not forgotten. A manifest with no `alcance` is a full round by construction."""
    alc = manifest.get("alcance") or {}
    modo = alc.get("modo") or "completa"
    total = (manifest.get("nota_total") or {}).get("pares")
    en = sum(pairs.values())
    if modo == "completa" or total is None:
        return f"alcance: ronda completa — {en} de {manifest.get('pares')} par(es) de la nota"
    fuera = int(total) - int(manifest.get("pares") or 0)
    return (f"alcance `{modo}` ({len(alc.get('fuentes') or [])} fuente(s)): {en} de "
            f"{manifest.get('pares')} par(es) en el alcance declarado; {fuera} par(es) de la nota "
            f"quedan FUERA, no faltan: el que tiene fila la lleva re-anclada (#407), el que no "
            f"queda sin verificar, y la ronda se declara parcial (#686)")


def main() -> int:
    """CLI. rc 0 si el directorio cumple, 1 si hay hallazgos, 2 si no se pudo mirar."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", help="directorio de la ronda (p. ej. build/<slug>/verif/r3)")
    ap.add_argument("--esperados", type=int, default=None,
                    help="cuántos pares se mandaron a juzgar; si el directorio no los tiene, aborta")
    args = ap.parse_args()

    directory = Path(args.dir)
    if not directory.is_dir():
        # D-43: rehusar, no reportar un cero limpio. «0 archivos con problemas» sobre un directorio
        # que no existe es exactamente el veredicto que nadie midió.
        print(f"⛔ no es un directorio: {directory}", file=sys.stderr)
        return 2

    pairs, errors = check_dir(directory)
    archivos = len(fanout_files(directory))
    print(f"{directory}: {archivos} archivo(s) `*.json` · {sum(pairs.values())} par(es) en los "
          f"{len(pairs)} que cumplen el schema")
    if archivos == 0:
        # Tampoco es un verde: la barrera del skill contó «0 de 30» más de una vez, y sin decirlo.
        print("⛔ el directorio no tiene ningún `*.json`: eso NO es «cumple», es que el fan-out no "
              "escribió nada (¿subagentes de sólo lectura, o el tope de concurrentes del agente?).",
              file=sys.stderr)
        return 1

    manifest, plan_errs = plan_errors(directory, pairs, args.esperados)
    errors += plan_errs
    if manifest:
        print(scope_line(manifest, pairs))
        if not isinstance(manifest.get("anclas"), dict):
            print("⚠ el manifiesto no trae `anclas` (generador anterior): se cuentan los pares, "
                  "no se cruzan sus anclas — regenerá la ronda para que la barrera las cruce")
    elif manifest is None and args.esperados is None:
        print("⚠ sin manifiesto (`_esperado.json`) ni `--esperados`: la forma se valida, el CONTEO no "
              "— generá la ronda con `scripts/verify_fanout.py` para que la barrera sepa el plan")

    if errors:
        print(f"\n⛔ {len(errors)} hallazgo(s) — el consumidor NO puede derivar trabajo de esto:")
        for e in errors:
            print(f"  {e}")
        print("\n  La forma canónica es la del fence que el skill pega en el prompt "
              "(`lib_blocks.verify_fanout_json_block`). Se re-corre la fuente que no cumple; no se "
              "escribe un lector tolerante.")
        return 1
    print("✅ todos cumplen el schema" + ("" if args.esperados is None else
                                          f" y los pares dan {args.esperados}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
