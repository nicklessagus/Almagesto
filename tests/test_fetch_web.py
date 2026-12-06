"""fetch_web: post-clean determinista, header del snapshot, reuso de fecha, citekeys."""
import io
import re
import sys
from types import SimpleNamespace

import pytest

import fetch_web as fw
from conftest import read_fm

MD = ("# Título\n\nProsa citable con referencias.\n\n"
      "<video controls><source src='x.mp4'></video>\n\n\n\n"
      "<iframe src='ad'>basura</iframe>\n\n"
      "<figure>una figura con texto que SÍ se conserva</figure>\n\n"
      "<source src='suelto.mp4'/>\n\nMás prosa.\n")


# ── clean_markdown ───────────────────────────────────────────────────────────

def test_clean_saca_media_conserva_prosa():
    # @inv INV-30
    out, removed = fw.clean_markdown(MD)
    assert "<video" not in out and "<iframe" not in out and "<source" not in out
    assert "SÍ se conserva" in out                   # figure no se toca
    assert "Prosa citable" in out and "Más prosa." in out
    assert removed == 3                              # video (con su source), iframe, source suelto
    assert "\n\n\n" not in out                       # saltos colapsados
    assert out.endswith("\n") and not out.endswith("\n\n")


def test_clean_es_idempotente():
    """AUD-46: antes era `assert clean(MD) == clean(MD)` — una tautología que se cumple para toda
    implementación determinista (verificado: con el cuerpo reemplazado por `return md, 0` el test
    seguía pasando). La propiedad que SÍ importa y sí puede fallar es la idempotencia: el snapshot
    se re-limpia al re-bajar, así que una segunda pasada no puede seguir cambiando el texto."""
    una, _ = fw.clean_markdown(MD)
    dos, removidos = fw.clean_markdown(una)
    assert dos == una and removidos == 0


# ── snapshot_retrieved (parser en lib_config, #34) / CITEKEY_RE ──────────────

def test_snapshot_retrieved(tmp_path):
    p = tmp_path / "s.txt"
    p.write_text("# header\nsource_url : http://x\nretrieved  : 2026-01-02 (UTC)\n", encoding="utf-8")
    assert fw.cfg.snapshot_retrieved(p) == "2026-01-02"
    p2 = tmp_path / "no.txt"
    p2.write_text("sin fecha", encoding="utf-8")
    assert fw.cfg.snapshot_retrieved(p2) is None
    assert fw.cfg.snapshot_retrieved(tmp_path / "inexistente.txt") is None


@pytest.mark.parametrize("key,ok", [
    ("2006RasmussenWilliams", True),
    ("1999a", True),
    ("RasmussenWilliams2006", False),
    ("20001", False),                # falta la letra tras el año
    ("200Ras", False),
])
def test_citekey_re(key, ok):
    # @inv INV-27
    assert bool(fw.CITEKEY_RE.match(key)) is ok


# ── main() con defuddle mockeado ─────────────────────────────────────────────

@pytest.fixture
def fake_defuddle(monkeypatch):
    state = SimpleNamespace(md=MD, fetched=[])

    def fetch(url):
        state.fetched.append(url)
        return state.md
    monkeypatch.setattr(fw, "shutil", SimpleNamespace(which=lambda c: "/usr/bin/npx"))
    monkeypatch.setattr(fw, "fetch", fetch)
    monkeypatch.setattr(fw, "defuddle_version", lambda: "1.0-fake")
    return state


def run_main(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["fetch_web.py", *argv])
    return fw.main()


ARGS = ["gp", "2006RasmussenWilliams", "https://example.org/gp",
        "--concept", "gaussian-processes", "--title", "GP review", "--author", "Rasmussen",
        "--year", "2000", "--n-authors", "2", "--doi", "10.1/gp"]


def test_main_snapshot_y_nota(toy_vault, fake_defuddle, monkeypatch):
    assert run_main(monkeypatch, ARGS) == 0
    txt = (toy_vault.FULLTEXT / "gp" / "2006RasmussenWilliams.txt").read_text(encoding="utf-8")
    assert "source_url : https://example.org/gp" in txt
    assert "retrieved  :" in txt and "citekey    : 2006RasmussenWilliams" in txt
    assert "Prosa citable" in txt and "<video" not in txt
    note = toy_vault.PAPERS / "2006RasmussenWilliams.md"
    fm = read_fm(note)
    assert fm["bibcode"] == "2006RasmussenWilliams"
    assert fm["source_url"] == "https://example.org/gp"
    assert fm["thesis_links"] == ["gaussian-processes"]
    assert fm["doi"] == "10.1/gp" and fm["n_authors"] == 2 and fm["year"] == 2000
    assert fm["tags"] == ["paper", "web"]
    # la fecha de la nota coincide con la del snapshot
    assert f"retrieved  : {fm['accessed']}" in txt


def test_main_citekey_invalida(toy_vault, fake_defuddle, monkeypatch):
    with pytest.raises(SystemExit, match="citekey inválida"):
        run_main(monkeypatch, ["gp", "SinAnio", "https://example.org"])


def test_main_snapshot_vacio(toy_vault, fake_defuddle, monkeypatch):
    fake_defuddle.md = "   "
    assert run_main(monkeypatch, ARGS) == 1
    assert not (toy_vault.FULLTEXT / "gp" / "2006RasmussenWilliams.txt").exists()
    assert not (toy_vault.PAPERS / "2006RasmussenWilliams.md").exists()


def test_main_idempotente_reusa_fecha_del_snapshot(toy_vault, fake_defuddle, monkeypatch):
    # @inv INV-30
    d = toy_vault.FULLTEXT / "gp"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2006RasmussenWilliams.txt").write_text(
        "# header\nsource_url : https://example.org/gp\nretrieved  : 2020-05-05 (UTC)\n"
        "contenido viejo\n", encoding="utf-8")
    assert run_main(monkeypatch, ARGS) == 0
    assert fake_defuddle.fetched == []               # no re-baja
    fm = read_fm(toy_vault.PAPERS / "2006RasmussenWilliams.md")
    assert fm["accessed"] == "2020-05-05"            # la nota usa la fecha original


def test_main_no_note(toy_vault, fake_defuddle, monkeypatch):
    assert run_main(monkeypatch, [*ARGS[:3], "--no-note"]) == 0
    assert not (toy_vault.PAPERS / "2006RasmussenWilliams.md").exists()


# ── consola no-UTF8: fetch_web muere con UnicodeEncodeError bajo ascii (medido) ──

def test_unicode_no_muere_en_consola_ascii(toy_vault, monkeypatch):
    monkeypatch.setattr(fw, "shutil", SimpleNamespace(which=lambda c: "/usr/bin/npx"))
    monkeypatch.setattr(fw, "fetch", lambda url: "")     # evita invocar defuddle de verdad
    buf = io.BytesIO()
    wrapper = io.TextIOWrapper(buf, encoding="ascii", errors="strict")
    monkeypatch.setattr(sys, "stdout", wrapper)
    monkeypatch.setattr(sys, "argv", ["fetch_web.py", "gp", "2006RasmussenWilliams",
                                      "https://example.org/gp", "--no-note"])
    rc = fw.main()
    wrapper.flush()
    assert rc == 1


def test_force_rebaja_la_fuente_pero_no_pisa_la_extraccion(toy_vault, fake_defuddle, monkeypatch):
    """`--force` re-baja el SNAPSHOT y **no toca la nota de wiki**.  @inv INV-61

    AUD-36: `ingest_theme` documenta que `--force` fuerza sólo la re-bajada de fuentes y que «la
    extracción LLM se protege siempre», pero propagaba el flag hasta `write_web_paper_note`, que
    pisa la nota con un stub. Medido en la auditoría del 2026-08-24 sobre una nota real:
    `methods: [gaussian-process, marginal-likelihood] → []`, `role: [fundacional] → []`, prosa
    perdida. Es el artefacto más caro y menos regenerable de la bóveda, y el docstring es
    justamente lo que hace que alguien corra `--force` con confianza.
    """
    assert run_main(monkeypatch, ARGS) == 0
    note = toy_vault.PAPERS / "2006RasmussenWilliams.md"
    # el agente completa la extracción LLM sobre el stub
    texto = note.read_text(encoding="utf-8")
    texto = texto.replace("methods: []", "methods:\n  - gaussian-process")
    texto = texto.replace("role: []", "role:\n  - fundacional")
    note.write_text(texto + "\n## Extracción\n\nProsa cara escrita por el agente.\n", encoding="utf-8")

    fake_defuddle.md = "# Otra cosa\n\nProsa citable nueva.\n"
    assert run_main(monkeypatch, ARGS + ["--force"]) == 0

    txt = (toy_vault.FULLTEXT / "gp" / "2006RasmussenWilliams.txt").read_text(encoding="utf-8")
    assert "Prosa citable nueva" in txt, "--force SÍ tiene que re-bajar la fuente"
    fm = read_fm(note)
    assert fm["methods"] == ["gaussian-process"], "la extracción LLM no se pisa"
    assert fm["role"] == ["fundacional"]
    assert "Prosa cara escrita por el agente." in note.read_text(encoding="utf-8")


def test_colision_de_citekey_no_mezcla_dos_fuentes(toy_vault, fake_defuddle, monkeypatch):
    """AUD-170 — el `.txt` en disco es el snapshot de OTRA url y la nota se escribía con la
    metadata de la nueva: la cita apunta a una página y el archivo que `verify-citations` lee es
    otro.

    La citekey es sintética (`AAAA+Autor`) y la colisión es normal —dos trabajos del mismo autor y
    año—, así que no es hipotética."""
    d = toy_vault.FULLTEXT / "gp"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2006RasmussenWilliams.txt").write_text(
        "# header\nsource_url : https://otra.org/distinta\nretrieved  : 2020-05-05 (UTC)\ncuerpo\n",
        encoding="utf-8")
    with pytest.raises(SystemExit, match="colisión de citekey"):
        run_main(monkeypatch, ARGS)
    assert not (toy_vault.PAPERS / "2006RasmussenWilliams.md").exists()


def test_force_re_estampa_el_accessed_de_la_nota(toy_vault, fake_defuddle, monkeypatch):
    """AUD-170 — con `--force` el snapshot es nuevo y la nota conservaba el `accessed` viejo (sólo
    se reescribe con `--force-note`): publicaba un "Retrieved <fecha>" que no es el del `.txt` de
    al lado, que es el archivo que `verify-citations` lee."""
    assert run_main(monkeypatch, ARGS) == 0
    nota = toy_vault.PAPERS / "2006RasmussenWilliams.md"
    texto = nota.read_text(encoding="utf-8")
    # ⚠ por LÍNEA, no por `f"accessed: {read_fm(...)}"`: el frontmatter puede escribir la fecha
    # entrecomillada o como fecha YAML, así que el f-string no matcheaba y la fixture no cambiaba
    # nada — el test pasaba sin probar nada (visto morir mal una vez; regla de método #3).
    reemplazado = re.sub(r"(?m)^accessed:.*$", "accessed: '2020-05-05'", texto)
    assert reemplazado != texto, "la fixture no cambió nada: el test no probaría nada"
    nota.write_text(reemplazado, encoding="utf-8")
    assert str(read_fm(nota)["accessed"]) == "2020-05-05"
    assert run_main(monkeypatch, [*ARGS, "--force"]) == 0
    fm = read_fm(nota)
    assert fm["accessed"] != "2020-05-05"
    assert str(fm["accessed"]) == fw.cfg.snapshot_retrieved(
        toy_vault.FULLTEXT / "gp" / "2006RasmussenWilliams.txt")


def test_force_deja_rastro_de_la_captura_que_pisa(toy_vault, fake_defuddle, monkeypatch):
    """INV-30 — `--force` re-baja la página y **pisa** el snapshot anterior: la captura previa
    desaparecía sin dejar rastro, y es el único carril donde la fuente ES la captura (no hay PDF
    detrás del que volver a extraer).

    Lo que se guarda es el RASTRO, no el archivo: fecha, URL y `sha256` del `.txt` reemplazado. El
    archivo no se versiona a propósito (decidido con el usuario): un `<clave>.<fecha>.txt` al lado
    entra a TODOS los `grep` del corpus y a la población del lint, así que `verify-citations` podría
    citar de una captura obsoleta.  @inv INV-30"""
    import hashlib
    assert run_main(monkeypatch, ARGS) == 0
    txt = toy_vault.FULLTEXT / "gp" / "2006RasmussenWilliams.txt"
    viejo = txt.read_bytes()

    fake_defuddle.md = "# Otra cosa\n\nLa página cambió.\n"
    assert run_main(monkeypatch, [*ARGS, "--force"]) == 0

    capturas = fw.cfg.load_registro("gp")["capturas_web"]
    assert len(capturas) == 1
    c = capturas[0]
    assert c["clave"] == "2006RasmussenWilliams"
    assert c["url"] == "https://example.org/gp"
    assert c["sha256"] == hashlib.sha256(viejo).hexdigest()
    assert c["bytes"] == len(viejo) and c["reemplazada"]
    # y el archivo NO se versionó al lado: el corpus no se contamina
    assert sorted(p.name for p in (toy_vault.FULLTEXT / "gp").glob("*.txt")) == \
        ["2006RasmussenWilliams.txt"]
    assert "La página cambió." in txt.read_text(encoding="utf-8")


def test_una_url_que_sirve_un_PDF_se_baja_como_PDF(toy_vault, monkeypatch, capsys):
    """#242 — `resolve_pdf` devuelve `best_oa_location.pdf_url` POR CONSTRUCCIÓN, así que el carril
    que el propio framework imprime (`triage --accept-source`) proponía un `url:` apuntando a un PDF
    y `fetch_web` se lo pasaba a defuddle, un extractor de HTML, que lo rechazaba: «Not an HTML page
    (content-type: application/pdf)». El framework proponía una entrada que su propia cadena no
    podía consumir, y lo reportaba como fallo transitorio — «re-corré» algo que no puede andar."""
    monkeypatch.setattr(fw, "content_type", lambda url: "application/pdf")
    monkeypatch.setattr(fw, "download_pdf",
                        lambda url, dest: (dest.parent.mkdir(parents=True, exist_ok=True),
                                           dest.write_bytes(b"%PDF-1.4 x"), True)[-1])
    monkeypatch.setattr(sys, "argv", ["fetch_web.py", "ica", "2015Voss",
                                      "https://arxiv.org/pdf/1502.04148", "--concept", "ica"])
    assert fw.main() == 0
    assert (toy_vault.PDFS / "ica" / "2015Voss.pdf").exists(), "el PDF no fue al carril de PDF"
    assert not (toy_vault.FULLTEXT / "ica" / "2015Voss.txt").exists(), \
        "un PDF no es un snapshot web: el `.txt` lo genera `extract_fulltext`, no defuddle"
    assert (toy_vault.PAPERS / "2015Voss.md").exists()


def test_una_url_HTML_sigue_yendo_al_snapshot(toy_vault, monkeypatch, capsys):
    """#242, el simétrico: la rama nueva se elige por `Content-Type`, no por la extensión de la URL
    — el snapshot web sigue siendo el carril de una página, que por diseño no tiene PDF (#205)."""
    monkeypatch.setattr(fw, "content_type", lambda url: "text/html")
    monkeypatch.setattr(fw, "fetch", lambda url: "# Página\n\ntexto extraído")
    monkeypatch.setattr(sys, "argv", ["fetch_web.py", "ica", "2020Pagina",
                                      "https://ejemplo.org/nota", "--concept", "ica"])
    assert fw.main() == 0
    assert (toy_vault.FULLTEXT / "ica" / "2020Pagina.txt").exists()
    assert not (toy_vault.PDFS / "ica" / "2020Pagina.pdf").exists()


class _RespFalsa:
    """Un `urlopen` de mentira: sirve bytes fijos, sin red."""

    def __init__(self, datos): self.datos = datos

    def read(self): return self.datos

    def __enter__(self): return self

    def __exit__(self, *a): return False


def test_download_pdf_escribe_el_archivo(toy_vault, monkeypatch):
    """#242 — la mitad que baja el PDF cuando la URL sirve `application/pdf`. Se prueba de verdad y
    no monkeypatcheada: una función que la suite nunca ejecuta no está mal probada, está sin mirar
    (es lo que el tier `poblada` reporta)."""
    monkeypatch.setattr(fw.urllib.request, "urlopen", lambda req, timeout=0: _RespFalsa(b"%PDF-1.7 x"))
    dest = toy_vault.PDFS / "ica" / "2015Voss.pdf"
    assert fw.download_pdf("https://arxiv.org/pdf/1502.04148", dest) is True
    assert dest.read_bytes().startswith(b"%PDF")


def test_download_pdf_rechaza_lo_que_NO_es_un_pdf(toy_vault, monkeypatch, capsys):
    """#242 — un servidor puede anunciar `application/pdf` y mandar una página de error. Escribir
    eso bajo `raw/pdfs/` pondría un no-PDF donde toda la cadena de lectura asume uno, y el fallo
    aparecería mucho después, en `pdftotext`, hablando de otra cosa."""
    monkeypatch.setattr(fw.urllib.request, "urlopen",
                        lambda req, timeout=0: _RespFalsa(b"<html>403 Forbidden</html>"))
    dest = toy_vault.PDFS / "ica" / "2015Voss.pdf"
    assert fw.download_pdf("https://ejemplo.org/x.pdf", dest) is False
    assert not dest.exists(), "no se escribe un archivo que no es un PDF"
    assert "no lo es" in capsys.readouterr().out


@pytest.mark.skipif(not __import__("shutil").which("pdftotext"), reason="sin pdftotext")
def test_609_download_pdf_no_instala_la_copia_con_CARATULA_de_repositorio(toy_vault, monkeypatch,
                                                                           capsys):
    """#609 · AUD-569 — `download_pdf` instalaba la copia de HAL con su carátula (cada «p. N» corrida
    en 1) y el lint la veía recién después. Misma compuerta que `fetch_pdf` (INV-168), sobre el PDF real."""
    from test_fetch_pdf import _pdf_con_texto
    monkeypatch.setattr(fw.urllib.request, "urlopen", lambda req, timeout=0: _RespFalsa(
        _pdf_con_texto("HAL Id: hal-00460653", "Article text")))
    dest = toy_vault.PDFS / "ica" / "2015Voss.pdf"
    assert fw.download_pdf("https://hal.science/hal-00460653/document", dest) is False
    assert not dest.exists() and "CARÁTULA" in capsys.readouterr().out


@pytest.mark.skipif(not __import__("shutil").which("pdftotext"), reason="sin pdftotext")
def test_657_el_comando_del_aviso_de_CARATULA_corre_tal_cual(toy_vault, monkeypatch, capsys, tmp_path):
    # @inv INV-168
    """#657 · AUD-670 — el aviso mandaba a «`replace_pdf.py`» pelado: sin `--source`/`--reason`
    argparse rehúsa, y sin copia previa falta `--slug`. El comando impreso, con el PDF ya sin la
    carátula en lugar del marcador, instala la primera copia."""
    import shlex
    import lib_config as cfg
    import replace_pdf as rp
    from conftest import write_yaml
    from test_fetch_pdf import _pdf_con_texto
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods", "concept": "ica"}})
    monkeypatch.setattr(fw.urllib.request, "urlopen", lambda req, timeout=0: _RespFalsa(
        _pdf_con_texto("HAL Id: hal-00460653", "Article text")))
    dest = toy_vault.PDFS / "ica" / "2015Voss.pdf"
    assert fw.download_pdf("https://hal.science/hal-00460653/document", dest) is False
    cmd = re.search(r"`(python scripts/replace_pdf\.py [^`]+)`", capsys.readouterr().out).group(1)
    limpio = tmp_path / "sin-caratula.pdf"
    limpio.write_bytes(_pdf_con_texto("Article text"))
    argv = [str(limpio) if a.startswith("<") else a for a in shlex.split(cmd)[2:]]
    real = rp.subprocess.run                        # pdftotext/pdfinfo corren; la extracción no
    monkeypatch.setattr(rp.subprocess, "run", lambda cmd, **k: SimpleNamespace(returncode=0)
                        if "extract_fulltext.py" in str(cmd) else real(cmd, **k))
    assert rp.main(argv) == 0, cmd
    assert dest.read_bytes() == limpio.read_bytes()
    # y el siguiente que manda (la nota que falta) también corre: en un tema lleva `--theme` (#331)
    assert "`python scripts/make_notes.py ica --theme`" in capsys.readouterr().out


# ── #352 · `content_type`: la decisión PDF-vs-snapshot se toma con esto ──────

class _RespConHeaders(_RespFalsa):
    """Un `urlopen` de mentira que además anuncia headers, como el HEAD real."""

    def __init__(self, ctype):
        super().__init__(b"")
        self.headers = {"Content-Type": ctype}


def test_content_type_normaliza_lo_que_anuncia_el_servidor(monkeypatch):
    """#352 — `content_type` sobrevivía a la mutación: los dos tests de #242 la monkeypatchean, así
    que la suite nunca la ejecutaba y vaciarla entera (→ `return None`) no ponía nada en rojo. Es la
    función que decide el CARRIL de la fuente (`== "application/pdf"`), y el servidor manda el valor
    con parámetros y en cualquier caja: sin normalizar, `Application/PDF; charset=binary` no matchea
    y un PDF se va a defuddle, que es el fallo de #242 otra vez."""
    vistos = []

    def fake_urlopen(req, timeout=0):
        vistos.append(req)
        return _RespConHeaders("Application/PDF; charset=binary ")
    monkeypatch.setattr(fw.urllib.request, "urlopen", fake_urlopen)
    assert fw.content_type("https://arxiv.org/pdf/1502.04148") == "application/pdf"
    # HEAD, no GET: preguntar el formato no puede costar bajarse el archivo entero.
    assert vistos[0].get_method() == "HEAD"


def test_content_type_degrada_a_cadena_vacia_cuando_no_se_sabe(monkeypatch):
    """El servidor inalcanzable NO es evidencia sobre el formato: el llamador conserva la conducta
    histórica (asumir HTML). Y es `""`, no `None`: la función promete un `str`."""
    def revienta(req, timeout=0):
        raise OSError("sin red")
    monkeypatch.setattr(fw.urllib.request, "urlopen", revienta)
    assert fw.content_type("https://ejemplo.org/x") == ""


def test_content_type_sin_header_no_inventa_un_formato(monkeypatch):
    """Un servidor que no manda `Content-Type` cae en el mismo «no se sabe» — `str(None)` daría la
    cadena `'none'`, que no es ningún formato pero tampoco es el vacío que el llamador espera."""
    monkeypatch.setattr(fw.urllib.request, "urlopen",
                        lambda req, timeout=0: _RespConHeaders(None))
    assert fw.content_type("https://ejemplo.org/x") == ""
