"""#259 — el validador de la salida del fan-out de `verify-citations`: CLI y contadores.

Vive en su propio archivo para que `python tools/mutar.py --dirigida
scripts/check_verify_fanout.py` lo encuentre: ese modo corre SÓLO
`tests/test_<módulo>.py`, así que un test en otro archivo deja la función sin red
medible (y el modo lo reporta como «sin test propio», que es lo correcto).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import check_verify_fanout as cvf   # noqa: E402
import lib_blocks as lb             # noqa: E402


@pytest.fixture(autouse=True)
def _fuentes_con_pdf(monkeypatch):
    """Las fuentes de estos tests tienen PDF salvo que el test diga lo contrario (#595)."""
    monkeypatch.setattr(cvf.cfg, "pdf_slug", lambda bib, *a, **k: "s")

SKILL = RAIZ / ".claude" / "skills" / "verify-citations" / "SKILL.md"

#: Un archivo que CUMPLE, del que salen todas las mutaciones de abajo. Se arma desde la constante
#: para que agregar una clave obligatoria al schema no deje este molde silenciosamente viejo.
def _ok(**cambios) -> dict:
    par = {k: "x" for k in lb.VERIF_FANOUT_SCHEMA["par"]}
    par.update({k: "" for k in lb.VERIF_FANOUT_SCHEMA["par_opt"]})
    par["veredicto"] = "soportada"          # AUD-480: la barrera mira también el valor
    datos = {"bibcode": "2020ApJ...900....1A", "pares": [par]}
    datos.update(cambios)
    return datos


# ── el validador de directorio: rehúsa, cuenta, y no degrada ─────────────────

def _dir_con(tmp_path: Path, **archivos) -> Path:
    d = tmp_path / "r1"
    d.mkdir()
    for nombre, datos in archivos.items():
        (d / f"{nombre}.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return d


def test_el_validador_rehusa_sobre_un_directorio_que_no_existe(tmp_path, monkeypatch):
    """D-43: «0 archivos con problemas» sobre un directorio que nadie miró es un veredicto que nadie
    midió — el falso limpio que este validador existe para no producir. rc **2**, no 0."""
    monkeypatch.setattr(sys, "argv", ["check_verify_fanout.py", str(tmp_path / "no_existe")])
    assert cvf.main() == 2


def test_el_directorio_vacio_tampoco_es_un_verde(tmp_path, monkeypatch):
    """Medido en el skill: los verificadores de sólo lectura devolvieron el JSON en el mensaje y la
    barrera contó **0 de 30**. Cero archivos no es «todos cumplen»."""
    d = tmp_path / "vacio"
    d.mkdir()
    monkeypatch.setattr(sys, "argv", ["check_verify_fanout.py", str(d)])
    assert cvf.main() == 1
    # #615 — el manifiesto y `_clase.json` tampoco son salida: con sólo ellos, sigue sin ser verde
    for nombre in cvf.NOT_OUTPUT:
        (d / nombre).write_text("{}", encoding="utf-8")
    assert cvf.main() == 1


def test_el_validador_nombra_el_archivo_que_no_cumple(tmp_path, monkeypatch, capsys):
    """Con dos archivos y uno malo, el rc no alcanza: el reporte tiene que decir CUÁL re-correr."""
    d = _dir_con(tmp_path, bueno=_ok(), malo={"bibcode": "2020X", "veredictos": []})
    monkeypatch.setattr(sys, "argv", ["check_verify_fanout.py", str(d)])
    assert cvf.main() == 1
    salida = capsys.readouterr().out
    assert "malo.json" in salida and "bueno.json" not in salida


def test_el_json_que_no_parsea_es_un_hallazgo_como_cualquier_otro(tmp_path, monkeypatch, capsys):
    """El fan-out escribe JSON a mano: uno truncado es la misma clase de defecto que una clave
    renombrada, y saltearlo dejaría el conteo corto **sin decirlo**."""
    d = _dir_con(tmp_path, bueno=_ok())
    (d / "roto.json").write_text('{"bibcode": "2020X", "pares": [', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["check_verify_fanout.py", str(d)])
    assert cvf.main() == 1
    assert "roto.json" in capsys.readouterr().out


def test_el_conteo_de_pares_aborta_si_no_coincide(tmp_path, monkeypatch, capsys):
    # @inv INV-161
    """La red barata de #222 (contar antes y después, como la guarda «los pares no bajaron» de
    `apply_fixes`) en el otro extremo de la cadena: un subagente que devolvió **la mitad** de sus
    pares escribe un archivo perfectamente VÁLIDO — la forma no lo ve, el conteo sí."""
    d = _dir_con(tmp_path, a=_ok())            # un solo par
    monkeypatch.setattr(sys, "argv", ["check_verify_fanout.py", str(d), "--esperados", "3"])
    assert cvf.main() != 0
    salida = capsys.readouterr().out
    assert "1" in salida and "3" in salida, salida


def test_el_conteo_que_cierra_no_inventa_un_hallazgo(tmp_path, monkeypatch):
    """Y el simétrico: con los pares que se mandaron a juzgar, rc 0. Un gate que bloquea siempre se
    apaga en la primera corrida."""
    d = _dir_con(tmp_path, a=_ok(), b=_ok())
    monkeypatch.setattr(sys, "argv", ["check_verify_fanout.py", str(d), "--esperados", "2"])
    assert cvf.main() == 0


def test_pair_count_errors_cuenta_solo_lo_que_cumple_y_lo_declara():
    """Un archivo malformado aporta un número de pares **desconocido**: sumarlo como cero cambiaría
    un hallazgo ruidoso por uno silencioso y equivocado. Por eso el mensaje dice sobre cuántos
    archivos contó."""
    assert cvf.pair_count_errors({"a.json": 2}, 2) == []
    (msg,) = cvf.pair_count_errors({"a.json": 2}, 5)
    assert "2" in msg and "5" in msg and "1 archivo" in msg


# ── #369 · el manifiesto: la barrera lee el PLAN en vez de un conteo a ojo ──

def _manifiesto(d: Path, fuentes: dict):
    (d / cvf.MANIFEST).write_text(json.dumps({"nota": "x.md", "fuentes": fuentes,
                                              "pares": sum(fuentes.values())}), encoding="utf-8")


def test_la_barrera_NOMBRA_la_fuente_que_falta(tmp_path):
    # @inv INV-161
    """#369 — con `--esperados 60` la barrera decía «faltan 1»; saber CUÁL requirió un script
    ad-hoc. El generador ya sabía el reparto: ahora lo escribe y la barrera lo lee."""
    d = _dir_con(tmp_path, **{"2020ApJ...900....1A": _ok()})
    _manifiesto(d, {"2020ApJ...900....1A": 1, "2011PLoSO...627594P": 1})
    pairs, errors = cvf.check_dir(d)
    errs = cvf.manifest_errors(pairs, json.loads((d / cvf.MANIFEST).read_text()), None)
    assert any("falta la fuente `2011PLoSO...627594P`" in e for e in errs), errs


def test_un_esperados_que_contradice_el_manifiesto_se_RECHAZA(tmp_path):
    """El hueco simétrico y silencioso: un `--esperados` mal contado en la MISMA dirección que la
    fuente que falta habría dado ✅ sobre un fan-out incompleto. El plan lo escribió el generador;
    no se transcribe."""
    d = _dir_con(tmp_path, **{"2020ApJ...900....1A": _ok()})
    _manifiesto(d, {"2020ApJ...900....1A": 1})
    errs = cvf.manifest_errors(cvf.check_dir(d)[0], json.loads((d / cvf.MANIFEST).read_text()), 2)
    assert any("contradice el manifiesto" in e for e in errs), errs


def test_el_manifiesto_NO_cuenta_como_salida_del_fanout(tmp_path):
    """Es un `*.json` en el mismo directorio y no tiene `pares`: sin el recorte, la barrera lo
    reportaría como archivo malformado en cada ronda."""
    d = _dir_con(tmp_path, **{"2020ApJ...900....1A": _ok()})
    _manifiesto(d, {"2020ApJ...900....1A": 1})
    pairs, errors = cvf.check_dir(d)
    assert errors == [] and list(pairs) == ["2020ApJ...900....1A.json"]


def test_615_la_salida_de_segunda_clase_NO_rompe_la_ronda(tmp_path):
    """#615 · AUD-615 — `verify_fanout --segunda-clase --out <dir de la ronda>` deja ahí
    `_clase.json`, otro artefacto conocido del mismo script: la barrera Y el lector del hermano lo
    saltean como al manifiesto, en vez de rechazar la ronda entera."""
    import verify_fanout as vf
    import write_verif_sidecar as ws
    d = _dir_con(tmp_path, **{"2020ApJ...900....1A": _ok()})
    _manifiesto(d, {"2020ApJ...900....1A": 1})
    (d / vf.CLASS_OUT).write_text(json.dumps({"clases": []}), encoding="utf-8")
    pairs, errors = cvf.check_dir(d)
    assert errors == [] and list(pairs) == ["2020ApJ...900....1A.json"]
    assert list(ws.load_fanout(d)) == ["2020ApJ...900....1A"]


def test_la_barrera_lee_el_alcance_y_no_pide_lo_que_quedo_afuera(tmp_path, capsys, monkeypatch):
    """#407 — con el alcance en el manifiesto, la ronda acotada PASA la barrera y la pantalla dice
    qué quedó afuera y por qué no falta: «se re-anclan al escribir el hermano», en vez de «faltan
    114». Sin `alcance` (manifiesto viejo) sigue leyéndose como ronda completa."""
    import check_verify_fanout as cvf
    d = _dir_con(tmp_path, **{"2020ApJ...900....1A": _ok()})
    manifiesto = {"nota": "x.md", "fuentes": {"2020ApJ...900....1A": 1}, "pares": 1,
                  "alcance": {"modo": "fuentes", "fuentes": ["2020ApJ...900....1A"]},
                  "nota_total": {"pares": 12, "fuentes": 4}}
    (d / cvf.MANIFEST).write_text(json.dumps(manifiesto), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["check_verify_fanout.py", str(d)])
    assert cvf.main() == 0
    out = capsys.readouterr().out
    assert "1 de 1 par(es) en el alcance declarado" in out and "11 par(es)" in out
    assert "quedan FUERA" in out and "no faltan" in out

    assert "ronda completa" in cvf.scope_line({"pares": 3}, {"a.json": 3})
    assert "ronda completa" in cvf.scope_line({"pares": 3, "alcance": {"modo": "completa"}}, {})
    # un manifiesto que declara alcance pero NO el total de la nota no puede decir cuántos quedan
    # afuera: se lee como completa en vez de inventar un «fuera» sin denominador (D-43)
    assert "ronda completa" in cvf.scope_line({"pares": 3, "alcance": {"modo": "fuentes"}}, {})


# ── G2 · auditoría 2026-09-27 ────────────────────────────────────────────────

@pytest.mark.parametrize("contenido", ["{}", "null", "[1]", '{"nota": "x.md"}'])
def test_AUD495_un_plan_VACIO_o_que_no_es_plan_se_RECHAZA(tmp_path, contenido):
    """AUD-495 — `{}` salía ✅ sin contar nada y `[1]` reventaba con `AttributeError`."""
    d = _dir_con(tmp_path, **{"2020ApJ...900....1A": _ok()})
    (d / cvf.MANIFEST).write_text(contenido, encoding="utf-8")
    _, errs = cvf.plan_errors(d, cvf.check_dir(d)[0])
    assert any(cvf.MANIFEST in e for e in errs), errs


def test_AUD494_las_anclas_se_cruzan_contra_el_plan_como_MULTICONJUNTO(tmp_path):
    """AUD-494 — el conteo justo con un ancla repetida pasaba; dos pares con la misma ancla que el
    plan TAMBIÉN manda dos veces (bloques idénticos) no es un hallazgo."""
    datos = _ok()
    par = datos["pares"][0]
    datos["pares"] = [dict(par, ancla="a" * 10), dict(par, ancla="a" * 10)]
    d = _dir_con(tmp_path, **{"2020ApJ...900....1A": datos})
    plan = {"nota": "x.md", "fuentes": {"2020ApJ...900....1A": 2}, "pares": 2,
            "anclas": {"2020ApJ...900....1A": ["a" * 10, "b" * 10]}}
    (d / cvf.MANIFEST).write_text(json.dumps(plan), encoding="utf-8")
    _, errs = cvf.plan_errors(d, cvf.check_dir(d)[0])
    assert any("repetidas" in e and "faltan: " + "b" * 10 in e for e in errs), errs
    plan["anclas"]["2020ApJ...900....1A"] = ["a" * 10, "a" * 10]
    (d / cvf.MANIFEST).write_text(json.dumps(plan), encoding="utf-8")
    assert cvf.plan_errors(d, cvf.check_dir(d)[0])[1] == []


def test_AUD480_el_veredicto_fuera_del_vocabulario_no_pasa_la_barrera(tmp_path):
    """AUD-480 — la barrera miraba presencia y forma, nunca el valor."""
    datos = _ok()
    datos["pares"][0]["veredicto"] = "parcial"
    pares, errs = cvf.check_dir(_dir_con(tmp_path, **{"2020ApJ...900....1A": datos}))
    assert pares == {} and any("parcial" in e and "veredicto" in e for e in errs), errs


def test_594_la_barrera_rechaza_un_localizador_fuera_de_vocabulario():
    data = {"bibcode": "2018A&A...620A..47D",
            "pares": [{"veredicto": "soportada", "localizador": "ok"},
                      {"veredicto": "soportada", "localizador": "—"},
                      {"veredicto": "soportada", "localizador": "en otra página"}]}
    errores = cvf.verdict_errors(data, "f.json")
    assert len(errores) == 1 and "pares[3]" in errores[0], errores



def test_594_toda_clave_que_juez_md_pide_pasa_por_el_schema_del_fanout():
    """v1.408.0 — juez.md pedía `localizador`/`localizador_real` y el schema no los declaraba: el
    prompt decía «ninguna otra» y la barrera rebotaba al juez que obedecía."""
    import re
    juez = (cvf.cfg.ROOT / ".claude/skills/verify-citations/reference/juez.md").read_text(encoding="utf-8")
    pedidas = set(re.findall(r"^  - `([a-z_]+)`", juez, re.M))  # the per-pair key bullets
    declaradas = set(lb.VERIF_FANOUT_SCHEMA["par"]) | set(lb.VERIF_FANOUT_SCHEMA["par_opt"])
    assert "localizador" in pedidas and "localizador_real" in juez
    assert pedidas <= declaradas, pedidas - declaradas
    bloque = lb.verify_fanout_json_block("2018A&A...620A..47D")
    assert '"localizador"' in bloque and '"localizador_real"' in bloque
    par = {"ancla": "a" * 10, "veredicto": "soportada", "evidencia": "«x» (p. 1)",
           "localizador": "otro_lugar", "localizador_real": "Sect. 3.3"}
    assert lb.fanout_errors({"bibcode": "B", "pares": [par]}, entry="f.json") == []


def test_AUD605_635_localizador_solo_con_soportada_y_con_su_localizador_real():
    def errs(**par):
        return cvf.verdict_errors({"bibcode": "B", "pares": [par]}, "f.json")
    assert errs(veredicto="soportada", localizador="ok") == []
    assert errs(veredicto="soportada", localizador="otro_lugar", localizador_real="Sect. 3.3") == []
    assert errs(veredicto="no-soportada", localizador="—") == []
    assert "sólo con `soportada`" in errs(veredicto="no-soportada", localizador="ok")[0]
    assert "localizador_real" in errs(veredicto="soportada", localizador="vecina")[0]


@pytest.mark.parametrize("pdf_a, txt_a, sin_archivo", [
    ("s", None, False), (None, "web", False), ("s", "s", False), (None, None, True)])
def test_661_la_fuente_sin_archivo_es_UNA_condicion_y_cada_mitad_cuenta(
        monkeypatch, pdf_a, txt_a, sin_archivo):
    # @inv INV-161
    """#661 · AUD-689 — «sin PDF ni `.txt`» (#595) estaba escrita dos veces (barrera y generador) y
    las ramas #595 de `verdict_errors` sólo las mataban tests de `verify_fanout`: el mutante de la
    mitad `.txt` sobrevivía a este archivo. Una definición (`source_unreadable`), y cada mitad se
    ejercita acá."""
    import verify_fanout as vf
    assert vf.source_unreadable is cvf.source_unreadable
    monkeypatch.setattr(cvf.cfg, "pdf_slug", lambda bib, *a, **k: pdf_a)
    monkeypatch.setattr(cvf.cfg, "txt_slug", lambda bib, *a, **k: txt_a)
    assert cvf.source_unreadable("B") is sin_archivo

    def errs(v):
        return cvf.verdict_errors({"bibcode": "B", "pares": [{"veredicto": v}]}, "f.json")
    sin = lb.VERDICTS_WITHOUT_SOURCE[0]
    if sin_archivo:
        assert errs(sin) == [] and "#595" in errs("soportada")[0]
    else:
        assert errs("soportada") == [] and "sólo para la fuente sin archivo" in errs(sin)[0]
