# tools/vault-ingest

Converts what lands in the Obsidian vault inbox into Markdown notes with [Docling](../../rag/docling/compose.yml)
(`DOCLING_URL`, default `http://127.0.0.1:45800`). No compose: a script and two systemd user units.

| Piece | What |
|---|---|
| `vault-ingest` | the converter: `<vault>/inbox/<file>` → `<vault>/inbox/docs/<name>.md`, original archived in `inbox/files/` and linked from the note; Markdown and text skip conversion; failures to `inbox/files/failed/` |
| `vault-ingest.path` | watches `<vault>/inbox` (`PathChanged`); only its top level is a drop zone |
| `vault-ingest.service` | oneshot that runs the script when the path unit fires |

Install: script to `~/.local/bin`, units to `~/.config/systemd/user`, then `systemctl --user enable --now vault-ingest.path`.
The vault is `$VAULT` (default `~/.config/memory`).
