"""Los dos `_mailto` (Crossref y OpenAlex) son gemelos: se prueban UNA VEZ, parametrizado.

Red #2 del CLAUDE.md: *si N módulos prometen la misma forma, se prueba una vez parametrizada, no con
prosa en N docstrings*. Los dos leen el mismo lector opt-in (`lib_config.get_mailto`) para el "polite
pool" de su API, los dos prometen no hardcodear la dirección (es per-instancia) y los dos degradan al
pool público si no hay.

⛔ **Desde 2026-08-28 el mailto NO sale de `git config user.email`.** Esa dirección es dato personal
del operador, entregado a git para autoría — no para egress a tres servicios de terceros en cada
corrida, sin opt-in y sin forma de apagarlo. Medido en vivo ese día: doce llamadas lo llevaron,
embebido en la URL y por lo tanto en cualquier mensaje de `raise_for_status` y en cualquier log de
proxy. Ahora se declara una vez, en un archivo gitignored, exactamente como el token de ADS.

Salieron de la pasada `/auditar` del 2026-08-24: eran 2 de las 10 funciones que sobrevivían al gate
de mutación, y las únicas de esas 10 que no necesitan red, o sea las más baratas de bajar del techo
(AUD-35).

⚠ La única diferencia entre los dos es el **valor de ausencia**, y es deliberada: Crossref devuelve
`None` (el llamador arma el User-Agent con o sin mailto) y OpenAlex `""` (va como query param). Por
eso el vacío se parametriza en vez de asumirse igual — si alguien los "unifica", este test lo dice.

AUD-276 (2026-09-04): el wrapper `check_retractions._mailto` se eliminó —era `cfg.get_mailto() or
None` y nada más—, así que el gemelo de Crossref se lee desde el User-Agent que `_ua()` arma, que
es donde el opt-in termina viajando. #675: salió también `openalex._mailto` (delegaba puro), y el
gemelo de OpenAlex se lee del `mailto` de la URL que arma `_get`.
"""
from __future__ import annotations

import sys
import urllib.parse
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import check_retractions          # noqa: E402
import openalex                   # noqa: E402

def _mailto_crossref():
    """Crossref's twin no longer has a `_mailto` wrapper (AUD-276): the opt-in is read inline in
    `_ua()` and travels in the User-Agent. Reading it back from there IS the behaviour that
    matters — a wrapper returning the right string but never reaching the header would pass the
    old probe and leak nothing useful."""
    ua = check_retractions._ua()["User-Agent"]
    return ua.split("mailto:", 1)[1].rstrip(")") if "mailto:" in ua else None


def _mailto_openalex():
    """OpenAlex's twin lost its `_mailto` wrapper too (#675): the opt-in is read inline in `_get`
    and travels as the `mailto` query param. Read back from the URL that `_get` sends, as Crossref's
    is read back from its User-Agent."""
    urls = []

    class _R:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {}

    real = openalex.requests.get
    openalex.requests.get = lambda url, **k: urls.append(url) or _R()
    try:
        openalex._get({})
    finally:
        openalex.requests.get = real
    return urllib.parse.parse_qs(urllib.parse.urlsplit(urls[0]).query).get("mailto", [""])[0]


class _Gemelo:
    """A twin under test: the module (for `subprocess` spying) plus how to read its mailto."""
    def __init__(self, mod, leer):
        self.mod, self._leer = mod, leer
        self.__name__ = mod.__name__
        self.subprocess = mod.subprocess

    def _mailto(self):
        return self._leer()


GEMELOS = [
    pytest.param(_Gemelo(check_retractions, _mailto_crossref), None, id="crossref"),
    pytest.param(_Gemelo(openalex, _mailto_openalex), "", id="openalex"),
]


@pytest.mark.parametrize("mod, vacio", GEMELOS)
def test_mailto_sale_del_opt_in_declarado(mod, vacio, monkeypatch, toy_vault):
    """  @inv INV-67"""
    monkeypatch.setenv("ALMAGESTO_MAILTO", "  alguien@example.org \n")
    assert mod._mailto() == "alguien@example.org", "se usa el opt-in declarado, sin espacios"
    monkeypatch.delenv("ALMAGESTO_MAILTO")
    toy_vault.MAILTO_FILE.parent.mkdir(parents=True, exist_ok=True)
    toy_vault.MAILTO_FILE.write_text("otro@example.org\n", encoding="utf-8")
    assert mod._mailto() == "otro@example.org", "el archivo de config es la otra mitad del opt-in"


@pytest.mark.parametrize("mod, vacio", GEMELOS)
def test_sin_opt_in_cae_al_pool_publico(mod, vacio, monkeypatch, toy_vault):
    """Sin declaración explícita **no sale ninguna dirección**. Las tres APIs funcionan igual; el
    mailto sólo compra un tier de rate-limit más rápido."""
    monkeypatch.delenv("ALMAGESTO_MAILTO", raising=False)
    assert mod._mailto() == vacio


@pytest.mark.parametrize("mod, vacio", GEMELOS)
def test_el_email_de_git_NO_se_usa(mod, vacio, monkeypatch, toy_vault):
    """La regresión que este cambio cierra: aunque `git config user.email` esté configurado —el caso
    normal en cualquier repo— **no** viaja a OpenAlex, Crossref ni Unpaywall."""
    monkeypatch.delenv("ALMAGESTO_MAILTO", raising=False)
    llamadas = []

    class R:
        stdout = "personal@midominio.org\n"

    def espia(*a, **k):
        llamadas.append(a)
        return R()

    monkeypatch.setattr(mod.subprocess, "run", espia)
    assert mod._mailto() == vacio, "el email de git se filtró al polite pool"
    assert llamadas == [], "ni siquiera se le pregunta a git por el email"


@pytest.mark.parametrize("mod, vacio", GEMELOS)
def test_mailto_no_hardcodea_ninguna_direccion(mod, vacio):
    """La promesa explícita de los dos docstrings: la dirección es per-instancia. `openalex` tenía
    una de ejemplo fija y toda request salía con un mail falso — lo contrario de la cortesía que el
    pool pide."""
    fuente = (SCRIPTS / f"{mod.__name__}.py").read_text(encoding="utf-8")
    assert "@example." not in fuente.split('"""', 2)[-1], "dirección hardcodeada fuera del docstring"
