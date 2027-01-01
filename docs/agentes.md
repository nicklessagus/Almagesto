# Qué agente usar — capacidades, no un programa (#715)

Los scripts no invocan a ningún agente. Los textos (`CLAUDE.md`, los skills, los prompts generados)
piden **capacidades**; cuando nombran a Claude Code es como ejemplo.

⚠ **Probado sólo con Claude Code.** Lo demás sale de la documentación de cada agente (2027-01-01): falta
correrlo.

## Qué necesita cada operación

| Operación | Comandos y archivos | Ver páginas de PDF | Lecturas aisladas |
|---|---|---|---|
| Scripts, lint, ground-truth, registro | no hace falta agente | — | — |
| `setup`, `query-corpus` | sí | sólo para confirmar un dato | no |
| `ingest-star`, `ingest-theme`, `append-knowledge` | sí | **sí** | una por paper |
| `verify-citations`, `audit-note`, `find-contradictions` | sí | **sí** | una por fuente, frente o par |
| `test-hypothesis`, `maintain` | sí | **sí** | al leer papers o verificar |

- **Ver el PDF.** Si la herramienta de lectura no abre PDFs, se pasa la página a imagen:
  `pdftoppm -r 150 -png -f N -l N <pdf> <salida>` (viene con poppler, que ya es dependencia).
  **Un modelo que no ve imágenes no extrae ni verifica**: el `.txt` pierde fórmulas y tablas sin avisar
  (#205). Sirve para consultar y para correr scripts.
- **Lecturas aisladas.** Lo que importa es que cada lectura vea una sola fuente, no que corran en
  paralelo. Sin subagentes, se abre **una sesión nueva por prompt**: `extraction_prompt.py` lo imprime y
  `verify_fanout.py` deja uno por fuente en `<out>/prompts/`. El subagente tiene que poder **escribir
  archivos** (#219).
- **Contexto.** `CLAUDE.md` pesa ~72 KB y el skill más largo ~57 KB, antes de abrir un paper.

## Dónde encuentra cada agente las instrucciones

`AGENTS.md` y `.agents/skills` son **symlinks** a `CLAUDE.md` y `.claude/skills`: se edita siempre el
original. En Windows, git los crea sólo con `core.symlinks=true` y el modo desarrollador activado.

| Agente | Instrucciones | Skills | Qué configurar |
|---|---|---|---|
| Claude Code | `CLAUDE.md` | `.claude/skills/` | nada |
| pi | `AGENTS.md` | `.agents/skills/` (pide confiar en la carpeta) | el modelo en `~/.pi/agent/models.json`, con `"input": ["text", "image"]`: sin eso no consta que reciba las páginas. Sin subagentes propios: una corrida `pi -p` por prompt |
| OpenCode | `AGENTS.md` | las dos carpetas | el modelo; con Ollama detecta los locales solo |
| Codex | `AGENTS.md` | `.agents/skills/` | `project_doc_max_bytes = 131072` en `~/.codex/config.toml`: el default (32 KiB) **corta el archivo** |
| Gemini CLI | `GEMINI.md` por default | `.agents/skills/` | `"context": {"fileName": "AGENTS.md"}` en `.gemini/settings.json` |

`.claude/rules/` se carga sola sólo en Claude Code: en otro agente hay que leer la regla de la carpeta
antes de tocar una nota (`CLAUDE.md` § *Frontmatter obligatorio*).

## Antes de confiar en otro modelo

Que corra no quiere decir que juzgue bien. `scripts/bench_verify.py` siembra citas falsas en tu bóveda y
mide cuántas caza (modo benchmark del skill `verify-citations`): corrélo con el modelo nuevo y comparalo
con el que usabas, sobre la misma siembra.
