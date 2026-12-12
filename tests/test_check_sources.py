"""check_sources.py — lo DECLARADO en `sources:` contra su `doi` (Crossref) o la primera página del
PDF (#353). Red sin red: el doble de Crossref deriva de la respuesta REAL capturada el 2026-09-04
para 10.1371/journal.pone.0027594 (el caso del issue), recortada a los campos que se leen."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_sources as cs  # noqa: E402
import lib_config as cfg  # noqa: E402
from conftest import write_yaml  # noqa: E402

# Respuesta REAL de Crossref (2026-09-04) para el DOI del issue, recortada. Es el paper de PENDSE;
# la nota de la bóveda decía «Yang», derivado del nombre del archivo `RAICAR-N.pdf`.
PENDSE = {"author": [{"family": "Pendse", "given": "Gautam V.", "sequence": "first"},
                     {"family": "Borsook", "given": "David", "sequence": "additional"}],
          "issued": {"date-parts": [[2011, 12, 12]]},
          "title": ["A Simple and Objective Method for Reproducible Resting State Network (RSN) "
                    "Detection in fMRI"]}


def _crossref(monkeypatch, msg, estado="ok", datacite=None):
    """Los DOS carriles de red del chequeo, mockeados juntos: Crossref y —desde #400— DataCite.

    Mockearlos por separado es cómo un test se escapa a la red: el carril nuevo cuelga del mismo
    `doi`, así que dejarlo suelto hacía que la guarda offline de la suite lo cazara (y bien)."""
    monkeypatch.setattr(cs.cr, "crossref_message", lambda doi, headers: (msg, estado))
    monkeypatch.setattr(cs, "datacite_meta", lambda doi: datacite)


# ── normalización y apellido declarado ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("author,esperado", [
    ("Hyvärinen, A.", "hyvarinen"), ("Pendse et al.", "pendse"), ("Rasmussen & Williams", "rasmussen"),
    ("Gautam V. Pendse", "pendse"), ("Yang", "yang"), ("", ""), (None, ""),
    ("Comon and Jutten", "comon"), ("Koldovský, Z.; Tichavský, P.", "koldovsky"),
])
def test_declared_family_saca_el_primer_apellido(author, esperado):
    assert cs.declared_family(author) == esperado


# ── Crossref ─────────────────────────────────────────────────────────────────────────────────────

def test_crossref_meta_lee_primer_autor_anio_y_titulo():
    assert cs.crossref_meta(PENDSE) == {"family": "Pendse", "year": 2011, "years": [2011],
                                        "title": PENDSE["title"][0]}
    assert cs.crossref_meta({}) == {"family": "", "year": None, "years": [], "title": ""}


def test_el_anio_de_la_CITA_es_el_de_IMPRENTA_no_el_de_issued():
    """#414 — Crossref pone en `issued` el MÁS TEMPRANO de print y online, así que en cualquier
    online-first desmentía el año correcto. Medido en `2008Yang` (Human Brain Mapping 29, 2008):
    `issued` y `published-online` dicen 2007-06-27, `published-print` dice 2008-06.

    Se devuelven LOS DOS y vale cualquiera: cuál usa una cita es convención del editor, no algo
    que este repo decida por quien consume (regla #0)."""
    msg = {"issued": {"date-parts": [[2007, 6, 27]]},
           "published-online": {"date-parts": [[2007, 6, 27]]},
           "published-print": {"date-parts": [[2008, 6]]},
           "author": [{"family": "Yang", "sequence": "first"}], "title": ["RAICAR"]}
    meta = cs.crossref_meta(msg)
    assert meta["years"] == [2008, 2007], "print primero"
    decl = {"author": "Yang", "title": "RAICAR"}
    assert cs.compare_crossref({**decl, "year": 2008}, meta) == ("ok", ""), "el año de la cita"
    assert cs.compare_crossref({**decl, "year": 2007}, meta) == ("ok", ""), "y el online también"
    assert cs.compare_crossref({**decl, "year": 2010}, meta)[0] == "anio", "el que no es ninguno, sí"


def test_el_caso_del_issue_da_autor_falso():
    """#353 — `2011Yang` declaraba a Yang sobre el DOI de Pendse: `autor`, y va a bloquear."""
    declared = {"author": "Yang", "year": 2011, "title": "RAICAR-N: a noise-aware extension of RAICAR"}
    v, det = cs.compare_crossref(declared, cs.crossref_meta(PENDSE))
    assert v == "autor" and "Pendse" in det and "Yang" in det


def test_compare_crossref_distingue_anio_titulo_y_ok():
    found = cs.crossref_meta(PENDSE)
    ok = {"author": "Pendse, G.", "year": 2011, "title": PENDSE["title"][0].upper()}
    assert cs.compare_crossref(ok, found) == ("ok", "")               # el título compara normalizado
    assert cs.compare_crossref({**ok, "year": 2012}, found)[0] == "anio"
    assert cs.compare_crossref({**ok, "title": "Otro título"}, found)[0] == "titulo"
    assert cs.compare_crossref({"author": "", "year": None, "title": ""}, found) == ("ok", "")
    assert cs.compare_crossref(ok, {"family": "", "year": None, "title": ""})[0] == "no-evaluable"


# ── primera página del PDF ───────────────────────────────────────────────────────────────────────

def test_compare_pdf_exige_apellido_y_anio_en_la_pagina():
    page = ("Independent Component Analysis\nAapo Hyv¨arinen and Erkki Oja\nNeural Networks 13 (2000)\n"
            + "abstract " * 60)          # una primera página real supera el mínimo de `is_legible`
    assert cs.compare_pdf({"author": "Hyvärinen, A.", "year": 2000, "title": ""}, page) == ("ok", "")
    assert cs.compare_pdf({"author": "Yang", "year": 2000, "title": ""}, page)[0] == "autor"
    v, det = cs.compare_pdf({"author": "Hyvarinen", "year": 2004, "title": ""}, page)
    assert v == "no-evaluable" and "no consta" in det, \
        "#414 — una portada que no imprime el año declarado no lo DESMIENTE: 13 de 13 falsos"
    assert cs.compare_pdf({"author": "", "year": None, "title": ""}, page)[0] == "no-evaluable"
    assert cs.compare_pdf({"author": "Yang", "year": 2000, "title": ""}, "   ")[0] == "no-evaluable"


def test_pdf_first_page_declara_cuando_no_puede(monkeypatch, tmp_path):
    monkeypatch.setattr(cs.subprocess, "run", lambda *a, **k: pytest.fail("sin herramienta o sin archivo no se lanza nada"))
    f = tmp_path / "a.pdf"; f.write_bytes(b"%PDF")
    monkeypatch.setattr(cs.shutil, "which", lambda x: None)
    assert cs.pdf_first_page(f) is None
    monkeypatch.setattr(cs.shutil, "which", lambda x: "/usr/bin/pdftotext")
    assert cs.pdf_first_page(tmp_path / "no-existe.pdf") is None
    monkeypatch.setattr(cs.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(returncode=0, stdout="Pendse 2011"))
    assert cs.pdf_first_page(f) == "Pendse 2011"
    monkeypatch.setattr(cs.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=1, stdout=""))
    assert cs.pdf_first_page(f) is None


# ── check_item: los dos carriles y el fallback ───────────────────────────────────────────────────

def test_check_item_con_doi_va_por_crossref(toy_vault, monkeypatch):
    _crossref(monkeypatch, PENDSE)
    rec = cs.check_item({"key": "2011Yang", "doi": "10.1371/journal.pone.0027594", "author": "Yang",
                         "year": 2011, "title": "RAICAR-N"}, "ica")
    assert rec["via"] == "crossref" and rec["veredicto"] == "autor"
    assert rec["declarado"] == {"author": "Yang", "year": 2011, "title": "RAICAR-N"}
    assert rec["encontrado"]["family"] == "Pendse" and rec["fecha"]


def test_check_item_sin_registro_en_crossref_cae_al_pdf(toy_vault, monkeypatch):
    """Medido: 5 de 32 DOIs de una bóveda son `10.48550/arXiv.*`, que Crossref no registra. Sin el
    fallback quedaban `no-evaluable` teniendo el PDF en disco."""
    _crossref(monkeypatch, None, "sin-registro")
    pdf = cfg.PDFS / "ica" / "2015Voss.pdf"
    pdf.parent.mkdir(parents=True, exist_ok=True); pdf.write_bytes(b"%PDF")
    monkeypatch.setattr(cs, "pdf_first_page", lambda p: "Voss, Belkin, Saul 2015 " + "abstract " * 60)
    rec = cs.check_item({"key": "2015Voss", "doi": "10.48550/arxiv.1502.04148", "author": "Voss",
                         "year": 2015}, "ica")
    assert rec["via"] == "pdf" and rec["veredicto"] == "ok"


def test_check_item_sin_doi_ni_pdf_es_no_evaluable_con_motivo(toy_vault, monkeypatch):
    monkeypatch.setattr(cs.cr, "crossref_message",
                        lambda *a, **k: pytest.fail("sin doi no se consulta Crossref"))
    rec = cs.check_item({"key": "2001X", "author": "X", "year": 2001}, "ica")
    assert rec["veredicto"] == "no-evaluable" and "sin PDF" in rec["detalle"]


def test_resolve_pdf_path_prefiere_la_copia_de_la_boveda(toy_vault):
    copia = cfg.PDFS / "ica" / "2012W.pdf"
    copia.parent.mkdir(parents=True, exist_ok=True); copia.write_bytes(b"%PDF")
    assert cs.resolve_pdf_path({"key": "2012W", "pdf": "/otro/lado.pdf"}, "ica") == copia
    assert cs.resolve_pdf_path({"key": "2013W", "pdf": "/otro/lado.pdf"}, "ica") == Path("/otro/lado.pdf")
    assert cs.resolve_pdf_path({"key": "2013W", "pdf": "vault/raw/x.pdf"}, "ica") == cfg.ROOT / "vault/raw/x.pdf"
    assert cs.resolve_pdf_path({"key": "2014W"}, "ica") is None


# ── run: registra y no toca la config ────────────────────────────────────────────────────────────

def _tema(**items):
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "source": "local-pdfs",
                                         "sources": [{"key": "2011Yang", "doi": "10.1371/x",
                                                      "author": "Yang", "year": 2011, "pdf": "x.pdf",
                                                      "via": "usuario", "motivo": "m"}]}})


def test_run_persiste_en_el_registro_y_no_reescribe_sources(toy_vault, monkeypatch, capsys):
    """#353 — reporta y registra; `sources:` es curación versionada y no se toca (misma doctrina
    que `--accept-source`). `--dry-run` mide sin escribir."""
    _tema(); _crossref(monkeypatch, PENDSE)
    antes = cfg.THEMES_YAML.read_bytes()
    recs = cs.run("ica", dry_run=True)
    assert recs["2011Yang"]["veredicto"] == "autor"
    assert not cfg.registro_path("ica").exists(), "dry-run no escribe"
    recs = cs.run("ica")
    reg = cfg.load_registro("ica")["fuentes_chequeadas"]
    assert reg["2011Yang"]["veredicto"] == "autor" and reg["2011Yang"]["declarado"]["author"] == "Yang"
    assert cfg.THEMES_YAML.read_bytes() == antes
    out = capsys.readouterr().out
    assert "autor 1" in out and "⛔ 2011Yang" in out


def test_main_dry_run(toy_vault, monkeypatch):
    _tema(); _crossref(monkeypatch, PENDSE)
    assert cs.main(["ica", "--dry-run"]) == 0
    assert not cfg.registro_path("ica").exists()


def test_run_sin_fuentes_validas_no_escribe_el_registro(toy_vault, monkeypatch):
    """Sin items con `key` no hay nada que cruzar: ni red ni registro (un `fuentes_chequeadas: {}`
    se leería como «se cruzaron todas»)."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods",
                                         "source": "web", "sources": ["suelto", {"url": "https://x"}]}})
    monkeypatch.setattr(cs.cr, "crossref_message", lambda *a, **k: pytest.fail("nada que consultar"))
    assert cs.run("ica") == {}
    assert not cfg.registro_path("ica").exists()


# ── seguimiento de #353 (validación en la instancia): tres falsos del carril PDF y del apellido ──

def test_primera_pagina_ilegible_es_no_evaluable_no_autor():
    """Validación en la instancia: los cuatro PDFs de Hyvärinen salen como glifos (fuentes sin
    ToUnicode) y el carril decía «falta el apellido». `is_legible` ya los marca como mojibake."""
    mojibake = "\u00c3\u00bf\u00c2\u00a7\u00e2" * 200
    v, det = cs.compare_pdf({"author": "Hyv\u00e4rinen", "year": 2001, "title": ""}, mojibake)
    assert v == "no-evaluable" and "ilegible" in det, (v, det)


def test_digito_de_afiliacion_pegado_al_apellido_no_es_autor_falso():
    """Validación en la instancia: `G\u00f3mez-Herrero1` (el superíndice de afiliación pegado por
    pdftotext) daba «falta el apellido»."""
    page = ("Independent Component Analysis of EEG\nG. G\u00f3mez-Herrero1, Z. Koldovsk\u00fd2, "
            "P. Tichavsk\u00fd2\n2007 IEEE " + "x " * 200)
    assert cs.compare_pdf({"author": "G\u00f3mez-Herrero", "year": 2007, "title": ""}, page) == ("ok", "")


@pytest.mark.parametrize("declarado,crossref,esperado", [
    ("Le Bihan", "Le Bihan", True), ("VanDerBaan", "van der Baan", True), ("Bihan", "Le Bihan", True),
    ("G\u00f3mez-Herrero", "G\u00f3mez-Herrero", True), ("Gomez", "G\u00f3mez-Herrero", False),
    ("Yang", "Pendse", False),
])
def test_family_match_tolera_apellidos_compuestos(declarado, crossref, esperado):
    """Validación en la instancia: `declared_family` se quedaba con el último token, así que un
    apellido compuesto (Le Bihan, van der Baan) bloqueaba contra Crossref siendo correcto."""
    assert cs.family_match(declarado, crossref) is esperado
    if esperado:
        assert cs.compare_crossref({"author": declarado, "year": None, "title": ""},
                                   {"family": crossref, "year": None, "title": ""})[0] != "autor"


# ── #392 (3 y 4) · el `.bib` del usuario y el snapshot web como carriles ─────────────────────────

BIB = """@article{vrabie2006,
  author = {Vrabie, Valeriu and Le Bihan, Nicolas and Mars, J\\'er\\^ome},
  title = {{Multicomponent} wave separation using {HOSVD}/unimodal-{ICA} subspace method},
  journal = {Geophysics}, year = {2006}, doi = {10.1190/1.2335387},
  file = {VLM06 (subspace method).pdf}
}

@inproceedings{vollgraf2001,
  author = "Roland Vollgraf and Klaus Obermayer",
  title = "Multi-dimensional {ICA} to separate correlated sources",
  year = 2001,
}
"""


def test_bib_entries_parsea_llaves_comillas_y_and():
    es = cs.bib_entries.__wrapped__ if hasattr(cs.bib_entries, "__wrapped__") else None
    import tempfile, pathlib
    with tempfile.TemporaryDirectory() as d:
        p = pathlib.Path(d) / "biblio.bib"; p.write_text(BIB, encoding="utf-8")
        es = cs.bib_entries(p)
    assert [e["clave"] for e in es] == ["vrabie2006", "vollgraf2001"]
    assert es[0]["doi"] == "10.1190/1.2335387" and es[0]["file"] == "VLM06 (subspace method).pdf"
    assert es[0]["title"].startswith("Multicomponent wave separation")
    assert cs.bib_meta(es[0]) == {"family": "Vrabie", "year": 2006,
                                  "title": es[0]["title"]}
    assert cs.bib_meta(es[1])["family"] == "Vollgraf" and cs.bib_meta(es[1])["year"] == 2001
    assert cs.bib_entries(pathlib.Path("/no/existe.bib")) == []
    # #690 — the surname comes from `cfg.author_surname`: the local split took the trailing initial
    assert cs.bib_meta({"author": "Hyvarinen A. and Oja E."})["family"] == "Hyvarinen"
    assert "Jerome" in es[0]["author"] and "\\" not in es[0]["author"], "acentos TeX plegados"
    assert cfg.fold_tex('Hyv{\\"a}rinen and Oja') == "Hyvarinen and Oja"


def test_bib_match_por_doi_archivo_o_titulo_nunca_por_autor(tmp_path):
    p = tmp_path / "b.bib"; p.write_text(BIB, encoding="utf-8")
    es = cs.bib_entries(p)
    assert cs.bib_match({"doi": "https://doi.org/10.1190/1.2335387"}, es)["clave"] == "vrabie2006"
    assert cs.bib_match({"pdf": "/lib/VLM06 (subspace method).pdf"}, es)["clave"] == "vrabie2006"
    assert cs.bib_match({"title": "multi-dimensional ica to separate correlated sources"}, es)["clave"] == "vollgraf2001"
    assert cs.bib_match({"author": "Vrabie"}, es) is None


def test_el_caso_de_392_lo_caza_el_bib_al_lado_del_pdf(toy_vault, tmp_path, monkeypatch):
    """#392 — `2006VanDerBaan` declaraba a van der Baan; el `.bib` del usuario, en la misma carpeta
    que el PDF, decía Vrabie. Crossref no hacía falta: el carril es offline y bloquea como Crossref."""
    (tmp_path / "biblio.bib").write_text(BIB, encoding="utf-8")
    (tmp_path / "VLM06 (subspace method).pdf").write_bytes(b"%PDF")
    _crossref(monkeypatch, None, "sin-registro")   # ni Crossref ni DataCite: el `.bib` es el carril
    rec = cs.check_item({"key": "2006VanDerBaan", "author": "VanDerBaan", "year": 2006,
                         "doi": "10.1190/1.2335387", "pdf": str(tmp_path / "VLM06 (subspace method).pdf")}, "ica")
    assert rec["via"] == "bib" and rec["veredicto"] == "autor" and "Vrabie" in rec["detalle"]
    assert rec["encontrado"]["bib"] == "biblio.bib"


def test_sin_bib_al_lado_el_carril_no_existe(tmp_path):
    assert cs.bib_files_near({"pdf": str(tmp_path / "x.pdf")}) == []
    assert cs.bib_files_near({}) == []


def test_una_url_se_cruza_contra_el_snapshot_web(toy_vault, monkeypatch):
    """#392 (4) — una fuente web no tenía contra qué cruzar. El snapshot que `fetch_web` guarda
    arranca con el título de la página: apellido y año tienen que estar ahí. Nunca bloquea."""
    monkeypatch.setattr(cs.cr, "crossref_message", lambda *a, **k: pytest.fail("sin doi"))
    d = cfg.FULLTEXT / "ica"; d.mkdir(parents=True, exist_ok=True)
    (d / "2015Shlens.txt").write_text(
        f"{cfg.FULLTEXT_WEB_MARK} (off-ADS), determinista para citar/verificar\n"
        "source_url : https://x\nretrieved  : 2026-09-04 (UTC)\ncitekey    : 2015Shlens\n"
        "# ---- contenido extraído (defuddle) ----\n\n# A Tutorial on Independent Component Analysis\n\n"
        "Jonathon Shlens, 2014\n" + "texto " * 120, encoding="utf-8")
    rec = cs.check_item({"key": "2015Shlens", "url": "https://x", "author": "Shlens", "year": 2014}, "ica")
    assert rec["via"] == "web" and rec["veredicto"] == "ok", rec
    rec = cs.check_item({"key": "2015Shlens", "url": "https://x", "author": "Pendse", "year": 2014}, "ica")
    assert rec["via"] == "web" and rec["veredicto"] == "autor" and "snapshot" in rec["detalle"]
    assert cs.web_snapshot({"key": "2099Nada"}, "ica") is None


def test_las_guardas_de_los_carriles_nuevos_no_miran_donde_no_deben(toy_vault, tmp_path, monkeypatch):
    """Sin `pdf:` declarado no se globea la raíz del repo; una clave vacía no lee `<slug>/.txt`;
    un `.txt` que no es snapshot web (es un PDF extraído) no entra al carril web."""
    raiz = tmp_path / "raiz"; raiz.mkdir()                          # sin `pdf:`, `Path("")` resolvería
    monkeypatch.setattr(cs.cfg, "ROOT", raiz)
    (tmp_path / "trampa.bib").write_text("@article{x, author={Y}}", encoding="utf-8")   # el PADRE de la raíz
    assert cs.bib_files_near({}) == [] and cs.bib_files_near({"pdf": ""}) == []
    d = cfg.FULLTEXT / "ica"; d.mkdir(parents=True, exist_ok=True)
    (d / ".txt").write_text(f"{cfg.FULLTEXT_WEB_MARK}\n# ---- contenido extraído (defuddle) ----\nx",
                            encoding="utf-8")
    assert cs.web_snapshot({"key": ""}, "ica") is None
    (d / "2001HKO.txt").write_text("# Almagesto — fulltext por pdftotext\nprosa\n", encoding="utf-8")
    assert cs.web_snapshot({"key": "2001HKO"}, "ica") is None


# ── #400 · el carril que faltaba: el DOI que Crossref no registra ────────────────────────────────

def test_el_doi_de_DATACITE_tiene_carril_y_no_cae_al_PDF(toy_vault, monkeypatch):
    """#400 — `10.48550/arXiv.*` es el prefijo de arXiv en DataCite y Crossref **no lo registra**,
    así que caía al carril débil del PDF. Medido: la única red que cazó una nota con el título y el
    autor de OTRO paper —declarados de memoria, el fallo de #392— fue el BibTeX oficial de #397,
    no este chequeo, que es el que existe para eso. 5 de 32 DOIs de esa bóveda son de esa forma.

    Bloquea igual que Crossref: es una fuente estructurada, no la portada de un PDF."""
    _crossref(monkeypatch, None, "sin-registro",
              datacite={"family": "Morello", "year": 2014,
                        "title": "A new look at Spitzer observations of HD189733b"})
    rec = cs.check_item({"key": "2014Waldmann", "author": "Waldmann", "year": 2014,
                         "doi": "10.48550/arXiv.1403.2874"}, "ica")
    assert rec["via"] == "datacite" and rec["veredicto"] == "autor"
    assert "Morello" in rec["detalle"] and "DataCite" in rec["detalle"], rec["detalle"]


def test_sin_crossref_ni_datacite_lo_DICE_antes_de_caer_al_pdf(toy_vault, monkeypatch):
    """D-43 — «no se pudo cruzar» se declara con los dos carriles nombrados; sin eso, el DOI de
    DataCite caía en silencio y el veredicto débil del PDF se leía como el único posible."""
    _crossref(monkeypatch, None, "sin-registro", datacite=None)
    rec = cs.check_item({"key": "2014X", "author": "X", "year": 2014, "doi": "10.48550/arXiv.1"}, "ica")
    assert "DataCite tampoco" in rec["detalle"], rec["detalle"]


def test_datacite_meta_saca_el_apellido_del_primer_autor(monkeypatch):
    """BibTeX escribe `Apellido, Nombre and Otro, Otra`: el primer autor es lo de antes del primer
    ` and `, y su apellido lo de antes de la coma. Sin eso el carril compararía contra la lista
    entera y no distinguiría nada."""
    import fetch_bibtex as fb
    monkeypatch.setattr(fb, "doi_bibtex", lambda doi: (
        '@misc{k,\n  author = {Morello, Giuseppe and Waldmann, Ingo P.},\n'
        '  title = {A new look},\n  year = {2014},\n}\n', "datacite", ""))
    assert cs.datacite_meta("10.48550/x") == {"family": "Morello", "year": 2014, "title": "A new look"}
    monkeypatch.setattr(fb, "doi_bibtex", lambda doi: ("", "", ""))
    assert cs.datacite_meta("10.48550/x") is None


@pytest.mark.parametrize("autores, apellido", [
    ("Aapo Hyvarinen AND Erkki Oja", "Hyvarinen"), ("John Smith Jr. and Erkki Oja", "Smith")])
def test_696_datacite_meta_saca_el_apellido_con_author_surname(monkeypatch, autores, apellido):
    """  @inv INV-159
    #696 — `datacite_meta` cortaba en ` and ` (minúscula) y tomaba el último token: `AND` dejaba
    al segundo autor (`Oja`) y el sufijo `Jr.` pasaba por apellido. Sale de `cfg.author_surname`."""
    import fetch_bibtex as fb
    monkeypatch.setattr(fb, "doi_bibtex", lambda doi: (
        f"@misc{{k,\n  author = {{{autores}}},\n  title = {{T}},\n  year = {{2014}},\n}}\n",
        "datacite", ""))
    assert cs.datacite_meta("10.48550/x")["family"] == apellido


# ── #463 · la cuarta salida: el equivocado es el CATÁLOGO ───────────────────────────────────────

NAIK = {"key": "2012Naik", "pdf": "x.pdf", "via": "usuario", "motivo": "m",
        "author": "Naik", "year": 2012, "title": "Introduction: ICA"}
NAIK_REC = {"fecha": "2026-09-13", "via": "crossref", "veredicto": "autor",
            "detalle": "declarado «Naik», Crossref dice «R.»",
            "declarado": {"author": "Naik", "year": 2012, "title": "Introduction: ICA"},
            "encontrado": {"family": "R.", "year": 2012}}


def _registro_naik(rec=None):
    write_yaml(cfg.REGISTRO / "ica.yaml",
               {"slug": "ica", "fuentes_chequeadas": {"2012Naik": dict(rec or NAIK_REC)}})
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods",
                                         "source": "local-pdfs", "sources": [NAIK]}})


def test_firmar_arma_el_bloque_con_los_valores_del_REGISTRO(toy_vault, capsys):
    """#463/#392 — los dos valores salen del cruce REGISTRADO, nunca de lo que el operador
    recuerde: una firma tipeada a mano cubriría un estado que nadie midió, y entonces no cubre nada
    el día que el catálogo se mueve."""
    _registro_naik()
    assert cs.firmar("ica", "2012Naik", "author", "InTech partió el nombre: `family: R.`") == 0
    out = capsys.readouterr().out
    assert "campo: author" in out and "declarado: Naik" in out and "catalogo: R." in out
    assert "InTech" in out and "fecha:" in out
    assert "no se escribe" in out, "propone y no aplica: `sources:` es config curada"


def test_firmar_rehusa_lo_que_no_puede_firmar(toy_vault, capsys):
    """Los tres rehúses piden acciones distintas, así que se prueban los tres (D-43). Firmar un
    veredicto que nadie midió, o un campo que el cruce no juzga, sería una firma que cubre nada."""
    _registro_naik()
    assert cs.firmar("ica", "2012Naik", "author", "   ") == 2
    assert "motivo" in capsys.readouterr().out
    assert cs.firmar("ica", "2012Naik", "year", "el año está mal en Crossref") == 2
    assert "no hay nada que firmar" in capsys.readouterr().out
    assert cs.firmar("ica", "noexiste", "author", "m") == 2
    assert "no tiene cruce registrado" in capsys.readouterr().out


def test_694_firmar_con_motivo_de_plantilla_o_booleano_rehusa(toy_vault, capsys):
    """#694 — `--motivo` goes through `cfg.declared_motive` (#545): the template and a bare
    affirmative are no motive, and the signature would not be auditable.  @inv INV-167"""
    _registro_naik()
    for falso in ("<motivo>", "true", "sí"):
        assert cs.firmar("ica", "2012Naik", "author", falso) == 2, falso
        assert "motivo" in capsys.readouterr().out


def test_firmar_no_escribe_el_themes_yaml(toy_vault):
    """La doctrina de todo el carril off-ADS: se REPORTA sobre `sources:` y no se lo reescribe
    (igual que `triage --accept-source`)."""
    _registro_naik()
    antes = cfg.THEMES_YAML.read_text(encoding="utf-8")
    cs.firmar("ica", "2012Naik", "author", "el catálogo perdió el apellido")
    assert cfg.THEMES_YAML.read_text(encoding="utf-8") == antes


def test_firmar_dice_CUAL_de_los_tres_estados_encontro(toy_vault, capsys):
    """#463/D-43 — «ya está firmada», «la firma quedó vieja» y «la firma está rota» piden acciones
    opuestas: no tocar nada, reemplazar la entrada, arreglarla. Un snippet impreso a secas las
    confunde y produce una segunda firma abajo de la primera."""
    firma = {"campo": "author", "declarado": "Naik", "catalogo": "R.",
             "motivo": "InTech perdió el apellido", "fecha": "2026-09-14"}
    _registro_naik()
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "source": "local-pdfs",
                                         "sources": [{**NAIK, "metadata_revisada": [firma]}]}})
    assert cs.firmar("ica", "2012Naik", "author", "otro motivo") == 0
    out = capsys.readouterr().out
    assert "YA está firmada" in out and "no hay nada que hacer" in out
    assert "metadata_revisada:" not in out, "no propone una segunda firma sobre una vigente"

    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "source": "local-pdfs",
                                         "sources": [{**NAIK, "metadata_revisada":
                                                      [{**firma, "catalogo": "Vrabie"}]}]}})
    assert cs.firmar("ica", "2012Naik", "author", "el catálogo perdió el apellido") == 0
    out = capsys.readouterr().out
    assert "NO cubre el hallazgo de hoy" in out and "no agregues una segunda" in out
    assert "metadata_revisada:" in out, "y sí propone el reemplazo"


def test_697_el_bib_del_usuario_se_parsea_con_bibtex_fields(tmp_path):
    # @inv INV-154
    """#697 (#418) — `bib_entries` tenía su propio regex de campo (un solo nivel de llaves): con
    `title = {{A, {B}} C}` el título salía vacío y el match por título se apagaba. Y la función
    compartida leía el `"` de un umlaut TeX (`{\\"a}`) como comilla de apertura: el campo se tragaba
    al resto de la entrada."""
    p = tmp_path / "b.bib"
    p.write_text('@article{k,\n  title = {{A, {B}} C},\n  author = {Hyv{\\"a}rinen, A. and Oja, E.},\n'
                 '  year = {2001},\n}\n', encoding="utf-8")
    e = cs.bib_entries(p)[0]
    assert e["title"] == "A, B C"
    assert e["author"] == "Hyvarinen, A. and Oja, E." and e["year"] == "2001"
    assert cfg.bibtex_fields('@a{k, author = {{Hyv{\\"a}rinen}, A.}, year = 2001,\n}') == {
        "author": '{Hyv{\\"a}rinen}, A.', "year": "2001"}
