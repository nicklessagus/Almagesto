"""lib_config: token ADS, loaders de config, áreas de concepts (declarado vs tolerante)."""
import pathlib
from pathlib import Path
import re
import traceback

import pytest
import yaml

import lib_config as cfg
import lib_blocks as lb
from conftest import ADS_ROTOS, mk_note, write_ads_roto, write_yaml


# ── token ADS ────────────────────────────────────────────────────────────────

def test_token_env_gana(toy_vault, monkeypatch):
    monkeypatch.setenv("ADS_DEV_KEY", "  tok-env  ")
    toy_vault.ADS_KEY_FILE.write_text("tok-file\n")
    assert cfg.get_ads_token() == "tok-env"


def test_token_desde_archivo(toy_vault, monkeypatch):
    monkeypatch.delenv("ADS_DEV_KEY", raising=False)
    toy_vault.ADS_KEY_FILE.write_text("tok-file\n")
    assert cfg.get_ads_token() == "tok-file"


def test_token_faltante(toy_vault, monkeypatch):
    monkeypatch.delenv("ADS_DEV_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ADS_DEV_KEY"):
        cfg.get_ads_token()


# ── stars / topics ───────────────────────────────────────────────────────────

def test_load_stars_y_slug(toy_vault):
    stars = cfg.load_stars()
    assert "Estrella Test" in stars
    name, meta = cfg.star_by_slug("test_star")
    assert name == "Estrella Test"
    assert meta["ads_object"] == "Test Star"


def test_star_by_slug_desconocido(toy_vault):
    with pytest.raises(KeyError, match="stars.yaml"):
        cfg.star_by_slug("nope")


def test_star_by_slug_yaml_vacio(toy_vault):
    """Regresión (#26): stars.yaml vacío (instancia recién creada) parsea a None — el KeyError
    amigable, no un AttributeError sobre None.items()."""
    toy_vault.STARS_YAML.write_text("# sólo comentarios\n", encoding="utf-8")
    assert cfg.load_stars() == {}
    with pytest.raises(KeyError, match="stars.yaml"):
        cfg.star_by_slug("nope")


def test_load_themes_sin_archivo(toy_vault):
    toy_vault.THEMES_YAML.unlink()
    assert cfg.load_themes() == {}


def test_load_themes_vacio(toy_vault):
    toy_vault.THEMES_YAML.write_text("")
    assert cfg.load_themes() == {}


def test_theme_by_slug(toy_vault):
    write_yaml(toy_vault.THEMES_YAML, {"gp": {"title": "Gaussian processes", "area": "methods", "concept": "gp"}})
    slug, meta = cfg.theme_by_slug("gp")
    assert slug == "gp" and meta["concept"] == "gp"
    with pytest.raises(KeyError, match="themes.yaml"):
        cfg.theme_by_slug("nope")


# ── objective / concept_areas ────────────────────────────────────────────────

def test_load_objective_faltante(toy_vault):
    toy_vault.OBJECTIVE_YAML.unlink()
    with pytest.raises(RuntimeError, match="objective.yaml"):
        cfg.load_objective()


def test_concept_areas_declaradas_mas_reservadas(toy_vault):
    areas = cfg.load_concept_areas()
    # declaradas en orden + reservadas sin duplicar (methods/hypotheses ya declaradas)
    assert areas == ["indicators", "methods", "activity", "hypotheses"]


def test_concept_areas_reservadas_se_agregan(toy_vault):
    obj = dict(cfg.load_objective())
    obj["concept_areas"] = ["indicators"]
    write_yaml(toy_vault.OBJECTIVE_YAML, obj)
    assert cfg.load_concept_areas() == ["indicators", "methods", "hypotheses"]


def test_concept_areas_sin_declarar_apaga_el_chequeo(toy_vault):
    """Sin `concept_areas` declarado el typo-check queda APAGADO (`[]`), no inferido de las carpetas
    que hay en disco: inferirlo convertiría cualquier typo ya cometido en "área declarada", que es
    lo contrario de lo que el chequeo hace. El lint reporta la lista ausente.  @inv INV-47"""
    obj = dict(cfg.load_objective())
    obj.pop("concept_areas")
    write_yaml(toy_vault.OBJECTIVE_YAML, obj)
    (toy_vault.CONCEPTS / "zzz").mkdir()
    (toy_vault.CONCEPTS / "activity").mkdir()
    assert cfg.load_concept_areas() == []


def test_version_unica_fuente():
    """ALMAGESTO_VERSION es la ÚNICA fuente de versión: los UA de los fetchers derivan de la
    constante, y ningún script hardcodea 'Almagesto/x.y' (el drift que tenían los UA en 0.1).

    Mide **la mitad "única fuente de verdad"** de INV-62, no la otra (que cada NOTA declare con qué
    versión se generó, y que una cirugía posterior no la reetiquete): eso son los User-Agents de los
    fetchers, que no son notas. La otra mitad la miden
    `tests/test_make_notes.py::test_la_nota_declara_su_version` y
    `::test_restamp_headers_no_reetiqueta_la_nota`.  @inv INV-62"""
    import re

    import check_retractions
    import fetch_arxiv
    import fetch_pdf
    from conftest import SCRIPTS
    v = cfg.ALMAGESTO_VERSION
    assert f"Almagesto/{v}" in fetch_arxiv.HEADERS["User-Agent"]
    assert f"Almagesto/{v}" in fetch_pdf.UA["User-Agent"]
    assert f"Almagesto/{v}" in check_retractions._ua()["User-Agent"]
    for p in sorted(SCRIPTS.glob("*.py")):
        for m in re.finditer(r"Almagesto/\d[\w.]*", p.read_text(encoding="utf-8")):
            raise AssertionError(
                f"{p.name}: versión hardcodeada {m.group()!r} — interpolá cfg.ALMAGESTO_VERSION")


def test_require_field(toy_vault):
    """Guard de config: campo obligatorio faltante → salida amigable, no KeyError crudo."""
    meta = {"slug": "x", "ads_object": "Test Star", "vacio": ""}
    assert cfg.require_field(meta, "ads_object", "Estrella Test", "stars.yaml") == "Test Star"
    with pytest.raises(SystemExit, match=r"'Estrella Test' no tiene `simbad` en vault/config/stars.yaml"):
        cfg.require_field(meta, "simbad", "Estrella Test", "stars.yaml")
    with pytest.raises(SystemExit):
        cfg.require_field(meta, "vacio", "Estrella Test", "stars.yaml")   # vacío = faltante
    with pytest.raises(SystemExit, match="usá ingest_theme"):
        cfg.require_field(meta, "query", "gp", "themes.yaml", hint="usá ingest_theme.")


# AUD-53: acá vivía `test_concept_areas_sin_nada`, mismo camino y mismos datos que
# `test_concept_areas_sin_declarar_apaga_el_chequeo` (los dos `mkdir` que parecían diferenciarlo
# eran inertes: `load_concept_areas` lee sólo `objective.yaml`). Borrado — el que queda tiene el
# docstring con el porqué y la marca `@inv`.


# ── orden por citas/año (política única de #79) ──────────────────────────────

def test_citation_rate_descuenta_la_edad():
    """La cuenta cruda premia al viejo por haber tenido más tiempo; la tasa lo normaliza. La edad
    cuenta el año de publicación (un paper de este año vale 1 año, no una fracción), así que la
    tasa no explota para lo recién salido — el sesgo simétrico que la corrección podría introducir."""
    viejo = {"bibcode": "1995A", "citation_count": 500, "year": 1995}
    nuevo = {"bibcode": "2026B", "citation_count": 12, "year": 2026}
    assert cfg.citation_rate(viejo, now_year=2026) == 500 / 32
    assert cfg.citation_rate(nuevo, now_year=2026) == 12.0        # edad 1, no 1/12 de año
    assert cfg.citation_rate({"citation_count": 0, "year": 2020}, now_year=2026) == 0.0


@pytest.mark.parametrize("year", [None, "", "in press", 2030])
def test_citation_rate_ano_inusable_vale_edad_1(year):
    """Sin año utilizable (o con fecha futura: in-press) no se inventa una tasa ni se manda al
    fondo — se lo trata como del año en curso."""
    assert cfg.citation_rate({"citation_count": 7, "year": year}, now_year=2026) == 7.0


def test_citation_rate_tolera_campos_ausentes_o_nulos():
    """ADS devuelve `citation_count: null` para papers sin citas registradas."""
    assert cfg.citation_rate({}, now_year=2026) == 0.0
    assert cfg.citation_rate({"citation_count": None, "year": None}, now_year=2026) == 0.0


def test_sort_by_citation_rate_ordena_y_desempata_determinista():
    """Orden descendente por tasa; ante empate, la cuenta cruda y después el bibcode — dos corridas
    sobre el mismo ads.json tienen que imprimir lo mismo (los listados se comparan a ojo)."""
    recs = [{"bibcode": "D", "citation_count": 0, "year": 2020},
            {"bibcode": "A", "citation_count": 500, "year": 1995},    # 15.6/año
            {"bibcode": "C", "citation_count": 30, "year": 2024},     # 10/año
            {"bibcode": "B", "citation_count": 12, "year": 2026}]     # 12/año
    assert [r["bibcode"] for r in cfg.sort_by_citation_rate(recs, 2026)] == ["A", "B", "C", "D"]
    empate = [{"bibcode": "Z", "citation_count": 10, "year": 2026},
              {"bibcode": "Y", "citation_count": 10, "year": 2026},
              {"bibcode": "X", "citation_count": 20, "year": 2025}]   # misma tasa, más citas
    assert [r["bibcode"] for r in cfg.sort_by_citation_rate(empate, 2026)] == ["X", "Y", "Z"]


def test_sort_by_citation_rate_no_muta_ni_exige_lista():
    """Devuelve una lista nueva (los callers pasan generadores y siguen usando el original)."""
    recs = [{"bibcode": "B", "citation_count": 1, "year": 2026},
            {"bibcode": "A", "citation_count": 9, "year": 2026}]
    out = cfg.sort_by_citation_rate(r for r in recs)
    assert [r["bibcode"] for r in out] == ["A", "B"]
    assert [r["bibcode"] for r in recs] == ["B", "A"]      # el original intacto


def test_citation_rate_usa_el_ano_en_curso_por_default():
    """Sin `now_year` toma el año de hoy: un paper del año en curso nunca da edad 0 (ZeroDivision)."""
    import datetime as dt
    assert cfg.citation_rate({"citation_count": 5, "year": dt.date.today().year}) == 5.0


def test_toda_ruta_del_vault_esta_aislada_en_el_fixture(toy_vault):
    """Invariante del harness: TODA constante de ruta que cuelgue de VAULT tiene que estar
    monkeypatcheada por el fixture. Si se agrega una nueva (pasó con REGISTRO, #51) y no se declara
    en conftest, los tests que escriben por ahí lo hacen en el repo REAL — falla silenciosa que sólo
    se nota mirando `git status`."""
    real_vault = Path(__file__).resolve().parent.parent / "vault"
    escapadas = [name for name, val in vars(cfg).items()
                 if name.isupper() and isinstance(val, Path)
                 and (val == real_vault or real_vault in val.parents)]
    assert not escapadas, (f"rutas sin aislar en conftest.toy_vault: {escapadas} — agregalas al "
                           "dict `paths` del fixture")


# ── forma del objetivo y del registro (robustez del lector) ──────────────────

def test_concept_areas_escalar_no_se_deshace_en_caracteres(toy_vault):
    """`concept_areas: indicators` (una bóveda de un área, el caso natural) se desempaquetaba
    CARÁCTER POR CARÁCTER y el typo-check se invertía: marcaba como no declarada justo el área
    recién declarada. Un escalar = lista no declarada → chequeo apagado."""
    write_yaml(cfg.OBJECTIVE_YAML, {"name": "x", "concept_areas": "indicators"})
    assert cfg.load_concept_areas() == []


def test_registro_ilegible_no_tumba_a_sus_lectores(toy_vault):
    """El framework INSTRUYE editar el registro a mano ("sacá la entrada de `decisiones`"), así que
    un YAML roto o que no parsea a mapa tiene que degradar, no reventar al lint/triage/query_ads.

    ⚠ La tolerancia es de `load_registro`, NO de `load_decisiones` (AUD-131): ahí el `{}` significa
    «no hay ninguna decisión», que es lo contrario de lo que el archivo dice — la curación quedaba
    revertida en silencio. Ver `test_load_decisiones_rehusa_sobre_registro_ilegible`."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("x").write_text("- esto es una lista\n", encoding="utf-8")
    assert cfg.load_registro("x") == {}
    cfg.registro_path("y").write_text("decisiones:\n  2019A: descartado\n", encoding="utf-8")
    assert cfg.load_decisiones("y") == {}          # la entrada escalar se descarta, no rompe


def test_load_decisiones_rehusa_sobre_registro_ilegible(toy_vault):
    """AUD-131 — el registro ilegible NO puede leerse como «no hay ninguna decisión».

    `load_registro` degrada a `{}` a propósito (el lint tiene que reportar, no morirse). En el
    camino de la CURACIÓN ese mismo `{}` revierte todo: los `--drop` dejan de aplicarse, los
    `--drop-core` vuelven a ser core y el triage los re-propone SIN el motivo — el bug de #51 más
    el de #112, disparados por un `:` sin comillas y sin que nada lo diga.  @inv INV-139"""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("roto").write_text("decisiones: [\n", encoding="utf-8")
    with pytest.raises(cfg.UnreadableRegistro) as exc:
        cfg.load_decisiones("roto")
    assert "curación" in str(exc.value)
    # el registro AUSENTE sigue siendo legítimo: no hay curación que revertir
    assert cfg.load_decisiones("nunca_ingestado") == {}
    assert cfg.registro_error("nunca_ingestado") is None
    # y la forma inválida (parsea, pero no a mapa) cuenta igual que el YAML roto
    cfg.registro_path("lista").write_text("- uno\n", encoding="utf-8")
    with pytest.raises(cfg.UnreadableRegistro):
        cfg.load_decisiones("lista")


def test_cli_exit_traduce_la_negativa_en_una_salida_limpia(toy_vault):
    """La negativa de INV-139 tiene que llegar a la terminal como GUARDA, no como traceback.

    Un `UnreadableRegistro` sin traducir se lee como que la herramienta se rompió, y el operador
    busca el bug en el script en vez de en su YAML. Se centraliza en un solo wrapper por el patrón
    más caro de la auditoría: el arreglo aplicado a un sitio y no a su gemelo.  @inv INV-139"""
    def revienta():
        raise cfg.UnreadableRegistro("registro roto de prueba")

    with pytest.raises(SystemExit) as exc:
        cfg.cli_exit(revienta)
    assert "⛔" in str(exc.value) and "registro roto de prueba" in str(exc.value)

    # y el camino normal sigue siendo `sys.exit(main())`: el código de salida pasa tal cual
    with pytest.raises(SystemExit) as ok:
        cfg.cli_exit(lambda: 0)
    assert ok.value.code == 0


def test_es_del_carril_distingue_los_dos_juicios():
    """Sin este filtro `origen` es decorativo: el gate de candidatos del chaining se comía los
    rechazos de fuentes declaradas (#81) y al revés."""
    assert cfg.es_del_carril({"decision": "descartado"}, "chaining")             # sin origen = chaining
    assert cfg.es_del_carril({"origen": "fuente-declarada"}, "fuente-declarada")
    assert not cfg.es_del_carril({"origen": "fuente-declarada"}, "chaining")


# ── split_fm: un `---` dentro de un valor no debe cortar el frontmatter ──────

NOTA_CON_GUIONES = (
    '---\n'
    'bibcode: 2020aaa...1..1A\n'
    'title: "Un titulo con --- adentro"\n'
    'tags:\n'
    '- paper\n'
    '---\n'
    'cuerpo\n'
)


def test_split_fm_no_corta_dentro_de_un_valor():
    """El split por `---` es TEXTUAL y corta a la mitad de un escalar entrecomillado, así que
    `split_fm` devuelve `{}` sobre un frontmatter que **es YAML válido**. Todo lo que cuelga del
    frontmatter (tipo de nota, retracción, espejo, roles) queda mudo para esa nota.  @inv INV-36"""
    fm = cfg.split_fm(NOTA_CON_GUIONES)
    assert fm.get("bibcode") == "2020aaa...1..1A", f"frontmatter perdido: {fm!r}"


# ── escritura del registro: atomicidad y no pisar lo ilegible (#51/#64) ──────

REGISTRO_ROTO = 'busqueda:\n  motivo: "sin cerrar\n  fecha: 2026-08-01\n'


def test_no_se_pisa_un_registro_ilegible(toy_vault):
    """El registro es, por definición del repo, lo que NO es regenerable (#51/#64). Si la lectura
    falló, escribir encima destruye `busqueda` y todos los juicios de curación en silencio — y el
    framework INSTRUYE editar ese archivo a mano (`ingest_theme.py:197`), así que un YAML roto es
    un estado alcanzable, no una hipótesis."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    f = cfg.registro_path("test_star")
    f.write_text(REGISTRO_ROTO, encoding="utf-8")
    with pytest.raises(Exception):
        cfg.save_decisiones("test_star", {"2020aaa...1..1A": {"decision": "descartado",
                                                             "motivo": "ruido",
                                                             "fecha": "2026-08-23"}})
    assert f.read_text(encoding="utf-8") == REGISTRO_ROTO, "se pisó un registro que no se pudo leer"


def test_save_registro_es_atomico(toy_vault, monkeypatch):
    """`write_text` directo deja el archivo torn si el proceso muere a mitad — medido: con un
    registro de 111 KB, 17 de 46 lecturas concurrentes vieron el archivo cortado. tmp+rename hace
    que el original sobreviva a cualquier fallo posterior a la escritura del temporal."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.save_registro("test_star", {"busqueda": {"fecha": "2026-08-01", "n_core": 37}})
    original = cfg.registro_path("test_star").read_text(encoding="utf-8")

    import os
    def boom(*a, **k):
        raise OSError("corte simulado al publicar el temporal")
    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        cfg.save_registro("test_star", {"busqueda": {"fecha": "2026-08-23", "n_core": 99}})
    assert cfg.registro_path("test_star").read_text(encoding="utf-8") == original, (
        "el registro original no sobrevivió a un fallo de escritura → save_registro no es atómico")


# ── issue 0.2 · helper atómico único (D-53) ──────────────────────────────────────────────────────
#
# Hasta 1.23.1 el repo tenía CINCO writers atómicos —tres clones del patrón tmp+os.replace
# (`save_registro`, `write_ground_truth`, `check_retractions._write_atomic`) y dos para binarios
# (`fetch_arxiv`/`fetch_pdf.write_pdf_atomic`)— y el writer que MÁS escribe, `make_notes`, no era
# atómico en ninguna de sus 15 escrituras a `vault/wiki/`. Cada tanda posterior del plan agrega
# writers: el helper sube al principio para que no haya un sexto clon.

def _tmps(d):
    return sorted(p.name for p in d.iterdir() if ".tmp" in p.name)


def test_write_text_atomic_publica(tmp_path):
    dest = tmp_path / "x.md"
    cfg.write_text_atomic(dest, "hola\n")
    assert dest.read_text(encoding="utf-8") == "hola\n"
    assert _tmps(tmp_path) == []


def test_fallo_en_replace_no_corrompe(tmp_path, monkeypatch):
    """El corte llega en la publicación: el archivo original queda **byte-idéntico** y no queda
    basura `.tmp` en el directorio. La primera mitad ya la daban los writers viejos; la segunda es
    la cola #5 de STATUS (el temporal huérfano)."""
    dest = tmp_path / "x.md"
    dest.write_text("original\n", encoding="utf-8")
    def boom(*a, **k):
        raise OSError("disco lleno")
    monkeypatch.setattr(cfg.os, "replace", boom)
    with pytest.raises(OSError):
        cfg.write_text_atomic(dest, "nuevo\n")
    assert dest.read_text(encoding="utf-8") == "original\n"
    assert _tmps(tmp_path) == []


def test_fallo_escribiendo_el_temporal_no_deja_basura(tmp_path, monkeypatch):
    """El corte llega ANTES de publicar, mientras se llena el temporal. `save_registro` escribía el
    tmp fuera de todo `try`, así que ese caso dejaba un `.tmp<pid>` huérfano en `vault/config/`
    (el archivo real nunca se corrompía — es basura de disco, pero basura versionable)."""
    dest = tmp_path / "x.md"
    dest.write_text("original\n", encoding="utf-8")
    real = cfg.Path.write_text
    def boom(self, *a, **k):
        if ".tmp" in self.name:
            raise OSError("disco lleno")
        return real(self, *a, **k)
    monkeypatch.setattr(cfg.Path, "write_text", boom)
    with pytest.raises(OSError):
        cfg.write_text_atomic(dest, "nuevo\n")
    assert dest.read_text(encoding="utf-8") == "original\n"
    assert _tmps(tmp_path) == []


def test_write_bytes_atomic(tmp_path, monkeypatch):
    # @inv INV-90
    dest = tmp_path / "x.pdf"
    cfg.write_bytes_atomic(dest, b"%PDF-1.4\n")
    assert dest.read_bytes() == b"%PDF-1.4\n"
    dest2 = tmp_path / "y.pdf"
    monkeypatch.setattr(cfg.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("x")))
    with pytest.raises(OSError):
        cfg.write_bytes_atomic(dest2, b"data")
    assert not dest2.exists()
    assert _tmps(tmp_path) == []


def test_write_text_atomic_crea_el_directorio(tmp_path):
    dest = tmp_path / "sub" / "dir" / "x.md"
    cfg.write_text_atomic(dest, "hola\n")
    assert dest.read_text(encoding="utf-8") == "hola\n"


# #137 · marcador para eximir UNA línea del guard de atomicidad: su destino no está en `vault/`
# (típicamente un reporte en `outputs/`, scratch regenerable). Es explícito a propósito — una
# exención tiene que ser una decisión visible en la línea, no un nombre ausente de una lista.
VAULT_WRITE_EXENTA = "# noqa: vault-write"

# Rutas de la bóveda: si un módulo nombra alguna, escribe (o puede escribir) adentro.
_VAULT_CONST = re.compile(
    r"\bcfg\.(VAULT|WIKI|RAW|CONFIG|STARS|PAPERS|CONCEPTS|QUERIES|MATRICES|PDFS|FULLTEXT"
    r"|GROUND_TRUTH|REGISTRO|STARS_YAML|THEMES_YAML|OBJECTIVE_YAML|registro_path)\b")


def modules_writing_to_vault() -> tuple:
    """Los módulos de `scripts/` en alcance del guard de INV-90, DERIVADOS del árbol (#137).

    El criterio es «nombra una ruta de `vault/`», no una lista curada: lo que importa es que un
    módulo nuevo entre **solo**, porque el modo de falla medido fue justamente uno que nadie agregó.
    `lib_config` entra por definición (define las rutas)."""
    from pathlib import Path
    return tuple(sorted(
        p.name for p in Path(cfg.ROOT, "scripts").glob("*.py")
        if p.name == "lib_config.py" or _VAULT_CONST.search(p.read_text(encoding="utf-8"))))


def test_sin_escrituras_directas_a_vault():
    """Criterio de aceptación de D-53, como test y no como `grep` que alguien tiene que acordarse
    de correr: ningún módulo que escribe en `vault/` puede llamar `write_text`/`write_bytes` sobre
    su destino. Los módulos cuyo destino es `build/`/`outputs/` (scratch regenerable) quedan fuera
    a propósito — ahí un archivo torn se recupera re-corriendo el paso.

    ⚠ Cubre también `shutil.copy*`: el guard miraba sólo `write_text`/`write_bytes` y por esa puerta
    `ingest_theme.repoint_source_pdf` copiaba el PDF de una fuente declarada **directo al destino
    final** (`shutil.copy2(src, dest)`), con el mismo modo de falla que H-07 cerró.  @inv INV-90"""
    import re
    from pathlib import Path
    import trace_invariants as ti
    # #137: la población se DERIVA. Acá había una allowlist de 9 nombres escrita a mano que no
    # incluía `entity.py` —un writer real de la bóveda—, así que mutar su escritura a una no atómica
    # dejaba el guard en verde. Un gate que mide una lista no mide la garantía (regla de método #2),
    # y nadie mantenía la lista sincronizada: la misma falla ya había ocurrido por el otro lado
    # (AUD-02, `shutil.copy*`). Ahora un módulo nuevo que toque `vault/` entra solo.
    escriben_en_vault = modules_writing_to_vault()
    directo = re.compile(r"(?<!def )\b\w+\.(?:write_(?:text|bytes)|copy2?|copyfile)\(")
    ofensores = []
    for nombre in escriben_en_vault:
        src = (Path(cfg.ROOT) / "scripts" / nombre).read_text(encoding="utf-8")
        # los docstrings de estos módulos CITAN el patrón viejo para explicar por qué se fue
        # (`dest.write_bytes(buf)` directo…): son prosa, no código. Se descartan con el mismo
        # detector que usa el recolector de trazabilidad para no marcar texto citado.
        prosa = ti.lineas_declarativas(src)
        for n, ln in enumerate(src.splitlines(), 1):
            if n in prosa or not directo.search(ln):
                continue
            if "tmp.write_" in ln or ", tmp)" in ln:
                continue          # el helper mismo (`_publicar`): el destino ES el temporal
            if VAULT_WRITE_EXENTA in ln:
                continue          # destino declarado FUERA de vault/ (ver la constante)
            ofensores.append(f"{nombre}:{n}: {ln.strip()}")
    assert ofensores == [], (
        "escrituras directas (no atómicas) a vault/ — usar cfg.write_text_atomic / "
        "cfg.write_bytes_atomic / cfg.copy_file_atomic:\n  " + "\n  ".join(ofensores))


def test_objective_error_distingue_los_tres_estados(toy_vault):
    """`load_objective` colapsa "YAML roto" y "objetivo vacío" en el mismo `{}`. `objective_error`
    los separa para el llamador estricto, sin cambiarle la firma al tolerante.  @inv INV-80, INV-56"""
    assert cfg.objective_error() is None                     # el toy_vault trae uno sano
    cfg.OBJECTIVE_YAML.write_text("name: X\nrelevance:\n  topics:\n    rv: activity: starspot\n", encoding="utf-8")
    err = cfg.objective_error()
    assert err and "objective.yaml" in err
    cfg.OBJECTIVE_YAML.write_text("- una lista, no un mapa\n", encoding="utf-8")
    assert "mapa" in (cfg.objective_error() or "")
    cfg.OBJECTIVE_YAML.unlink()
    assert "no existe" in (cfg.objective_error() or "").lower()


def test_yaml_error_distingue_ausente_roto_y_no_mapa(tmp_path):
    """AUD-289: `yaml_error` es la única pieza pública del trío `stars_error`/`themes_error` sin
    test directo. Tres estados (INV-80): ausente es legítimo (`None`); YAML roto nombra el archivo
    y el `que`; válido pero no-mapa también es error. Sano → `None`.  @inv INV-80"""
    f = tmp_path / "cosas.yaml"
    assert cfg.yaml_error(f, "cada clave es una cosa") is None
    f.write_text("a:\n  title: mal: sin comillas\n", encoding="utf-8")
    err = cfg.yaml_error(f, "cada clave es una cosa")
    assert err and "cosas.yaml" in err
    f.write_text("- lista\n", encoding="utf-8")
    assert "mapa" in (cfg.yaml_error(f, "cada clave es una cosa") or "")
    f.write_text("a:\n  title: bien\n", encoding="utf-8")
    assert cfg.yaml_error(f, "cada clave es una cosa") is None


def test_667_la_lectura_unica_da_COPIAS_y_el_error_a_CADA_consumidor(toy_vault):
    """#667 — dentro de `config_read_once` cada YAML se parsea una vez. Dos cosas no pueden
    cambiar: el llamador que muta lo que recibe (`save_decisiones` muta el `load_registro`) no
    envenena al siguiente, y un YAML ilegible le llega a CADA consumidor, no sólo al primero: cada
    uno declara su «no evaluado» (D-43).  @inv INV-80, INV-87, INV-174"""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "s.yaml").write_text("decisiones: {}\n", encoding="utf-8")
    with cfg.config_read_once():
        cfg.load_registro("s")["decisiones"]["2020X"] = {"decision": "drop"}
        assert cfg.load_registro("s") == {"decisiones": {}}
        assert cfg.load_decisiones("s") == {}
        cfg.STARS_YAML.write_text("a:\n  title: mal: sin comillas\n", encoding="utf-8")
        assert cfg.stars_error() and cfg.stars_error(), "el error llega a los dos consumidores"
        for _ in range(2):
            with pytest.raises(yaml.YAMLError):
                cfg.load_stars()
    assert cfg.stars_error(), "fuera del alcance se vuelve a leer"


def test_689_una_FOTO_por_corrida_y_dentro_del_alcance_NO_se_escribe_config(toy_vault):
    """#689 — la caché de #667 es una foto: lo que cambie en disco a mitad de la corrida no lo ve
    nadie hasta la próxima. Por eso su precondición («dentro no se escribe config») la vigila el
    escritor: escribir `vault/config/` dentro del alcance REHÚSA, fuera escribe. Y el error de
    lectura que se re-lanza a cada consumidor no acumula traceback entre llamadas.  @inv INV-174"""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "s.yaml").write_text("decisiones: {}\n", encoding="utf-8")
    with cfg.config_read_once():
        assert cfg.load_registro("s") == {"decisiones": {}}
        (cfg.REGISTRO / "s.yaml").write_text("decisiones: {X: 1}\n", encoding="utf-8")
        assert cfg.load_registro("s") == {"decisiones": {}}, "una foto por corrida"
        for escribir in (lambda: cfg.save_registro("s", {"decisiones": {}}),
                         lambda: cfg.write_text_atomic(cfg.red_path(), "a: 1\n"),
                         lambda: cfg.write_text_atomic(cfg.STARS_YAML, "{}\n")):
            with pytest.raises(RuntimeError, match="config_read_once"):
                escribir()
        cfg.write_text_atomic(cfg.ROOT / "outputs" / "x.txt", "ok")   # fuera de config: escribe
        cfg.STARS_YAML.write_text("a:\n  title: mal: sin comillas\n", encoding="utf-8")
        largos = []
        for _ in range(3):
            try:
                cfg.load_stars()
            except yaml.YAMLError as exc:
                largos.append(len(traceback.extract_tb(exc.__traceback__)))
        assert len(set(largos)) == 1, f"el traceback crece entre llamadas: {largos}"
    cfg.save_registro("s", {"decisiones": {}})
    assert cfg.load_registro("s") == {"decisiones": {}}, "fuera del alcance escribe y relee"


def test_load_red_pass_distingue_los_cuatro_estados_y_red_path_es_UNA(toy_vault):
    """AUD-282: la pasada de red vive en `cfg.RED_FILE` (antes `sweep_external` y el lint la
    deletreaban cada uno). Ausente, ilegible y sin `ultima_pasada_red` → `{}`; sana → el mapa."""
    assert cfg.red_path() == cfg.REGISTRO / "_red.yaml"
    assert cfg.load_red_pass() == {}
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.red_path().write_text("ultima_pasada_red: [mal\n", encoding="utf-8")
    assert cfg.load_red_pass() == {}
    cfg.red_path().write_text("otra_clave: 1\n", encoding="utf-8")
    assert cfg.load_red_pass() == {}
    cfg.red_path().write_text("ultima_pasada_red:\n  fecha: \"2026-09-04\"\n  cubrio: [versiones]\n",
                              encoding="utf-8")
    assert cfg.load_red_pass() == {"fecha": "2026-09-04", "cubrio": ["versiones"]}


def test_extra_core_snippet_DECLARA_el_tope_en_vez_de_cortar_en_silencio():
    """AUD-285: `tope=10` era un parámetro que nadie variaba y `query_ads --sweep` cortaba el
    snippet a 10 sin decirlo (triage lo decía a mano, con otro `10` literal). Hoy el snippet lo
    declara él mismo, para los dos carriles."""
    recs = [{"bibcode": f"2020x....{i:02d}A"} for i in range(cfg.EXTRA_CORE_SNIPPET_TOPE + 3)]
    out = cfg.extra_core_snippet(recs)
    assert out.count("- bibcode:") == cfg.EXTRA_CORE_SNIPPET_TOPE
    assert "3 candidato(s) más" in out and "snippet acotado" in out
    assert cfg.EXTRA_CORE_MOTIVO_PLACEHOLDER in out
    assert "candidato(s) más" not in cfg.extra_core_snippet(recs[:2])


# ── issue 2.1 · D-28: `busquedas` es una LISTA; el embudo no se suma (INV-89) ────────────────────
#
# Hasta 1.25.0 `save_busqueda` PISABA: cada corrida borraba la anterior, así que el registro sólo
# sabía de la última y la cabecera de la ficha publicaba SU embudo como si fuera el universo entero.
# Con dos corridas solapadas, sumar los `n_total` cuenta dos veces los papers que ya estaban.

def test_dos_busquedas_con_solapamiento_no_suman(toy_vault):
    """El experimento del contrato: A trae {1,2,3}, B trae {2,3,4}. El universo acumulado es 4, no
    6, y la entrada B distingue lo nuevo de lo que ya estaba.  @inv INV-89"""
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "n_total": 3,
                                    "bibcodes": ["1", "2", "3"]})
    cfg.save_busqueda("test_star", {"fecha": "2026-02-01", "n_total": 3,
                                    "bibcodes": ["2", "3", "4"]})
    bs = cfg.load_busquedas("test_star")
    assert len(bs) == 2
    assert bs[1]["n_nuevos"] == 1 and bs[1]["n_ya_estaban"] == 2
    assert cfg.universo_acumulado("test_star") == 4


def test_segunda_corrida_no_pisa_la_primera(toy_vault):
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "query": "A", "n_total": 1})
    cfg.save_busqueda("test_star", {"fecha": "2026-02-01", "query": "B", "n_total": 1})
    assert [b["query"] for b in cfg.load_busquedas("test_star")] == ["A", "B"]


def test_busqueda_preserva_decisiones(toy_vault):
    """No se rompe la garantía vieja: `decisiones` (el juicio de curación, lo NO regenerable) sigue
    intacto al appendear una búsqueda.  @inv INV-53"""
    cfg.save_decisiones("test_star", {"2020X": {"decision": "descartado", "motivo": "ruido"}})
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "n_total": 1})
    assert cfg.load_decisiones("test_star")["2020X"]["motivo"] == "ruido"


def test_universo_acumulado_sin_bibcodes_cae_al_maximo(toy_vault):
    """Una entrada vieja sin `bibcodes` no puede aportar identidad, sólo cardinalidad: se toma el
    MÁXIMO (cota inferior honesta del universo), nunca la suma — sumar es el bug que D-28 cierra."""
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "n_total": 30})
    cfg.save_busqueda("test_star", {"fecha": "2026-02-01", "n_total": 40})
    assert cfg.universo_acumulado("test_star") == 40


# ── issue 2.2 · D-57: cada paso deja traza estructurada en `cadena:` (INV-91) ───────────────────


def test_cadena_cortada_distingue_los_tres_estados(toy_vault):
    """AUD-149 / INV-139 — sin `cadena` devolvía `None`, que es el valor de «corrieron todos».

    Los tres estados son distintos y accionables por separado: completa (nada que hacer), cortada
    en X (re-correr desde ahí), sin traza (no se puede saber). Colapsar el tercero en el primero
    saca al sujeto del chequeo por la puerta del verde."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.registro_path("s").write_text("slug: s\n", encoding="utf-8")
    assert cfg.cadena_cortada("s") == cfg.CADENA_SIN_TRAZA        # sin traza ≠ completa
    canonica = ("uno", "dos")
    cfg.save_paso("s", "uno")
    assert cfg.cadena_cortada("s", canonica) == "dos"             # cortada: nombra el paso
    cfg.save_paso("s", "dos")
    assert cfg.cadena_cortada("s", canonica) is None              # completa

def test_save_paso_appendea_con_fecha_version_y_via(toy_vault, monkeypatch):
    """R-6, decidida por el usuario: **cada script se estampa a sí mismo**. `via` distingue el paso
    corrido por el orquestador del corrido a mano — con la alternativa (estampar sólo desde
    `run()`) un paso suelto quedaba invisible y el lint reportaba un corte que no ocurrió.
    @inv INV-91"""
    monkeypatch.delenv("ALMAGESTO_VIA", raising=False)
    cfg.save_paso("test_star", "fetch_pdf", flags=["--force"])
    monkeypatch.setenv("ALMAGESTO_VIA", "orquestador")
    cfg.save_paso("test_star", "make_notes")
    cadena = cfg.load_cadena("test_star")
    assert [(p["paso"], p["via"]) for p in cadena] == [
        ("fetch_pdf", "suelto"), ("make_notes", "orquestador")]
    assert cadena[0]["flags"] == ["--force"]
    assert cadena[0]["version"] == cfg.ALMAGESTO_VERSION and cadena[0]["fecha"]


def test_save_paso_idempotente_el_mismo_dia(toy_vault, monkeypatch):
    """D-54 aplicado acá: re-correr el mismo paso el mismo día con los mismos flags no agrega
    ruido de diff — el registro queda byte-idéntico."""
    monkeypatch.delenv("ALMAGESTO_VIA", raising=False)
    cfg.save_paso("test_star", "fetch_pdf")
    antes = cfg.registro_path("test_star").read_bytes()
    cfg.save_paso("test_star", "fetch_pdf")
    assert cfg.registro_path("test_star").read_bytes() == antes


def test_save_paso_con_flags_distintos_si_registra(toy_vault, monkeypatch):
    """Lo que cambia sustantivamente sí entra: `--force` no es la misma corrida que sin él."""
    monkeypatch.delenv("ALMAGESTO_VIA", raising=False)
    cfg.save_paso("test_star", "fetch_ground_truth")
    cfg.save_paso("test_star", "fetch_ground_truth", flags=["--force"])
    assert len(cfg.load_cadena("test_star")) == 2


def test_save_paso_preserva_busquedas_y_decisiones(toy_vault, monkeypatch):
    monkeypatch.delenv("ALMAGESTO_VIA", raising=False)
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "n_total": 1})
    cfg.save_decisiones("test_star", {"2020X": {"decision": "descartado", "motivo": "ruido"}})
    cfg.save_paso("test_star", "query_ads")
    assert cfg.load_busquedas("test_star") and cfg.load_decisiones("test_star")


# ── issue 2.4 · D-52: el descarte re-aceptado queda ANULADO, no contradicho ─────────────────────

def test_descartado_luego_declarado_queda_anulado(toy_vault):
    """Hoy, al re-aceptar un bibcode que estaba descartado, la decisión vieja **se queda ahí
    contradiciendo lo que se hizo**: el registro dice "descartado por ruido" sobre un paper que
    está ingestado. Anularla explícito preserva las dos mitades — que se descartó, y que se
    revirtió."""
    cfg.save_decisiones("test_star", {"2020X": {"decision": "descartado", "motivo": "ruido",
                                                "fecha": "2026-01-01"}})
    assert cfg.anular_decision("test_star", "2020X", por="extra_core") is True
    d = cfg.load_decisiones("test_star")["2020X"]
    assert d["decision"] == "anulada" and d["anulada_por"] == "extra_core" and d["fecha"]


def test_anulacion_preserva_el_juicio_previo(toy_vault):
    """El motivo viejo sigue legible: es el dato NO regenerable, y perderlo al revertir es el mismo
    agujero que #51 cerró para el descarte."""
    cfg.save_decisiones("test_star", {"2020X": {"decision": "descartado", "motivo": "ruido",
                                                "fecha": "2026-01-01"}})
    cfg.anular_decision("test_star", "2020X", por="extra_core")
    previa = cfg.load_decisiones("test_star")["2020X"]["previa"]
    assert previa["motivo"] == "ruido" and previa["fecha"] == "2026-01-01"


def test_anular_lo_que_no_estaba_descartado_no_hace_nada(toy_vault):
    assert cfg.anular_decision("test_star", "2099Z", por="extra_core") is False


def test_anular_no_cruza_carriles(toy_vault):
    """Los dos carriles (#51 chaining, #81 fuente declarada) conviven en `decisiones`: anular el
    descarte de una fuente declarada no puede tocar el del chaining con la misma clave."""
    cfg.save_decisiones("test_star", {
        "2020X": {"decision": "descartado", "motivo": "chaining", "origen": "chaining"},
    })
    assert cfg.anular_decision("test_star", "2020X", por="sources", carril="fuente-declarada") is False
    assert cfg.load_decisiones("test_star")["2020X"]["decision"] == "descartado"


# ── issue 2.5 · D-58 / R-2: `extra_core` estructurado, con detector ─────────────────────────────

EC_OK = [{"bibcode": "2020X", "via": "triage", "motivo": "reanaliza la señal b"}]


def test_load_extra_core_forma_canonica(toy_vault):
    # @inv INV-60
    assert cfg.load_extra_core({"extra_core": EC_OK}, entry="test_star") == EC_OK


def test_extra_core_escalar_detectado(toy_vault):
    """R-2 (decidida por el usuario): forma dura con DETECTOR, no lector tolerante. El atajo
    `extra_core: 2020X` era YAML válido y `_listify_curado` lo aceptaba; el costo es que el
    registro no dice ni quién lo aceptó ni por qué — el mismo agujero que #51 cerró para el
    descarte, en el carril de la aceptación."""
    with pytest.raises(SystemExit) as exc:
        cfg.load_extra_core({"extra_core": "2020X"}, entry="test_star")
    assert "extra_core" in str(exc.value) and "bibcode:" in str(exc.value)


def test_extra_core_lista_de_strings_detectada(toy_vault):
    with pytest.raises(SystemExit) as exc:
        cfg.load_extra_core({"extra_core": ["2020X", "2021Y"]}, entry="test_star")
    assert "2020X" in str(exc.value)          # el mensaje trae el snippet ya armado


def test_extra_core_sin_via_o_sin_motivo_detectado(toy_vault):
    """El lado ACEPTADO del juicio de curación no entra sin `via` y sin `motivo` (D-58).

    Marcado por #489: INV-48 tenía sus tests sobre `triage.drop` y sobre la cabecera, y ninguno
    rompía `load_extra_core` — la fila afirmaba una cobertura que no existía.  @inv INV-48"""
    for meta in ({"extra_core": [{"bibcode": "2020X", "motivo": "m"}]},
                 {"extra_core": [{"bibcode": "2020X", "via": "triage"}]},
                 {"extra_core": [{"via": "triage", "motivo": "m"}]}):
        with pytest.raises(SystemExit):
            cfg.load_extra_core(meta, entry="test_star")


def test_extra_core_via_fuera_de_vocabulario_detectado(toy_vault):
    with pytest.raises(SystemExit) as exc:
        cfg.load_extra_core({"extra_core": [{"bibcode": "2020X", "via": "a-mano", "motivo": "m"}]},
                            entry="test_star")
    assert "usuario" in str(exc.value)        # el mensaje lista el vocabulario


def test_extra_core_ausente_es_lista_vacia(toy_vault):
    assert cfg.load_extra_core({}, entry="test_star") == []


# ── Tanda 4 · D-1: autoridad por campo del ground-truth (INV-76) ────────────────────────────────

def test_autoridad_por_campo_declarada():
    """La declaración vive en UN lugar y la comparten los tres consumidores (fetch_ground_truth
    escribe, make_notes la publica en la cabecera, lint la vigila). Repetirla es cómo se
    desincronizan.  @inv INV-14"""
    assert cfg.AUTORIDAD_CAMPO["spectral_type"] == "simbad"
    assert cfg.AUTORIDAD_CAMPO["teff_K"] == "nea"
    assert cfg.AUTORIDAD_CAMPO["st_rotp_days"] == "nea"   # clave del JSON, no la de la ficha
    assert all(v in ("nea", "simbad") for v in cfg.AUTORIDAD_CAMPO.values())


# ── Archivos de instancia protegidos del merge (INV-68) ──────────────────────

def test_gitattributes_cubre_los_archivos_de_instancia():
    """@inv INV-68 — los archivos "propios de la instancia" tienen que estar bajo `merge=ours`, o
    el próximo `git merge upstream/main` los pisa con la versión del template. Es mecanismo
    declarativo (`.gitattributes`), así que sin un test que lo lea NADIE lo vigila: fue justo lo que
    pasó con el renombre R-5 —`topics.yaml` quedó protegido y `themes.yaml`, el archivo real, no—.
    La lista es la que declara `CLAUDE.md` §Framework vs instancia."""
    raiz = Path(__file__).resolve().parent.parent
    ga = (raiz / ".gitattributes").read_text(encoding="utf-8")
    protegidos = {l.split()[0] for l in ga.splitlines()
                  if l.strip() and not l.startswith("#") and "merge=ours" in l}
    esperados = {
        "vault/config/objective.yaml", "vault/config/stars.yaml", "vault/config/themes.yaml",
        "vault/STATUS.md", "vault/wiki/index.md", "vault/wiki/log.md",
        "vault/wiki/matrices/method_star.md",
    }
    assert esperados <= protegidos, f"sin merge=ours: {sorted(esperados - protegidos)}"
    # Y a la inversa: nada protegido que ya no exista (un puntero muerto se lee como cobertura).
    huerfanos = [r for r in protegidos - esperados if not (raiz / r).exists()]
    assert huerfanos == [], f"`.gitattributes` protege rutas inexistentes: {huerfanos}"


# ── D-50 · `downstream: []` (los consumidores declarados) ────────────────────

def test_load_downstream_lista(toy_vault):
    obj = dict(cfg.load_objective()); obj["downstream"] = ["ICA", "pipeline-rv"]
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    assert cfg.load_downstream() == ["ICA", "pipeline-rv"]


def test_load_downstream_ausente_o_vacio_apaga(toy_vault):
    """Vacío/ausente = mitad apagada. `load_concept_areas` reporta su ausencia porque un typo de
    área es un error; acá NO hay nada que reportar: una bóveda sin consumidor nombrado es el caso
    normal (el flujo es unidireccional)."""
    assert cfg.load_downstream() == []
    obj = dict(cfg.load_objective()); obj["downstream"] = []
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    assert cfg.load_downstream() == []


def test_load_downstream_escalar_se_toma_como_un_elemento(toy_vault):
    """`downstream: ICA` sin corchetes es YAML válido y la forma natural de declarar UNO. Tratarlo
    como forma inválida perdería la curación en silencio (mismo criterio que extra_core/aliases)."""
    obj = dict(cfg.load_objective()); obj["downstream"] = "ICA"
    write_yaml(cfg.OBJECTIVE_YAML, obj)
    assert cfg.load_downstream() == ["ICA"]


def test_el_token_no_sale_en_ningun_artefacto_ni_en_la_salida(toy_vault, capsys, monkeypatch):
    """INV-67 (P0) — la credencial no se escribe en ningún artefacto versionado ni en la salida de
    ninguna corrida, **mensajes de error incluidos**.

    La marca vivía en `test_download_pdf_token_solo_a_ads`, que mide **egress de red** (a quién se
    le manda el header) — otra propiedad. La mitad que este invariante enuncia es la **persistencia**
    y la **salida**, que es donde un token se filtra de verdad: un traceback con la URL firmada, un
    registro que guarda el header, una nota con el valor pegado.  @inv INV-67"""
    TOKEN = "TOKENSECRETO123456"
    cfg.ADS_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    cfg.ADS_KEY_FILE.write_text(TOKEN + "\n", encoding="utf-8")
    monkeypatch.delenv("ADS_DEV_KEY", raising=False)
    assert cfg.get_ads_token() == TOKEN

    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "query": "q", "n_total": 1})
    cfg.save_decisiones("test_star", {"2020X": {"decision": "descartado", "motivo": "ruido",
                                                "fecha": "2026-01-01"}})
    cfg.save_paso("test_star", "query_ads", flags=["--rows"])
    cfg.save_extraccion("test_star", subconjunto=False, criterio="todos")

    versionados = [f for f in cfg.VAULT.rglob("*")
                   if f.is_file() and f.name != cfg.ADS_KEY_FILE.name]
    for f in versionados:
        assert TOKEN not in f.read_text(encoding="utf-8", errors="replace"), \
            f"el token quedó escrito en {f.relative_to(cfg.VAULT)}"
    assert TOKEN not in capsys.readouterr().out, "el token salió por stdout"


def test_el_archivo_del_token_esta_gitignored():
    """La otra punta: el único archivo que SÍ lo tiene no se commitea. Se lee el `.gitignore` real
    del repo, no el de la bóveda de juguete — es el que protege la credencial de verdad."""
    # @inv INV-67
    ignore = (Path(__file__).resolve().parent.parent / ".gitignore").read_text(encoding="utf-8")
    assert any("ads_dev_key" in ln for ln in ignore.split("\n")), ignore


# ── D-49 · la lente: forma, comparación y diff offline ──────────────────────
#
# Viven acá y no en `test_query_ads` desde que la comparación se mudó a `lib_config`: su consumidor
# es el **lint**, que corre offline con `pyyaml` y nada más. Importar `query_ads` para compararla
# arrastraba `requests` y hacía fallar el lint en CI.

def test_lens_shape_no_revienta_con_require_invalido():
    """`combination_rule` ABORTA si `require` nombra una faceta inexistente (con razón: filtraría
    todo a no-core en silencio). Pero `lens_shape` sólo DESCRIBE la regla para compararla — si
    reventara, el lint perdería la categoría entera por una config que él mismo va a reportar."""
    forma = cfg.lens_shape({"facets": {"rv": "radial velocity"}, "require": ["no_existe"]})
    assert forma["require"] == ["no_existe"] and forma["facets"] == {"rv": "radial velocity"}


def test_lens_delta_nombra_que_cambio():
    a = {"facets": {"x": "aa", "y": "bb"}, "require": [], "min_facets": 1, "noise_doctypes": []}
    b = {"facets": {"x": "aa", "z": "cc"}, "require": ["x"], "min_facets": 2, "noise_doctypes": ["catalog"]}
    d = cfg.lens_delta(a, b)
    assert "faceta `y` eliminada" in d and "faceta `z` nueva" in d
    assert any(s.startswith("require ") for s in d) and "min_facets 1 → 2" in d
    assert cfg.lens_delta(a, dict(a)) == [], "lentes idénticas: sin delta"


def test_lens_delta_ignora_el_orden_de_require():
    """Reordenar `require` no mueve el corte (todas son obligatorias): reportarlo sería un hallazgo
    falso que manda a re-correr la cadena de todos los sujetos para nada."""
    a = {"facets": {}, "require": ["a", "b"], "min_facets": 1, "noise_doctypes": []}
    b = {**a, "require": ["b", "a"]}
    assert cfg.lens_delta(a, b) == []


def test_lens_textual_changed_separa_la_mitad_evaluable():
    solo_doctypes = ["noise_doctypes [] → ['catalog']"]
    assert cfg.lens_textual_changed(solo_doctypes) is False
    assert cfg.lens_textual_changed(solo_doctypes + ["faceta `x` nueva"]) is True


def test_note_lens_text_toma_titulo_abstract_y_keywords():
    fm = {"title": "Starspot Evolution", "keywords": ["stellar activity", "RV"]}
    body = "# T\n\n## Abstract\nWe measure the RADIAL velocity.\n\n## Extracción\nno cuenta\n"
    t = cfg.note_lens_text(fm, body)
    assert "starspot evolution" in t and "radial velocity" in t and "stellar activity" in t
    assert "no cuenta" not in t, "sólo la sección Abstract, no el resto del cuerpo"


def test_note_lens_text_no_toma_el_marcador_de_abstract_ausente():
    """`_(no disponible)_` es lo que `write_paper_notes` deja cuando ADS no devolvió abstract: no es
    texto del paper y no puede matchear una faceta."""
    assert cfg.note_lens_text({"title": None}, "## Abstract\n_(no disponible)_\n").strip() == ""


def test_lens_diff_offline_no_saca_del_core_un_extra_core(toy_vault, monkeypatch):
    """`extra_core` es override del usuario (igual que `via: manual` en `classify_record`): la regla
    no lo toca, así que nunca puede aparecer como 'saldría'."""
    write_yaml(cfg.STARS_YAML, {"Estrella Test": {"slug": "test_star", "ads_object": "Test Star",
                                                  "extra_core": [{"bibcode": "2020Curado"}]}})
    cfg.save_registro("test_star", {"slug": "test_star", "busquedas": [
        {"fecha": "2026-01-01", "bibcodes": ["2020Curado", "2020Comun"], "lente": {}}]})
    for stem in ("2020Curado", "2020Comun"):
        (cfg.PAPERS / f"{stem}.md").write_text(
            f"---\nbibcode: {stem}\ntitle: nada que ver\nstars: [Estrella Test]\n"
            f"keywords: []\ntags: [paper]\n---\n## Abstract\nasteroseismology\n",
            encoding="utf-8")
    salen, sin_nota = cfg.lens_diff_offline("test_star")
    assert salen == ["2020Comun"], f"el curado no sale; {salen}"
    assert sin_nota == []


def test_lens_diff_offline_declara_los_papers_sin_nota(toy_vault):
    """El techo del chequeo: sin `--all` el no-core no deja nota, así que `entran` sólo puede hablar
    de lo que alguien escribió. Publicar el faltante evita leer un `entran: 0` como 'no entra nada'."""
    cfg.save_registro("test_star", {"slug": "test_star", "busquedas": [
        {"fecha": "2026-01-01", "bibcodes": ["2020ConNota", "2020SinNota"], "lente": {}}]})
    (cfg.PAPERS / "2020ConNota.md").write_text(
        "---\nbibcode: 2020ConNota\ntitle: activity\nstars: [Estrella Test]\nkeywords: []\n"
        "tags: [paper]\n---\n## Abstract\nstarspot activity\n", encoding="utf-8")
    salen, sin_nota = cfg.lens_diff_offline("test_star")
    assert sin_nota == ["2020SinNota"]


def test_load_registro_tolera_un_yaml_en_otra_codificacion(toy_vault):
    """`load_registro` promete `{}` si el registro «no es legible» y ser **tolerante a la edición a
    mano, que el framework instruye explícitamente**.

    AUD-41: atrapaba `(yaml.YAMLError, OSError)`, así que un registro guardado en latin-1 —el caso
    natural: `motivo:` lleva prosa acentuada— propagaba `UnicodeDecodeError` y **tumbaba a los tres
    lectores que el docstring dice proteger** (lint, triage, query_ads), sobre el único artefacto no
    regenerable de la bóveda.  @inv INV-51
    """
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    (cfg.REGISTRO / "test_star.yaml").write_bytes(
        "decisiones:\n  2020Foo:\n    motivo: revisión metodológica\n".encode("latin-1"))
    assert cfg.load_registro("test_star") == {}
    assert cfg.load_busquedas("test_star") == []
    # AUD-131: en el camino de la curación la tolerancia se invierte — ver
    # `test_load_decisiones_rehusa_sobre_registro_ilegible`.
    with pytest.raises(cfg.UnreadableRegistro):
        cfg.load_decisiones("test_star")


def test_flags_usados_no_reporta_el_posicional_como_flag():
    """AUD-44: `flags_usados` promete los **flags** no-default y devolvía también el posicional.

    `--slug=<x>` salía en TODA corrida de los seis scripts cuyo posicional se llama `slug`, o sea el
    «ruido constante» que el docstring dice evitar, en `cadena:` del registro versionado. Que
    `ignorar` listara `theme` a mano muestra que la exclusión era intencional: se derivan del
    parser.  @inv INV-44
    """
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    assert cfg.flags_usados(ap.parse_args(["tau-cet"]), ap) == []
    assert cfg.flags_usados(ap.parse_args(["tau-cet", "--force"]), ap) == ["--force"]
    assert cfg.flags_usados(ap.parse_args(["tau-cet", "--limit", "1"]), ap) == ["--limit=1"]


def test_ninguna_copia_directa_al_destino_final_en_vault():
    """Hermano del guard de `write_text`/`write_bytes`, para el caso «el origen es otro archivo».

    `shutil.copy2(src, dest)` escribe en el destino FINAL: un corte deja un PDF truncado que la
    cadena da por bajado (`if dest.exists() and not force`) — exactamente el modo de falla que H-07
    cerró para `write_bytes`, vivo por otra puerta. `ingest_theme.repoint_source_pdf` lo hacía y el
    guard no lo veía porque buscaba sólo `.write_text(`/`.write_bytes(` (AUD-02).  @inv INV-90"""
    import re
    from pathlib import Path
    ofensores = []
    for nombre in ("ingest_theme.py", "make_notes.py", "fetch_pdf.py", "fetch_arxiv.py",
                   "fetch_web.py", "extract_fulltext.py", "fetch_ground_truth.py"):
        src = (Path(cfg.ROOT) / "scripts" / nombre).read_text(encoding="utf-8")
        for n, linea in enumerate(src.splitlines(), 1):
            if re.search(r"shutil\.copy(2|file)?\(", linea) and not linea.lstrip().startswith("#"):
                if ", tmp)" in linea:
                    continue                      # el helper mismo: el destino ES el temporal
                ofensores.append(f"{nombre}:{n}: {linea.strip()}")
    assert not ofensores, ("copia no atómica dentro de vault/ — usar cfg.copy_file_atomic:\n  "
                           + "\n  ".join(ofensores))


# ── puerta 2: la única metadata que cambia sola y admite core (#106, INV-104) ──
def _tema(tmp_path, monkeypatch, umbral_yaml, umbral_registro, notas):
    """Arma un tema con su registro y sus notas. `umbral_*` acepta el centinela "sin" = no declarado."""
    meta = {"title": "T", "facet": "x"}
    if umbral_yaml != "sin":
        meta["fundacional_min_citas"] = umbral_yaml
    monkeypatch.setattr(cfg, "theme_by_slug", lambda s: ("T", meta))
    regla = {"facet": "x"}
    if umbral_registro != "sin":
        regla["umbral"] = umbral_registro
    monkeypatch.setattr(cfg, "load_busquedas",
                        lambda s: [{"fecha": "2026-01-01", "lente": {"regla_tema": regla}}])
    monkeypatch.setattr(cfg, "notes_of_subject",
                        lambda s: [(b, {"bibcode": b, "citation_count": n}, "") for b, n in notas])


def test_puerta2_umbral_igual_no_reporta_nada(tmp_path, monkeypatch):
    """@inv INV-104 — El caso normal, y tiene que ser gratis: sin cambio de umbral no se mira ninguna nota."""
    _tema(tmp_path, monkeypatch, 2000, 2000, [("A", 5000)])
    assert cfg.puerta2_cruces("ica") == ([], [], 0)


def test_puerta2_bajar_el_umbral_hace_entrar(tmp_path, monkeypatch):
    _tema(tmp_path, monkeypatch, 1000, 3000, [("A", 2000), ("B", 500)])
    entran, salen, sin = cfg.puerta2_cruces("ica")
    assert entran == [("A", 2000)] and salen == [] and sin == 0


def test_puerta2_subir_el_umbral_hace_salir(tmp_path, monkeypatch):
    _tema(tmp_path, monkeypatch, 5000, 1000, [("A", 2000)])
    _entran, salen, _sin = cfg.puerta2_cruces("ica")
    assert salen == [("A", 2000)]


def test_puerta2_umbral_no_declarado_es_puerta_CERRADA_no_cero(tmp_path, monkeypatch):
    """D-26: sin declarar, la puerta NO abre. Tratarlo como umbral 0 la abriría para todos —
    exactamente al revés."""
    _tema(tmp_path, monkeypatch, "sin", 2000, [("A", 5000)])
    assert cfg.puerta2_cruces("ica") == ([], [], 0)


def test_puerta2_umbral_cero_declarado_NO_es_lo_mismo_que_sin_declarar(tmp_path, monkeypatch):
    """Declarar `fundacional_min_citas: 0` es una decisión (la puerta abre para todos) y tiene que
    poder distinguirse de no declararlo. Con truthiness los dos se leían igual."""
    _tema(tmp_path, monkeypatch, 0, 2000, [("A", 5)])
    entran, _salen, _sin = cfg.puerta2_cruces("ica")
    assert entran == [("A", 5)]


def test_puerta2_declara_las_notas_sin_conteo(tmp_path, monkeypatch):
    """Un `entran: 0` sobre notas que nadie pudo evaluar se lee como «no cambia nada» (INV-87)."""
    _tema(tmp_path, monkeypatch, 100, 200, [("A", None), ("B", "muchas")])
    entran, salen, sin = cfg.puerta2_cruces("ica")
    assert (entran, salen) == ([], []) and sin == 2


def test_puerta2_sin_umbral_previo_en_el_registro_no_inventa_salidas(tmp_path, monkeypatch):
    """Registro viejo (pre-#106) sin `regla_tema`: lo que cruza hacia arriba se reporta, pero nada
    puede 'salir' de un umbral que nunca se guardó."""
    _tema(tmp_path, monkeypatch, 1000, "sin", [("A", 2000), ("B", 5)])
    entran, salen, _sin = cfg.puerta2_cruces("ica")
    assert entran == [("A", 2000)] and salen == []


def test_puerta2_slug_que_no_es_tema_no_rompe(monkeypatch):
    def boom(s):
        raise KeyError(s)
    monkeypatch.setattr(cfg, "theme_by_slug", boom)
    assert cfg.puerta2_cruces("tau_ceti") == ([], [], 0)


def test_lens_delta_reporta_el_umbral_y_la_faceta_del_tema():
    d = cfg.lens_delta({"regla_tema": {"facet": "a", "umbral": 2000}},
                       {"regla_tema": {"facet": "b", "umbral": 500}})
    assert any("`facet` del tema" in x for x in d)
    assert any("fundacional_min_citas 2000 → 500" in x for x in d)


def test_lens_delta_distingue_sin_declarar_de_cero():
    d = cfg.lens_delta({"regla_tema": {"facet": "a"}},
                       {"regla_tema": {"facet": "a", "umbral": 0}})
    assert any("sin declarar (puerta 2 cerrada) → 0" in x for x in d)


def test_lens_delta_sin_regla_de_tema_no_inventa_cambios():
    """Una estrella no tiene regla de tema: su ausencia en las dos lentes no es un cambio."""
    assert cfg.lens_delta({"facets": {}}, {"facets": {}}) == []


def test_lens_current_de_un_tema_incluye_su_regla(monkeypatch):
    """#106: sin esto la comparación es peras contra manzanas — el registro del tema SÍ guarda
    `regla_tema`, así que `lens_delta` veía «estaba y ya no» y reportaba un cambio inventado sobre
    un tema que no cambió nada. Encontrado corriendo el lint contra una bóveda real; los unitarios
    no lo vieron porque cubrían «ninguno de los dos lados la trae», no «sólo uno»."""
    monkeypatch.setattr(cfg, "theme_by_slug",
                        lambda s: ("T", {"facet": "x", "fundacional_min_citas": 2000}))
    monkeypatch.setattr(cfg, "load_objective", lambda: {"relevance": {"facets": {}}})
    assert cfg.lens_current("ica")["regla_tema"] == {"facet": "x", "umbral": 2000}
    assert cfg.lens_delta(cfg.lens_current("ica"), cfg.lens_current("ica")) == []


def test_lens_current_de_una_estrella_no_inventa_regla_de_tema(monkeypatch):
    def boom(s):
        raise KeyError(s)
    monkeypatch.setattr(cfg, "theme_by_slug", boom)
    monkeypatch.setattr(cfg, "load_objective", lambda: {"relevance": {"facets": {}}})
    assert "regla_tema" not in cfg.lens_current("tau_ceti")


def test_lens_delta_no_reporta_cambio_cuando_solo_falta_modelar_la_regla(monkeypatch):
    """El bug exacto: stored la trae, current no la modela ⇒ NO es un cambio del usuario."""
    monkeypatch.setattr(cfg, "theme_by_slug",
                        lambda s: ("T", {"facet": "x", "fundacional_min_citas": 2000}))
    monkeypatch.setattr(cfg, "load_objective", lambda: {"relevance": {"facets": {}}})
    stored = dict(cfg.lens_current("ica"))
    assert cfg.lens_delta(stored, cfg.lens_current("ica")) == []


def test_el_umbral_solo_NO_es_un_cambio_textual():
    """#106: `lens_diff_offline` re-clasifica con la lente GLOBAL, así que sobre un tema de método
    devolvía «saldrían los 17 del tema» —cierto de la lente global, y sin ninguna relación con el
    umbral que se movió—. Atribuir mal es peor que no decir nada (regla de método #4)."""
    assert cfg.lens_textual_changed(["fundacional_min_citas 2000 → 30"]) is False
    assert cfg.lens_textual_changed(["noise_doctypes ['a'] → ['b']"]) is False
    # pero si además cambió algo textual, sí hay que evaluarlo
    assert cfg.lens_textual_changed(["fundacional_min_citas 2000 → 30",
                                     "faceta `rv`: regex cambiada"]) is True
    assert cfg.lens_textual_changed(["`facet` del tema: regex cambiada"]) is True


# ── stdout_tolerante: hueco pre-existente que el gate de mutación destapó ────
def test_stdout_tolerante_reconfigura_los_dos_streams(monkeypatch):
    """La consola no-UTF8 mataba el `--help` de los 11 CLIs con exit 1 — un exit code que miente.
    `print_seguro` no lo tapaba porque argparse escribe directo a `sys.stdout`."""
    vistos = []

    class Fake:
        def reconfigure(self, **kw):
            vistos.append(kw)
    monkeypatch.setattr(cfg.sys, "stdout", Fake())
    monkeypatch.setattr(cfg.sys, "stderr", Fake())
    cfg.stdout_tolerante()
    assert vistos == [{"errors": "replace"}, {"errors": "replace"}]


@pytest.mark.parametrize("exc", [AttributeError, ValueError, OSError])
def test_stdout_tolerante_no_se_cae_con_un_stream_no_reconfigurable(monkeypatch, exc):
    """Bajo pytest los streams están reemplazados: si esto lanzara, tumbaría cada `main()`."""
    class Roto:
        def reconfigure(self, **kw):
            raise exc("no se puede")
    monkeypatch.setattr(cfg.sys, "stdout", Roto())
    monkeypatch.setattr(cfg.sys, "stderr", Roto())
    cfg.stdout_tolerante()          # no lanza


# ══════════════════════════════════════════════════════════════════════════════════════════════
# Ítem 5 (#63) · `find-contradictions` no re-litiga: los `aparente` se PERSISTEN
# ══════════════════════════════════════════════════════════════════════════════════════════════
#
# El fan-out de `find-contradictions` gasta un subagente por par y devuelve tres veredictos. El
# `real` tiene carril: se convierte en `disputes`, queda en la nota y el barrido siguiente lo ve.
# El `aparente` —«distinto régimen, distinta definición, distinta época»— **no tiene ninguno**: el
# skill lo reporta al chat y ahí muere. Consecuencia: cada auditoría vuelve a pagar el mismo par
# para volver a concluir lo mismo, y el motivo por el que la vez pasada no era disputa no lo tiene
# nadie. Es el mismo agujero que #51 cerró para el triage (el juicio de descarte vivía en `build/`,
# gitignored) y que #81 cerró para las fuentes declaradas: los cuatro cuadrantes de la curación
# dejan registro versionado, y éste es el que faltaba del lado de la revisión.
#
# Los tres símbolos son nuevos, así que estos tests mueren hoy con `AttributeError` — incluidos los
# contra-casos, que acá no se pueden separar de la API que los define.

def _no_disputa(bib_a="2018Autor", bib_b="2021Autor", eje="P_rot",
                veredicto="aparente", motivo="distinta época de observación",
                fecha="2026-08-26") -> dict:
    """Una entrada de `no_disputas` con la forma que fija la spec.

    La clave la calcula `par_key`, no el test: si el helper la armara a mano (`f"{a}|{b}|{eje}"`)
    sería un doble con distinto contrato que la función real, y el bug viviría exactamente en esa
    diferencia — la red #3 de `CLAUDE.md`, medida en `refs_of`/`_bare_doi`."""
    return {"par": cfg.par_key(bib_a, bib_b, eje), "bibcodes": [bib_a, bib_b], "eje": eje,
            "veredicto": veredicto, "motivo": motivo, "fecha": fecha}


def test_par_key_es_simetrica_y_distingue_el_eje():
    """La clave del par tiene que ser **simétrica**: el barrido no controla en qué orden le tocan A
    y B —depende de cómo salieron del `glob` de notas—, así que una clave orientada haría que el
    mismo par juzgado al revés no matchee y el fan-out se pague dos veces. Eso convierte a la
    persistencia en decorativa, que es peor que no tenerla: parece que hay red y no la hay.

    Y tiene que **distinguir el eje**: los mismos dos papers pueden estar de acuerdo en `P_rot` y no
    en `K`. Una clave por par de bibcodes silenciaría el segundo desacuerdo con el juicio del
    primero — un falso «ya lo miramos» sobre algo que nadie miró, que es justo el falso limpio que
    D-43 persigue.  @inv INV-125"""
    assert cfg.par_key("2018Autor", "2021Autor", "P_rot") == \
           cfg.par_key("2021Autor", "2018Autor", "P_rot")
    assert cfg.par_key("2018Autor", "2021Autor", "P_rot") != \
           cfg.par_key("2018Autor", "2021Autor", "K")


def test_save_no_disputa_appendea_y_se_consulta_por_la_clave_del_par(toy_vault):
    """Acumulativo como `busquedas` (D-28) y `barridos` (#88): cada par juzgado suma una entrada, no
    pisa la anterior. Y `load_no_disputas` devuelve un **índice por clave** —no una lista— porque el
    consumidor es el filtro del barrido, que pregunta *«¿este par ya se juzgó?»* una vez por par:
    con una lista eso es O(N) dentro de un bucle O(N²) sobre los pares del corpus."""
    cfg.save_no_disputa("test_star", _no_disputa("2018Autor", "2021Autor", "P_rot"))
    cfg.save_no_disputa("test_star", _no_disputa("2018Autor", "2021Autor", "K",
                                                 motivo="distinta definición de K"))
    idx = cfg.load_no_disputas("test_star")
    assert set(idx) == {cfg.par_key("2018Autor", "2021Autor", "P_rot"),
                        cfg.par_key("2018Autor", "2021Autor", "K")}
    guardada = idx[cfg.par_key("2021Autor", "2018Autor", "P_rot")]   # simétrica: se consulta al revés
    assert guardada["motivo"] == "distinta época de observación"
    assert guardada["veredicto"] == "aparente"
    assert sorted(guardada["bibcodes"]) == ["2018Autor", "2021Autor"]


def test_load_no_disputas_sin_registro_es_vacio(toy_vault):
    """Un sujeto que nunca se auditó devuelve `{}` y no revienta: el filtro del barrido corre sobre
    cualquier slug, y la primera auditoría de una entidad es el caso normal, no el borde."""
    assert cfg.load_no_disputas("test_star") == {}


def test_no_disputa_sin_motivo_aborta(toy_vault):
    """Mismo criterio que el `--reason` obligatorio del triage (#51/#111): **en seis meses lo que
    sirve es el motivo, no la categoría**. Un `aparente` sin motivo persiste el veredicto y tira la
    única información que no es regenerable —por qué el desacuerdo no era desacuerdo—, y encima
    bloquea el par para siempre: el barrido lo saltea y ya nadie puede revisar el juicio.

    Peor que no persistirlo, que al menos se vuelve a mirar.  @inv INV-125"""
    with pytest.raises((ValueError, RuntimeError)):
        cfg.save_no_disputa("test_star", _no_disputa(motivo=""))
    assert cfg.load_no_disputas("test_star") == {}, "abortó pero igual escribió"


def test_694_no_disputa_con_motivo_de_plantilla_o_booleano_aborta(toy_vault):
    """#694 — the `motivo` of `no_disputas` goes through `declared_motive` (#545).  @inv INV-167"""
    for falso in ("<motivo>", "true", True):
        with pytest.raises(RuntimeError, match="motivo"):
            cfg.save_no_disputa("test_star", _no_disputa(motivo=falso))
    assert cfg.load_no_disputas("test_star") == {}


def test_un_veredicto_real_no_entra_al_carril_de_no_disputas(toy_vault):
    """`real` tiene otro carril: se convierte en `disputes` de la nota, que es el artefacto que el
    consumidor lee y que el lint vigila. Dejarlo entrar acá lo **entierra**: el barrido siguiente lo
    saltea por «ya juzgado» y la disputa real nunca llega a la bóveda.

    El vocabulario de `veredicto` es cerrado (`aparente` | `no-concluyente`) por el mismo motivo que
    `role` (#73) y `status` (D-37): un valor fuera de la lista deja el campo mudo para su único
    consumidor, y un campo mudo se lee como «no se sabe».  @inv INV-125"""
    with pytest.raises((ValueError, RuntimeError)):
        cfg.save_no_disputa("test_star", _no_disputa(veredicto="real",
                                                     motivo="valores incompatibles"))
    assert cfg.load_no_disputas("test_star") == {}


def test_no_disputa_no_toca_los_otros_carriles_del_registro(toy_vault, monkeypatch):
    """El registro versionado es el **único artefacto no regenerable** de la bóveda (INV-53) y tiene
    dueños distintos por sección: `busquedas` la escribe `query_ads`, `decisiones` el `triage`,
    `barridos` el `--sweep`, `descubrimientos` la cascada. Un `save_` que lea-modifique-escriba mal
    borra el trabajo de otro dueño en silencio — el modo de falla exacto que `save_registro` frena
    cuando el YAML no parsea, acá por la puerta de al lado."""
    monkeypatch.delenv("ALMAGESTO_VIA", raising=False)
    cfg.save_busqueda("test_star", {"fecha": "2026-01-01", "query": "q", "n_total": 1,
                                    "bibcodes": ["2018Autor"]})
    cfg.save_decisiones("test_star", {"2020X": {"decision": "descartado", "motivo": "ruido"}})
    cfg.save_barrido("test_star", {"fecha": "2026-01-02", "n_hits": 0})
    cfg.save_descubrimiento("test_star", {"fecha": "2026-01-03", "cobertura": {}})

    cfg.save_no_disputa("test_star", _no_disputa())

    assert [b["query"] for b in cfg.load_busquedas("test_star")] == ["q"]
    assert cfg.load_decisiones("test_star")["2020X"]["motivo"] == "ruido"
    reg = cfg.load_registro("test_star")
    assert len(reg["barridos"]) == 1 and len(reg["descubrimientos"]) == 1
    assert len(cfg.load_no_disputas("test_star")) == 1


def test_persistir_un_par_no_toca_las_disputes_de_la_nota(toy_vault):
    """Persistir un `aparente` **sólo evita re-juzgarlo**: no borra nada, no reabre nada y no toca
    las `disputes[]` que ya están tagueadas en la ficha. Los dos carriles conviven —el barrido
    excluye los pares ya juzgados *y* los ya tagueados— y son de dueños distintos: `disputes` es
    contenido de la bóveda que el usuario aprobó, `no_disputas` es bitácora de la revisión.

    El assert es sobre los **bytes** de la nota: cualquier reescritura, aunque preserve el YAML,
    es un efecto colateral sobre prosa que alguien verificó (y movería el ancla de D-4)."""
    from conftest import mk_note
    nota = mk_note(toy_vault.STARS, "test_star",
                   {"name": "Estrella Test", "slug": "test_star", "tags": ["star"],
                    "disputes": [{"field": "P_rot",
                                  "posiciones": [{"ref": "2018Autor", "value": 33},
                                                 {"ref": "2021Autor", "value": 11.5}]}]},
                   "# Estrella Test\n\nprosa.\n")
    antes = nota.read_bytes()
    cfg.save_no_disputa("test_star", _no_disputa())
    assert nota.read_bytes() == antes


def test_la_guarda_de_boveda_real_frena_una_escritura(tmp_path, monkeypatch):
    """La red de INV-126, probada contra sí misma: escribir bajo el `vault/` del repo REAL explota.

    Sin un test propio, la guarda es una fixture que nadie sabe si funciona — el mismo defecto que
    venía a cubrir. Se prueba con una ruta **construida**, no escribiendo de verdad: si la guarda
    fallara, este test crearía basura en la bóveda, que es justo lo prohibido.

    @inv INV-126"""
    from pathlib import Path
    from conftest import BovedaRealTocada, _VAULT_REAL
    with pytest.raises(BovedaRealTocada, match="ESCRIBIR en la bóveda real"):
        cfg.write_text_atomic(_VAULT_REAL / "config" / "no-deberia-existir.yaml", "x")
    # y una ruta de fuera de la bóveda sigue funcionando
    destino = tmp_path / "libre.txt"
    cfg.write_text_atomic(destino, "ok")
    assert destino.read_text(encoding="utf-8") == "ok"


def test_save_no_disputa_estampa_la_fecha_si_no_viene(toy_vault):
    """A3 del addendum: `save_no_disputa` estampa `fecha` cuando el llamador no la trae, y respeta la
    suya cuando sí. Es un registro de **juicio**, y el precedente de esa familia (`save_sintesis`,
    `save_extraccion`) la estampa solo — sin fecha, un juicio archivado no se puede pesar después.

    ⚠ Este test existe porque el requisito estaba en el addendum y **ningún test lo verificaba**: un
    requisito que nadie chequea es un deseo, no un contrato.  @inv INV-125"""
    import datetime as _dt
    cfg.save_no_disputa("test_star", {"bibcodes": ["2020A", "2021B"], "eje": "P_rot",
                                      "veredicto": "aparente", "motivo": "distinta época"})
    idx = cfg.load_no_disputas("test_star")
    assert list(idx.values())[0]["fecha"] == _dt.date.today().isoformat()

    cfg.save_no_disputa("test_star", {"bibcodes": ["2020C", "2021D"], "eje": "K",
                                      "veredicto": "aparente", "motivo": "otro régimen",
                                      "fecha": "2020-01-01"})
    prop = cfg.load_no_disputas("test_star")[cfg.par_key("2020C", "2021D", "K")]
    assert prop["fecha"] == "2020-01-01", "la del llamador no se pisa"


def test_re_juzgar_un_par_appendea_y_gana_el_ultimo(toy_vault):
    """A6 del addendum: un par puede volver a juzgarse cuando cambió la evidencia. Se **appendea**
    —el registro es historial, y borrar el juicio viejo perdería por qué se pensó distinto— y la
    consulta devuelve **el último**.

    ⚠ Otro requisito del addendum que no tenía test.  @inv INV-125"""
    for motivo in ("distinta época", "revisado: distinta definición del observable"):
        cfg.save_no_disputa("test_star", {"bibcodes": ["2020A", "2021B"], "eje": "P_rot",
                                          "veredicto": "aparente", "motivo": motivo,
                                          "fecha": "2026-01-01"})
    crudo = cfg.as_list((cfg.load_registro("test_star") or {}).get("no_disputas"))
    assert len(crudo) == 2, "el historial guarda los dos juicios"
    idx = cfg.load_no_disputas("test_star")
    assert len(idx) == 1 and "distinta definición" in list(idx.values())[0]["motivo"], "gana el último"


def test_la_poblacion_del_guard_de_atomicidad_se_DERIVA_no_se_lista():
    """Issue #137 — la red de INV-90 corría sobre una allowlist **escrita a mano** de 9 módulos que
    no incluía `entity.py`, que sí escribe en `vault/` (`stars.yaml`, `themes.yaml`, frontmatter de
    notas). Medido: mutar `entity.py:161` a `path.write_text(...)` dejaba el guard en VERDE.

    El gate medía una lista, no la garantía enunciada — el patrón de la regla de método #2. Y nadie
    mantenía la lista sincronizada, así que la misma falla ya había ocurrido una vez por el otro lado
    (AUD-02, `shutil.copy2`). La población se deriva: **todo módulo de `scripts/` que nombre una ruta
    de `vault/`**, así que un módulo nuevo entra solo.  @inv INV-90"""
    pob = modules_writing_to_vault()
    assert "entity.py" in pob, "el módulo que motivó #137 entra solo"
    assert len(pob) >= 15, "la población es derivada, no una lista corta escrita a mano"
    assert "openalex.py" not in pob, "y no arrastra a los que no tocan la bóveda"


# ── #188 paso 1 · `vistas[]`: la extracción es una lectura CON LENTE ────────────────────────────
#
# La nota de paper es UNA por bibcode y la extracción es una proyección del paper sobre un sujeto
# (el prompt pregunta «¿qué dice este paper SOBRE {name}?», con los grep armados desde los alias de
# ese sujeto). Sin declarar qué lectura se hizo, el silencio de la nota sobre un eje es
# indistinguible de «se miró y no hay nada» — el falso limpio que D-34 persigue en las hipótesis.
#
# Forma dura como `extra_core` (D-58) y por el mismo motivo: `vistas: [eps Eridani]` sería la misma
# conflación reclamo↔lectura con otro nombre. La diferencia con `load_extra_core` es DÓNDE vive el
# dato: `extra_core` está en config y lo lee un script de CLI (aborta); `vistas[]` está en el
# frontmatter de una nota y lo lee el LINT, que tiene que poder REPORTAR la nota rota sin morirse
# en la primera — por eso levanta `VistasError`, no `SystemExit`.

V_OK = [{"sujeto": "eps Eridani", "tipo": "star", "fecha": "2026-08-27",
         "txt": "eps_eridani", "lente": ["discovery", "rv"]}]


def test_load_vistas_forma_canonica(toy_vault):
    """@inv INV-134"""
    assert cfg.load_vistas({"vistas": V_OK}, entry="2000ApJ...544L.145H") == V_OK


def test_vistas_ausente_o_vacia_es_lista_vacia(toy_vault):
    assert cfg.load_vistas({}, entry="X") == []
    assert cfg.load_vistas({"vistas": None}, entry="X") == []
    assert cfg.load_vistas({"vistas": []}, entry="X") == []


def test_vistas_escalar_detectado(toy_vault):
    """El escalar y la lista de strings BLOQUEAN: sin `sujeto`+`tipo` la entrada no dice desde qué
    lente se leyó, que es todo lo que `vistas[]` viene a declarar."""
    with pytest.raises(cfg.VistasError) as exc:
        cfg.load_vistas({"vistas": "eps Eridani"}, entry="2000ApJ...544L.145H")
    assert "vistas" in str(exc.value) and "sujeto:" in str(exc.value)


def test_vistas_lista_de_strings_detectada(toy_vault):
    with pytest.raises(cfg.VistasError) as exc:
        cfg.load_vistas({"vistas": ["eps Eridani", "s_index"]}, entry="X")
    assert "eps Eridani" in str(exc.value)     # el mensaje trae el snippet ya armado


def test_vistas_entrada_no_mapa_detectada(toy_vault):
    with pytest.raises(cfg.VistasError):
        cfg.load_vistas({"vistas": [{"sujeto": "eps Eridani", "tipo": "star"}, "s_index"]},
                        entry="X")


def test_vistas_sin_sujeto_o_sin_tipo_detectada(toy_vault):
    for v in ([{"tipo": "star"}],
              [{"sujeto": "eps Eridani"}],
              [{"sujeto": "  ", "tipo": "star"}],
              [{"sujeto": "eps Eridani", "tipo": ""}]):
        with pytest.raises(cfg.VistasError):
            cfg.load_vistas({"vistas": v}, entry="X")


def test_vistas_tipo_fuera_de_vocabulario_detectado(toy_vault):
    """`tipo` se DECLARA (decisión del usuario, 2026-08-27): es duplicación respecto de
    stars.yaml/themes.yaml y se acepta a cambio de que el lint cace el typo."""
    with pytest.raises(cfg.VistasError) as exc:
        cfg.load_vistas({"vistas": [{"sujeto": "s_index", "tipo": "tema"}]}, entry="X")
    assert "tema" in str(exc.value) and "theme" in str(exc.value)


def test_vistas_error_no_es_system_exit(toy_vault):
    """Contra-caso: el lint recorre TODAS las notas, así que una rota tiene que reportarse, no
    tumbar la corrida. `SystemExit` no hereda de `Exception`: si `VistasError` fuera un exit, el
    `except Exception` de un llamador no lo agarraría y una sola nota mataría el barrido."""
    assert issubclass(cfg.VistasError, Exception)
    assert not issubclass(cfg.VistasError, SystemExit)


def test_vistas_campos_opcionales_no_se_inventan(toy_vault):
    """`fecha`, `txt` y `lente` son opcionales y el loader NO los rellena: la ausencia es «no
    consta» y un `None` inventado se leería igual que un `null` declarado por el migrador."""
    out = cfg.load_vistas({"vistas": [{"sujeto": "eps Eridani", "tipo": "star"}]}, entry="X")
    assert out == [{"sujeto": "eps Eridani", "tipo": "star"}]


def test_vistas_normaliza_sujeto_tipo_y_lente(toy_vault):
    out = cfg.load_vistas({"vistas": [{"sujeto": " eps Eridani ", "tipo": " star ",
                                       "lente": "rv"}]}, entry="X")
    assert out == [{"sujeto": "eps Eridani", "tipo": "star", "lente": ["rv"]}]


def test_vistas_no_muta_el_meta_original(toy_vault):
    meta = {"vistas": [{"sujeto": " eps Eridani ", "tipo": "star"}]}
    cfg.load_vistas(meta, entry="X")
    assert meta["vistas"][0]["sujeto"] == " eps Eridani "


def test_vista_tipos_declarado_una_sola_vez(toy_vault):
    """Mismo criterio que HYP_STATUS tras #175: el vocabulario vive en `lib_config` y lo comparten
    generador y validador. Dos declaraciones es cómo el generador escribe lo que el validador
    bloquea."""
    assert cfg.VISTA_TIPOS == ("star", "theme")


# ── #188 paso 2 · `no_vista`: la escotilla del reclamo que nadie leyó ───────────────────────────
#
# Un paper reclamado por tres sujetos y leído desde uno no es de por sí un defecto: la vista de un
# sujeto que sólo aporta al roll-up es OPCIONAL. Lo que no puede pasar es que sea SILENCIOSA —
# mismo criterio y mismo argumento que `no_sintetizado` (#75) y que el `--reason` del triage: no
# curar en silencio. Por sujeto, porque un paper compartido se saltea por motivos distintos en cada
# uno; el escalar del issue no puede expresar eso.

def test_load_no_vista_forma_canonica(toy_vault):
    nv = [{"sujeto": "s_index", "motivo": "sólo aporta al roll-up de métodos"}]
    assert cfg.load_no_vista({"no_vista": nv}, entry="X") == nv


def test_no_vista_ausente_es_lista_vacia(toy_vault):
    assert cfg.load_no_vista({}, entry="X") == []
    assert cfg.load_no_vista({"no_vista": None}, entry="X") == []


def test_no_vista_escalar_detectado(toy_vault):
    """El `no_vista: <motivo>` suelto que el issue escribe no dice DE QUÉ SUJETO se declara: en un
    paper que tres sujetos reclaman, la escotilla sin sujeto exime a los tres."""
    with pytest.raises(cfg.VistasError) as exc:
        cfg.load_no_vista({"no_vista": "sólo aporta al roll-up"}, entry="X")
    assert "sujeto:" in str(exc.value) and "motivo:" in str(exc.value)


def test_no_vista_sin_motivo_detectado(toy_vault):
    """Motivo obligatorio: sin él la escotilla apaga el hallazgo y no deja nada en su lugar, que es
    exactamente lo que `--reason` existe para impedir."""
    with pytest.raises(cfg.VistasError):
        cfg.load_no_vista({"no_vista": [{"sujeto": "s_index"}]}, entry="X")
    with pytest.raises(cfg.VistasError):
        cfg.load_no_vista({"no_vista": [{"motivo": "m"}]}, entry="X")


def test_545_declared_motive_rechaza_lo_que_no_dice_por_que(toy_vault):
    """#545 — el lector único de motivos: un booleano, un número, el vacío, un «sí» pelado o la
    plantilla `<motivo>` no son motivo; un texto sí, recortado."""
    # @inv INV-167
    for v in (True, False, 1, None, "", "  ", "<motivo>", "true", "Sí", "yes", ["x"]):
        assert cfg.declared_motive(v) == "", v
    assert cfg.declared_motive("  catálogo de datos  ") == "catálogo de datos"
    with pytest.raises(cfg.VistasError):
        cfg.load_no_vista({"no_vista": [{"sujeto": "s", "motivo": "<motivo>"}]}, entry="X")


def test_no_vista_normaliza_y_no_muta(toy_vault):
    meta = {"no_vista": [{"sujeto": " s_index ", "motivo": " roll-up "}]}
    assert cfg.load_no_vista(meta, entry="X") == [{"sujeto": "s_index", "motivo": "roll-up"}]
    assert meta["no_vista"][0]["sujeto"] == " s_index "


# ── #433 · `segunda_mano_revisada`: la escotilla del NO del detector de segunda mano ────────────

def test_load_reviewed_second_hand_forma_canonica_y_no_muta(toy_vault):
    r = [{"ref": " 2010A....2A ", "que": " m_V ", "motivo": " coincidencia numérica "}]
    meta = {"segunda_mano_revisada": r}
    assert cfg.load_reviewed_second_hand(meta, entry="X") == [
        {"ref": "2010A....2A", "que": "m_V", "motivo": "coincidencia numérica"}]
    assert meta["segunda_mano_revisada"][0]["que"] == " m_V ", "no muta el frontmatter del llamador"
    assert cfg.load_reviewed_second_hand({}, entry="X") == []
    assert cfg.load_reviewed_second_hand({"segunda_mano_revisada": None}, entry="X") == []


def test_reviewed_second_hand_sin_motivo_o_sin_par_detectado(toy_vault):
    """Forma dura como `extra_core` (D-58): el escalar y la lista de strings abortan. Sin `ref`/`que`
    la escotilla no dice QUÉ cruce se revisó —apagaría todos los de la nota, que es el `noqa` de
    archivo que `no_vista` evitó pidiendo el sujeto— y sin `motivo` no dice si alguien lo miró.

    Es el test que rompe `_reviewed_second_hand_error`: los otros cuatro de INV-142 prueban los
    loaders y el helper del mensaje pasaba por otro camino (#489).  @inv INV-142"""
    # ⚠ el `3` no es decorativo: es el único valor que distingue la cláusula «no es una lista» de
    # la otra mitad del `or` —sobre un string, `any(… for x in v)` recorre los caracteres y también
    # aborta— y sin él la guarda sobrevive a la mutación (#393).
    for malo in ("es una coincidencia", 3, ["2010A....2A"], [{"ref": "b", "que": "m_V"}],
                 [{"ref": "b", "motivo": "m"}], [{"que": "m_V", "motivo": "m"}]):
        with pytest.raises(cfg.VistasError) as exc:
            cfg.load_reviewed_second_hand({"segunda_mano_revisada": malo}, entry="X")
        assert "segunda_mano_revisada" in str(exc.value)
    assert "ref:" in str(exc.value) and "motivo:" in str(exc.value), "la forma canónica, pegable"


def test_reviewed_second_hand_matchea_el_QUE_TRUNCADO_del_reporte(toy_vault):
    """⛔ El hallazgo del lint trunca el `qué` (`_q[:80]`), y la forma canónica de firmar es pegar lo
    que el reporte dice. Comparando exacto, el modo normal de escribir la escotilla produciría un
    no-op silencioso — el defecto de #256 (un campo parseado y consumido por nadie)."""
    d = [{"ref": "2010A....2A", "que": "m_V de la compilación…", "motivo": "coincidencia"}]
    assert cfg.reviewed_second_hand(d, "2010A....2A", "m_V  de la  compilación de PASTEL") \
        == "coincidencia", "prefijo con el `…` del corte + whitespace colapsado + casefold"
    assert cfg.reviewed_second_hand(d, "2010A....2A", "otra cosa") is None
    assert cfg.reviewed_second_hand(d, "2011B....3B", "m_V de la compilación") is None, \
        "el `ref` es parte de la identidad: otra fuente es otro cruce"
    assert cfg.reviewed_second_hand([], "2010A....2A", "m_V") is None
    assert cfg.reviewed_second_hand([{"ref": "2010A....2A", "que": "", "motivo": "m"}],
                                    "2010A....2A", "m_V") is None, \
        "un `que` vacío no matchea TODO: sería el noqa de nota entera"


def test_481_la_fecha_de_una_vista_se_lee_como_STR_aunque_venga_sin_comillas():
    """#481 — YAML parsea `fecha: 2026-08-30` como `date`; medido, 1 de 336 vistas de una bóveda
    real, invisible para toda comparación con la str que escribe el cosechador (D-49). Un solo
    normalizador, para el lector y para el escritor; y no muta la entrada."""
    import datetime as _d
    v = {"sujeto": "S", "tipo": "star", "fecha": _d.date(2026, 8, 30),
         "previa": {"fecha": _d.date(2026, 8, 1), "fuente": "abstract"}}
    out = cfg.vista_fecha_str(v)
    assert out["fecha"] == "2026-08-30" and out["previa"]["fecha"] == "2026-08-01"
    assert isinstance(v["fecha"], _d.date) and isinstance(v["previa"]["fecha"], _d.date), "no muta"
    assert cfg.vista_fecha_str({"fecha": "2026-08-30"}) == {"fecha": "2026-08-30"}, "la str queda igual"
    vistas = cfg.load_vistas({"vistas": [v]})
    assert vistas[0]["fecha"] == "2026-08-30" and vistas[0]["previa"]["fecha"] == "2026-08-01"


def test_608_el_prefijo_sin_el_corte_del_reporte_NO_matchea():
    """#608 · AUD-604 — un `que` corto sin el `…` del corte callaba toda fila del `ref` que empezara
    igual y nunca salía huérfano. Prefijo sólo con el `…` (#481); si no, igualdad normalizada."""
    d = [{"ref": "2010A....2A", "que": "P", "motivo": "m"}]
    assert cfg.reviewed_second_hand(d, "2010A....2A", "P orbital del planeta b") is None
    assert cfg.reviewed_second_hand(d, "2010A....2A", " p ") == "m", "igualdad normalizada"
    assert cfg.signed_text_matches("P orbital…", "P  orbital del planeta b")
    assert not cfg.signed_text_matches("…", "cualquier cosa"), "el `…` solo no es un prefijo"
    assert not cfg.signed_text_matches("", "")
    viejo = "x" * cfg.LEGACY_CUT
    assert cfg.signed_text_matches(viejo, viejo + " y la cola"), "el corte pre-#481 sigue firmando"
    assert not cfg.signed_text_matches(viejo[:-1], viejo + " y la cola")


def test_481_la_firma_pegada_con_el_puntos_suspensivos_del_reporte_matchea():
    """#481 — el reporte corta en borde de palabra y deja `…`; pegarlo tal cual tiene que seguir
    siendo la forma canónica de firmar (#433), o la escotilla es un no-op silencioso (#256)."""
    d = [{"ref": "2010A....2A", "que": "m_V de la compilación…", "motivo": "coincidencia"}]
    assert cfg.reviewed_second_hand(d, "2010A....2A", "m_V de la compilación de PASTEL") == "coincidencia"


def test_fuente_de_una_vista_es_vocabulario_cerrado():
    """#207 — opcional (ausente = no consta, como `fecha`) pero cerrada cuando está: un typo la
    dejaría muda justo para la pregunta que existe para contestar."""
    #  @inv INV-138
    ok = cfg.load_vistas({"vistas": [{"sujeto": "tau Cet", "tipo": "star", "fuente": "abstract"}]})
    assert ok[0]["fuente"] == "abstract"
    assert cfg.load_vistas({"vistas": [{"sujeto": "tau Cet", "tipo": "star"}]})[0].get("fuente") is None
    with pytest.raises(cfg.VistasError, match="fuente"):
        cfg.load_vistas({"vistas": [{"sujeto": "tau Cet", "tipo": "star", "fuente": "pdftotext"}]})


@pytest.mark.parametrize("bloque, tipo", [
    ("- a\n- b", "list"), ("una frase suelta", "str"), ("42", "int"), ("2026-01-01", "date"),
])
def test_split_fm_honra_su_firma_con_yaml_valido_no_mapa(bloque, tipo):
    """`split_fm` firma `-> dict` y promete «dict vacío si no hay o no parsea», pero un YAML
    **válido y no-mapa** volvía tal cual y reventaba a los 22 llamadores. Medido el 2026-08-28: una
    sola nota así tumbaba `lint.main()` entero con `AttributeError`, **sin reporte, sin nombre de
    archivo y sin escribir ningún output** — con un wikilink roto sembrado que nunca se reportó.
    `isinstance`, no `or {}`: un escalar truthy no cae en el `or`.  @inv INV-36"""
    assert cfg.split_fm(f"---\n{bloque}\n---\ncuerpo\n") == {}


@pytest.mark.parametrize("prefijo", ["", "﻿"])
def test_un_BOM_no_vuelve_invisible_el_frontmatter(prefijo):
    """U+FEFF al principio —lo escribe cualquier editor de Windows sin avisar— rompía el ancla
    `matches[0].start() != 0`: `frontmatter_span` devolvía `None`, `split_fm` `{}`, y `lint.fm_error`
    tampoco lo veía (chequea `startswith("---")`). La nota evadía **todos** los chequeos de su tipo
    —incluido `retracted`— sin una línea de reporte.  @inv INV-36"""
    fm = cfg.split_fm(f"{prefijo}---\nname: X\nretracted: true\n---\ncuerpo\n")
    assert fm == {"name": "X", "retracted": True}


# ── AUD-142/144/163: la lente, con la misma regla en todos lados ─────────────

def test_gate2_threshold_es_una_sola_regla():
    """AUD-142 — tres llamadores implementaban esto con tres contratos: `classify_theme` y
    `puertas_abiertas` con `isinstance(int)`, `puerta2_cruces` con `(int, float)`.

    Un `30000.0` —o el mucho más probable `"30000"` entre comillas en un YAML editado a mano—
    cerraba la puerta 2 para el clasificador y la dejaba abierta para el detector de drift, y el
    motivo que el clasificador publicaba decía «el tema no declara `fundacional_min_citas`», que es
    FALSO: lo declara. Un motivo equivocado es peor que ninguno — manda a agregar lo que ya está.
    @inv INV-141"""
    assert cfg.gate2_threshold({}) == (None, None)                  # ausente: legítimo (D-26)
    assert cfg.gate2_threshold({"fundacional_min_citas": 30000}) == (30000, None)
    assert cfg.gate2_threshold({"fundacional_min_citas": 30000.0}) == (30000, None)
    assert cfg.gate2_threshold({"fundacional_min_citas": 0}) == (0, None)   # umbral 0 es una decisión
    for malo in ("30000", 30.5, [30], {"a": 1}):
        umbral, motivo = cfg.gate2_threshold({"fundacional_min_citas": malo})
        assert umbral is None and motivo, malo
    # un bool ES un int en Python: `fundacional_min_citas: yes` valdría umbral 1
    assert cfg.gate2_threshold({"fundacional_min_citas": True}) == (None, cfg.gate2_threshold(
        {"fundacional_min_citas": True})[1])
    assert "booleano" in cfg.gate2_threshold({"fundacional_min_citas": True})[1]


def test_lens_diff_offline_respeta_el_extra_core_de_un_TEMA(toy_vault, monkeypatch):
    """AUD-144 — sólo miraba `star_by_slug`, así que en un tema el `extra_core` no se excluía y el
    diff proponía «saldría» para siempre lo que el usuario ya metió a mano.

    Y los temas son justo donde `extra_core` se usa más: en off-ADS y en la mitad ADS de un tema
    mixto es la vía normal de entrada. Una categoría que repite lo ya resuelto se deja de mirar."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"slug": "ica", "concept": "ICA",
                                         "extra_core": [{"bibcode": "1994Comon", "via": "usuario",
                                                         "fecha": "2026-08-28", "motivo": "canon"}]}})
    mk_note(cfg.PAPERS, "1994Comon", {"bibcode": "1994Comon", "tags": ["paper"],
                                      "thesis_links": ["ICA"],
                                      "title": "nada que la lente matchee"}, "cuerpo\n")
    salen, _sin = cfg.lens_diff_offline("ica")
    assert salen == [], "el `extra_core` de un tema es core por decisión del usuario"


def test_una_faceta_que_no_compila_se_DICE(capsys):
    """AUD-163 — era un `continue` mudo, y «no compila» se contaba igual que «no matchea»: el diff
    devolvía un veredicto sobre una faceta que nadie evaluó. No revienta (la lente GUARDADA puede
    traer facetas viejas y el chequeo no puede volverse un falso rojo), pero lo dice."""
    cfg._FACETAS_ROTAS.clear()
    lente = {"facets": {"rota": "(sin cerrar", "ok": "radial velocity"}, "min_facets": 1}
    assert cfg.lens_core_text(lente, "radial velocity study") is True
    assert "no compila" in capsys.readouterr().err


def test_no_se_propaga_un_PDF_truncado_entre_slugs(toy_vault, capsys):
    """AUD-161 — el reuso D-18 copiaba lo que hubiera bajo el otro slug **sin mirarlo**.

    Un PDF truncado por un corte —el caso exacto que `--force` existe para reparar— se propagaba al
    slug nuevo y encima lo sacaba de `pendientes`: el paper quedaba «bajado» con un archivo que no
    se puede abrir, y la verdad de disco, que es la regla del framework acá, pasaba a mentir en dos
    lugares en vez de uno."""
    stem = "2020aaaA...1..1A"
    (cfg.PDFS / "otro").mkdir(parents=True, exist_ok=True)
    roto = cfg.PDFS / "otro" / f"{stem}.pdf"
    roto.write_bytes(b"<html>404 not found")
    assert cfg.artefacto_en_otro_slug(cfg.PDFS, "test_star", stem, ".pdf") is None
    assert "no empieza con `%PDF`" in capsys.readouterr().err

    roto.write_bytes(b"%PDF-1.4\n...")
    assert cfg.artefacto_en_otro_slug(cfg.PDFS, "test_star", stem, ".pdf") == roto
    # el `.txt` NO se valida por magic: es texto, y su legibilidad la mide `is_legible`
    (cfg.FULLTEXT / "otro").mkdir(parents=True, exist_ok=True)
    txt = cfg.FULLTEXT / "otro" / f"{stem}.txt"
    txt.write_text("prosa", encoding="utf-8")
    assert cfg.artefacto_en_otro_slug(cfg.FULLTEXT, "test_star", stem, ".txt") == txt


def test_la_marca_de_arxiv_se_busca_por_PAGINA_no_por_tope_de_chars():
    """AUD-164 / INV-29 — la marca va en el margen y `pdftotext` la emite donde caiga dentro de la
    página; una primera página a dos columnas pasa holgadamente los 4000 caracteres.

    Con el corte fijo, un **preprint** quedaba clasificado `publisher`, que es justo la distinción
    que #57 existe para hacer: con `eprint` una discrepancia numérica es candidata a diferencia de
    versión y no a error de la ficha. El alcance sigue acotado a dos páginas, y eso también importa:
    leer el paper entero traería los `arXiv:` de la BIBLIOGRAFÍA, que son de otros trabajos."""
    relleno = "x" * 6000
    assert cfg.arxiv_stamp(relleno + " arXiv:2101.00001v2 [astro-ph.SR] 5 Jan 2021 " + "y" * 100) == "v2"
    # dos páginas alcanzan; la tercera (donde suele empezar la bibliografía) ya no cuenta
    assert cfg.arxiv_stamp("p1\f" + relleno + "\fp3 arXiv:2101.00001v2 [astro-ph.SR] 5 Jan 2021") is None
    # y el piso de 4000 sigue cubriendo el `.txt` sin saltos de página
    assert cfg.arxiv_stamp("arXiv:2101.00001 [astro-ph.SR] 5 Jan 2021") == ""
    assert cfg.arxiv_stamp("un paper cualquiera sin marca") is None


def test_reattach_yaml_comments_devuelve_la_curacion_a_su_lugar():
    """AUD-169 / INV-139 — `yaml.safe_dump` tira TODOS los comentarios, y el framework instruye
    editar estos archivos a mano: esos comentarios son curación que nadie puede reconstruir.

    Se restauran las dos formas que la gente escribe —el bloque de arriba, re-anclado a su clave, y
    el comentario al final de la línea— y lo que no se pudo re-anclar vuelve como huérfano, nunca en
    silencio: ése es el punto."""
    original = ("# curado a mano el 2026-08-01\n"
                "bibcode: 2020X\n"
                "teff_K: 5344  # SIMBAD, no NEA\n"
                "# el P_rot lo puso el usuario\n"
                "P_rot_days: 34\n")
    nuevo = "otra: 1\nbibcode: 2020X\nteff_K: 5344\n"        # `P_rot_days` ya no está
    head, huerfanos = cfg.reattach_yaml_comments(original, nuevo)
    assert "# curado a mano el 2026-08-01\nbibcode: 2020X" in head
    assert "teff_K: 5344  # SIMBAD, no NEA" in head
    assert huerfanos == ["# el P_rot lo puso el usuario"], "lo no re-anclable se NOMBRA"
    # un `#` dentro de un escalar entrecomillado es contenido, no comentario
    h2, _ = cfg.reattach_yaml_comments('title: "un # adentro"\n', 'title: "un # adentro"\n')
    assert h2.strip() == 'title: "un # adentro"'


def test_par_key_no_colisiona_por_el_separador(toy_vault):
    """AUD-180 / INV-125 — el `eje` es texto libre, así que un `::` adentro corría el separador y
    dos pares distintos colapsaban en la misma clave: el falso «ya lo miramos» que el propio
    docstring de `par_key` dice evitar, por la puerta del formato en vez de por la del eje."""
    assert cfg.par_key("A", "B", "x::y") != cfg.par_key("A", "B::x", "y")
    assert cfg.par_key("A", "B", "eje") == cfg.par_key("B", "A", "eje")   # sigue siendo simétrica
    assert cfg.par_key("A", "B", "P_rot") != cfg.par_key("A", "B", "K")   # y sigue distinguiendo el eje


def test_no_disputas_con_forma_invalida_se_DICE(toy_vault, capsys):
    """AUD-180 — era un `continue` mudo. El registro se edita a mano, así que una entrada rota es
    alcanzable, y descartarla en silencio deja el par fuera del índice: el barrido lo vuelve a
    proponer **sin el motivo** por el que alguien ya lo había juzgado no-disputa."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    cfg.save_registro("s", {"slug": "s", "no_disputas": [
        "2019A vs 2020B",                                   # no es un mapa
        {"motivo": "distinto régimen"},                     # sin bibcodes ni par
        {"bibcodes": ["2019A", "2020B"], "eje": "K", "motivo": "ok"},
    ]})
    idx = cfg.load_no_disputas("s")
    assert list(idx) == [cfg.par_key("2019A", "2020B", "K")]
    assert "2 entrada(s) de `no_disputas`" in capsys.readouterr().err


def test_save_registro_no_pisa_un_registro_en_otra_codificacion(toy_vault):
    """AUD-192 / INV-25 — `UnicodeDecodeError` faltaba en la guarda, y es el caso NATURAL: `motivo:`
    lleva prosa acentuada, así que un registro en latin-1 es alcanzable (`load_registro` ya lo
    lista desde AUD-41).

    Sin él la excepción subía sin traducir, y esta guarda existe justamente para NO pisar a ciegas
    lo único no regenerable de la bóveda. `UnicodeDecodeError` es subclase de `ValueError`, no de
    `OSError`, así que el `except` viejo no la agarraba."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    original = "decisiones:\n  2020Foo:\n    motivo: revisión metodológica\n".encode("latin-1")
    cfg.registro_path("test_star").write_bytes(original)
    with pytest.raises(RuntimeError, match="no lo piso a ciegas"):
        cfg.save_registro("test_star", {"slug": "test_star"})
    assert cfg.registro_path("test_star").read_bytes() == original


def test_las_traducciones_son_secciones_estampadas():
    """#214 — el nombre en `SECCIONES_ESTAMPADAS` va COMPLETO. Con `## Traducción` pelado, el
    sufijo del encabezado real (« del abstract») empieza con letra y la regla de sufijo de INV-98
    lo rechaza: las traducciones NO quedaban exentas para `_es_estampada`/`solo_prosa`, mientras el
    `startswith` pelado de `lib_blocks` (la regla vieja) sí las eximía. Dos copias de la misma
    regla con semánticas opuestas, o sea cada consumidor con un conjunto distinto."""
    assert cfg.is_stamped_section("## Traducción del abstract")
    assert cfg.is_stamped_section("## Traducción de las conclusiones")
    assert cfg.is_stamped_section("## Abstract")
    # y la regla de sufijo sigue en pie: una sección PROPIA con nombre parecido no se exime
    assert not cfg.is_stamped_section("## Papers relevantes para el método")
    assert not cfg.is_stamped_section("## Vista — tau Cet")


def test_solo_prosa_saca_la_traduccion():
    """#214 — consecuencia medible: `solo_prosa` es lo que alimenta al gate R-1 (¿la nota tiene
    citas en prosa?), así que una traducción contada como prosa mueve un chequeo de cierre."""
    cuerpo = ("## Síntesis\nprosa real\n\n"
              "## Traducción del abstract\nAdemás, nuestro código usa entropía máxima.\n")
    assert "prosa real" in cfg.solo_prosa(cuerpo)
    assert "nuestro código" not in cfg.solo_prosa(cuerpo)


# ── #260 · el encabezado pegado a una fila de tabla ──────────────────────────────────────────────


def test_headings_glued_to_table_caza_el_encabezado_sin_linea_en_blanco():
    """#260 — hermano de `table_shape_issues`: otro mecanismo, la misma doctrina.

    GFM corta la tabla en el encabezado y Obsidian lo muestra bien, así que esto es invisible donde
    la bóveda se lee normalmente. Python-Markdown + `tables` —MkDocs y media cadena de export— lo
    absorbe **como una fila más**, y el `##` desaparece del outline con la población que D-10/INV-81
    obligan a publicar en el título."""
    body = ("| Letra | P |\n|---|---|\n| b | 4.3 |\n"
            "## Papers (49 · 28 sintetizados en esta ficha)\n\n| Bibcode |\n|---|\n| x |\n")
    assert cfg.headings_glued_to_table(body) == [
        (4, "## Papers (49 · 28 sintetizados en esta ficha)")]


def test_headings_glued_to_table_no_grita_por_el_encabezado_bien_separado():
    """El caso normal es gratis: con la línea en blanco no hay hallazgo."""
    body = ("| Letra | P |\n|---|---|\n| b | 4.3 |\n\n## Papers\n\n| Bibcode |\n|---|\n| x |\n")
    assert cfg.headings_glued_to_table(body) == []


def test_headings_glued_to_table_ignora_lo_que_no_es_fila_de_tabla():
    """Sólo cuenta una **fila de tabla** como línea previa (#260).

    Un `##` pegado a un párrafo o a un cierre de fence es feo y parsea como encabezado en todos
    lados; reportarlo sería ruido, y una categoría de alta señal que grita en falso se deja de
    mirar. Medido: `index.md` tiene tres `##` pegados a un ``` y ninguno se degrada."""
    assert cfg.headings_glued_to_table("prosa cualquiera\n## Papers\n") == []
    assert cfg.headings_glued_to_table("```\n## Papers\n") == []
    # Las dos mitades de «es una fila», cada una aislada: sin esto la mutación por cláusula
    # sobrevive, porque el caso de arriba falla las dos a la vez y no distingue cuál manda (#204).
    assert cfg.headings_glued_to_table("| celda sin cerrar\n## Papers\n") == [], \
        "arranca con `|` pero no termina: no es una fila de tabla"
    assert cfg.headings_glued_to_table("una tubería al final |\n## Papers\n") == [], \
        "termina en `|` pero no arranca: no es una fila de tabla"


def test_headings_glued_to_table_no_mira_atras_de_la_primera_linea():
    """El `##` en la línea 0 no tiene línea previa: sin la guarda, `lines[-1]` mira **el final del
    archivo** y puede reportar un hallazgo inventado sobre una nota que arranca con un encabezado."""
    assert cfg.headings_glued_to_table("## Papers\n\ntexto\n\n| a |\n|---|\n| b |") == []


# ── #275 · el comparador de citas: guión de corte y de-entrelazado por canaleta ──────────────────

def test_el_guion_de_corte_no_rompe_una_cita_con_guion_real():
    """#275 — la fuente trae `p-\\nmode` (guión de corte de `pdftotext`) y la nota cita `p-mode`.

    Sin borrar el guión de los DOS lados, la fuente queda `pmode` y la cita `p-mode`: toda cita con
    un guión real fallaba contra una fuente donde ese guión cayó en un fin de línea."""
    src = cfg.normalize_source_text("not related to the onset of p-\nmode oscillations.")
    assert cfg.quote_found("not related to the onset of p-mode oscillations", src)


def test_de_hifenado_sigue_uniendo_la_palabra_partida():
    """⛔ El ORDEN de las dos operaciones: si el `-` se borra ANTES del join, `inde-\\npendent` da
    `inde pendent` y el defecto se invierte."""
    src = cfg.normalize_source_text("inde-\npendent component analysis of the data")
    assert cfg.quote_found("independent component analysis of the data", src)


def test_el_guion_de_corte_absorbe_la_SANGRIA_de_la_continuacion():
    """#336 — en un `.txt` de `pdftotext -layout` la continuación viene INDENTADA (es la columna
    física), así que `homoscedas-\\n     tic` quedaba `homoscedas tic`: la palabra partida no se unía
    y toda cita que la contenga fallaba contra su propia fuente. Medido: **141 de 155** `.txt` de una
    bóveda real, **4232** ocurrencias."""
    src = cfg.normalize_source_text("the model is homoscedas-\n     tic and the noise is white")
    assert cfg.quote_found("the model is homoscedastic and the noise is white", src)


def test_una_cita_sin_ningun_fragmento_util_NO_cuenta_como_encontrada():
    """⛔ La dirección peligrosa de `quote_found`: si todos los fragmentos caen por debajo de
    `QUOTE_FRAG_MIN`, `all(...)` sobre la lista vacía es `True` y la cita pasaría como verbatim
    contra **cualquier** fuente. La guarda `frags and …` es la que lo impide, y sin test no se
    distingue de no tenerla."""
    src = cfg.normalize_source_text("el paper habla de una cosa completamente distinta")
    assert not cfg.quote_found("A … B", src)


def test_el_texto_FUENTE_no_pierde_lo_que_haya_entre_dos_signos_de_peso():
    """#336 — borrar el span `$…$` es correcto sobre la CITA (la nota re-marcó una fórmula que el
    `.txt` no puede tener igual, #287/#326) y no sobre la FUENTE: ahí los `$` son caracteres del
    documento —el copyright de Elsevier trae uno— y borrar entre dos se come el texto del medio.
    Medido: **10 de 155** `.txt` pierden texto, los tres peores el 37,9 %, 26,1 % y 22,5 %
    de una columna."""
    src = cfg.normalize_source_text(
        "0925-2312/98/$ - see front matter. The mixing matrix is estimated from the data, "
        "and the residual cost is $ 0.02 at convergence.")
    assert cfg.quote_found("The mixing matrix is estimated from the data", src)


_DOS_COLUMNAS = "\n".join([
    "We validated the fidelity of the shift by computing              The Whittle approximation applies only in the",
    "heliocentric velocities. We find that the temporal               case of noise-free models. In this work, by",
    "variance of the residual ACF is between 2.5 and 4.5              contrast, we take additive noise into account",
])
# vive entera en la columna 1, partida en tres líneas físicas
_CITA_COL1 = "the temporal variance of the residual ACF is between 2.5 and 4.5"
# frase que el paper NUNCA escribió: cruza la canaleta (fin col.1 + arranque col.2)
_EMPALME = "between 2.5 and 4.5 contrast, we take additive noise"


def test_deinterleave_columns_separa_las_dos_columnas():
    """`pdftotext -layout` conserva la página física: cada línea lleva col.1, la canaleta y col.2."""
    cols = cfg.deinterleave_columns(_DOS_COLUMNAS)
    assert len(cols) == 2
    assert "The Whittle" not in cols[0] and "The Whittle" in cols[1]


def test_deinterleave_de_una_columna_devuelve_un_solo_stream():
    """Un `.txt` de una columna da exactamente un stream: el llamador no ramifica por maqueta —que
    es el punto, porque si el PDF es a dos columnas no lo declara nadie."""
    assert cfg.deinterleave_columns("una linea sin canaleta\notra linea igual") == \
        ["una linea sin canaleta\notra linea igual"]


def test_source_texts_encuentra_la_cita_partida_en_tres_lineas_de_la_columna_1():
    """El texto plano **interleava** las dos columnas, así que ninguna cita de más de una línea
    física se encuentra. Buscando por columna, sí."""
    assert any(cfg.quote_found(_CITA_COL1, s) for s in cfg.source_texts(_DOS_COLUMNAS))
    assert not cfg.quote_found(_CITA_COL1, cfg.normalize_source_text(_DOS_COLUMNAS)), \
        "si el texto plano ya la encontrara, este test no probaría nada"


def test_source_texts_NO_valida_el_empalme_por_la_canaleta():
    """⛔ La dirección peligrosa (pineada desde #46): el texto plano contiene el empalme
    columna1→columna2, o sea una frase que no escribió nadie. Buscar ahí «por las dudas» la haría
    pasar como verbatim."""
    assert not any(cfg.quote_found(_EMPALME, s) for s in cfg.source_texts(_DOS_COLUMNAS))


# ── #332 · la canaleta es de la PÁGINA, no de cada línea ────────────────────────────────────────

# Página de dos columnas donde la canaleta se ANGOSTA en una línea (7 espacios: la columna
# izquierda casi llega al borde) y se ENSANCHA en otra. Renglón a renglón eso corre el índice de
# columna, así que la oración de la derecha —una sola, continua, partida en cuatro renglones
# físicos— cae en lecturas distintas. Es la forma exacta del caso medido en #332 sobre
# `1994SigPr..36..287C` (p. 296).
_PAGINA_CANALETA_IRREGULAR = "\n".join([
    "3. Optimization criteria                                    16 fails to separate them (this is the",
    "H(p) = - I(p),          where y = Q x.    (3.1)             same behaviour as for Gaussian compo-",
    "In practice the densities are not known, so that the        nents). However, as in Theorem 11, at",
    "criterion cannot be directly utilized. The aim of this      most one source component is allowed",
    "section is to express the contrast as a function of         to have a null cumulant.",
])
_ORACION_COL2 = ("same behaviour as for Gaussian components). However, as in Theorem 11, at most "
                 "one source component is allowed to have a null cumulant.")


def test_source_texts_da_UNA_lectura_POR_COLUMNA_FISICA():
    """#332 — una página impresa tiene una o dos columnas. Medido sobre una bóveda real: **148 de
    155** `.txt` devolvían más de dos lecturas, hasta **19**; con 19 lecturas sobre un paper de dos
    columnas, qué cita sobrevive es un accidente del corte."""
    assert len(cfg.source_texts(_PAGINA_CANALETA_IRREGULAR)) == 2


_PAGINA_CON_TITULO_Y_LINEA_CORTA = "\n".join([
    'THEOREM 14. For a standardized scalar variable Z, the negentropy is approximated by',
    'We start with the Edgeworth expansion of a         and the calculus of the mutual information',
    'density. A central limit theorem says that         of a standardized vector needs not only',
    'if z is a sum of m independent variables,          the marginal negentropy of each component',
    'then the cumulant of z is of order two.            but also the joint negentropy of it.',
    'Q.E.D.',
])


def test_la_linea_a_todo_ancho_no_se_corta_por_el_borde_de_la_pagina():
    """#332 — un enunciado, un título o un epígrafe cruza la página entera: en el borde de columna
    lleva TEXTO, no espacios. Cortarlo ahí partiría en dos una frase que la fuente escribió
    seguida; queda entero del lado izquierdo, que es donde vive el flujo que lo rodea."""
    titulo = "standardized scalar variable Z, the negentropy is approximated by"
    lecturas = cfg.source_texts(_PAGINA_CON_TITULO_Y_LINEA_CORTA)
    assert cfg.quote_found(titulo, lecturas[0])


def test_la_linea_mas_corta_que_el_borde_queda_entera_a_la_izquierda():
    """#332 — el último renglón de un párrafo no llega al borde de columna. No tiene mitad derecha:
    va entero a la izquierda (y leer más allá de su largo sería leer otra línea)."""
    lecturas = cfg.source_texts(_PAGINA_CON_TITULO_Y_LINEA_CORTA)
    assert "q.e.d." in lecturas[0]


def test_source_texts_deduplica_dos_lecturas_identicas():
    """El contrato dice «deduplicated»: dos columnas que normalizan igual son UNA lectura, o el
    llamador paga dos veces el mismo `quote_found` y cualquier conteo de lecturas miente."""
    assert len(cfg.source_texts("una frase repetida a los dos lados        "
                                "una frase repetida a los dos lados")) == 1


def test_source_texts_sigue_sin_validar_el_empalme_con_canaleta_irregular():
    """⛔ La dirección peligrosa de #46/#275 no se afloja para arreglar #332: el empalme
    columna1→columna2 sigue siendo una frase que no escribió nadie."""
    empalme = "the contrast as a function of to have a null cumulant"
    assert not any(cfg.quote_found(empalme, s)
                   for s in cfg.source_texts(_PAGINA_CANALETA_IRREGULAR))


# ── #270 · los ejes que una vista contesta ──────────────────────────────────────────────────────

_VISTA_EJES = """## Vista — tau Cet (2026-08-30)

**Ejes:**

- **rv:** una medición
- **activity:** otra

**Aporte:** algo

- **Hueco:** falta el PDF
"""


def test_view_axes_lee_los_bullets_del_bloque_de_ejes():
    assert cfg.view_axes(_VISTA_EJES) == {("tau Cet", ""): {"rv", "activity"}}


def test_view_axes_no_cuenta_los_bullets_de_fuera_del_bloque():
    """⛔ `- **Aporte:**` y `- **Hueco:**` no son ejes: una regex de bullets en negrita a secas los
    contaría y taparía justo el hueco que el detector de #270 busca."""
    assert "Hueco" not in cfg.view_axes(_VISTA_EJES)[("tau Cet", "")]


def test_el_bloque_de_ejes_CORTA_en_la_linea_en_blanco():
    """La mitad que `_VISTA_EJES` no distingue: ahí lo que sigue al blanco es prosa (`**Aporte:**`),
    que corta por ser no-bullet. Un BULLET después del blanco —`- **Hueco:**`, la forma real de una
    vista— sólo queda afuera porque el blanco ya cerró el bloque; sin eso entraba al conjunto de
    ejes y tapaba el hueco que el detector busca."""
    texto = "## Vista — X\n\n**Ejes:**\n\n- **rv:** una medición\n\n- **Hueco:** falta el PDF\n"
    assert cfg.view_axes(texto) == {("X", ""): {"rv"}}


def test_el_bloque_de_ejes_no_arranca_despues_de_prosa():
    """El simétrico: los blancos INICIALES se saltean (el escritor deja uno), pero una línea con
    texto antes del primer bullet cierra el bloque ahí — si no, cualquier bullet de más abajo se
    leería como eje de una sección que no los declaró."""
    texto = "## Vista — X\n\n**Ejes:**\n\ntexto suelto\n- **rv:** una medición\n"
    assert cfg.view_axes(texto) == {}


def test_view_axes_lee_cada_LENTE_por_separado():
    """#395c — la clave es el par `(sujeto, énfasis)`. Antes se tomaba el PRIMER `**Ejes:**` de la
    sección y se indexaba por sujeto, así que la segunda lectura del mismo sujeto (#239) se
    comparaba contra los ejes de la primera: medido, 13 vistas reportadas como «no contesta NINGUNO
    de sus 7 ejes» con los siete contestados ahí mismo, en su `### Lente — …`."""
    texto = ("## Vista — tau Cet\n\n**Ejes:**\n\n- **rv:** algo\n- **activity:** _(sin datos)_\n"
             "\n### Lente — cuantas componentes\n\n**Ejes:**\n\n- **whitening:** otra cosa\n")
    assert cfg.view_axes(texto) == {("tau Cet", ""): {"rv", "activity"},
                                    ("tau Cet", "cuantas componentes"): {"whitening"}}


def test_view_lens_spans_marca_el_limite_de_cada_lectura():
    """El mismo corte, con offsets, para quien tiene que ESCRIBIR adentro de una lectura (#395b):
    un backfill que no viera el límite pegaría los ejes de una lente en la sub-sección de la otra."""
    texto = ("## Vista — X (2026-08-30)\n\n**Ejes:**\n\n- **rv:** a\n"
             "\n### Lente — L2\n\n**Ejes:**\n\n- **w:** b\n")
    spans = cfg.view_lens_spans(texto)
    # El sufijo que arranca con puntuación se recorta (AUD-178): el sujeto es `X`, no `X (2026-…)`.
    assert [(s, e) for s, e, _i, _f in spans] == [("X", ""), ("X", "L2")]
    assert texto[spans[1][2]:spans[1][3]].startswith("### Lente — L2")
    assert "rv" not in texto[spans[1][2]:spans[1][3]]


def test_view_axes_ignora_un_encabezado_dentro_de_un_fence():
    """Paridad con AUD-178: un `## Vista` dentro de un ```fence``` es un EJEMPLO de la doc, no una
    sección — y contarlo produce hallazgos sobre notas correctas."""
    assert cfg.view_axes("```\n" + _VISTA_EJES + "```\n") == {}


def test_view_axes_sin_bloque_de_ejes_no_inventa_la_clave():
    """Una vista sin `**Ejes:**` no contesta ninguno: la clave ausente y el conjunto vacío se leen
    distinto aguas arriba (sin lente declarada no hay nada que comparar)."""
    assert cfg.view_axes("## Vista — X\n\n**Aporte:** algo\n") == {}


# ── #271 · el markup de catálogo dentro de la capa auditable ─────────────────────────────────────

def test_clean_catalog_markup_saca_astrobj_y_el_link():
    """#271 — medido en una bóveda real: 249 ocurrencias en 42 notas dentro de `## Abstract`, y
    111 de ellas fuera de las seis etiquetas que la lista original cubría. `<ASTROBJ>` deja el
    nombre del objeto **invisible** en un renderer que no escapa, y `<A href>` convierte una copia
    que se promete verbatim en un **link vivo**."""
    sucio = 'R<SUB>p</SUB> de <ASTROBJ>HD 40307</ASTROBJ> en <A href="http://cds">la tabla</A>'
    assert cfg.clean_catalog_markup(sucio) == "Rp de HD 40307 en la tabla"
    assert cfg.clean_catalog_markup("<inline-formula><mml:math>x</mml:math></inline-formula>") == "x"
    assert cfg.clean_catalog_markup("un<P />parrafo<BR />cortado") == "unparrafocortado"


def test_no_convierte_una_entidad_escapada_en_markup_vivo():
    """⛔ El ORDEN: con `html.unescape` primero y una sola pasada, un `&lt;P /&gt;` que el catálogo
    mandó **escapado** se convertía en un `<P />` vivo — la función fabricaba el markup que existe
    para sacar."""
    assert cfg.clean_catalog_markup("&lt;P /&gt;dos parrafos") == "dos parrafos"
    assert cfg.clean_catalog_markup("Ca II H&amp;K") == "Ca II H&K", "las entidades normales sí se desescapan"


def test_no_se_come_texto_que_no_es_markup():
    """La dirección peligrosa: sin el borde de nombre de etiqueta, `A` matchea el arranque de
    `<Author>` y la limpieza borra texto real de un abstract."""
    assert cfg.clean_catalog_markup("texto <Author> que no es markup") == "texto <Author> que no es markup"
    assert cfg.clean_catalog_markup("a < b y c > d") == "a < b y c > d"


def test_los_tres_backends_limpian_el_markup_de_catalogo():
    """Los tres prometen el MISMO schema de registro (`tests/test_backends_schema.py`), así que la
    limpieza no puede vivir en uno solo: hasta 1.118.x sólo la hacía `query_ads`."""
    import openalex
    import search_arxiv
    for mod in (openalex, search_arxiv):
        fuente = pathlib.Path(mod.__file__).read_text(encoding="utf-8")
        assert "clean_catalog_markup" in fuente, mod.__name__


# ── #245 · el vocabulario canónico de métodos (stems + aliases) ─────────────────────────────────

def _concepto(toy_vault, stem, aliases=()):
    return mk_note(cfg.CONCEPTS / "methods", stem,
                   {"tags": ["concept"], "name": stem, "aliases": list(aliases)}, f"# {stem}\n")


def test_el_indice_resuelve_un_metodo_por_su_sinonimo(toy_vault):
    """#245 — el nombre canónico de un método ES el stem de su nota y `aliases` es la tabla de
    sinónimos que el schema ya pide; nadie la leía, así que `bisector span` y `bis` contaban como
    dos métodos y el backlog reportaba dos deudas donde hay una."""
    _concepto(toy_vault, "bis", ["bisector span", "bisector velocity span"])
    idx = cfg.concept_alias_index()
    assert cfg.method_target("Bisector Span", idx) == "bis"
    assert cfg.method_target("bis", idx) == "bis"
    assert cfg.method_target("algo que nadie declaró", idx) is None


def test_el_stem_gana_sobre_un_alias_ajeno(toy_vault):
    """⛔ Si `pca.md` existe y otra nota reclama `pca` como alias, el destino es `pca`: un índice que
    eligiera por orden de glob no sería determinista."""
    _concepto(toy_vault, "pca")
    _concepto(toy_vault, "ica-ruido", ["pca"])
    assert cfg.method_target("PCA") == "pca"


def test_el_universo_declarado_se_indexa_y_se_consulta_por_clave(toy_vault):
    """#348 — `name_index` + `declared_name` son la ÚNICA implementación de «¿este nombre denota un
    concepto/tema declarado?». La pregunta estaba re-implementada por string crudo tres veces en
    `lint.py`, y una de ellas —`thesis_links` sin página destino— es BLOQUEANTE: `PCA` contra la
    nota `pca.md` salía colgante mientras `theme_membership` decía que es el mismo concepto.

    Los tres invariantes del par, cada uno con su caso simétrico: se compara por clave, se devuelve
    el nombre DECLARADO (no la grafía del reclamo), y el nombre vacío no denota nada — dejarlo entrar
    haría que `""` matcheara todo reclamo en blanco."""
    idx = cfg.name_index(["pca", "Bisector Span", "", "   "])
    assert cfg.declared_name("PCA", idx) == "pca", "se compara por `method_key`, no por el string"
    assert cfg.declared_name("bisector-span", idx) == "Bisector Span", \
        "devuelve el nombre DECLARADO, no la grafía con la que se preguntó"
    assert cfg.declared_name("wPCA", idx) is None, "`wpca` no es `pca`: el detector no es siempre-sí"
    assert cfg.declared_name("", idx) is None and "" not in idx, "el nombre vacío no denota nada"


def test_el_indice_de_nombres_resuelve_una_colision_en_orden_ESTABLE(toy_vault):
    """Dos grafías que colapsan en la misma clave tienen que resolver siempre igual: construido
    sobre un `set`, el ganador dependía del orden de iteración y el universo dejaba de ser
    auditable."""
    assert cfg.name_index({"PCA", "pca", "p.c.a."})["pca"] == \
        cfg.name_index({"pca", "p.c.a.", "PCA"})["pca"] == "PCA", \
        "el primero en orden alfabético, no el primero que salga del set"


def test_la_colision_alias_alias_se_REPORTA_no_se_resuelve(toy_vault):
    """Cuál concepto denota un nombre es curación: elegir en silencio decide por el usuario."""
    _concepto(toy_vault, "aaa", ["señal común"])
    _concepto(toy_vault, "bbb", ["señal común"])
    colisiones = cfg.alias_collisions()
    assert len(colisiones) == 1 and sorted(colisiones[0][1]) == ["aaa", "bbb"]


def test_indicator_key_saca_la_glosa_final_y_nada_mas():
    """#250 — `activity_indicators_expected` es prosa para un humano, así que comparar crudo hace
    dangling al 100 % y el backlog nace todo falso. ⛔ Sólo el paréntesis FINAL, y sólo al comparar:
    el campo nunca se reescribe."""
    assert cfg.indicator_key("BIS (bisector de la CCF)") == "bis"
    assert cfg.indicator_key("S-index (Ca II H&K)") == "s-index"
    assert cfg.indicator_key("FWHM de la CCF") == cfg.method_key("FWHM de la CCF"), \
        "sin paréntesis se comporta como `method_key`"
    assert cfg.indicator_key("índice (a) de (b)") == cfg.method_key("índice (a) de"), \
        "sólo el paréntesis final: el del medio puede ser parte del nombre"


def test_vista_key_distingue_dos_lecturas_del_mismo_sujeto():
    """#239 — la identidad de una vista es `(sujeto, enfasis)`. Con el sujeto a secas, la segunda
    lectura con otra lente no tenía dónde ir y el cosechador pisaba la primera en silencio."""
    a = {"sujeto": "tau Cet", "tipo": "star"}
    b = {"sujeto": "tau Cet", "tipo": "star", "enfasis": "ruido"}
    assert cfg.vista_key(a) != cfg.vista_key(b)
    assert cfg.vista_key(a) == ("tau Cet", "")
    assert cfg.vista_key({"sujeto": " tau Cet ", "enfasis": " ruido "}) == cfg.vista_key(b)


def test_el_enfasis_vacio_no_crea_una_lectura_distinta():
    """Presente y vacío es «no consta», no otra lente: si no, dos entradas que son la MISMA lectura
    convivirían y el roll-up contaría dos."""
    v = cfg.load_vistas({"vistas": [{"sujeto": "X", "tipo": "star", "enfasis": ""}]})[0]
    assert "enfasis" not in v
    assert cfg.vista_key(v) == ("X", "")


# ── D-19 · el bibcode que ya es alias de otra nota no se vuelve a bajar ──────────────────────────

def test_alias_bibcodes_devuelve_los_declarados_en_versions(toy_vault):
    """D-19 — el preprint y el publicado son dos bibcodes del MISMO trabajo. Nada se lo decía a los
    fetchers, así que después de un `--rename-paper` la próxima corrida re-bajaba el preprint y el
    lint reportaba el par PDF+`.txt` como artefacto colgado **para siempre**: no tiene nota, y no
    puede tenerla (#229 bloquea la segunda). Medido en una bóveda real."""
    mk_note(cfg.PAPERS, "2026RASTI...5ag038F",
            {"bibcode": "2026RASTI...5ag038F", "tags": ["paper"], "stars": ["X"],
             "versions": [{"bibcode": "2026arXiv260528635F", "tipo": "eprint"}]}, "# p\n")
    assert cfg.alias_bibcodes() == {"2026arXiv260528635F"}


def test_un_alias_que_TIENE_su_propia_nota_no_se_saltea(toy_vault):
    """⚠ Ese caso es el BLOQUEANTE de #229 (o es alias y no debe haber nota, o es otro trabajo y no
    va en `versions[]`): un fetcher que lo saltee en silencio lo taparía."""
    mk_note(cfg.PAPERS, "2026RASTI...5ag038F",
            {"bibcode": "2026RASTI...5ag038F", "tags": ["paper"], "stars": ["X"],
             "versions": [{"bibcode": "2026arXiv260528635F"}]}, "# p\n")
    mk_note(cfg.PAPERS, "2026arXiv260528635F",
            {"bibcode": "2026arXiv260528635F", "tags": ["paper"], "stars": ["X"]}, "# p\n")
    assert cfg.alias_bibcodes() == set()


# ── #291 · particionar una faceta por alternación de NIVEL 0 ─────────────────
def test_la_particion_de_la_faceta_respeta_los_grupos():
    """⚠ Medido al escribir #291: partir con `split('|')` corta adentro de los grupos —
    `line-by-line` aparece dos veces porque vive en dos grupos distintos, se lee como duplicada, y
    deduplicar sobre eso rompe `(telluric|line-by-line|stellar activity)`: el diff de
    re-clasificación da **−1** (se pierde un paper real del core). El chequeo que existe para
    cuidar la lente no puede ser el que la rompe."""
    patron = r"(telluric|line-by-line|stellar activity)|non-?gaussianity matrix"
    assert cfg.facet_alternatives(patron) == ["(telluric|line-by-line|stellar activity)",
                                              "non-?gaussianity matrix"]
    assert cfg.facet_duplicated_alternatives(
        r"(a|line-by-line)|(b|line-by-line)") == [], "los grupos NO son alternativas de nivel 0"
    assert cfg.facet_alternatives(r"a\|b") == [r"a\|b"], "el `|` escapado es un literal"
    assert cfg.facet_alternatives(r"[a|b]c") == [r"[a|b]c"], "adentro de una clase tampoco parte"
    assert cfg.facet_alternatives(r"[ab]x|c") == [r"[ab]x", "c"], "y la clase CIERRA"
    assert cfg.facet_alternatives("") == [] and cfg.facet_alternatives(None) == []


def test_la_alternativa_muerta_se_reporta_y_la_viva_no():
    """La dirección simétrica de #236: una alternativa que no matchea nada no se ve nunca — la
    faceta compila, el corte da un número plausible y el término no participa."""
    fuera = dict(cfg.facet_dead_alternatives("negentropy|non-?gaussianity matrix",
                                             ["bla negentropy y non-gaussianity bla"]))
    assert "non-?gaussianity matrix" in fuera and "no matchea" in fuera["non-?gaussianity matrix"]
    assert "negentropy" not in fuera, "la alternativa VIVA no es un hallazgo"


def test_alternativa_que_no_compila_sale_como_no_evaluada():
    """D-43 — un `(0)` que nadie midió se lee como veredicto. Si una alternativa no compila por
    separado, eso se DICE: no se saltea en silencio."""
    fuera = dict(cfg.facet_dead_alternatives("buena|(mala", ["buena"]))
    assert "no se pudo evaluar" in fuera["(mala"]


def test_la_duplicada_se_nombra_UNA_vez():
    """Tres copias de la misma alternativa son UN hallazgo: repetir la fila por cada copia
    convierte una señal barata en ruido."""
    assert cfg.facet_duplicated_alternatives("a|negentropy|b|negentropy|negentropy") == ["negentropy"]
    assert cfg.facet_duplicated_alternatives("a|A") == ["A"], "la faceta se compila con re.I"
    assert cfg.facet_duplicated_alternatives("a|b") == []


# ── #297 · la línea del reuso D-18 dice QUÉ NO SE CHEQUEÓ ────────────────────
def test_la_linea_del_reuso_declara_lo_que_no_miro(toy_vault, tmp_path):
    """#297 — `↺ copiado sin ir a la red` se lee como «nos ahorramos una descarga»; lo que también
    pasó es que un sujeto nuevo heredó un artefacto cuya antigüedad nadie chequeó. INV-87 aplicado
    al reuso: lo que **no** se miró se declara."""
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    origen = cfg.PDFS / "ica" / "2002arXiv0201001C.pdf"
    origen.write_bytes(b"%PDF-1.4\n")
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    (cfg.PAPERS / "2002arXiv0201001C.md").write_text(
        "---\nbibcode: 2002arXiv0201001C\npdf_source: eprint\n---\n\n## Abstract\n\nx\n", encoding="utf-8")
    linea = cfg.reuse_note("2002arXiv0201001C", origen)
    assert "ya estaba bajo `ica`" in linea and "D-18" in linea
    assert "pdf_source: eprint" in linea
    assert "no se chequeó si hay versión publicada" in linea
    # #549 — con bibcode de revista la pregunta ya está contestada: la línea no la re-hace
    publicado = cfg.reuse_note("2016ApJ...821L..19N", origen)
    assert "no se chequeó" not in publicado and "#298" in publicado


def test_la_linea_del_reuso_no_inventa_la_procedencia(toy_vault):
    """Sin nota (o sin `pdf_source`), la línea dice **no consta** en vez de callar: «desconocido» y
    «eprint» mandan a leer la nota de maneras opuestas (#57)."""
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    origen = cfg.PDFS / "ica" / "2020Sin.pdf"
    origen.write_bytes(b"%PDF-1.4\n")
    assert "pdf_source: no consta" in cfg.reuse_note("2020Sin", origen)


# ── #305/#307 · dos resoluciones que tienen que ser UNA ─────────────────────
def test_pdf_slug_resuelve_bajo_cualquier_slug_con_precedencia(toy_vault):
    """#305 — las dos mitades de #207 buscaban el PDF distinto: el prompt sólo bajo el slug del
    sujeto, el cosechador bajo todos. Resultado: el prompt mandaba declarar `fuente: abstract` sobre
    papers que SÍ están en disco (7 de 31 medidos, el núcleo fundacional de un tema y dos libros).
    Precedencia declarada, como `artefacto_en_otro_slug`: el preferido primero, después el menor."""
    for slug in ("zeta", "ica"):
        (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
        (cfg.PDFS / slug / "2002Cardoso.pdf").write_bytes(b"%PDF")
    assert cfg.pdf_slug("2002Cardoso") == "ica", "sin preferencia, el menor: determinista"
    assert cfg.pdf_slug("2002Cardoso", "zeta") == "zeta", "el preferido, si está"
    assert cfg.pdf_slug("2002Cardoso", "no_existe") == "ica", "cae al menor, no a None"
    assert cfg.pdf_slug("2020nada") is None


def test_theme_axes_tiene_los_tres_estados(toy_vault):
    """#307 / D-43 — sin declarar hereda los ejes globales; declarado son ésos; declarado **vacío**
    es la decisión explícita de no preguntar ejes, que no se lee igual que no declarar nada."""
    assert cfg.theme_axes({"title": "T"}) is None
    assert cfg.theme_axes({"title": "T", "ejes": ["a", " b "]}) == ["a", "b"]
    assert cfg.theme_axes({"title": "T", "ejes": []}) == []
    assert cfg.theme_axes({"title": "T", "ejes": None}) == []
    assert cfg.theme_axes(None) is None


# ── #309 · el marcador ESCAPADO no abre nada ────────────────────────────────
def test_unclosed_markers_honra_el_escape():
    """#309 — `\\$` es el arreglo CORRECTO de un dólar literal (Obsidian lo renderiza y no abre
    matemática) y el detector lo seguía contando, así que el operador elegía entre un bug de
    renderizado real, un backlog permanente, o borrar el carácter de una transcripción verbatim. El
    caso real: la línea «1070-9908/04$20.00 © 2004 IEEE» transcrita de un pie de página para probar
    que el PDF es la versión publicada. Cuarta vez de la misma ceguera al markdown (#168/#276/#283)."""
    assert list(cfg.unclosed_markers(r"precio de 04\$20.00 pesos")) == []
    assert list(cfg.unclosed_markers(r"texto con $x$ y precio 04\$20.00")) == []
    assert list(cfg.unclosed_markers(r"un \` backtick literal")) == []
    # dos backslashes escapan al BACKSLASH, no al marcador: ahí el `$` sí abre
    doble = "dos backslashes " + chr(92) * 2 + " y un $ suelto"
    assert [m for _l, m, _i in cfg.unclosed_markers(doble)] == ["$"]
    # y el control: un `$` de verdad sin cerrar se sigue reportando
    assert [m for _l, m, _i in cfg.unclosed_markers("una $formula sin cerrar")] == ["$"]


def test_unclosed_markers_nombra_la_LINEA_del_impar():
    """El reporte apuntaba al arranque del párrafo, no a la línea culpable: con párrafos de seis
    bullets, es mandar al operador a buscar a mano lo que el detector ya sabe."""
    parrafo = "- uno con $x$\n- dos con $y$\n- tres con un $ suelto\n- cuatro"
    assert list(cfg.unclosed_markers(parrafo)) == [(1, "$", 3)]


# ── #349 · el duplicado se cuenta DENTRO de su vista ────────────────────────
#: Un párrafo largo, para pasar `_DUP_MIN` sin depender de la prosa que lo rodea.
_LARGO = ("Que el defecto sea estructural no implica que el método lo arregle en datos reales, y el "
          "único paper del corpus que lo mide contra verdad conocida encuentra que ")


def test_duplicate_paragraphs_cada_vista_es_su_propio_ambito():
    """#349 — con varias vistas (#239) cada una estampa la misma línea estructural (el eje que la
    lente preguntó y la fuente calló, la salvedad chequeada) y son idénticas **por construcción**:
    medido en una bóveda real, 7 hallazgos y los 7 falsos. `## Vista` y `### Lente` son ámbitos."""
    dos_vistas = (f"## Vista — tau Cet\n\n{_LARGO}sí.\n\n"
                  f"## Vista — s_index\n\n{_LARGO}sí.\n")
    assert cfg.duplicate_paragraphs(dos_vistas) == []
    # ⚠ y la segunda lectura del MISMO sujeto tampoco se compara contra la primera
    con_lente = (f"## Vista — tau Cet\n\n{_LARGO}sí.\n\n"
                 f"### Lente — cumulantes\n\n{_LARGO}sí.\n")
    assert cfg.duplicate_paragraphs(con_lente) == []


def test_duplicate_paragraphs_dentro_del_mismo_ambito_sigue_siendo_hallazgo():
    """#349, la mitad que no se afloja: acotar el ámbito no puede apagar el caso de #227. Vale
    dentro de una vista y, sin ninguna vista, sobre la nota entera — que es donde vivía el empalme
    medido (dos copias con el párrafo introductorio de OTRA sección en el medio)."""
    dentro = f"## Vista — tau Cet\n\n{_LARGO}sí.\n\notra cosa\n\n{_LARGO}no.\n"
    assert [ln for ln, _t in cfg.duplicate_paragraphs(dentro)] == [7]
    entre_secciones = f"## Síntesis\n\n{_LARGO}sí.\n\n## Huecos\n\nintro\n\n{_LARGO}no.\n"
    assert [ln for ln, _t in cfg.duplicate_paragraphs(entre_secciones)] == [9]
    # y un `###` FUERA de una vista es prosa normal: no abre ámbito, así que un duplicado que lo
    # cruza se sigue viendo. Sin esta mitad, «`###` siempre abre ámbito» pasa los otros asserts.
    fuera = f"{_LARGO}sí.\n\n### Un subtítulo\n\n{_LARGO}no.\n"
    assert [ln for ln, _t in cfg.duplicate_paragraphs(fuera)] == [5]


def test_duplicate_paragraphs_no_mira_dentro_de_un_fence():
    """#227 — un bloque ```…``` repite texto a propósito (dos ejemplos de la misma forma) y no es
    un empalme. Sin la guarda, el ejemplo duplicado de la doc entra a la categoría."""
    fence = f"{_LARGO}sí.\n\n```\n\n{_LARGO}sí.\n\n```\n"
    assert cfg.duplicate_paragraphs(fence) == []


# ── #371 · el archivo de una SEGUNDA lente no puede ser el de la primera ──

def test_lens_filename_sin_lente_es_el_canonico():
    """El recorte: la primera lectura sigue escribiendo `<bibcode>.json`. Un nombre distinto ahí
    movería todo el corpus existente."""
    assert cfg.lens_filename("2013Voss") == "2013Voss.json"
    assert cfg.lens_filename("2013Voss", "   ") == "2013Voss.json"


def test_lens_filename_con_lente_NO_pisa_la_primera():
    """#371 — el prompt decía «la vista anterior no se pisa» y mandaba escribir al archivo de la
    primera lente. Lo que #239 protege es la vista en la NOTA; la extracción quedaba desprotegida, y
    es el artefacto que #311 declara versionado y **no regenerable**."""
    assert cfg.lens_filename("2013Voss", "orden") == "2013Voss__orden.json"
    assert cfg.lens_filename("2013Voss", "orden") != cfg.lens_filename("2013Voss")


def test_lens_filename_normaliza_la_lente_para_ser_un_ARCHIVO():
    """La lente es texto libre del operador y termina en un nombre de archivo: separadores, acentos
    y mayúsculas no pueden viajar. Comparte la transformación con `method_key` y NO su regla —
    aquélla normaliza sólo al comparar, ésta normaliza justamente para escribir."""
    n = cfg.lens_filename("2013Voss", "¿Cuántas componentes? (orden/PCA)")
    assert n == "2013Voss__cuantas-componentes-orden-pca.json"
    assert "/" not in n and n.isascii()


# ── #327 · «el bloque de una clave», una sola definición ──────────────────────────────────────────

def test_fm_key_span_toma_las_lineas_de_CONTINUACION():
    """#327 — un escalar de YAML envuelve, y tocar sólo su primera línea deja la continuación
    huérfana bajo la clave siguiente: el frontmatter deja de parsear y la nota evade todos los
    chequeos de su tipo. Es la cuarta vez que el repo paga esta forma (#244 el borrado, el renombre,
    #306 la lista flow, #327 el reemplazo), así que la noción vive en UN lugar."""
    #  @inv INV-147
    lines = ["bibcode: 2010CJ",
             "alcance: caps. 2-3 (formulación del problema y métodos de separación); 161",
             "  páginas, el resto es aplicación a audio y no entra",
             "tags: [paper]"]
    assert cfg.fm_key_span(lines, "alcance") == (1, 3)
    assert cfg.fm_key_span(lines, "tags") == (3, 4)
    assert cfg.fm_key_span(lines, "no_existe") is None, "«no está» no es «está vacía»"


def test_fm_key_span_toma_los_items_de_una_lista_en_BLOQUE():
    """La otra forma multilínea del frontmatter de esta bóveda: la lista en bloque que escribe
    `make_notes` al crear la nota, con o sin indentación."""
    lines = ["salvedades:", "  - la primera", "  - la segunda", "stars:", "- tau Cet", "year: 2020"]
    assert cfg.fm_key_span(lines, "salvedades") == (0, 3)
    assert cfg.fm_key_span(lines, "stars") == (3, 5)


# ── #474 · la línea vacía DENTRO de un escalar entre comillas ──────────────────────────────────

def _fm_crossref() -> str:
    """El frontmatter tal como lo escribe el repo para una entrada del carril Crossref.

    ⛔ Se construye con `yaml.safe_dump` a partir del bloque REAL —una línea con `\n` final, que es
    como Crossref exporta—, nunca a mano: el bug de #474 vivía exactamente en la diferencia entre
    la forma que el serializador produce y la que uno escribiría en un test (regla de método nº 2).
    """
    entrada = ("@book{2010, ISBN={9780123747266}, url={http://dx.doi.org/10.1016/B978-0-12-374726-6.X0001-4}, "
               "DOI={10.1016/b978-0-12-374726-6.x0001-4}, publisher={Elsevier}, year={2010} }\n")
    return yaml.safe_dump({"bibcode": "2010ComonJutten", "doi": "10.1016/b", "bibtex": entrada,
                           "bibtex_source": "crossref"},
                          sort_keys=False, allow_unicode=True).rstrip("\n")


def test_fm_key_span_sigue_el_escalar_entre_comillas_HASTA_su_cierre():
    """#474 — `safe_dump` de un valor que termina en `\n` emite `clave: '…\n\n  '`, así que la
    línea VACÍA es parte del valor. Con la regla «indentada no vacía» el span se frenaba una línea
    antes de la comilla de cierre y borrar la clave dejaba huérfana la `  '`: el frontmatter dejaba
    de parsear y la guarda de #244 rehusaba la operación entera (medido: 19 de 259 notas, el carril
    Crossref completo)."""
    head = _fm_crossref()
    lines = head.split("\n")
    i, j = cfg.fm_key_span(lines, "bibtex")
    assert lines[j - 1].strip() == "'", "el span termina EN la comilla de cierre"
    assert lines[j] == "bibtex_source: crossref", "y no se come la clave siguiente"
    assert "" in lines[i:j], "la línea vacía del escalar quedó ADENTRO"
    # y el efecto que importa: la clave se puede sacar sin romper el frontmatter
    quedan = "\n".join(cfg.drop_fm_keys_from_block(head, ["bibtex", "bibtex_source"]))
    assert yaml.safe_load(quedan) == {"bibcode": "2010ComonJutten", "doi": "10.1016/b"}


def test_fm_key_span_NO_cambia_el_escalar_que_cierra_en_su_propia_linea():
    """#474 — el caso común no se toca: un valor entrecomillado que cierra donde empieza sigue la
    regla de continuación de siempre. Sin esta mitad, el fix se llevaría la clave siguiente."""
    lines = ['title: "{Un titulo}"', "year: 2020", 'nota: "otra cosa"']
    assert cfg.fm_key_span(lines, "title") == (0, 1)
    assert cfg.fm_key_span(lines, "year") == (1, 2)
    # ⚠ La última clave lleva OTRA comilla a propósito: sin preguntar si el escalar ya cerró en su
    # propia línea, la búsqueda del cierre seguiría hasta encontrarla y el span de `title` se
    # comería las dos claves del medio. Con un frontmatter sin más comillas el test pasa igual con
    # esa pregunta rota, que es la trampa de la que salió el caso anterior.
    assert cfg.fm_key_span(lines, "nota") == (2, 3)


def test_fm_key_span_respeta_el_ESCAPE_del_delimitador():
    r"""#474 — YAML escapa la comilla doblándola dentro de `'…'` y con `\` dentro de `"…"`, así que
    «contiene el carácter» no es la pregunta: hay que recorrer la cadena.

    ⚠ El caso se construye **con la línea vacía adentro**, que es lo único que distingue las dos
    vías: sin ella, el escalar y la regla de continuación dan el MISMO span, así que un test sin
    línea vacía pasa igual con el escape roto — y eso es un test que no mide lo que dice medir.
    Con el escape ignorado, la apertura se daría por cerrada en la primera comilla del par y el
    span se frenaría antes de la comilla de cierre real."""
    lines = ["nota: 'lo que el autor llama ''ruido'' en el paper,", "  y su continuación", "",
             "  '", "year: 2020"]
    assert cfg.fm_key_span(lines, "nota") == (0, 4)
    lines2 = ['nota: "una \\" escapada', "  y sigue", "", '  "', "year: 2020"]
    assert cfg.fm_key_span(lines2, "nota") == (0, 4)


def test_fm_key_span_no_cierra_un_escalar_con_la_comilla_del_OTRO_tipo():
    """#474 — dentro de `"…"` una comilla simple es texto (y al revés). Sin distinguir el
    delimitador con el que se abrió, un apóstrofo cualquiera cerraría el escalar y el span volvería
    a quedar corto — sobre valores que son prosa libre, donde el apóstrofo es común."""
    lines = ['nota: "lo que el autor llama \'ruido\' en el paper,', "  y su continuación", "",
             '  "', "year: 2020"]
    assert cfg.fm_key_span(lines, "nota") == (0, 4)
    lines2 = ["nota: 'una \"cita\" adentro,", "  y sigue", "", "  '", "year: 2020"]
    assert cfg.fm_key_span(lines2, "nota") == (0, 4)


def test_fm_key_span_solo_mira_el_escalar_cuando_el_VALOR_abre_uno():
    """#474 — la rama nueva se activa por el primer carácter del VALOR, no por que la línea
    contenga una comilla en alguna parte: `title: {\\aap} 'x'` no abre un escalar entrecomillado, y
    tratarlo como tal se llevaría las claves siguientes."""
    lines = ["nota: sin comillas, con 'apóstrofos' adentro", "year: 2020", "doi: 10.1/x"]
    assert cfg.fm_key_span(lines, "nota") == (0, 1)


def test_fm_key_span_con_la_comilla_SIN_CERRAR_no_se_come_el_frontmatter():
    """#474 — un escalar que nunca cierra es un frontmatter ya mal formado, y ahí el bloque de la
    clave no es conocible: se cae al span conservador en vez de tragarse el resto. Una operación no
    puede dejar la nota PEOR de lo que la encontró, que es la doctrina de la guarda de #244."""
    lines = ["nota: 'arranca y nunca cierra", "  sigue indentada", "year: 2020"]
    assert cfg.fm_key_span(lines, "nota") == (0, 2), "conservador: no llega al `year`"


def test_fm_key_span_arranca_donde_se_le_pide():
    """`desde` existe para recorrer una clave REPETIDA sin volver a encontrar la primera — es lo que
    hace decidible el borrado de todas sus apariciones."""
    lines = ["a: 1", "b: 2", "a: 3"]
    assert cfg.fm_key_span(lines, "a") == (0, 1)
    assert cfg.fm_key_span(lines, "a", 1) == (2, 3)


# ── #331 · UNA implementación de «¿este slug es estrella o tema?» ─────────────
def test_subject_kinds_responde_por_config_y_no_inventa(toy_vault):
    """La pregunta que todo «próximo paso» tiene que contestar antes de imprimir un comando.
    Estaba contestada de rebote en tres lugares y ninguno la contestaba: los dos que imprimían el
    comando lo hacían sin `--theme`, y `make_notes` la contestaba muriendo. Un slug que no está en
    ninguna config devuelve la tupla vacía — que NO es «es una estrella».

    @inv INV-141"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods"}})
    assert cfg.subject_kinds("test_star") == ("star",)
    assert cfg.subject_kinds("ica") == ("theme",)
    assert cfg.subject_kinds("no-existe") == ()


def test_subject_kinds_con_una_config_ILEGIBLE_no_se_muere(toy_vault):
    """Alimenta MENSAJES: un `themes.yaml` roto tiene que dejar el hint corto, no tumbar al script
    que lo imprime (el YAML roto lo reportan `themes_error` y el lint, que es su lugar)."""
    cfg.THEMES_YAML.write_text("ica: [sin cerrar\n", encoding="utf-8")
    assert cfg.subject_kinds("test_star") == ("star",)
    assert cfg.subject_kinds("ica") == ()


def test_all_subjects_saca_el_slug_del_tema_de_la_CLAVE(toy_vault):
    """#346 — el barrido de sujetos, en UNA implementación: en `stars.yaml` el slug es un CAMPO de
    la entrada y en `themes.yaml` es la CLAVE del YAML.

    Pedirle `slug` al mapa del tema devuelve `None` y saltea el sujeto en silencio, que es cómo
    `extraccion_no_declarada` (INV-83) quedó apagado para todo tema. `name` es cómo lo NOMBRA un
    paper (`stars`/`thesis_links`), no el slug: en una estrella los dos difieren.  @inv INV-83"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "componentes-independientes",
                                         "area": "methods"}})
    porkind = {k: (slug, name, meta) for k, slug, name, meta in cfg.all_subjects()}
    assert porkind["star"][:2] == ("test_star", "Estrella Test")
    assert porkind["theme"][:2] == ("ica", "ica")
    assert porkind["theme"][2]["concept"] == "componentes-independientes"


def test_all_subjects_con_una_config_ILEGIBLE_aporta_lo_que_puede(toy_vault):
    """Los llamadores son DETECTORES del lint: morir sobre un `themes.yaml` roto no reportaría nada
    de la mitad sana, y el YAML roto ya lo levanta su propia categoría (`themes_error`).

    La entrada sin slug resoluble se cae acá por el mismo motivo por el que se caía en los dos
    call sites: sin slug no hay nota ni registro a los que apuntar. Y una entrada que **no es un
    mapa** parsea sin error (el YAML es válido, la forma no): sin el `isinstance`, `meta.get`
    tumba al detector entero con un `AttributeError` en vez de reportar la mitad sana."""
    cfg.THEMES_YAML.write_text("ica: [sin cerrar\n", encoding="utf-8")
    assert [k for k, *_ in cfg.all_subjects()] == ["star"]
    write_yaml(cfg.STARS_YAML, {"Sin Slug": {"simbad": "x"}, "No Es Un Mapa": "test_star"})
    assert cfg.all_subjects() == []


def test_make_notes_cmd_pone_theme_SOLO_donde_corresponde(toy_vault):
    """El constructor del comando: es lo que hace que el remedio impreso corra."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods"}})
    assert cfg.make_notes_cmd("ica") == "python scripts/make_notes.py ica --theme"
    assert cfg.make_notes_cmd("test_star") == "python scripts/make_notes.py test_star"
    assert cfg.make_notes_cmd("no-existe") == "python scripts/make_notes.py no-existe"


def test_subject_refusal_calla_cuando_el_sujeto_ES_del_tipo_pedido(toy_vault):
    """#343 — la negativa la usan TRES scripts (`make_notes`, `extraction_prompt`,
    `fetch_ground_truth`), así que vive acá y no copiada: es el molde de #215/#324/#335, ya
    divergido tres veces en este repo. El caso bueno tiene que callar, o cada corrida legítima
    aborta.

    @inv INV-141"""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods"}})
    assert cfg.subject_refusal("test_star", "star", "no se hizo nada") is None
    assert cfg.subject_refusal("ica", "theme", "no se hizo nada") is None


def test_subject_refusal_nombra_las_DOS_configs_y_el_remedio_del_LLAMADOR(toy_vault):
    """El mensaje que reemplaza al `KeyError`: nombra las dos configs (el `KeyError` acertaba a
    medias — nombraba una sola, y la equivocada) y pega el remedio **que le pasa el llamador**,
    porque no es el mismo en los tres: en `extraction_prompt` es «te faltó `--theme`», en
    `fetch_ground_truth` es «los temas no tienen ground-truth»."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods"}})
    msg = cfg.subject_refusal("ica", "star", "no se bajó nada", "Corré: `otra cosa`")
    assert "themes.yaml" in msg and "stars.yaml" in msg
    assert "no se bajó nada" in msg, "la consecuencia es del llamador, no una genérica"
    assert msg.endswith("Corré: `otra cosa`"), "el remedio va en su propia línea, al final"


def test_subject_refusal_SIN_remedio_no_inventa_una_linea_vacia(toy_vault):
    """`fetch_ground_truth` no tiene comando que ofrecer: un tema no tiene ground-truth. El
    remedio es opcional, y sin él el mensaje termina en la diagnosis — nunca en un renglón
    colgado que se lea como un comando cortado."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"title": "ICA", "concept": "ica", "area": "methods"}})
    msg = cfg.subject_refusal("ica", "star", "no se bajó ningún ground-truth")
    assert "\n" not in msg and msg.endswith(".")


def test_subject_refusal_sin_NINGUNA_config_no_ofrece_comando(toy_vault):
    """Sin entrada en ninguna de las dos no hay invocación alternativa: lo que sí hay que decir es
    dónde se define un sujeto. Y no se inventa un `--theme` para un slug que no está en
    `themes.yaml`."""
    msg = cfg.subject_refusal("no-existe", "star", "no se hizo nada", "Corré: `no me llames`")
    assert "stars.yaml" in msg and "themes.yaml" in msg
    assert "no me llames" not in msg, "el remedio del llamador no aplica: no hay a qué mandar"
    assert "--theme" not in msg


# ── #351 · qué `fq` hereda un tema de MÉTODO que no declara el suyo ──────────

def test_objective_search_fq_tiene_TRES_estados(toy_vault):
    """#85 / D-43 — sin declarar → el default astro; con valor → ése; `null` declarado → no acota.
    La cascada vive acá desde 1.166.0 porque el lint la necesita y no puede importar `query_ads`
    (arrastraría `requests`): dos implementaciones es cómo un `null` termina significando cosas
    distintas según quién lo lea."""
    write_yaml(cfg.OBJECTIVE_YAML, {"relevance": {"facets": {"a": "x"}}})
    assert cfg.objective_search_fq() == cfg.ASTRO_FQ
    write_yaml(cfg.OBJECTIVE_YAML, {"relevance": {"search_fq": "database:physics"}})
    assert cfg.objective_search_fq() == "database:physics"
    write_yaml(cfg.OBJECTIVE_YAML, {"relevance": {"search_fq": None}})
    assert cfg.objective_search_fq() is None


def test_theme_inherited_fq_avisa_solo_cuando_hay_exclusion(toy_vault):
    """#351 — un tema con `facet:` propia y sin `search_fq` hereda el del objetivo, que le excluye
    su literatura server-side (medido en `ica`: 0 papers por la puerta fundacional con el fq
    heredado, 2 sin él). Devuelve lo que hereda; `None` cuando no hay nada que avisar."""
    write_yaml(cfg.OBJECTIVE_YAML, {"relevance": {"search_fq": "database:astronomy"}})
    assert cfg.theme_inherited_fq({"facet": "independent component"}) == "database:astronomy"
    # `search_fq` DECLARADO —`null` incluido— es una decisión, y no se lee como no declarar nada
    assert cfg.theme_inherited_fq({"facet": "ica", "search_fq": None}) is None
    assert cfg.theme_inherited_fq({"facet": "ica", "search_fq": "database:physics"}) is None
    # sin `facet:` propia no es un tema de método: heredar la lente global es lo que corresponde
    assert cfg.theme_inherited_fq({"query": "abs:x"}) is None
    assert cfg.theme_inherited_fq(None) is None


def test_theme_inherited_fq_calla_si_el_objetivo_no_acota(toy_vault):
    """#351 — heredar `search_fq: null` no deja nada afuera: nombrar una exclusión inexistente es
    la atribución falsa que la regla de método nº 4 prohíbe."""
    write_yaml(cfg.OBJECTIVE_YAML, {"relevance": {"search_fq": None}})
    assert cfg.theme_inherited_fq({"facet": "independent component"}) is None


def test_fq_value_rechaza_la_lista(toy_vault):
    """AUD-182 / INV-119 — `str(v)` sobre una lista manda el `repr` de Python a Solr y filtra el
    corpus con una regla que nadie escribió. Falla ruidoso, como el resto de la config."""
    assert cfg.fq_value("", "x", "y") is None
    with pytest.raises(RuntimeError, match="search_fq tiene que ser un string"):
        cfg.fq_value(["a", "b"], "themes.yaml", "la entrada del tema")

# ── #344 · el hermano de auditoría es un archivo, no una nota ────────────────────────────────────

def test_verif_sidecar_es_el_hermano_en_el_MISMO_directorio(tmp_path):
    """#344 — `<nota>.verif.md` al lado, NO un `.verif/` con punto: con punto Obsidian lo esconde y
    el par deja de ser obvio. Es la ÚNICA definición de dónde vive la tabla de una nota: los cuatro
    consumidores (lint, make_notes, reverify_subset, contrast) pasan por acá."""
    assert cfg.verif_sidecar(tmp_path / "wiki" / "ica.md") == tmp_path / "wiki" / "ica.verif.md"
    assert cfg.verif_sidecar(tmp_path / "2020A&A...1..1X.md").name == "2020A&A...1..1X.verif.md"


def test_is_verif_sidecar_distingue_el_hermano_de_la_nota(tmp_path):
    """La otra mitad: `note_paths` lo usa para sacar los hermanos de TODO enumerador. Con la
    pregunta al revés, cada barrido tomaría los hermanos por notas —sin frontmatter, sin tipo— y
    con la respuesta siempre `True` no quedaría ninguna nota."""
    assert cfg.is_verif_sidecar(tmp_path / "ica.verif.md")
    assert not cfg.is_verif_sidecar(tmp_path / "ica.md")
    assert not cfg.is_verif_sidecar(tmp_path / "verif.md")


def test_note_paths_saca_los_hermanos_y_ordena(tmp_path):
    """El enumerador único (#344). El orden estable es de INV-43: sin él, cada barrido reporta lo
    mismo en otro orden y dos reportes dejan de ser comparables."""
    for n in ("b.md", "a.md", "a.verif.md"):
        (tmp_path / n).write_text("x", encoding="utf-8")
    assert [p.name for p in cfg.note_paths(tmp_path)] == ["a.md", "b.md"]
    assert cfg.note_paths(tmp_path / "no-existe") == []


# ── #360 · el simétrico de #351: los EJES que un tema de método hereda en silencio ───────────────

def test_theme_inherited_axes_es_el_simetrico_de_theme_inherited_fq(toy_vault):
    """#360 — #307 midió que a un tema de método se le preguntan los ejes de una bóveda astro (6 de
    8 facetas vacías en 12 extracciones; los ejes que el tema necesitaba nunca se preguntaron).
    `search_fq` tuvo su aviso (#351) y `ejes:` no. Mismos tres estados (D-43): sin declarar →
    hereda y se DICE cuáles; declarado → calla; `ejes: []` → decisión explícita, calla."""
    globales = list(cfg.as_map(cfg.as_map(cfg.load_objective().get("relevance")).get("facets")))
    assert globales, "el toy_vault declara facetas globales"
    assert cfg.theme_inherited_axes({"facet": "independent component"}) == globales
    assert cfg.theme_inherited_axes({"facet": "ica", "ejes": []}) is None
    assert cfg.theme_inherited_axes({"facet": "ica", "ejes": ["identificabilidad"]}) is None
    assert cfg.theme_inherited_axes({"title": "GP", "query": "abs:x"}) is None, "sin facet propia no es tema de método"
    assert cfg.theme_inherited_axes(None) is None


def test_los_dos_heredados_comparten_la_senal_de_tema_de_metodo(toy_vault):
    """#360 — paridad fq↔ejes: la señal de «tema de método» es UNA (la `facet:` propia). Si un día
    divergen, un tema avisa por un eje y calla por el otro."""
    for meta in ({"facet": "ica"}, {"title": "x"}, {"facet": "ica", "search_fq": None, "ejes": []}):
        assert (cfg.theme_inherited_fq(meta) is None) == (cfg.theme_inherited_axes(meta) is None), meta


# ── #382 · una fuente LARGA con bibcode ADS se declara larga en `extra_core` ─────────────────────

def test_extra_core_acepta_unidad_cita_y_alcance_con_la_misma_validacion_que_sources(toy_vault):
    """#382 — `unidad_cita`/`alcance` (#80) sólo existían en `sources:`; una tesis con bibcode ADS
    va por contrato en `extra_core` y no podía declararse larga: el prompt no ramificaba y el
    chequeo de completitud no distinguía recorte de omisión. Misma validación que en `sources:`."""
    ok = [{"bibcode": "2021PhDT.........6D", "via": "usuario", "motivo": "tesis",
           "unidad_cita": "pagina", "alcance": "caps. 2-3"}]
    assert cfg.load_extra_core({"extra_core": ok}, entry="t") == ok
    with pytest.raises(SystemExit) as e:
        cfg.load_extra_core({"extra_core": [{**ok[0], "alcance": None}]}, entry="t")
    assert "alcance" in str(e.value) and "2021PhDT" in str(e.value)
    with pytest.raises(SystemExit) as e:
        cfg.load_extra_core({"extra_core": [{**ok[0], "unidad_cita": "hoja"}]}, entry="t")
    assert "unidad_cita: hoja" in str(e.value) and "pagina" in str(e.value)
    # `linea` (o ausente) no exige alcance: no es un documento largo
    assert cfg.load_extra_core({"extra_core": [{**ok[0], "unidad_cita": "linea", "alcance": None}]},
                               entry="t")


def test_extra_core_scope_devuelve_solo_las_entradas_con_alcance(toy_vault):
    """#382 — el mapa que `make_notes` estampa y `--restamp-alcance` re-sincroniza: sólo las
    entradas que declaran algo; el resto no es un documento largo."""
    ec = [{"bibcode": "2021PhDT.........6D", "via": "usuario", "motivo": "t", "unidad_cita": "pagina",
           "alcance": "caps. 2-3"},
          {"bibcode": "2020X", "via": "usuario", "motivo": "t"}]
    assert cfg.extra_core_scope({"extra_core": ec}, entry="t") == {
        "2021PhDT.........6D": ("caps. 2-3", "pagina")}
    assert cfg.extra_core_scope({}, entry="t") == {}


# ── Auditoría 2026-09-04 · tests rojos (xfail estricto) ─────────────────────────────────────────

# AUD-217 — cerrado en la pasada de fix de la auditoría 2026-09-04
def test_AUD217_subject_refusal_no_manda_a_definir_un_sujeto_que_esta_en_un_yaml_roto(toy_vault):
    """AUD-217 — con `stars.yaml` inválido el sujeto SÍ está definido; «definilo ahí» es la receta
    que el propio docstring describe como la que fabrica una estrella falsa. Tiene que decir que
    el YAML no parsea (INV-80)."""
    cfg.STARS_YAML.write_text("test_star:\n  name: X\n  bad: [unclosed\n", encoding="utf-8")
    r = cfg.subject_refusal("test_star", "star", "no se hizo nada")
    assert r is not None and "desconocido" not in r and "yaml" in r.lower(), r


def test_note_has_reading_es_UNA_regla_para_todos_los_borradores():
    """AUD-219/223 — `methods` poblado O una vista fechada; una vista sin fecha no es lectura."""
    assert cfg.note_has_reading({"methods": ["ica"]}) is True
    assert cfg.note_has_reading({"vistas": [{"sujeto": "x", "fecha": "2026-09-01"}]}) is True
    assert cfg.note_has_reading({"vistas": [{"sujeto": "x"}], "methods": []}) is False
    assert cfg.note_has_reading({}) is False and cfg.note_has_reading(None) is False


def test_wikilink_re_cubre_las_cuatro_formas_y_no_el_prefijo():
    """AUD-218 — una sola regex para los dos renombradores: alias, anclas `#` y `^`, y nunca un
    stem que sólo prefija a otro."""
    rx = cfg.wikilink_re("GJ 581")
    for s in ("[[GJ 581]]", "[[GJ 581|alias]]", "[[GJ 581#Planetas]]", "[[GJ 581^blk]]"):
        assert rx.search(s), s
    assert not rx.search("[[GJ 5811]]")


# ── AUD-273 / AUD-286 · `note_stem` y `note_state`: una regla, no trece ni dos ───────────────

def test_note_stem_es_la_unica_regla_del_stem():
    """AUD-273: tres `safe_name` y diez `replace("/", "_")` inline eran la misma identidad
    archivo↔bibcode. Un bibcode sin `/` es su propio stem; el estilo arXiv viejo cambia la barra."""
    assert cfg.note_stem("astro-ph/9605059") == "astro-ph_9605059"
    assert cfg.note_stem("2020ApJ...1..1A") == "2020ApJ...1..1A"
    assert cfg.note_stem("a/b/c") == "a_b_c"


def _nota_paper(stem: str, fm: dict) -> None:
    from conftest import mk_note
    mk_note(cfg.PAPERS, stem, {"bibcode": stem, "tags": ["paper"], **fm})


def test_note_state_sin_sujeto_usa_la_regla_de_lectura(toy_vault):
    """AUD-286: `query_ads` llamaba «extraída» a `methods` poblado —que `make_notes` mergea
    add-only sin leer— y `triage` exigía una vista FECHADA. Una sola regla (#189, vía
    `note_has_reading`): la vista fechada alcanza aunque `methods` esté vacío, y `methods` sigue
    alcanzando (es suficiente, no necesario)."""
    _nota_paper("2020meth....1A", {"methods": ["gls"]})
    _nota_paper("2020view....1B", {"vistas": [{"sujeto": "Estrella Test", "tipo": "star",
                                              "fecha": "2026-09-01"}]})
    _nota_paper("2020stub....1C", {"vistas": [{"sujeto": "Estrella Test", "tipo": "star"}]})
    assert cfg.note_state("2020meth....1A") == cfg.NOTE_READ
    assert cfg.note_state("2020view....1B") == cfg.NOTE_READ, \
        "vista fechada sin `methods`: ANTES `query_ads` la llamaba `stub` (el caso que cambia)"
    assert cfg.note_state("2020stub....1C") == cfg.NOTE_STUB, "vista sin fecha = lectura no hecha"
    assert cfg.note_state("2020nada....1D") == cfg.NOTE_ABSENT
    assert cfg.note_state("astro-ph/0001") == cfg.NOTE_ABSENT, "resuelve por `note_stem`"


def test_note_state_con_sujeto_exige_la_vista_fechada_de_ese_sujeto(toy_vault):
    """Con sujeto la pregunta es «¿se leyó PARA este sujeto?»: sólo cuenta la vista de ese sujeto
    con `fecha`; `methods` poblado NO alcanza (lo mergea el retro-linkeo sin leer, #188)."""
    _nota_paper("2020view....1B", {"methods": ["gls"],
                                   "vistas": [{"sujeto": "Estrella Test", "tipo": "star",
                                               "fecha": "2026-09-01"}]})
    assert cfg.note_state("2020view....1B", "Estrella Test") == cfg.NOTE_READ
    assert cfg.note_state("2020view....1B", "Otro Sujeto") == cfg.NOTE_STUB
    assert cfg.note_state("2020nada....1D", "Estrella Test") == cfg.NOTE_ABSENT


def test_note_state_con_vistas_mal_formadas_degrada_a_stub(toy_vault):
    """Una `vistas[]` mal formada es hallazgo del lint, no de acá: hay nota y la lectura no consta."""
    _nota_paper("2020mal.....1E", {"vistas": "no-es-lista"})
    assert cfg.note_state("2020mal.....1E", "Estrella Test") == cfg.NOTE_STUB


# ── #397 · el escritor quirúrgico de frontmatter y el lector de BibTeX ───────────────────────────

def test_stamp_fm_fields_reemplaza_la_clave_vieja_y_no_toca_el_cuerpo(tmp_path):
    """Vivía en `check_retractions` y ahora es de `lib_config` (#397): lo usan el estampador de
    retracciones y el de BibTeX, y una segunda implementación del mismo borrado quirúrgico es
    justamente lo que este repo pagó siete veces en un día.

    Lo que garantiza: edita el TEXTO —no re-serializa el YAML—, así que el orden y los comentarios
    que dejó la extracción LLM quedan; y al reemplazar una clave se lleva su bloque indentado
    entero, sin dejar ítems huérfanos que el YAML absorba en la clave anterior."""
    f = tmp_path / "n.md"
    f.write_text("---\nbibcode: X\n# comentario de la extracción\nretraction:\n  type: vieja\n"
                 "  date: '2020-01-01'\ntags: [paper]\n---\n\n# cuerpo\n\nprosa\n", encoding="utf-8")
    cfg.stamp_fm_fields(f, {"retraction": {"type": "nueva"}})
    salida = f.read_text(encoding="utf-8")
    fm = cfg.split_fm(salida)
    assert fm["retraction"] == {"type": "nueva"} and fm["bibcode"] == "X"
    assert "vieja" not in salida and "2020-01-01" not in salida, "el bloque viejo se fue entero"
    assert "# comentario de la extracción" in salida and "prosa" in salida


def test_AUD419_stamp_fm_fields_reemplaza_IN_SITU_y_no_escribe_si_nada_cambio(tmp_path, monkeypatch):
    """AUD-419 (=AUD-258): el docstring promete preservar el orden, y el cuerpo mandaba la clave
    reemplazada al FINAL; y re-estampar el mismo estado reescribía la nota igual."""
    f = tmp_path / "n.md"
    f.write_text("---\nbibcode: X\nretracted: false\n# de curación sobre tags\ntags: [paper]\n---\n"
                 "\ncuerpo\n", encoding="utf-8")
    texto = f.read_text(encoding="utf-8")
    cfg.stamp_fm_fields(f, {"retracted": True})
    assert f.read_text(encoding="utf-8") == texto.replace("retracted: false", "retracted: true")
    escrituras = []
    monkeypatch.setattr(cfg, "write_text_atomic", lambda *a, **k: escrituras.append(a))
    texto = f.read_text(encoding="utf-8")
    cfg.stamp_fm_fields(f, {"retracted": True})
    assert escrituras == [], "mismo estado: no se reescribe"


def test_625_el_escritor_unico_de_frontmatter_no_altera_otras_claves_y_dice_no_pude(tmp_path):
    """#625 — `_set_lista_de_mapas` borraba toda línea en blanco del frontmatter, y la de adentro de
    un escalar entrecomillado es parte del VALOR (#474): medido en una instancia, 72 de 945
    escrituras cambiaban el `bibtex` de otra clave. El escritor único reemplaza en su lugar y deja el
    resto byte a byte. Y sus tres respuestas no se confunden: sin frontmatter o con un resultado que
    no parsea es `None` (no pude), nunca un frontmatter inventado (el fallback viejo)."""
    import yaml
    bib = yaml.safe_dump({"bibtex": "@a{x,\n}\n"}, allow_unicode=True).rstrip("\n")
    f = tmp_path / "n.md"
    f.write_text(f"---\nbibcode: X\n{bib}\nno_vista:\n- sujeto: a\n  motivo: m\ntags: [paper]\n---\n"
                 "cuerpo\n", encoding="utf-8")
    antes = cfg.split_fm(f.read_text(encoding="utf-8"))
    assert cfg.stamp_fm_fields(f, {"no_vista": [{"sujeto": "b", "motivo": "n"}]}) is True
    despues = cfg.split_fm(f.read_text(encoding="utf-8"))
    assert despues["bibtex"] == antes["bibtex"] and despues["tags"] == ["paper"]
    assert despues["no_vista"] == [{"sujeto": "b", "motivo": "n"}]
    assert f.read_text(encoding="utf-8").index("no_vista:") < f.read_text(encoding="utf-8").index("tags:")
    assert cfg.stamp_fm_fields(f, {"no_vista": [{"sujeto": "b", "motivo": "n"}]}) is False
    previo = f.read_text(encoding="utf-8")
    assert cfg.write_fm_blocks(f, {"tags": "tags: [roto"}) is None
    assert f.read_text(encoding="utf-8") == previo
    sin = tmp_path / "s.verif.md"
    sin.write_text("## Verificación de citas\n", encoding="utf-8")
    assert cfg.stamp_fm_fields(sin, {"retracted": True}) is None
    assert sin.read_text(encoding="utf-8") == "## Verificación de citas\n"


def test_bibtex_fields_lee_las_tres_formas_de_valor():
    """`{…}`, `"…"` y pelado (un año va sin llaves). Y desenvuelve las llaves de protección: ADS
    escribe `title = "{A Jupiter-mass…}"`, y comparar eso crudo contra el `title` del frontmatter
    daría la discrepancia que el chequeo de #397 existe para NO inventar."""
    entrada = ('@ARTICLE{k,\n  year = 2004,\n  title = "{Identifiability Issues}",\n'
               '  doi = {10.1109/LSP.2004.836989},\n  author = {{Davies}, Mike},\n}\n')
    campos = cfg.bibtex_fields(entrada)
    # #460 — el agrupamiento se CONSERVA: lo pela `fold_tex`, que lo necesita para saber dónde
    # termina un comando. El plegador se aplica sobre el markup intacto.
    assert campos == {"year": "2004", "title": "{Identifiability Issues}",
                      "doi": "10.1109/LSP.2004.836989", "author": "{Davies}, Mike"}
    assert cfg.bibtex_fields("") == {} and cfg.bibtex_fields("sin nada") == {}


def test_is_ads_bibcode_no_confunde_una_clave_sintetica():
    """#399 — `BIBCODE_LIKE_RE` es la heurística LAXA de los wikilinks (`^\\d{4}[A-Za-z]`) y una
    clave sintética `AAAA+Autor` la pasa. Un bibcode de ADS son **19 caracteres exactos**, y la
    diferencia no es cosmética: mandar las sintéticas al export de ADS devuelve 404 para el lote
    entero, y la corrida lo anunciaba como caída de red sobre papers que sí se evaluaron bien."""
    assert cfg.is_ads_bibcode("1995Natur.378..355M")
    assert not cfg.is_ads_bibcode("2011Naik") and not cfg.is_ads_bibcode("1998HyvarinenICANN")
    assert not cfg.is_ads_bibcode("") and not cfg.is_ads_bibcode(None)
    assert not cfg.is_ads_bibcode("x" * 19), "la forma también: 19 caracteres cualesquiera no basta"
    # #583: sintética de 19 caracteres justos; el bibcode termina en inicial mayúscula o `.`
    assert not cfg.is_ads_bibcode("1999HyvarinenSurvey")
    assert cfg.is_ads_bibcode("2016arXiv160605535.") and cfg.is_ads_bibcode("2023ApJ...900..123X")


def test_catalog_compare_key_pliega_los_DOS_marcados():
    """#400 — el `title:` del frontmatter trae el HTML del catálogo ADS y la exportación BibTeX el
    TeX: el MISMO título en dos marcados. Medido sobre los 7 primeros hallazgos de la categoría de
    #397, **3** eran esto, o sea que todo título con un subíndice o un `&` era un hallazgo
    permanente. Se pliegan los dos lados, así que ningún marcado gana."""
    for html, tex in (("Detecting H<SUB>2</SUB>O with CRIRES+", "Detecting H$_2$O with CRIRES+"),
                      ("sub-m s<SUP>-1</SUP>", "sub-m s$^-1$"),
                      ("Ca II H&amp;K", r"Ca II H\&K"),
                      ("Two companions to <ASTROBJ>HD 108147</ASTROBJ>", "Two companions to HD 108147")):
        assert cfg.catalog_compare_key(html) == cfg.catalog_compare_key(tex), (html, tex)
    # Y sigue distinguiendo lo que ES distinto: el acierto real de la categoría fue un paper con el
    # título de OTRO paper, y plegar markup no puede taparlo.
    assert cfg.catalog_compare_key("Spitzer observations of GJ 436b") != \
        cfg.catalog_compare_key("Spitzer observations of HD189733b")


def test_fold_tex_no_es_un_renderizador_y_deja_lo_que_no_entiende():
    """No resuelve TeX: quita los delimitadores de sub/superíndice conservando el dígito —la misma
    decisión que `clean_catalog_markup` toma para `<SUB>`— y desescapa lo que BibTeX escapa. Lo que
    no reconoce queda como está, y entonces la comparación dice «distinto»: un falso positivo se lee
    una vez, un silencio no se lee nunca."""
    assert cfg.fold_tex("H$_2$O") == "H2O"
    assert cfg.fold_tex(r"m s$^{-1}$") == "m s-1"
    assert cfg.fold_tex(r"Ca II H\&K") == "Ca II H&K"
    # ⛔ #459 — TODO comando TeX se pliega, no una lista corta: con la lista, `\ensuremath` se iba
    # y el `\alpha`/`\oplus` de adentro quedaba como PALABRA contra el `α`/`⊕` del catálogo, que
    # `method_key` descarta por no ser alfanumérico ASCII. Medido: 9 de 10 hallazgos de la
    # categoría eran el mismo título en dos codificaciones.
    assert cfg.fold_tex(r"9.2 M$_{{\ensuremath{\oplus}}}$") == "9.2 M_"
    assert cfg.fold_tex(r"Cram{\'e}r-Rao") == "Cramer-Rao", "el acento deja la letra"
    assert cfg.fold_tex(r"H\&K") == "H&K", r"⛔ `\&` es un ESCAPE, no un acento: el `&` se conserva"
    assert cfg.fold_tex("") == "" and cfg.fold_tex(None) is None
    assert cfg.fold_tex(2020) == 2020, "lo que no es un string vuelve como está"


def test_txt_slug_resuelve_bajo_cualquier_slug_con_precedencia(toy_vault):
    """#405 — el gemelo de `pdf_slug`, para la misma población y por el mismo motivo: #305 corrigió la
    resolución del PDF entre slugs y dejó el `.txt` resuelto SÓLO bajo el slug del sujeto, así que el
    prompt decía «no hay índice» sobre 26 de 208 reclamos de tema cuyo `.txt` está bajo otro slug.
    Misma precedencia declarada: el preferido, después el menor, nunca según el orden de ingesta."""
    for slug in ("zeta", "ica"):
        (cfg.FULLTEXT / slug).mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / slug / "2002Cardoso.txt").write_text("x", encoding="utf-8")
    assert cfg.txt_slug("2002Cardoso") == "ica", "sin preferencia, el menor: determinista"
    assert cfg.txt_slug("2002Cardoso", "zeta") == "zeta", "el preferido, si está"
    assert cfg.txt_slug("2002Cardoso", "no_existe") == "ica", "cae al menor, no a None"
    assert cfg.txt_slug("2020nada") is None
    assert cfg.txt_slug("2020nada", "ica") is None, "el preferido sin copia tampoco inventa"


def test_crossref_years_devuelve_print_primero_y_todos(tmp_path):
    """#414 — `issued` es el MÁS TEMPRANO de print y online, así que para un online-first no es el
    año de la cita. La función devuelve TODOS los que Crossref publica, print primero, y es la
    ÚNICA implementación de la regla: la llaman `check_sources` (el cruce de #353) y
    `fetch_bibtex` (el filtro de candidatos por DOI), que llevaba el mismo defecto."""
    assert cfg.crossref_years({"issued": {"date-parts": [[2007, 6, 27]]},
                               "published-online": {"date-parts": [[2007, 6, 27]]},
                               "published-print": {"date-parts": [[2008, 6]]}}) == [2008, 2007]
    assert cfg.crossref_years({"issued": {"date-parts": [[2011]]}}) == [2011], "sin print, `issued`"
    assert cfg.crossref_years({"issued": {"date-parts": [["1997-06"]]}}) == [1997], "año-mes string"
    assert cfg.crossref_years({}) == [], "sin fechas no se inventa ninguna"
    assert cfg.crossref_years({"issued": {"date-parts": [[None]]}}) == []
    assert cfg.crossref_years({"issued": {"date-parts": [[99]]}}) == [], "99 no es un año"


def test_abstract_pending_distingue_el_hueco_del_schema_viejo():
    """#413 — la regla la llaman `--fill-abstracts` y el cosechador, y estaba escrita dos veces.
    Distingue tres estados: sin sección (schema pre-#277, lo arregla `--restamp-abstracts`), con
    el placeholder (hueco de contenido) y con un abstract real, que no se pisa nunca."""
    cab = "---\ntags: [paper]\n---\n\n"
    assert not cfg.abstract_pending(cab + "# Nota\n"), "sin sección no es «pendiente»: es otro estado"
    assert cfg.abstract_pending(cab + f"## Abstract\n{cfg.ABSTRACT_PLACEHOLDER}\n")
    assert not cfg.abstract_pending(cab + "## Abstract\nUn abstract de catálogo.\n")
    assert not cfg.abstract_pending(cab + "## Abstract\n" + "x" * 300 + f"\n{cfg.ABSTRACT_PLACEHOLDER}\n"), \
        "el placeholder se busca en la CABEZA: más abajo es prosa que lo menciona"


def test_set_fm_scalar_reemplaza_agrega_y_REHUSA_romper_el_frontmatter(toy_vault, tmp_path,
                                                                        capsys):
    """⛔ #436 — una sola implementación de «escribir un escalar del frontmatter»: el repo ya tenía
    `make_notes._set_campo` (reemplaza, y **no hace nada** si la clave falta) y el reemplazo-o-append
    que `stamp_pdf` escribe a mano dos veces. La tercera copia habría sido la cuarta.

    Y lleva la guarda de #244/#222: se re-parsea y **no se escribe** si el frontmatter dejó de
    parsear — una nota así evade TODOS los chequeos de su tipo, en silencio."""
    f = tmp_path / "n.md"
    f.write_text("---\nbibcode: 2020X\npdf_source: eprint\n---\n\n## Abstract\n\nx\n",
                 encoding="utf-8")
    assert cfg.set_fm_scalar(f, "pdf_source", "publisher") is True
    assert cfg.split_fm(f.read_text(encoding="utf-8"))["pdf_source"] == "publisher"
    assert cfg.set_fm_scalar(f, "pdf_source", "publisher") is False, "idempotente por contenido"
    # la clave que NO está: `crear` es lo que los dos llamadores discuten, y por eso es parámetro
    assert cfg.set_fm_scalar(f, "pdf_sha", "abc1234567", crear=False) is False
    assert "pdf_sha" not in f.read_text(encoding="utf-8")
    assert cfg.set_fm_scalar(f, "pdf_sha", "abc1234567") is True
    assert cfg.split_fm(f.read_text(encoding="utf-8"))["pdf_sha"] == "abc1234567"
    # ⛔ la guarda: un valor que rompe el YAML no se escribe, y se dice cuál nota y cuál campo
    antes = f.read_bytes()
    assert cfg.set_fm_scalar(f, "title", "[sin cerrar") is False
    assert f.read_bytes() == antes
    assert "sin parsear" in capsys.readouterr().out
    # ⚠ la guarda compara contra el ANTES: sobre una nota que YA no parseaba, escribir no la deja
    # peor y no se rehúsa (el frontmatter roto lo bloquea el lint, que es su detector)
    roto = tmp_path / "roto.md"
    roto.write_text("---\nbibcode: 2020X\ntitle: [sin cerrar\n---\n\nx\n", encoding="utf-8")
    assert cfg.split_fm(roto.read_text(encoding="utf-8")) == {}, "la premisa: ya estaba roto"
    assert cfg.set_fm_scalar(roto, "pdf_sha", "abc1234567") is True
    assert "pdf_sha: abc1234567" in roto.read_text(encoding="utf-8")
    # sin frontmatter no hay dónde escribir (y no se inventa uno)
    suelto = tmp_path / "suelto.md"
    suelto.write_text("sin frontmatter\n", encoding="utf-8")
    assert cfg.set_fm_scalar(suelto, "x", "1") is False
    assert suelto.read_text(encoding="utf-8") == "sin frontmatter\n"


def test_pdf_page_count_cuenta_con_pdfinfo_y_declara_los_TRES_no_evaluables(monkeypatch, tmp_path):
    """#437 — UNA implementación del conteo de páginas: el `pdf_paginas` del cosechador lo hacía
    inline y el reemplazo de PDF necesita el mismo número para la otra mitad de la misma pregunta
    (la copia entrante puede ser PEOR: 7 páginas sin Supplementary contra 33). `None` es
    desconocido —sin binario, corrida fallida, sin línea `Pages:`— nunca «cero páginas» (D-43)."""
    import shutil, subprocess
    from types import SimpleNamespace
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    monkeypatch.setattr(shutil, "which", lambda _c: "/usr/bin/pdfinfo")
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stdout="Title: x\nPages:           33\n"))
    assert cfg.pdf_page_count(pdf) == (33, "")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="Title: x\n"))
    n, why = cfg.pdf_page_count(pdf)
    assert n is None and "no devolvió" in why
    def _explota(*a, **k):
        raise OSError("boom")
    monkeypatch.setattr(subprocess, "run", _explota)
    n, why = cfg.pdf_page_count(pdf)
    assert n is None and "OSError" in why
    monkeypatch.setattr(shutil, "which", lambda _c: None)
    n, why = cfg.pdf_page_count(pdf)
    assert n is None and why.startswith("sin `pdfinfo`"), \
        "sin el binario se dice ESO (poppler-utils), no «no se pudo correr»: piden acciones distintas"


def test_subject_slug_resuelve_el_NOMBRE_con_el_que_una_nota_reclama(monkeypatch):
    """⛔ #435 — las dos mitades de la bóveda hablan idiomas distintos: un reclamo lleva el NOMBRE
    (`stars[]`, `thesis_links[]`, `vistas[].sujeto`, `refuta`) y el registro, la clave de config y
    `--drop-core` van por SLUG. Cruzar un reclamo contra la curación exige saltar esa brecha, y
    saltarla a mano es lo que hacía que `refuta: ["GJ 581"]` no encontrara la firma de `gj_581`."""
    # ⛔ el doble con la forma REAL de `stars.yaml` (la de `conftest.STARS`): la CLAVE es el nombre
    # canónico y el slug es un campo. Indexado por slug y con `name` —la forma de `themes.yaml`—
    # el test pasaba con la función devolviendo el nombre (regla de método nº 2: el doble con
    # otro contrato esconde el bug en la diferencia; #435 devuelto por la instancia por esto).
    monkeypatch.setattr(cfg, "load_stars", lambda: {
        "GJ 581": {"slug": "gj_581", "aliases": ["HO Lib", "Gl 581"]},
        "tau Cet": {"slug": "tau_cet"}})
    monkeypatch.setattr(cfg, "load_themes", lambda: {
        "ica-ruido": {"concept": "ICA con ruido", "title": "Noisy ICA"}})
    assert cfg.subject_slug("GJ 581") == "gj_581"
    assert cfg.subject_slug("  gj   581  ") == "gj_581", \
        "whitespace colapsado y casefold: la vista escribe el nombre a mano"
    assert cfg.subject_slug("gj581") is None, "pero NO se adivina: sin el espacio es otro nombre"
    assert cfg.subject_slug("HO Lib") == "gj_581", "un alias también es un nombre de reclamo"
    assert cfg.subject_slug("gj_581") == "gj_581", "y el slug se resuelve a sí mismo"
    assert cfg.subject_slug("ICA con ruido") == "ica-ruido"
    assert cfg.subject_slug("noisy ica") == "ica-ruido", "casefold: el `title` también reclama"
    assert cfg.subject_slug("Sujeto Que No Existe") is None
    # el nombre vacío sale ANTES de tocar la config: esto se llama por fila de una superficie que
    # barre la bóveda, así que el early-out es la diferencia entre 0 y N lecturas de `stars.yaml`
    def _explota():
        raise AssertionError("no se lee la config para un nombre vacío")
    monkeypatch.setattr(cfg, "load_stars", _explota)
    monkeypatch.setattr(cfg, "load_themes", _explota)
    assert cfg.subject_slug("") is None and cfg.subject_slug(None) is None
    assert cfg.subject_slug("   ") is None


def test_declared_scopes_enumera_los_DOS_legs_de_la_autoridad(monkeypatch):
    """#312/#382 — el `alcance` vigente vive en `sources[]` de un tema y en el `extra_core` de temas
    y estrellas. ⛔ #435 — se enumera UNA vez: `restamp_scope` lo hacía inline y la superficie de
    propuestas necesita leer exactamente el mismo valor, así que dos enumeraciones de la misma
    autoridad serían la familia de defectos que este repo mide como la más grande suya."""
    monkeypatch.setattr(cfg, "load_themes", lambda: {
        "ica": {"sources": [{"key": "2010CJ", "alcance": "caps. 1-3", "unidad_cita": "pagina"},
                            {"key": "", "alcance": "sin key: no se puede apuntar"},
                            "no soy un mapa"],
                "extra_core": [{"bibcode": "2011Naik", "via": "usuario", "motivo": "m",
                                "alcance": "§2", "unidad_cita": "seccion"}]},
        "vacio": {}})
    monkeypatch.setattr(cfg, "load_stars", lambda: {          # clave = NOMBRE, slug adentro (#435)
        "GJ 581": {"slug": "gj_581",
                   "extra_core": [{"bibcode": "2009M", "via": "usuario", "motivo": "m",
                                   "unidad_cita": "pagina", "alcance": "cap. 4"}]}})
    d = cfg.declared_scopes()
    assert d["2010CJ"][:2] == ("caps. 1-3", "pagina") and "sources[]" in d["2010CJ"][2]
    assert d["2011Naik"][:2] == ("§2", "seccion") and "themes.yaml" in d["2011Naik"][2]
    assert d["2009M"][:2] == ("cap. 4", "pagina") and "stars.yaml" in d["2009M"][2]
    assert "`gj_581`" in d["2009M"][2], "la procedencia lleva el SLUG, no la clave (#435)"
    assert "" not in d, "sin `key` no hay a qué nota apuntar"
    monkeypatch.setattr(cfg, "load_themes", lambda: {})
    monkeypatch.setattr(cfg, "load_stars", lambda: {})
    assert cfg.declared_scopes() == {}


def test_declared_pdf_sources_junta_lo_declarado_y_rechaza_lo_que_no_es_vocabulario(monkeypatch, capsys):
    """#415 — el carril `sources:` es el único que puede declarar la procedencia de un PDF que
    trajo el usuario, y el valor NO es re-derivable para esa población. Un valor fuera del
    vocabulario cerrado NO se escribe: caería por el `else` de todo `== "eprint"` en silencio
    (#296), que es justo lo que el campo decide."""
    # #660 — `config_items` also reads the `extra_core` of stars (#479): without this the test
    # read the vault's REAL `stars.yaml` and failed on an instance that declares `pdf_source` there.
    monkeypatch.setattr(cfg, "load_stars", lambda: {})
    monkeypatch.setattr(cfg, "load_themes", lambda: {
        "ica-ruido": {"sources": [{"key": "1997Wentzell", "pdf_source": "publisher"},
                                  {"key": "2000Ikeda", "pdf_source": "revista"},
                                  {"key": "2013Voss"},
                                  {"key": "", "pdf_source": "ads"},
                                  "no soy un mapa"]},
        "ica": {"sources": [{"key": "2011Naik", "pdf_source": "eprint"}]}})
    assert cfg.declared_pdf_sources() == {"1997Wentzell": "publisher", "2011Naik": "eprint"}
    assert "fuera del vocabulario" in capsys.readouterr().out, "el typo se NOMBRA, no se calla"
    monkeypatch.setattr(cfg, "load_themes", lambda: {})
    assert cfg.declared_pdf_sources() == {}


def test_479_extra_core_declara_pdf_source_por_los_DOS_carriles(monkeypatch, capsys):
    """#479 — #415 cubrió `sources:` y el otro carril que trae PDFs del usuario (`extra_core`,
    bibcode ADS, PDF puesto a mano en `raw/pdfs/`) quedaba `null` para siempre: 22 de 59. UNA
    enumeración (`config_items`) para los dos; el valor fuera de vocabulario se avisa y no se
    escribe (#296); ante la misma clave en dos carriles gana la primera declaración."""
    monkeypatch.setattr(cfg, "load_themes", lambda: {
        "ica-ruido": {"sources": [{"key": "1997Wentzell", "pdf_source": "publisher"}],
                      "extra_core": [{"bibcode": "1999ISPL....6..145H", "via": "usuario",
                                      "motivo": "m", "pdf_source": "publisher"},
                                     {"bibcode": "2000NN.....13..411H", "via": "usuario",
                                      "motivo": "m", "pdf_source": "revista"},
                                     {"bibcode": "1997Wentzell", "via": "usuario", "motivo": "m",
                                      "pdf_source": "eprint"},
                                     {"bibcode": "2013Sin", "via": "usuario", "motivo": "m"}]}})
    monkeypatch.setattr(cfg, "load_stars", lambda: {
        "tau Cet": {"slug": "tau_cet",
                    "extra_core": [{"bibcode": "1995Natur.378..355M", "via": "triage",
                                    "motivo": "m", "pdf_source": "ads"}]}})
    assert cfg.declared_pdf_sources() == {"1997Wentzell": "publisher",
                                          "1999ISPL....6..145H": "publisher",
                                          "1995Natur.378..355M": "ads"}
    out = capsys.readouterr().out
    assert "extra_core de `ica-ruido` (themes.yaml) / `2000NN.....13..411H`" in out and "fuera del vocabulario" in out
    assert cfg.config_rail("1995Natur.378..355M") == "extra_core de `tau_cet` (stars.yaml)"
    assert cfg.config_rail("1997Wentzell") == "sources[] de `ica-ruido`", "la primera declaración"
    assert cfg.config_rail("2020nadie") is None
    # y el snippet que pega el triage trae la clave vacía (= desconocido, se ignora) con el vocabulario
    import yaml
    snippet = cfg.extra_core_snippet([{"bibcode": "2020x....1A"}], via="triage")
    assert "pdf_source:" in snippet and "|".join(cfg.PDF_SOURCE_OK) in snippet
    llenado = snippet.replace(cfg.EXTRA_CORE_MOTIVO_PLACEHOLDER, "es core")   # #623: el `<…>` aborta
    assert cfg.load_extra_core(yaml.safe_load(llenado), entry="t")[0].get("pdf_source") is None


#: Exportación REAL de Crossref para `10.1002/hbm.20432`, traída con
#: `curl -H "Accept: application/x-bibtex" https://doi.org/10.1002/hbm.20432` el 2026-09-06.
#: Regla de método nº 1: el parser se prueba contra lo que el servicio manda, no contra un doble
#: multilínea que el parser ya entendía — que es exactamente cómo #397 pasó ciego sobre Crossref.
CROSSREF_REAL = """@article{Yang_2007, title={Ranking and averaging independent component analysis by reproducibility (RAICAR)}, volume={29}, ISSN={1097-0193}, url={http://dx.doi.org/10.1002/hbm.20432}, DOI={10.1002/hbm.20432}, number={6}, journal={Human Brain Mapping}, publisher={Wiley}, author={Yang, Zhi and LaConte, Stephen and Weng, Xuchu and Hu, Xiaoping}, year={2007}, month=June, pages={711–725} }"""


def test_bibtex_fields_parsea_el_export_de_UNA_LINEA_de_crossref():
    """#418 — ADS y DataCite exportan un campo por línea; Crossref exporta la entrada ENTERA en una
    sola. El regex anclado a línea devolvía `{}`, y `check_paper_bibtex` lee un parseo vacío como
    ACUERDO («lo que una de las dos no dice no es una discrepancia»), así que el chequeo de #397
    estaba ciego sobre toda esa población: 30 de 30 entradas `crossref` sin `year`, `doi` ni
    `title` en una bóveda real. El falso limpio de D-43 dentro del chequeo creado para no
    producirlo."""
    f = cfg.bibtex_fields(CROSSREF_REAL)
    assert f["year"] == "2007", "el año online-first que #414 dejó invisible"
    assert f["doi"] == "10.1002/hbm.20432"
    assert f["title"].startswith("Ranking and averaging independent component analysis")
    assert f["author"].startswith("Yang, Zhi and LaConte")
    assert f["pages"] == "711–725", "y el guión largo, que es lo que #419 corrompía"


def test_bibtex_fields_sigue_parseando_el_MULTILINEA_y_la_coma_protegida():
    """La otra mitad de la población (ADS, DataCite) no se puede romper al arreglar la primera, y
    una coma DENTRO de llaves o comillas no parte un campo: `title = "{A Jupiter-mass companion, at
    last}"` es un campo, no dos."""
    ads = ('@ARTICLE{2000Mayor,\n'
           '       author = {{Mayor}, Michel and {Queloz}, D.},\n'
           '        title = "{A Jupiter-mass companion, at last}",\n'
           '         year = 2000,\n'
           '        pages = {355-359},\n}')
    f = cfg.bibtex_fields(ads)
    assert f["title"] == "{A Jupiter-mass companion, at last}", \
        "la coma protegida no parte el campo (y el agrupamiento se conserva, #460)"
    assert f["author"] == "{Mayor}, Michel and {Queloz}, D." and f["year"] == "2000"
    assert cfg.fold_tex(f["author"]) == "Mayor, Michel and Queloz, D.", "el pelado es de `fold_tex`"
    assert cfg.bibtex_fields("") == {} and cfg.bibtex_fields("@article{solo_la_clave}") == {}


def test_norm_simbad_id_saca_el_PREFIJO_DE_TIPO_y_es_una_sola_implementacion():
    """#422 — SIMBAD antepone el tipo (`V*`, `NAME`, `NAME-IAU`) y los papers no lo escriben. Había
    DOS normalizaciones, ya divergentes, y las dos fallaban: `lint._norm_alias` sacaba el `*` y no
    la `V` (`vholib`), `fetch_ground_truth._norm_id` no sacaba ninguno (`v*holib`). Cada una
    alimentaba UN lado del mismo chequeo (#82), así que el mismo identificador salía a la vez como
    FALTANTE (backlog) y como AJENO (WARN), sin declaración que apagara las dos.

    Y lo que el backlog proponía degradaba el recall: `aliases:` alimenta `build_query`, y medido
    contra ADS el 2026-09-06 `AU Mic` → 406 resultados y `V* AU Mic` → 0."""
    pares = [("V* HO Lib", "HO Lib"), ("V* AU Mic", "AU Mic"), ("V* eps Eri", "eps Eri"),
             ("NAME Proxima Cen", "Proxima Cen"), ("NAME-IAU Orkaria", "Orkaria"),
             ("HD  40307", "HD 40307")]
    for simbad, paper in pares:
        # las dos mitades del chequeo llaman a esta misma función (#675: salieron sus delegadores)
        assert cfg.norm_simbad_id(simbad) == cfg.norm_simbad_id(paper), (simbad, paper)
    # ⛔ y no muerde un nombre que sólo EMPIEZA como un prefijo: el corte exige separador
    assert cfg.norm_simbad_id("NAMELESS") == "nameless"
    assert cfg.norm_simbad_id("Vega") == "vega" and cfg.norm_simbad_id("GJ 581") == "gj581"
    assert cfg.norm_simbad_id(None) == "" and cfg.norm_simbad_id("") == ""


def test_arxiv_stamp_id_sale_del_MISMO_match_que_la_version():
    """#426 — el regex capturaba dos grupos y el lector devolvía sólo el segundo, así que la misma
    lectura de disco que estampa `pdf_source: eprint` + `eprint_version` tenía el `arxiv_id` en la
    mano y lo tiraba. Medido: de 176 notas `eprint`, 14 sin `arxiv_id` y 13 recuperables de su
    propio `.txt`, sin bajar nada.

    Lo que hace al id tan confiable como la versión es que salen del MISMO match: el alcance de dos
    páginas (AUD-164 / INV-29) existe justamente para no levantar los `arXiv:` de la bibliografía,
    que son de otros trabajos."""
    t = "arXiv:2306.11263v2 [astro-ph.EP] 5 Jan 2023\n\nTítulo\n"
    assert cfg.arxiv_stamp(t) == "v2" and cfg.arxiv_stamp_id(t) == "2306.11263"
    viejo = "arXiv:astro-ph/0201234 14 Jan 2002 blah"
    assert cfg.arxiv_stamp(viejo) == "" and cfg.arxiv_stamp_id(viejo) == "astro-ph/0201234", \
        "el id viejo con slash, y sin versión: `''` no es `None` y esa distinción decide pdf_source"
    assert cfg.arxiv_stamp("sin sello") is None and cfg.arxiv_stamp_id("sin sello") is None
    # ⛔ el mismo alcance acotado: un `arXiv:` de la bibliografía, tres páginas más abajo, NO cuenta
    lejos = "portada\n" + "x" * 5000 + "\f" + "p2\n" + "y" * 5000 + "\f" + "arXiv:9999.99999v1 [astro-ph.EP] 1 Jan 2099\n"
    assert cfg.arxiv_stamp_id(lejos) is None and cfg.arxiv_stamp(lejos) is None


# ── #441 · el sha anterior de un artefacto de `raw/` está en git ─────────────────────────────────

def _git(root, *args):
    import subprocess
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True)


def _repo_con_reemplazo(toy_vault, bib="1998Cardoso", slug="ica", oid_viejo="2b" * 32, oid_nuevo="9d" * 32):
    """Un repo con el PDF como POINTER de git-lfs, commiteado dos veces: el reemplazo del 09-10."""
    root = toy_vault.ROOT
    _git(root, "init", "-q"); _git(root, "config", "user.email", "t@t"); _git(root, "config", "user.name", "t")
    (cfg.PDFS / slug).mkdir(parents=True, exist_ok=True)
    pdf = cfg.PDFS / slug / f"{bib}.pdf"
    pdf.write_text(f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid_viejo}\nsize 10\n")
    rel = pdf.relative_to(root).as_posix()
    _git(root, "add", rel); _git(root, "commit", "-q", "-m", "preprint")
    pdf.write_text(f"version https://git-lfs.github.com/spec/v1\noid sha256:{oid_nuevo}\nsize 12\n")
    _git(root, "add", rel); _git(root, "commit", "-q", "-m", "publicado")
    return pdf


def test_previous_blob_sha10_lee_el_POINTER_del_padre(toy_vault, monkeypatch):
    """⛔ #441 — un dato que el repo ya tiene no se le pide al operador: `raw/` es inmutable y
    versionado, así que el reemplazo es un commit que modificó el archivo. Con git-lfs el blob es un
    pointer y `sha10` es el PREFIJO de su `oid` (los dos son sha256 del contenido): alcanza el
    pointer, aunque el objeto LFS no esté en local. Medido: 15 de 15 recuperados, ninguno `?`."""
    pdf = _repo_con_reemplazo(toy_vault)
    sha, why = cfg.previous_blob_sha10(pdf)
    assert (sha, why) == ("2b" * 5, "")
    # un blob que NO es pointer se hashea: mismo `sha10` que el framework usa en `pdf_sha`
    root = toy_vault.ROOT
    otro = cfg.PDFS / "ica" / "2001Otro.pdf"
    otro.write_bytes(b"%PDF-1.4\nviejo\n"); _git(root, "add", "-A"); _git(root, "commit", "-q", "-m", "a")
    otro.write_bytes(b"%PDF-1.4\nnuevo\n"); _git(root, "add", "-A"); _git(root, "commit", "-q", "-m", "b")
    assert cfg.previous_blob_sha10(otro) == (lb.sha10(b"%PDF-1.4\nviejo\n"), "")
    # sin modificación en la historia NO hubo reemplazo, y se dice (no es «se perdió»)
    solo = cfg.PDFS / "ica" / "2005Solo.pdf"
    solo.write_bytes(b"%PDF-1.4\nunico\n"); _git(root, "add", "-A"); _git(root, "commit", "-q", "-m", "c")
    sha, why = cfg.previous_blob_sha10(solo)
    assert sha is None and "NO hubo reemplazo" in why
    sha, why = cfg.previous_blob_sha10(Path("/tmp") / "afuera.pdf")
    assert sha is None and "fuera del repo" in why
    # `git show` que falla en el padre (p. ej. objeto ausente): no evaluable con motivo, nunca «?»
    import subprocess as _sp
    real = _sp.run
    def _falla_show(cmd, **kw):
        if "show" in cmd:
            return type("R", (), {"returncode": 128, "stdout": b""})()
        return real(cmd, **kw)
    monkeypatch.setattr(_sp, "run", _falla_show)
    sha, why = cfg.previous_blob_sha10(pdf)
    assert sha is None and "no se pudo leer la versión anterior" in why


def test_header_block_es_UNA_definicion_de_la_cabecera_estampada():
    """#444 — el blockquote que contiene `GENERATOR_LINE`, con las líneas `>` contiguas alrededor:
    lo reconocen las cirugías de cabecera de `make_notes` (INV-15) y `lint.prose_changed_since`,
    que hasta #444 contaba la cabecera estampada como prosa cambiada (4 «stale» falsos por correr
    el backfill de #247)."""
    assert cfg.header_block("sin cabecera") is None
    assert cfg.header_block(f"> uno\n{cfg.GENERATOR_LINE}1._\n> tres\n\nprosa") == (0, 44)
    texto = f"# T\n\n{cfg.GENERATOR_LINE}1._\n\n> otro blockquote suelto\n"
    ini, fin = cfg.header_block(texto)
    assert texto[ini:fin] == f"{cfg.GENERATOR_LINE}1._\n", "sólo las contiguas: el blockquote de después no"
    # #444 devuelto — la cabecera de ANTES del backfill de #247: aviso de capa LLM sin generador.
    # Anclado sólo en `GENERATOR_LINE` daba None de ese lado, y el diff era el blockquote entero.
    vieja = "> ⚠ **Capa LLM — revisar antes de citar.** La prosa es síntesis.\n\n## Síntesis\n"
    assert cfg.header_block(vieja) == (0, len(vieja.split("\n")[0]) + 1)
    assert cfg.header_block("> _Estado — búsqueda 2026-01-01_\n") is not None
    assert cfg.header_block("> _Ground-truth — NEA_\n") is not None
    assert cfg.header_block("> un blockquote cualquiera\n") is None, "sin marca estampada no es cabecera"


def test_fm_bounds_devuelve_los_offsets_del_bloque_YAML():
    """AUD-147 — el par `(ini, fin)` del bloque YAML para una cirugía `text[:ini] + head + text[fin:]`;
    `None` sin frontmatter. (Testeada desde acá porque #439 lo pide: la primera llamada desde un
    test vivía en `test_lint.py`, y `--dirigida scripts/lib_config.py` no la veía.)"""
    t = "---\nbibcode: x\n---\n\ncuerpo\n"
    assert cfg.fm_bounds(t) == (4, 14) and t[4:14] == "bibcode: x"
    assert cfg.fm_bounds("sin frontmatter") is None
    assert cfg.fm_bounds("---\nbibcode: x\n--- \n\ncuerpo\n") == (4, 14), \
        "el delimitador de cierre con espacio final es una LÍNEA `---`, como para `split_fm`"



def test_bibcode_slugs_enumera_los_DOS_artefactos_por_separado(toy_vault):
    """#448 — los slugs de un bibcode son la UNIÓN de sus copias de PDF y de `.txt`, y las dos
    listas NO coinciden: D-18 trae el `.txt` al slug del sujeto sin el PDF. `pdf_slug`/`txt_slug`
    resuelven UNA copia para leer; esto enumera para ESCRIBIR (el reemplazo de PDF)."""
    assert cfg.bibcode_slugs("2015Voss") == {"pdf": set(), "txt": set()}
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "ica" / "2015Voss.pdf").write_bytes(b"%PDF")
    for slug in ("ica", "ica-ruido"):
        (cfg.FULLTEXT / slug).mkdir(parents=True, exist_ok=True)
        (cfg.FULLTEXT / slug / "2015Voss.txt").write_text("t", encoding="utf-8")
    assert cfg.bibcode_slugs("2015Voss") == {"pdf": {"ica"}, "txt": {"ica", "ica-ruido"}}
    assert cfg.bibcode_slugs("2099Nadie") == {"pdf": set(), "txt": set()}


def test_theme_core_es_UNA_combinacion_y_la_puerta_2_no_inventa_ceros():
    """⛔ #447 — `facet propia ∧ (puerta 2 ∨ global)` vivía sólo en `query_ads.classify_theme`; los
    dos lectores offline del corte de un tema aplicaban la lente GLOBAL. Acá la combinación es una
    función y la puerta 2 sólo abre con las DOS cosas conocidas (INV-87: `None` es «no sé»)."""
    assert cfg.gate2_open(30000, 2000) is True
    assert cfg.gate2_open(10, 2000) is False
    assert cfg.gate2_open(None, 2000) is False and cfg.gate2_open(30000, None) is False
    assert cfg.gate2_open(0, 0) is True, "umbral 0 declarado abre para todos"
    # sin la faceta propia no hay nada que mirar, ni con 30k citas ni con la lente astro
    assert cfg.theme_core(False, True, 30000, 2000) is False
    # con la faceta: cualquiera de las dos puertas
    assert cfg.theme_core(True, True, None, None) is True, "puerta 3 (lente global)"
    assert cfg.theme_core(True, False, 30000, 2000) is True, "puerta 2 (fundacional, sin astro)"
    assert cfg.theme_core(True, False, 10, 2000) is False
    assert cfg.theme_core(True, False, 30000, None) is False, "sin umbral declarado la puerta no abre"


def test_lens_core_text_aplica_la_regla_del_TEMA_cuando_la_lente_la_trae(capsys):
    """#447 — `lens_current(slug)` cuelga `regla_tema` (#106) y nadie la leía: el diff offline
    devolvía «saldría» el canon entero de un tema de método (medido: −45 en `ica`, −20 en
    `ica-ruido`, 9/9 `extra_core` de `icasso`)."""
    global_ = {"facets": {"rv": "radial velocity"}, "require": [], "min_facets": 1}
    tema = dict(global_, regla_tema={"facet": "independent component", "umbral": 2000})
    # sin regla: la global manda (comportamiento histórico)
    assert cfg.lens_core_text(global_, "independent component analysis", 30000) is False
    # con regla: el fundacional entra por la puerta 2 sin mencionar RV ni una vez
    assert cfg.lens_core_text(tema, "independent component analysis", 30000) is True
    assert cfg.lens_core_text(tema, "independent component analysis", 10) is False
    assert cfg.lens_core_text(tema, "independent component analysis", None) is False, "citas desconocidas ≠ 0, pero la puerta no abre"
    # la aplicación astro entra por la puerta 3 aunque tenga 3 citas
    assert cfg.lens_core_text(tema, "independent component of radial velocity", 3) is True
    # la lente global sola NO alcanza: sin la faceta propia no es core del tema
    assert cfg.lens_core_text(tema, "radial velocity survey", 30000) is False
    # regla sin umbral: la puerta 2 está apagada, la 3 sigue
    sin_umbral = dict(global_, regla_tema={"facet": "independent component"})
    assert cfg.lens_core_text(sin_umbral, "independent component analysis", 30000) is False
    assert cfg.lens_core_text(sin_umbral, "independent component of radial velocity", 1) is True
    # regla con `facet` que no compila: se dice y NO clasifica (misma doctrina que AUD-163)
    cfg._FACETAS_ROTAS.clear()
    rota = dict(global_, regla_tema={"facet": "(sin cerrar", "umbral": 1})
    assert cfg.lens_core_text(rota, "independent component of radial velocity", 5) is False
    assert "no compila" in capsys.readouterr().err
    # regla sin `facet` (tema sin lente propia): la global, como siempre
    assert cfg.lens_core_text(dict(global_, regla_tema={}), "radial velocity survey") is True


def test_lens_diff_offline_de_un_TEMA_usa_su_facet_y_su_puerta_2(toy_vault, monkeypatch):
    """#447 — el caso medido: un tema de método con `facet:` y `fundacional_min_citas`, cuyo canon
    no menciona RV. Con la lente global «saldría» todo; con la regla del tema, no sale nada que
    sea core por su propia regla."""
    write_yaml(cfg.OBJECTIVE_YAML, {"relevance": {"facets": {"rv": "radial velocity"},
                                                  "require": [], "min_facets": 1}})
    write_yaml(cfg.THEMES_YAML, {"ica": {"slug": "ica", "concept": "ICA",
                                         "facet": "independent component",
                                         "fundacional_min_citas": 2000}})
    def _nota(stem, titulo, citas):
        mk_note(cfg.PAPERS, stem, {"bibcode": stem, "tags": ["paper"],
                                   "thesis_links": ["ICA"], "title": titulo,
                                   "citation_count": citas}, "# t\n\n## Abstract\nx\n")
    _nota("1994Comon", "Independent component analysis, a new concept?", 30000)   # canon: puerta 2
    _nota("2020Astro", "Independent component analysis of radial velocity", 3)    # puerta 3
    _nota("2019Pocas", "Independent component analysis of EEG", 12)               # ninguna puerta
    _nota("2018Ajeno", "Radial velocity survey", 500)                              # sin la faceta
    salen, _sin = cfg.lens_diff_offline("ica")
    assert salen == ["2018Ajeno", "2019Pocas"], "el canon y la aplicación astro NO salen"


def test_curated_bibcodes_lee_el_extra_core_de_estrella_y_de_tema(toy_vault):
    """#447 — UNA lectura del `extra_core` del sujeto, por bibcode (#303), para los dos lectores
    del corte: el diff offline del lint y el `--dry-run`."""
    write_yaml(cfg.THEMES_YAML, {"ica": {"slug": "ica", "concept": "ICA",
                                         "extra_core": [{"bibcode": "1994Comon", "via": "usuario",
                                                         "fecha": "2026-08-28", "motivo": "canon"},
                                                        "1998Cardoso"]}})
    assert cfg.curated_bibcodes("ica") == {"1994Comon", "1998Cardoso"}
    assert cfg.curated_bibcodes("no_existe") == set()
    assert cfg.curated_bibcodes("test_star") == set(), "estrella sin extra_core"


def test_449_la_prosa_sobre_QUE_DOCUMENTO_hay_en_disco_se_cruza_contra_el_disco(toy_vault):
    """⛔ #449 — la afirmación sobre el ARTEFACTO no lleva `[[bibcode]]`, así que `verify-citations`
    la deja afuera por construcción (#213) y `contrast --validar` mira citas, no prosa sobre el
    disco. Medido: 43 salvedades en 31 notas seguían diciendo «el PDF en disco es el PREPRINT»
    después de que `replace_pdf` pusiera ahí la copia del editor — `lint` rc 0, `contrast
    --validar` rc 0, 0 pares vencidos."""
    pre = "El PDF en disco es el PREPRINT de arXiv (marca al margen), coherente con `pdf_source: eprint`."
    pub = "El PDF en disco es la VERSIÓN PUBLICADA del editor (A&A 696, A141) — NO el preprint."
    assert cfg.doc_claims_on_disk(pre) == [("preprint", pre)]
    assert cfg.doc_claims_on_disk(pub) == [("publicado", pub)], "la mención NEGADA no cuenta"
    assert cfg.doc_claims_on_disk("Una frase sin nada que ver.") == []
    assert cfg.doc_claims_on_disk("El archivo en disco pesa 3 MB.") == [], \
        "nombrar el disco no es afirmar QUÉ documento hay"
    assert cfg.doc_claims_on_disk("El preprint dice X (sin hablar del archivo).") == [], \
        "sin `disco` no es una afirmación sobre el artefacto"
    assert cfg.doc_claims_on_disk("En disco hay el preprint y la copia del editor.") == [], \
        "la línea ambigua se saltea: sobre-reportar en una nota correcta es la peor moneda"
    # ⛔ #449 devuelto — los CINCO falsos positivos que midió la instancia (5 hallazgos sobre 268
    # notas, precisión 0/5). Cada uno cierra una de las cuatro angosturas.
    assert cfg.doc_claims_on_disk(
        "Parámetros del disco de debris de HD 40307. Sin incertidumbres publicadas en esas tres "
        "columnas.") == [], "«disco» es palabra de dominio en una bóveda astro (disco de debris)"
    assert cfg.doc_claims_on_disk(
        "su disco ya estaba publicado (Lestrade et al. 2012)") == [], \
        "«disco» + «publicado» no predica sobre el archivo"
    assert cfg.doc_claims_on_disk(
        "## Traducción del abstract\n\nEl PDF en disco es el preprint.\n") == [], \
        "las SECCIONES_ESTAMPADAS no son prosa de la bóveda (#214)"
    assert cfg.doc_claims_on_disk(
        "⚠ La comparación es contra la copia publicada de [[2007A&A...469L..43U]] (en disco desde "
        "el 2026-09-12), así que la diferencia no es de versión.", "2008A&A...479..277B") == [], \
        "habla del PDF de OTRO paper: ambigua, se saltea"
    assert cfg.doc_claims_on_disk(
        "---\npdf_source: eprint\n# La copia de Science Express tiene 7 páginas; la versión\n"
        "# publicada dejaría esa afirmación sin fuente en disco. Acá el preprint es el documento\n"
        "# MÁS completo.\n---\n\nProsa.\n") == [], \
        "el frontmatter no es prosa, y el bloque —no la línea— es la unidad (#224)"
    assert cfg.doc_claims_on_disk(
        "El PDF en disco es la VERSIÓN PUBLICADA del editor\n(A&A 696, A141) — NO el preprint.") \
        == [("publicado", "El PDF en disco es la VERSIÓN PUBLICADA del editor")], \
        "la negación hard-wrapped una línea abajo cuenta: la unidad es el bloque (#224)"
    assert cfg.doc_claims_on_disk(
        "El PDF en disco es el PREPRINT de arXiv.\n\nEl documento en disco es la copia del "
        "editor.") == [("preprint", "El PDF en disco es el PREPRINT de arXiv."),
                       ("publicado", "El documento en disco es la copia del editor.")], \
        "la línea EN BLANCO cierra el bloque: dos párrafos son dos afirmaciones, no una ambigua"
    # los testigos, en su orden de precedencia
    import lib_blocks as lb
    firma = [{"fecha": "2026-09-11", "source": "publisher", "sha": "a", "sha_anterior": "b"}]
    (cfg.PDFS / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.PDFS / "ica" / "2020X.pdf").write_bytes(b"%PDF editor")
    sha = lb.sha10(b"%PDF editor")
    assert cfg.doc_on_disk({"pdf_source": "eprint", "pdf_reemplazo": firma, "pdf_sha": sha},
                           "2020X")[0] == "publicado", "la firma del reemplazo gana sobre un campo viejo"
    # AUD-433: UNA regla con `make_notes.signed_pdf_source` — la firma vale sólo si `pdf_sha` es el
    # del PDF en disco. Re-reemplazado a mano, la firma no describe nada y manda el campo.
    (cfg.PDFS / "ica" / "2020X.pdf").write_bytes(b"%PDF otro, puesto a mano")
    assert cfg.doc_on_disk({"pdf_source": "eprint", "pdf_reemplazo": firma, "pdf_sha": sha},
                           "2020X")[0] == "preprint", "firma vencida: no dice qué hay en disco"
    assert cfg.doc_on_disk({"pdf_source": "eprint", "pdf_reemplazo": firma}, "2020X")[0] == \
        "preprint", "sin `pdf_sha` la firma no se puede contrastar"
    (cfg.PDFS / "ica" / "2020X.pdf").write_bytes(b"%PDF editor")
    assert cfg.doc_on_disk({"pdf_source": "publisher"}, "2020X")[0] == "publicado"
    assert cfg.doc_on_disk({"pdf_source": "eprint"}, "2020X")[0] == "preprint"
    assert cfg.doc_on_disk({}, "2020X") == (None, "ningún testigo lo dice")
    (cfg.FULLTEXT / "ica").mkdir(parents=True, exist_ok=True)
    (cfg.FULLTEXT / "ica" / "2020X.txt").write_text(
        "arXiv:2001.00001v2 [astro-ph.EP] 1 Jan 2020\n", encoding="utf-8")
    assert cfg.doc_on_disk({"pdf_source": "publisher", "pdf_reemplazo": firma}, "2020X")[0] == "preprint", \
        "la marca de arXiv es verdad del artefacto y manda sobre las dos (#57)"
    # #645 — sin el archivo los testigos no describen nada: `pdf_source` sobrevive al PDF (#230)
    (cfg.PDFS / "ica" / "2020X.pdf").unlink()
    assert cfg.doc_on_disk({"pdf_source": "publisher"}, "2020X") == (None, "no hay PDF en disco")
    (cfg.PDFS / "ica" / "2020X.pdf").write_bytes(b"%PDF editor")
    # el cruce
    (cfg.PDFS / "ica" / "2099Y.pdf").write_bytes(b"%PDF")
    assert cfg.disk_doc_conflict(pre, {"pdf_source": "publisher"}, "2099Y") is not None
    assert "publisher" in cfg.disk_doc_conflict(pre, {"pdf_source": "publisher"}, "2099Y")
    assert cfg.disk_doc_conflict(pub, {"pdf_source": "eprint"}, "2099Y") is not None, "el simétrico"
    assert cfg.disk_doc_conflict(pre, {"pdf_source": "eprint"}, "2099Y") is None, "coinciden"
    assert cfg.disk_doc_conflict(pub, {"pdf_source": "publisher"}, "2099Y") is None
    assert cfg.disk_doc_conflict(pre, {}, "2099Y") is None, "sin testigos no hay contra qué cruzar"
    assert cfg.disk_doc_conflict("nada", {"pdf_source": "publisher"}, "2099Y") is None


def test_452_looks_decidable_cubre_la_TERCERA_salvedad_decidible(toy_vault):
    """⛔ #452 — `looks_decidable` es la heurística que manda estructurar una salvedad sobre el
    artefacto (#213), y le faltaba la más decidible de todas: qué documento se leyó. Va por el MISMO
    ancla que el detector de #449 (`_DOC_EN_DISCO_RE`) — una segunda implementación de «qué
    documento afirma esta oración» es la regla de método nº 2 otra vez, y esa regla ya volvió del
    campo con 5 falsos positivos sobre 5."""
    assert cfg.looks_decidable("El PDF en disco es el PREPRINT de arXiv (marca al margen).")
    assert cfg.looks_decidable("El documento en disco es la versión publicada del editor.")
    assert cfg.looks_decidable("el `.txt` no contiene la fórmula"), "las dos viejas siguen"
    assert cfg.looks_decidable("el PDF tiene 17 páginas")
    assert not cfg.looks_decidable("la muestra es de 12 estrellas del disco delgado"), \
        "«disco» es palabra de dominio: el ancla es el documento, no la palabra (#449)"
    assert not cfg.looks_decidable("")


def test_452b_la_clase_la_decide_la_CLAUSULA_con_negacion_simetrica(toy_vault):
    """⛔ #452 devuelto — el migrador propuso mal en 4 de 6 casos reales, y tres mecanismos salían de
    acá. (1) La clase se decidía sobre el BLOQUE unido: en una salvedad real la decidió una mención
    de la paginación de la revista **300 caracteres más adelante**, sobre una cláusula que dice
    literalmente lo contrario. (2) La negación era asimétrica —existía `_NO_PREPRINT_RE` y no su
    gemela—, lo que INVERTÍA la salvedad del manuscrito del autor y hacía perder **47 de 51** de la
    forma más común del corpus. (3) `web` no estaba en la clasificación, y llamarlo *publicado* es
    la inversión."""
    # (1) la cláusula manda: la mención de la paginación publicada, dos oraciones después, no decide
    assert cfg.doc_claims_on_disk(
        "El PDF en disco NO es la version tipografiada de IEEE SPL, sino el MANUSCRITO del autor. "
        "Las páginas no mapean a la paginacion publicada 145-147.")[0][0] == "web"
    # (2) la forma más común del corpus: nombra las dos, y la negación la desambigua
    assert cfg.doc_claims_on_disk(
        "El PDF en disco es el PREPRINT de arXiv, no la versión publicada en A&A.")[0][0] \
        == "preprint"
    # (3) `web`, y su simétrico del lado publicado (el caso de #224 sigue andando)
    assert cfg.doc_claims_on_disk(
        "El PDF en disco es la versión de los autores para la web, NO el tipografiado del "
        "editor.")[0][0] == "web"
    assert cfg.doc_claims_on_disk(
        "El PDF en disco es la VERSIÓN PUBLICADA del editor (A&A 696, A141) — NO el "
        "preprint.")[0][0] == "publicado"
    # dos cláusulas que se contradicen siguen siendo ambiguas
    assert cfg.doc_claims_on_disk(
        "El PDF en disco es el preprint. El documento en disco es la copia del editor.") == []
    # ⛔ y `web` NO contradice a ningún testigo: ninguno lo decide (`pdf_source: web` es un snapshot)
    assert cfg.disk_doc_conflict(
        "El PDF en disco es el MANUSCRITO del autor.", {"pdf_source": "publisher"}, "2099Y") is None


def test_457_escape_dollars_neutraliza_el_suelto_y_NO_la_matematica(toy_vault):
    """⛔ #457 — el `$` de Obsidian es el `|` de una celda (#240): abre matemática y se empareja con
    el siguiente `$` de la nota. Medido: la línea de copyright de IEEE
    (`1070-9908/04$20.00 © 2004 IEEE`) en una nota con **31** `$` más.

    ⛔ El span `$…$` bien formado NO se toca —ése SÍ es matemática, y escaparlo cambiaría la fórmula
    en silencio, el mismo argumento que `escape_cell` hace para `\vert`— y el que ya viene escapado
    tampoco, o renderizaría una barra invertida literal."""
    assert cfg.escape_dollars("1070-9908/04$20.00 © 2004 IEEE") == \
        r"1070-9908/04\$20.00 © 2004 IEEE"
    assert cfg.escape_dollars("la amplitud es $K = 2.5$ m/s") == "la amplitud es $K = 2.5$ m/s", \
        "la matemática no se toca"
    assert cfg.escape_dollars("$K$ cuesta $20") == r"$K$ cuesta \$20", "las dos cosas a la vez"
    assert cfg.escape_dollars(r"ya escapado \$20") == r"ya escapado \$20", "no se escapa dos veces"
    assert cfg.escape_dollars("sin nada") == "sin nada"
    assert cfg.escape_dollars("") == ""


def test_aud476_escape_dollars_la_MONEDA_no_se_empareja_con_la_matematica_siguiente(toy_vault):
    """⛔ AUD-476 — `$[^$]*$` emparejaba el `$` de moneda con el que abre la matemática siguiente:
    `US$20 y $x$` salía `US$20 y $x\\$` —la moneda quedaba abriendo matemática y la fórmula rota—.
    Un `$` pegado a una letra o dígito a su izquierda no abre, y uno cuyo siguiente `$` va precedido
    de espacio (o seguido de dígito) no cierra: los dos son moneda."""
    assert cfg.escape_dollars("US$20 y $x$") == r"US\$20 y $x$"
    assert cfg.escape_dollars("cuesta $20 y $x$") == r"cuesta \$20 y $x$"
    assert cfg.escape_dollars("$x$ y $y$") == "$x$ y $y$"
    assert cfg.escape_dollars("de $5 a $10") == r"de \$5 a \$10"
    assert cfg.escape_dollars("display $$a+b$$ fin") == "display $$a+b$$ fin"


def test_588_escape_dollars_NO_toca_la_matematica_pegada_a_una_palabra(toy_vault):
    """#588 — la notación de unidades pega el `$` a la palabra (`m s$^{-1}$`): escaparla reescribía
    salvedades que nadie tocó. La moneda pegada sigue escapada (la cubre el cierre)."""
    import lib_config as cfg
    assert cfg.escape_dollars("HD 41248, ~150 m s$^{-1}$") == "HD 41248, ~150 m s$^{-1}$"
    assert cfg.escape_dollars(r"H$\alpha$ y $20") == r"H$\alpha$ y \$20"
    assert cfg.escape_dollars("US$20 and US$30") == r"US\$20 and US\$30"


def test_588_el_cierre_rechazado_por_el_digito_NO_reabre(toy_vault):
    r"""#588 (regresión de v1.397.0) — sin el borde de palabra, el `$` de `$\lambda$1176` (cierre
    rechazado por el dígito) abría y se emparejaba con el `$` siguiente. Casos de Almagesto-Tesis."""
    import lib_config as cfg
    assert cfg.escape_dollars(r"C III($\lambda$1176 Å)/C III($\lambda$977 Å), lo que") == \
        r"C III(\$\lambda\$1176 Å)/C III(\$\lambda\$977 Å), lo que"
    assert cfg.escape_dollars(r"FWHM $\approx$1 m/s («about 1 m s$^{-1}$ year$^{-1}$»)") == \
        r"FWHM \$\approx\$1 m/s («about 1 m s$^{-1}$ year$^{-1}$»)"


def test_588_el_cierre_de_un_span_valido_NO_cuenta_como_apertura_rechazada(toy_vault):
    """#588 (regresión de v1.398.0) — el «cierre rechazado» se calculaba sobre todos los `$` de la
    línea: el cierre del span 1 más el dígito del span 2 le prohibían abrir al span 2. Casos de
    Almagesto-Tesis."""
    import lib_config as cfg
    for s in ["($a$–$0.89$)", "($4.73$) y ($13.56$) x",
              r"(pendiente $-0.008 \pm 0.011$) frente a la solar ($0.246 \pm 0.009$), sin CCF$_T$",
              "SCALPELS+GLOM ($0.496$) y SCALPELS ($0.458$)",
              "<tex-math>$1.2$</tex-math> y <tex-math>$43.65^{+16.9}_{-14.7}$</tex-math>"]:
        assert cfg.escape_dollars(s) == s, s
    # el cierre rechazado (`$5`) no es apertura del par siguiente
    assert cfg.escape_dollars(r"ciclo de $\sim$5 yr ($1811 \pm 82$ d)") == \
        r"ciclo de \$\sim\$5 yr ($1811 \pm 82$ d)"


def test_459_el_titulo_en_DOS_CODIFICACIONES_deja_de_ser_desacuerdo(toy_vault):
    """⛔ #459 — el detector de #397 comparaba un título BibTeX (con escapes LaTeX) contra el texto
    plano del catálogo, así que toda diferencia de CODIFICACIÓN salía como si las dos fuentes
    dijeran cosas distintas del mismo paper. Medido: **10 hallazgos sobre 270 notas**, de los cuales
    **9 eran la misma cadena escrita de dos maneras** — y el décimo, el que la categoría existe para
    encontrar, era un `year` (2008 contra 2007) que se perdía entre los nueve. Es el argumento de
    #433 sobre la tasa de disparo."""
    pares = [("Hα Activity of Old M Dwarfs", r"H{\ensuremath{\alpha}} Activity of Old M Dwarfs"),
             ("Comment on “Stellar activity", r"Comment on {\textquotedblleft}Stellar activity"),
             ("(4.2, 6.9, and 9.2 M⊕)", r"(4.2, 6.9, and 9.2 M\ensuremath{\oplus})"),
             ("Cramér-Rao Bounds", r"Cram{\'e}r-Rao Bounds")]
    for plano, tex in pares:
        assert cfg.catalog_compare_key(plano) == cfg.catalog_compare_key(tex), (plano, tex)
    # y lo que NO es codificación sigue siendo distinto
    assert cfg.catalog_compare_key("un título") != cfg.catalog_compare_key("otro título")



def test_460_el_comando_TeX_que_denota_un_CARACTER_se_pliega_a_ese_caracter():
    """⛔ #460 — residuo de #459: el plegado borraba TODO comando, y el que denota un **símbolo** no
    tiene letra que dejar. `\\textquotedblleft` **es** `“`: borrado, queda `Comment on Stellar`
    contra `Comment on “Stellar` del catálogo, y abajo `method_key` colapsa lo no-alfanumérico a
    `-`, así que sobra un separador y la comparación dice «distinto». Medido tras v1.268.2: 5
    hallazgos, **3 de esta clase**. La simetría que el plegado busca sólo se cumple para el comando
    que representa NADA.

    ⛔ Y el que lleva ARGUMENTO de layout se come el argumento: `\\raisebox{-0.5ex}` borrado a secas
    dejaba su medida como texto (`gl-0-5ex581`), que agrega caracteres que ninguna fuente dice."""
    pares = [("Comment on “Stellar activity", r"{Comment on {\textquotedblleft}Stellar activity"),
             ("Response to Comment on “Stellar", r"Response to Comment on {\textquotedblleft}Stellar"),
             ("Only 4 planets in the Gl~581 system",
              r"Only 4 planets in the Gl\raisebox{-0.5ex}\textasciitilde581 system")]
    for plano, tex in pares:
        assert cfg.catalog_compare_key(plano) == cfg.catalog_compare_key(tex), (plano, tex)
    # ⚠ el borde del comando es la primera NO-LETRA, no `\b`: entre `e` y `5` no hay borde de
    # palabra, y ése era justo el caso medido
    assert cfg.fold_tex(r"\textasciitilde581") == "~581"
    # ⛔ #460 devuelto — y sobre lo que le llega del PRODUCTOR REAL, que es donde vivía el bug:
    # `bibtex_fields` pelaba las llaves antes, así que `\textquotedblleftStellar` era un comando de
    # 25 letras y el borrado genérico se llevaba la palabra («Comment on  activity masquerading»).
    # Los tests del fold le pasaban cadenas CON llaves y el único productor real, SIN: la regla de
    # método nº 2 en su forma más pura.
    for plano, entrada in [
            ("Comment on “Stellar activity masquerading”",
             '@ARTICLE{k,\n title = {Comment on {\\textquotedblleft}Stellar activity '
             'masquerading{\\textquotedblright}},\n}'),
            ("Only 4 planets in the Gl~581 system",
             '@ARTICLE{k,\n title = {Only 4 planets in the '
             'Gl\\raisebox{-0.5ex}\\textasciitilde581 system},\n}')]:
        assert cfg.catalog_compare_key(plano) == \
            cfg.catalog_compare_key(cfg.bibtex_fields(entrada)["title"]), plano
    # lo de #459 no se rompe: el símbolo sin par en el catálogo se sigue borrando de los dos lados
    assert cfg.catalog_compare_key("Hα Activity") == \
        cfg.catalog_compare_key(r"H{\ensuremath{\alpha}} Activity")
    assert cfg.fold_tex(r"H\&K") == "H&K", "el escape sigue conservando el carácter"


def test_462_deciding_clause_devuelve_la_CLAUSULA_que_decidio(toy_vault):
    """⛔ #462 — la pantalla donde se firma algo muestra la evidencia que produjo la decisión, no el
    arranque del texto. El bullet de una salvedad es UNA línea larga: medido, **10 de 37**
    propuestas correctas se leían como contradictorias porque la cláusula que decidió la clase
    —«el PDF en disco es hoy la copia del editor»— está 400 caracteres después del arranque —«esta
    vista se leyó del preprint»— y el extracto cortaba a ~110."""
    bullet = ("Esta vista se leyó del preprint de arXiv (marca de agua «arXiv:1412.4533v1»). "
              + "Relleno de la salvedad. " * 20
              + "⚠ Actualizado: el PDF en disco es hoy la copia del editor, así que los "
                "localizadores son del documento ANTERIOR.")
    [(clase, linea)] = cfg.doc_claims_on_disk(bullet)
    assert clase == "publicado"
    dicha = cfg.deciding_clause(linea, clase)
    assert dicha.startswith("⚠ Actualizado") and "copia del editor" in dicha
    assert "se leyó del preprint" not in dicha, "el arranque NO es la evidencia de esta clase"
    # sin cláusula que matchee, la línea entera (nunca vacío: es lo que el operador va a leer)
    assert cfg.deciding_clause("una prosa cualquiera", "publicado") == "una prosa cualquiera"
    assert cfg.deciding_clause("", "publicado") == ""
    # ⛔ las DOS mitades de la guarda, cada una por su lado: una cláusula que ancla pero da OTRA
    # clase no es la evidencia de ésta, y una que da la clase sin anclar tampoco la produjo.
    dos = ("El PDF en disco es el preprint de arXiv. "
           "Y el documento en disco es la copia del editor.")
    assert cfg.deciding_clause(dos, "publicado").startswith("Y el documento")
    assert cfg.deciding_clause(dos, "preprint").startswith("El PDF en disco")
    # y la cláusula que da la clase SIN anclar no es la que decidió: el ancla es el documento, no
    # la palabra (#449), así que la evidencia es la que predica sobre el archivo
    sin_ancla = ("Los valores publicados no dicen nada del archivo. "
                 "El documento en disco es la copia del editor.")
    assert cfg.deciding_clause(sin_ancla, "publicado").startswith("El documento en disco")


# ── #463 · la firma de «el catálogo es el equivocado» ───────────────────────────────────────────

FIRMA = {"campo": "author", "declarado": "Naik", "catalogo": "R.",
         "motivo": "InTech cargó `family: R.` y perdió el apellido", "fecha": "2026-09-14"}


def test_la_firma_cubre_un_ESTADO_y_no_una_categoria():
    """#463 — el corazón de la regla: una firma vale mientras lo declarado y lo del catálogo sigan
    siendo los que firmó. Si no, apagaría el chequeo de ese campo PARA SIEMPRE, incluso después de
    que el catálogo se corrija. Misma doctrina que el ancla de verificación (D-4) y que
    `if_version`: lo que nadie volvió a mirar no está cubierto."""
    firma = {"campo": "author", "declarado": "Naik", "catalogo": "R.", "motivo": "x",
             "fecha": "2026-09-14"}
    item = {"metadata_revisada": [firma]}
    assert cfg.metadata_review(item, "author", "Naik", "R.")[0] == "firmada"
    assert cfg.metadata_review(item, "author", "Naik", "Vrabie")[0] == "vencida"
    assert cfg.metadata_review(item, "author", "Otro", "R.")[0] == "vencida"
    assert cfg.metadata_review(item, "year", 2012, 2015) == (None, None), "firma por CAMPO"
    # `None` y `""` son el mismo estado (el catálogo no trae nada ahí), y los blancos no deciden
    assert cfg.metadata_review({"metadata_revisada": [{**firma, "catalogo": ""}]},
                               "author", "Naik", None)[0] == "firmada"
    assert cfg.metadata_review({"metadata_revisada": [{**firma, "declarado": " Naik  "}]},
                               "author", "Naik", "R.")[0] == "firmada"


def test_la_firma_MAL_FORMADA_no_se_ignora_en_silencio():
    """#463/#71/#73 — una firma que el lector saltea se lee como «esto se revisó» y no cubre nada.
    El typo en `campo` es el caso agudo: no matchea ninguna consulta, así que juzgando sólo la
    entrada que matchea entraría MUDO — por eso la forma se juzga sobre TODAS las entradas."""
    def _rota(**cambios):
        return cfg.metadata_review({"metadata_revisada": [{**FIRMA, **cambios}]},
                                   "author", "Naik", "R.")
    assert _rota()[0] == "firmada"
    assert _rota(campo="autor")[0] == "rota", "el typo no matchea la consulta y NO puede entrar mudo"
    assert "fuera del vocabulario" in _rota(campo="autor")[1]
    for clave in ("declarado", "motivo", "fecha"):
        estado, motivo = _rota(**{clave: "  "})
        assert estado == "rota" and clave in motivo
    assert cfg.metadata_review({"metadata_revisada": ["no soy un mapa"]}, "author", "a", "b")[0] == "rota"
    # `catalogo` declarado vacío es un estado LEGÍTIMO (el catálogo no trae nada ahí), no una firma rota
    assert cfg.metadata_review({"metadata_revisada": [{**FIRMA, "catalogo": None}]},
                               "author", "Naik", None)[0] == "firmada"


def test_el_snippet_de_la_firma_es_YAML_pegable():
    """El `motivo` con dos puntos es el caso normal (`family: R.`) y sin comillas parte el bloque:
    por eso el escalar lo escribe `yaml_scalar` y no una f-string."""
    import yaml
    bloque = cfg.metadata_revisada_snippet("2012Naik", "author", "Naik", "R.",
                                           "InTech cargó `family: R.`: perdió el apellido",
                                           "2026-09-14")
    cuerpo = "\n".join(l[4:] for l in bloque.split("\n") if not l.startswith("#"))
    e = yaml.safe_load(cuerpo)["metadata_revisada"][0]
    assert e["campo"] == "author" and e["catalogo"] == "R." and e["fecha"] == "2026-09-14"
    assert "perdió el apellido" in e["motivo"]
    assert cfg.metadata_review({"metadata_revisada": [e]}, "author", "Naik", "R.")[0] == "firmada", \
        "lo que el snippet propone tiene que ser exactamente lo que la firma acepta"



# ── #244/#467 · el borrado de una clave es UNA función ──────────────────────────────────────────

def test_drop_fm_keys_se_lleva_las_LINEAS_DE_CONTINUACION(tmp_path):
    """#244 — filtrar por `startswith` borra la primera línea de un escalar de bloque y deja la
    continuación huérfana bajo la clave siguiente: el frontmatter deja de parsear y la nota evade
    **todos** los chequeos de su tipo. No es raro — `pending_motivo` y `sin_bibtex` son texto libre
    obligatorio, así que cualquier motivo de más de ~90 caracteres serializa multilínea."""
    nota = tmp_path / "n.md"
    nota.write_text("---\ntitle: X\nsin_bibtex: >-\n  un motivo largo que sigue\n  en otra línea\n"
                    "year: 2012\n---\n\ncuerpo\n", encoding="utf-8")
    assert cfg.drop_fm_keys(nota, "sin_bibtex") is True
    fm = cfg.split_fm(nota.read_text(encoding="utf-8"))
    assert fm is not None and "sin_bibtex" not in fm and fm["year"] == 2012
    assert nota.read_text(encoding="utf-8").endswith("\n---\n\ncuerpo\n"), "el cuerpo no se toca"


def test_drop_fm_keys_declara_sus_tres_NO_OP(tmp_path):
    """Las tres piden acciones distintas, así que ninguna puede confundirse con «borré» (D-43):
    sin frontmatter no hay clave que sacar, la clave ausente es idempotencia, y el borrado que
    dejaría el YAML sin parsear **no escribe nada** (la guarda de #244/#222: una operación no puede
    dejar la nota peor de lo que la encontró)."""
    sin_fm = tmp_path / "a.md"
    sin_fm.write_text("no tengo frontmatter\n", encoding="utf-8")
    assert cfg.drop_fm_keys(sin_fm, "sin_bibtex") is False
    assert sin_fm.read_text(encoding="utf-8") == "no tengo frontmatter\n"

    fm_abierto = tmp_path / "b.md"
    fm_abierto.write_text("---\ntitle: X\nsin cierre\n", encoding="utf-8")
    assert cfg.drop_fm_keys(fm_abierto, "title") is False

    ok = tmp_path / "c.md"
    ok.write_text("---\ntitle: X\n---\n\ncuerpo\n", encoding="utf-8")
    antes = ok.read_text(encoding="utf-8")
    assert cfg.drop_fm_keys(ok, "no_existe") is False and ok.read_text(encoding="utf-8") == antes


def test_drop_fm_keys_NO_escribe_si_el_resultado_no_parsea(tmp_path, capsys, monkeypatch):
    """La guarda de #244/#222: se re-parsea ANTES de escribir y, si dejó de parsear, no se escribe
    y se dice cuál nota fue.

    ⚠ El borrado se fuerza a devolver YAML roto a propósito. Con `fm_key_span` haciendo su trabajo
    esta rama no se alcanza desde un frontmatter real —probado con un escalar de bloque y con una
    lista de mapas: las dos siguen parseando—, así que lo que este test prueba es la GUARDA, no la
    imposibilidad: el día que el cortador tenga un borde, la nota no se rompe."""
    nota = tmp_path / "d.md"
    original = "---\ntitle: X\nsin_bibtex: un motivo\n---\n\ncuerpo\n"
    nota.write_text(original, encoding="utf-8")
    monkeypatch.setattr(cfg, "drop_fm_keys_from_block", lambda block, claves: ["title: [roto"])
    assert cfg.drop_fm_keys(nota, "sin_bibtex") is False
    assert nota.read_text(encoding="utf-8") == original
    salida = capsys.readouterr().out
    assert "no se escribió nada" in salida and "d.md" in salida


def test_drop_fm_keys_exige_que_el_frontmatter_ABRA_el_archivo(tmp_path):
    """Las dos mitades de la guarda son distintas y las dos hacen falta: un cuerpo markdown puede
    traer `\n---\n` como línea horizontal sin tener frontmatter, y ahí el bloque «head» sería
    prosa. Sin la primera cláusula, el borrado reescribiría el documento partiéndolo por su
    separador."""
    nota = tmp_path / "e.md"
    original = "# Un documento sin frontmatter\n\ntitle: parece una clave\n\n---\n\notra sección\n"
    nota.write_text(original, encoding="utf-8")
    assert cfg.drop_fm_keys(nota, "title") is False
    assert nota.read_text(encoding="utf-8") == original


def test_drop_fm_keys_SI_toca_la_nota_que_ya_estaba_rota(tmp_path):
    """La guarda compara contra el ANTES, y esa mitad importa por sí sola: si el frontmatter ya no
    parseaba, sacar una clave **no lo empeoró**, así que el borrado procede.

    Es el caso de uso de #244 al revés: la nota que quedó ilegible se arregla sacando la clave que
    la rompió, y una guarda que mirara sólo el DESPUÉS dejaría a esa nota sin forma de repararse con
    la herramienta —rehusaría para siempre—. Mismo criterio que `stamp_fm_fields`."""
    nota = tmp_path / "rota.md"
    nota.write_text("---\ntitle: [sin cerrar\nsin_bibtex: un motivo\nyear: [tampoco\n---\n\ncuerpo\n",
                    encoding="utf-8")
    assert cfg.split_fm(nota.read_text(encoding="utf-8")) in ({}, None), "arranca sin parsear"
    assert cfg.drop_fm_keys(nota, "sin_bibtex") is True
    texto = nota.read_text(encoding="utf-8")
    assert "sin_bibtex" not in texto and "title: [sin cerrar" in texto


# ── #471 · el bloque `bibtex` con la revista como macro no se pega ─────────────────────────────

def test_bibtex_journal_macro_reconoce_SOLO_el_campo_que_es_una_macro():
    """#471 — `journal = {\\aap}` sin `aas_macros.sty` compila vacío. Cuenta el campo que es
    EXACTAMENTE una macro —con llaves o comillas, con o sin coma—; el nombre completo, un `\\&`
    dentro del nombre y una macro en OTRO campo no son este defecto."""
    assert cfg.bibtex_journal_macro("@ARTICLE{x,\n      journal = {\\aap},\n year = 2011,\n}") == "\\aap"
    assert cfg.bibtex_journal_macro('@ARTICLE{x,\n journal = "\\apjl"\n}') == "\\apjl"
    assert cfg.bibtex_journal_macro("@ARTICLE{x,\n journal = {Astronomy and Astrophysics},\n}") == ""
    assert cfg.bibtex_journal_macro("@ARTICLE{x,\n journal = {A\\&A},\n}") == ""
    assert cfg.bibtex_journal_macro("@ARTICLE{x,\n title = {\\aap},\n journal = {AJ},\n}") == ""
    assert cfg.bibtex_journal_macro("") == "" and cfg.bibtex_journal_macro(None) == ""


# ── #473 · las otras dos formas de no pegarse, y la clave de cita ──────────────────────────────

def test_el_mes_no_estandar_mira_el_valor_CRUDO_y_no_los_campos_desenvueltos():
    """#473 — `month = July` es una macro que ningún `.bst` define y el mes se PIERDE; `month =
    {July}` es una cadena literal y se pega perfecto. La diferencia está SÓLO en los delimitadores,
    así que este chequeo no puede usar `bibtex_fields` —que los desenvuelve— o convertiría la
    entrada correcta en un hallazgo. Una concatenación tampoco es este defecto."""
    assert cfg.bibtex_mes_no_estandar('@article{x, month=July, year={2007}}') == "July"
    assert cfg.bibtex_mes_no_estandar('@article{x, month=Sept}') == "Sept"
    assert cfg.bibtex_mes_no_estandar('@article{x, month=jul, year={2007}}') == ""
    assert cfg.bibtex_mes_no_estandar('@article{x, month={July}, year={2007}}') == ""
    assert cfg.bibtex_mes_no_estandar('@article{x, month=jan # "~1"}') == ""
    assert cfg.bibtex_mes_no_estandar("") == "" and cfg.bibtex_mes_no_estandar(None) == ""


def test_el_cascaron_exige_que_falten_los_TRES_campos_que_imprimen():
    """#473 — `author`, `editor` y `title` son los tres que el `.bst` necesita para imprimir algo:
    sin ninguno, la cita sale VACÍA. La conjunción es angosta a propósito —con título y sin autor
    la referencia sale incompleta, no vacía—, porque esta clase hace que la cascada DESCARTE el
    bloque y un detector ancho ahí sería el barrido que revierte trabajo bueno."""
    cascaron = "@book{2010, ISBN={978}, publisher={Elsevier}, year={2010}}"
    assert [c for c, _ in cfg.bibtex_no_pegable(cascaron)] == ["sin_autor_ni_titulo"]
    assert cfg.bibtex_no_pegable("@book{x, editor={Comon, P.}, year={2010}}") == []
    assert cfg.bibtex_no_pegable("@book{x, title={Handbook}, year={2010}}") == []
    # ⚠ La nota SIN `bibtex` no es un bloque roto: es un hueco, y lo miran `sin_bibtex` /
    # `sin_bibtex_mudo` (#467). Sin esta guarda el vacío cae por la conjunción de arriba —no trae
    # ninguno de los tres campos— y TODA nota sin exportación aparecería como cascarón.
    assert cfg.bibtex_no_pegable("") == [] and cfg.bibtex_no_pegable(None) == []


def test_las_tres_clases_se_reparten_por_la_TABLA_no_por_una_lista_del_llamador():
    """#473 — las tres clases no son grados de un eje: son tres consecuencias (`pendiente` se
    re-baja, `descartable` no se guarda, `residuo` se nombra y no se re-baja). El filtro sale de
    `BIBTEX_NO_PEGABLE`, así que una clase nueva aterriza sola en sus cuatro consumidores."""
    assert set(cfg.BIBTEX_NO_PEGABLE.values()) == {"pendiente", "descartable", "residuo"}
    macro = "@ARTICLE{x,\n author = {A},\n title = {T},\n journal = {\\aap},\n}"
    assert [c for c, _ in cfg.bibtex_no_pegable_clase(macro, "pendiente")] == ["macro_revista"]
    assert cfg.bibtex_no_pegable_clase(macro, "descartable") == []
    cascaron = "@book{2010, ISBN={978}, year={2010}}"
    assert [c for c, _ in cfg.bibtex_no_pegable_clase(cascaron, "descartable")] == \
        ["sin_autor_ni_titulo"]
    mes = '@article{x, author={A}, title={T}, month=July, year={2007}}'
    assert [c for c, _ in cfg.bibtex_no_pegable_clase(mes, "residuo")] == ["mes_no_estandar"]
    assert cfg.bibtex_no_pegable_clase(mes, "pendiente") == [], "un residuo NO se re-baja"


def test_la_clave_de_cita_sale_de_la_cabecera_y_solo_de_una_entrada():
    """#473 — es el identificador con el que la entrada aterriza en un `.bib`, y dos iguales hacen
    que `bibtex` saltee la segunda EN SILENCIO. Lo que no es una entrada no tiene clave."""
    assert cfg.bibtex_citekey("@article{Hyv_rinen_1998, title={x}}") == "Hyv_rinen_1998"
    assert cfg.bibtex_citekey("@ARTICLE{2011A&A...1..1M,\n author = {x},\n}") == "2011A&A...1..1M"
    # Las dos mitades de la guarda, por separado: sin `{` no hay clave dónde cortar, y un texto
    # con `{` que NO arranca en `@` no es una entrada (una fórmula, una cita de la nota).
    assert cfg.bibtex_citekey("@article sin llave") == ""
    assert cfg.bibtex_citekey("texto con {llaves} que no es una entrada") == ""
    assert cfg.bibtex_citekey("no es una entrada") == "" and cfg.bibtex_citekey("") == ""


def test_485_bibtex_venue_devuelve_CUATRO_estados_y_nunca_calla():
    """#485 — el aviso del hueco es D-43 un nivel más abajo: sobre el texto que alguien va a seguir.
    Los dos estados de #484 (nombra / no nombra) colapsaban dos cosas en cada extremo — medido al
    cerrarlo: afirmó de más en `2003Sarela` (JMLR vol. 4, mandado a una página que no lo tiene) y
    calló en `2001Vollgraf` (`bibstem` vacío), cuyo silencio salía idéntico a «no lo publica»."""
    # publica: está en la tabla y el año entra en la cobertura MEDIDA
    est, mot = cfg.bibtex_venue("JMLR", 2019)
    assert est == "publica" and "jmlr.org/papers" in mot and "bibtex_url" in mot
    assert cfg.bibtex_venue("NIPS (Advances in Neural Information Processing Systems 26)", 2013)[0] == "publica"
    assert cfg.bibtex_venue("AISTATS", 2017)[0] == "publica"
    # fuera de cobertura: el venue publica, pero no para este año → NO manda a la página
    est, mot = cfg.bibtex_venue("JMLR", 2003)
    assert est == "fuera_de_cobertura" and "desde 2005" in mot and "2003" in mot
    assert "jmlr.org/papers" not in mot, "mandar a una página vacía es el falso positivo de #484"
    # no evaluado: falta el insumo (el campo, o el año que decide la cobertura). No es un veredicto.
    assert cfg.bibtex_venue(None, 2007)[0] == "no_evaluado"
    assert cfg.bibtex_venue("", 2007)[0] == "no_evaluado"
    assert cfg.bibtex_venue("JMLR", None)[0] == "no_evaluado"
    # no consta: la tabla es la lista de los venues que el framework CONOCE, no la de los que
    # publican. Callar acá convierte «no lo conozco» en «no lo publica».
    for bs in ("Kybernetika", "ICA'99", "MIT Press", "PhD thesis, UCL", "ESO-331895"):
        est, mot = cfg.bibtex_venue(bs, 2011)
        assert est == "no_consta" and "no consta" in mot and bs[:20] in mot, (bs, mot)
    assert all(cfg.bibtex_venue(b, y)[0] in cfg.BIBTEX_VENUE_ESTADOS
               for b, y in (("JMLR", 2019), (None, None), ("x", 1999))), "vocabulario cerrado"
    assert all(cfg.bibtex_venue(b, y)[1].strip()
               for b, y in (("JMLR", 2019), (None, None), ("x", 1999))), "ninguno devuelve silencio"


def test_485_la_cobertura_se_compara_contra_el_ANIO_y_no_contra_el_volumen():
    """#485 — un `bibstem` es texto libre de catálogo y casi nunca trae el volumen (medido: los
    cuatro de una bóveda real dicen `JMLR`/`AISTATS`/`NIPS (…)` a secas); el `year` está siempre en
    el frontmatter. El año se lee de donde esté, incluso pegado a otro texto."""
    assert cfg.bibtex_venue("JMLR", "2019")[0] == "publica"
    assert cfg.bibtex_venue("JMLR", "2004-11-02")[0] == "fuera_de_cobertura"
    # el volumen del bibstem NO decide: JMLR 4 es de 2003, y lo que manda es el año declarado
    assert cfg.bibtex_venue("JMLR 4", 2019)[0] == "publica"
    assert all(len(v) == 4 for v in cfg.BIBTEX_VENUES), "(nombre, regex, dónde, desde_anio)"


def test_486_split_table_rows_pide_el_SEPARADOR_bajo_la_primera_fila():
    """#486 — el criterio es el separador `|---|`, no «parece una tabla»: sin él, esas filas no
    tienen encabezado y no renderizan. Una corrida de UNA sola fila también es huérfana."""
    entera = "| A | B |\n|---|---|\n| 1 | 2 |\n"
    assert cfg.split_table_rows(entera) == []
    assert cfg.split_table_rows(entera + "\n| 3 | 4 |\n| 5 | 6 |\n") == [(5, 2)]
    assert cfg.split_table_rows(entera + "\n| sola |\n") == [(5, 1)]
    # alineación con `:` en el separador es una tabla válida
    assert cfg.split_table_rows("| A | B |\n|:--|--:|\n| 1 | 2 |\n") == []
    # dentro de un fence es un ejemplo
    assert cfg.split_table_rows("```\n| x | y |\n| 1 | 2 |\n```\n") == []


def test_487_ads_parcial_es_UN_predicado_y_devuelve_el_motivo():
    """#487 — lo declara el archivo, no se infiere de un conteo: la corrida parcial coincide
    consigo misma, que es por lo que la guarda de #481 no la ve."""
    assert cfg.ads_parcial({"parcial": "`--extra-only`: sólo extra_core"}).startswith("`--extra")
    assert cfg.ads_parcial({"parcial": None}) == "" and cfg.ads_parcial({}) == ""
    assert cfg.ads_parcial(None) == "" and cfg.ads_parcial([1, 2]) == ""


# ── #499 · el re-anclaje declara su fecha, al lado de la de verificación ────────────────────────

def test_499_reanchor_date_lee_el_arrastre_y_verification_date_NO_cambia_de_veredicto():
    """#499 — `--reanclar` (#480) conserva la fecha del bloque a propósito (#395: re-anclar no es
    verificar), así que `lint.check_stale_verif` —que decide por fecha— no tenía forma de apagarse
    sobre el caso que ese comando existe para cerrar. El declarante es un SUFIJO, no una fecha
    nueva: las dos conviven en el mismo encabezado y cada una responde su pregunta (D-12/INV-82).

    La red de que no se pisan: `verification_date` lee la PRIMERA fecha de cada encabezado, así que
    el sufijo no puede moverla — si la moviera, cerrar un backlog falso publicaría una fecha falsa
    en el artefacto que viaja, que es el canje que este issue rechaza."""
    t = "## Verificación de citas (2026-09-20 · re-anclado 2026-09-22)\n"
    assert cfg.verification_date(t) == (True, "2026-09-20")
    assert cfg.reanchor_date(t) == "2026-09-22"
    assert cfg.reanchor_date("## Verificación de citas (2026-09-20)\n") is None
    assert cfg.reanchor_date("# X\n\nsin bloque\n") is None
    # varios bloques (hasta 11 medidos en una bóveda real): el arrastre es el del MÁS RECIENTE,
    # el mismo que elige `verification_date` — una regla, un encabezado (AUD-136/INV-31).
    dos = ("## Verificación de citas (2026-01-05 · re-anclado 2026-02-01)\n\n"
           "## Verificación de citas (2026-07-30 · re-anclado 2026-08-02)\n")
    assert cfg.verification_date(dos) == (True, "2026-07-30")
    assert cfg.reanchor_date(dos) == "2026-08-02"
    # AUD-461: con el reciente ABAJO, «el último del archivo» y «el de fecha máxima» coinciden y el
    # caso no decide nada; con el reciente ARRIBA, sólo `max` lo elige
    arriba = ("## Verificación de citas (2026-07-30 · re-anclado 2026-08-02)\n\n"
              "## Verificación de citas (2026-01-05 · re-anclado 2026-02-01)\n")
    assert cfg.verification_date(arriba) == (True, "2026-07-30")
    assert cfg.reanchor_date(arriba) == "2026-08-02"
    # y el bloque más reciente SIN sufijo no hereda el del viejo: una ronda nueva supersede el
    # arrastre, y leer el de otro encabezado publicaría un arrastre que nadie firmó.
    assert cfg.reanchor_date("## Verificación de citas (2026-01-05 · re-anclado 2026-02-01)\n\n"
                             "## Verificación de citas (2026-07-30)\n") is None
    # el encabezado sin fecha no aporta arrastre (no hay contra qué compararlo)
    assert cfg.reanchor_date("## Verificación de citas\n") is None



# ── AUD-409/410 · una sola regla de «qué es una tabla» (INV-149) ─────────────────────────────────

def test_AUD409_fila_con_MENOS_celdas_no_es_forma_rota():
    """AUD-409 — GFM completa las celdas que faltan: la fila corta SE RENDERIZA. Lo que se pierde
    es la fila con MÁS celdas (las de más no se muestran), que es lo que INV-149 enuncia.
    @inv INV-149"""
    corta = "| a | b | c |\n|---|---|---|\n| x | y |\n"
    assert cfg.table_shape_issues(corta) == [], "la fila corta se renderiza: no bloquea"
    larga = "| a | b |\n|---|---|\n| x | y | z |\n"
    assert cfg.table_shape_issues(larga) == [(3, 3, 2)]


def test_AUD410_tabla_dentro_de_bloque_cercado_no_es_artefacto():
    """AUD-410 — la hermana `split_table_rows` ya salteaba los bloques ``` (un ejemplo, no un
    artefacto); `table_shape_issues` no, y el mismo ejemplo bloqueaba por una y pasaba por la
    otra. @inv INV-149"""
    ej = "texto\n\n```\n| a | b |\n|---|---|\n| 1 | 2 | 3 |\n```\n"
    assert cfg.split_table_rows(ej) == []
    assert cfg.table_shape_issues(ej) == []
    # y afuera del cerco sigue contando
    assert cfg.table_shape_issues(ej + "\n| a | b |\n|---|---|\n| 1 | 2 | 3 |\n") == [(11, 3, 2)]


def test_AUD413_fm_key_span_toma_el_bloque_literal_con_linea_en_blanco():
    """AUD-413 — un `clave: |` con una línea en blanco ADENTRO se cortaba ahí: el resto del valor
    quedaba huérfano y toda operación sobre la clave se rehusaba. @inv INV-147"""
    import yaml
    lines = ["bibtex: |", "  @article{x,", "    title = {T}}", "", "  % venue export",
             "sin_bibtex: foo"]
    assert yaml.safe_load("\n".join(lines))["sin_bibtex"] == "foo"
    assert cfg.fm_key_span(lines, "bibtex") == (0, 5)
    resto = lines[:0] + lines[5:]
    assert yaml.safe_load("\n".join(resto)) == {"sin_bibtex": "foo"}
    # la línea en blanco ENTRE dos claves no es del valor
    assert cfg.fm_key_span(["a: 1", "", "b: 2"], "a") == (0, 1)


# ── #506 · a subject name can itself carry punctuation: the suffix never CONTINUES the slug ──────

def _declared_subjects() -> list:
    """Every subject a `## Vista — <sujeto>` can name: star canonical names + theme slugs, plus the
    shapes measured on a real vault (the template ships with none declared)."""
    fijos = ["ica", "ica-ruido", "ica_x", "GJ 71", "GJ 710", "tau Cet", "tau Ceti", "HD 1070",
             "HD 10700"]
    return sorted(set(fijos) | set(cfg.load_stars()) | set(cfg.load_themes()))


def _prefix_pairs(subjects):
    return [(a, b) for a in subjects for b in subjects if a != b and b.startswith(a)]


def test_la_red_506_tiene_pares_de_prefijo_que_mirar():
    """Sin pares la red de abajo pasaría vacía (INV-40: declarar la población)."""
    assert ("ica", "ica-ruido") in _prefix_pairs(_declared_subjects())


@pytest.mark.parametrize("a,b", _prefix_pairs(_declared_subjects()))
def test_ningun_sujeto_prefijo_devuelve_la_vista_del_otro(a, b):
    """#506: `## Vista — ica` devolvía la sección de `ica-ruido`. El cosechador rehusaba escribir la
    vista de `ica` («ya tiene prosa redactada») y `--force` habría pisado la de `ica-ruido`."""
    solo_b = f"# P\n\n## Vista — {b}\n\nprosa de b\n"
    assert cfg.section_start(solo_b, f"## Vista — {a}") == -1
    assert cfg.section_span(solo_b, f"## Vista — {a}") is None
    # con las dos, en el orden que sea, cada una devuelve la suya
    for t in (solo_b + f"\n## Vista — {a}\n\nprosa de a\n",
              f"# P\n\n## Vista — {a}\n\nprosa de a\n\n## Vista — {b}\n\nprosa de b\n"):
        ini, fin = cfg.section_span(t, f"## Vista — {a}")
        assert "prosa de a" in t[ini:fin] and "prosa de b" not in t[ini:fin]


@pytest.mark.parametrize("cola", [" (2026-08-27)", " · releída", ":", ""])
def test_el_sufijo_de_puntuacion_separado_sigue_tolerado(cola):
    """La otra mitad (#176): `## Vista — X (2026-08-27)` sigue siendo la sección de X."""
    t = f"# P\n\n## Vista — ica{cola}\n\nprosa\n"
    assert cfg.section_start(t, "## Vista — ica") == t.index("## Vista")


def test_511_la_cita_de_la_BIBLIOGRAFIA_no_es_el_sello_de_arxiv():
    """#511 — en un documento de ≤2 páginas el alcance es el documento entero: la primera cita a
    arXiv de la bibliografía se leía como el sello (medido: `2014IAUS..299..287G`, `pdf_source:
    eprint` falso y el `arxiv_id` de Bonfils et al.). El sello lleva FECHA; la cita no."""
    actas = "Title\nGregory et al.\n\fReferences\nBonfils, X., et al. 2013, arXiv:1111.5019v2\n"
    assert cfg.arxiv_stamp(actas) is None and cfg.arxiv_stamp_id(actas) is None
    # el sello real sigue: con categoría, sin categoría (astro-ph viejo) y partido por pdftotext
    for sello, ver, ident in (("arXiv:1306.6074v1 [astro-ph.EP] 26 Jun 2013", "v1", "1306.6074"),
                              ("arXiv:astro-ph/0209466v1 23 Sep 2002", "v1", "astro-ph/0209466"),
                              ("arXiv:2101.00001v3  [astro-ph.SR]\n 5 Jan 2021", "v3", "2101.00001"),
                              ("arXiv:2101.00001 [astro-ph.SR] 5 Jan 2021", "", "2101.00001")):
        assert cfg.arxiv_stamp(sello) == ver and cfg.arxiv_stamp_id(sello) == ident, sello
    # y el sello gana aunque una cita aparezca ANTES en el flujo del texto
    assert cfg.arxiv_stamp_id(actas.replace("\f", "\farXiv:1306.6074v1 [astro-ph.EP] 26 Jun 2013\n")) \
        == "1306.6074"


# ── #512 · publisher-first: el preprint sólo con decisión declarada ─────────
@pytest.mark.parametrize("bib, publicado", [
    ("2014ApJ...793L..24R", True), ("2014MNRAS.437.3540F", True),
    ("2023arXiv230112345X", False), ("1999astro.ph..1234X", False),
    ("2019PhDT.......12X", False), ("2010MsT.........1X", False),
])
def test_512_has_published_version(bib, publicado):
    # @inv INV-165
    """Una sola decisión para los fetchers y el lint: el depósito de arXiv y la tesis no tienen una
    versión publicada que preferir; el eprint ES la fuente."""
    assert cfg.has_published_version(bib) is publicado


def _acepta(toy_vault, entradas, en="stars"):
    if en == "stars":
        stars = yaml.safe_load(toy_vault.STARS_YAML.read_text(encoding="utf-8"))
        stars["Estrella Test"]["acepta_preprint"] = entradas
        write_yaml(toy_vault.STARS_YAML, stars)
    else:
        write_yaml(toy_vault.THEMES_YAML, {"ica": {"title": "ICA", "acepta_preprint": entradas}})


def test_512_acepta_preprint_vale_por_bibcode_en_cualquier_sujeto(toy_vault):
    _acepta(toy_vault, [{"bibcode": "2014MNRAS.437.3540F", "motivo": "OUP 403", "fecha": "2026-09-23"}],
            en="themes")
    got = cfg.acepta_preprint_bibcodes()
    assert list(got) == ["2014MNRAS.437.3540F"] and "`ica`" in got["2014MNRAS.437.3540F"]
    assert cfg.preprint_allowed("2014MNRAS.437.3540F") is True
    assert cfg.preprint_allowed("2014ApJ...793L..24R") is False
    assert cfg.preprint_allowed("2023arXiv230112345X") is True      # preprint-only: nada cambia


@pytest.mark.parametrize("malo", [
    "2014MNRAS.437.3540F",                                          # escalar
    ["2014MNRAS.437.3540F"],                                        # lista de strings
    [{"bibcode": "2014MNRAS.437.3540F", "fecha": "2026-09-23"}],    # sin motivo
    [{"bibcode": "2014MNRAS.437.3540F", "motivo": "x"}],            # sin fecha
])
def test_512_acepta_preprint_forma_dura(toy_vault, malo):
    # @inv INV-165
    """Misma forma dura que `extra_core` (D-58): sin motivo ni fecha la aceptación no distingue
    «se aceptó el preprint» de «nadie buscó el publicado»."""
    _acepta(toy_vault, malo)
    with pytest.raises(SystemExit) as e:
        cfg.acepta_preprint_bibcodes()
    assert "acepta_preprint:" in str(e.value) and "2014MNRAS.437.3540F" in str(e.value)
    with pytest.raises(SystemExit):
        cfg.load_acepta_preprint({"acepta_preprint": malo}, entry="test_star")
    assert cfg.load_acepta_preprint({}) == []


def test_save_probe_appendea_y_no_toca_las_otras_secciones(toy_vault):
    """#524 — `probes:` es acumulativo como `barridos`/`descubrimientos` y no pisa `decisiones`."""
    cfg.save_registro("d", {"slug": "d", "decisiones": {"2020a....1A": {"decision": "drop"}}})
    cfg.save_probe("d", {"query": "q1", "criterio": "c1"})
    cfg.save_probe("d", {"query": "q2", "criterio": "c2"})
    reg = cfg.load_registro("d")
    assert [p["query"] for p in reg["probes"]] == ["q1", "q2"]
    assert reg["decisiones"] == {"2020a....1A": {"decision": "drop"}}
def test_raw_notation_ve_la_matematica_fuera_de_dolares_y_no_la_cita():
    """#525 — superíndice, subíndice con llaves o comando LaTeX fuera de `$…$`. Lo de «…» es texto
    de la fuente, y `H$\\alpha$` (pegado a la letra) Obsidian lo renderiza: no es hallazgo."""
    assert cfg.raw_notation("FAP < 10^-3 en GLS") == "10^-3"
    assert cfg.raw_notation("es sum_{i=1} a_i") == "sum_{i=1}"
    assert cfg.raw_notation("\\sigma = 1") == "\\sigma"
    assert cfg.raw_notation("«y^3» [[2001A^b]] `x^2` $x^2$ H$\\alpha$ y sigma <= 3") is None


def test_AUD510_raw_notation_entre_dos_dolares_ESCAPADOS_se_reporta():
    """AUD-510 — `\\$` es el `$` literal que escribe `escape_dollars` (#457): no delimita matemática,
    así que lo que queda entre dos de ellos se muestra crudo en Obsidian y es hallazgo."""
    assert cfg.raw_notation("precio \\$ 10^3 \\$") == "10^3"
    assert cfg.raw_notation("$10^3$ y \\$5") is None, "el span sin escapar sigue siendo matemática"


def test_AUD541_solo_abstract_sin_motivo_REAL_no_abre_la_escotilla():
    # @inv INV-167
    """AUD-541 — «sin motivo no aplica» (#520): un booleano o el `<motivo>` de la plantilla no dicen
    POR QUÉ la fuente es su abstract, que es lo que vuelve auditable la exención (D-58)."""
    for valor in (True, "<motivo>", "  ", None, False):
        assert cfg.solo_abstract_motivo({"solo_abstract": valor}) == "", valor
    assert cfg.solo_abstract_motivo({"solo_abstract": " resumen de congreso "}) == "resumen de congreso"


def test_550_entity_slug_y_entity_note_son_inversas(toy_vault):
    """#550 — `write_verif_sidecar` y `triage --sintesis` estampan la línea `_Estado_`: necesitan
    ir de la nota al slug y del slug a la nota. Un path RELATIVO (el que da un CLI) también vale."""
    import os
    nota = cfg.STARS / "estrella.md"
    nota.parent.mkdir(parents=True, exist_ok=True)
    nota.write_text("---\ntags: [star]\n---\n", encoding="utf-8")
    cfg.verif_sidecar(nota).write_text("x\n", encoding="utf-8")
    assert cfg.entity_slug(nota) == "estrella"
    assert cfg.entity_slug(os.path.relpath(nota)) == "estrella", "relativo"
    assert cfg.entity_slug(cfg.PAPERS / "x.md") is None, "un paper no tiene línea de estado"
    assert cfg.entity_note("estrella") == nota and cfg.entity_note("otra") is None
    # un concepto se nombra por su `concept`, que NO es el slug del tema
    write_yaml(toy_vault.THEMES_YAML, {"ica": {"title": "ICA", "area": "methods",
                                               "concept": "ica-concepto"}})
    concepto = mk_note(cfg.CONCEPTS / "methods", "ica-concepto", {"tags": ["methods"]}, "x")
    suelto = mk_note(cfg.CONCEPTS / "methods", "otro", {"tags": ["methods"]}, "x")
    assert cfg.entity_slug(concepto) == "ica" and cfg.entity_slug(suelto) is None
    assert cfg.entity_note("ica") == concepto
    assert cfg.entity_slug(cfg.PAPERS / "ica-concepto.md") is None, "fuera de concepts/ no es concepto"
    toy_vault.THEMES_YAML.write_text("ica: [roto\n", encoding="utf-8")
    assert cfg.entity_slug(concepto) is None, "con themes.yaml ilegible no se adivina"


def test_553_load_no_sintetizado_forma_por_sujeto_y_rehusa_el_escalar():
    """#553 — misma forma dura que `no_vista`: sin sujeto la escotilla eximía a todos."""
    assert cfg.load_no_sintetizado({}) == []
    assert cfg.load_no_sintetizado({"no_sintetizado": [{"sujeto": " S ", "motivo": "poda"}]}) == [
        {"sujeto": "S", "motivo": "poda"}]
    for malo in ("poda", True, ["poda"], [{"sujeto": "S"}], [{"motivo": "poda"}],
                 [{"sujeto": "S", "motivo": "true"}]):
        with pytest.raises(cfg.VistasError):
            cfg.load_no_sintetizado({"no_sintetizado": malo}, entry="x")


def test_558_load_cola_tema_forma_dura():
    """#558 — la cola sin fecha no envejece y sin motivo es la deuda en silencio que viene a cerrar."""
    assert cfg.load_cola_tema({}) == []
    ok = [{"tema": " rv ", "fecha": "2026-09-28", "motivo": "aporta un estimador"}]
    assert cfg.load_cola_tema({"cola_tema": ok}) == [
        {"tema": "rv", "fecha": "2026-09-28", "motivo": "aporta un estimador"}]
    for malo in ("rv", True, [{"tema": "rv", "motivo": "x"}], [{"tema": "rv", "fecha": "f"}],
                 [{"fecha": "f", "motivo": "m"}], ["rv"]):
        with pytest.raises(cfg.VistasError):
            cfg.load_cola_tema({"cola_tema": malo}, entry="x")


# ── #565 · un eje con valor MULTILÍNEA no corta la lectura del bloque **Ejes:** ──────────────────

def _vista_565(metodo: str) -> str:
    return ("## Vista — X\n\n**Ejes:**\n\n- **rv:** a\n- **method:** " + metodo
            + "\n- **ml:** c\n\n- **Aporte al tema:** no es eje\n")


@pytest.mark.parametrize("metodo", [
    "(a) uno\n(b) dos",            # continuación SIN sangrar: la nota ya escrita (caso real)
    "(a) uno\n  (b) dos",          # continuación sangrada: lo que escribe `axis_bullet`
    "(a) uno\n\n  (b) dos",        # párrafo siguiente del mismo ítem, tras un blanco
])
def test_565_view_axes_lee_los_ejes_despues_de_un_valor_multilinea(metodo):
    assert cfg.view_axes(_vista_565(metodo)) == {("X", ""): {"rv", "method", "ml"}}


def test_565_el_blanco_seguido_de_linea_sin_sangria_sigue_cortando():
    """El corte en el blanco es lo que deja afuera `- **Aporte al tema:**` (no es un eje)."""
    assert "Aporte al tema" not in cfg.view_axes(_vista_565("a"))[("X", "")]
    texto = "**Ejes:**\n\n- **rv:** a\n\n(1) párrafo suelto\n- **ml:** c\n"
    assert cfg._axes_of_chunk(texto) == {"rv"}


def test_565_axes_block_end_es_el_final_del_ultimo_bullet():
    trozo = "**Ejes:**\n\n- **rv:** a\n- **m:** x\ny\n\n| tabla |\n"
    assert trozo[:cfg.axes_block_end(trozo)].endswith("y\n")
    assert cfg.axes_block_end("sin bloque") is None
    vacio = "**Ejes:**\n\n**Hueco:** nada\n"            # sin bullets: tras los blancos iniciales
    assert vacio[cfg.axes_block_end(vacio):] == "**Hueco:** nada\n"
    assert cfg.axes_block_end("**Ejes:**\n\n- **rv:** a") == len("**Ejes:**\n\n- **rv:** a")


def test_565_axis_bullet_sangra_la_continuacion_y_no_los_blancos():
    assert cfg.axis_bullet("m", " a\nb\n\nc ") == "- **m:** a\n  b\n\n  c"
    assert cfg.axis_bullet("m", "a") == "- **m:** a"


def test_574_note_read_for_es_la_vista_FECHADA_de_ese_sujeto():
    """#574 — la mitad por sujeto de `note_has_reading`: una vista de ESE sujeto con `fecha`."""
    def v(**k):
        return {"vistas": [{"sujeto": "S", "tipo": "star", **k}]}
    assert cfg.note_read_for(v(fecha="2026-01-01"), {"S", "s"}) is True
    assert cfg.note_read_for(v(fecha="2026-01-01"), {"T"}) is False
    assert cfg.note_read_for(v(), {"S"}) is False and cfg.note_read_for(v(fecha="  "), {"S"}) is False
    assert cfg.note_read_for({"vistas": "roto"}, {"S"}) is False, "forma rota: del lint"
    assert cfg.note_read_for({}, {"S"}) is False


def test_581_no_vista_y_vista_FECHADA_del_mismo_sujeto_es_error_de_forma(toy_vault):
    """#581 — `no_vista` dice «no se leyó desde X» y una vista FECHADA de X dice que sí: juntas son
    un error de forma. La entrada SIN fecha es el stub que la escotilla acompaña por diseño (#256)
    y no choca; tampoco choca la lectura fechada de OTRO sujeto."""
    nv = [{"sujeto": "ica", "motivo": "clasificado por título, no por lectura"}]
    with pytest.raises(cfg.VistasError, match="ica"):
        cfg.load_no_vista({"no_vista": nv, "vistas": [
            {"sujeto": "ica", "tipo": "theme", "fecha": "2026-10-01"}]}, entry="X")
    assert cfg.load_no_vista({"no_vista": nv, "vistas": [
        {"sujeto": "ica", "tipo": "theme"},
        {"sujeto": "indicadores-actividad", "tipo": "theme", "fecha": "2026-10-01"}]},
        entry="X") == nv


def test_582_registro_universe_es_la_union_de_los_cuatro_carriles(toy_vault):
    """#582 — búsquedas ∪ `extra_core` ∪ `sources:` (clave y stem) ∪ `decisiones`; si una
    búsqueda con papers no guardó sus `bibcodes` el universo sale incompleto (D-43: no se adivina)."""
    from conftest import seed_outside_registry
    seed_outside_registry()
    meta = cfg.theme_by_slug("drs")[1]
    assert cfg.registro_universe("drs", meta) == ({"2020A", "2021B", "2019Loc", "2018D"}, True)
    cfg.save_registro("drs", {"slug": "drs", "busquedas": [{"fecha": "x", "n_total": 0}]})
    assert cfg.registro_universe("drs", meta) == ({"2020A", "2019Loc"}, True)
    cfg.save_registro("drs", {"slug": "drs", "busquedas": [{"fecha": "x", "n_total": 5},
                                                          {"fecha": "y", "bibcodes": ["2021B"]}]})
    assert cfg.registro_universe("drs", meta) == ({"2020A", "2019Loc", "2021B"}, False)


def test_alcance_scope_item_matriz():
    """`cfg.scope_item`: el slug pelado es el directorio entero; `slug(N)`, N papers de él (#579)."""
    assert cfg.scope_item(" tau_ceti ") == ("tau_ceti", None)
    assert cfg.scope_item("tau_ceti(15)") == ("tau_ceti", 15)
    assert cfg.scope_item("tau_ceti ( 15 ) ") == ("tau_ceti", 15)
    assert cfg.scope_item("") == ("", None)


def test_la_firma_de_segunda_mano_verificada_es_de_FORMA_DURA():
    """#591 — D-58: sin `localizador` la firma afirma que B lo dice sin decir dónde (#205)."""
    with pytest.raises(cfg.VistasError, match="localizador"):
        cfg.load_verified_second_hand({"segunda_mano_verificada": [{"ref": "B", "que": "K",
                                                                     "motivo": "m"}]})
    with pytest.raises(cfg.VistasError, match="motivo suelto"):
        cfg.load_verified_second_hand({"segunda_mano_verificada": ["lo vi"]})
    with pytest.raises(cfg.VistasError, match="motivo suelto"):
        cfg.load_verified_second_hand({"segunda_mano_verificada": 5})
    assert cfg.load_verified_second_hand({}) == []
    ok = {"ref": " B ", "que": "K", "localizador": "p. 4", "motivo": "m", "extra": 1}
    assert cfg.load_verified_second_hand({"segunda_mano_verificada": [ok]}) == [
        dict(ok, ref="B")], "normaliza los campos y conserva el resto"


@pytest.mark.parametrize("loader,base,campo", [
    ("load_reviewed_second_hand", {"ref": "B", "que": "K", "motivo": "m"}, "motivo"),
    ("load_verified_second_hand", {"ref": "B", "que": "K", "localizador": "p. 3", "motivo": "m"},
     "localizador"),
    ("load_reviewed_warn", {"categoria": "impl_leaks", "ancla": "a1", "motivo": "m"}, "ancla"),
])
@pytest.mark.parametrize("malo", [[7], {"a": 1}, "<dónde lo dice B>", True])
def test_592_campo_de_firma_que_no_es_texto_BLOQUEA(toy_vault, loader, base, campo, malo):
    import lib_config as cfg
    clave = {"load_reviewed_second_hand": "segunda_mano_revisada",
             "load_verified_second_hand": "segunda_mano_verificada",
             "load_reviewed_warn": "warn_revisada"}[loader]
    assert getattr(cfg, loader)({clave: [base]}, entry="n")
    with pytest.raises(cfg.VistasError):
        getattr(cfg, loader)({clave: [dict(base, **{campo: malo})]}, entry="n")


def test_592_signature_text_acepta_numero_y_fecha_no_lista(toy_vault):
    import datetime
    import lib_config as cfg
    assert cfg.signature_text({"p": 7}, "p") == "7"
    assert cfg.signature_text({"f": datetime.date(2026, 10, 27)}, "f") == "2026-10-27"
    assert cfg.signature_text({"p": [7]}, "p") == ""
    assert cfg.signature_text({"p": "<p>"}, "p") == ""


def test_592_acepta_preprint_y_metadata_revisada_rechazan_lista(toy_vault):
    import lib_config as cfg
    with pytest.raises(SystemExit):
        cfg.load_acepta_preprint({"acepta_preprint": [{"bibcode": "B", "motivo": ["m"],
                                                       "fecha": "2026-10-27"}]}, entry="s")
    firma = {"campo": "author", "declarado": ["A", "B"], "catalogo": ["A"], "motivo": "m",
             "fecha": "2026-10-27"}
    assert cfg.metadata_review({"metadata_revisada": [firma]}, "author", ["A", "B"], ["A"])[0] == "firmada"
    assert cfg.metadata_review({"metadata_revisada": [dict(firma, motivo={"a": 1})]},
                               "author", ["A", "B"], ["A"])[0] == "rota"


def test_623_el_placeholder_o_un_booleano_no_son_motivo_en_extra_core_ni_en_aliases():
    """#623 — `extra_core` y `aliases_descartados` leían sus claves truthy: aceptaban el `<…>` que
    imprime el propio snippet y `motivo: true`. Ahora pasan por `declared_motive` como sus hermanos,
    y el mensaje sigue trayendo la forma canónica para pegar."""
    pegado = yaml.safe_load(cfg.extra_core_snippet([{"bibcode": "2020X"}]))
    for meta in (pegado, {"extra_core": [{"bibcode": "2020X", "via": "usuario", "motivo": True}]}):
        with pytest.raises(SystemExit) as e:
            cfg.load_extra_core(meta, entry="t")
        assert "le falta motivo" in str(e.value) and "extra_core:\n  - bibcode: 2020X" in str(e.value)
    for motivo in ("<motivo>", True, "sí"):
        with pytest.raises(SystemExit) as e:
            cfg.load_discarded_aliases({"aliases_descartados": [{"id": "Gaia DR3 1", "motivo": motivo}]},
                                       entry="t")
        assert "le falta motivo" in str(e.value) and "- id: Gaia DR3 1" in str(e.value)
    ok = [{"bibcode": "2020X", "via": "usuario", "motivo": "es core", "fecha": __import__("datetime").date(2026, 1, 1)}]
    assert cfg.load_extra_core({"extra_core": ok}, entry="t") is ok, "extra_core devuelve el crudo"



# ── #626 / #603 · un solo generador de YAML «para pegar», que re-parsea lo que emite ─────────────

RAROS = ["línea uno\nlínea dos", "a: b, {c} #d", "línea uno\nlínea dos: con , { } #", "null", "12"]


@pytest.mark.parametrize("v", RAROS)
def test_603_yaml_scalar_re_parsea_al_mismo_valor_en_las_dos_formas(v):
    assert yaml.safe_load(f"k: {cfg.yaml_scalar(v)}") == {"k": v}
    assert yaml.safe_load(f"{{k: {cfg.yaml_scalar(v, flow=True)}}}") == {"k": v}
    assert "\n" not in cfg.yaml_scalar(v), "un escalar de UNA línea"


def test_626_paste_yaml_rehusa_lo_que_no_re_parsea():
    with pytest.raises(ValueError, match="no re-parsea"):
        cfg.paste_yaml("x", [{"k": ("a",)}])   # tupla: vuelve lista


@pytest.mark.parametrize("motivo", RAROS)
def test_626_cada_snippet_pegado_en_su_lugar_re_parsea_al_valor(motivo):
    # extra_core (con el comentario de #479) — pegado bajo la entrada de la estrella
    ec = cfg.extra_core_snippet([{"bibcode": "2020x....1A"}], fields={"motivo": motivo})
    e = cfg.load_extra_core(yaml.safe_load(ec), entry="t")[0]
    assert e["motivo"] == motivo and e["pdf_source"] is None and "(#479)" in ec
    # acepta_preprint
    ap = cfg.acepta_preprint_snippet(["2020ApJ...1..1X"], motivo)
    assert cfg.load_acepta_preprint(yaml.safe_load(ap), entry="t")[0]["motivo"] == motivo
    # metadata_revisada — en el item de `sources:` (sangría 4) y en el frontmatter (columna 0)
    for destino in (None, "papers/2012Naik.md"):
        bloque = cfg.metadata_revisada_snippet("2012Naik", "author", "Naik", motivo, motivo,
                                               "2026-11-07", destino)
        pegado = f"sources:\n  - key: 2012Naik\n{bloque}" if destino is None else bloque
        fm = yaml.safe_load(pegado)
        firma = (fm["sources"][0] if destino is None else fm)["metadata_revisada"][0]
        assert firma["motivo"] == motivo and firma["catalogo"] == cfg._metadata_val(motivo)


@pytest.mark.parametrize("seccion, append", [
    ("descubrimientos", lambda: cfg.save_descubrimiento("test_star", {"fecha": "f"})),
    ("probes", lambda: cfg.save_probe("test_star", {"fecha": "f"})),
    ("no_disputas", lambda: cfg.save_no_disputa("test_star", _no_disputa())),
    ("capturas_web", lambda: cfg.save_captura_web("test_star", {"fecha": "f"})),
    # los que filtran para COMPUTAR (`conocidos`, idempotencia) y escribían lo filtrado
    ("barridos", lambda: cfg.save_barrido("test_star", {"fecha": "f", "bibcodes": ["b"]})),
    ("busquedas", lambda: cfg.save_busqueda("test_star", {"fecha": "f", "bibcodes": ["b"]})),
    ("cadena", lambda: cfg.save_paso("test_star", "query_ads")),
])
def test_604_el_append_del_registro_no_poda_una_entrada_no_mapa(toy_vault, seccion, append):
    # @inv INV-53
    """#604 — los append filtraban `isinstance(x, dict)`: una entrada escrita a mano (un string)
    desaparecía al «appendear». El registro es el único artefacto no regenerable: append real."""
    cfg.save_registro("test_star", {"slug": "test_star", seccion: ["nota a mano", {"fecha": "v"}]})
    append()
    lista = cfg.load_registro("test_star")[seccion]
    assert lista[:2] == ["nota a mano", {"fecha": "v"}] and len(lista) == 3


def test_662_el_append_no_pierde_un_escalar_suelto():
    # @inv INV-53
    """#662 · AUD-684 — `as_list` da `[]` para un escalar: `append_entry` escribía sólo lo nuevo y
    el valor escrito a mano desaparecía. Es una entrada más; `None` sigue siendo la lista vacía."""
    assert cfg.append_entry("nota a mano", {"f": 1}) == ["nota a mano", {"f": 1}]
    assert cfg.append_entry({"f": 0}, {"f": 1}) == [{"f": 0}, {"f": 1}]
    assert cfg.append_entry(None, {"f": 1}) == [{"f": 1}]


def test_639_catalog_abstract_explica_solo_si_la_nota_declara_sin_abstract():
    """#639 — la línea va DESPUÉS del abstract (#216 deduplica por el arranque) y sólo con el campo."""
    assert cfg.catalog_abstract("x", {}) == "x"
    assert cfg.catalog_abstract("x", {"sin_abstract": True}) == f"x\n\n{cfg.CATALOGO_SIN_ABSTRACT}"


def test_643_el_punto_de_una_abreviatura_no_cierra_la_clausula():
    """#643 — `_CLAUSULA_SEP` partía «SIAM J. Math. Data Sci. 2023» en «J.»: `deciding_clause`
    devolvía la `evidencia` de la propuesta trunca y la cola quedaba como bullet suelto. El `;` y el
    punto de fin de oración siguen partiendo."""
    t = ("El PDF en disco es el preprint de arXiv; la nota lo cataloga como SIAM J. Math. Data "
         "Sci. 2023. Ver Fig. 3, pp. 4-5 y Hong et al. (2023). Toda discrepancia es de versión.")
    assert cfg._CLAUSULA_SEP.split(t) == [
        "El PDF en disco es el preprint de arXiv;",
        "la nota lo cataloga como SIAM J. Math. Data Sci. 2023.",
        "Ver Fig. 3, pp. 4-5 y Hong et al. (2023).", "Toda discrepancia es de versión."]
    assert cfg.deciding_clause("El PDF en disco es la copia del editor (Ann. Statist. 2020). Fin.",
                               "publicado") == "El PDF en disco es la copia del editor (Ann. Statist. 2020)."



def test_659_el_comando_que_quita_la_caratula_cita_las_rutas(tmp_path, monkeypatch):
    """#659 (suma de #657) — `strip_cover_command` interpolaba las rutas sin comillas: un PDF
    local en `Mis papers/` (el carril `pdf:` de `ingest_theme`) daba un `mutool` que el shell parte
    en dos. La salida por defecto sigue siendo el marcador `<salida.pdf>`, que se reemplaza."""
    import shlex
    monkeypatch.setattr(cfg, "pdf_page_count", lambda pdf: (12, ""))
    src, out = tmp_path / "Mis papers" / "hal x.pdf", tmp_path / "Mis papers" / "hal x-sin.pdf"
    assert shlex.split(cfg.strip_cover_command(src, out)) == [
        "mutool", "merge", "-o", str(out), str(src), "2-12"]
    assert cfg.strip_cover_command(src).startswith("mutool merge -o <salida.pdf> ")


@pytest.mark.parametrize("mod, argv", [
    # C1 — two exclusive modes: the cascade ran the first and dropped the other with rc 0
    ("make_notes", ["--restamp-index", "--restamp-matrix"]),
    ("make_notes", ["--restamp-headers", "--rename-paper", "A", "B"]),
    ("triage", ["test_star", "--sintesis", "--extraccion", "subconjunto", "--reason", "r"]),
    ("triage", ["test_star", "--drop", "X", "--drop-source", "Y", "--reason", "r"]),
    ("triage", ["test_star", "--prioridad", "--drop-core", "X", "--reason", "r"]),
    ("harvest_views", ["test_star", "--restamp-salvedades", "--propose-pdf-leido"]),
    ("check_retractions", ["--paper", "X", "--slug", "test_star"]),
    # C2 — a modifier without the mode that reads it was ignored with rc 0
    ("make_notes", ["--restamp-index", "--url", "http://x", "--title", "t"]),
    ("make_notes", ["--restamp-index", "--fix-key"]),
    ("triage", ["test_star", "--prioridad", "--pointer", "p"]),
    ("triage", ["test_star", "--prioridad", "--n-papers", "3"]),
    ("triage", ["test_star", "--prioridad", "--bibcode", "B"]),
    ("triage", ["test_star", "--prioridad", "--reason", "r"]),
    ("harvest_views", ["test_star", "--propose-pdf-leido", "--paper", "B"]),
    ("harvest_views", ["test_star", "--restamp-salvedades", "--force"]),
    ("check_sources", ["test_star", "--campo", "year", "--motivo", "m"]),
    ("fetch_bibtex", ["--motivo", "m"]),
    ("fetch_bibtex", ["--paper", "X", "--slug", "test_star"]),
    # the other carriers `carriers.py --propose` enumerated (#409)
    ("contrast", ["--validar", "--preflight"]),
    ("contrast", ["--validar", "--filas"]),
    ("discover", ["--topics", "x", "--resolve", "10.1/x"]),
    ("discover", ["--resolve", "10.1/x", "--seed-terms", "a"]),
    ("repaginate", ["--list", "--apply", "r.json"]),
    ("sweep_external", ["--bibcodes", "X", "--yes"]),
    ("fetch_web", ["gp", "2006X", "https://example.org", "--no-note", "--title", "t"]),
    ("carriers", ["--check", "--propose", "lib_config.refuse_unhonored"]),
    ("carriers", ["--check", "--patron", "x"]),
    ("mutar", ["--todo", "--dirigida", "scripts/triage.py"]),
    ("mutar", ["--dirigida", "scripts/triage.py", "--ratchet"]),
    ("mutar", ["--todo", "--solo", "main"]),
    # #676 — the positional (and `--force`/`--theme`) a sweep mode never reads was dropped with rc 0
    ("make_notes", ["test_star", "--restamp-index"]),
    ("make_notes", ["--rename-paper", "A", "B", "test_star"]),
    ("make_notes", ["--restamp-matrix", "--force"]),
    ("make_notes", ["--restamp-headers", "--theme"]),
    ("make_notes", ["2006X", "--web", "--theme"]),
    ("repaginate", ["X", "--list"]),
    ("repaginate", ["--out", "d"]),
    ("repaginate", ["--apply", "r.json"]),
    ("contrast", ["test_star", "--preflight"]),
    ("contrast", ["test_star", "--validar", "gp"]),
    ("contrast", ["test_star", "--parafrasis", "n.md"]),
    ("query_ads", ["test_star", "--probe", "q"]),
])
def test_666_dos_modos_o_un_modificador_sin_su_modo_REHUSAN(toy_vault, monkeypatch, capsys, mod, argv):
    # @inv INV-169
    """#666 — `make_notes`, `triage` y `harvest_views` (y los otros portadores) despachaban en
    cascada: con dos modos corría el primero y el otro se descartaba con rc 0; y un modificador
    sin el modo que lo lee
    (`--url` sin `--web`, `--pointer` sin `--drop-source`, `--campo` sin `--firmar`…) no hacía
    nada. Exit 2 de argparse, sin escribir."""
    err = _refused(toy_vault, monkeypatch, capsys, mod, argv)
    # #682 — rc 2 alone also passes for a flag that was DELETED («unrecognized arguments»): the
    # refusal has to name an argument of this command line.
    nombrados = set(re.findall(r"--[\w-]+|<\w+>|archivos", err))
    assert nombrados & ({a for a in argv if a.startswith("--")} | {"<slug>", "<bibcode>", "archivos"}), err


def _refused(toy_vault, monkeypatch, capsys, mod, argv) -> str:
    """Run `mod.main()` with `argv`: exit 2, nothing written, and argparse's error text back."""
    import importlib
    from conftest import tree_digest
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "tools"))
    m = importlib.import_module(mod)
    antes = tree_digest(toy_vault.ROOT)
    monkeypatch.setattr(__import__("sys"), "argv", [f"{mod}.py", *argv])
    with pytest.raises(SystemExit) as e:
        m.main()
    assert e.value.code == 2
    assert tree_digest(toy_vault.ROOT) == antes
    err = capsys.readouterr().err
    assert "unrecognized arguments" not in err, err
    return err.rpartition("error:")[2]


@pytest.mark.parametrize("mod, argv, flag", [
    # AUD-698 — the dry-run and the re-stamp modes take the lens/type from the slug
    ("query_ads", ["test_star", "--theme", "--dry-run"], "`--theme`"),
    ("harvest_views", ["test_star", "--theme", "--restamp-salvedades"], "`--theme`"),
    ("harvest_views", ["test_star", "--theme", "--propose-pdf-leido"], "`--theme`"),
    # AUD-706 — a flag WITH a default (`usuario`, `""`, 2000, 25) never looked given
    ("query_ads", ["test_star", "--dry-run", "--rows", "5"], "`--rows`"),
    ("triage", ["test_star", "--via", "descubrimiento"], "`--via`"),
    ("triage", ["test_star", "--drop", "X", "--reason", "r", "--via", "descubrimiento"], "`--via`"),
    ("triage", ["test_star", "--pointer", "p"], "`--pointer`"),
    ("triage", ["test_star", "--prioridad", "--reason", ""], "`--reason`"),
    ("discover", ["--topics", "x", "--rows", "7"], "`--rows`"),
    ("discover", ["--resolve", "10.1/x", "--rows", "7"], "`--rows`"),
    ("mutar", ["--todo", "--solo", ""], "--solo"),
])
def test_682_el_flag_con_default_o_el_theme_que_el_modo_no_lee_REHUSA(toy_vault, monkeypatch, capsys,
                                                                     mod, argv, flag):
    # @inv INV-169
    """#682 — `refuse_unhonored` saw only what differed from `None`/`False`: a flag declared with a
    default (`--via usuario`, `--rows 2000`, `--pointer ""`) looked «not given» in every mode, and
    `--theme` was not paired where the mode reads the lens from the slug. All were dropped with
    rc 0 — and `triage --drop … --via descubrimiento` left `--via=descubrimiento` in `cadena`."""
    assert flag in _refused(toy_vault, monkeypatch, capsys, mod, argv)


# AUD-218 — cerrado en la pasada de fix de la auditoría 2026-09-04; vive acá desde #675
def test_AUD218_rename_reescribe_los_wikilinks_con_ancla(toy_vault):
    """  @inv INV-19
    AUD-218 — la regex del reescritor de `entity` aceptaba sólo `|` o `]]` tras el stem; el fix de
    AUD-168 se aplicó a `make_notes._wikilink_re` y no a su gemela. Desde #675 los dos renombradores
    (`entity.rename`, `make_notes.rename_paper`) comparten `cfg.rewrite_wikilinks`, hermanos
    `.verif.md` incluidos (su columna `Fuente` lleva el `[[bibcode]]`)."""
    cfg.PAPERS.mkdir(parents=True, exist_ok=True)
    f = cfg.PAPERS / "2020G.md"
    f.write_text("---\nbibcode: 2020G\n---\n\nVer [[gp_viejo#Régimen]] y [[gp_viejo^blk]] y [[gp_viejo]].\n",
                 encoding="utf-8")
    hermano = cfg.PAPERS / "2020G.verif.md"
    hermano.write_text("| [[gp_viejo|alias]] |\n", encoding="utf-8")
    assert cfg.rewrite_wikilinks("gp_viejo", "gp_nuevo") == sorted([f, hermano])
    txt = f.read_text(encoding="utf-8")
    assert "[[gp_viejo" not in txt and "[[gp_nuevo#Régimen]]" in txt and "[[gp_nuevo^blk]]" in txt, txt
    assert hermano.read_text(encoding="utf-8") == "| [[gp_nuevo|alias]] |\n"
    assert cfg.rewrite_wikilinks("gp_viejo", "gp_nuevo") == [], "nada que reescribir: no toca nada"


def test_675_fold_key_una_sola_forma_de_comparar_apellidos():
    """  @inv INV-159
    #675 (D5) — eran tres normalizadores que discrepaban sobre el mismo apellido (`check_sources.norm`
    no plegaba `ı ø ł ß`, el del lint no sacaba la diéresis suelta). Medido: `pdftotext` rinde
    «Hyvärinen» como `Hyv¨arinen`, y con ella el apellido «no estaba» en 6 de 7 primeras páginas."""
    assert cfg.fold_key("Hyv¨arinen") == cfg.fold_key("Hyvärinen") == "hyvarinen"
    assert cfg.fold_key("Adalı") == cfg.fold_key("Adali") == "adali"
    assert cfg.fold_key("Søndergaard") == "sondergaard" and cfg.fold_key("Łukasz") == "lukasz"
    assert cfg.fold_key("Crame/spl acute/r-Rao") == "crame spl acute r rao"
    assert cfg.fold_key("Gomez-Herrero1") == "gomez herrero 1", "el superíndice de afiliación se separa"
    assert cfg.fold_key(None) == ""


@pytest.mark.parametrize("autor, apellido", [
    ("Y. Bengio", "Bengio"), ("A. Y. Ng", "Ng"), ("A Y Ng", "Ng"), ("Ng, A. Y.", "Ng"),
    ("García y López", "García"), ("Rasmussen & Williams", "Rasmussen"),
    ("Gautam V. Pendse", "Pendse"), ("Al Moulla, Khaled", "Al Moulla"),
])
def test_684_author_surname_la_inicial_Y_no_es_la_conjuncion(autor, apellido):
    """  @inv INV-159
    #684 · AUD-707 — el corte en la conjunción «y» cortaba también la INICIAL `Y.`:
    `author_surname("Y. Bengio") == ""` apagaba la búsqueda por autor y hacía bloquear a
    `check_sources` contra un Crossref que dice `Bengio`. La conjunción va en minúscula."""
    assert cfg.author_surname(autor) == apellido


def test_684_check_sources_corta_autores_con_la_misma_regla():
    """  @inv INV-159
    #684 — `check_sources._SPLIT_AUTHORS` llevaba su copia del mismo corte (con la misma «y»)."""
    import check_sources as cs
    assert cs.family_match("Y. Bengio", "Bengio") and cs.family_match("A. Y. Ng", "Ng")
    assert cs._SPLIT_AUTHORS.split("Y. Le Bihan", maxsplit=1)[0] == "Y. Le Bihan"


@pytest.mark.parametrize("a, b", [
    ("Đorđević, M.", "Dordevic, M."), ("ĐORĐEVIĆ", "Dordevic"), ("Adalı", "Adali"),
    ("Hyv¨arinen", "Hyvarinen"), ("ØSTERGAARD", "Ostergaard"), ("𝑅™", "RTM"),
])
def test_684_fold_key_no_pierde_letras(a, b):
    """  @inv INV-159
    #684 · AUD-704 — `Đ` mayúscula faltaba en la tabla y el `encode("ascii","ignore")` la borraba:
    `fold_key("Đorđević") == "ordevic"`. Los compatibles (`𝑅`, `™`) siguen plegando a su letra."""
    assert cfg.fold_key(a) == cfg.fold_key(b)


def test_684_eth_y_thorn_de_pdftotext_siguen_separando():
    """  @inv INV-159
    #684 — en la salida de `pdftotext`, `ð`/`Þ`/`þ` son `(` `)` `+` sustituidos por la fuente
    (medido: 60 de 970 `.txt` de la instancia, todos así en la muestra). Plegarlos a `d`/`th`
    pegaba el apellido a la letra y `\bhyvarinen\b` dejaba de encontrarlo en la página."""
    assert "hyvarinen" in cfg.fold_key("ðHyvärinen 1999Þ").split()
    assert cfg.fold_key("ð1 þ eÞ") == "1 e"


def test_684_cada_letra_plegada_tiene_sus_dos_cajas():
    """  @inv INV-159
    #684 — la regla, no el síntoma: cada letra de la tabla que NFKD no descompone pliega igual en
    sus dos cajas (`fold_key` pasa a minúsculas ANTES de la tabla), así no puede volver a faltar
    la mayúscula de una."""
    for k in cfg._SIN_DESCOMPONER:
        letra = chr(k)
        assert cfg.fold_key(letra.upper()) == cfg.fold_key(letra) != "", letra


def test_675_iter_extractions_un_solo_recorrido_y_expone_el_ilegible(toy_vault):
    """#675 (D4) — seis lectores llevaban su copia del recorrido de `raw/extraccion/*/*.json`. El
    JSON que no es un objeto legible sale con `data = None`: el lector que tiene que DECIRLO
    (`replace_pdf`, sobre el paper que reemplaza) puede, y los demás lo saltean."""
    for slug, nombre, cuerpo in [("b", "2020B.json", '{"bibcode": "2020B"}'),
                                 ("a", "2020A.json", '{"bibcode": "2020A"}'),
                                 ("a", "roto.json", '{"bibcode": '), ("a", "lista.json", "[1]")]:
        (cfg.EXTRACCION / slug).mkdir(parents=True, exist_ok=True)
        (cfg.EXTRACCION / slug / nombre).write_text(cuerpo, encoding="utf-8")
    todo = [(f"{f.parent.name}/{f.name}", d) for f, d in cfg.iter_extractions()]
    assert todo == [("a/2020A.json", {"bibcode": "2020A"}), ("a/lista.json", None),
                    ("a/roto.json", None), ("b/2020B.json", {"bibcode": "2020B"})]
    assert [f.name for f, _d in cfg.iter_extractions("b")] == ["2020B.json"]


# ── #677 · the strict frontmatter parse and the one list surgery ───────────────────────────────
@pytest.mark.parametrize("head,ok,motivo", [
    ("a: 1\n", {"a": 1}, None),
    ("", {}, None),
    ("- a\n- b\n", None, "NO es un mapa (es list)"),
    ("una frase\n", None, "NO es un mapa (es str)"),
    ("a: [\n", None, "YAML inválido"),
    ("d: 2020-13-01\n", None, "YAML inválido"),
])
def test_parse_fm_block_refuses_what_is_not_a_map(head, ok, motivo):
    """#677 — `safe_load(...) or {}` let a LIST through to `.get`; an impossible date raises
    `ValueError`, not `YAMLError`. One parse, one motive (the one `fm_error` publishes).
    @inv INV-36"""
    fm, m = cfg.parse_fm_block(head)
    assert fm == ok
    assert (m is None) if motivo is None else (motivo in m)


def _lista(tmp_path, fm: str) -> Path:
    f = tmp_path / "n.md"
    f.write_text(f"---\n{fm}---\n\ncuerpo\n", encoding="utf-8")
    return f


def test_edit_fm_list_keeps_the_style_and_the_untouched_bytes(tmp_path):
    """#677 — flow is re-emitted whole by the dumper (AUD-145: the comma lives inside the item);
    block keeps the lines of every item that stays and renders only the new one.  @inv INV-147"""
    f = _lista(tmp_path, 'a: ["x, y",\n  z]\nb:\n  - "q"  # c\n  - r\nc: 1\n')
    assert cfg.edit_fm_list(f, "a", lambda cur: cur + ["w"]) == (True, "")
    assert cfg.edit_fm_list(f, "b", lambda cur: [x for x in cur if x != "r"] + ["s: t"]) == (True, "")
    texto = f.read_text(encoding="utf-8")
    assert "a: ['x, y', z, w]\n" in texto and '  - "q"  # c\n' in texto
    assert cfg.split_fm(texto) == {"a": ["x, y", "z", "w"], "b": ["q", "s: t"], "c": 1}
    assert texto.endswith("---\n\ncuerpo\n")
    assert cfg.edit_fm_list(f, "b", lambda cur: ["Q" if x == "q" else x for x in cur])[0] is True
    assert cfg.split_fm(f.read_text(encoding="utf-8"))["b"] == ["Q", "s: t"]


_LISTA_COMENTADA = ("a:\n  - x\n  # sobre y, a mano\n  - y\n  - z\n"
                    "  # cierre, a mano\nc: 1  # c\n")


@pytest.mark.parametrize("fn,quitada,puesta", [
    (lambda cur: [v for v in cur if v != "x"], "  - x\n", ""),       # the item before the comment
    (lambda cur: ["X" if v == "x" else v for v in cur], "  - x\n", "  - X\n"),     # renamed
    (lambda cur: [v for v in cur if v != "z"], "  - z\n", ""),       # the last one
])
def test_685_the_list_surgery_keeps_every_comment(tmp_path, fn, quitada, puesta):
    """#685 / AUD-708 — a line that is not an item belonged to the group of the item before it, so
    removing or renaming that item took the hand-written comment with it, without a word. Before
    and after differ ONLY in the item's line.  @inv INV-173"""
    f = _lista(tmp_path, _LISTA_COMENTADA)
    antes = f.read_text(encoding="utf-8")
    assert cfg.edit_fm_list(f, "a", fn) == (True, "")
    assert f.read_text(encoding="utf-8") == antes.replace(quitada, puesta, 1)


def test_685_a_comment_inside_an_open_quote_is_the_value_not_a_comment(tmp_path):
    """#685 — only an open quoted scalar makes a `#` line content (#327 wraps it): removing that
    item still takes its whole value, and an indented comment after a plain item survives.
    @inv INV-173"""
    f = _lista(tmp_path, "a:\n- 'x\n  # dentro'\n- y\n  # fuera\n- z\n")
    assert cfg.edit_fm_list(f, "a", lambda cur: [v for v in cur if v not in ("x # dentro", "y")]) == (True, "")
    assert f.read_text(encoding="utf-8").startswith("---\na:\n  # fuera\n- z\n---")


def test_685_a_new_key_goes_at_the_end_and_a_flow_list_is_re_emitted_whole(tmp_path):
    """#685 / AUD-712 — the two choices of #677, stated: a key the writer creates goes at the END of
    the frontmatter (not after a neighbour), and a flow list is re-emitted whole by the dumper (its
    inline comment does not survive: the line IS the key's).  @inv INV-173"""
    f = _lista(tmp_path, "pdf: x.pdf\n# a mano\nb: [p, q]  # c\nz: 1\n")
    assert cfg.set_fm_scalar(f, "pdf_source", "eprint") is True
    assert cfg.edit_fm_list(f, "b", lambda cur: cur + ["r"]) == (True, "")
    assert f.read_text(encoding="utf-8").startswith(
        "---\npdf: x.pdf\n# a mano\nb: [p, q, r]\nz: 1\npdf_source: eprint\n---")


def test_edit_fm_list_null_becomes_a_block_list(tmp_path):
    f = _lista(tmp_path, "a: null\nc: 1\n")
    assert cfg.edit_fm_list(f, "a", lambda cur: cur + ["x"]) == (True, "")
    assert f.read_text(encoding="utf-8").startswith("---\na:\n- x\nc: 1\n")


@pytest.mark.parametrize("fm,campo,fn,esperado", [
    ("a: [x]\n", "a", lambda cur: cur, (False, "")),                 # nothing to change
    ("c: 1\n", "a", lambda cur: [x for x in cur if x != "y"], (False, "")),   # absent, mute
    ("c: 1\n", "a", lambda cur: cur + ["y"], (None, "no está")),     # absent and would grow
    ("a: x\n", "a", lambda cur: cur, (None, "no es una lista")),
    ("- x\n", "a", lambda cur: cur, (None, "NO es un mapa")),
    ("a:\n  - x\n    y\n  - z\n", "a", lambda cur: cur + ["w"], (True, "")),   # wrapped item
    ("a: ''\n", "a", lambda cur: cur + ["y"], (None, "escalar con valor")),
    ("a:  # c\n  - x\n", "a", lambda cur: cur + ["w"], (True, "")),   # comment after the key
    ("a:\n- 'x - y\n  - z'\n- w\n", "a", lambda cur: cur + ["v"], (True, "")),  # `- ` continuation
    ("a:\n  -\n    x\n", "a", lambda cur: cur + ["w"], (None, "sin un `- ` por valor")),
    ("a:\n- x\n  # c\n- y\n", "a", lambda cur: cur[::-1], (None, "reordena")),   # #685
])
def test_edit_fm_list_says_when_it_could_not(tmp_path, fm, campo, fn, esperado):
    """#677 — `False` only for «nothing to do» (so walking every paper is mute); `None` + motive
    for every refusal, which the caller says (INV-139).  @inv INV-147"""
    f = _lista(tmp_path, fm)
    antes = f.read_text(encoding="utf-8")
    ok, motivo = cfg.edit_fm_list(f, campo, fn)
    assert ok is esperado[0] and esperado[1] in motivo
    if ok is not True:
        assert f.read_text(encoding="utf-8") == antes
    else:
        assert cfg.split_fm(f.read_text(encoding="utf-8"))[campo] == fn(cfg.split_fm(antes)[campo])
        assert "# c" in f.read_text(encoding="utf-8") or "# c" not in antes


def test_edit_fm_list_without_frontmatter_refuses(tmp_path):
    f = tmp_path / "n.md"
    f.write_text("sin frontmatter\n", encoding="utf-8")
    assert cfg.edit_fm_list(f, "a", lambda cur: cur + ["x"])[0] is None


def test_678_load_ads_distingue_ausente_de_corrupto(toy_vault):
    """#678 — `build/<slug>/ads.json` AUSENTE es un estado legítimo (`None`: cada lector decide qué
    hace sin corrida); CORRUPTO no es «no hay corpus». Once lectores hacían `json.loads` a mano y el
    roto les llegaba como traceback, o se leía como corpus vacío. Y la negativa sale por
    `cli_exit` como guarda, no como crash.  @inv INV-172"""
    assert cfg.load_ads("nunca_ingestado") is None
    d = cfg.ROOT / "build" / "roto"
    d.mkdir(parents=True)
    (d / "ads.json").write_text('{"records": [', encoding="utf-8")     # Ctrl-C a mitad
    with pytest.raises(cfg.UnreadableAds) as exc:
        cfg.load_ads("roto")
    assert "build/roto/ads.json" in str(exc.value) and "query_ads.py roto" in str(exc.value)
    (d / "ads.json").write_text("[]", encoding="utf-8")                # parsea, no es mapa
    with pytest.raises(cfg.UnreadableAds):
        cfg.load_ads("roto")
    (d / "ads.json").write_text('{"records": []}', encoding="utf-8")
    assert cfg.load_ads("roto") == {"records": []}

    def revienta():
        raise cfg.UnreadableAds("ads roto de prueba")
    with pytest.raises(SystemExit) as out:
        cfg.cli_exit(revienta)
    assert "⛔" in str(out.value) and "ads roto de prueba" in str(out.value)


@pytest.mark.parametrize("forma", sorted(ADS_ROTOS))
def test_683_ads_json_roto_es_negativa_en_todas_sus_formas(toy_vault, forma):
    """#683 — ABSENT is «no run» (`None`); BROKEN —does not parse, is not an object, or has no
    `records` list— is a refusal. An object without `records` used to pass as healthy: `triage` read
    it as «0 core, nothing pending» and the fetchers died with `KeyError`. The message gives the
    command that regenerates the file, with `--theme` on a theme (INV-141).  @inv INV-172"""
    assert cfg.load_ads("test_star") is None
    write_ads_roto("test_star", forma)
    with pytest.raises(cfg.UnreadableAds) as exc:
        cfg.load_ads("test_star")
    assert "`build/test_star/ads.json`" in str(exc.value)
    assert "`python scripts/query_ads.py test_star`" in str(exc.value)
    write_yaml(cfg.THEMES_YAML, {"ica": {"concept": "ica", "area": "methods"}})
    write_ads_roto("ica", forma)
    with pytest.raises(cfg.UnreadableAds) as exc:
        cfg.load_ads("ica")
    assert "`python scripts/query_ads.py ica --theme`" in str(exc.value), str(exc.value)


def test_695_subject_slug_no_inventa_el_slug_de_una_estrella_sin_slug(monkeypatch):
    """#695 — sin `slug` la estrella no es un sujeto (`all_subjects` la descarta, `star_by_slug` no la
    encuentra): `subject_slug` devolvía su NOMBRE como slug, justo la forma de #435, y quien lo
    usara buscaba `registro/GJ 581.yaml`. El alias de un tema resuelve, como ya lo contaba el
    alcance de `--cierre`. Y `star_by_slug` tolera la entrada que no es mapa, como
    las tres copias del lint que reemplaza.  @inv INV-154"""
    monkeypatch.setattr(cfg, "load_stars", lambda: {"GJ 581": {"aliases": ["Gl 581"]},
                                                    "Vacía": None, "tau Cet": {"slug": "tau_cet"}})
    monkeypatch.setattr(cfg, "load_themes", lambda: {"ica": {"concept": "ica", "aliases": ["noisy ICA"]}})
    assert cfg.subject_slug("Gl 581") is None
    assert cfg.star_by_slug("tau_cet")[0] == "tau Cet"
    # el alias de un TEMA también es un nombre de reclamo: `notas_del_slug` ya lo contaba
    assert cfg.subject_slug("Noisy  ICA") == "ica"
    # … pero el nombre PROPIO de un sujeto le gana al alias de otro: en la Tesis `icasso` es alias
    # de `ica` y slug de su radio, y con el alias primero `delete ica` le sacaba el reclamo a 20
    # papers de `icasso` y `delete icasso` no le sacaba ninguno.
    monkeypatch.setattr(cfg, "load_themes", lambda: {"ica": {"concept": "ica", "aliases": ["ICASSO"]},
                                                     "icasso": {"concept": "icasso"}})
    assert cfg.subject_slug("icasso") == "icasso" and cfg.subject_slug("ICASSO") == "icasso"
# ── #697 · copias residuales (INV-154): una regla, una función ──────────────────────────────────

def test_697_una_lectura_es_UNA_regla_en_los_tres_lectores():
    # @inv INV-154
    """#697 (G2 §2) — «una lectura = vista con `fecha`» vivía tres veces: `note_has_reading` sin
    `strip` y sobre la lista cruda, `note_read_for` con `strip` y tras `load_vistas`, y `load_no_vista`
    con una tercera mezcla. La misma nota de un sujeto salía `extraida` sin sujeto y `stub` con él."""
    blanca = {"vistas": [{"sujeto": "X", "tipo": "star", "fecha": " "}]}
    assert cfg.note_has_reading(blanca) is False, "una `fecha` en blanco no es una lectura"
    typo = {"vistas": [{"sujeto": "X", "tipo": "estrella", "fecha": "2026-01-01"}]}
    assert cfg.note_has_reading(typo) is cfg.note_read_for(typo, {"X"}) is True, \
        "el typo de `tipo` es hallazgo del lint, no borra la lectura fechada"


def test_697_save_registro_usa_la_regla_de_registro_error(toy_vault):
    # @inv INV-154
    """#697 (G2 §2) — `registro_error` daba por sano un registro vacío (o sólo un comentario) y
    `save_registro` lo rehusaba con «no parsea a un mapa»: el lint callaba y la cadena abortaba."""
    cfg.REGISTRO.mkdir(parents=True, exist_ok=True)
    f = cfg.registro_path("s")
    f.write_text("# sólo un comentario\n", encoding="utf-8")
    assert cfg.registro_error("s") is None
    cfg.save_registro("s", {"decisiones": {}})
    assert cfg.load_registro("s") == {"decisiones": {}}
    f.write_text("- una lista\n", encoding="utf-8")
    assert cfg.registro_error("s")
    with pytest.raises(RuntimeError, match="no lo piso a ciegas"):
        cfg.save_registro("s", {"decisiones": {}})


def test_697_headings_glued_to_table_no_mira_adentro_de_un_fence():
    # @inv INV-154
    """#697 (G2 §2) — «qué es una fila de tabla» es la de `split_table_rows` (`_unfenced_lines`):
    la tabla dentro de ``` es un ejemplo, y el `##` que la sigue adentro del bloque no es encabezado."""
    body = "x\n```markdown\n| a | b |\n## no es encabezado\n```\n"
    assert cfg.headings_glued_to_table(body) == []
    assert cfg.headings_glued_to_table("| a |\n## Papers\n") == [(2, "## Papers")]


def test_el_anio_se_lee_igual_en_todos_lados():
    """#700 — Tres copias; la del lint anclaba al principio y no veía `c. 2011`."""
    assert [cfg.year_of(v) for v in (2011, "2011a", "2011-12-12", "c. 2011", "s/f", None)] == \
        [2011, 2011, 2011, 2011, None, None]


def test_no_sintetizado_sin_motivo_no_decide_en_ningun_lector():
    """#700 — `make_notes` exigía motivo y `harvest_views` no: la entrada pelada cerraba la propuesta."""
    fm = {"no_sintetizado": [{"sujeto": "ica"}], "cola_tema": [{"tema": "pca"}]}
    assert cfg.no_sintetizado_subjects(fm) == set() and cfg.cola_tema_subjects(fm) == set()
    import harvest_views as hv
    temas = {"temas": [{"tema": "ica", "aporta": False, "motivo": "fila"}]}
    assert [k for k, _ in hv.theme_decision_proposals(fm, temas, "2026-12-13")] == ["no_sintetizado"]


def test_712_pending_candidates_resta_lo_decidido_y_devuelve_lo_anulado(toy_vault):
    """#712 — pendiente = candidato sin decisión vigente: `descartado` y `aceptado` salen, `anulada`
    (D-52) vuelve, y un elemento que no es mapa no revienta."""
    cfg.save_decisiones("s", {k: {"decision": d, "motivo": "m", "fecha": "2026-01-01"} for k, d in
                              (("A", cfg.DESCARTADO), ("B", "aceptado"), ("C", cfg.ANULADA))})
    data = {"candidates": [{"bibcode": b} for b in "ABCD"] + ["no mapa"]}
    assert [c["bibcode"] for c in cfg.pending_candidates("s", data)] == ["C", "D"]
    assert cfg.pending_candidates("s", None) == []


def test_718_un_puntero_de_lfs_no_es_un_pdf_y_hashea_como_el_contenido(toy_vault):
    """#718 — the pointer exists on disk, so every «is there a PDF?» said yes; and its own bytes
    hashed as another source, which expired every verified pair of a clone without LFS."""
    import hashlib
    import lib_blocks as lb
    real = b"%PDF-1.4 contenido"
    oid = hashlib.sha256(real).hexdigest().encode()
    d = toy_vault.PDFS / "s"
    d.mkdir(parents=True, exist_ok=True)
    (d / "2020A.pdf").write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:" + oid + b"\nsize 18\n")
    (d / "2020B.pdf").write_bytes(real)
    motivo = cfg.unfetched_pdf("2020A")
    assert "git lfs pull --include" in motivo and "raw/pdfs/s/2020A.pdf" in motivo
    assert cfg.unfetched_pdf("2020B") is None and cfg.unfetched_pdf("2020SinPdf") is None
    assert lb.bytes_hash(d / "2020A.pdf") == lb.bytes_hash(d / "2020B.pdf")


@pytest.mark.parametrize("comentario", ["# a mano", "  # a mano"])
def test_728_un_comentario_entre_items_no_duplica_ni_se_pierde(tmp_path, comentario):
    """#728 — the span of the key ended at a column-0 comment: the items below stayed orphaned, still
    parsed, and every run duplicated them. Indented, the comment vanished.  @inv INV-173"""
    f = tmp_path / "n.md"
    f.write_text(f"---\nx: 1\na:\n- p: 1\n{comentario}\n- p: 2\nz: 3\n---\n\ncuerpo\n", encoding="utf-8")
    original = f.read_bytes()
    assert cfg.stamp_fm_fields(f, {"a": [{"p": 1}, {"p": 2}]}) is False and f.read_bytes() == original
    for n in (3, 4):
        assert cfg.stamp_fm_fields(f, {"a": [{"p": 1}, {"p": n}]}) is True
        t = f.read_text(encoding="utf-8")
        assert cfg.split_fm(t) == {"x": 1, "a": [{"p": 1}, {"p": n}], "z": 3}
        assert t.count("# a mano") == 1
    assert cfg.stamp_fm_fields(f, {"a": [{"p": 1}, {"p": 4}]}) is False
