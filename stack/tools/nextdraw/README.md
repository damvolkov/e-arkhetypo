# tools/nextdraw

[Next AI Draw.io](https://github.com/DayuanJiang/next-ai-draw-io) (Apache-2.0): a chat beside a draw.io canvas. The
model draws a diagram from a prompt (or a screenshot, a PDF) and keeps editing it turn by turn — add a node, wire it,
restyle it — with versions and undo. draw.io is bundled in the image and served from `/drawio`, same origin: the page
loads nothing from outside the host (checked 2026-12-14: every request to `127.0.0.1`).

| Piece | What |
|---|---|
| `compose.yml` | built from `Dockerfile`; provider chosen by `NEXTDRAW_PROVIDER` |
| `Dockerfile` | the upstream image with the house name and mark: `NextDraw` in titles and manifest, Demian's Δ as icon |
| `brand/` | `icon.svg`, the source; `favicon.ico` (16/32/48) and the 192/512 PNGs drawn from it |
| `.env.example` | port, slot URL/key/model, output cap, optional admin password |
| `nextdraw.service` | the systemd user unit |

## LLM

`NEXTDRAW_PROVIDER` picks it. The app's harness is one tool call per turn (`display_diagram`, `edit_diagram`), so the
model must emit a real tool call, never the XML as text.

| Provider | Model | Verdict (2026-12-14) |
|---|---|---|
| `custom` → the slot (`llm:45100/v1`) | `demian-model` (Gemma 4 26B-A4B) | default, local; unreliable: one English prompt drew in 4 s, a Spanish one wrote the XML as text, then looped |
| `anthropic` → Alibaba Model Studio token plan | `qwen3.7-plus` | drew a floor plan from shape libraries in 14 s and edited it (+1 shape, +1 connector) in 8 s, Spanish |

Vertex is not an option without a key: the app's `vertexai` provider takes only an Express-mode API key, never ADC.
With the endpoint down the chat answers `cannot_connect` in ~20 s; it does not hang.

## Up

Updating is a rebuild: `docker compose build --pull` picks the new upstream `latest` and re-applies the brand.


```bash
cp .env.example .env
docker compose build --pull && docker compose up -d --wait   # http://127.0.0.1:45860
install -m 644 nextdraw.service ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now nextdraw
```

On a host whose shared network is not `stack` (here: `e-core`, external), the deployed copy swaps the network name.
