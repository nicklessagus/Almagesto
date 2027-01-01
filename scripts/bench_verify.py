"""Auto-benchmark del verificador de citas (CiteAudit-style): siembra citas falsas y puntúa.

Uso:
    python scripts/bench_verify.py seed [--max N]     # arma build/verify_bench/{exam,key}.json
    python scripts/bench_verify.py score              # puntúa los veredictos → outputs/verify-bench-<fecha>.md
    python scripts/bench_verify.py sample [--n N]     # sortea pares `soportada` para que los coteje una PERSONA

`verify-citations` es juicio de LLM ("robusto pero no prueba"). Este benchmark le pone un número:
`seed` toma pares (afirmación, [[bibcode]]) REALES de las notas verificables de la bóveda
(queries/concepts) y siembra, por cada uno, un par FALSO por construcción — la misma afirmación
atribuida a OTRO bibcode del corpus (rotación determinista sobre los bibcodes con fulltext, nunca
el original). El skill (modo benchmark) verifica todos los pares A CIEGAS —cada subagente recibe
sólo (afirmación, ruta al PDF), nunca la clave— y llena `verdict` en el examen; `score` cruza
los veredictos contra la clave.

**D-55 — examen y clave son DOS archivos.** Hasta 1.32 convivían en `bench.json`: la etiqueta
(`label: real|sembrada`) y hasta el prefijo del `id` (`r###`/`s###`) viajaban al lado de la
pregunta, así que **la ceguera la sostenía una instrucción del skill, no la construcción** — una
medición del propio error que depende de que nadie mire el archivo que tiene al lado no mide nada.
Ahora `seed` escribe `exam.json` (pares con `id` neutro y **sin** etiqueta ni conteos por clase) y
`key.json` (qué id es sembrado, y la procedencia para el reporte); `score` los cruza. El skill lee
**sólo** `exam.json`.

*Residuo declarado:* cada sembrada es la afirmación de un par real con el bibcode rotado, así que
el examen contiene el mismo `claim` dos veces con bibcodes distintos. Quien lea el examen ENTERO
puede deducir que uno de esos dos es falso —no cuál—. No lo ve el juez real: el fan-out del skill
le da a cada subagente su par y nada más. Eliminarlo pediría otra siembra, no otro archivo. El claim se guarda ya **cegado** (sin `[[wikilinks]]`):
con el bibcode original inline, una sembrada se cazaría por mismatch de strings (cita ≠ archivo
recibido) sin leer el paper — el verificador debe juzgar contenido, no comparar strings.

  - sembradas: el verificador debería decir `no-soportada`/`contradice` → **recall** (cuántas cazó).
  - reales (grupo de control): deberían salir `soportada`; una real "caída" es o un flaky
    del verificador o un error de grounding genuino de la nota — ambos valen revisarse.

Caveat de la siembra por rotación: una sembrada puede tener **soporte casual** (el otro paper dice
lo mismo de verdad) — una "pasada" se revisa a mano antes de culpar al verificador. Todo vive en
`build/` y `outputs/` (scratch gitignored): **nada del benchmark toca `vault/`** (regla #0 — las
citas falsas no son bibliografía). Determinista: mismo corpus → mismos `exam.json` y `key.json` byte a
byte.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import random
import re
import sys
from pathlib import Path

import lib_blocks as lb
import lib_config as cfg

LINK_RE = re.compile(r"\[\[([^\]\|#]+)")
WIKILINK_RE = re.compile(r"\[\[[^\]]*\]\]")          # wikilink completo, para CEGAR el claim
LEADIN_RE = re.compile(r"^(\*\*[^*]{2,80}?\*\*:?)\s*")           # etiqueta del bullet: **Foo:**
# marcador de lista SOLO (`- `, `* `, `1. `). Un lstrip("-* ") se comería también los `**` de una
# etiqueta en negrita (`- **Tema:**` → `Tema:**`) y el lead-in dejaría de reconocerse.
BULLET_RE = re.compile(r"^(?:[-*+]|\d+\.)\s+")
# corte de oración: punto + espacio ANTES de mayúscula/`[[`/`**`/`(`. Deja intactos los decimales
# ("1.4 m/s": sin espacio) y las abreviaturas en minúscula ("p. ej.": sigue minúscula).
SENT_SPLIT_RE = re.compile(r"(?<=\.)\s+(?=[A-ZÁÉÍÓÚÑ¿¡(\[*])")
MIN_CLAIM_CHARS = 15                                  # un link pelado no es una afirmación
DEFAULT_MAX = 20                                      # cota de pares reales (costo LLM acotado)


def bench_dir():
    """Directorio del benchmark (en llamada, no en import: respeta un cfg.ROOT re-apuntado)."""
    return cfg.ROOT / "build" / "verify_bench"


def exam_path():
    """El EXAMEN: lo único que ve quien juzga. Sin etiquetas, sin conteos por clase, `id` neutro."""
    return bench_dir() / "exam.json"


def key_path():
    """La CLAVE: qué id es sembrado, con la procedencia (nota, línea, bibcode) para el reporte."""
    return bench_dir() / "key.json"


CATCH = ("no-soportada", "contradice")                # veredictos que CAZAN una sembrada
# `parcial` salió del vocabulario en 1.39.0 (ver `lib_blocks.VEREDICTOS`): fusionaba el eje textual
# con el de grado, y las tres divergencias entre dos corridas independientes del fan-out caían
# justo en ese borde. Acá el efecto es que el gate se ENDURECE: una sembrada que antes "pasaba"
# como `parcial` ahora tiene que salir `soportada` para contar como no-cazada.
PASS = ("soportada",)
#: #697 (AUD-480) — every bench pair has its `.txt` (`extract_pairs` demands it), so the judge emits
#: what the fan-out barrier accepts over a source WITH a file; `no verificable por extracción` there
#: means something else and the barrier rejects it.
VALID_VERDICTS = lb.VERDICTS_FANOUT


def source_map() -> dict[str, str]:
    """`{bibcode: path of what the judge READS}` for the whole corpus: the PDF, as in the real
    fan-out (#205, #722), and the `.txt` only where it is the source (no PDF: a web capture).

    The population is still every bibcode with a `.txt`, resolved by `cfg.txt_slug` (#697)."""
    stems = {Path(p).stem for p in glob.glob(str(cfg.FULLTEXT / "*" / "*.txt"))}
    return {b: str(cfg.PDFS / slug / f"{b}.pdf") if (slug := cfg.pdf_slug(b))
            else str(cfg.FULLTEXT / cfg.txt_slug(b) / f"{b}.txt") for b in sorted(stems)}


def blind(text: str) -> str:
    """Claim CIEGO: sin wikilinks, espacios colapsados (issue #18). Con el `[[bibcode]]` original
    inline, una sembrada se caza por mismatch de strings (cita ≠ archivo recibido) sin leer el
    paper — y una real se aprueba por la coincidencia. El verificador debe juzgar contenido."""
    return re.sub(r"\s+", " ", WIKILINK_RE.sub("", text)).strip(" :;,–—")


def claim_for_bibcode(block: str, bib: str) -> str:
    """Recorta el bloque a la cláusula que porta ESA cita, con la etiqueta del bullet de sujeto.

    Issue #22: un bloque suele ser multi-cláusula (etiqueta de encuadre sin cita + la cláusula
    atribuida + cláusulas de OTRAS citas). Sembrado entero, el paper rotado respalda con razón
    alguna de esas otras cláusulas y la sembrada "pasa" como soportada sin que nadie se
    equivoque. La etiqueta (`**...:**`) se antepone porque sin ella la cláusula pierde el sujeto
    ("la trata como limitante de precisión RV" ← ¿qué?). Fallback al bloque completo si no hay
    corte posible."""
    m = LEADIN_RE.match(block)
    leadin, rest = (m.group(1), block[m.end():]) if m else ("", block)
    segs = SENT_SPLIT_RE.split(rest)
    own = [s for s in segs if cfg.wikilink_re(bib).search(s)]         # AUD-509: not by prefix
    if len(segs) < 2 or not own:
        return block
    return " ".join([leadin, *own]).strip() if leadin else " ".join(own).strip()


def extract_pairs(max_pairs: int) -> list[dict]:
    """Pares (afirmación, bibcode-con-fulltext) reales de las notas verificables, deterministas
    (orden por nota y bloque; cap en max_pairs)."""
    ft = source_map()
    # AUD-188 / INV-75 — `stars/` faltaba, y es donde el contrato pone el estándar de
    # autosuficiencia y donde más `[[bibcode]]` se acumulan: el benchmark medía el verificador sobre
    # una población que excluía justo el tipo de nota que más verifica. El número salía atado a una
    # condición que el reporte no declaraba. Es la misma población que `in_verifiable_note` del lint.
    files = sorted(glob.glob(str(cfg.QUERIES / "**" / "*.md"), recursive=True)
                   + glob.glob(str(cfg.CONCEPTS / "**" / "*.md"), recursive=True)
                   + glob.glob(str(cfg.STARS / "**" / "*.md"), recursive=True))
    pairs, seen = [], set()
    for f in files:
        text = open(f, encoding="utf-8").read()
        stem = Path(f).stem
        # #697 (#635/#640) — the pairs are `verify-citations`' own (`lb.note_pairs`): logical blocks,
        # stamped sections and the verification block left out, rows inheriting their caption.
        for par in lb.note_pairs(Path(f), text):
            bib = par.bibcode
            raw = BULLET_RE.sub("", par.block.text.strip()).strip()
            if len(LINK_RE.sub("", raw).replace("]]", "")) < MIN_CLAIM_CHARS:
                continue                              # link pelado, no afirma nada
            claim = blind(claim_for_bibcode(raw, bib))
            if len(claim) < MIN_CLAIM_CHARS:          # recorte demasiado magro → bloque entero
                claim = blind(raw)
            if bib not in ft or (stem, claim, bib) in seen:
                continue
            seen.add((stem, claim, bib))
            pairs.append({"note": stem, "line": par.block.first_line, "claim": claim,
                          "bibcode": bib, "fuente": ft[bib]})
    return pairs[:max_pairs]


def seed_pairs(real: list[dict], ft: dict[str, str]) -> list[dict]:
    """Un par FALSO por cada real: misma afirmación, bibcode ROTADO (determinista, nunca el
    original) sobre los bibcodes citados en la selección. La rotación excluye TODOS los
    bibcodes que esa misma afirmación cita (una afirmación con [[A]] y [[B]] no puede
    sembrarse con B: sería un falso-falso — la fuente sí la respalda). Si una afirmación
    cita todo el pool, se saltea (no hay cruce falso posible para ella). El recorte por cláusula
    (#22) NO relaja esta veda: aunque el claim ya sea sólo la cláusula de A, sembrarla con la B
    del mismo bloque es el cruce con mayor chance de soporte casual (misma frase, mismo tema) —
    se prefiere sembrar menos y más limpio.

    Issue #20 — preferencia CROSS-NOTA: el destino del cruce se busca primero entre los
    bibcodes que la nota de origen NO cita en ningún bloque (si la nota no lo cita, su autor
    no lo consideró material del tema → mucha menos chance de que "casualmente" respalde la
    afirmación; en el run real, sembrar dentro del corpus de la misma nota dio 25% de falsas
    que el otro paper sí respaldaba). Fallback si la nota cita todo el pool: excluir sólo el
    bloque (comportamiento histórico). Pool y protecciones se computan sobre la selección
    (post-cap), igual que siempre — determinista."""
    # @inv INV-74
    bibs = sorted({p["bibcode"] for p in real})
    if len(bibs) < 2:
        raise SystemExit("hacen falta ≥2 bibcodes distintos con fulltext para sembrar cruces — "
                         "la bóveda no tiene todavía material para el benchmark.")
    cited: dict[tuple, set] = {}
    note_cited: dict[str, set] = {}
    for p in real:
        cited.setdefault((p["note"], p["line"]), set()).add(p["bibcode"])
        note_cited.setdefault(p["note"], set()).add(p["bibcode"])
    out = []
    for p in real:
        own = cited[(p["note"], p["line"])]
        start = bibs.index(p["bibcode"])
        ring = [bibs[(start + k) % len(bibs)] for k in range(1, len(bibs))]
        swapped = next((b for b in ring if b not in note_cited[p["note"]]),   # cross-nota
                       next((b for b in ring if b not in own), None))         # fallback: bloque
        if swapped is None:
            continue
        out.append({**p, "bibcode": swapped, "fuente": ft[swapped]})
    return out


def cmd_seed(max_pairs: int) -> int:
    real = extract_pairs(max_pairs)
    if not real:
        raise SystemExit("no hay pares (afirmación, [[bibcode]] con fulltext) en queries/concepts — "
                         "el benchmark necesita una bóveda ya poblada y citada.")
    seeded = seed_pairs(real, source_map())
    if not seeded:
        raise SystemExit("ninguna afirmación admite un cruce falso (todas citan todos los bibcodes "
                         "del pool) — ampliá --max o esperá a que la bóveda tenga más notas citadas.")
    if sin_bajar := [m for b in sorted({p["bibcode"] for p in real + seeded})     # #718
                     if (m := cfg.unfetched_pdf(b))]:
        raise SystemExit("fuentes sin bajar — no se sembró nada:\n  " + "\n  ".join(sin_bajar))
    pairs = ([{**p, "_seed": f"r{i:03d}", "label": "real"} for i, p in enumerate(real)]
             + [{**p, "_seed": f"s{i:03d}", "label": "sembrada"} for i, p in enumerate(seeded)])
    # orden mezclado pero determinista (hash del contenido): el orden no telegrafía la etiqueta.
    # `_seed` es la clave de ORDENAMIENTO, interna a esta función: no sale a ningún archivo. El `id`
    # público se asigna DESPUÉS del sort y por posición, así que no codifica la clase (el prefijo
    # `r`/`s` del schema viejo la entregaba en el nombre mismo del par).
    pairs.sort(key=lambda p: hashlib.sha1(f"{p['_seed']}|{p['claim']}".encode()).hexdigest())
    for i, p in enumerate(pairs):
        p["id"] = f"p{i:03d}"
    bench_dir().mkdir(parents=True, exist_ok=True)
    # EXAMEN: sólo lo que hace falta para juzgar. Ni `label`, ni `_seed`, ni `n_real`/`n_seeded`
    # (dos conteos por clase también son clave: con 20 pares y "n_seeded: 8" el que mira ya sabe
    # cuántas buscar).
    # ⛔ AUD-187 / INV-74 — `note`/`line` TAMPOCO. El docstring decía que «no dicen de qué lado está
    # el par», y sí lo dicen: un par sembrado es la afirmación de una nota con el bibcode ROTADO, así
    # que abrir esa nota en esa línea muestra a quién cita de verdad y la etiqueta queda a la vista.
    # La ceguera de D-55 es por construcción, no por instrucción, y esto era la puerta que quedaba
    # abierta. La trazabilidad para revisar una caída no se pierde: viaja en `key.json`, que se abre
    # DESPUÉS de juzgar (es literalmente la clave) y que `score` cruza por `id`.
    exam = {"n_pairs": len(pairs),
            "pairs": [{"id": p["id"], "claim": p["claim"], "bibcode": p["bibcode"],
                       "fuente": p["fuente"], "verdict": None} for p in pairs]}
    clave = {"n_real": len(real), "n_seeded": len(seeded),
             "key": {p["id"]: p["label"] for p in pairs},
             "origen": {p["id"]: {"note": p["note"], "line": p["line"]} for p in pairs}}
    cfg.write_text_atomic(exam_path(), json.dumps(exam, indent=2, ensure_ascii=False))
    cfg.write_text_atomic(key_path(), json.dumps(clave, indent=2, ensure_ascii=False))
    print(f"{len(real)} pares reales + {len(seeded)} sembrados → {exam_path()}")
    print(f"clave (NO abrirla para juzgar) → {key_path()}")
    print("Siguiente (skill verify-citations, modo benchmark): verificar cada par A CIEGAS "
          "(el subagente recibe SOLO la afirmación, la ruta de `fuente` y `juez.md`), llenar `verdict` en "
          "exam.json y correr `bench_verify.py score`.")
    return 0


def _origen(origen: dict, p: dict) -> str:
    """`nota:Lnn` of the pair, from the KEY (AUD-187 moved it out of the exam), or `?` if absent."""
    o = origen.get(p["id"]) or {}
    return f"{o.get('note', '?')}:L{o.get('line', '?')}"


def cmd_score(modelo: str = "") -> int:
    exam, key = exam_path(), key_path()
    if not exam.exists():
        raise SystemExit(f"no existe {exam} — corré primero `bench_verify.py seed`.")
    if not key.exists():
        raise SystemExit(f"no existe {key} — el examen no se puede puntuar sin su clave; "
                         f"re-sembrá con `bench_verify.py seed`.")
    pairs = json.loads(exam.read_text(encoding="utf-8"))["pairs"]
    _clave = json.loads(key.read_text(encoding="utf-8"))
    etiquetas = _clave["key"]
    origen = _clave.get("origen") or {}       # AUD-187: `note`/`line` viven acá, no en el examen
    huerfanos = [p["id"] for p in pairs if p["id"] not in etiquetas]
    if huerfanos:
        raise SystemExit(f"{len(huerfanos)} par(es) del examen no están en la clave "
                         f"({', '.join(huerfanos[:5])}) — examen y clave son de corridas distintas; "
                         f"re-sembrá con `bench_verify.py seed`.")
    for p in pairs:
        p["label"] = etiquetas[p["id"]]
    missing = [p["id"] for p in pairs if p.get("verdict") not in VALID_VERDICTS]
    if missing:
        print(f"✗ {len(missing)} par(es) sin veredicto válido ({', '.join(missing[:8])}"
              + (" …" if len(missing) > 8 else "") + f") — veredictos: {', '.join(VALID_VERDICTS)}")
        return 1
    sown = [p for p in pairs if p["label"] == "sembrada"]
    real = [p for p in pairs if p["label"] == "real"]
    caught = [p for p in sown if p["verdict"] in CATCH]
    slipped = [p for p in sown if p["verdict"] in PASS]
    suspect = [p for p in real if p["verdict"] in CATCH]
    # AUD-188 / INV-75 — el número se reporta ATADO A SU CONDICIÓN, nunca como cifra absoluta del
    # framework. La fecha y el tamaño de muestra ya estaban; el **modelo** —que es la variable que
    # más lo mueve— no, y el corpus tampoco se nombraba. El modelo lo DECLARA quien corrió el
    # fan-out (el script no puede saberlo), y si no lo declara se dice «no declarado»: un número sin
    # su condición no se puede comparar con otro.  @inv INV-75
    lines = [f"# Benchmark del verificador de citas — {dt.date.today().isoformat()}", "",
             f"**Condición de esta medición** — corpus: `{cfg.VAULT}` "
             f"(notas de `stars/`, `concepts/` y `queries/`) · modelo: "
             + (f"`{modelo}`" if modelo else "**no declarado** (`score --modelo <id>`)")
             + f" · fecha: {dt.date.today().isoformat()} · muestra: {len(pairs)} pares.", "",
             f"{len(pairs)} pares ({len(real)} reales de control + {len(sown)} sembrados falsos).", "",
             f"## Sembradas cazadas (recall): {len(caught)}/{len(sown)}"
             f" ({len(caught) / len(sown):.0%})" if sown else "## Sin sembradas", ""]
    if slipped:
        lines += ["**Sembradas que PASARON** (¿soporte casual del otro paper, o miss del "
                  "verificador? revisar a mano antes de culpar al verificador):"]
        lines += [f"- {p['id']} {_origen(origen, p)} → [[{p['bibcode']}]] dio {p['verdict']}"
                  for p in slipped]
        lines += [""]
    lines += [f"## Reales consistentes: {len(real) - len(suspect)}/{len(real)}", ""]
    if suspect:
        lines += ["**Reales caídas** (flaky del verificador O error de grounding real de la nota "
                  "— ambos valen revisarse):"]
        lines += [f"- {p['id']} {_origen(origen, p)} → [[{p['bibcode']}]] dio {p['verdict']}"
                  for p in suspect]
        lines += [""]
    lines += ["> Juicio de LLM, no prueba: el recall calibra cuánto confiar en verify-citations.",
              "> Nada de este benchmark entra al vault (build/ y outputs/ son scratch)."]
    report = "\n".join(lines)
    outdir = cfg.ROOT / "outputs"
    outdir.mkdir(exist_ok=True)
    out = outdir / f"verify-bench-{dt.date.today().isoformat()}.md"
    out.write_text(report + "\n", encoding="utf-8")  # noqa: vault-write — destino `outputs/`, scratch regenerable (#137)
    print(report)
    print(f"\n→ {out}")
    return 0


def sample_pairs() -> tuple[list, int]:
    """`([(note, row, block)], n_expired)` — every `soportada` row of the vault whose block is still in
    its note (#704). The whole block, with its line and `intro`, not the table's extract."""
    pares, vencidas = [], 0
    for nota in cfg.note_paths(cfg.WIKI, "**/*.md"):
        filas = [r for r in lb.verif_rows(nota) or [] if r.verdict == "soportada"]
        if not filas:
            continue
        vigentes = {(p.bibcode, p.anchor): p.block
                    for p in lb.note_pairs(nota, nota.read_text(encoding="utf-8"))}
        for r in filas:
            if (bloque := vigentes.get((r.bibcode, r.anchor))) is None:
                vencidas += 1
            else:
                pares.append((nota, r, bloque))
    return pares, vencidas


def cmd_sample(n: int, semilla: str) -> int:
    """Draw `n` verified pairs for a PERSON to check against the PDF (#704): every error rate measured
    so far was judged by agents. The seed is printed, so the draw can be repeated."""
    pares, vencidas = sample_pairs()
    if n < 1 or not pares:
        raise SystemExit(f"nada que sortear: {len(pares)} par(es) `soportada` vigentes, --n {n}.")
    muestra = random.Random(semilla).sample(pares, min(n, len(pares)))
    lines = [f"# Cotejo humano de citas verificadas — {dt.date.today().isoformat()}", "",
             f"{len(muestra)} pares sorteados de {len(pares)} `soportada` vigentes "
             f"({vencidas} vencidos quedan afuera) · semilla `{semilla}`.", "",
             "Por cada par: abrí el PDF en el localizador y marcá si la fuente dice lo que dice la "
             "nota. Al terminar, anotá en `vault/wiki/log.md` cuántos se sostienen sobre cuántos, con "
             "fecha y semilla.", ""]
    for i, (nota, r, bloque) in enumerate(muestra, 1):
        slug = cfg.pdf_slug(cfg.note_stem(r.bibcode))
        pdf = f"`{cfg.PDFS / slug / (cfg.note_stem(r.bibcode) + '.pdf')}`" if slug else "sin PDF en disco"
        lines += [f"## {i}. {r.bibcode}", "", f"- Nota: `{nota.relative_to(cfg.WIKI)}`, línea {bloque.first_line}",
                  f"- PDF: {pdf}",
                  *([f"- Lo introduce: {' '.join(bloque.intro.split())}"] if bloque.intro else []),
                  f"- Afirmación: {' '.join(bloque.text.split())}",
                  f"- Evidencia que anotó el juez: {r.evidence or '—'}",
                  "- ¿Se sostiene?  [ ] sí  [ ] no  [ ] no se puede decidir — nota:", ""]
    out = cfg.ROOT / "outputs" / f"verify-sample-{dt.date.today().isoformat()}.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")  # noqa: vault-write — destino `outputs/`, scratch regenerable (#137)
    cfg.print_seguro(f"→ {out} · {len(muestra)} de {len(pares)} pares vigentes · semilla {semilla}")
    return 0


def main() -> int:
    cfg.stdout_tolerante()  # Tolera encoding no-UTF8 en argparse --help
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_seed = sub.add_parser("seed", help="armar el benchmark (pares reales + sembrados)")
    p_seed.add_argument("--max", type=int, default=DEFAULT_MAX,
                        help=f"máximo de pares reales (default {DEFAULT_MAX}; acota el costo LLM)")
    p_score = sub.add_parser("score", help="puntuar los veredictos del examen")
    p_score.add_argument("--modelo", default="",
                         help="qué modelo juzgó los pares (INV-75: el resultado se reporta atado a "
                              "su condición — corpus, modelo, fecha, muestra —, nunca como cifra "
                              "absoluta del framework). Sin él, el reporte dice «no declarado».")
    p_sample = sub.add_parser("sample", help="sortear pares `soportada` para cotejo HUMANO (#704)")
    p_sample.add_argument("--n", type=int, default=DEFAULT_MAX,
                          help=f"cuántos pares (default {DEFAULT_MAX})")
    p_sample.add_argument("--semilla", default=dt.date.today().isoformat(),
                          help="semilla del sorteo (default: la fecha de hoy)")
    args = ap.parse_args()
    if args.cmd == "sample":
        return cmd_sample(args.n, args.semilla)
    return cmd_seed(args.max) if args.cmd == "seed" else cmd_score(args.modelo)


if __name__ == "__main__":
    cfg.cli_exit(main)
