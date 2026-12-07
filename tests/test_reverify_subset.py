"""#282 / #257 — el emisor del subconjunto de re-verificación y del re-anclaje."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import reverify_subset as rs   # noqa: E402


NOTA = """---
tags: [star]
---

# X

## Resumen

La amplitud rotacional vale cero coma cincuenta metros por segundo [[2020aaa...1..1A]].

Ninguna fuente aplica separación ciega de componentes independientes [[2021bbb...2..2B]].

## Verificación de citas (2020-01-01)

2 pares; 2 soportadas / 0 no-soportadas / 0 contradicen (resueltas) / 0 no verificables — 0 con condición declarada.

| # | Afirmación (extracto) | Fuente | Veredicto | Evidencia | Ancla | Hash fuente | Condición |
|---|---|---|---|---|---|---|---|
| 1 | La amplitud rotacional vale cero coma cincuenta metros por segundo | [[2020aaa...1..1A]] | soportada | «…» (p. 5) | {a1} | pdf:bbbbbbbbbb |  |
| 2 | Ninguna fuente aplica separación ciega de componentes independientes | [[2021bbb...2..2B]] | soportada | «…» (p. 7) | {a2} | pdf:cccccccccc |  |
"""


def _nota_con_anclas() -> str:
    """La nota de arriba con las anclas REALES de sus dos pares.

    Se calculan con el mismo código que después las compara, que es el punto de D-4: las anclas no
    se escriben a ojo."""
    import lib_blocks as lb
    base = NOTA.replace("{a1}", "0" * 10).replace("{a2}", "1" * 10)
    a1, a2 = [p.anchor for p in lb.pairs_of(base)]
    return NOTA.replace("{a1}", a1).replace("{a2}", a2)


def _en_disco(tmp_path, texto=None) -> Path:
    """La nota en disco, con su tabla ya en el hermano `<nota>.verif.md` (#344).

    Con las mismas primitivas de `lib_blocks` que usa el escritor (`conftest`, #624)."""
    from conftest import move_verif_table_to_sidecar
    nota = tmp_path / "n.md"
    nota.write_text(texto if texto is not None else _nota_con_anclas(), encoding="utf-8")
    return move_verif_table_to_sidecar(nota)


def _clasificar(tmp_path, texto=None) -> dict:
    """`classify` sobre la nota en disco: las filas salen del hermano (#344)."""
    nota = _en_disco(tmp_path, texto)
    return rs.classify(nota, nota.read_text(encoding="utf-8"))


def test_classify_reparte_los_tres_baldes_con_la_nota_intacta(tmp_path):
    """Sin tocar nada, los dos pares son re-anclables por ancla idéntica y no hay nada que hacer."""
    r = _clasificar(tmp_path)
    assert r["sin_bloque"] is False
    assert len(r["asignado"]) == 2 and r["sin_fila"] == [] and r["huerfanas"] == []


def test_classify_manda_al_subconjunto_la_afirmacion_que_cambio(tmp_path):
    """La otra mitad: si la corrección cambió lo que la afirmación dice, el par va a re-verificar y
    su fila queda huérfana. Es la distinción que #282 existe para hacer."""
    # ⚠ sólo en el CUERPO: la misma cadena vive en la celda `Afirmación` de la fila, y pisarla
    # también haría que la fila «siga hablando» del texto nuevo — el test dejaría de probar nada.
    texto = _nota_con_anclas().replace(
        "Ninguna fuente aplica separación ciega de componentes independientes",
        "El período orbital resulta francamente incompatible con la solución publicada", 1)
    r = _clasificar(tmp_path, texto)
    assert len(r["sin_fila"]) == 1 and r["sin_fila"][0].bibcode == "2021bbb...2..2B"
    assert len(r["huerfanas"]) == 1 and r["huerfanas"][0].bibcode == "2021bbb...2..2B"
    assert len(r["asignado"]) == 1, "el par que no se tocó perdió su fila"


def test_classify_sin_bloque_no_devuelve_un_cero_inventado(tmp_path):
    """D-43: una nota sin bloque evaluable **no** es «cero pares vencidos». Todo va al subconjunto y
    se declara, porque un `(0)` que nadie midió se lee como veredicto."""
    texto = _nota_con_anclas().split("## Verificación de citas")[0]
    r = _clasificar(tmp_path, texto)
    assert r["sin_bloque"] is True
    assert len(r["sin_fila"]) == len(r["pares"]) == 2 and r["asignado"] == {}


def test_by_source_agrupa_por_bibcode(tmp_path):
    """El fan-out es **un agente por fuente** (#100): el agrupamiento es lo que lo hace posible."""
    r = _clasificar(tmp_path, _nota_con_anclas().split("## Verificación de citas")[0])
    grupos = rs._by_source(r["sin_fila"])
    assert sorted(grupos) == ["2020aaa...1..1A", "2021bbb...2..2B"]
    assert all(len(v) == 1 for v in grupos.values())


def test_main_escribe_el_json_agrupado_y_no_toca_la_nota(tmp_path, monkeypatch, capsys):
    """El contrato del CLI: reporta, escribe el JSON si se lo piden, y **no toca la nota**."""
    nota = _en_disco(tmp_path, _nota_con_anclas().split("## Verificación de citas")[0])
    antes = nota.read_text(encoding="utf-8")
    salida = tmp_path / "sub.json"
    monkeypatch.setattr(sys, "argv", ["reverify_subset.py", str(nota), "--json", str(salida)])
    assert rs.main() == 0
    datos = json.loads(salida.read_text(encoding="utf-8"))
    sub = datos["re_verificar"]
    assert sorted(sub) == ["2020aaa...1..1A", "2021bbb...2..2B"]
    assert "ancla" in sub["2020aaa...1..1A"][0] and "texto" in sub["2020aaa...1..1A"][0]
    assert nota.read_text(encoding="utf-8") == antes, "el emisor tocó la nota"
    assert "sin tabla de verificación evaluable" in capsys.readouterr().out


# ── #285 · el re-anclaje que se proponía y no se emitía ──────────────────────────────────────────


def test_el_json_emite_las_TRES_listas_no_una(tmp_path, monkeypatch):
    """#285 — `--json` escribía **sólo** el subconjunto a re-verificar, así que el grupo más grande
    —y el único donde un error transfiere un veredicto al par equivocado— se aceptaba a ciegas."""
    nota = _en_disco(tmp_path)
    salida = tmp_path / "sub.json"
    monkeypatch.setattr(sys, "argv", ["reverify_subset.py", str(nota), "--json", str(salida)])
    assert rs.main() == 0
    datos = json.loads(salida.read_text(encoding="utf-8"))
    assert sorted(datos) == ["huerfanas", "nota", "re_anclaje", "re_verificar"]
    assert len(datos["re_anclaje"]) == 2, "el emparejamiento propuesto no se emitió"
    uno = datos["re_anclaje"][0]
    for clave in ("fila", "bibcode", "score", "ancla_vieja", "ancla_nueva", "veredicto", "extracto"):
        assert clave in uno, clave
    assert uno["score"] == 1.0, "el par intacto se empareja por ancla idéntica"


def test_la_banda_de_revision_lista_el_re_anclaje_flojo(tmp_path, monkeypatch, capsys):
    """La banda de #285: lo que entra por cobertura baja sale listado para revisar A MANO, con su
    score y las dos puntas. Medido: 2 de 86 propuestas eran a la fila equivocada, las dos apenas
    sobre el umbral y las dos **dentro del mismo bibcode** (donde la guarda de bibcode no ve nada)."""
    # se reescribe el CUERPO de un par: la fila sigue hablando de lo mismo pero sólo a medias
    texto = _nota_con_anclas().replace(
        "La amplitud rotacional vale cero coma cincuenta metros por segundo [[2020aaa...1..1A]].",
        "La amplitud rotacional vale cero coma cincuenta según el instrumento [[2020aaa...1..1A]].", 1)
    nota = _en_disco(tmp_path, texto)
    monkeypatch.setattr(sys, "argv", ["reverify_subset.py", str(nota)])
    assert rs.main() == 0
    out = capsys.readouterr().out
    assert "REVISAR A MANO" in out, out
    assert "0.75 · fila 1" in out and "2020aaa...1..1A" in out


@pytest.mark.parametrize("flag", ["--umbral", "--banda"])
def test_673_la_particion_reportada_es_la_que_se_aplica(tmp_path, monkeypatch, flag):
    # @inv INV-169
    """#673 — `--umbral` imprimía una partición que ni `write_verif_sidecar --reanclar` ni la
    ronda acotada aplican (los dos usan el default de `match_rows_to_pairs`): el reporte no era lo
    que se escribe. El umbral y la banda son uno solo; la perilla ya no existe y se rehúsa."""
    nota = _en_disco(tmp_path)
    monkeypatch.setattr(sys, "argv", ["reverify_subset.py", str(nota), flag, "0.30"])
    with pytest.raises(SystemExit) as e:
        rs.main()
    assert e.value.code == 2


def test_la_banda_no_marca_el_re_anclaje_por_ancla_identica(tmp_path, monkeypatch, capsys):
    """La otra dirección: un par que nadie tocó tiene score 1,0 y no puede caer en la banda — si
    cayera, la banda sería ruido sobre la nota entera y se dejaría de mirar."""
    nota = _en_disco(tmp_path)
    monkeypatch.setattr(sys, "argv", ["reverify_subset.py", str(nota)])
    assert rs.main() == 0
    assert "REVISAR A MANO" not in capsys.readouterr().out


def test_reanchor_list_ordena_por_score_ascendente(tmp_path):
    """Lo dudoso primero: es lo que se revisa."""
    r = _clasificar(tmp_path)
    lista = rs.reanchor_list(r)
    assert [x["score"] for x in lista] == sorted(x["score"] for x in lista)


def test_main_rehusa_sobre_una_nota_que_no_existe(tmp_path, monkeypatch):
    """Un subconjunto vacío sobre una nota inexistente se leería como «no hay nada que
    re-verificar»: el falso limpio de D-43. Se rehúsa con rc 2."""
    monkeypatch.setattr(sys, "argv", ["reverify_subset.py", str(tmp_path / "no.md")])
    assert rs.main() == 2


# ── #539 · la fila que exigía acción NO se re-ancla por parecido ─────────────────────────────────

_CLAUSULA = ("Ninguna fuente aplica separación ciega de componentes independientes",
             "Ninguna fuente aplica separación ciega de componentes independientes sobre espectros "
             "ya corregidos")


def _corregida(celda_veredicto="soportada", celda_condicion=""):
    """La nota con la fila 2 en el estado dado y su bloque corregido agregándole una cláusula:
    cobertura del extracto 1,0 —muy sobre el umbral— y el ancla movida."""
    texto = _nota_con_anclas().replace(
        "| soportada | «…» (p. 7) |", f"| {celda_veredicto} | «…» (p. 7) |").replace(
        "| pdf:cccccccccc |  |", f"| pdf:cccccccccc | {celda_condicion} |")
    return texto.replace(*_CLAUSULA, 1)


@pytest.mark.parametrize("veredicto,condicion", [
    ("soportada", "acota: sólo sobre espectros corregidos"),
    ("no-soportada", ""),
    ("soportada→contradice", ""),
])
def test_539_solo_nuevos_manda_a_re_verificar_la_fila_corregida(tmp_path, veredicto, condicion):
    # @inv INV-82
    """#539 — medido en una instancia: `--solo-nuevos` mandó 1 par donde las fuentes corregidas
    tenían 38. La corrección por `acota`/`no-soportada`/`contradice` conserva casi todo el texto, así
    que la cobertura la daba por re-anclable y la ronda nunca la juzgaba."""
    import verify_fanout as vf
    nota = _en_disco(tmp_path, _corregida(veredicto, condicion))
    r = rs.classify(nota, nota.read_text(encoding="utf-8"))
    assert [p.bibcode for p in r["sin_fila"]] == ["2021bbb...2..2B"] and r["huerfanas"] == []
    m = vf.write_round(nota, tmp_path / "r2", solo_nuevos=True)
    assert m["pares"] == 1 and set(m["fuentes"]) == {"2021bbb...2..2B"}


@pytest.mark.parametrize("veredicto,condicion", [
    ("soportada", "acota→resuelta: Régimen de validez · sólo sobre espectros corregidos"),
    ("soportada", "contextualiza: sobre espectros corregidos"),
])
def test_539_la_fila_sin_accion_pendiente_se_sigue_re_anclando(tmp_path, veredicto, condicion):
    """El control: sin veredicto ni `acota` pendiente la cobertura sigue decidiendo (#282)."""
    nota = _en_disco(tmp_path, _corregida(veredicto, condicion))
    r = rs.classify(nota, nota.read_text(encoding="utf-8"))
    assert r["sin_fila"] == [] and len(r["asignado"]) == 2


def test_646_la_fila_SOPORTADA_que_un_fix_reescribio_va_a_re_verificar(tmp_path):
    # @inv INV-82
    """#646 — medido en una instancia: 263 anclas corregidas desde filas `soportada` (localizador,
    completitud) se re-anclaron sin que nadie las re-juzgara; re-verificadas a ciegas, más de 1 de
    cada 10 necesitaba otra vuelta. Con el directorio del corrector, el par que el fix reescribió
    entra a la ronda; sin él (el control), la cobertura lo sigue re-anclando."""
    import verify_fanout as vf
    viejo, nuevo = _CLAUSULA
    nota = _en_disco(tmp_path, _corregida("soportada"))
    fixes = tmp_path / "fixes"
    fixes.mkdir()
    (fixes / "2021bbb...2..2B.json").write_text(json.dumps(
        {"bibcode": "2021bbb...2..2B", "fixes": [{"n": 2, "viejo": viejo + " [[2021bbb...2..2B]].",
                                                  "nuevo": nuevo + " [[2021bbb...2..2B]]."}]}),
        encoding="utf-8")
    texto = nota.read_text(encoding="utf-8")
    assert rs.classify(nota, texto)["sin_fila"] == []
    r = rs.classify(nota, texto, fixes=fixes)
    assert [p.bibcode for p in r["sin_fila"]] == ["2021bbb...2..2B"] and r["fixes_sin_par"] == []
    assert [p.bibcode for p in r["asignado"]] == ["2020aaa...1..1A"]   # el vecino se re-ancla
    m = vf.write_round(nota, tmp_path / "r2", solo_nuevos=True, fixes=fixes)
    assert m["pares"] == 1 and set(m["fuentes"]) == {"2021bbb...2..2B"}


def test_646_el_fix_que_no_coincide_con_ningun_bloque_se_nombra_y_la_ronda_rehusa(tmp_path):
    """Un fix sin par es un tocado que nadie va a re-juzgar: se nombra, y la ronda no sale corta."""
    import verify_fanout as vf
    nota = _en_disco(tmp_path, _corregida("soportada"))
    fixes = tmp_path / "fixes"
    fixes.mkdir()
    (fixes / "x.json").write_text(json.dumps(
        {"bibcode": "2021bbb...2..2B", "fixes": [{"n": 7, "viejo": "a", "nuevo": "otra cosa"}]}),
        encoding="utf-8")
    r = rs.classify(nota, nota.read_text(encoding="utf-8"), fixes=fixes)
    assert r["fixes_sin_par"] == [("2021bbb...2..2B", 7)]
    with pytest.raises(vf.ScopeError, match="#646"):
        vf.write_round(nota, tmp_path / "r2", solo_nuevos=True, fixes=fixes)


@pytest.mark.parametrize("bib,retira", [("ica", None), ("2004Himberg", ["2004Himberg"])])
def test_646_el_fix_con_bibcode_que_no_es_fuente_toca_todo_el_bloque(tmp_path, bib, retira):
    """Devoluciones del validador: 130 de 869 correctores escritos a mano llevan como `bibcode` el
    slug de la nota, y 25 fixes con `retira` llevan el bibcode que SALE del bloque. El bloque está;
    lo que no dice es qué par corrigió: van todos los del bloque, y «sin par» queda para el bloque
    ausente."""
    viejo, nuevo = _CLAUSULA
    nota = _en_disco(tmp_path, _corregida("soportada"))
    fixes = tmp_path / "fixes"
    fixes.mkdir()
    (fixes / "fix13.json").write_text(json.dumps(
        {"bibcode": bib, "fixes": [{"n": 1, "viejo": viejo + " [[2021bbb...2..2B]].",
                                    "nuevo": nuevo + " [[2021bbb...2..2B]].",
                                    **({"retira": retira} if retira else {})}]}), encoding="utf-8")
    r = rs.classify(nota, nota.read_text(encoding="utf-8"), fixes=fixes)
    assert [p.bibcode for p in r["sin_fila"]] == ["2021bbb...2..2B"] and r["fixes_sin_par"] == []


def _fixes(tmp_path, nuevo, viejo=_CLAUSULA[0] + " [[2021bbb...2..2B]].") -> Path:
    """The corrector's directory with one replacement fix from 2021bbb on block 2."""
    d = tmp_path / "fixes"
    d.mkdir()
    (d / "2021bbb...2..2B.json").write_text(json.dumps(
        {"bibcode": "2021bbb...2..2B", "fixes": [{"n": 2, "viejo": viejo, "nuevo": nuevo}]}),
        encoding="utf-8")
    return d


def test_653_el_fix_que_PARTE_el_bloque_toca_cada_bloque_que_deja(tmp_path):
    # @inv INV-82
    """AUD-652 — a `nuevo` given as a list splits the block (#408). `touched_pairs` skipped it (not
    a string), so the first half —still covered by the old extract— was re-anchored with the old
    verdict and nothing named the fix: the silent miss its docstring says cannot happen."""
    import apply_fixes as af
    import verify_fanout as vf
    b = "2021bbb...2..2B"
    nota = _en_disco(tmp_path)
    fixes = _fixes(tmp_path, [f"{_CLAUSULA[1]} [[{b}]].",
                              f"Tampoco aplica análisis de componentes principales [[{b}]]."])
    assert af.apply(nota, fixes, write=True).split == [(b, 2, 2)]
    texto = nota.read_text(encoding="utf-8")
    assert len(rs.classify(nota, texto)["asignado"]) == 2, "control: sin --fixes se re-ancla"
    r = rs.classify(nota, texto, fixes=fixes)
    assert sorted(p.block.text.split()[0] for p in r["sin_fila"]) == ["Ninguna", "Tampoco"]
    assert r["fixes_sin_par"] == [] and [p.bibcode for p in r["asignado"]] == ["2020aaa...1..1A"]
    assert vf.write_round(nota, tmp_path / "r2", solo_nuevos=True, fixes=fixes)["pares"] == 2


def test_653_reanclar_con_fixes_REHUSA_el_par_que_un_fix_reescribio(tmp_path, capsys):
    # @inv INV-82
    """AUD-665 — the help of `--reanclar` promises to refuse when a pair has to be re-verified, and
    since #646 a pair a fix rewrote does. `reanchor` now partitions with `reverify_subset.classify`
    (one criterion, not two copies): with `--fixes` it refuses and writes nothing."""
    import write_verif_sidecar as ws
    import lib_config as cfg
    # without the pre-#344 summary line the writer would refuse to drop as lost prose
    nota = _en_disco(tmp_path, "\n".join(ln for ln in _corregida("soportada").split("\n")
                                         if not ln.startswith("2 pares;")))
    fixes = _fixes(tmp_path, _CLAUSULA[1] + " [[2021bbb...2..2B]].")
    hermano =cfg.verif_sidecar(nota).read_text(encoding="utf-8")
    with pytest.raises(ws.SidecarError, match="2021bbb"):
        ws.reanchor(nota, fecha="2020-01-01", fixes=fixes)
    assert ws.main([str(nota), "--reanclar", "--fixes", str(fixes)]) == 1
    assert "--fixes" in capsys.readouterr().out, "the refusal points back with the same directory"
    assert cfg.verif_sidecar(nota).read_text(encoding="utf-8") == hermano, "nothing written"
    with pytest.raises(SystemExit):
        ws.main([str(nota), "--restamp-section", "--fixes", str(fixes)])   # #616: only with --reanclar
    assert ws.reanchor(nota, fecha="2020-01-01", dry_run=True)["reancladas"] == 1, \
        "control: without the directory the coverage still carries it"
