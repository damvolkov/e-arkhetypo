# tools/nextdraw

[Next AI Draw.io](https://github.com/DayuanJiang/next-ai-draw-io) (Apache-2.0): a chat beside a draw.io canvas. The
model draws a diagram from a prompt (or a screenshot, a PDF) and keeps editing it turn by turn — add a node, wire it,
restyle it — with versions and undo. draw.io is bundled in the image and served from `/drawio`, same origin: the page
loads nothing from outside the host (checked 2026-12-14: every request to `127.0.0.1`).

| Piece | What |
|---|---|
| `compose.yml` | the published image; provider `custom` (OpenAI-compatible) on the stack's LLM slot |
| `.env.example` | port, slot URL/key/model, output cap, optional admin password |
| `nextdraw.service` | the systemd user unit |

## LLM

The slot (`llm/vllm` or `llm/strata`, alias `llm`), model `demian-model` — Gemma 4 26B-A4B today. It needs tool
calling (`display_diagram`, `edit_diagram`): vLLM runs `--enable-auto-tool-choice --tool-call-parser gemma4`.
Measured 2026-12-14: a 6-node pipeline in 4 s (7.2k in, 0.6k out). With the slot down (another GPU mode) the chat
answers `cannot_connect` in ~20 s; it does not hang.

## Up

```bash
cp .env.example .env
docker compose up -d --wait                                   # http://127.0.0.1:45860
install -m 644 nextdraw.service ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now nextdraw
```

On a host whose shared network is not `stack` (here: `e-core`, external), the deployed copy swaps the network name.
