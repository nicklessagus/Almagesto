"""triage: compuerta de los candidatos del chaining — listar, reportar, persistir descartes (#38)."""
import json
import sys

import pytest
import yaml

import lib_config as cfg
import triage
import make_notes as make_notes_mod
from conftest import ADS_ROTOS, write_ads_roto, write_yaml


def write_ads(toy_vault, slug="test_star", candidates=None, n_relevant=3):
    d = toy_vault.ROOT / "build" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps({
        "kind": "star", "slug": slug, "n_relevant": n_relevant, "records": [],
        "candidates": candidates if candidates is not None else []}), encoding="utf-8")
    return d


def cand(bib, title="un título", cites=0, via="chain:citations", year="2020"):
    return {"bibcode": bib, "title": title, "citation_count": cites, "via": via,
            "year": year, "facets": ["rv"], "abstract": "resumen"}


def seed_topic_offads(slug="gp"):
    """Tema off-ADS declarado en themes.yaml. Hace falta porque `--drop-source` ahora valida que el
    sujeto exista: un registro de un slug inexistente no lo lee nadie."""
    write_yaml(cfg.THEMES_YAML, {slug: {"concept": slug, "area": "methods", "source": "web",
                                        "sources": [{"key": "2006Rasmussen", "url": "https://x"}]}})


def run_main(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["triage.py", *argv])
    return triage.main()


def test_lista_candidatos_por_citas(toy_vault, monkeypatch, capsys):
    write_ads(toy_vault, candidates=[cand("2020a....1A", "poco citado", cites=1),
                                     cand("2020b....1B", "muy citado", cites=99)])
    assert run_main(monkeypatch, ["test_star"]) == 0
    out = capsys.readouterr().out
    assert "2 candidatos pendientes" in out
    assert out.index("muy citado") < out.index("poco citado")


def test_712_lo_ya_decidido_no_vuelve_como_pendiente(toy_vault, monkeypatch, capsys):
    """#712 — `--drop` no toca `ads.json`, y triage y lint leían su lista cruda: lo descartado seguía
    «pendiente» hasta re-correr la cadena, y la cabecera publicaba el conteo viejo."""
    import lint
    write_ads(toy_vault, candidates=[cand("2020a....1A", "ya juzgado", cites=1), cand("2020b....1B", "queda", cites=9)])
    cfg.save_busqueda("test_star", {"fecha": "2026-08-20", "n_candidates": 2})
    assert run_main(monkeypatch, ["test_star", "--drop", "2020a....1A", "--reason", "otro sujeto"]) == 0
    capsys.readouterr()
    assert run_main(monkeypatch, ["test_star"]) == 0
    out = capsys.readouterr().out
    assert "1 candidatos pendientes" in out and "ya juzgado" not in out
    assert "1 candidato(s)" in lint.check_triage_pending("test_star", cfg.load_ads("test_star"))[0][1]
    assert cfg.load_busquedas("test_star")[-1]["n_candidates"] == 1


def test_sin_candidatos_no_pide_juicio(toy_vault, monkeypatch, capsys):
    write_ads(toy_vault)
    assert run_main(monkeypatch, ["test_star"]) == 0
    assert "nada pendiente" in capsys.readouterr().out


def test_sin_ads_json_error_amigable(toy_vault, monkeypatch):
    with pytest.raises(SystemExit, match="ads.json"):
        run_main(monkeypatch, ["test_star"])


def test_drop_persiste_con_motivo_en_config_versionada(toy_vault, monkeypatch, capsys):
    """#51: el juicio va a vault/config/registro/<slug>.yaml (se commitea), NO a build/ (scratch).  @inv INV-48"""
    write_ads(toy_vault, candidates=[cand("2023PhDT....1P", "Hunting for New Physics")])
    assert run_main(monkeypatch, ["test_star", "--drop", "2023PhDT....1P",
                                  "--reason", "física de partículas, no toca el sujeto"]) == 0
    reg = cfg.registro_path("test_star")
    assert reg.exists() and reg.parent == cfg.CONFIG / "registro"
    dec = yaml.safe_load(reg.read_text(encoding="utf-8"))["decisiones"]["2023PhDT....1P"]
    assert dec["decision"] == "descartado" and "partículas" in dec["motivo"] and dec["fecha"]
    assert not (cfg.ROOT / "build" / "test_star" / "triage.json").exists()   # ya no se escribe ahí
    assert "versionado" in capsys.readouterr().out


def test_drop_exige_motivo(toy_vault, monkeypatch):
    write_ads(toy_vault, candidates=[cand("2023PhDT....1P")])
    with pytest.raises(SystemExit):
        run_main(monkeypatch, ["test_star", "--drop", "2023PhDT....1P"])


def test_drop_avisa_bibcode_ajeno(toy_vault, monkeypatch, capsys):
    """Descartar algo que no está entre los pendientes (typo o ya decidido) no rompe, pero avisa."""
    write_ads(toy_vault, candidates=[cand("2023PhDT....1P")])
    assert run_main(monkeypatch, ["test_star", "--drop", "2020typo...1X", "--reason", "x"]) == 0
    assert "no están entre los candidatos pendientes" in capsys.readouterr().out


def test_drop_avisa_si_la_clave_ya_tenia_decision(toy_vault, monkeypatch, capsys):
    """`drop_source` avisa antes de pisar ("la piso"); su hermano `drop` no. Los dos carriles
    comparten espacio de claves, así que pisar en silencio borra el motivo y el `origen` de un
    juicio anterior — y el motivo es justamente lo que #51 existe para que no se pierda."""
    d = cfg.ROOT / "build" / "test_star"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ads.json").write_text(json.dumps(
        {"records": [], "candidates": [{"bibcode": "2020aaa...1..1A", "title": "t"}]}),
        encoding="utf-8")
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.save_decisiones("test_star", {"2020aaa...1..1A": {
        "decision": "descartado", "motivo": "motivo viejo que no hay que perder en silencio",
        "fecha": "2026-01-01", "origen": "fuente-declarada"}})
    triage.drop("test_star", ["2020aaa...1..1A"], "motivo nuevo")
    out = capsys.readouterr().out
    assert "motivo viejo que no hay que perder en silencio" in out, (
        "se pisó un juicio previo sin decir qué decía")


def test_drop_acumula_decisiones_previas(toy_vault, monkeypatch):
    write_ads(toy_vault, candidates=[cand("2020b....1B")])
    cfg.save_decisiones("test_star", {"2020a....1A": {"decision": "descartado", "motivo": "viejo"}})
    run_main(monkeypatch, ["test_star", "--drop", "2020b....1B", "--reason", "nuevo"])
    dec = yaml.safe_load(cfg.registro_path("test_star").read_text(encoding="utf-8"))["decisiones"]
    assert set(dec) == {"2020a....1A", "2020b....1B"}


def test_el_triage_json_viejo_ya_no_se_lee_solo(toy_vault, monkeypatch):
    """El lector NO mergea un `build/<slug>/triage.json`: el juicio vive sólo en el registro
    versionado (INV-13, sin lector tolerante)."""
    d = write_ads(toy_vault, candidates=[cand("2020b....1B")])
    (d / "triage.json").write_text(json.dumps({"slug": "test_star", "decisiones": {
        "2020a....1A": {"decision": "descartado", "motivo": "juicio viejo"}}}), encoding="utf-8")
    assert cfg.load_decisiones("test_star") == {}
    run_main(monkeypatch, ["test_star", "--drop", "2020b....1B", "--reason", "nuevo"])
    dec = yaml.safe_load(cfg.registro_path("test_star").read_text(encoding="utf-8"))["decisiones"]
    assert set(dec) == {"2020b....1B"}


def test_registro_preserva_la_busqueda_al_dropear(toy_vault, monkeypatch):
    """El registro tiene dos secciones con dueños distintos: `busquedas` las escribe query_ads y
    `decisiones` triage.py — ninguno pisa al otro."""
    write_ads(toy_vault, candidates=[cand("2020b....1B")])
    cfg.save_busqueda("test_star", {"fecha": "2026-08-21", "query": "title:(x)", "n_core": 3})
    run_main(monkeypatch, ["test_star", "--drop", "2020b....1B", "--reason", "ruido"])
    reg = yaml.safe_load(cfg.registro_path("test_star").read_text(encoding="utf-8"))
    assert reg["busquedas"][-1]["n_core"] == 3 and "2020b....1B" in reg["decisiones"]


def test_report_escribe_tabla_en_outputs(toy_vault, monkeypatch):
    write_ads(toy_vault, candidates=[cand("2020b....1B", "Título con | pipe", cites=7)])
    assert run_main(monkeypatch, ["test_star", "--report"]) == 0
    md = (cfg.ROOT / "outputs" / "triage-test_star.md").read_text(encoding="utf-8")
    assert "2020b....1B" in md and "ui.adsabs.harvard.edu" in md
    assert "Título con \\| pipe" in md          # el pipe no rompe la tabla markdown


def test_marca_candidatos_que_ya_tienen_nota(toy_vault, monkeypatch, capsys):
    """#42: un candidato que YA tiene nota en la bóveda (entró por otro slug) se etiqueta — no se
    filtra: la decisión sigue siendo por-slug. #189: la marca dice `◇` (hay nota, la lectura desde
    este sujeto no consta), no `◆`, y el ahorro que se anuncia es el que de verdad existe: el PDF y
    el `.txt` ya están bajados."""
    from conftest import mk_note, write_yaml
    mk_note(cfg.PAPERS, "2020a....1A", {"tags": ["paper"], "bibcode": "2020a....1A"})
    write_ads(toy_vault, candidates=[cand("2020a....1A", "con nota", cites=9),
                                     cand("2020b....1B", "sin nota", cites=1)])
    assert run_main(monkeypatch, ["test_star", "--report"]) == 0
    out = capsys.readouterr().out
    assert "◇ 1" in out
    assert "◇ 2020a....1A" in out and "◇ 2020b....1B" not in out
    md = (cfg.ROOT / "outputs" / "triage-test_star.md").read_text(encoding="utf-8")
    assert "| 9 | ◇ |" in md and "| 1 |  |" in md      # la columna sólo para el que tiene nota
    assert "no hay que bajarlo" in md, "el ahorro real de #42 sigue anunciándose"


def test_query_ads_lee_los_descartes_persistidos(toy_vault):
    """El contrato entre los dos scripts: lo que triage descarta, query_ads no re-propone."""
    import query_ads as qa
    write_ads(toy_vault)
    cfg.save_decisiones("test_star", {
        "2020a....1A": {"decision": "descartado", "motivo": "ruido"},
        "2020b....1B": {"decision": "aceptado", "motivo": "sí"}})
    assert qa.load_triage("test_star") == {"2020a....1A"}
    assert qa.load_triage("otro_slug") == set()


# ── #81: rechazo de una fuente DECLARADA (el otro carril de curación) ────────

def leer_decisiones(slug="gp"):
    return yaml.safe_load(cfg.registro_path(slug).read_text(encoding="utf-8"))["decisiones"]


def test_drop_source_persiste_sin_ads_json(toy_vault, monkeypatch, capsys):
    """Un tema off-ADS puro NUNCA tiene build/<slug>/ads.json (no hubo query que lo genere), así
    que este carril tiene que funcionar sin él. Misma forma que el descarte del triage, más
    `origen` (qué carril) y el puntero que vuelve resoluble una clave sintética meses después."""
    seed_topic_offads()
    assert run_main(monkeypatch, [
        "gp", "--drop-source", "2006RasmussenWilliams",
        "--reason", "libro de texto general; el capítulo relevante ya está sintetizado en el hub",
        "--pointer", "https://gaussianprocess.org/gpml/"]) == 0
    d = leer_decisiones()["2006RasmussenWilliams"]
    assert d["decision"] == "descartado" and d["origen"] == "fuente-declarada" and d["fecha"]
    assert "capítulo relevante" in d["motivo"]
    assert d["fuente"] == "https://gaussianprocess.org/gpml/"


def test_drop_source_exige_motivo(toy_vault, monkeypatch, capsys):
    """Simétrico con --drop: no curar en silencio. El motivo ES lo no regenerable.
    AUD-295 (F-05): con el tema sin sembrar, cualquier `SystemExit` («slug desconocido») daba el
    test por verde aunque la guarda del `--reason` no existiera."""
    seed_topic_offads()
    with pytest.raises(SystemExit):
        run_main(monkeypatch, ["gp", "--drop-source", "2006RasmussenWilliams"])
    assert "--reason" in capsys.readouterr().err


def test_drop_source_sin_pointer_no_lo_inventa(toy_vault, monkeypatch, capsys):
    seed_topic_offads()
    assert run_main(monkeypatch, ["gp", "--drop-source", "2019Fulano",
                                  "--reason", "no es del tema"]) == 0
    assert "fuente" not in leer_decisiones()["2019Fulano"]
    assert "sin --pointer" in capsys.readouterr().out          # lo avisa, no lo rellena


def test_drop_source_convive_con_el_triage_sin_pisar(toy_vault, monkeypatch):
    """Los dos carriles escriben las MISMAS `decisiones` (reusa el mecanismo, no inventa otro) sin
    pisarse entre sí ni pisar `busqueda`, que es de query_ads. El descarte del chaining NO cambia
    de forma: sin `origen` significa chaining (compatibilidad hacia atrás)."""
    seed_topic_offads()
    seed_topic_offads()
    write_ads(toy_vault, slug="gp", candidates=[cand("2020b....1B")])
    cfg.save_busqueda("gp", {"fecha": "2026-08-21", "n_core": 3})
    run_main(monkeypatch, ["gp", "--drop", "2020b....1B", "--reason", "ruido"])
    run_main(monkeypatch, ["gp", "--drop-source", "2006Rasmussen", "--reason", "libro general"])
    reg = yaml.safe_load(cfg.registro_path("gp").read_text(encoding="utf-8"))
    assert reg["busquedas"][-1]["n_core"] == 3
    assert set(reg["decisiones"]) == {"2020b....1B", "2006Rasmussen"}
    assert "origen" not in reg["decisiones"]["2020b....1B"]
    assert reg["decisiones"]["2006Rasmussen"]["origen"] == "fuente-declarada"


def test_drop_y_drop_source_no_se_mezclan(toy_vault, monkeypatch):
    """Son dos juicios distintos (candidato del chaining vs fuente declarada) y comparten
    --reason: mezclarlos en una corrida escribiría el mismo motivo para los dos.

    El `ads.json` sembrado es parte del test: sin él, `--drop` moría igual en `require_ads` ("corré
    primero la cadena") y el `pytest.raises` pasaba **sin la guarda** — verde por el motivo
    equivocado. Con el archivo puesto, el único SystemExit posible es el del argparse, y el registro
    tiene que quedar intacto."""
    write_ads(toy_vault, slug="gp", candidates=[cand("2020b....1B")])
    with pytest.raises(SystemExit):
        run_main(monkeypatch, ["gp", "--drop", "2020b....1B", "--drop-source", "2006R",
                               "--reason", "x"])
    assert not cfg.registro_path("gp").exists()      # ninguno de los dos carriles escribió


def test_listado_sin_ads_json_muestra_el_juicio_registrado(toy_vault, monkeypatch, capsys):
    """Antes moría con "corré primero la cadena", que para un off-ADS puro es un consejo imposible
    (nunca va a haber ads.json). Ahora lista lo registrado, con motivo, carril y puntero."""
    seed_topic_offads()
    run_main(monkeypatch, ["gp", "--drop-source", "2006Rasmussen", "--reason", "libro general",
                           "--pointer", "https://x"])
    capsys.readouterr()
    assert run_main(monkeypatch, ["gp"]) == 0
    out = capsys.readouterr().out
    assert "1 decisión(es) persistidas" in out and "fuente-declarada" in out
    assert "libro general" in out and "https://x" in out


def test_listado_sin_ads_json_nombra_los_candidatos_pendientes_con_fecha(toy_vault, monkeypatch, capsys):
    """#64: sin `build/` no se puede juzgar, pero el registro versionado SÍ sabe cuántos candidatos
    dejó la última corrida (lo anota `query_ads` en `busqueda.n_candidates`). Negar ese dato y decir
    genéricamente "no se puede juzgar candidatos" reintroduce el falso limpio que #64 cerró: hay que
    nombrarlos, con la fecha de la corrida que los dejó."""
    cfg.save_decisiones("test_star", {"2020a....1A": {"decision": "descartado", "motivo": "ruido"}})
    cfg.save_busqueda("test_star", {"fecha": "2026-08-20", "n_candidates": 3})
    assert run_main(monkeypatch, ["test_star"]) == 0
    out = capsys.readouterr().out
    assert "anotó 3 candidato(s) sin juzgar" in out and "2026-08-20" in out
    assert "no se puede juzgar candidatos hasta re-correr la cadena" not in out


def test_drop_source_rechaza_un_slug_inexistente(toy_vault, monkeypatch):
    """`drop()` valida el slug de rebote (muere en `require_ads`); este carril no leía nada, así que un
    typo escribía un registro huérfano que nadie lee jamás — el juicio se pierde en silencio, que es
    exactamente lo que #81 existe para impedir."""
    with pytest.raises(SystemExit, match="slug desconocido"):
        run_main(monkeypatch, ["gpp", "--drop-source", "2006R", "--reason", "x"])
    assert not cfg.registro_path("gpp").exists()


def test_drop_source_normaliza_las_claves_y_rechaza_la_basura(toy_vault, monkeypatch, capsys):
    """Una clave vacía queda invisible para el aviso de `ingest_theme` (que filtra `if k`), y una
    con espacios no matchea nunca el item de `sources:`. El motivo en blanco esquivaba el
    "no curar en silencio"."""
    seed_topic_offads()
    with pytest.raises(SystemExit, match="--reason"):
        run_main(monkeypatch, ["gp", "--drop-source", "2006R", "--reason", "   "])
    assert run_main(monkeypatch, ["gp", "--drop-source", "", "  2006R  ", "2006R",
                                  "--reason", " no es del tema "]) == 0
    d = leer_decisiones()
    assert list(d) == ["2006R"]                      # normalizada y deduplicada
    assert d["2006R"]["motivo"] == "no es del tema"
    assert "1 fuente(s)" in capsys.readouterr().out   # el conteo dice lo que escribió


@pytest.mark.parametrize("falso", ["<motivo>", "true", "sí"])
def test_694_el_reason_de_plantilla_o_booleano_NO_es_motivo_en_ningun_modo(toy_vault, monkeypatch,
                                                                          capsys, falso):
    """#694 — every `--reason` of the triage goes through `cfg.declared_motive` (#545): the
    template `<motivo>` the CLI itself prints, or a bare affirmative, says THAT something was
    decided, not WHY. Each mode used to read it with `strip()` / truthiness and wrote it to the
    versioned registry.  @inv INV-167"""
    import discover
    monkeypatch.setattr(discover, "_json", lambda url: None)
    write_ads(toy_vault, candidates=[cand("2019A....1A")])
    seed_topic_offads()
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2023C.md").write_text("---\ntags: [paper]\n---\n", encoding="utf-8")
    for argv in (["test_star", "--drop", "2019A....1A"], ["gp", "--drop-source", "2006R"],
                 ["test_star", "--accept-key", "2023C"], ["test_star", "--drop-core", "2019A....1A"],
                 ["test_star", "--accept-source", "10.1/x", "--via", "usuario"],
                 ["test_star", "--acepta-preprint", "2014MNRAS.437.3540F"],
                 ["test_star", "--extraccion", "subconjunto"]):
        with pytest.raises(SystemExit):              # before #694 each one returned 0 (or 1)
            run_main(monkeypatch, argv + ["--reason", falso])
    assert cfg.load_decisiones("test_star") == {} and cfg.load_decisiones("gp") == {}
    assert "subconjunto" not in json.dumps(cfg.load_registro("test_star"), default=str)


def test_drop_source_avisa_si_la_clave_ya_tenia_decision(toy_vault, monkeypatch, capsys):
    """Los dos carriles comparten espacio de claves: pisar el juicio del otro sin decir nada borra
    un motivo que no es regenerable."""
    seed_topic_offads()
    cfg.save_decisiones("gp", {"2006R": {"decision": "aceptado", "motivo": "sí va",
                                         "fecha": "2026-01-01"}})
    run_main(monkeypatch, ["gp", "--drop-source", "2006R", "--reason", "cambié de opinión"])
    out = capsys.readouterr().out
    assert "ya tenía decisión" in out and "sí va" in out


def test_offads_puro_sin_decisiones_no_da_un_consejo_imposible(toy_vault, monkeypatch):
    """Un tema off-ADS NUNCA va a tener ads.json: mandarlo a "corré la cadena" (con un comando que
    además no resuelve su slug, porque busca en stars.yaml) es el consejo imposible que #81 vino a
    sacar; el fallback sólo se activaba si ya había decisiones, o sea nunca al empezar."""
    seed_topic_offads()
    with pytest.raises(SystemExit, match="off-ADS"):
        run_main(monkeypatch, ["gp"])


def test_listado_sin_ads_json_cae_al_registro_versionado(toy_vault, monkeypatch, capsys):
    """CON juicio registrado y sin `ads.json`, el triage **no aborta**: cae al registro versionado
    y muestra lo ya decidido. Es la contraparte de `test_sin_ads_json_error_amigable`, y el punto
    de #51 — el juicio de curación sobrevive a que `build/` no exista (otra máquina, o un `clean`).

    AUD-52: el cuerpo era **byte a byte idéntico** a aquél (no registraba ninguna decisión), así
    que no podía fallar sin que fallara el otro. Al escribirlo de verdad apareció que este camino
    —el fallback con decisiones presentes— no estaba cubierto por ningún test."""
    cfg.save_decisiones("test_star", {"2020Ruido": {"decision": "descartado",
                                                   "motivo": "ruido del chaining",
                                                   "fecha": "2026-08-24"}})
    run_main(monkeypatch, ["test_star"])
    salida = capsys.readouterr().out
    assert "2020Ruido" in salida and "ruido del chaining" in salida


def test_show_decisions_con_busqueda_no_mapa_no_crashea(toy_vault, capsys):
    """El lector (`load_registro`) es tolerante y sus dos consumidores no."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("test_star").write_text(
        "busquedas: 2026-08-22\ndecisiones:\n  2020aaa...1..1A:\n    decision: descartado\n",
        encoding="utf-8")
    assert triage.show_decisions("test_star", cfg.load_decisiones("test_star")) == 0


# ── R-2 · el triage imprime el snippet de `extra_core` listo para pegar ───────


def test_triage_imprime_el_snippet_estructurado(toy_vault, capsys, monkeypatch):
    """R-2: la forma dura de `extra_core` es aceptable justamente porque el triage imprime el
    snippet listo para pegar — sin eso, aceptar un paper pasaba de una línea a cuatro campos a
    mano, y el costo caía todo sobre la operación más frecuente."""
    write_ads(toy_vault, candidates=[cand("2020cndA...1..1A", "Un candidato", cites=5)])
    monkeypatch.setattr(sys, "argv", ["triage.py", "test_star"])
    assert triage.main() == 0
    out = capsys.readouterr().out
    assert "extra_core:" in out
    assert "- bibcode: 2020cndA...1..1A" in out
    assert "via: triage" in out and "motivo:" in out


# ── D-13 / INV-83 · declarar el recorte de lectura ──────────────────────────

def test_extraccion_todos_declara_el_default(toy_vault, monkeypatch, capsys):
    """El canal que faltaba: `save_extraccion` existía en `lib_config` y **ningún script ni skill la
    llamaba**, así que el hallazgo del lint *recorte de lectura sin declarar* no tenía cómo
    cerrarse."""
    # @inv INV-83
    assert run_main(monkeypatch, ["test_star", "--extraccion", "todos"]) == 0
    ext = cfg.load_registro("test_star")["extraccion"]
    assert ext["subconjunto"] is False and ext["criterio"] and ext["fecha"]


def test_extraccion_subconjunto_exige_criterio(toy_vault, monkeypatch):
    """Recortar sin decir con qué criterio es curar en silencio — el mismo motivo por el que
    `--drop` exige `--reason`. El criterio es la pieza que más se va a leer, no un booleano."""
    with pytest.raises(SystemExit):
        run_main(monkeypatch, ["test_star", "--extraccion", "subconjunto"])


def test_extraccion_subconjunto_guarda_el_criterio(toy_vault, monkeypatch):
    assert run_main(monkeypatch, ["test_star", "--extraccion", "subconjunto",
                              "--reason", "los 12 más citados + los 3 árbitros"]) == 0
    ext = cfg.load_registro("test_star")["extraccion"]
    assert ext["subconjunto"] is True
    assert ext["criterio"] == "los 12 más citados + los 3 árbitros"


def test_extraccion_no_pisa_las_decisiones(toy_vault, monkeypatch):
    """Mismo registro, dueños distintos: declarar la extracción no puede borrar el juicio de
    curación (que es el artefacto no regenerable de la bóveda)."""
    cfg.save_decisiones("test_star", {"2020Ruido": {"decision": "descartado", "motivo": "off-topic",
                                                    "fecha": "2026-01-01"}})
    run_main(monkeypatch, ["test_star", "--extraccion", "todos"])
    reg = cfg.load_registro("test_star")
    assert reg["decisiones"]["2020Ruido"]["motivo"] == "off-topic" and reg["extraccion"]


def test_drop_persiste_en_el_registro_versionado(toy_vault, capsys):
    """Gate de mutación (era el de `triage_file`, delegador que salió en #675): **dónde vive el
    juicio de curación** — el punto entero de #51 fue moverlo de `build/<slug>/triage.json`
    (scratch gitignored, donde el motivo se perdía al cambiar de máquina) al registro versionado,
    y el aviso de `--drop` dice ese lugar."""
    write_ads(toy_vault)
    triage.drop("test_star", ["2020Ruido"], "off-topic")
    ruta = cfg.registro_path("test_star")
    assert ruta.parent == cfg.REGISTRO and ruta.suffix == ".yaml"
    assert "build" not in ruta.parts, "el juicio NO puede vivir en scratch (#51)"
    assert cfg.load_registro("test_star")["decisiones"]["2020Ruido"]["motivo"] == "off-topic"
    assert str(ruta) in capsys.readouterr().out


def test_sintesis_se_declara_y_no_pisa_lo_demas(toy_vault, monkeypatch):
    """INV-82: la fecha de síntesis **se declara** — no se puede derivar (git fecha el ARCHIVO, y
    una cirugía de cabecera cuenta igual que reescribir el resumen; fuera de un repo no da nada)."""
    # @inv INV-82
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "n_total": 3})
    assert run_main(monkeypatch, ["test_star", "--sintesis", "--n-papers", "12",
                                  "--reason", "los 12 core"]) == 0
    reg = cfg.load_registro("test_star")
    assert reg["sintesis"]["n_papers"] == 12 and reg["sintesis"]["nota"] == "los 12 core"
    assert reg["sintesis"]["fecha"] and reg["sintesis"]["version"]
    assert len(reg["busquedas"]) == 1, "declarar la síntesis no toca el historial de búsquedas"


# ── el carril off-ADS: candidato aceptado → entrada de `sources:` (#111) ─────
def _work(doi="10.1016/0165-1684(94)90029-9"):
    return {"id": "https://openalex.org/W1", "doi": f"https://doi.org/{doi}",
            "title": "Independent component analysis, A new concept?",
            "publication_year": 1994,
            "authorships": [{"author": {"display_name": "Pierre Comon"}}],
            "primary_location": {"source": {"display_name": "Signal Processing"}}}


def test_accept_source_arma_la_entrada_completa(monkeypatch, capsys):
    """El carril del bibcode ADS estaba completo (extra_core → cadena → se baja solo) y el de
    off-ADS se cortaba en el hallazgo. Medido: el anclaje ENCONTRÓ a Comon 1994 y al libro HKO y
    ninguno entró, porque nadie hizo el trabajo manual."""
    import discover
    monkeypatch.setattr(discover, "_json", lambda url: _work())
    monkeypatch.setattr(discover, "resolve_pdf", lambda doi, title=None: ("http://x/a.pdf", "OA"))
    rc = triage.accept_source("ica", ["10.1016/0165-1684(94)90029-9"], "usuario", "canon del método")
    out = capsys.readouterr().out
    assert rc == 0
    assert "sources:" in out and "url: http://x/a.pdf" in out
    assert "year: 1994" in out and "Signal Processing" in out
    assert "author: Comon" in out
    assert "via: usuario" in out and "canon del método" in out    # la asimetría de #51, cerrada
    assert "ingest_theme.py ica" in out                            # el paso siguiente, nombrado


def test_696_accept_source_arma_el_author_con_author_surname(monkeypatch, capsys):
    """  @inv INV-159
    #696 — el `author:` que arma `accept_source` lo cruza `check_sources` contra Crossref, y ese
    cruce bloquea: con `split()[-1]`, `John Smith Jr.` daba `author: Jr.`."""
    import discover
    w = _work()
    w["authorships"] = [{"author": {"display_name": "John Smith Jr."}}]
    monkeypatch.setattr(discover, "_json", lambda url: w)
    monkeypatch.setattr(discover, "resolve_pdf", lambda doi, title=None: (None, "sin copia"))
    triage.accept_source("ica", ["10.1/x"], "usuario", "motivo")
    out = capsys.readouterr().out
    assert "author: Smith" in out and "1994Smith" in out, out


def test_accept_source_sin_copia_libre_deja_pending(monkeypatch, capsys):
    """Nunca se inventa un archivo: si no hay copia libre, queda en el carril `pending` que ya
    existe para derivar al usuario sin frenar la cadena."""
    import discover
    monkeypatch.setattr(discover, "_json", lambda url: _work())
    monkeypatch.setattr(discover, "resolve_pdf", lambda doi, title=None: (None, "sin copia"))
    triage.accept_source("ica", ["10.1/x"], "usuario", "motivo")
    out = capsys.readouterr().out
    assert "pending: paywall" in out and "url:" not in out


def test_accept_source_exige_motivo(monkeypatch):
    with pytest.raises(SystemExit, match="POR QUÉ"):
        triage.accept_source("ica", ["10.1/x"], "usuario", "")


def test_accept_source_via_fuera_del_vocabulario_aborta(monkeypatch):
    with pytest.raises(SystemExit, match="vocabulario cerrado"):
        triage.accept_source("ica", ["10.1/x"], "inventado", "motivo")


def test_accept_source_declara_el_que_no_pudo_resolver_y_no_inventa(monkeypatch, capsys):
    """Contrato de cobertura: una entrada a medias es peor que ninguna — la clave y el `pending`
    quedarían apuntando a un trabajo que nadie identificó."""
    import discover
    def boom(url):
        raise RuntimeError("OpenAlex HTTP 429: Rate limit exceeded")
    monkeypatch.setattr(discover, "_json", boom)
    rc = triage.accept_source("ica", ["10.1/x"], "usuario", "motivo")
    out = capsys.readouterr().out
    assert rc == 1
    assert "no se pudo resolver la metadata" in out and "429" in out
    assert "NO se inventa" in out
    assert "- key:" not in out


# ── el simétrico de extra_core: sacar un core del sujeto (#112) ──────────────
def test_drop_core_registra_con_carril_sujeto_y_borra_artefactos(toy_vault, capsys):
    """`extra_core` fuerza la ENTRADA y no había simétrico: un core no se podía sacar. `--drop`
    sólo evitaba re-proponer candidatos del chaining, así que sobre un core la decisión quedaba
    escrita y NO se aplicaba — medido en `ica`: 7 papers off-topic seguían siendo core corrida tras
    corrida. Una decisión que el clasificador ignora en silencio es peor que no tomarla.

    INV-127: borrar en `raw/` acá es la excepción DECLARADA a INV-20 — el juicio no se borra
    (queda versionado con motivo) y el paper sigue visible con `via: manual-drop`.  @inv INV-127"""
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "ica" / "2009Icar..201..504M.pdf").write_bytes(b"%PDF")
    (cfg.FULLTEXT / "ica" / "2009Icar..201..504M.txt").write_text("x", encoding="utf-8")
    rc = triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic por polisemia")
    assert rc == 0
    d = cfg.load_decisiones("ica")["2009Icar..201..504M"]
    assert d["decision"] == "descartado" and d["origen"] == "sujeto"
    assert d["motivo"] == "off-topic por polisemia" and d["fecha"]
    # los artefactos se borran: si quedan, #108 los reporta como huérfanos para siempre
    assert not (cfg.PDFS / "ica" / "2009Icar..201..504M.pdf").exists()
    assert not (cfg.FULLTEXT / "ica" / "2009Icar..201..504M.txt").exists()
    assert "2 artefacto(s) borrado(s)" in capsys.readouterr().out


def test_698_drop_core_con_registro_ilegible_no_borra_nada(toy_vault):
    """#698 — `drop_core` borraba el PDF, el `.txt` y la nota ANTES de `save_registro`, que rehúsa
    pisar un registro ilegible: los artefactos quedaban borrados y la decisión, sin registrar. La
    decisión se escribe primero (por `load_decisiones`, que rehúsa) y recién después se borra.

    @inv INV-139"""
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    pdf = cfg.PDFS / "ica" / "2009Icar..201..504M.pdf"
    pdf.write_bytes(b"%PDF")
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("ica").write_text("decisiones: [roto\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic")
    assert pdf.exists(), "borró el PDF sin poder registrar la decisión"


def test_drop_core_exige_motivo():
    with pytest.raises(SystemExit, match="POR QUÉ"):
        triage.drop_core("ica", ["2009Icar..201..504M"], "")


def test_drop_core_no_borra_la_nota_de_otro_sujeto(toy_vault, capsys):
    """La exclusión es del par paper-sujeto: si la nota pertenece a otro, no se toca."""
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\ntags: [paper]\nstars: [tau Ceti]\n---\n# T\n",
        encoding="utf-8")
    triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic")
    out = capsys.readouterr().out
    assert "NO se borra" in out and "tau Ceti" in out
    assert (cfg.PAPERS / "2009Icar..201..504M.md").exists()


def test_drop_core_no_borra_la_nota_ya_extraida(toy_vault, capsys):
    """Trabajo pagado: una nota con `methods` poblado no se destruye en silencio, aunque el paper
    salga del sujeto."""
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\ntags: [paper]\nmethods: [pca]\n---\n# T\n",
        encoding="utf-8")
    triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic")
    assert "trabajo pagado" in capsys.readouterr().out
    assert (cfg.PAPERS / "2009Icar..201..504M.md").exists()


def test_drop_core_borra_el_stub_que_solo_era_de_este_sujeto(toy_vault, capsys):
    """Sin extracción y sin otro dueño es un stub del sujeto que se está limpiando: si queda, el
    lint lo reporta como paper sin destino o como nota huérfana."""
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\ntags: [paper]\nmethods: []\n---\n# T\n",
        encoding="utf-8")
    triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic")
    assert not (cfg.PAPERS / "2009Icar..201..504M.md").exists()


def test_el_candidato_sin_abstract_se_marca_en_el_listado(toy_vault, capsys, monkeypatch):
    """#86: acá se está decidiendo si el paper entra, y uno sin abstract se juzgó con título +
    keywords y nada más. Sin la marca, su veredicto se lee igual de firme que el de los demás.

    @inv INV-110"""
    linea = triage.row({"bibcode": "1968Old...1..1A", "title": "Photoelectric observations",
                       "citation_count": 3, "facets": ["rv"], "sin_abstract": True},
                       "Estrella Test")
    assert "⚠sin-abstract" in linea
    assert "⚠sin-abstract" not in triage.row(
        {"bibcode": "2020New...1..1A", "title": "T", "citation_count": 3, "facets": ["rv"]},
        "Estrella Test")


def test_prioridad_ordena_los_core_por_cuanto_del_objetivo_tocan(toy_vault, capsys, monkeypatch):
    """#87: `classify()` calcula cuántas facetas del objetivo toca cada paper, lo persiste — y nadie
    prioriza con eso. Un paper que toca 4 facetas y uno que toca la mínima para pasar el corte son
    indistinguibles para el paso más caro de la cadena, que es la extracción.

    Citas/año mide **atención de la comunidad**; el número de facetas mide **pertinencia a lo que
    esta bóveda quiere saber**, que es la pregunta que la priorización tiene que responder. Y sale
    gratis: ya está computada. Es además la única señal que no hereda el sesgo de edad de #79.

    @inv INV-111"""
    build = cfg.ROOT / "build" / "gp"
    build.mkdir(parents=True, exist_ok=True)
    (build / "ads.json").write_text(json.dumps({"records": [
        {"bibcode": "2020Cuatro..1..1A", "title": "cuatro", "relevant": True,
         "facets": ["rv", "actividad", "method", "gp"], "citation_count": 1},
        {"bibcode": "2020Una.....1..1A", "title": "una", "relevant": True,
         "facets": ["rv"], "citation_count": 900},
        {"bibcode": "2020Dos.....1..1A", "title": "dos", "relevant": True,
         "facets": ["rv", "gp"], "citation_count": 10},
        {"bibcode": "2020NoCore..1..1A", "title": "fuera", "relevant": False,
         "facets": [], "citation_count": 5000},
    ]}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["triage.py", "gp", "--prioridad"])
    triage.main()
    out = capsys.readouterr().out
    orden = [l for l in out.splitlines() if "2020" in l]
    assert [l.split()[-2] if False else l for l in orden]  # legibilidad
    assert orden[0].count("2020Cuatro") == 1, "primero el que más facetas toca"
    assert "2020Una" in orden[2] or "2020Una" in orden[-1], "las citas no mandan acá"
    assert not any("NoCore" in l for l in orden), "sólo los core: es la cola de EXTRACCIÓN"


def test_tema_meta_resuelve_el_concept_y_tolera_una_estrella(toy_vault):
    """`thesis_links` guarda el **`concept`**, no el slug, así que resolver la entrada del tema es
    lo que hace que el retro-linkeo apunte a la nota que existe. Y sobre una estrella (o un slug que
    no existe) devuelve `{}` en vez de explotar: los dos carriles del triage comparten este camino.

    Sobrevivía a la mutación: romperla no ponía rojo ningún test."""
    write_yaml(cfg.THEMES_YAML, {"gp": {"title": "GP", "area": "methods",
                                        "concept": "procesos-gaussianos"}})
    assert triage._tema_meta("gp").get("concept") == "procesos-gaussianos"
    assert triage._tema_meta("test_star") == {}, "una estrella no es un tema: {} , no una excepción"
    assert triage._tema_meta("no-existe") == {}


def test_prioridad_agrupa_por_puerta_en_un_tema(toy_vault, capsys, monkeypatch):
    """#126: en un tema de método, la pregunta útil no es paper por paper sino **por política**:
    «¿querés sólo los fundacionales de su campo, o también las aplicaciones astro?».

    La puerta que admitió a cada uno ya está en el registro (`puertas`), así que el listado puede
    agruparse y proponerse una vez, en vez de reconstruirse a ojo cada corrida.  @inv INV-116"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "facet": "independent component",
                                         "fundacional_min_citas": 2000}})
    build = cfg.ROOT / "build" / "ica"
    build.mkdir(parents=True, exist_ok=True)
    (build / "ads.json").write_text(json.dumps({"records": [
        {"bibcode": "2000Hyv", "title": "ICA: algorithms", "relevant": True,
         "facets": ["method"], "citation_count": 9000, "puertas": ["fundacional"]},
        {"bibcode": "2019Astro", "title": "ICA en actividad estelar", "relevant": True,
         "facets": ["rv", "actividad"], "citation_count": 3, "puertas": ["astro"]},
        {"bibcode": "2021Ambas", "title": "ICA para RV, muy citado", "relevant": True,
         "facets": ["rv"], "citation_count": 5000, "puertas": ["fundacional", "astro"]},
    ]}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["triage.py", "ica", "--prioridad"])
    triage.main()
    out = capsys.readouterr().out
    assert "fundacional" in out and "astro" in out
    assert "1 sólo fundacional" in out or "fundacional (1)" in out or "· fundacional" in out
    assert "política" in out.lower(), "propone elegir por política, no paper por paper"


def test_el_listado_del_triage_ordena_por_tasa_no_por_citas_crudas(toy_vault, capsys, monkeypatch):
    """#79, la cuarta fuga de ranking — la última que quedaba con orden crudo.

    La cuenta de citas está sesgada por la **edad**: un paper viejo tuvo más tiempo de acumularlas.
    En el triage eso importa especialmente porque acá se decide **qué entra al corpus**, y un
    candidato reciente y pertinente queda sistemáticamente abajo del corte visual.

    Se usa la política ÚNICA de `lib_config.sort_by_citation_rate`, que ya ordena el barrido y el
    apéndice de excluidos: tres `sort(key=…)` inline en archivos distintos era garantía de que
    cambiar uno dejara los otros viejos sin que nadie lo notara.  @inv INV-120"""
    build = cfg.ROOT / "build" / "test_star"
    build.mkdir(parents=True, exist_ok=True)
    (build / "ads.json").write_text(json.dumps({"records": [], "candidates": [
        {"bibcode": "1995Viejo..1..1A", "title": "viejo", "citation_count": 300, "year": 1995},
        {"bibcode": "2025Nuevo..1..1A", "title": "nuevo", "citation_count": 60, "year": 2025},
    ]}), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["triage.py", "test_star"])
    triage.main()
    out = capsys.readouterr().out
    pos_nuevo, pos_viejo = out.find("2025Nuevo"), out.find("1995Viejo")
    assert pos_nuevo >= 0 and pos_viejo >= 0
    assert pos_nuevo < pos_viejo, ("60 citas en 1 año es más tasa que 300 en 30: el orden crudo "
                                   "esconde al reciente, que es el que menos tiempo tuvo")


def test_drop_core_avisa_de_los_wikilinks_que_deja_rotos(toy_vault, capsys):
    """Issue #132 — `drop_core` borra la nota de un paper **citado en prosa por una ficha viva** y
    no avisaba: `grep -c '\\[\\[' scripts/triage.py` → 0. El próximo `lint` bloquea por *wikilinks
    rotos* (INV-02, P0) y la operación que lo causó no dejaba ningún puntero.

    Su hermano `entity.py delete` (`scripts/entity.py:320-323`, cubierto por INV-19) ya lo hace, y
    con el criterio correcto: **no** se reparan solos —eso sería decidir por el usuario qué decía
    esa frase— se los deja rotos y **visibles**."""
    # #695 — el sujeto se resuelve con `subject_slug`, que sólo conoce lo DECLARADO: un `ica` sin
    # entrada en `themes.yaml` es «otro dueño» y la nota no se borra (la dirección segura).
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods"}})
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2009Icar..201..504M.txt").write_text("x", encoding="utf-8")
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\nthesis_links: [ica]\nmethods: []\ntags: [paper]\n---\n# x\n",
        encoding="utf-8")
    ficha = cfg.STARS / "tau_ceti.md"
    ficha.parent.mkdir(parents=True, exist_ok=True)
    ficha.write_text("---\nname: tau Cet\nslug: tau_ceti\ntags: [star]\n---\n\n"
                     "El bisector es plano [[2009Icar..201..504M]].\n", encoding="utf-8")

    assert triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic") == 0
    out = capsys.readouterr().out
    assert not (cfg.PAPERS / "2009Icar..201..504M.md").exists(), "la nota sí se borra"
    assert "ROTO" in out and "tau_ceti.md" in out, \
        "y la operación que los rompió deja el puntero de qué hay que reparar"


def test_drop_core_no_avisa_de_wikilinks_cuando_no_borro_la_nota(toy_vault, capsys):
    """La otra mitad de #132: si la nota **no** se borra —pertenece a otro sujeto o tiene extracción
    encima— no hay wikilink roto, y un aviso ahí sería ruido fijo sobre una operación correcta."""
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2009Icar..201..504M.txt").write_text("x", encoding="utf-8")
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\nthesis_links: [ica, otro]\nmethods: []\ntags: [paper]\n---\n# x\n",
        encoding="utf-8")
    ficha = cfg.STARS / "tau_ceti.md"
    ficha.parent.mkdir(parents=True, exist_ok=True)
    ficha.write_text("---\nname: tau Cet\nslug: tau_ceti\ntags: [star]\n---\n\n"
                     "Cita [[2009Icar..201..504M]].\n", encoding="utf-8")
    assert triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic") == 0
    out = capsys.readouterr().out
    assert (cfg.PAPERS / "2009Icar..201..504M.md").exists()
    assert "ROTO" not in out


# ── #189 · el marcador de nota distingue TRES estados, no dos ────────────────────────────────────

def _nota_con_vistas(stem, vistas, *, stars=("Otra Estrella",)):
    """Nota de paper con `vistas[]` puesto a mano (o sin el campo, si `vistas is None`)."""
    from conftest import mk_note
    fm = {"tags": ["paper"], "bibcode": stem, "stars": list(stars)}
    if vistas is not None:
        fm["vistas"] = vistas
    return mk_note(cfg.PAPERS, stem, fm)


def test_la_nota_leida_desde_otro_eje_no_se_marca_como_leida(toy_vault, monkeypatch, capsys):
    """#189: que la nota EXISTA significa que alguien la creó, no que alguien la haya leído desde
    ESTE sujeto — `make_notes` mergea los seeds add-only sin leer nada. El `◆` afirmaba «bajado y
    extraído» sobre 141 de 908 notas que ningún segundo eje leyó nunca."""
    _nota_con_vistas("2020a....1A",
                     [{"sujeto": "Otra Estrella", "tipo": "star", "fecha": "2026-08-01"}])
    write_ads(toy_vault, candidates=[cand("2020a....1A", "leído desde otro eje", cites=9)])
    assert run_main(monkeypatch, ["test_star", "--report"]) == 0
    out = capsys.readouterr().out
    assert "◇ 2020a....1A" in out and "◆ 2020a....1A" not in out
    assert "hay que leerlo" in out, "el estado del medio tiene que decir qué falta hacer"
    md = (cfg.ROOT / "outputs" / "triage-test_star.md").read_text(encoding="utf-8")
    assert "| 9 | ◇ |" in md
    assert "hay que leerlo" in md, "la leyenda de la tabla afirmaba «bajado y extraído»"


def test_la_vista_fechada_de_este_sujeto_si_afirma_la_lectura(toy_vault, monkeypatch, capsys):
    """El primer estado: hay vista de ESTE sujeto, con fecha → sí se leyó desde acá."""
    _nota_con_vistas("2020a....1A",
                     [{"sujeto": "Otra Estrella", "tipo": "star", "fecha": "2026-08-01"},
                      {"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-02"}])
    write_ads(toy_vault, candidates=[cand("2020a....1A", "leído desde acá", cites=9)])
    assert run_main(monkeypatch, ["test_star", "--report"]) == 0
    out = capsys.readouterr().out
    assert "◆ 2020a....1A" in out and "◇ 2020a....1A" not in out
    md = (cfg.ROOT / "outputs" / "triage-test_star.md").read_text(encoding="utf-8")
    assert "| 9 | ◆ |" in md


def test_la_vista_sin_fecha_no_afirma_la_lectura(toy_vault, monkeypatch, capsys):
    """Contra-caso: el stub NACE con la vista de su sujeto y SIN `fecha` (`make_notes`), y el lint
    la reporta como «declarada y sin hacer». Tomarla como lectura reintroduciría el mismo defecto
    bajo otro nombre."""
    _nota_con_vistas("2020a....1A", [{"sujeto": "Estrella Test", "tipo": "star"}])
    write_ads(toy_vault, candidates=[cand("2020a....1A", "vista declarada, sin leer", cites=9)])
    assert run_main(monkeypatch, ["test_star"]) == 0
    out = capsys.readouterr().out
    assert "◇ 2020a....1A" in out and "◆ 2020a....1A" not in out


def test_el_candidato_sin_nota_no_lleva_ninguna_marca(toy_vault, monkeypatch, capsys):
    """Contra-caso del otro lado: sin nota es un candidato nuevo — ni `◆` ni `◇`."""
    write_ads(toy_vault, candidates=[cand("2020b....1B", "candidato nuevo", cites=1)])
    assert run_main(monkeypatch, ["test_star", "--report"]) == 0
    out = capsys.readouterr().out
    assert "◆ 2020b....1B" not in out and "◇ 2020b....1B" not in out
    md = (cfg.ROOT / "outputs" / "triage-test_star.md").read_text(encoding="utf-8")
    assert "| 1 |  |" in md


def test_el_encabezado_cuenta_los_tres_estados_por_separado(toy_vault, monkeypatch, capsys):
    """El contador de `main` colapsaba los dos primeros en «ya con nota, vía otro slug»."""
    _nota_con_vistas("2020a....1A",
                     [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-02"}])
    _nota_con_vistas("2020b....1B",
                     [{"sujeto": "Otra Estrella", "tipo": "star", "fecha": "2026-08-01"}])
    write_ads(toy_vault, candidates=[cand("2020a....1A", "leído", cites=9),
                                     cand("2020b....1B", "otro eje", cites=5),
                                     cand("2020c....1C", "nuevo", cites=1)])
    assert run_main(monkeypatch, ["test_star"]) == 0
    out = capsys.readouterr().out
    assert "3 candidatos pendientes" in out
    assert "◆ 1" in out and "◇ 1" in out
    assert "ya con nota en la bóveda, vía otro slug" not in out, \
        "esa era la afirmación falsa: nota ≠ lectura"


def test_en_un_tema_la_vista_es_del_concept_no_del_slug(toy_vault, monkeypatch, capsys):
    """El sujeto que los papers usan en `thesis_links[]`/`vistas[]` es el `concept`, no el slug —
    el mismo predicado que `_tema_meta` resuelve para el retro-linkeo."""
    from conftest import write_yaml
    write_yaml(cfg.THEMES_YAML, {"gp": {"title": "GP", "area": "methods",
                                        "concept": "procesos-gaussianos"}})
    _nota_con_vistas("2020a....1A",
                     [{"sujeto": "procesos-gaussianos", "tipo": "theme", "fecha": "2026-08-01"}],
                     stars=())
    _nota_con_vistas("2020b....1B", [{"sujeto": "gp", "tipo": "theme", "fecha": "2026-08-01"}],
                     stars=())
    write_ads(toy_vault, slug="gp", candidates=[cand("2020a....1A", "leído desde el concept"),
                                                cand("2020b....1B", "vista con el slug")])
    assert run_main(monkeypatch, ["gp"]) == 0
    out = capsys.readouterr().out
    assert "◆ 2020a....1A" in out
    assert "◇ 2020b....1B" in out, "el slug no es el sujeto: no puede leerse como lectura hecha"


def test_las_vistas_mal_formadas_no_tumban_el_triage_ni_afirman_lectura(toy_vault, monkeypatch,
                                                                       capsys):
    """`load_vistas` levanta `VistasError` sobre una forma inválida. Acá el triage no puede afirmar
    la lectura (la reporta el lint), pero tampoco puede caerse: sólo está listando candidatos."""
    _nota_con_vistas("2020a....1A", "Estrella Test")
    write_ads(toy_vault, candidates=[cand("2020a....1A", "vistas rotas", cites=9)])
    assert run_main(monkeypatch, ["test_star"]) == 0
    assert "◇ 2020a....1A" in capsys.readouterr().out


def test_note_state_y_subject_name_son_la_pieza_unica(toy_vault):
    """Las tres superficies (`row`, `report`, el contador de `main`) preguntan lo MISMO, así que la
    pregunta vive en una sola función: tres copias es la garantía de que una envejezca."""
    from conftest import write_yaml
    _nota_con_vistas("2020a....1A",
                     [{"sujeto": "Estrella Test", "tipo": "star", "fecha": "2026-08-02"}])
    assert triage.note_state("2020a....1A", "Estrella Test") == triage.READ_HERE
    assert triage.note_state("2020a....1A", "Otro Sujeto") == triage.OTHER_AXIS
    assert triage.note_state("2020z....9Z", "Estrella Test") == triage.NO_NOTE
    assert triage.subject_name("test_star") == "Estrella Test"
    write_yaml(cfg.THEMES_YAML, {"gp": {"title": "GP", "area": "methods",
                                        "concept": "procesos-gaussianos"}})
    assert triage.subject_name("gp") == "procesos-gaussianos"
    assert triage.subject_name("no-existe") == "no-existe", \
        "sin sujeto resoluble no se explota: se lista igual, con el slug como nombre"


def test_reporte_ya_no_es_un_via_valido(monkeypatch):
    """#206 — `reporte` y `usuario` eran la misma decisión: en los dos casos el paper lo trajo una
    persona y no salió de ninguna query. Partirla obligaba a sumar dos casilleros para contestar la
    única pregunta que `via` existe para contestar. El documento de origen lo lleva `motivo`, que es
    obligatorio y dice CUÁL."""
    with pytest.raises(SystemExit, match="vocabulario cerrado"):
        triage.accept_source("ica", ["10.1/x"], "reporte", "vino del reporte de Undermind")
    # #628 — una sola definición, en `cfg`, junto a `EXTRA_CORE_VIA`; el lint lee la misma
    assert cfg.SOURCES_VIA == ("usuario", "descubrimiento")
    import lint
    assert not hasattr(lint, "VIA_FUENTE_OK") and not hasattr(triage, "VIA_FUENTE")


def test_drop_normaliza_como_su_gemelo_drop_source(toy_vault, monkeypatch, capsys):
    """AUD-151 — `drop_source` normalizaba clave y motivo y `drop` no.

    Un bibcode con espacios (lo normal al pegar de una terminal) se persistía verbatim: la clave
    guardada no matcheaba ninguna, el candidato real seguía en la cola y `n_dropped` contaba el
    descarte inefectivo, así que la cabecera publicaba «N descartados» sobre uno que no lo estaba.
    Y un `--reason "   "` pasaba, dejando el juicio sin el motivo que #51 existe para conservar."""
    write_ads(toy_vault, candidates=[cand("2019A....1A")])
    assert run_main(monkeypatch, ["test_star", "--drop", "  2019A....1A  ",
                                  "--reason", "  ruido  "]) == 0
    d = cfg.load_decisiones("test_star")
    assert list(d) == ["2019A....1A"] and d["2019A....1A"]["motivo"] == "ruido"

    with pytest.raises(SystemExit, match="--reason con contenido"):
        run_main(monkeypatch, ["test_star", "--drop", "2020B....1B", "--reason", "   "])


def test_drop_core_no_borra_la_nota_del_falso_positivo(toy_vault, capsys):
    """#215 — el caso que `methods` no puede ver: un FALSO POSITIVO de polisemia se leyó entero y
    volvió con `methods` vacío, porque el método del paper no es el del tema. `methods` es lo que la
    lectura ENCONTRÓ; `vistas[].fecha` es lo que dice que la lectura OCURRIÓ. Con sólo el primer
    proxy la guarda protegía al revés de donde importa: medido en `ica`, borró 9 notas de ~100
    líneas cada una —su vista documentaba POR QUÉ el paper no era del tema— informando que no había
    extracción que perder."""
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\ntags: [paper]\nmethods: []\n"
        "vistas:\n- sujeto: ica\n  tipo: theme\n  fecha: '2026-08-28'\n---\n# T\n",
        encoding="utf-8")
    triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic")
    assert "trabajo pagado" in capsys.readouterr().out
    assert (cfg.PAPERS / "2009Icar..201..504M.md").exists()


def test_drop_core_si_borra_la_vista_sembrada_sin_fecha(toy_vault, capsys):
    """La otra mitad del par, y es la que hace que la guarda siga siendo una guarda: el stub nace
    con la vista de su sujeto y SIN fecha (la ausencia es *no consta*, #188). Esa nota no costó una
    lectura, así que se borra como cualquier stub — si `vistas[]` a secas alcanzara, `drop_core` no
    borraría nunca nada."""
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\ntags: [paper]\nmethods: []\n"
        "vistas:\n- sujeto: ica\n  tipo: theme\n---\n# T\n", encoding="utf-8")
    triage.drop_core("ica", ["2009Icar..201..504M"], "off-topic")
    assert not (cfg.PAPERS / "2009Icar..201..504M.md").exists()


# ── #217 · la nota conservada no queda apuntando al vacío ────────────────────

def _nota_con_artefactos(bib, slug, *, otro_slug=None, extra_fm=""):
    """Nota de paper con `pdf:`/`fulltext:` + link de cabecera, y los archivos en disco."""
    for base, suf, cont in ((cfg.PDFS, ".pdf", b"%PDF"), (cfg.FULLTEXT, ".txt", None)):
        for s in filter(None, (slug, otro_slug)):
            (base / s).mkdir(parents=True, exist_ok=True)
            p = base / s / f"{bib}{suf}"
            p.write_bytes(cont) if cont else p.write_text("texto", encoding="utf-8")
    (cfg.PAPERS / f"{bib}.md").write_text(
        f"---\nbibcode: {bib}\ntags: [paper]\nstars: [tau Ceti]\n"
        f"methods: [ICA]\n{extra_fm}"
        f"pdf: ../../raw/pdfs/{slug}/{bib}.pdf\n"
        f"fulltext: ../../raw/fulltext/{slug}/{bib}.txt\nfulltext_source: pdftotext\n---\n"
        f"# {bib}\n\n· ADS: `{bib}` · [📄 PDF](../../raw/pdfs/{slug}/{bib}.pdf)\n",
        encoding="utf-8")


def test_drop_core_anula_los_punteros_de_la_nota_que_conserva(toy_vault, capsys):
    """#217 — `drop_core` borra SIEMPRE el PDF y el `.txt` y A VECES conserva la nota (otro sujeto,
    o extracción paga). En ese segundo caso la nota quedaba afirmando `pdf: …/<bib>.pdf` sobre un
    archivo que ya no existe, y los dos campos son por contrato VERDAD DE DISCO.

    Antes de #215 el drift se curaba solo en el próximo `make_notes`; el fix de #215 filtra los
    dropeados antes de escribir notas —correcto: no queremos resucitar el dropeado— así que esas
    notas no vuelven a pasar por el re-estampado nunca más y el drift pasó de transitorio a
    PERMANENTE. La limpieza la hace quien borró, que es el único que sabe qué borró."""
    _nota_con_artefactos("2021PASP..133g4501V", "ica")
    triage.drop_core("ica", ["2021PASP..133g4501V"], "off-topic por polisemia")
    txt = (cfg.PAPERS / "2021PASP..133g4501V.md").read_text(encoding="utf-8")
    assert "pdf: null" in txt and "fulltext: null" in txt, txt
    assert "[📄 PDF]" not in txt, "el link de cabecera es metadata derivada del campo `pdf`"
    assert "NO se borra" in capsys.readouterr().out


def test_drop_core_repunta_a_la_copia_de_otro_slug(toy_vault, capsys):
    """#217 punto 2 — NO es un null a ciegas: un paper que vive bajo varios slugs puede conservar
    su copia bajo otro, y el campo es estable por diseño (INV-23). Se repunta, no se anula."""
    _nota_con_artefactos("2021PASP..133g4501V", "ica", otro_slug="tau-ceti")
    triage.drop_core("ica", ["2021PASP..133g4501V"], "off-topic acá, core allá")
    txt = (cfg.PAPERS / "2021PASP..133g4501V.md").read_text(encoding="utf-8")
    assert "pdf: ../../raw/pdfs/tau-ceti/2021PASP..133g4501V.pdf" in txt, txt
    assert "fulltext: ../../raw/fulltext/tau-ceti/2021PASP..133g4501V.txt" in txt, txt
    assert "[📄 PDF](../../raw/pdfs/tau-ceti/" in txt


def test_drop_core_no_toca_la_vista_ni_la_extraccion(toy_vault, capsys):
    """#217 punto 3 — la lectura ocurrió y sus localizadores de página siguen siendo válidos; lo
    que cambió es que ya no hay contra qué re-verificarla. Eso es un hallazgo, no una corrección."""
    _nota_con_artefactos("2021PASP..133g4501V", "ica",
                         extra_fm="vistas:\n  - {sujeto: ica, tipo: theme, fecha: 2026-08-29}\n")
    triage.drop_core("ica", ["2021PASP..133g4501V"], "off-topic")
    txt = (cfg.PAPERS / "2021PASP..133g4501V.md").read_text(encoding="utf-8")
    assert "fecha: 2026-08-29" in txt and "methods: [ICA]" in txt


def test_el_drop_deja_paso_en_la_cadena(toy_vault, monkeypatch, capsys):
    """#231 / D-57 — «cada script se estampa a sí mismo, así que un paso corrido a mano deja rastro
    en vez de leerse como un corte». `triage.py` era el que no lo hacía: medido en una bóveda real,
    21 corridas de `--drop-core`/`--drop` no dejaron un solo paso. El juicio no se perdía —vive en
    `decisiones`, con fecha— pero sí CUÁNDO se aplicó respecto de las corridas de `make_notes`, que
    es justo lo que explica una bóveda con 32 notas para 30 papers."""
    write_ads(toy_vault, candidates=[cand("2020a....1A", "ruido", cites=1)])
    assert run_main(monkeypatch, ["test_star", "--drop", "2020a....1A",
                                  "--reason", "no habla del sujeto"]) == 0
    pasos = [p.get("paso") for p in cfg.load_cadena("test_star")]
    assert "triage" in pasos, pasos


def test_el_triage_que_rehusa_NO_estampa_paso(toy_vault, monkeypatch, capsys):
    """#231, el simétrico: sólo al salir 0. Una corrida que no curó nada y estampa igual mete en la
    cadena un paso que no ocurrió — que es el falso positivo que D-57 existe para no producir."""
    import discover
    monkeypatch.setattr(discover, "_json", lambda url: None)      # el DOI no resuelve
    assert run_main(monkeypatch, ["test_star", "--accept-source", "10.1/no-existe",
                                  "--via", "usuario", "--reason", "canon"]) != 0
    assert [p.get("paso") for p in cfg.load_cadena("test_star")] == [], \
        "una corrida que no curó nada mete en la cadena un paso que no ocurrió"


# ── #331 · el próximo paso que se imprime tiene que CORRER ────────────────────
def test_el_proximo_paso_de_la_sintesis_lleva_theme_en_un_TEMA(toy_vault, monkeypatch, capsys):
    """`--sintesis` es el ÚNICO canal de la tercera fecha de la cabecera (INV-82), y cerraba
    mandando `make_notes.py <slug>` sin `--theme`: en un tema ese comando muere con un `KeyError`
    crudo que manda definir en `stars.yaml` un slug que está bien definido en `themes.yaml`
    (medido: 2 de 3 sujetos de una bóveda real). Un remedio impreso que no corre deja el hallazgo
    del lint sin forma de cerrarse salvo que el operador sepa agregar el flag a mano.

    @inv INV-141"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "query": "independent component"}})
    assert run_main(monkeypatch, ["ica", "--sintesis"]) == 0
    assert "`python scripts/make_notes.py ica --theme`" in capsys.readouterr().out


def test_el_proximo_paso_de_la_sintesis_NO_lleva_theme_en_una_ESTRELLA(toy_vault, monkeypatch,
                                                                       capsys):
    """El simétrico: el flag se RESUELVE, no se pega siempre — con `--theme` sobre una estrella el
    comando muere igual, por la otra config."""
    assert run_main(monkeypatch, ["test_star", "--sintesis"]) == 0
    out = capsys.readouterr().out
    assert "`python scripts/make_notes.py test_star`" in out and "--theme" not in out


def test_550_la_sintesis_se_ESTAMPA_en_la_ficha_que_existe(toy_vault, monkeypatch, capsys):
    """#550 — el paso que declara la fecha la estampa: imprimir el comando dejaba la cabecera sin
    ella cada vez que nadie lo corría (la familia de la fecha de verificación)."""
    nota = cfg.STARS / "test_star.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text(f"---\ntags: [star]\n---\n\n{cfg.GENERATOR_LINE}9.9.9._\n\n# X\n",
                    encoding="utf-8")
    assert run_main(monkeypatch, ["test_star", "--sintesis", "--n-papers", "3"]) == 0
    estado = [l for l in nota.read_text(encoding="utf-8").split("\n") if l.startswith("> _Estado")]
    assert len(estado) == 1 and "síntesis " in estado[0] and "(3 papers)" in estado[0], estado
    assert "estampada en `test_star.md`" in capsys.readouterr().out


# ── #353 (T5b) · `--promote-source`: la fuente declarada que tenía bibcode ADS ──────────────────

def _fuente_off_ads(toy_vault):
    """Un tema con un item de `sources:` mal declarado (el caso de #353) y su stub con curación."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "source": "local-pdfs",
                                         "sources": [{"key": "2011Yang", "doi": "10.1371/x",
                                                      "author": "Yang", "year": 2011,
                                                      "pdf": "x.pdf", "via": "usuario",
                                                      "motivo": "extension de RAICAR"}]}})
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2011Yang.md").write_text(
        "---\nbibcode: 2011Yang\ntitle: 'RAICAR-N: a noise-aware extension'\nfirst_author: Yang\n"
        "n_authors: 1\nyear: 2011\ndoi: 10.1371/x\ncitation_count: 0\nsource_url: null\n"
        "accessed: null\nthesis_links: [ica]\nmethods: [RAICAR]\nrole: [aplicacion]\n"
        "no_vista:\n- sujeto: ica\n  motivo: eje de reproducibilidad, es su propio tema\n"
        "salvedades:\n- tipo: pdf_paginas\n  n: 12\n"
        "vistas:\n- sujeto: ica\n  tipo: theme\n"
        "keywords: []\n---\n\n# 2011Yang\n\n> _Generado con Almagesto v1_\n\n## Abstract\n"
        f"{cfg.ABSTRACT_PLACEHOLDER}\n\n## Vista — ica\n\nprosa.\n", encoding="utf-8")
    for base, ext in ((cfg.PDFS, ".pdf"), (cfg.FULLTEXT, ".txt")):
        (base / "ica").mkdir(parents=True, exist_ok=True)
        (base / "ica" / f"2011Yang{ext}").write_bytes(b"%PDF" if ext == ".pdf" else b"texto")
    (toy_vault.PAPERS / "otra.md").write_text("---\nbibcode: 2020X\n---\n\nver [[2011Yang]].\n",
                                             encoding="utf-8")


def _ads_record():
    return [{"bibcode": "2011PLoSO...627594P", "title": "A Simple and Objective Method for RSN Detection",
             "authors": ["Pendse, Gautam V.", "Borsook, David", "Becerra, Lino"], "year": "2011",
             "arxiv_id": None, "doi": "10.1371/journal.pone.0027594", "bibstem": "PLoSO",
             "citation_count": 23, "keyword": ["fMRI", "ICA"], "abstract": "RAICAR-N (N stands for null hypothesis test)…",
             "relevant": True}]


def test_promote_source_migra_preservando_la_curacion(toy_vault, monkeypatch, capsys):
    """#353 (T5b) — a mano son cinco pasos y se pierde curación en silencio (medido: el `no_vista`
    de la nota vieja, recuperado de `git show HEAD:`). Un comando: la nota, el hermano, los
    artefactos y los wikilinks se mueven SIN `versions[]` (la clave era errónea, #355), la
    metadata de catálogo viene de ADS, y `no_vista`/`salvedades`/`vistas`/`methods` quedan iguales."""
    import query_ads
    _fuente_off_ads(toy_vault)
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda bibs, via_de=None: _ads_record())
    assert triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P") == 0
    nueva = toy_vault.PAPERS / "2011PLoSO...627594P.md"
    assert nueva.exists() and not (toy_vault.PAPERS / "2011Yang.md").exists()
    fm = cfg.split_fm(nueva.read_text(encoding="utf-8"))
    assert fm["no_vista"] == [{"sujeto": "ica", "motivo": "eje de reproducibilidad, es su propio tema"}]
    assert fm["salvedades"] == [{"tipo": "pdf_paginas", "n": 12}] and fm["methods"] == ["RAICAR"]
    assert fm["vistas"] == [{"sujeto": "ica", "tipo": "theme"}] and fm["thesis_links"] == ["ica"]
    assert not fm.get("versions"), "clave errónea, no alias (#355)"
    assert fm["first_author"] == "Pendse, Gautam V." and fm["n_authors"] == 3
    assert fm["title"].startswith("A Simple") and fm["citation_count"] == 23 and fm["doi"].endswith("0027594")
    assert fm["keywords"] == ["fMRI", "ICA"] and fm["source_url"] is None
    assert "RAICAR-N (N stands for null hypothesis test)" in nueva.read_text(encoding="utf-8")
    assert (toy_vault.PDFS / "ica" / "2011PLoSO...627594P.pdf").exists()
    assert (toy_vault.FULLTEXT / "ica" / "2011PLoSO...627594P.txt").exists()
    assert "[[2011PLoSO...627594P]]" in (toy_vault.PAPERS / "otra.md").read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert "extra_core:" in out and "bibcode: 2011PLoSO...627594P" in out
    assert "extension de RAICAR" in out and "SACÁ el item `key: 2011Yang`" in out
    assert "⚠ corregido" in out, "la marca de #238 lista para pegar en el log (#355)"
    assert yaml.safe_load(cfg.THEMES_YAML.read_text(encoding="utf-8"))["ica"]["sources"], \
        "themes.yaml no se toca: la config es curada"


def test_694_promote_source_no_pega_la_plantilla_como_motivo(toy_vault, monkeypatch, capsys):
    """#694 — the item's `motivo` goes through `cfg.declared_motive`: a `<motivo>` left unfilled in
    `sources:` is no motive, and the printed `extra_core` must not carry it as one.  @inv INV-167"""
    import query_ads
    _fuente_off_ads(toy_vault)
    themes = yaml.safe_load(cfg.THEMES_YAML.read_text(encoding="utf-8"))
    themes["ica"]["sources"][0]["motivo"] = "<motivo>"
    write_yaml(cfg.THEMES_YAML, themes)
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda bibs, via_de=None: _ads_record())
    assert triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P") == 0
    out = capsys.readouterr().out
    assert "(promovido desde `sources:` `2011Yang`" in out and "<motivo>" not in out


def test_promote_source_sin_registro_ads_promueve_igual_y_avisa(toy_vault, monkeypatch, capsys):
    import query_ads
    _fuente_off_ads(toy_vault)
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda bibs, via_de=None: [])
    assert triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P") == 0
    fm = cfg.split_fm((toy_vault.PAPERS / "2011PLoSO...627594P.md").read_text(encoding="utf-8"))
    assert fm["first_author"] == "Yang" and fm["no_vista"]
    assert "ADS no devolvió" in capsys.readouterr().out


@pytest.mark.parametrize("key,bib,motivo", [
    ("2099Nadie", "2011PLoSO...627594P", "nada que promover"),
    ("2011Yang", "no-es-bibcode", "forma de bibcode"),
    ("2011Yang", "1999HyvarinenSurvey", "forma de bibcode"),     # #698: 19 chars, no es ADS
])
def test_promote_source_rehusa_lo_que_no_puede(toy_vault, monkeypatch, key, bib, motivo):
    import query_ads
    _fuente_off_ads(toy_vault)
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda *a, **k: pytest.fail("no llega a ADS"))
    with pytest.raises(SystemExit, match=motivo):
        triage.promote_source("ica", key, bib)


def test_promote_source_no_pisa_una_nota_que_ya_existe(toy_vault, monkeypatch):
    import query_ads
    _fuente_off_ads(toy_vault)
    (toy_vault.PAPERS / "2011PLoSO...627594P.md").write_text("---\nbibcode: 2011PLoSO...627594P\n---\n",
                                                             encoding="utf-8")
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda *a, **k: pytest.fail("no llega a ADS"))
    with pytest.raises(SystemExit, match="son dos notas del mismo trabajo"):
        triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P")


def test_main_promote_source_exige_bibcode(toy_vault, monkeypatch, capsys):
    """AUD-296 (F-06): con `ica` sin sembrar, el `SystemExit` lo daba «tema desconocido», no la
    guarda de `--bibcode`. Se siembra el tema y se exige el mensaje de argparse."""
    _fuente_off_ads(toy_vault)
    monkeypatch.setattr(sys, "argv", ["triage.py", "ica", "--promote-source", "2011Yang"])
    with pytest.raises(SystemExit):
        triage.main()
    assert "--bibcode" in capsys.readouterr().err


def test_promote_source_sin_nota_manda_a_editar_la_config(toy_vault, monkeypatch):
    import query_ads
    _fuente_off_ads(toy_vault)
    (toy_vault.PAPERS / "2011Yang.md").unlink()
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda *a, **k: pytest.fail("no llega a ADS"))
    with pytest.raises(SystemExit, match="no existe"):
        triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P")


def test_promote_source_grita_si_perdio_curacion(toy_vault, monkeypatch, capsys):
    """La promesa del comando es no perder curación; si el renombre la perdiera, se dice con el
    remedio (rc 1), nunca en silencio — que es lo que pasó a mano."""
    import query_ads
    _fuente_off_ads(toy_vault)
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda bibs, via_de=None: [])

    def rename_que_pierde(key, bib, *, fix_key=False):
        (toy_vault.PAPERS / "2011Yang.md").unlink()
        (toy_vault.PAPERS / f"{bib}.md").write_text(
            f"---\nbibcode: {bib}\nfirst_author: Yang\n---\n\n## Abstract\n\nx\n", encoding="utf-8")
    monkeypatch.setattr(make_notes_mod, "rename_paper", rename_que_pierde)
    assert triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P") == 1
    assert "PERDIÓ curación" in capsys.readouterr().out


def test_promote_source_imprime_un_extra_core_que_parsea_como_yaml(toy_vault, monkeypatch, capsys):
    """Validación en la instancia: `motivo:` salía sin indentar; pegado tal cual rompía el YAML."""
    import query_ads
    _fuente_off_ads(toy_vault)
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda bibs, via_de=None: [])
    triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P")
    out = capsys.readouterr().out
    bloque = out[out.index("  extra_core:"):out.index("\n  \u2192")]
    bloque = "\n".join(ln.split("   # ")[0] for ln in bloque.split("\n"))
    data = yaml.safe_load(bloque)
    assert data["extra_core"][0]["bibcode"] == "2011PLoSO...627594P"
    m = data["extra_core"][0]["motivo"]
    assert "extension de RAICAR" in m and "2011Yang" in m


# ── Auditoría 2026-09-04 · tests rojos (xfail estricto) ─────────────────────────────────────────

# AUD-219 — cerrado en la pasada de fix de la auditoría 2026-09-04
def test_AUD219_drop_core_borra_el_stub_que_solo_era_de_esta_ESTRELLA(toy_vault, capsys):
    """AUD-219 — `stars:` lleva el nombre (`Estrella Test`) y `drop_core` lo compara contra el slug
    (`test_star`): el propio sujeto cuenta como «otro dueño» y el stub queda para siempre."""
    (cfg.PAPERS / "2009Icar..201..504M.md").write_text(
        "---\nbibcode: 2009Icar..201..504M\ntags: [paper]\nstars: [Estrella Test]\nmethods: []\n"
        "vistas:\n- sujeto: Estrella Test\n  tipo: star\n---\n# T\n", encoding="utf-8")
    triage.drop_core("test_star", ["2009Icar..201..504M"], "off-topic")
    assert not (cfg.PAPERS / "2009Icar..201..504M.md").exists(), capsys.readouterr().out


# ── #512 · aceptar el preprint: snippet listo para pegar ────────────────────
def test_512_acepta_preprint_imprime_el_bloque_y_no_escribe(toy_vault, capsys):
    antes = toy_vault.STARS_YAML.read_text(encoding="utf-8")
    rc = triage.acepta_preprint("test_star", ["2014MNRAS.437.3540F", "2023arXiv230112345X"],
                                "OUP devuelve 403")
    out = capsys.readouterr().out
    assert rc == 0 and toy_vault.STARS_YAML.read_text(encoding="utf-8") == antes
    assert "entrada `Estrella Test` de vault/config/stars.yaml" in out
    assert "  - bibcode: 2014MNRAS.437.3540F" in out and "OUP devuelve 403" in out
    assert "2023arXiv230112345X: no tiene versión publicada" in out
    # lo impreso es lo que el loader acepta (forma dura): pegarlo no aborta la próxima corrida
    bloque = yaml.safe_load(out[out.index("acepta_preprint:"):].split("\n  →")[0])
    assert cfg.load_acepta_preprint(bloque, entry="test_star")[0]["bibcode"] == "2014MNRAS.437.3540F"


def test_512_acepta_preprint_exige_motivo(toy_vault):
    with pytest.raises(SystemExit):
        triage.acepta_preprint("test_star", ["2014MNRAS.437.3540F"], "")


def test_583_accept_key_acepta_la_clave_off_ADS_y_cierra_fuera_del_registro(toy_vault, monkeypatch):
    """#583 — la clave sintética leída para el sujeto fuera de su registro no tenía carril:
    `extra_core` la manda a ADS (`missing`) y `sources:` re-declara el item del tema dueño. La
    decisión `aceptado` (carril `sujeto`) la cubre en el universo, y ningún lector de descartes la
    toma por uno."""
    from conftest import seed_outside_registry
    import make_notes as mn
    fms = seed_outside_registry()
    (cfg.PAPERS / "2023C.md").write_text("---\ntags: [paper]\n---\n", encoding="utf-8")
    assert mn.outside_registry("drs", "theme", fms) == ["2023C"]
    with pytest.raises(SystemExit):                               # sin motivo
        run_main(monkeypatch, ["drs", "--accept-key", "2023C"])
    assert run_main(monkeypatch, ["drs", "--accept-key", "2023C", "--reason", "leído para drs"]) == 0
    d = cfg.load_decisiones("drs")["2023C"]
    assert (d["decision"], d["origen"], d["motivo"]) == ("aceptado", "sujeto", "leído para drs")
    assert mn.outside_registry("drs", "theme", fms) == []
    # rehúsa sin escribir nada: bibcode ADS, nota inexistente, o pisar un descarte (D-52)
    for clave in ("2023ApJ...900..123X", "2099Nadie", "2018D"):
        (cfg.PAPERS / "2018D.md").write_text("---\ntags: [paper]\n---\n", encoding="utf-8")
        with pytest.raises(SystemExit):
            run_main(monkeypatch, ["drs", "--accept-key", clave, "--reason", "m"])
    assert cfg.load_decisiones("drs")["2018D"]["decision"] == "descartado"


def test_AUD612_accept_key_conserva_la_decision_previa(toy_vault, monkeypatch, capsys):
    """AUD-612 — pisaba una decisión no-`descartado` en silencio: una `anulada` perdía su `previa`
    (D-52) y un `aceptado` su motivo y fecha. Y contaba las claves repetidas."""
    from conftest import seed_outside_registry
    seed_outside_registry()
    (cfg.PAPERS / "2023C.md").write_text("---\ntags: [paper]\n---\n", encoding="utf-8")
    assert run_main(monkeypatch, ["drs", "--accept-key", "2023C", "2023C", "--reason", "primera"]) == 0
    assert "  1 clave(s) aceptada(s)" in capsys.readouterr().out
    assert run_main(monkeypatch, ["drs", "--accept-key", "2023C", "--reason", "segunda"]) == 0
    d = cfg.load_decisiones("drs")["2023C"]
    assert d["motivo"] == "segunda" and d["previa"]["motivo"] == "primera"
    assert "ya tenía decisión" in capsys.readouterr().out


def test_626_accept_source_imprime_YAML_no_repr_de_python(monkeypatch, capsys):
    """#626 — `title`/`venue`/`motivo` salían con `!r` de Python: una comilla simple del título
    (`'s`) daba `"…"` con escapes de Python, y un motivo multilínea, `'a\\nb'` literal."""
    import discover
    w = dict(_work(), title="Comon's ICA: a new concept, {really} #1")
    monkeypatch.setattr(discover, "_json", lambda url: w)
    monkeypatch.setattr(discover, "resolve_pdf", lambda doi, title=None: (None, "sin copia"))
    motivo = "canon\ndel método: con , { } #"
    assert triage.accept_source("ica", ["10.1/x"], "usuario", motivo) == 0
    out = capsys.readouterr().out
    bloque = out[out.index("  sources:"):out.index("\n  →")]
    e = yaml.safe_load(bloque)["sources"][0]
    assert e["title"] == w["title"] and e["motivo"] == motivo and e["venue"] == "Signal Processing"
    assert e["pending"] == "paywall" and e["via"] == "usuario"


def test_626_promote_source_conserva_el_motivo_real_y_el_pdf_source(toy_vault, monkeypatch, capsys):
    """Condición de la verificación de P5: vía el snippet canónico, sin perder el `motivo` de la
    fuente (no el placeholder) ni el `pdf_source` que el item declaró (#479)."""
    import query_ads
    _fuente_off_ads(toy_vault)
    t = yaml.safe_load(cfg.THEMES_YAML.read_text(encoding="utf-8"))
    t["ica"]["sources"][0].update(pdf_source="publisher", motivo="extension de RAICAR:\ncon , { } #")
    write_yaml(cfg.THEMES_YAML, t)
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda bibs, via_de=None: [])
    triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P")
    out = capsys.readouterr().out
    e = cfg.load_extra_core(yaml.safe_load(out[out.index("  extra_core:"):out.index("\n  →")]),
                            entry="t")[0]
    assert e["motivo"].startswith("extension de RAICAR:\ncon , { } #") and "2011Yang" in e["motivo"]
    assert e["pdf_source"] == "publisher" and e["via"] == "usuario"


@pytest.mark.parametrize("forma", sorted(ADS_ROTOS))
def test_683_ads_roto_no_es_nada_pendiente(toy_vault, monkeypatch, forma):
    """#683 — with an object without `records` triage said «nada pendiente», rc 0.  @inv INV-172"""
    write_ads_roto("test_star", forma)
    monkeypatch.setattr(sys, "argv", ["triage.py", "test_star"])
    with pytest.raises(SystemExit) as exc:
        cfg.cli_exit(triage.main)
    assert str(exc.value.code).startswith("⛔") and "build/test_star/ads.json" in str(exc.value.code)


@pytest.mark.parametrize("extra, via, en_cadena", [
    ([], "usuario", False),
    (["--via", "descubrimiento"], "descubrimiento", True),
])
def test_682_via_resuelve_su_default_en_el_modo_que_lo_lee(toy_vault, monkeypatch, extra, via,
                                                          en_cadena):
    """  @inv INV-169
    #682 · AUD-706 — `--via` dejó de tener `default="usuario"` para que `refuse_unhonored` lo vea
    fuera de `--accept-source`; el default se resuelve en la llamada que lo lee, y `cadena` lleva
    `--via=…` sólo si se pasó."""
    vistos = []
    monkeypatch.setattr(triage, "accept_source", lambda slug, ids, v, motivo: vistos.append(v) or 0)
    assert run_main(monkeypatch, ["test_star", "--accept-source", "10.1/x", "--reason", "r", *extra]) == 0
    assert vistos == [via]
    flags = cfg.load_registro("test_star")["cadena"][-1]["flags"]
    assert (f"--via={via}" in flags) is en_cadena, flags


def test_695_drop_core_no_toma_un_ALIAS_del_propio_sujeto_por_otro_duenio(toy_vault, capsys):
    """#695 — `drop_core` cruzaba los reclamos de la nota contra `{slug, concept, nombre}` crudos:
    un alias o una diferencia de caja contaba como «otro dueño», la nota del stub no se borraba y el
    mensaje decía «pertenece también a HD 12345» — que ES este sujeto. La regla vive en
    `cfg.subject_slug` (#435).  @inv INV-127"""
    nota = cfg.PAPERS / "2009Icar..201..504M.md"
    nota.write_text("---\nbibcode: 2009Icar..201..504M\ntags: [paper]\n"
                    "stars: [HD 12345, estrella  test]\n---\n# T\n", encoding="utf-8")
    triage.drop_core("test_star", ["2009Icar..201..504M"], "off-topic")
    assert "pertenece también" not in capsys.readouterr().out
    assert not nota.exists()
def test_697_promote_source_decide_el_placeholder_con_abstract_pending(toy_vault, monkeypatch):
    # @inv INV-154
    """#697 (#413) — `promote_source` buscaba el placeholder con su propia regex
    (`## Abstract\\s*\\n\\s*PLACEHOLDER`): con un sufijo tolerado en el encabezado no matcheaba y el
    abstract de ADS no se estampaba. La regla es `cfg.abstract_pending`."""
    import query_ads
    _fuente_off_ads(toy_vault)
    vieja = toy_vault.PAPERS / "2011Yang.md"
    vieja.write_text(vieja.read_text(encoding="utf-8").replace("## Abstract\n", "## Abstract (ADS)\n"),
                     encoding="utf-8")
    monkeypatch.setattr(query_ads, "fetch_bibcodes", lambda bibs, via_de=None: _ads_record())
    assert triage.promote_source("ica", "2011Yang", "2011PLoSO...627594P") == 0
    texto = (toy_vault.PAPERS / "2011PLoSO...627594P.md").read_text(encoding="utf-8")
    assert "RAICAR-N (N stands for null hypothesis test)" in texto
    assert cfg.ABSTRACT_PLACEHOLDER not in texto
