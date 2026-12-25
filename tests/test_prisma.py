"""prisma.py — el flujo de selección de un sujeto (#706).

Qué protege: cada paper cae en UNA caja y las cajas suman el total. Restar los contadores del
registro daba más descartes que papers, porque los del chaining y el barrido no están en
`busquedas[].bibcodes`.
"""
from __future__ import annotations

from collections import Counter

import lib_config as cfg
import prisma
from conftest import mk_note, write_yaml


def _seed():
    """A star with one paper per box, plus an alias and a paper read here that belongs elsewhere."""
    def vista(fuente="pdf"):
        return [{"sujeto": "Estrella S", "tipo": "star", "fecha": "2026-10-01", "fuente": fuente}]
    otra = [{**vista()[0], "sujeto": "Otra"}]
    write_yaml(cfg.STARS_YAML, {"Estrella S": {"slug": "s", "extra_core": [
        {"bibcode": "2020Nota", "via": "usuario", "motivo": "m"}]}})
    base = {"tags": ["paper"], "stars": ["Estrella S"], "pdf": "x.pdf"}
    notas = {
        # canonical note of a preprint the search also brought: one paper, two bibcodes
        # …read first from the abstract and then from the PDF: not «sólo por el abstract» (#519)
        "2021Pub": {**base, "vistas": vista("abstract") + [{**vista()[0], "enfasis": "ruido"}],
                    "versions": [{"bibcode": "2020arXiv1", "pdf_source": "eprint"}]},
        "2021Abs": {**base, "vistas": vista("abstract")},
        "2021SinVista": {**base, "methods": ["x"]},
        "2021Poda": {**base, "vistas": vista(),
                     "no_sintetizado": [{"sujeto": "Estrella S", "motivo": "regla de poda"}]},
        "2021NoVista": {**base, "no_vista": [{"sujeto": "Estrella S", "motivo": "otro eje"}]},
        "2021Drop": {**base, "vistas": vista()},
        "2021Cola": {**base, "vistas": vista()},
        # read for ANOTHER subject only: neither «read for this one» nor «never read»
        "2021OtroPoda": {**base, "vistas": otra,
                         "no_sintetizado": [{"sujeto": "Estrella S", "motivo": "otro sujeto"}]},
        "2021OtroDrop": {**base, "vistas": otra},
        "2021OtroCola": {**base, "vistas": otra},
        "2021SinLeer": base,
        "2021SinPdf": {**base, "pdf": None, "pending_source": "paywall"},
        "2021Refuta": {**base, "stars": ["Otra"], "vistas": vista()},      # read, claim withdrawn
    }
    for stem, fm in notas.items():
        mk_note(cfg.PAPERS, stem, {"bibcode": stem, **fm}, f"# {stem}\n")
    mk_note(cfg.STARS, "s", {"name": "Estrella S", "slug": "s"},
            "# S\n\nDice [[2021Pub]], [[2021Abs]] y [[2021SinVista]].\n")

    def drop(motivo, **kw):
        return {"decision": "descartado", "motivo": motivo, "fecha": "2026-10-01", **kw}
    cfg.save_registro("s", {"slug": "s", "busquedas": [
        {"fecha": "2026-10-01", "query": "q", "n_total": 3,
         "bibcodes": ["2020arXiv1", "2021Pub", "2019Lente"]},
        {"fecha": "2026-10-02", "query": "q", "n_total": 2, "n_candidates": 4, "truncated": True,
         "bibcodes": ["2021Pub", "2021Abs"]}],
        "barridos": [{"fecha": "2026-10-02", "bibcodes": ["2018Barrido", "2018Chain"]}],
        "decisiones": {"2018Chain": drop("otra estrella"), "2017Chain": drop("otra estrella"),
                       "2021Drop": drop("no aporta", origen="sujeto"),
                       "2021OtroDrop": drop("no aporta", origen="sujeto"),
                       "2021Refuta": drop("polisemia", origen="sujeto")}})


def test_706_cada_paper_cae_en_UNA_caja_con_su_motivo(toy_vault):
    _seed()
    f = prisma.flow("s", "star")
    assert f["cajas"] == {
        "2021Pub": (prisma.INCLUIDO, ""), "2021Abs": (prisma.INCLUIDO, ""),
        "2021SinVista": (prisma.INCLUIDO, ""),
        "2019Lente": (prisma.LENTE, ""),
        "2018Chain": (prisma.CRIBADO, "otra estrella"),
        "2017Chain": (prisma.CRIBADO, "otra estrella"),
        "2021NoVista": (prisma.CRIBADO, "otro eje"),
        "2021Poda": (prisma.LEIDO_FUERA, "regla de poda"),
        "2021Drop": (prisma.LEIDO_FUERA, "no aporta"),
        "2021Refuta": (prisma.LEIDO_FUERA, "polisemia"),
        "2018Barrido": (prisma.SIN_JUZGAR, ""), "2020Nota": (prisma.SIN_NOTA, ""),
        "2021SinPdf": (prisma.SIN_PDF, "paywall"), "2021SinLeer": (prisma.SIN_LEER, ""),
        "2021Cola": (prisma.SIN_SINTESIS, ""),
        "2021OtroPoda": (prisma.LEIDO_OTRO, "otro sujeto"),
        "2021OtroDrop": (prisma.LEIDO_OTRO, "no aporta"),
        "2021OtroCola": (prisma.SIN_SINTESIS_OTRO, ""),
    }
    assert f["busqueda"] == {"2021Pub", "2019Lente", "2021Abs"}
    assert (f["duplicados"], f["sin_vista"], f["abstract"]) == (1, 1, 1)


def test_706_el_reporte_cierra_las_cuentas_y_declara_lo_que_no_mide(toy_vault, capsys):
    _seed()
    antes = {p: p.read_bytes() for p in cfg.VAULT.rglob("*") if p.is_file()}
    assert prisma.main(["s"]) == 0
    out = capsys.readouterr().out
    assert out.strip() == prisma.report("s", "star").strip()
    filas = {c[1].strip(" *"): int(c[2].strip(" *"))
             for c in (li.split("|") for li in out.splitlines()) if len(c) == 4 and c[2].strip(" *").isdigit()}
    etapas = [filas[c.capitalize()] for c in prisma.ETAPAS] + [filas["Pendientes"]]
    assert sum(etapas) == filas["Identificados**, sin duplicados"] == 18
    assert sum(filas.get(f"· {c}", 0) for c in prisma.PENDIENTES) == filas["Pendientes"] == 6
    assert "- 2 — otra estrella" in out and "- 1 — paywall" in out
    assert "Última búsqueda: 2026-10-02." in out
    for aviso in ("un solo revisor", "truncada", "4 candidatos sin juzgar", "sólo por el abstract",
                  "sin una lectura para este sujeto", "no guarda el motivo"):
        assert aviso in out, aviso
    assert "Corpus declarado" not in out
    assert {p: p.read_bytes() for p in cfg.VAULT.rglob("*") if p.is_file()} == antes, "sólo lectura"


def test_706_un_tema_sin_busqueda_se_declara(toy_vault, capsys):
    write_yaml(cfg.THEMES_YAML, {"t": {"title": "T", "concept": "t", "area": "methods", "sources": [
        {"key": "2019Loc", "via": "usuario", "motivo": "m"}]}})
    cfg.save_registro("t", {"slug": "t", "descubrimientos": [{"n_records": 7}, {"n_records": 2}],
                            "busquedas": [{"fecha": "2026-10-01", "query": None, "n_total": 3}]})
    mk_note(cfg.PAPERS, "2019Loc", {"thesis_links": ["t"], "pdf": "x.pdf"}, "#\n")
    assert Counter(c for c, _m in prisma.flow("t", "theme")["cajas"].values()) == {prisma.SIN_LEER: 1}
    assert prisma.main(["t"]) == 0
    out = capsys.readouterr().out
    assert "Corpus declarado" in out and "propuso 9 registros" in out
    assert "no guardó sus bibcodes" in out and "ninguna registrada" not in out


def test_706_slug_inexistente_rehusa(toy_vault, capsys):
    assert prisma.main(["nadie"]) == 2
    assert "nadie" in capsys.readouterr().out
