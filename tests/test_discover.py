"""discover.py — cascada multi-backend, dedup por DOI, anclaje y resolución de archivo (#104)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import discover as d  # noqa: E402
import lib_config as cfg  # noqa: E402
from conftest import write_yaml  # noqa: E402


# Doble ÚNICO de una respuesta HTTP: trae `status_code` además de `json()`, como el objeto real
# (regla de método #3). Los dobles locales que sólo tenían `json()` divergían del real, y el chequeo
# de status que `_json` agregó murió en esa diferencia — no en el código.
class _Resp:
    def __init__(self, payload, status=200):
        self._p, self.status_code = payload, status

    def json(self):
        if self._p is None:
            raise ValueError("no json")
        return self._p


# ── identidad / dedup (contrato 2: la llave es el DOI, NUNCA el título) ──────
def test_ident_prefiere_doi_y_normaliza():
    assert d.ident({"doi": "https://doi.org/10.1/AB"}) == "doi:10.1/ab"
    assert d.ident({"doi": None, "arxiv_id": "1234.5678"}) == "arxiv:1234.5678"
    assert d.ident({"doi": None, "arxiv_id": ""}) is None


def test_ident_ignora_el_titulo():
    """Dos registros con el mismo título y sin identificador NO son el mismo trabajo: matchear por
    título resolvió 18/25 casos y 2 apuntaban a otra obra (medición de openalex.py)."""
    a = {"title": "Independent component analysis", "doi": None, "arxiv_id": None}
    assert d.ident(a) is None


def test_dedup_mergea_por_doi_y_acumula_procedencia():
    ads = [{"doi": "10.1/x", "title": "X", "citation_count": 5}]
    oax = [{"doi": "https://doi.org/10.1/X", "title": "X", "citation_count": 7}]
    merged, undedup = d.dedup([("ads", ads), ("openalex", oax)])
    assert len(merged) == 1 and undedup == []
    assert merged[0]["found_in"] == ["ads", "openalex"]
    assert merged[0]["citation_count"] == 5          # gana el primer backend de la cascada


def test_dedup_rellena_citas_faltantes_del_backend_posterior():
    merged, _ = d.dedup([("ads", [{"doi": "10.1/x", "citation_count": 0}]),
                         ("openalex", [{"doi": "10.1/x", "citation_count": 42}])])
    assert merged[0]["citation_count"] == 42


def test_dedup_no_mergea_lo_que_no_tiene_identificador():
    """Contrato 3: lo no-deduplicable se DECLARA, no se adivina."""
    sin_id = [{"title": "A", "doi": None}, {"title": "A", "doi": None}]
    merged, undedup = d.dedup([("web", sin_id)])
    assert merged == [] and len(undedup) == 2
    assert all(r["found_in"] == ["web"] for r in undedup)


def test_dedup_no_muta_los_registros_de_entrada():
    entrada = {"doi": "10.1/x"}
    d.dedup([("ads", [entrada])])
    assert "found_in" not in entrada


def test_only_from_aisla_lo_que_solo_trajo_un_backend():
    merged, _ = d.dedup([("ads", [{"doi": "10.1/a"}]),
                         ("openalex", [{"doi": "10.1/a"}, {"doi": "10.1/b"}])])
    solo = d.only_from(merged, "openalex")
    assert [r["doi"] for r in solo] == ["10.1/b"]


# ── el normalizador de id: el bug que hacía que el ranking anclado diera todo 0 ──
@pytest.mark.parametrize("crudo,esperado", [
    ("https://openalex.org/W123", "W123"),
    ("W123", "W123"),
    (None, ""),
])
def test_oa_id_normaliza_las_dos_formas(crudo, esperado):
    """`refs_of` devuelve `W123` y `to_record` guarda la URL completa: unir por la clave cruda daba
    cero matches y un ranking de todos-ceros igual imprime una lista plausible."""
    assert d._oa_id(crudo) == esperado


def test_anchored_sin_dois_no_llama_a_la_red(monkeypatch):
    monkeypatch.setattr(d.oa, "refs_of", lambda i: pytest.fail("no debería consultar la red"))
    assert d.anchored([{"doi": None}]) == ([], [])


def test_anchored_cuenta_citadores_y_respeta_el_minimo(monkeypatch):
    # dos de los tres papers del ancla citan W1; sólo uno cita W2
    monkeypatch.setattr(d.oa, "refs_of", lambda idents: (
        {"10.1/a": ["W1", "W2"], "10.1/b": ["W1"], "10.1/c": []}, ["10.1/z"]))
    pares, no_res = d.anchored([{"doi": "10.1/a"}, {"doi": "10.1/b"}, {"doi": "10.1/c"}],
                               min_citadores=2)
    assert pares == [("W1", 2)]
    assert no_res == ["10.1/z"]          # contrato 3: la cobertura se declara


def test_anchored_no_cuenta_dos_veces_la_misma_referencia(monkeypatch):
    monkeypatch.setattr(d.oa, "refs_of", lambda i: ({"10.1/a": ["W1", "W1", "W1"]}, []))
    assert d.anchored([{"doi": "10.1/a"}], min_citadores=2) == ([], [])


def test_anchored_records_hace_el_join_y_ordena_por_consenso(monkeypatch):
    monkeypatch.setattr(d.oa, "refs_of", lambda i: (
        {"10.1/a": ["W1", "W2"], "10.1/b": ["W1", "W2"], "10.1/c": ["W2"]}, []))
    monkeypatch.setattr(d, "hydrate", lambda ids, rows=40: [
        {"openalex_id": "https://openalex.org/W1", "title": "uno", "citation_count": 999},
        {"openalex_id": "https://openalex.org/W2", "title": "dos", "citation_count": 1}])
    recs, _ = d.anchored_records([{"doi": "10.1/a"}, {"doi": "10.1/b"}, {"doi": "10.1/c"}],
                                 min_citadores=2)
    # W2 lo citan 3 y W1 sólo 2: manda el consenso del corpus, no el conteo global de citas
    assert [r["title"] for r in recs] == ["dos", "uno"]
    assert [r["citadores"] for r in recs] == [3, 2]
    assert all(r["found_in"] == ["anclado"] for r in recs)


# ── descubrimiento PROPONE, no clasifica (contrato 1 / INV-24) ───────────────
def test_seed_estampa_procedencia_y_no_decide_core(monkeypatch):
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {"results": [{"id": "https://openalex.org/W1", "title": "T",
                                 "cited_by_count": 10, "publication_year": 1994}]}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    recs = d.seed("T11447", rows=5)
    assert recs[0]["found_in"] == ["openalex"]
    assert "relevant" in recs[0]      # lo clasifica la ÚNICA lente, vía to_record — no este módulo


def test_seed_filtra_por_citas_minimas(monkeypatch):
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {"results": [{"id": "W1", "title": "a", "cited_by_count": 10},
                                {"id": "W2", "title": "b", "cited_by_count": 1000}]}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    assert len(d.seed("T1", min_citas=500)) == 1


def test_topics_devuelve_id_pelado(monkeypatch):
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {"results": [{"id": "https://openalex.org/T11447",
                                 "display_name": "Blind Source Separation Techniques",
                                 "works_count": 55210}]}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    t = d.topics("blind source separation")
    assert t[0]["id"] == "T11447" and t[0]["works_count"] == 55210


# ── resolución del archivo: encontrar ≠ conseguir ───────────────────────────
def test_resolve_pdf_sin_doi_no_consulta_nada(monkeypatch):
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: pytest.fail("no debería consultar"))
    url, why = d.resolve_pdf(None)
    assert url is None and "sin DOI" in why


def test_resolve_pdf_prefiere_openalex(monkeypatch):
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {"best_oa_location": {"pdf_url": "http://x/a.pdf"}}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    assert d.resolve_pdf("10.1/x") == ("http://x/a.pdf", "OpenAlex best_oa_location")


def test_resolve_pdf_cae_a_unpaywall(monkeypatch):
    llamadas = []

    def fake(url, **k):
        llamadas.append(url)

        class R:
            status_code = 200
            @staticmethod
            def json():
                if d.UNPAYWALL in url:
                    return {"best_oa_location": {"url_for_pdf": "http://u/b.pdf"}}
                return {"best_oa_location": {"pdf_url": None}}
        return R()
    monkeypatch.setattr(d.requests, "get", fake)
    assert d.resolve_pdf("10.1/x") == ("http://u/b.pdf", "Unpaywall")
    assert len(llamadas) == 2


def test_resolve_pdf_declara_el_fallo_sin_inventar(monkeypatch):
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    url, why = d.resolve_pdf("10.1/x")
    assert url is None and "pending" in why


def test_resolve_pdf_no_se_cae_si_un_backend_revienta(monkeypatch):
    def fake(url, **k):
        if d.UNPAYWALL in url:
            class R:
                status_code = 200
                @staticmethod
                def json():
                    return {"best_oa_location": {"url_for_pdf": "http://u/b.pdf"}}
            return R()
        raise RuntimeError("openalex caído")
    monkeypatch.setattr(d.requests, "get", fake)
    assert d.resolve_pdf("10.1/x")[0] == "http://u/b.pdf"


# ── hydrate: los ids del anclaje sin título no sirven para triage ────────────
def test_hydrate_lotea_de_a_50_y_normaliza_ids(monkeypatch):
    vistos = []

    def fake(url, **k):
        vistos.append(url)

        class R:
            status_code = 200
            @staticmethod
            def json():
                return {"results": [{"id": "https://openalex.org/W1", "title": "t",
                                     "cited_by_count": 1}]}
        return R()
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    out = d.hydrate(["https://openalex.org/W%d" % i for i in range(120)], rows=200)
    assert len(vistos) == 3                      # 120 ids → 3 lotes de 50
    assert "openalex_id%3AW0" in vistos[0] or "openalex_id:W0" in vistos[0]
    assert len(out) == 3


def test_hydrate_corta_en_rows(monkeypatch):
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {"results": [{"id": f"https://openalex.org/W{i}", "title": "t"}
                                for i in range(50)]}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    assert len(d.hydrate([f"W{i}" for i in range(100)], rows=10)) == 10


def test_hydrate_declara_el_lote_que_falla_y_sigue(monkeypatch, capsys):
    """Contrato 3: un lote perdido en silencio deja un resultado incompleto que se lee completo."""
    def fake(url, **k):
        raise RuntimeError("timeout")
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    assert d.hydrate(["W1"]) == []
    assert "sin resolver" in capsys.readouterr().out


# ── preview ─────────────────────────────────────────────────────────────────
def test_row_muestra_procedencia_y_consenso():
    fila = d._row({"citation_count": 8266, "year": 1994, "found_in": ["anclado"],
                   "citadores": 8, "title": "Independent component analysis, a new concept?"})
    assert "8266" in fila and "1994" in fila and "anclado" in fila and "citado x8" in fila


def test_row_sin_consenso_no_inventa_la_columna():
    assert "citado x" not in d._row({"citation_count": 1, "year": 2000, "title": "t"})


def test_main_topics(monkeypatch, capsys):
    monkeypatch.setattr(d, "topics", lambda q, rows=5: [
        {"id": "T11447", "name": "Blind Source Separation Techniques", "works_count": 55210}])
    assert d.main(["--topics", "bss"]) == 0
    out = capsys.readouterr().out
    assert "T11447" in out and "55210" in out


def test_main_seed(monkeypatch, capsys):
    monkeypatch.setattr(d, "seed", lambda t, rows=25: [
        {"title": "x", "citation_count": 3, "year": 1994, "found_in": ["openalex"]}])
    assert d.main(["--seed", "T11447", "--rows", "1"]) == 0
    assert "candidatos a triage" in capsys.readouterr().out


def test_main_resolve_devuelve_1_si_no_hay_copia(monkeypatch, capsys):
    monkeypatch.setattr(d, "resolve_pdf", lambda doi, title=None: (None, "sin copia libre"))
    assert d.main(["--resolve", "10.1/x"]) == 1
    assert "sin copia libre" in capsys.readouterr().out


def test_main_resolve_devuelve_0_con_url(monkeypatch, capsys):
    monkeypatch.setattr(d, "resolve_pdf", lambda doi, title=None: ("http://a/b.pdf", "OpenAlex"))
    assert d.main(["--resolve", "10.1/x"]) == 0
    assert "http://a/b.pdf" in capsys.readouterr().out


def test_main_sin_modo_es_error():
    with pytest.raises(SystemExit):
        d.main([])


# ── la cascada: corre los tres y DECLARA lo que no corrió (contrato 3) ───────
def test_cascade_declara_los_backends_que_no_corrieron():
    """Saltear un backend en silencio deja una cascada de tres que corrió una, y el resultado se
    lee como «los tres miraron y esto es todo lo que hay» — el falso limpio de INV-87."""
    out = d.cascade()
    assert out["records"] == []
    motivos = {b: err for b, _n, err in out["cobertura"]}
    # #210 — `seed_terms` es una fila más de la cobertura, con los mismos tres estados
    assert set(motivos) == {"ads", "arxiv", "openalex", "seed_terms"}
    assert all(m.startswith("NO CORRIÓ") for m in motivos.values())
    assert "query:" in motivos["ads"] and "topic:" in motivos["openalex"]


def test_cascade_mergea_los_tres_por_doi(monkeypatch):
    import query_ads, search_arxiv
    monkeypatch.setattr(query_ads, "query_ads",
                        lambda q, rows=100: [{"doi": "10.1/a", "title": "A", "citation_count": 5}])
    monkeypatch.setattr(search_arxiv, "search",
                        lambda q, rows=100: [{"doi": "10.1/A", "title": "A", "citation_count": None},
                                             {"doi": "10.1/b", "title": "B"}])
    monkeypatch.setattr(d, "seed", lambda t, rows=200, min_citas=None: [
        {"doi": "10.1/c", "title": "C", "citation_count": 99}])
    out = d.cascade(ads_query="q", arxiv_terms=["t"], topic_id="T1")
    porid = {r["doi"].lower(): r for r in out["records"]}
    assert set(porid) == {"10.1/a", "10.1/b", "10.1/c"}
    assert porid["10.1/a"]["found_in"] == ["ads", "arxiv"]     # el mismo trabajo, dos backends
    assert d.only_from(out["records"], "openalex")[0]["doi"] == "10.1/c"


def test_cascade_no_se_cae_si_un_backend_revienta(monkeypatch):
    import query_ads
    def boom(q, rows=100):
        raise RuntimeError("ADS 503")
    monkeypatch.setattr(query_ads, "query_ads", boom)
    monkeypatch.setattr(d, "seed", lambda t, rows=200, min_citas=None: [{"doi": "10.1/c"}])
    out = d.cascade(ads_query="q", topic_id="T1")
    err = dict((b, e) for b, _n, e in out["cobertura"])["ads"]
    assert "ADS 503" in err and not err.startswith("NO CORRIÓ")   # falló ≠ no corrió
    assert len(out["records"]) == 1                                # el resto igual sirve


def test_print_cobertura_distingue_fallo_de_no_corrio(capsys):
    d.print_cobertura([("ads", 3, None), ("arxiv", 0, "NO CORRIÓ: sin aliases"),
                       ("openalex", 0, "timeout")])
    out = capsys.readouterr().out
    assert "ads" in out and "3" in out
    assert "NO CORRIÓ" in out
    assert "FALLÓ" in out and "NO significa" in out     # 0 por caída ≠ 0 por no tener nada


# ── el conteo de citas que NADIE miró no es cero ─────────────────────────────
def test_row_muestra_interrogante_cuando_no_hay_conteo():
    """arXiv no publica citas y `to_record` pone None a propósito. Un `0` en la columna que el
    operador usa para decidir qué mandar a triage descarta un fundacional de un vistazo."""
    assert "?" in d._row({"citation_count": None, "year": 1994, "title": "t"})
    assert "0" not in d._row({"citation_count": None, "year": 1994, "title": "t"}).split("1994")[0]


def test_row_muestra_cero_real_cuando_el_conteo_ES_cero():
    assert "0" in d._row({"citation_count": 0, "year": 2026, "title": "t"})


# ── el ancla se lee con el parser del tooling, NUNCA con grep ───────────────
def test_theme_anchor_lee_las_dos_formas_de_thesis_links(toy_vault):
    """`thesis_links` viene en bloque (lo escribe make_notes) y en flow (lo deja el retro-linkeo).
    Un match textual pierde una de las dos — está registrado dos veces en CLAUDE.md."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica"},
                                 "gp": {"title": "GP", "concept": "gp"}})
    papers = cfg.PAPERS
    (papers / "bloque.md").write_text(
        "---\ntitle: A\ndoi: 10.1/a\nthesis_links:\n- ica\n---\ncuerpo\n", encoding="utf-8")
    (papers / "flow.md").write_text(
        "---\ntitle: B\ndoi: 10.1/b\nthesis_links: [ica]\n---\ncuerpo\n", encoding="utf-8")
    (papers / "otro.md").write_text(
        "---\ntitle: C\ndoi: 10.1/c\nthesis_links: [gp]\n---\ncuerpo\n", encoding="utf-8")
    (papers / "sin_doi.md").write_text(
        "---\ntitle: D\nthesis_links: [ica]\n---\ncuerpo\n", encoding="utf-8")
    ancla, del_tema = d._theme_anchor("ica")
    assert sorted(r["doi"] for r in ancla) == ["10.1/a", "10.1/b"]
    assert del_tema == 3, "el sin-DOI cuenta como paper del tema, aunque no ancle"


def test_theme_anchor_matchea_el_CONCEPT_no_solo_el_slug(toy_vault):
    """AUD-134 — `thesis_links` guarda el **nombre del concepto**, no el slug del tema.

    Comparando contra el slug el ancla salía SIEMPRE vacía, y el CLI imprimía «el tema todavía no
    tiene papers con DOI en la bóveda»: una frase afirmativa sobre una búsqueda que nunca matcheó,
    con el eje de más apalancamiento de `discover` apagado. Es la misma confusión slug↔concept que
    #188 arregló para el `sujeto` de la vista. #695 — y el nombre se resuelve con
    `cfg.subject_slug` (#435): el `title`, un alias o la caja también son el tema.  @inv INV-154"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "Independent Component Analysis",
                                         "concept": "análisis de componentes independientes",
                                         "aliases": ["noisy ICA"]}})
    for stem, valor in (("a", "análisis de componentes independientes"),
                        ("b", "independent  component analysis"), ("c", "Noisy ICA")):
        (cfg.PAPERS / f"{stem}.md").write_text(
            f"---\ndoi: 10.1/{stem}\nthesis_links:\n- {valor}\n---\n", encoding="utf-8")
    ancla, n = d._theme_anchor("ica")
    assert sorted(r["doi"] for r in ancla) == ["10.1/a", "10.1/b", "10.1/c"] and n == 3


def test_698_theme_anchor_resta_el_drop_core(toy_vault):
    """#698 — `--drop-core` conserva la nota con extracción y su `thesis_links` sigue nombrando el
    tema: el ancla la tomaba igual y el descubrimiento se anclaba en un paper que el usuario sacó
    del tema (la regla de #536: todo agregador resta el par descartado).  @inv INV-127"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica"}})
    for b, doi in (("2020A", "10.1/a"), ("2020Fuera", "10.1/fuera")):
        (cfg.PAPERS / f"{b}.md").write_text(
            f"---\nbibcode: {b}\ndoi: {doi}\nthesis_links: [ica]\n---\n", encoding="utf-8")
    cfg.save_registro("ica", {"slug": "ica", "decisiones": {"2020Fuera": {
        "decision": "descartado", "origen": "sujeto", "motivo": "off-topic", "fecha": "2026-12-12"}}})
    ancla, n = d._theme_anchor("ica")
    assert [r["doi"] for r in ancla] == ["10.1/a"] and n == 1, (ancla, n)


def test_theme_anchor_no_confunde_slugs_que_se_prefijan(toy_vault):
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica"}})
    (cfg.PAPERS / "x.md").write_text(
        "---\ndoi: 10.1/x\nthesis_links: [ica-noise]\n---\n", encoding="utf-8")
    assert d._theme_anchor("ica") == ([], 0)   # compara por ELEMENTO, no por substring


# ── preview de un tema ──────────────────────────────────────────────────────
def test_preview_theme_slug_desconocido(monkeypatch, capsys):
    monkeypatch.setattr(d.cfg, "load_themes", lambda: {})
    assert d._preview_theme("noexiste") == 2
    assert "no está en themes.yaml" in capsys.readouterr().out


# ⚠ Los tres tests de `_preview_theme` llevan `toy_vault` desde que #77 le agregó
# `cfg.save_descubrimiento`: sin la fixture, escribían `vault/config/registro/ica.yaml` en la bóveda
# REAL del repo, en cada corrida de la suite. La guarda `sin_tocar_la_boveda_real` (conftest) es la
# red; esto es el arreglo.
def test_preview_theme_corre_la_cascada_y_el_anclaje(toy_vault, monkeypatch, capsys):
    monkeypatch.setattr(d.cfg, "load_themes", lambda: {
        "ica": {"title": "ICA", "query": "q", "aliases": ["ICA"], "topic": "T11447"}})
    monkeypatch.setattr(d, "cascade", lambda **k: {
        "records": [{"doi": "10.1/a", "title": "A", "citation_count": 9, "found_in": ["openalex"]}],
        "undedupable": [{"title": "sin id"}],
        "cobertura": [("ads", 1, None)]})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([{"doi": "10.1/z"}], 1))
    monkeypatch.setattr(d, "anchored_records", lambda a, min_citadores=2, rows=25: (
        [{"title": "canon", "citation_count": 8266, "citadores": 8, "found_in": ["anclado"]}],
        ["10.1/no-resuelto"]))
    assert d._preview_theme("ica") == 0
    out = capsys.readouterr().out
    assert "SÓLO OpenAlex" in out                  # la procedencia enruta al triage
    assert "sin identificador (NO mergeados)" in out
    assert "sin referencias resueltas" in out      # cobertura del anclaje, declarada
    assert "CANDIDATOS" in out                     # propone, no clasifica


def test_preview_theme_sin_ancla_lo_dice(toy_vault, monkeypatch, capsys):
    monkeypatch.setattr(d.cfg, "load_themes", lambda: {"ica": {"title": "ICA", "topic": "T1"}})
    monkeypatch.setattr(d, "cascade", lambda **k: {"records": [], "undedupable": [],
                                                   "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    assert d._preview_theme("ica") == 0
    assert "sin anclaje" in capsys.readouterr().out


def test_preview_theme_infiere_el_topic_y_avisa_que_lo_eligio_solo(toy_vault, monkeypatch, capsys):
    monkeypatch.setattr(d.cfg, "load_themes", lambda: {
        "ica": {"title": "blind source separation", "aliases": ["ICA"]}})
    monkeypatch.setattr(d, "topics", lambda q, rows=1: [{"id": "T11447", "name": "BSS"}])
    visto = {}
    monkeypatch.setattr(d, "cascade", lambda **k: visto.update(k) or {
        "records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    d._preview_theme("ica")
    assert visto["topic_id"] == "T11447"
    assert "elegido por alias" in capsys.readouterr().out   # nunca en silencio


# ── seed_terms: el segundo eje, opt-in por medición (#107) ───────────────────
def test_seed_terms_una_slice_por_termino_y_dedup(monkeypatch):
    urls = []

    def fake(url, **k):
        urls.append(url)

        class R:
            status_code = 200
            @staticmethod
            def json():
                # `count` alto: el término es ambiguo, así que el slice se filtra por topic (#293)
                return {"meta": {"count": 9000},
                        "results": [{"id": "https://openalex.org/W1", "title": "t",
                                     "cited_by_count": 3}]}
        return R()
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    out = d.seed_terms("T11447", ["noisy ICA", "quasi-whitening"])
    slices = [u for u in urls if "topics.id" in u]
    assert len(slices) == 2                    # un slice por término
    assert len(out) == 1                       # el mismo work no se duplica entre slices
    assert out[0]["found_in"] == ["openalex"]
    assert "title_and_abstract.search" in slices[0]


def test_seed_terms_declara_el_termino_que_falla_y_sigue(monkeypatch, capsys):
    def fake(url, **k):
        if "malo" in url:
            raise RuntimeError("500")

        class R:
            status_code = 200
            @staticmethod
            def json():
                return {"results": [{"id": "W1", "title": "t"}]}
        return R()
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    out = d.seed_terms("T1", ["malo", "bueno"])
    assert len(out) == 1
    assert "«malo» falló" in capsys.readouterr().out


def test_cascade_no_usa_term_slices_por_default(monkeypatch):
    """#107: medido, sumaban 217 candidatos y recuperaban 1 de 18. Off por default no es una
    preferencia — es el resultado. Si alguien lo cablea sin querer, este test lo frena."""
    llamado = []
    monkeypatch.setattr(d, "seed", lambda t, rows=200, min_citas=None: [{"doi": "10.1/a"}])
    monkeypatch.setattr(d, "seed_terms", lambda t, terms, **k: llamado.append(terms) or [])
    # #123: `arxiv_terms` dispara el backend de arXiv, que hacía una petición HTTP REAL desde la
    # suite. El test no mide eso —mide qué backends se llaman—, así que el doble es lo correcto.
    import search_arxiv
    monkeypatch.setattr(search_arxiv, "search", lambda q, rows=100: [])
    d.cascade(topic_id="T1", arxiv_terms=["noisy ICA"])
    assert llamado == [], "arxiv_terms NO debe disparar slices de OpenAlex"


def test_cascade_usa_term_slices_si_se_piden(monkeypatch):
    llamado = []
    monkeypatch.setattr(d, "seed", lambda t, rows=200, min_citas=None: [])
    monkeypatch.setattr(d, "seed_terms",
                        lambda t, terms, **k: llamado.append(terms) or [{"doi": "10.1/b"}])
    out = d.cascade(topic_id="T1", term_slices=["quasi-whitening"])
    assert llamado == [["quasi-whitening"]]
    assert len(out["records"]) == 1


def test_seed_terms_avisa_si_el_slice_tiene_mas_de_lo_que_trajo(monkeypatch, capsys):
    """No silent caps (#107). El tope de 15 filas por término no avisaba, y de su salida se dedujo
    un «límite estructural» que era falso: los papers estaban en los puestos 28/44/110/121 de un
    slice de 579. Un tope que esconde su efecto produce conclusiones, no sólo resultados faltantes."""
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {"meta": {"count": 579},
                    "results": [{"id": f"W{i}", "title": "t"} for i in range(15)]}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    d.seed_terms("T11447", ["noisy ICA"], rows_por_termino=15)
    out = capsys.readouterr().out
    assert "579" in out and "15" in out and "rows_por_termino" in out


def test_seed_terms_calla_si_trajo_todo_el_slice(monkeypatch, capsys):
    class R:
        status_code = 200
        @staticmethod
        def json():
            return {"meta": {"count": 3}, "results": [{"id": f"W{i}"} for i in range(3)]}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    d.seed_terms("T1", ["quasi-whitening"])
    assert "⚠" not in capsys.readouterr().out


def test_seed_terms_default_no_es_un_tope_chico():
    """El default es una MEDICIÓN: con 15 la recuperación daba 7/18; con el slice completo, 13/18."""
    import inspect
    assert inspect.signature(d.seed_terms).parameters["rows_por_termino"].default >= 200


# ── el cero silencioso de OpenAlex: 429 con payload de error (#110) ──────────
def test_json_levanta_ante_payload_de_error(monkeypatch):
    """Medido en vivo: con el presupuesto diario agotado OpenAlex responde 429 con
    {error, message, …} y SIN `results`. Leer sólo `results` daba 0 y la cobertura imprimía
    «openalex 0 registros» como si el backend hubiera mirado — «se acabó la cuota» y «el tema no
    existe en OpenAlex» son conclusiones opuestas (INV-87)."""
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp(
        {"error": "Rate limit exceeded", "message": "Insufficient budget"}, 429))
    with pytest.raises(RuntimeError, match="Rate limit"):
        d._json("http://x")


def test_json_levanta_ante_status_de_error_sin_payload(monkeypatch):
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({"results": []}, 503))
    with pytest.raises(RuntimeError, match="503"):
        d._json("http://x")


def test_json_levanta_ante_respuesta_no_json(monkeypatch):
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp(None, 502))
    with pytest.raises(RuntimeError, match="no-JSON"):
        d._json("http://x")


def test_json_devuelve_el_payload_bueno(monkeypatch):
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({"results": [1]}, 200))
    assert d._json("http://x") == {"results": [1]}


def test_cascade_reporta_el_429_como_FALLO_no_como_cero(monkeypatch):
    """La consecuencia que importa: la cobertura dice FALLÓ, no «0 registros»."""
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp(
        {"error": "Rate limit exceeded", "message": "budget"}, 429))
    out = d.cascade(topic_id="T11447")
    err = dict((b, e) for b, _n, e in out["cobertura"])["openalex"]
    assert err and not err.startswith("NO CORRIÓ")
    assert "Rate limit" in err


# ── #77 · el descubrimiento off-ADS deja registro ────────────────────────────────────────────────

def test_la_cascada_registra_su_corrida(toy_vault, monkeypatch, capsys):
    """#77: la cascada corre tres backends y su resultado moría en stdout. Un tema off-ADS no podía
    responder «sobre qué universo afirma esta nota, y con qué se buscó» — que es justo lo que #64 /
    D-28 garantizan para un tema ADS con `busquedas`.

    Y lo que hay que registrar no son sólo los hallazgos: la **cobertura por backend**, con sus tres
    estados (corrió con N · FALLÓ · NO CORRIÓ y por qué). Un backend que no corrió y uno que corrió
    y no trajo nada se leen igual en un total, y esa distinción es la que hace que «los tres miraron
    y esto es todo lo que hay» sea o no una afirmación honesta.

    @inv INV-121"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "source": "web", "query": 'abs:"independent component"',
                                         "aliases": ["ICA"], "topic": "T11447"}})
    monkeypatch.setattr(d, "cascade", lambda **k: {
        "records": [{"doi": "10.1/a", "bibcode": "2000Hyv", "title": "T", "found_in": ["openalex"]}],
        "undedupable": [],
        "cobertura": [("ads", 3, None), ("arxiv", 0, "timeout"), ("openalex", 1, None)]})
    d._preview_theme("ica", rows=10, min_citadores=2)
    reg = cfg.load_registro("ica") or {}
    ds = cfg.as_list(reg.get("descubrimientos"))
    assert len(ds) == 1
    assert ds[0]["n_records"] == 1 and ds[0]["fecha"]
    cob = ds[0]["cobertura"]
    assert cob["ads"] == {"n": 3, "error": None}
    assert cob["arxiv"] == {"n": 0, "error": "timeout"}, "un backend caído NO es «no hay nada»"


def test_preview_theme_distingue_sin_papers_de_sin_doi(toy_vault, monkeypatch, capsys):
    """AUD-134 — los dos «sin anclaje» piden cosas distintas: correr la mitad ADS, o completar
    los `doi`. Un solo mensaje mandaba a re-ingestar un tema que ya estaba ingestado."""
    monkeypatch.setattr(d.cfg, "load_themes", lambda: {"ica": {"title": "ICA", "topic": "T1"}})
    monkeypatch.setattr(d, "cascade", lambda **k: {"records": [], "undedupable": [],
                                                   "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 4))
    assert d._preview_theme("ica") == 0
    out = capsys.readouterr().out
    assert "4 paper(s) en la bóveda y NINGUNO trae `doi`" in out


def test_seed_dice_cuando_el_topic_tiene_mucho_mas(monkeypatch, capsys):
    """AUD-183 / INV-130 — «no silent caps». `meta.count` dice cuántos hay y se descartaba: el
    llamador recibía `rows` registros sin nada que dijera que el topic tiene 169.977, y la lista se
    leía como el universo.

    Es la misma regla que `seed_terms` aplica doce líneas más arriba en el mismo archivo — el
    arreglo puesto en un sitio y no en su gemelo — y la que ya rige para el `truncated` de ADS."""
    class R:
        status_code = 200

        @staticmethod
        def json():
            return {"meta": {"count": 169977},
                    "results": [{"id": "W1", "title": "T", "cited_by_count": 10}]}
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: R())
    d.seed("T11447", rows=25)
    salida = capsys.readouterr().out
    assert "169977" in salida and "SEMILLA" in salida


def test_preview_declara_lo_que_corta_y_ordena_por_citas_por_ano(toy_vault, monkeypatch, capsys):
    """AUD-184/185 / INV-120-121 — tres recortes mudos en el mismo preview.

    (a) El listado se ordenaba por **cuenta cruda** y este repo tiene una política única
    (`sort_by_citation_rate`, citas/AÑO) porque la cruda repite el sesgo de edad contra lo reciente
    (#79), que es lo que un descubrimiento existe para traer. (b) El corte a `--rows` era mudo: la
    lista se leía como todo lo que la cascada encontró. (c) arXiv se buscaba con un `aliases[:6]`
    silencioso, así que los alias 7+ no existían para nadie."""
    monkeypatch.setattr(d.cfg, "load_themes", lambda: {
        "ica": {"title": "ICA", "query": "q", "topic": "T1",
                "aliases": [f"a{i}" for i in range(9)]}})
    recs = [{"doi": f"10.1/{i}", "title": f"T{i}", "citation_count": 100, "year": 1990,
             "found_in": ["openalex"]} for i in range(4)]
    recs.append({"doi": "10.1/nuevo", "title": "reciente", "citation_count": 90, "year": 2026,
                 "found_in": ["openalex"]})
    monkeypatch.setattr(d, "cascade", lambda **k: {"records": recs, "undedupable": [],
                                                   "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    assert d._preview_theme("ica", rows=2) == 0
    out = capsys.readouterr().out
    assert "y 3 más" in out and "citas/AÑO" in out
    assert "quedan fuera: a6, a7, a8" in out
    # el reciente (90 citas en 1 año) rankea por encima de los viejos (100 en 37)
    assert out.index("reciente") < out.index("T0")
    # y el registro guarda CON QUÉ se buscó
    consulta = cfg.load_registro("ica")["descubrimientos"][-1]["consulta"]
    assert consulta["ads"] == "q" and consulta["topic"] == "T1"
    assert consulta["arxiv"] == [f"a{i}" for i in range(6)]


# ── #210 · seed_terms: la capacidad medida que no tenía entrada de usuario ───

def _tema_ica(**kw):
    base = {"title": "ICA", "query": "q", "aliases": ["ICA"], "topic": "T11447"}
    base.update(kw)
    return {"ica": base}


def test_seed_terms_sale_de_themes_yaml(toy_vault, monkeypatch, capsys):
    """#210 / INV-132 — `_preview_theme` llamaba a `cascade` SIN `term_slices` y no había bandera:
    el eje que la doc mide en 7/18 → 13/18 era inalcanzable desde cualquier entrada de usuario.
    Los términos son curación del tema, así que la fuente por default es themes.yaml.  @inv INV-132"""
    monkeypatch.setattr(d.cfg, "load_themes",
                        lambda: _tema_ica(seed_terms=["noisy ICA", "quasi-whitening"]))
    visto = {}
    monkeypatch.setattr(d, "cascade", lambda **k: visto.update(k) or {
        "records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    assert d._preview_theme("ica") == 0
    assert visto["term_slices"] == ["noisy ICA", "quasi-whitening"]
    assert "seed_terms activo (2)" in capsys.readouterr().out


def test_seed_terms_sigue_apagado_por_default(toy_vault, monkeypatch):
    """#210 punto 3 — sigue siendo opt-in por COSTO (el canje cobertura ↔ triage está medido):
    sin declararlo, `cascade` no lo recibe."""
    monkeypatch.setattr(d.cfg, "load_themes", lambda: _tema_ica())
    visto = {}
    monkeypatch.setattr(d, "cascade", lambda **k: visto.update(k) or {
        "records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    d._preview_theme("ica")
    assert visto["term_slices"] is None


def test_flag_seed_terms_pisa_a_themes_yaml(toy_vault, monkeypatch):
    """#210 punto 1 — la bandera existe y manda sobre lo declarado (probar un término suelto sin
    editar el YAML es justamente el caso de uso del flag).  @inv INV-132"""
    monkeypatch.setattr(d.cfg, "load_themes", lambda: _tema_ica(seed_terms=["viejo"]))
    visto = {}
    monkeypatch.setattr(d, "cascade", lambda **k: visto.update(k) or {
        "records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    assert d.main(["--theme", "ica", "--seed-terms", "noisy ICA,SOBI"]) == 0
    assert visto["term_slices"] == ["noisy ICA", "SOBI"]


def test_cobertura_dice_que_seed_terms_NO_CORRIO(monkeypatch):
    """#210 punto 4 — mismo criterio que `query:`/`topic:` faltantes: un eje apagado que no se
    declara se lee como «la cascada ya miró todo lo que hay».  @inv INV-132"""
    monkeypatch.setattr(d, "seed", lambda tid, rows=200, min_citas=None: [])
    out = d.cascade(topic_id="T11447")
    motivos = {b: err for b, _n, err in out["cobertura"]}
    assert motivos["seed_terms"].startswith("NO CORRIÓ")
    assert "seed_terms:" in motivos["seed_terms"]


def test_cobertura_cuenta_lo_que_trajo_el_slice(monkeypatch):
    """#210 — corrió y trajo N es un tercer estado, distinto de no haber corrido."""
    monkeypatch.setattr(d, "seed", lambda tid, rows=200, min_citas=None: [{"doi": "10.1/a"}])
    monkeypatch.setattr(d, "seed_terms",
                        lambda tid, terms, **k: [{"doi": "10.1/b"}, {"doi": "10.1/c"}])
    out = d.cascade(topic_id="T11447", term_slices=["noisy ICA"])
    fila = next(f for f in out["cobertura"] if f[0] == "seed_terms")
    assert fila == ("seed_terms", 2, None)


def test_registro_guarda_los_seed_terms_de_la_corrida(toy_vault, monkeypatch):
    """#210 — el eje cambia el universo de candidatos por un factor de 3: dos corridas con y sin él
    NO son comparables, y sin dejarlo escrito el registro afirmaría el mismo universo para las dos.  @inv INV-132"""
    monkeypatch.setattr(d.cfg, "load_themes", lambda: _tema_ica(seed_terms=["noisy ICA"]))
    monkeypatch.setattr(d, "cascade", lambda **k: {"records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    guardado = {}
    monkeypatch.setattr(d.cfg, "save_descubrimiento", lambda slug, rec: guardado.update(rec))
    d._preview_theme("ica")
    assert guardado["consulta"]["seed_terms"] == ["noisy ICA"]


def test_el_descubrimiento_guarda_los_identificadores(toy_vault, monkeypatch):
    """#231 — el registro contaba 391 registros y no podía nombrar NINGUNO, mientras el `STATUS.md`
    de la bóveda afirmaba que la cascada había encontrado los ocho trabajos del canon. Encontrados,
    y en ningún carril versionado: declararlos en `sources:` obligaba a re-correr la cascada o a
    tipear las referencias a mano. Es la mitad de #77 que había quedado sin hacer, y el simétrico
    exacto de `busquedas[].bibcodes`, que existe por lo mismo (D-28)."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica",
                                         "source": "web", "query": 'abs:"independent component"',
                                         "aliases": ["ICA"], "topic": "T11447"}})
    monkeypatch.setattr(d, "cascade", lambda **k: {
        "records": [{"doi": "10.1016/0165-1684(94)90029-9", "title": "Independent component "
                     "analysis, a new concept?", "year": 1994, "citation_count": 8000,
                     "found_in": ["openalex", "ads"]}],
        "undedupable": [{"title": "Un capítulo sin DOI", "found_in": ["openalex"]}],
        "cobertura": [("openalex", 1, None)]})
    d._preview_theme("ica", rows=10, min_citadores=2)
    ds = cfg.load_registro("ica")["descubrimientos"][-1]
    enc = ds["encontrados"]
    assert len(enc) == 1
    assert enc[0]["id"] == "doi:10.1016/0165-1684(94)90029-9"
    assert "Independent component" in enc[0]["title"], "un DOI pelado no se puede triar"
    assert enc[0]["found_in"] == ["openalex", "ads"], "la procedencia enruta aunque no clasifique"
    assert ds["no_deduplicables"][0]["title"] == "Un capítulo sin DOI", \
        "mezclarlos afirmaría una identidad que el contrato 2 dice no adivinar"
    assert "id" not in ds["no_deduplicables"][0], "sin DOI ni arXiv id no hay identidad que escribir"


# ── #290 · `--topics`: el primer comando del módulo, con su cobertura ────────
def test_topics_vacio_dice_por_que_y_no_finge_un_resultado(monkeypatch, capsys):
    """#290 — con cero filas salía SÓLO la nota de cierre («el filtro por topic es lo que hace
    usable el ranking…»), una frase sobre resultados que no estaban, y exit 0. Así, «OpenAlex
    contestó y su taxonomía no tiene nada parecido» se leía igual que «la llamada falló», y los dos
    piden lo contrario. Medido: `--topics "matrix denoising"` no dice nada."""
    monkeypatch.setattr(d, "topics", lambda q, rows=5: [])
    assert d.print_topics("matrix denoising") == 0
    out = capsys.readouterr().out
    assert "sin topic para «matrix denoising»" in out
    assert "no tiene ninguno que matchee" in out
    assert "hace usable el ranking" not in out, "la nota de cierre habla de filas que no hay"


def test_topics_que_falla_sale_como_FALLO_y_no_como_cero(monkeypatch, capsys):
    """Contrato 3 del módulo: un backend caído no es un backend vacío. Hoy `_json` propaga y el
    operador ve un traceback donde el resto del módulo imprime una línea de cobertura."""
    def revienta(q, rows=5):
        raise RuntimeError("OpenAlex HTTP 429: Rate limit exceeded")
    monkeypatch.setattr(d, "topics", revienta)
    assert d.print_topics("independent component analysis") == 1
    out = capsys.readouterr().out
    assert "FALLÓ" in out and "429" in out
    assert "NO significa" in out


def test_topics_con_filas_imprime_la_nota_y_ofrece_la_lista(monkeypatch, capsys):
    monkeypatch.setattr(d, "topics", lambda q, rows=5: [
        {"id": "T11447", "name": "BSS", "works_count": 55070},
        {"id": "T10500", "name": "Compressive Sensing", "works_count": 30000}])
    assert d.print_topics("ICA") == 0
    out = capsys.readouterr().out
    assert "T11447" in out and "hace usable el ranking" in out
    assert "topic: [T11447, T10500]" in out, "#293: el campo acepta varios y hay dos candidatos"


# ── #293 · el topic es una LISTA, y el filtro se decide por término ──────────
def test_topic_filter_acepta_escalar_lista_y_coma():
    """⚠ El escalar es el caso que YA existía en toda instancia: `as_list` devuelve `[]` para un
    escalar, así que resolverlo con ese helper convertía cada `topic: T11447` declarado en «sin
    topic» — en silencio, que es el modo de falla que este issue viene a cerrar."""
    assert d.topic_filter("T11447") == "T11447"
    assert d.topic_filter(["T11447", "T10500"]) == "T11447|T10500"
    assert d.topic_filter("T11447,T10500") == "T11447|T10500"
    assert d.topic_filter(["T1", "T1"]) == "T1", "sin repetir"
    assert d.topic_filter(None) is None and d.topic_filter([]) is None


def test_preview_theme_manda_el_topic_en_or(toy_vault, monkeypatch, capsys):
    """#293 — medido: la familia del blanqueo heterocedástico está repartida en CINCO topics, y el
    mismo trabajo cae en topics distintos según sea preprint o publicado. Con `topic:` escalar,
    cuatro de esos cinco son inalcanzables hagas los `seed_terms` que hagas."""
    monkeypatch.setattr(d.cfg, "load_themes",
                        lambda: _tema_ica(topic=["T11447", "T10500", "T11716"]))
    visto = {}
    monkeypatch.setattr(d, "cascade", lambda **k: visto.update(k) or {
        "records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    assert d._preview_theme("ica") == 0
    assert visto["topic_id"] == "T11447|T10500|T11716"
    assert cfg.load_registro("ica")["descubrimientos"][-1]["topic"] == "T11447|T10500|T11716"


def _fake_oa(monkeypatch, universo, paginas):
    """Doble de OpenAlex: la request de conteo (`per-page=1`) y las páginas del slice."""
    urls = []

    def fake(url, **k):
        urls.append(url)
        vueltas = len([u for u in urls if "cursor" in u])

        class R:
            status_code = 200
            @staticmethod
            def json():
                if "cursor" not in url:
                    return {"meta": {"count": universo}, "results": []}
                return paginas[min(vueltas - 1, len(paginas) - 1)]
        return R()
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    return urls


def test_seed_terms_saca_el_topic_cuando_el_termino_es_AUTOFILTRANTE(monkeypatch, capsys):
    """#293 — `HeteroPCA` tiene **9 works en todo OpenAlex** y el topic deja 4: ahí el filtro sólo
    puede sacar señal, y el universo entero se triagea en una pantalla. El valor del filtro escala
    con la ambigüedad del término, así que se mide cuál es cuál."""
    urls = _fake_oa(monkeypatch, 9, [{"meta": {"count": 9}, "results": [{"id": "W1"}]}])
    d.seed_terms("T11447", ["HeteroPCA"])
    slice_url = [u for u in urls if "cursor" in u][0]
    assert "topics.id" not in slice_url
    out = capsys.readouterr().out
    assert "9 works sin filtro" in out and "SIN topic (autofiltrante)" in out


def test_seed_terms_MANTIENE_el_topic_cuando_el_termino_es_ambiguo(monkeypatch, capsys):
    """⚠ La doctrina no se afloja: `gaussian moments` tiene 13.396 works y `weighted PCA` 6.790 —
    ahí el filtro es lo que hace usable el ranking (el top 30 sin filtro es AlphaFold y guías de
    cardiología)."""
    urls = _fake_oa(monkeypatch, 13396, [{"meta": {"count": 414}, "results": [{"id": "W1"}]}])
    d.seed_terms("T11447", ["gaussian moments"])
    slice_url = [u for u in urls if "cursor" in u][0]
    assert "topics.id" in slice_url
    assert "∩ topic T11447" in capsys.readouterr().out


def test_seed_terms_filtra_si_no_pudo_contar_el_universo(monkeypatch, capsys):
    """D-43 — un chequeo que no pudo correr no se lee como veredicto: sin el conteo se filtra, que
    es el modo conocido, y se DICE que no se pudo contar."""
    def fake(url, **k):
        class R:
            status_code = 200
            @staticmethod
            def json():
                if "cursor" not in url:
                    raise ValueError("no json")
                return {"meta": {"count": 5}, "results": [{"id": "W1"}]}
        return R()
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    d.seed_terms("T11447", ["noisy ICA"])
    out = capsys.readouterr().out
    assert "no se pudo contar el universo" in out and "∩ topic" in out


# ── #294 · el slice se PAGINA, y la perilla del aviso existe ────────────────
def test_seed_terms_pagina_el_slice(monkeypatch):
    """#294 — el docstring justificaba el cap diciendo que paginar el slice es asequible, y el
    cuerpo hacía UNA request con `per-page` topeado en los 200 del backend. Medidos: dos papers del
    gold standard quedaban fuera del top 200 de su slice, los dos exactamente de la cola
    especialista que este eje existe para alcanzar.  @inv INV-132"""
    urls = _fake_oa(monkeypatch, 1405, [
        {"meta": {"count": 1405, "next_cursor": "c2"},
         "results": [{"id": f"W{i}"} for i in range(200)]},
        {"meta": {"count": 1405, "next_cursor": None},
         "results": [{"id": f"W{200 + i}"} for i in range(50)]}])
    out = d.seed_terms("T11447", ["noisy independent component analysis"], rows_por_termino=250)
    assert len(out) == 250, "sin paginar sólo llegaban los primeros 200"
    assert len([u for u in urls if "cursor" in u]) == 2


def test_seed_terms_no_trae_mas_de_rows_por_termino(monkeypatch):
    """El tope sigue siendo un tope: paginar no es traer el slice entero sin que nadie lo pida."""
    _fake_oa(monkeypatch, 5000, [{"meta": {"count": 5000, "next_cursor": "c2"},
                                  "results": [{"id": f"W{i}"} for i in range(200)]}])
    out = d.seed_terms("T1", ["matrix denoising"], rows_por_termino=200)
    assert len(out) == 200


def test_el_aviso_de_truncamiento_nombra_una_perilla_QUE_EXISTE(monkeypatch, capsys):
    """#294 / INV-132 — el aviso mandaba subir `rows_por_termino`, que no se podía subir desde
    ninguna entrada de usuario (`cascade` no lo pasaba, no había flag ni campo de tema) y que por
    encima de 200 era un no-op silencioso. Un remedio inexistente deja al operador donde lo dejaba
    el cap mudo.  @inv INV-132"""
    _fake_oa(monkeypatch, 5000, [{"meta": {"count": 579, "next_cursor": None},
                                  "results": [{"id": f"W{i}"} for i in range(15)]}])
    d.seed_terms("T11447", ["noisy ICA"], rows_por_termino=15)
    out = capsys.readouterr().out
    assert "579" in out and "themes.yaml" in out and "--rows-por-termino" in out
    assert "--rows-por-termino" in _flags_de_main(), "la perilla tiene que ser alcanzable"


def _flags_de_main():
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), pytest.raises(SystemExit):
        d.main(["--help"])
    return buf.getvalue()


def test_rows_por_termino_sale_del_tema_y_el_flag_lo_pisa(toy_vault, monkeypatch, capsys):
    monkeypatch.setattr(d.cfg, "load_themes",
                        lambda: _tema_ica(seed_terms=["noisy ICA"], rows_por_termino=600))
    visto = {}
    monkeypatch.setattr(d, "cascade", lambda **k: visto.update(k) or {
        "records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    d._preview_theme("ica")
    assert visto["rows_por_termino"] == 600
    assert "rows_por_termino = 600" in capsys.readouterr().out, "una perilla movida se DECLARA"
    d._preview_theme("ica", rows_por_termino_cli=1000)
    assert visto["rows_por_termino"] == 1000
    # y el registro deja escrito con qué perilla corrió: el universo del slice depende de ella
    assert cfg.load_registro("ica")["descubrimientos"][-1]["consulta"]["rows_por_termino"] == 1000


def test_seed_terms_sin_topic_declarado_corre_igual_y_lo_dice(monkeypatch, capsys):
    """El slice es DENTRO del topic, pero un tema sin `topic:` no tiene por qué perder el eje: se
    corre sin filtro y se dice cuál de los dos motivos es (no es lo mismo que «autofiltrante»)."""
    urls = _fake_oa(monkeypatch, 13396, [{"meta": {"count": 13396}, "results": [{"id": "W1"}]}])
    d.seed_terms(None, ["gaussian moments"])
    assert "topics.id" not in [u for u in urls if "cursor" in u][0]
    assert "el tema no declara `topic:`" in capsys.readouterr().out


def test_la_perilla_se_declara_SOLO_cuando_cambia_algo(toy_vault, monkeypatch, capsys):
    """La línea existe para decir «esta corrida no es comparable con la anterior». Con el default,
    o sin slices, no hay nada que declarar y el aviso sería ruido — que es cómo un aviso deja de
    leerse."""
    monkeypatch.setattr(d, "cascade", lambda **k: {"records": [], "undedupable": [],
                                                   "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    monkeypatch.setattr(d.cfg, "load_themes",
                        lambda: _tema_ica(seed_terms=["noisy ICA"], rows_por_termino=200))
    d._preview_theme("ica")
    assert "rows_por_termino =" not in capsys.readouterr().out, "el default no se anuncia"
    monkeypatch.setattr(d.cfg, "load_themes", lambda: _tema_ica(rows_por_termino=600))
    d._preview_theme("ica")
    assert "rows_por_termino =" not in capsys.readouterr().out, "sin slices la perilla no corre"


def test_el_anclaje_declara_su_propio_corte(toy_vault, monkeypatch, capsys):
    """AUD-185 aplicado al segundo listado: el corte a `--rows` del ANCLAJE no tenía test, y un
    corte mudo se lee como «esto es todo lo que hay» (la misma regla que este archivo aplica al
    slice y al listado principal)."""
    monkeypatch.setattr(d.cfg, "load_themes", lambda: _tema_ica())
    monkeypatch.setattr(d, "cascade", lambda **k: {"records": [], "undedupable": [],
                                                   "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([{"doi": "10.1/a"}], 1))
    monkeypatch.setattr(d, "anchored_records", lambda recs, min_citadores=2, rows=25: (
        [{"title": f"T{i}", "citadores": 3, "citation_count": 5, "year": 2000} for i in range(4)],
        []))
    d._preview_theme("ica", rows=2)
    assert "y 2 más" in capsys.readouterr().out


def test_rows_por_termino_invalido_no_rompe_la_cascada(toy_vault, monkeypatch):
    """Un `rows_por_termino: mucho` tipeado a mano no puede tumbar la corrida ni convertirse en un
    tope inventado: vuelve al default declarado."""
    monkeypatch.setattr(d.cfg, "load_themes", lambda: _tema_ica(rows_por_termino="mucho"))
    visto = {}
    monkeypatch.setattr(d, "cascade", lambda **k: visto.update(k) or {
        "records": [], "undedupable": [], "cobertura": []})
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    assert d._preview_theme("ica") == 0
    assert visto["rows_por_termino"] == 200


# ── #313 · la cascada de ADQUISICIÓN también mira arXiv ─────────────────────
def test_resolve_pdf_cae_a_arxiv_por_titulo_exacto(toy_vault, monkeypatch, capsys):
    """#313 — la cascada era OpenAlex → Unpaywall → rendirse, en un repo con dos módulos de arXiv y
    con `fetch_pdf` probando el eprint PRIMERO en el carril ADS. El carril `sources:` (off-ADS) sólo
    tiene esta función. Medido: las **2** fuentes `pending: paywall` de una bóveda eran obtenibles,
    y una estaba en arXiv con el mismo título y los mismos autores.

    Un falso «sin copia libre» no es un fallo transitorio: `pending` es una DECLARACIÓN, y como esta
    función propone y no reescribe, congela la fuente como inconseguible hasta que alguien se
    acuerde."""
    monkeypatch.setattr(d, "_json", lambda url: {"best_oa_location": None,
                                                 "display_name": "Painful intelligence"})
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({"best_oa_location": None}))
    import search_arxiv
    monkeypatch.setattr(search_arxiv, "search",
                        lambda q, rows=100: [{"title": "Painful Intelligence",
                                              "arxiv_id": "2303.16535v2"}])
    url, why = d.resolve_pdf("10.1016/j.patter.2023.100844")
    assert url == "https://arxiv.org/pdf/2303.16535v2"
    assert "arXiv por título exacto" in why
    assert "eprint" in why, "un eprint NO es la versión publicada, y eso decide cómo se cita (#57)"


def test_resolve_pdf_NO_acepta_un_titulo_aproximado(toy_vault, monkeypatch, capsys):
    """⛔ Nunca por título aproximado: `openalex.py` midió que el matcheo por título resolvió 18 de
    25 casos y **2 apuntaban a otro trabajo**. Acá el costo de errar es peor que un `pending`: la
    nota citaría un documento que nadie abrió."""
    monkeypatch.setattr(d, "_json", lambda url: {"best_oa_location": None,
                                                 "display_name": "Noisy ICA with unknown noise"})
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({"best_oa_location": None}))
    import search_arxiv
    monkeypatch.setattr(search_arxiv, "search",
                        lambda q, rows=100: [{"title": "Noisy ICA with unknown noise covariance",
                                              "arxiv_id": "1234.5678"}])
    url, why = d.resolve_pdf("10.1/x")
    assert url is None
    assert "ni arXiv" in why, "el motivo enumera lo que SE CONSULTÓ, no «no hay copia libre»"


def test_dos_eprints_con_el_mismo_titulo_no_se_adivinan(toy_vault, monkeypatch, capsys):
    """Ambigüedad → `None` con el motivo, nunca una elección. Es la misma regla del dedup por DOI:
    ante dos candidatos idénticos, adivinar es cómo una cita termina apuntando a otro trabajo."""
    monkeypatch.setattr(d, "_json", lambda url: {"best_oa_location": None,
                                                 "display_name": "Deflated HeteroPCA"})
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({"best_oa_location": None}))
    import search_arxiv
    monkeypatch.setattr(search_arxiv, "search", lambda q, rows=100: [
        {"title": "Deflated HeteroPCA", "arxiv_id": "2303.06198"},
        {"title": "deflated heteropca", "arxiv_id": "2401.00001"}])
    url, why = d.resolve_pdf("10.1/dup")
    assert url is None and "ni arXiv" in why
    assert "2 eprints con el mismo título" in capsys.readouterr().out


def test_el_motivo_dice_si_arxiv_NO_se_consulto(toy_vault, monkeypatch):
    """D-43 en el mensaje: sin título no se pudo buscar en arXiv, y eso no se lee igual que «se
    buscó y no está»."""
    monkeypatch.setattr(d, "_json", lambda url: {"best_oa_location": None})
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({"best_oa_location": None}))
    _url, why = d.resolve_pdf("10.1/sin-titulo")
    assert "arXiv NO se consultó" in why


# ── #361 · el anclaje honra el contrato de cobertura (corrió con N · FALLÓ · NO CORRIÓ) ─────────

def _tema_ica_offads():
    return {"ica": {"title": "ICA", "area": "methods", "concept": "ica", "source": "web",
                    "query": 'abs:"independent component"', "aliases": ["ICA"], "topic": "T11447"}}


def _cascada_vacia(**k):
    return {"records": [], "undedupable": [], "cobertura": [("ads", 0, None)]}


def test_el_anclaje_que_FALLA_se_declara_y_no_tumba_el_preview(toy_vault, monkeypatch, capsys):
    """#361 (a) — `cascade` envuelve cada backend y honra los tres estados de #290; el anclaje —la
    etapa que `CLAUDE.md` declara «la de más apalancamiento»— iba desnudo: un 429 de OpenAlex
    terminaba en traceback, sin línea de cierre, y con el resultado de las etapas que SÍ corrieron
    perdido. Medido en `icasso`: la cascada dijo «openalex FALLÓ» y el anclaje murió dos líneas
    después.  @inv INV-121"""
    write_yaml(cfg.THEMES_YAML, _tema_ica_offads())
    monkeypatch.setattr(d, "cascade", _cascada_vacia)
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([{"doi": "10.1/z"}], 1))

    def revienta(*a, **k):
        raise RuntimeError("OpenAlex HTTP 429: Insufficient budget")
    monkeypatch.setattr(d, "anchored_records", revienta)
    assert d._preview_theme("ica") == 0, "un backend caído no es un traceback"
    out = capsys.readouterr().out
    assert "anclaje" in out and "FALLÓ" in out and "Insufficient budget" in out, out
    assert "CANDIDATOS" in out, "la línea de cierre tiene que salir igual"
    cob = cfg.as_list(cfg.load_registro("ica").get("descubrimientos"))[-1]["cobertura"]
    assert cob["anclaje"]["n"] == 0 and "Insufficient budget" in cob["anclaje"]["error"], cob


def test_el_anclaje_que_corrio_queda_en_la_cobertura_del_registro(toy_vault, monkeypatch, capsys):
    """#361 (a) — el registro guardaba la cobertura de los tres backends y NADA del anclaje, así que
    «corrió y devolvió N» y «no llegó a preguntar» se leían igual desde el disco."""
    write_yaml(cfg.THEMES_YAML, _tema_ica_offads())
    monkeypatch.setattr(d, "cascade", _cascada_vacia)
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([{"doi": "10.1/z"}], 1))
    monkeypatch.setattr(d, "anchored_records", lambda a, min_citadores=2, rows=25: (
        [{"title": "canon", "citation_count": 1, "citadores": 2, "found_in": ["anclado"]}], []))
    assert d._preview_theme("ica") == 0
    cob = cfg.as_list(cfg.load_registro("ica").get("descubrimientos"))[-1]["cobertura"]
    assert cob["anclaje"] == {"n": 1, "error": None}, cob
    assert "anclaje" in capsys.readouterr().out


def test_el_anclaje_que_NO_CORRIO_lo_dice_en_la_cobertura(toy_vault, monkeypatch, capsys):
    """#361 (a) — sin papers con DOI el anclaje no puede correr: tercer estado, con su motivo, y
    distinto de FALLÓ (D-43)."""
    write_yaml(cfg.THEMES_YAML, _tema_ica_offads())
    monkeypatch.setattr(d, "cascade", _cascada_vacia)
    monkeypatch.setattr(d, "_theme_anchor", lambda s, c=None: ([], 0))
    monkeypatch.setattr(d, "anchored_records",
                        lambda *a, **k: pytest.fail("sin ancla no se consulta nada"))
    assert d._preview_theme("ica") == 0
    cob = cfg.as_list(cfg.load_registro("ica").get("descubrimientos"))[-1]["cobertura"]
    assert cob["anclaje"]["n"] == 0 and str(cob["anclaje"]["error"]).startswith("NO CORRIÓ"), cob


# ── #358 · la cascada del archivo: Europe PMC, y TODOS los candidatos en orden ─────────────────────

def _oa_vacio(url, **k):
    """OpenAlex y Unpaywall sin copia; Europe PMC con la respuesta REAL del 2026-09-04 para
    10.1093/bioinformatics/btz225 (recortada a los campos que se leen)."""
    if d.EUROPEPMC in url:
        return _Resp({"resultList": {"result": [
            {"id": "30938767", "source": "MED", "pmcid": "PMC6821374",
             "doi": "10.1093/bioinformatics/btz225", "isOpenAccess": "Y", "inEPMC": "Y",
             "hasPDF": "Y"}]}})
    return _Resp({"best_oa_location": {"pdf_url": None, "url_for_pdf": None}})


def test_resolve_pdf_cae_a_europepmc_antes_de_arxiv(monkeypatch):
    """#358 — Europe PMC cubre justo la literatura que el modo off-ADS trae (biomedicina,
    neuroimagen, bioinformática) y no estaba en ninguna cascada. Medido: resolvió el paper cuya
    única copia según OpenAlex vivía en un host que bloquea bots (OUP tras Cloudflare)."""
    monkeypatch.setattr(d.requests, "get", _oa_vacio)
    monkeypatch.setattr(d, "_arxiv_pdf", lambda t: pytest.fail("Europe PMC va ANTES de arXiv"))
    url, why = d.resolve_pdf("10.1093/bioinformatics/btz225", title="Icasso")
    assert url == "https://europepmc.org/articles/PMC6821374?pdf=render" and "Europe PMC" in why


def test_europepmc_no_propone_lo_cerrado_ni_lo_sin_pmcid(monkeypatch):
    """#358 — `isOpenAccess: N` o sin `pmcid` no es una copia: proponerla sería el «encontré»
    que no consigue nada."""
    for fila in ({"pmcid": "PMC1", "isOpenAccess": "N"}, {"isOpenAccess": "Y"}):
        monkeypatch.setattr(d.requests, "get", lambda url, **k: _Resp(
            {"resultList": {"result": [fila]}} if d.EUROPEPMC in url
            else {"best_oa_location": {}}))
        assert d._europepmc_pdf("10.1/x")[0] is None, fila


def test_iter_pdf_candidates_devuelve_todos_en_orden_con_su_procedencia(monkeypatch):
    """#358 — `resolve_pdf` se queda con el PRIMERO; el carril ADS de `fetch_pdf` necesita
    TODOS: medido, la primera URL (OpenAlex → OUP) devolvía un desafío de Cloudflare con 200 y la
    copia real estaba en el tercero. Cada candidato lleva su `pdf_source` (#57): sólo arXiv es
    `eprint`; una ubicación OA `publishedVersion` es `publisher`; lo demás, desconocido (`None`)."""
    def fake(url, **k):
        if d.EUROPEPMC in url:
            return _Resp({"resultList": {"result": [{"pmcid": "PMC9", "isOpenAccess": "Y"}]}})
        if d.UNPAYWALL in url:
            return _Resp({"best_oa_location": {"url_for_pdf": "http://u/b.pdf", "version": "acceptedVersion"}})
        return _Resp({"best_oa_location": {"pdf_url": "http://o/a.pdf", "version": "publishedVersion"}})
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d, "_arxiv_pdf", lambda t: ("https://arxiv.org/pdf/1.1", "arXiv por título exacto"))
    cands = list(d.iter_pdf_candidates("10.1/x", title="T"))
    assert [c[0] for c in cands] == ["http://o/a.pdf", "http://u/b.pdf",
                                     "https://europepmc.org/articles/PMC9?pdf=render",
                                     "https://arxiv.org/pdf/1.1"]
    assert [c[2] for c in cands] == ["publisher", None, None, "eprint"]


def test_AUD508_una_ubicacion_OA_submittedVersion_es_el_eprint(monkeypatch):
    """AUD-508 — `_oa_source` colapsaba todo lo no-`publishedVersion` a `None`: un preprint de
    bioRxiv o de un repositorio (`submittedVersion`) llegaba a `fetch_pdf` como desconocido, y con
    versión publicada sin `acepta_preprint` se instalaba en silencio. Es el eprint: se declara así,
    y el `acceptedVersion` (post-referato) sigue desconocido."""
    assert d._oa_source({"version": "submittedVersion"}) == "eprint"
    assert d._oa_source({"version": "acceptedVersion"}) is None
    assert d._oa_source({"version": "publishedVersion"}) == "publisher"
    assert d._oa_source({}) is None


def test_resolve_pdf_nombra_a_europepmc_entre_lo_consultado(monkeypatch):
    """#358 — el motivo enumera LO QUE SE CONSULTÓ (un `pending` congela la fuente hasta que
    alguien se acuerde): si Europe PMC entró a la cascada, tiene que figurar."""
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({}))
    url, why = d.resolve_pdf("10.1/x")
    assert url is None and "Europe PMC" in why


def test_iter_pdf_candidates_sin_doi_no_consulta_nada(monkeypatch):
    """#358 — sin DOI no hay por dónde empezar: ni una llamada."""
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: pytest.fail("no debería consultar"))
    monkeypatch.setattr(d, "_json", lambda *a, **k: pytest.fail("no debería consultar"))
    assert list(d.iter_pdf_candidates(None)) == [] and list(d.iter_pdf_candidates("")) == []


def test_505_HAL_entra_a_la_cascada_del_PDF_antes_de_arXiv(monkeypatch):
    """#505 — HAL aloja el texto completo de muchos depósitos (`fileMain_s`) y no estaba en la
    cascada. Va después de Europe PMC y antes de arXiv (resuelve por DOI, sin adivinar), con
    `pdf_source` desconocido: el depósito puede ser el manuscrito del autor. Y el motivo del
    «sin copia libre» lo nombra entre lo consultado."""
    def fake(url, params=None, **k):
        if url == d.hal.API:
            return _Resp({"response": {"docs": [{"halId_s": "hal-1", "doiId_s": "10.1/x",
                                                 "fileMain_s": "https://hal.science/hal-1/document"}]}})
        return _Resp({"best_oa_location": {}})
    monkeypatch.setattr(d.requests, "get", fake)
    monkeypatch.setattr(d, "_europepmc_pdf", lambda doi: (None, ""))
    monkeypatch.setattr(d, "_arxiv_pdf", lambda t: ("https://arxiv.org/pdf/1.1", "arXiv"))
    cands = list(d.iter_pdf_candidates("10.1/x", title="T"))
    assert [c[0] for c in cands] == ["https://hal.science/hal-1/document", "https://arxiv.org/pdf/1.1"]
    assert cands[0][2] is None and "HAL" in cands[0][1]
    monkeypatch.setattr(d.requests, "get", lambda *a, **k: _Resp({}))
    assert "HAL" in d.resolve_pdf("10.1/x")[1]


def test_693_arxiv_por_titulo_exacto_compara_con_fold_key(monkeypatch):
    """#693 — `_arxiv_pdf._norm` sólo pasaba a minúsculas y colapsaba espacios: `:` contra `--` o una
    diéresis hacían «sin copia libre» → `pending: paywall`. La forma de comparar es `cfg.fold_key`."""
    import search_arxiv
    monkeypatch.setattr(search_arxiv, "search", lambda q, rows=100: [
        {"title": "Independent Component Analysis -- A Tutorial", "arxiv_id": "1404.2986"}])
    url, why = d._arxiv_pdf("Independent component analysis: a tutorial")
    assert url == "https://arxiv.org/pdf/1404.2986", why
