# Usar la bóveda desde otro repo — contrato para quien consume

Un agente de otro repo no carga el `CLAUDE.md` de la bóveda (#701). **No copies este archivo: importalo**
con una línea en el `CLAUDE.md` de tu repo, con la ruta a la bóveda que leés:

```
@/ruta/a/la/boveda/docs/consumidores.md
```

Así hay una sola versión, y la que viaja por merge con la bóveda es la que rige. Lo propio de tu repo
(p. ej. qué unidad de localizador usa tu informe) va aparte en tu `CLAUDE.md`, sin contradecir esto.

- **Sólo lectura.** Se saca un valor, una ecuación o un mecanismo; nada de tu lado entra a la bóveda.
- **Todo viaja con su `[[bibcode]]`**: en un comentario junto al código que lo usa, o como cita en el informe.
- **Se confirma en el PDF** (`vault/raw/pdfs/**/<bibcode>.pdf`), en el localizador que declara la nota
  (`§3.1`, `Ec. 4`, `Tabla 2`, `p. 7`), y se cita **el localizador visto**: sección, ecuación, figura,
  tabla o página (la unidad del original sobrevive al paso preprint → editor, #500).
- **El `.txt` de `vault/raw/fulltext/` sirve para ubicar, no para citar**: pierde fórmulas, tablas-imagen
  y figuras sin avisar; un `grep` vacío no prueba que la fuente no lo diga. (Excepción: fuente web,
  donde el `.txt` es la captura.)
- **Con `pdf_source: eprint`** el PDF es el preprint: una discrepancia numérica puede ser de versión.
- **Si la fuente difiere de la nota**, usá lo que dice la fuente, con su página, y avisá con: fecha,
  nota, `[[bibcode]]`, afirmación, localizador declarado, lo visto con su localizador, y el caso
  (`difiere | localizador | la fuente calla | no decidible`). No lo corrijas de tu lado en silencio.

