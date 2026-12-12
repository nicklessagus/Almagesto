# Validación en la instancia — qué revisar antes de cerrar cada issue

Para el agente **validador** de una bóveda poblada (`Almagesto-Tesis`): el template implementa y
pushea; la instancia mergea (`docs/migracion-instancia.md` §0), **valida contra su contenido real**,
y **cierra el issue en GitHub con la medición** — o lo devuelve con lo que falló. Acá va, por
issue, qué entró, cómo validarlo y qué cuenta como «devolver».

⛔ **Sin medición no se cierra.** Un issue nació de un caso medido en la instancia; se cierra cuando
ese caso, corrido de nuevo, hace lo que el fix promete. Lo que no se pudo correr se declara.

Una sección por issue **abierto**, nombrando la sección de la guía de migración que corresponde; al
cerrarse, sale (la medición queda en el comentario del issue y en `docs/mediciones.md`).

---

## §#684 — v1.415.81 · `author_surname` con inicial `Y.` y `fold_key` con `Đ` (guía §0)

Tras el merge, en la Tesis: `python scripts/lint.py` y `python scripts/check_sources.py <slug>
--dry-run` sobre los temas con `sources:` (`ica`, `ica-ruido`, `icasso`, …). Esperado: **ningún
cambio** — medido en `5bb3d653`, los 461 autores, 655 títulos y 970 `.txt` pliegan y cortan igual
antes y después. Y `python -c "import sys; sys.path.insert(0,'scripts'); import lib_config as c;
print(c.author_surname('Y. Bengio'), c.fold_key('Đorđević'))"` → `Bengio dordevic`. Devolver si
algún veredicto `autor` aparece o cambia.
## §#687 — tests que no podían fallar y la marca INV-171 (v1.415.82)

Sólo tests y doc: ningún script cambia lo que lee, detecta o escribe. **Qué correr tras el merge:**
`python scripts/lint.py` y `python scripts/contrast.py --validar` — se espera **el mismo rc y el
mismo reporte** que antes del merge (salvo la fecha). `python tools/mutar.py --trazabilidad --solo
INV-171` sobre el template: 3 filas, 0 con atribución falsa. Devolver si el lint o `contrast` cambian.
