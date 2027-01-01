"""bench_verify: extracción de pares, siembra determinista por rotación, puntaje."""
import json
import re
import sys
from pathlib import Path

import pytest

import bench_verify as bv
import lib_blocks as lb
import lib_config as cfg
from conftest import mk_note


def seed_fulltext(toy_vault, *bibcodes):
    d = toy_vault.FULLTEXT / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    for b in bibcodes:
        (d / f"{b}.txt").write_text(f"texto legible del paper {b} " * 20, encoding="utf-8")


def seed_notes(toy_vault):
    mk_note(toy_vault.CONCEPTS / "methods", "nota-a", {"tags": ["methods"]},
            "La pendiente cromática medida es -2.6 según [[2020aaaA...1..1A]].\n"
            "- El período de rotación es 34 d [[2020bbbB...1..1B]].\n"
            # #697: los pares son los de `lb.note_pairs` — un blockquote QUE CITA es un par (#224);
            # el disclaimer de capa LLM no cita, y no entra
            "> disclaimer en blockquote, sin cita\n\n"
            "[[2020aaaA...1..1A]]\n"                       # link pelado: no es afirmación
            "```dataview\nTABLE [[2020bbbB...1..1B]]\n```\n"
            "Cita sin fulltext en el corpus [[1999cccC...1..1C]].\n"
            "\n## Verificación de citas (2026-01-01)\n"
            "| claim viejo | [[2020bbbB...1..1B]] | soportada | 9 | ... |\n")
    mk_note(toy_vault.QUERIES, "query-x", {"tags": ["query"]},
            "El índice CRX correlaciona con la actividad [[2020aaaA...1..1A]] y "
            "también lo reporta [[2020bbbB...1..1B]].\n")


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["bench_verify.py", *argv])
    return bv.main()


def leer_bench():
    """Examen + clave unidos, como el `bench.json` único de antes de D-55 — para los asserts que
    hablan de la SIEMBRA (qué se sembró, con qué rotación), que es ortogonal a la partición."""
    exam = json.loads(bv.exam_path().read_text(encoding="utf-8"))
    clave = json.loads(bv.key_path().read_text(encoding="utf-8"))
    # AUD-187: `note`/`line` salieron del examen (revelaban la etiqueta) y viven en `origen` de la
    # clave. El helper los vuelve a juntar para que los tests de SIEMBRA sigan mirando el par entero.
    pairs = [{**p, "label": clave["key"][p["id"]], **clave.get("origen", {}).get(p["id"], {})}
             for p in exam["pairs"]]
    return {**clave, "pairs": pairs}


# ── seed ─────────────────────────────────────────────────────────────────────

def test_seed_extrae_siembra_y_es_determinista(toy_vault, monkeypatch):
    # @inv INV-74
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B")
    seed_notes(toy_vault)
    assert run(monkeypatch, "seed") == 0
    first = bv.exam_path().read_text(encoding="utf-8")
    data = leer_bench()
    real = [p for p in data["pairs"] if p["label"] == "real"]
    sown = [p for p in data["pairs"] if p["label"] == "sembrada"]
    # 4 pares reales: 2 de nota-a + 2 de query-x (una afirmación con dos citas = dos pares);
    # ni el blockquote, ni el link pelado, ni el dataview, ni el bloque de verificación,
    # ni la cita sin fulltext.
    assert data["n_real"] == 4 and len(real) == 4
    claims = "\n".join(p["claim"] for p in real)
    assert "pendiente cromática" in claims and "CRX" in claims
    assert "disclaimer" not in claims and "claim viejo" not in claims
    assert all(p["bibcode"] != "1999cccC...1..1C" for p in real)
    # sembradas: sólo las afirmaciones de nota-a (las de query-x citan A y B a la vez → cubren
    # todo el pool, no admiten cruce FALSO); bibcode rotado ∉ los citados por esa afirmación.
    assert len(sown) == 2
    assert all(s["note"] == "nota-a" for s in sown)
    cited_by_line = {}
    for p in real:
        cited_by_line.setdefault((p["note"], p["line"]), set()).add(p["bibcode"])
    for s in sown:
        assert s["bibcode"] not in cited_by_line[(s["note"], s["line"])]
        assert s["fuente"].endswith(f"{s['bibcode']}.txt")
        assert s["verdict"] is None
    # determinista byte a byte — los DOS archivos (D-55)
    clave_1 = bv.key_path().read_text(encoding="utf-8")
    run(monkeypatch, "seed")
    assert bv.exam_path().read_text(encoding="utf-8") == first
    assert bv.key_path().read_text(encoding="utf-8") == clave_1


def test_seed_rotacion_nunca_el_original(toy_vault, monkeypatch):
    ft = {"2020aaaA...1..1A": "a.txt", "2020bbbB...1..1B": "b.txt", "2020cccC...1..1C": "c.txt"}
    real = [{"note": "n", "line": 1, "claim": f"afirmación {b}", "bibcode": b, "fuente": ft[b]}
            for b in ft]
    for s, r in zip(bv.seed_pairs(real, ft), real):
        assert s["bibcode"] != r["bibcode"]


def test_seed_rotacion_prefiere_cross_nota(toy_vault, monkeypatch):
    """Issue #20: el cruce prefiere un bibcode que la nota de origen NO cita en ningún
    bloque (menos soporte casual); el hermano de la misma nota queda como último recurso."""
    ft = {"2020aaaA...1..1A": "a.txt", "2020bbbB...1..1B": "b.txt", "2020cccC...1..1C": "c.txt"}
    real = [
        {"note": "n1", "line": 1, "claim": "afirmación uno", "bibcode": "2020aaaA...1..1A",
         "fuente": "a.txt"},
        {"note": "n1", "line": 5, "claim": "afirmación dos", "bibcode": "2020bbbB...1..1B",
         "fuente": "b.txt"},
        {"note": "n2", "line": 1, "claim": "afirmación tres", "bibcode": "2020cccC...1..1C",
         "fuente": "c.txt"},
    ]
    by = {(s["note"], s["line"]): s["bibcode"] for s in bv.seed_pairs(real, ft)}
    # n1 cita A y B → ambos claims cruzan a C (cross-nota), nunca al hermano de la misma nota
    assert by[("n1", 1)] == "2020cccC...1..1C"
    assert by[("n1", 5)] == "2020cccC...1..1C"
    # n2 sólo cita C → cruza a cualquiera de los externos
    assert by[("n2", 1)] in ("2020aaaA...1..1A", "2020bbbB...1..1B")


def test_seed_rotacion_fallback_intra_nota(toy_vault, monkeypatch):
    """Si la nota cita todo el pool no hay candidato cross-nota: fallback histórico —
    excluir sólo los bibcodes del bloque."""
    ft = {"2020aaaA...1..1A": "a.txt", "2020bbbB...1..1B": "b.txt"}
    real = [
        {"note": "n", "line": 1, "claim": "uno", "bibcode": "2020aaaA...1..1A", "fuente": "a.txt"},
        {"note": "n", "line": 5, "claim": "dos", "bibcode": "2020bbbB...1..1B", "fuente": "b.txt"},
    ]
    sown = bv.seed_pairs(real, ft)
    assert {(s["line"], s["bibcode"]) for s in sown} == \
        {(1, "2020bbbB...1..1B"), (5, "2020aaaA...1..1A")}


def test_seed_sin_material_sale_amigable(toy_vault, monkeypatch):
    with pytest.raises(SystemExit, match="bóveda ya poblada"):
        run(monkeypatch, "seed")
    # con pares pero un solo bibcode no hay cruce posible
    seed_fulltext(toy_vault, "2020aaaA...1..1A")
    mk_note(toy_vault.QUERIES, "q", {"tags": ["query"]},
            "Una única afirmación citada acá [[2020aaaA...1..1A]].\n")
    with pytest.raises(SystemExit, match="≥2 bibcodes"):
        run(monkeypatch, "seed")


def test_seed_max_acota(toy_vault, monkeypatch):
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B")
    seed_notes(toy_vault)
    run(monkeypatch, "seed", "--max", "2")
    data = leer_bench()
    assert data["n_real"] == 2 and data["n_seeded"] == 2


def test_seed_bloques_une_hardwrap_y_protege_rotacion(toy_vault, monkeypatch):
    """Issue #19: un bullet hard-wrapped es UN claim (sin fragmentos que mezclen cláusulas de
    citas vecinas) y la rotación excluye TODOS los bibcodes citados en el bloque."""
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B", "2020cccC...1..1C")
    mk_note(toy_vault.CONCEPTS / "methods", "nota-w", {"tags": ["methods"]},
            "- **Realización:** [[2020aaaA...1..1A]] (tau Ceti, régimen sub-m/s)\n"
            "  y [[2020bbbB...1..1B]] (AU Mic, GP dependiente de lambda).\n"
            "\n"
            "Otra afirmación suelta que cita a [[2020cccC...1..1C]] con contenido propio.\n"
            "| fila de tabla con valor 34 d | [[2020cccC...1..1C]] |\n")
    run(monkeypatch, "seed")
    data = leer_bench()
    real = [p for p in data["pairs"] if p["label"] == "real"]
    bloque = [p for p in real if p["bibcode"] in ("2020aaaA...1..1A", "2020bbbB...1..1B")]
    assert len(bloque) == 2
    for p in bloque:
        # las dos mitades hard-wrapped quedaron unidas en el mismo claim/bloque
        assert "sub-m/s" in p["claim"] and "AU Mic" in p["claim"]
        assert p["line"] == bloque[0]["line"]
    # la fila de tabla es su propio claim atómico (no se pegó al párrafo)
    tabla = [p for p in real if "fila de tabla" in p["claim"]]
    assert len(tabla) == 1 and "Otra afirmación" not in tabla[0]["claim"]
    # rotación: para el bloque que cita A y B, el único cruce falso posible es C
    for s in (p for p in data["pairs"] if p["label"] == "sembrada"):
        if s["line"] == bloque[0]["line"]:
            assert s["bibcode"] == "2020cccC...1..1C"


def test_claim_for_bibcode_recorta_a_la_clausula_con_la_cita():
    """Issue #22: el claim se recorta a la oración que porta ESA cita, con la etiqueta del
    bullet de sujeto; las cláusulas de encuadre y las de otras citas quedan afuera."""
    bloque = ("**Etiqueta del bullet:** cláusula de encuadre sin cita ninguna. "
              "[[2020aaaA...1..1A]] aporta el dato distintivo de 1.4 unidades. "
              "Otra cosa la reporta [[2020bbbB...1..1B]] con su propio detalle.")
    a = bv.claim_for_bibcode(bloque, "2020aaaA...1..1A")
    assert a.startswith("**Etiqueta del bullet:**")
    assert "dato distintivo" in a
    assert "encuadre" not in a and "propio detalle" not in a
    b = bv.claim_for_bibcode(bloque, "2020bbbB...1..1B")
    assert "propio detalle" in b and "dato distintivo" not in b


def test_claim_for_bibcode_no_parte_decimales_ni_abreviaturas():
    """El corte de oración exige mayúscula después del punto: '1.4' y 'p. ej.' quedan enteros."""
    bloque = "**L:** el valor es 1.4 m/s (p. ej. en el caso típico) según [[2020aaaA...1..1A]]."
    out = bv.claim_for_bibcode(bloque, "2020aaaA...1..1A")
    assert "1.4 m/s" in out and "p. ej." in out


def test_claim_for_bibcode_fallback_bloque_entero():
    """Sin corte posible (una sola oración, o la cita no cae en ninguna) → bloque completo."""
    unica = "Una sola oración que cita [[2020aaaA...1..1A]] y nada más."
    assert bv.claim_for_bibcode(unica, "2020aaaA...1..1A") == unica
    dos = "Primera oración con [[2020aaaA...1..1A]]. Segunda oración sin citas."
    assert bv.claim_for_bibcode(dos, "2020cccC...1..1C") == dos


def test_seed_usa_claim_recortado_por_cita(toy_vault, monkeypatch):
    """De punta a punta: dos citas en un bloque → cada par lleva SU cláusula, no el bloque."""
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B", "2020cccC...1..1C")
    mk_note(toy_vault.CONCEPTS / "methods", "nota-c", {"tags": ["methods"]},
            "- **Tema:** encuadre general sin ninguna cita adjunta. "
            "El primero mide la pendiente cromática [[2020aaaA...1..1A]]. "
            "El segundo mide el período de rotación [[2020bbbB...1..1B]].\n")
    mk_note(toy_vault.QUERIES, "nota-d", {"tags": ["query"]},   # pool: 3er bibcode para el cruce
            "Una afirmación aparte con su propia cita [[2020cccC...1..1C]].\n")
    run(monkeypatch, "seed")
    data = leer_bench()
    real = {p["bibcode"]: p["claim"] for p in data["pairs"]
            if p["label"] == "real" and p["note"] == "nota-c"}
    assert "pendiente cromática" in real["2020aaaA...1..1A"]
    assert "período de rotación" not in real["2020aaaA...1..1A"]
    assert "período de rotación" in real["2020bbbB...1..1B"]
    assert all("encuadre general" not in c for c in real.values())
    assert all(c.startswith("**Tema:**") for c in real.values())   # el sujeto se conserva


def test_seed_claims_ciegos_sin_wikilinks(toy_vault, monkeypatch):
    """Issue #18: el claim se guarda CEGADO (sin [[wikilinks]]) — con el bibcode original
    inline, una sembrada se caza por mismatch de strings sin leer el paper."""
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B")
    seed_notes(toy_vault)
    run(monkeypatch, "seed")
    data = leer_bench()
    assert data["pairs"], "el toy vault debe producir pares"
    for p in data["pairs"]:
        assert "[[" not in p["claim"] and "]]" not in p["claim"]
        assert "  " not in p["claim"]                 # espacios colapsados
    # el contenido fáctico sobrevive al cegado
    claims = "\n".join(p["claim"] for p in data["pairs"])
    assert "pendiente cromática" in claims and "CRX" in claims


# ── score ────────────────────────────────────────────────────────────────────

def write_bench(pairs):
    """Siembra un examen + su clave a mano (D-55: son dos archivos)."""
    bv.bench_dir().mkdir(parents=True, exist_ok=True)
    exam = {"n_pairs": len(pairs),
            "pairs": [{k: v for k, v in p.items() if k != "label"} for p in pairs]}
    clave = {"n_real": sum(1 for p in pairs if p["label"] == "real"),
             "n_seeded": sum(1 for p in pairs if p["label"] == "sembrada"),
             "key": {p["id"]: p["label"] for p in pairs}}
    bv.exam_path().write_text(json.dumps(exam), encoding="utf-8")
    bv.key_path().write_text(json.dumps(clave), encoding="utf-8")


def pair(pid, label, verdict, bib="2020aaaA...1..1A"):
    return {"id": pid, "label": label, "note": "n", "line": 1, "claim": "c",
            "bibcode": bib, "fuente": "x.txt", "verdict": verdict}


def test_score_metricas(toy_vault, monkeypatch, capsys):
    # @inv INV-75
    write_bench([pair("r000", "real", "soportada"),
                 pair("r001", "real", "no-soportada"),       # real caída → sospechosa
                 pair("s000", "sembrada", "no-soportada"),   # cazada
                 pair("s001", "sembrada", "soportada")])     # se le pasó
    assert run(monkeypatch, "score") == 0
    out = capsys.readouterr().out
    assert "1/2 (50%)" in out                       # recall de sembradas
    assert "Sembradas que PASARON" in out and "s001" in out
    assert "Reales caídas" in out and "r001" in out
    # `assert path.glob(...)` es SIEMPRE verdadero (un generador es truthy): el assert que
    # había acá no probaba nada. Hay que materializarlo y además mirar el contenido —
    # INV-75 pide que la cifra viaje con su condición, no suelta.
    reportes = sorted((cfg.ROOT / "outputs").glob("verify-bench-*.md"))
    assert len(reportes) == 1, f"el score tiene que dejar su reporte: {reportes}"
    cuerpo = reportes[0].read_text(encoding="utf-8")
    # `"4"` a secas lo satisfacía cualquier 4 del reporte, **incluida la fecha del encabezado**:
    # rompiendo el conteo, el test fallaba hoy y pasaba con la fecha congelada en 2026-08-24
    # (frente F, 2026-08-28). El n de la muestra va con su unidad.
    assert "50%" in cuerpo and "4 pares" in cuerpo, "el reporte lleva el recall y el n de la muestra"


def test_score_incompleto_rc1(toy_vault, monkeypatch, capsys):
    write_bench([pair("r000", "real", None), pair("s000", "sembrada", "vaya-uno-a-saber")])
    assert run(monkeypatch, "score") == 1
    assert "sin veredicto válido" in capsys.readouterr().out


def test_score_sin_bench(toy_vault, monkeypatch):
    with pytest.raises(SystemExit, match="seed"):
        run(monkeypatch, "score")


# ── D-55 · examen y clave son dos archivos ───────────────────────────────────

def test_exam_no_contiene_la_clave(toy_vault, monkeypatch):
    """D-55 / INV-74. Ningún campo del examen delata el sembrado: ni `label`, ni el prefijo `r`/`s`
    del `id`, ni los conteos por clase (`n_seeded: 8` sobre 20 pares ya dice cuántas buscar).
    Antes de esto la ceguera la sostenía una instrucción del skill —"NUNCA mostrarle bench.json"—:
    una medición del propio error que depende de que nadie mire el archivo de al lado no mide."""
    # @inv INV-74
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B")
    seed_notes(toy_vault)
    assert run(monkeypatch, "seed") == 0
    crudo = bv.exam_path().read_text(encoding="utf-8")
    assert "sembrada" not in crudo and "label" not in crudo
    assert "n_seeded" not in crudo and "n_real" not in crudo
    # AUD-187 / INV-74 — `note`/`line` tampoco. Un par sembrado es la afirmación de una nota con el
    # bibcode ROTADO: abrir esa nota en esa línea muestra a quién cita de verdad y la etiqueta queda
    # a la vista. La ceguera de D-55 es por construcción, no por instrucción.
    assert '"note"' not in crudo and '"line"' not in crudo
    exam = json.loads(crudo)
    ids = [p["id"] for p in exam["pairs"]]
    assert len(set(ids)) == len(ids), "los ids tienen que seguir siendo únicos"
    assert all(re.fullmatch(r"p\d{3}", i) for i in ids), f"ids que codifican la clase: {ids}"
    # la clave sí tiene todo, y sólo la lee `score`
    clave = json.loads(bv.key_path().read_text(encoding="utf-8"))
    assert set(clave["key"]) == set(ids) and "sembrada" in clave["key"].values()


def test_score_cruza_examen_y_clave(toy_vault, monkeypatch, capsys):
    """El veredicto vive en el examen y la etiqueta en la clave: `score` los une por `id`."""
    write_bench([pair("p000", "real", "soportada"),
                 pair("p001", "real", "no-soportada"),
                 pair("p002", "sembrada", "no-soportada"),
                 pair("p003", "sembrada", "soportada")])
    assert run(monkeypatch, "score") == 0
    out = capsys.readouterr().out
    assert "1/2 (50%)" in out and "p003" in out and "p001" in out


def test_score_rechaza_examen_y_clave_de_corridas_distintas(toy_vault, monkeypatch):
    """Un examen re-sembrado con una clave vieja produciría un recall inventado sobre pares que
    nadie etiquetó. Se frena nombrando los ids huérfanos, no se puntúa a medias."""
    write_bench([pair("p000", "real", "soportada")])
    exam = json.loads(bv.exam_path().read_text(encoding="utf-8"))
    exam["pairs"].append({**pair("p999", "real", "soportada")})
    exam["pairs"][-1].pop("label")
    bv.exam_path().write_text(json.dumps(exam), encoding="utf-8")
    with pytest.raises(SystemExit, match="p999"):
        run(monkeypatch, "score")


def test_el_benchmark_no_toca_el_vault(toy_vault, monkeypatch):
    """INV-73 (P0) — el material sintético **nunca** llega a `vault/`: las citas falsas no son
    bibliografía (regla #0), y una sembrada que se filtrara al vault sería una afirmación
    deliberadamente mal atribuida viviendo entre las verdaderas.

    Estaba declarado *garantizado y medido* en el contrato con **cero marcas** en el mapa, y el
    ratchet admitía que el aislamiento lo daba la fixture `toy_vault` y no una aserción — o sea que
    la propiedad la sostenía el andamiaje del test, no el código. Acá se assertea: hash del árbol
    de `vault/` antes y después de `seed`.  @inv INV-73"""
    import hashlib
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B")
    seed_notes(toy_vault)

    def hash_vault():
        h = hashlib.sha256()
        for f in sorted(toy_vault.VAULT.rglob("*")):
            if f.is_file():
                h.update(str(f.relative_to(toy_vault.VAULT)).encode())
                h.update(f.read_bytes())
        return h.hexdigest()

    antes = hash_vault()
    assert run(monkeypatch, "seed") == 0
    assert hash_vault() == antes, "el benchmark escribió en vault/ — frontera dura rota"
    assert bv.exam_path().exists() and bv.key_path().exists(), "y sí escribió en build/"
    assert bv.bench_dir().resolve().is_relative_to((cfg.ROOT / "build").resolve())


def test_el_reporte_declara_su_condicion(toy_vault, monkeypatch, capsys):
    """AUD-188 / INV-75 — el número se reporta ATADO A SU CONDICIÓN, nunca como cifra absoluta del
    framework.

    La fecha y el tamaño de muestra ya estaban; el **modelo** —la variable que más lo mueve— no, y
    el corpus tampoco se nombraba. El modelo lo declara quien corrió el fan-out (el script no puede
    saberlo) y, sin declararlo, el reporte dice «no declarado»: un número sin su condición no se
    puede comparar con otro.  @inv INV-75"""
    write_bench([pair("p000", "real", "soportada"), pair("p001", "sembrada", "no-soportada")])
    run(monkeypatch, "score")
    out = capsys.readouterr().out
    assert "Condición de esta medición" in out
    assert "modelo: **no declarado**" in out

    run(monkeypatch, "score", "--modelo", "claude-opus-5")
    out = capsys.readouterr().out
    assert "modelo: `claude-opus-5`" in out and "muestra: 2 pares" in out


def test_la_poblacion_del_benchmark_incluye_las_fichas(toy_vault):
    """AUD-188 — `stars/` faltaba, y es donde el contrato pone el estándar de autosuficiencia y
    donde más `[[bibcode]]` se acumulan: el benchmark medía al verificador sobre una población que
    excluía justo el tipo de nota que más verifica."""
    bib = "2020aaaA...1..1A"
    (cfg.FULLTEXT / "test_star").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "test_star" / f"{bib}.txt").write_text("texto del paper", encoding="utf-8")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            f"## Resumen\n\nEl período de rotación es de 34 días según [[{bib}]].\n")
    pares = bv.extract_pairs(20)
    assert any(p["note"] == "test_star" for p in pares), "las fichas quedaron fuera de la población"


def test_origen_arma_el_localizador_desde_la_CLAVE(toy_vault):
    """AUD-187 dejó `note`/`line` fuera del examen (revelaban la etiqueta) y los mandó a `key.json`;
    `_origen` es lo que el reporte usa para volver a nombrar la caída.

    Sin test, romperlo dejaba el reporte de sembradas-que-pasaron señalando `?:L?` sobre pares que
    sí se pueden ubicar — el reporte sigue saliendo, así que el fallo es mudo."""
    origen = {"p000": {"note": "tau_ceti", "line": 412}}
    assert bv._origen(origen, {"id": "p000"}) == "tau_ceti:L412"
    # sin entrada NO se inventa una: `?` dice que no consta, que es distinto de una nota llamada así
    assert bv._origen(origen, {"id": "p999"}) == "?:L?"
    assert bv._origen({}, {"id": "p000"}) == "?:L?"


def test_AUD509_claim_for_bibcode_no_toma_un_bibcode_que_lo_EXTIENDE():
    """AUD-509 — `[[2011Naika]]` no es una cita de `2011Naik`: la cláusula se elige por el wikilink
    entero (`cfg.wikilink_re`), no por prefijo."""
    bloque = "Primera frase con [[2011Naika]] como fuente. Segunda frase con [[2011Naik]] propia."
    assert bv.claim_for_bibcode(bloque, "2011Naik") == "Segunda frase con [[2011Naik]] propia."


# ── #697 · el bench usa las reglas del verificador, no copias (INV-154) ─────────────────────────

def test_697_la_fila_estampada_no_es_un_par_del_bench(toy_vault):
    """#697 (#635/#640) — los pares del bench son los de `lb.note_pairs`, los mismos que juzga
    `verify-citations`: una fila de la tabla estampada `## Papers` no es una afirmación y no entra
    al examen como «par real».  @inv INV-170"""
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2021bbbB...1..1B")
    mk_note(cfg.STARS, "test_star", {"tags": ["star"], "name": "Estrella Test"},
            "## Síntesis\n\nEl período de rotación es de 34 días [[2020aaaA...1..1A]].\n\n"
            "## Papers\n\n| Bibcode | Año | Relevancia | Origen | Estado |\n|---|---|---|---|---|\n"
            "| [[2021bbbB...1..1B]] | 2021 | high | query | sin extraer |\n")
    assert [p["bibcode"] for p in bv.extract_pairs(20)] == ["2020aaaA...1..1A"]


def test_697_no_verificable_no_es_veredicto_valido_del_bench(toy_vault, monkeypatch, capsys):
    """#697 (AUD-480) — todo par del bench tiene `.txt`, así que el juez emite `VERDICTS_FANOUT`:
    `no verificable por extracción` sobre una fuente con archivo es otro significado y la barrera lo
    rechaza; el bench lo contaba en el denominador del recall."""
    write_bench([pair("r000", "real", "soportada"),
                 pair("s000", "sembrada", "no verificable por extracción")])
    assert run(monkeypatch, "score") == 1
    assert "sin veredicto válido" in capsys.readouterr().out


def test_697_source_map_resuelve_como_txt_slug(toy_vault):
    """#697 (#405) — con el `.txt` bajo `ica` e `ica-ruido`, el bench apunta a la copia que resuelve
    `cfg.txt_slug` (`ica`), no a la primera por orden de STRING (`ica-ruido/` < `ica/`)."""
    for slug in ("ica", "ica-ruido"):
        (cfg.FULLTEXT / slug).mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / slug / "2020X.txt").write_text("x", encoding="utf-8")
    assert Path(bv.source_map()["2020X"]).parent.name == cfg.txt_slug("2020X") == "ica"


def test_704_sample_sortea_soportadas_vigentes_y_repite_con_la_semilla(toy_vault, monkeypatch, capsys):
    """#704 — sólo entra la fila `soportada` cuyo bloque sigue en la nota; misma semilla, mismo sorteo."""
    mk_note(toy_vault.CONCEPTS / "methods", "nota-a", {"tags": ["methods"]},
                   "La pendiente es -2.6 (p. 3) [[2020aaaA...1..1A]].\n\n"
                   "El período es 34 d (p. 4) [[2020bbbB...1..1B]].\n")
    nota = cfg.CONCEPTS / "methods" / "nota-a.md"
    a, b = lb.pairs_of(nota.read_text(encoding="utf-8"))
    def fila(n, bib, verdict, ancla):
        return lb.Row(str(n), "x", bib, verdict, ancla, "0123456789", source_kind="pdf",
                      evidence="«slope -2.6» (p. 3)")
    filas = [fila(1, a.bibcode, "soportada", a.anchor), fila(2, b.bibcode, "no-soportada", b.anchor),
             fila(3, a.bibcode, "soportada", "ffffffffff")]
    cfg.verif_sidecar(nota).write_text(
        lb.render_verif_sidecar(nota, lb.render_verif_table(filas)), encoding="utf-8")
    nota.write_text(nota.read_text(encoding="utf-8")
                    + "\nSegún la Tabla 2 (p. 5) [[2020cccC...1..1C]]:\n\n- f: P = 636 d\n", encoding="utf-8")
    item, = [p for p in lb.pairs_of(nota.read_text(encoding="utf-8")) if "636" in p.block.text]
    filas.append(fila(4, item.bibcode, "soportada", item.anchor))
    cfg.verif_sidecar(nota).write_text(
        lb.render_verif_sidecar(nota, lb.render_verif_table(filas)), encoding="utf-8")
    pares, vencidas = bv.sample_pairs()
    assert [r.n for _, r, _ in pares] == ["1", "4"] and vencidas == 1
    assert run(monkeypatch, "sample", "--n", "5", "--semilla", "s") == 0
    out, = (cfg.ROOT / "outputs").glob("verify-sample-*.md")
    texto = out.read_text(encoding="utf-8")
    assert "La pendiente es -2.6" in texto and "slope -2.6" in texto and "semilla `s`" in texto
    assert "Lo introduce: Según la Tabla 2" in texto, "el ítem no dice de qué fuente es"
    assert "docs/mediciones" not in texto, "en una instancia es framework y no se edita"
    assert run(monkeypatch, "sample", "--n", "5", "--semilla", "s") == 0
    assert out.read_text(encoding="utf-8") == texto
    with pytest.raises(SystemExit):
        run(monkeypatch, "sample", "--n", "0")


def test_722_el_examen_entrega_el_PDF_y_el_txt_solo_si_no_hay(toy_vault):
    # @inv INV-74
    """#722 — the exam handed the `.txt`, which the real protocol forbids as a source: it measured
    another process. A pointer is refused before paying the readings."""
    seed_fulltext(toy_vault, "2020aaaA...1..1A", "2020bbbB...1..1B")
    d = toy_vault.PDFS / "s"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020aaaA...1..1A.pdf").write_bytes(b"%PDF-1.4")
    m = bv.source_map()
    assert m["2020aaaA...1..1A"].endswith("2020aaaA...1..1A.pdf")
    assert m["2020bbbB...1..1B"].endswith("2020bbbB...1..1B.txt")
    (d / "2020aaaA...1..1A.pdf").write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:"
                                             + b"ab" * 32 + b"\nsize 9\n")
    mk_note(toy_vault.CONCEPTS / "methods", "c", {"tags": ["methods"]},
            "La primera afirmación larga [[2020aaaA...1..1A]].\n\nLa segunda afirmación larga "
            "[[2020bbbB...1..1B]].\n")
    with pytest.raises(SystemExit, match="git lfs pull"):
        bv.cmd_seed(5)
    assert not bv.exam_path().exists()
