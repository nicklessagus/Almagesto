"""`verify_fanout.py` — el generador del fan-out de verify sube a `scripts/` (#369).

El único eslabón de la cadena de verify sin herramienta era justo el que decide sobre qué corre el
gate: el reparto por fuente y el conteo se hacían a mano, y el `--esperados` de la barrera salía de
leer un «TOTAL 60 en 16 fuentes» y transcribirlo. Medido: 15 subagentes para 16 fuentes.
"""
from __future__ import annotations

import json
import re
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lib_blocks as lb          # noqa: E402
import verify_fanout as vf       # noqa: E402

NOTA = ("---\ntags: [concept]\n---\n\n# X\n\n"
        "La señal es estelar según «la actividad domina» [[2020A]].\n\n"
        "Y el período es de 34 días [[2020A]], mientras que [[2021B]] mide 36.\n")


@pytest.fixture(autouse=True)
def _fuentes_con_pdf(monkeypatch):
    """Las fuentes de estos tests tienen PDF salvo que el test diga lo contrario (#595)."""
    monkeypatch.setattr(vf.cfg, "pdf_slug", lambda bib, *a, **k: "s")
    monkeypatch.setattr(vf.cfg, "unfetched_pdf", lambda bib, *a: None)


def _nota(tmp_path):
    p = tmp_path / "x.md"
    p.write_text(NOTA, encoding="utf-8")
    return p


def test_escribe_un_prompt_por_FUENTE_y_el_manifiesto(tmp_path):
    out = tmp_path / "r1"
    m = vf.write_round(_nota(tmp_path), out)
    pares = lb.pairs_of(NOTA)
    assert m["pares"] == len(pares) and m["pares"] > 0
    assert set(m["fuentes"]) == {p.bibcode for p in pares}
    assert sorted(f.stem for f in (out / "prompts").glob("*.md")) == sorted(m["fuentes"])
    assert json.loads((out / vf.MANIFEST).read_text(encoding="utf-8")) == m


def test_cada_prompt_lleva_sus_pares_el_fence_y_la_salida(tmp_path):
    """Lo que hace que el reparto sea REPRODUCIBLE: cada prompt trae sus anclas tal cual, el fence
    generado (no tipeado) con la regla de claves cerradas (#365), y el path exacto que el subagente
    debe escribir — que es lo que la barrera va a buscar."""
    out = tmp_path / "r1"
    vf.write_round(_nota(tmp_path), out)
    texto = (out / "prompts" / "2020A.md").read_text(encoding="utf-8")
    anclas = [p.anchor for p in lb.pairs_of(NOTA) if p.bibcode == "2020A"]
    assert all(a in texto for a in anclas) and "Pares a juzgar: 2" in texto
    assert "```json" in texto and "NINGUNA OTRA" in texto
    assert (out / "2020A.json").as_posix() in texto
    assert vf.JUEZ in texto, "las reglas no se caen en el fan-out: el prompt manda leerlas"


def test_el_prompt_del_juez_no_lleva_arqueologia_de_mediciones(tmp_path):
    """docs/desarrollo.md § «Texto que lee un agente»: the judge prompt travels in every subagent
    of the fan-out, so it carries rules, not measurement dates or precision counts."""
    from conftest import PROMPT_ARCHAEOLOGY_RE
    out = tmp_path / "r1"
    vf.write_round(_nota(tmp_path), out)
    leidos = set()
    for f in (out / "prompts").glob("*.md"):
        texto = f.read_text(encoding="utf-8")
        assert not PROMPT_ARCHAEOLOGY_RE.findall(texto), f.name
        leidos |= set(re.findall(r"\.claude/skills/[\w./-]+\.md", texto))
    # #540 — the file the prompt SENDS the judge to read is prompt too: moving the rules there
    # took them out of this net, and the ratchet on skills only tolerates what was already there.
    # AUD-544 — and so is every file THAT file sends it to: the net follows the chain, not one hop.
    assert vf.JUEZ in leidos
    raiz = Path(__file__).resolve().parents[1]
    pendientes, vistos = sorted(leidos), set()
    while pendientes:
        rel = pendientes.pop()
        if rel in vistos:
            continue
        vistos.add(rel)
        texto = (raiz / rel).read_text(encoding="utf-8")
        assert not PROMPT_ARCHAEOLOGY_RE.findall(texto), rel
        pendientes += re.findall(r"\.claude/skills/[\w./-]+\.md", texto)
    assert ".claude/skills/verify-citations/reference/convenciones-fulltext.md" in vistos, \
        "juez.md manda a leer convenciones-fulltext.md: la red tiene que llegar"


def test_una_nota_sin_pares_no_es_un_cierre_en_verde(tmp_path, capsys):
    p = tmp_path / "vacia.md"
    p.write_text("---\ntags: [x]\n---\n\n# V\n\nSin citas.\n", encoding="utf-8")
    assert vf.main([str(p), "--out", str(tmp_path / "r1")]) == 1
    assert "0 pares" in capsys.readouterr().out


def test_el_manifiesto_es_lo_que_la_barrera_lee(tmp_path):
    """Los dos extremos de la cadena comparten el nombre del archivo, o el plan se escribe y nadie
    lo lee (regla de método 2)."""
    import check_verify_fanout as cvf
    assert vf.MANIFEST == cvf.MANIFEST


def test_la_ronda_ACOTADA_lleva_su_alcance_en_el_manifiesto(tmp_path):
    """#407 — #282 prescribe la ronda acotada y el generador sólo sabía rondas completas, así que la
    correcta no podía pasar la barrera («faltan 114»). El alcance viaja EN el manifiesto, al lado del
    total de la nota: `fuentes`/`pares` son lo que la barrera cuenta, `alcance` dice cómo se eligió
    y `nota_total` qué hay — una ronda acotada se lee como acotada, nunca como una completa que
    volvió corta (D-43)."""
    nota = _nota(tmp_path)
    todas = vf.write_round(nota, tmp_path / "full")
    assert todas["alcance"] == {"modo": "completa", "fuentes": sorted(todas["fuentes"])}
    assert todas["nota_total"] == {"pares": todas["pares"], "fuentes": len(todas["fuentes"])}

    una = sorted(todas["fuentes"])[0]
    m = vf.write_round(nota, tmp_path / "r2", fuentes=[una])
    assert set(m["fuentes"]) == {una} and m["alcance"] == {"modo": "fuentes", "fuentes": [una]}
    assert m["pares"] == todas["fuentes"][una] and m["nota_total"] == todas["nota_total"]
    assert sorted(p.stem for p in (tmp_path / "r2" / "prompts").glob("*.md")) == [una], \
        "sólo se generan los prompts del alcance"

    with pytest.raises(vf.ScopeError, match="no cita"):
        vf.write_round(nota, tmp_path / "r3", fuentes=["2099Nadie"])


def test_solo_nuevos_sin_hermano_es_la_ronda_completa_y_lo_DICE(tmp_path):
    """#407 — sin bloque evaluable `reverify_subset` manda TODOS los pares al subconjunto (D-43: eso
    no es «nada que re-verificar»), así que `--solo-nuevos` equivale a la ronda completa; el
    manifiesto conserva el modo pedido, que es lo que permite distinguirlo después."""
    nota = _nota(tmp_path)
    m = vf.write_round(nota, tmp_path / "r1", solo_nuevos=True)
    assert m["alcance"]["modo"] == "solo-nuevos"
    assert m["pares"] == m["nota_total"]["pares"]


def test_el_cli_acepta_el_alcance_y_rehusa_la_fuente_desconocida(tmp_path, capsys):
    nota = _nota(tmp_path)
    assert vf.main([str(nota), "--out", str(tmp_path / "r1"), "--fuentes", "2099Nadie"]) == 2
    assert "no cita" in capsys.readouterr().out
    una = sorted(vf.by_source(lb.pairs_of(nota.read_text(encoding="utf-8"))))[0]
    assert vf.main([str(nota), "--out", str(tmp_path / "r2"), "--fuentes", una]) == 0
    out = capsys.readouterr().out
    assert "alcance `fuentes`" in out and "FUERA" in out and "re-anclada" in out and "sin verificar" in out


def test_la_regex_de_arqueologia_caza_lo_que_declara():
    """AUD-550 — los dos usos de `PROMPT_ARCHAEOLOGY_RE` son asserts NEGATIVOS: una regex que no
    matchea nada los deja verdes. Control positivo: las formas que declara, y el localizador que
    declara dejar pasar."""
    from conftest import PROMPT_ARCHAEOLOGY_RE as R
    for forma in ("Medido el 2026-08-24", "medido sobre 40 pares", "Medido: 7 de 13",
                  "precisión **12/15", "cambió en 1.39.0"):
        assert R.search(forma), forma
    assert not R.search("p. 3 de 12"), "un «N de M» pelado es un localizador"


# ── #580 · segunda opinión sobre la clase de la condición ───────────────────────────────────────

def _con_hermano(tmp_path, condiciones):
    """La nota de arriba con su hermano: una fila por par, con la condición dada (en orden)."""
    nota = _nota(tmp_path)
    filas = [lb.Row(n=str(i), claim="x", bibcode=p.bibcode, verdict="soportada", anchor=p.anchor,
                    source_hash="pdf:0123456789", condition=c, source_kind="pdf",
                    evidence='"SECRETO-EVIDENCIA" (p. 4)')
             for i, (p, c) in enumerate(zip(lb.pairs_of(NOTA), condiciones), 1)]
    from lib_config import verif_sidecar
    verif_sidecar(nota).write_text(lb.render_verif_sidecar(nota, lb.render_verif_table(filas)),
                                   encoding="utf-8")
    return nota


def test_580_la_segunda_clase_muestra_SOLO_contextualiza_sin_veredicto_ni_clase(tmp_path):
    """#580 — la clase la ponía el mismo juez que el veredicto y nadie la contrastaba. El segundo
    juez ve afirmación + condición y NADA del primero: ni veredicto, ni evidencia, ni la clase."""
    nota = _con_hermano(tmp_path, ["contextualiza: sólo para las F", "acota: SNR > 50", "—"])
    out = tmp_path / "c1"
    c = vf.write_class_round(nota, out)
    assert c == {"items": 1, "contextualiza": 1, "sin_bloque": 0}
    texto = (out / vf.CLASS_PROMPT).read_text(encoding="utf-8")
    p0 = lb.pairs_of(NOTA)[0]
    assert f"{p0.anchor}:{p0.bibcode}" in texto and "sólo para las F" in texto
    assert "SNR > 50" not in texto, "sólo las `contextualiza`"
    assert "contextualiza: sólo" not in texto and "SECRETO-EVIDENCIA" not in texto
    assert "soportada" not in texto, "el veredicto no se muestra"
    assert (out / vf.CLASS_OUT).as_posix() in texto


def test_580_la_fila_sin_bloque_se_CUENTA_y_la_muestra_es_reproducible(tmp_path):
    nota = _con_hermano(tmp_path, ["contextualiza: a", "contextualiza: b", "contextualiza: c"])
    nota.write_text(NOTA.replace("34 días", "35 días"), encoding="utf-8")   # vence un bloque
    c = vf.write_class_round(nota, tmp_path / "c1")
    assert c["sin_bloque"] == 2 and c["items"] == 1, c
    nota.write_text(NOTA, encoding="utf-8")
    # AUD-631 — the global RNG is seeded to two states whose 2-of-3 samples DIFFER, so a sample
    # drawn without the note's seed gives two different prompts every time, not 2 of 3 times.
    import random
    x, y = 0, next(k for k in range(1, 100) if set(random.Random(k).sample(range(3), 2))
                   != set(random.Random(0).sample(range(3), 2)))
    random.seed(x)
    a = vf.write_class_round(nota, tmp_path / "a", muestra=2)
    random.seed(y)
    b = vf.write_class_round(nota, tmp_path / "b", muestra=2)
    assert a["items"] == 2 and a["contextualiza"] == 3
    leer = lambda d: (d / vf.CLASS_PROMPT).read_text(encoding="utf-8").replace(str(d), "")
    assert leer(tmp_path / "a") == leer(tmp_path / "b")


def test_580_la_CLI_de_segunda_clase(tmp_path):
    from conftest import PROMPT_ARCHAEOLOGY_RE
    nota = _con_hermano(tmp_path, ["contextualiza: sólo F", "—", "—"])
    assert vf.main([str(nota), "--out", str(tmp_path / "c"), "--segunda-clase"]) == 0
    assert not PROMPT_ARCHAEOLOGY_RE.findall((tmp_path / "c" / vf.CLASS_PROMPT).read_text())
    (tmp_path / "v").mkdir()
    vacia = _con_hermano(tmp_path / "v", ["—", "—", "—"])
    assert vf.main([str(vacia), "--out", str(tmp_path / "v0"), "--segunda-clase"]) == 1
    for malo in (["--muestra", "2"], ["--segunda-clase", "--muestra", "0"],
                 ["--segunda-clase", "--fuentes", "2020A"]):
        with pytest.raises(SystemExit):
            vf.main([str(nota), "--out", str(tmp_path / "x"), *malo])


@pytest.mark.parametrize("alcance", [["--fuentes", "2020A"], ["--solo-nuevos"], ["--anclas", "abc"]])
def test_659_el_rehuso_de_segunda_clase_nombra_el_alcance_que_vino(tmp_path, capsys, alcance):
    """#659 · AUD-667 — `--anclas` entró al grupo de alcance (#597) y el mensaje que enumera los
    alcances que `--segunda-clase` no toma seguía sin nombrarlo: rehusaba justo el que se pasó."""
    nota = _con_hermano(tmp_path, ["contextualiza: sólo F", "—", "—"])
    with pytest.raises(SystemExit):
        vf.main([str(nota), "--out", str(tmp_path / "x"), "--segunda-clase", *alcance])
    error = capsys.readouterr().err.split("error:", 1)[1]      # the usage line names every flag
    assert alcance[0] in error


def test_580_una_muestra_MAYOR_que_el_total_no_recorta_ni_rompe(tmp_path):
    """#580 — `--muestra N` con N ≥ las `contextualiza` muestra todas: `sample` con N > total
    levantaría `ValueError`, y con N == total reordenaría sin necesidad."""
    nota = _con_hermano(tmp_path, ["contextualiza: a", "contextualiza: b", "contextualiza: c"])
    entera = vf.write_class_round(nota, tmp_path / "e")
    for n in (3, 5):
        c = vf.write_class_round(nota, tmp_path / f"m{n}", muestra=n)
        assert c == {"items": 3, "contextualiza": 3, "sin_bloque": 0}, (n, c)
        assert (tmp_path / f"m{n}" / vf.CLASS_PROMPT).read_text(encoding="utf-8").replace(
            str(tmp_path / f"m{n}"), "") == (tmp_path / "e" / vf.CLASS_PROMPT).read_text(
            encoding="utf-8").replace(str(tmp_path / "e"), ""), entera


def test_580_la_CLI_AVISA_las_filas_sin_bloque_y_calla_si_no_hay(tmp_path, capsys):
    """#580 — la fila cuyo bloque venció queda fuera del prompt: la CLI lo dice (D-43)."""
    nota = _con_hermano(tmp_path, ["contextualiza: a", "contextualiza: b", "contextualiza: c"])
    assert vf.main([str(nota), "--out", str(tmp_path / "ok"), "--segunda-clase"]) == 0
    salida = capsys.readouterr().out
    assert "sin su bloque" not in salida
    assert "ADJUDICALA CONTRA EL PDF" in salida, "la propuesta se adjudica antes de firmar"
    nota.write_text(NOTA.replace("34 días", "35 días"), encoding="utf-8")
    assert vf.main([str(nota), "--out", str(tmp_path / "v"), "--segunda-clase"]) == 0
    assert "2 `contextualiza` sin su bloque" in capsys.readouterr().out


@pytest.mark.parametrize("pdf_a, txt_a", [("s", None), (None, "web")])
def test_595_la_fuente_sin_archivo_no_lanza_juez_y_su_veredicto_ya_esta_escrito(
        tmp_path, monkeypatch, pdf_a, txt_a):
    # @inv INV-161
    """#595 — sin PDF ni `.txt` el veredicto es `no verificable por extracción` (#223); el generador
    lanzaba igual un juez que improvisaba desde el `## Abstract` y la barrera lo dejaba pasar.
    #660 · AUD-673: la fuente con UNO solo de los dos lleva juez — sólo PDF, o sólo `.txt` (la
    fuente web, cuyo `.txt` es la captura); con el `.txt` siempre ausente, ignorar esa mitad de la
    guarda dejaba la suite verde."""
    import check_verify_fanout as cvf
    monkeypatch.setattr(vf.cfg, "pdf_slug", lambda bib, *a, **k: pdf_a if bib == "2020A" else None)
    monkeypatch.setattr(vf.cfg, "txt_slug", lambda bib, *a, **k: txt_a if bib == "2020A" else None)
    out = tmp_path / "r"
    m = vf.write_round(_nota(tmp_path), out)
    assert m["sin_archivo"] == ["2021B"] and m["fuentes"]["2021B"] == 1
    assert not (out / "prompts" / "2021B.md").exists() and (out / "prompts" / "2020A.md").exists()
    data = json.loads((out / "2021B.json").read_text(encoding="utf-8"))
    assert [p["veredicto"] for p in data["pares"]] == ["no verificable por extracción"]
    assert lb.fanout_errors(data, entry="2021B.json") == [] and cvf.verdict_errors(data, "2021B.json") == []
    data["pares"][0]["veredicto"] = "soportada"            # el juez que improvisa: la barrera lo frena
    assert "#595" in " ".join(cvf.verdict_errors(data, "2021B.json"))


def test_597_la_ronda_se_acota_a_PARES_por_su_ancla(tmp_path):
    """#597 — refrescar 107 pares obligaba a `--fuentes` sobre 57 fuentes (586 pares, 58 jueces):
    el hallazgo del juez es por par, así que el alcance también puede serlo."""
    nota = _nota(tmp_path)
    pares = lb.pairs_of(nota.read_text(encoding="utf-8"))
    una = next(p for p in pares if p.bibcode == "2020A")
    m = vf.write_round(nota, tmp_path / "r", anclas=[una.anchor])
    assert m["alcance"]["modo"] == "anclas" and m["fuentes"] == {"2020A": 1} and m["pares"] == 1
    assert m["anclas"] == {"2020A": [una.anchor]} and m["nota_total"]["pares"] == len(pares)
    with pytest.raises(vf.ScopeError, match="ffffffffff"):
        vf.write_round(nota, tmp_path / "r2", anclas=["ffffffffff"])


def test_618_el_par_inferencia_le_dice_al_juez_que_chequea_SOLO_la_premisa(tmp_path):
    """#618 · AUD-565 — el skill promete que en un par `inferencia` el juez chequea sólo la premisa
    de SU fuente; sin decírselo, juzgaba la conclusión, que por definición ninguna fuente dice
    (D-42). El prompt marca el par y `juez.md` trae la regla."""
    nota = tmp_path / "i.md"
    nota.write_text("---\ntags: [concept]\n---\n\n# X\n\n"
                    "La señal es estelar (inferencia de [[2020A]], [[2021B]]).\n\n"
                    "El período es de 34 días [[2020A]].\n", encoding="utf-8")
    out = tmp_path / "r1"
    vf.write_round(nota, out)
    texto = (out / "prompts" / "2020A.md").read_text(encoding="utf-8")
    par_inf, par_llano = texto.split("### Par 2")
    assert "`inferencia`" in par_inf and "premisa" in par_inf
    assert "premisa" not in par_llano.split("## Salida")[0], "el par sin marca no lleva el aviso"
    juez = (Path(__file__).resolve().parent.parent / vf.JUEZ).read_text(encoding="utf-8")
    assert "**El par `inferencia`" in juez


def test_635_la_VISTA_de_una_nota_de_paper_da_pares_de_su_propio_bibcode(toy_vault, tmp_path):
    """#635 — sin el bibcode propio el fan-out daba 0 pares sobre la sección que el contrato manda
    verificar."""
    nota = vf.cfg.PAPERS / "2019Own.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [paper]\nbibcode: 2019Own\n---\n\n# p\n\n## Vista — ica\n\n"
                    "El período es de 34 días según la Tabla 2.\n", encoding="utf-8")
    m = vf.write_round(nota, tmp_path / "r1")
    assert m["pares"] == 1 and m["fuentes"] == {"2019Own": 1}, m


def test_635_con_la_ruta_RELATIVA_de_la_nota_tambien(toy_vault, tmp_path, monkeypatch):
    """#635 — los CLI pasan `Path(args.nota)` tal como se tipeó: comparada sin resolver contra
    `cfg.PAPERS`, la ruta relativa no era nunca una nota de paper y daba 0 pares (34 con la absoluta,
    medido en una bóveda viva)."""
    nota = vf.cfg.PAPERS / "2019Own.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [paper]\nbibcode: 2019Own\n---\n\n# p\n\n## Vista — ica\n\n"
                    "El período es de 34 días según la Tabla 2.\n", encoding="utf-8")
    monkeypatch.chdir(vf.cfg.WIKI)
    m = vf.write_round(Path("papers/2019Own.md"), tmp_path / "r1")
    assert m["pares"] == 1 and m["fuentes"] == {"2019Own": 1}, m


def test_716_la_fila_llega_con_lo_que_la_introduce_y_su_encabezado(tmp_path):
    """#716 — `| 1000 | 0.10 |` alone says nothing: the judge needs the caption and the columns."""
    nota = tmp_path / "x.md"
    nota.write_text("---\ntags: [concept]\n---\n\n# X\n\nError de ICA según [[2020A]], Tabla 1:\n\n"
                    "| N | error |\n|---|---|\n| 500 | 0.20 |\n| 1000 | 0.10 |\n", encoding="utf-8")
    vf.write_round(nota, tmp_path / "r1")
    texto = (tmp_path / "r1" / "prompts" / "2020A.md").read_text(encoding="utf-8")
    par = texto.split("| 1000 | 0.10 |")[0].rsplit("### Par", 1)[1]
    assert "Lo introduce: Error de ICA según [[2020A]], Tabla 1:" in par
    assert "Encabezado de la tabla: | N | error |" in par
    assert "Lo introduce" not in texto.split("### Par")[1], "el párrafo que cita no hereda nada"


def test_716_el_prompt_lleva_los_datos_de_la_fuente(toy_vault, monkeypatch):
    """#716 — a web source is read from its capture, and the scope of a long document reaches its
    judge; a source that declares nothing gets no line."""
    from conftest import mk_note
    mk_note(toy_vault.PAPERS, "2020A", {"tags": ["paper"], "pdf_source": "eprint",
                                        "unidad_cita": "pagina", "alcance": "caps. 6 y 15"})
    largo = "\n".join(vf.source_lines("2020A"))
    assert "2020A.pdf" in largo and "`pdf_source: eprint`" in largo
    assert "`unidad_cita: pagina`" in largo and "`alcance: caps. 6 y 15`" in largo
    assert len(vf.source_lines("2021B")) == 1, "sin nota ni datos no hay segunda línea"
    monkeypatch.setattr(vf.cfg, "pdf_slug", lambda bib, *a, **k: None)
    mk_note(toy_vault.PAPERS, "2022Web", {"tags": ["paper"], "source_url": "https://x.org", "pdf": None})
    web = "\n".join(vf.source_lines("2022Web"))
    assert "2022Web.txt" in web and ".pdf" not in web


def test_718_con_una_fuente_sin_bajar_no_se_genera_ningun_prompt(tmp_path, monkeypatch, capsys):
    """#718 — refuses BEFORE writing: a partial round would be paid and then rejected."""
    monkeypatch.setattr(vf.cfg, "unfetched_pdf", lambda b, *a: "bajalo" if b == "2021B" else None)
    out = tmp_path / "r1"
    assert vf.main([str(_nota(tmp_path)), "--out", str(out)]) == 2
    assert "1 fuente(s) sin bajar" in capsys.readouterr().out and not out.exists()


def test_724_el_par_de_un_bloque_con_varias_citas_nombra_las_otras(tmp_path):
    vf.write_round(_nota(tmp_path), tmp_path / "r1")
    a = (tmp_path / "r1" / "prompts" / "2020A.md").read_text(encoding="utf-8")
    assert a.count("El bloque cita también `2021B`") == 1, "sólo el segundo párrafo cita a los dos"
