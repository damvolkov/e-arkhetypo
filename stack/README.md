# stack — servicios self-hosted

Biblioteca de stacks de terceros (y propios) para prototipar o montar el stack
propio. Un servicio por carpeta, autocontenido y levatable solo.

## Formato

`stack/<categoria>/<servicio>/` — como mínimo un `compose.yml` (un contenedor) o un
`setup.sh` (una instalación en el host: lo que necesita el escritorio o la terminal
del usuario y no tiene sentido en Docker). Las configs, entrypoints y assets del
servicio viven **en su misma carpeta** y se montan (o instalan) desde `./`.
Un `setup.sh` es idempotente: re-ejecutarlo deja el host igual.

Convenciones:

- **Red compartida `stack`.** Cada compose la declara `name: stack`, así que un
  servicio arranca solo pero, si están a la vez, se ven por `hostname`
  (`redis`, `qdrant`, `vllm`…). Crearla una vez: `docker network create stack`
  (o arrancar cualquier compose: se autocrea).
- **Puertos = default upstream**, expuestos igual en el host y `explicitados`.
  Override con `${X_PORT:-default}` cuando dos choquen (p. ej. `8080`, `80`).
- **Datos** en volúmenes nombrados (no en el repo). Configs montadas `:ro`.
- `container_name = hostname = short_name` (minúsculas, sin guiones bajos).
  Un servicio de la serie `e-` va en una palabra, sin guion: `egnosis`, `emetaxy`, `evoice`.
- Labels `stack.category` y `stack.port`.
- **Versiones = `:latest`** por defecto, para asegurar siempre la final. Se
  tolera un pin sólo cuando el tag `latest` no existe o el número fija formato
  (p. ej. `pgvector:pg18`, major de Postgres; `llama.cpp:server-cuda` y
  TEI `cpu-latest` son ya tags flotantes).
- **Ledger de versiones**: `stack/stack.versions.yml` — escrito sólo por el bot
  (`tools/stack_resolve.py`, workflow `sync-stack` semanal): por imagen, el
  digest al que apunta su tag hoy, `floating`, `vanished` (imagen muerta =
  candidato a deprecado) y `build` para las locales. Los compose no se pinean;
  el ledger es el registro de qué era `latest` cuándo. `make stack-versions`
  lo refresca a mano.
- **`stack.parked: "true"`**: un servicio aparcado (desactivado en el host, compose aún no
  retirado) se excluye del sondeo de versiones y del reporte de salud hasta que se borre.
  Tal es hoy `storage/minio` (las imágenes de quay.io murieron con el OSS de MinIO).
- **Pares indivisibles.** Un servicio que solo existe para otro vive en su propia carpeta
  pero no se levanta solo: el principal lo `include`a y lo exige con `depends_on`
  (`required: true`, `service_healthy`). Un `compose up` levanta ambos; un `down`, ambos.
  Hoy: `rag/searxng` ⊃ `rag/yacy`.
- **Un supervisor: Docker.** Un servicio que arranca con la sesión lleva una unidad `systemd --user`
  `Type=oneshot` + `RemainAfterExit=yes`, `ExecStart=docker compose up -d --wait`, `ExecStop=docker compose stop`;
  el contenedor declara `restart: unless-stopped` y Docker lo mantiene vivo. Nunca `Type=simple` sobre un
  `compose up` en primer plano (dos supervisores; un cliente colgado por servicio si el daemon se atasca) ni
  `docker compose pull` en `ExecStartPre` (un reinicio de Docker lanza todos los pulls a la vez y tumba containerd,
  medido 2026-11-03). Las imágenes se actualizan a mano, servicio a servicio: `pull` y `systemctl --user reload`.
- `stack/_template/compose.yml` es la **plantilla absoluta** con todos los campos
  de Compose y valores fake: cópiala y poda para dar de alta un servicio.

## Categorías

Databases, por modelo de datos:

| Cat | Modelo | Servicios aquí |
|---|---|---|
| `rdb` | relacional | postgres (pgvector), paradedb (pg_search BM25 + pgvector), pgtextsearch (pgvector + pg_textsearch BM25) |
| `cdb` | cache / KV | redis |
| `vdb` | vector | qdrant |
| `gdb` | grafo | spanner (emulador de Spanner Graph), falkordb |
| `ddb` | documento | — vacío |
| `tdb` | serie temporal | — vacío |

Infra y aplicaciones:

| Cat | Alcance | Servicios aquí |
|---|---|---|
| `queue` | brokers, event bus | — vacío |
| `proxy` | reverse proxy, gateway, túneles | — vacío |
| `auth` | identidad, secretos | — vacío |
| `watch` | métricas, logs, trazas, monitor de contenedores y de agentes | otel-collector, jaeger, phoenix, prometheus, loki, grafana, lazydocker, ccam |
| `storage` | objetos/archivos, datalakes | gcs, minio |
| `llm` | serving de modelos y embeddings | vllm, strata, clef, jev, llamacpp, llama, ikllama, ellm, embed, reranker, gliner |
| `speech` | STT / TTS | evoice, speaches, fwhisper, wlive, kokoro |
| `rag` | retrieval: búsqueda, loaders, extracción, pipelines | searxng (+ yacy), docling, docling-graph, playwright, pipelines |
| `mem` | memoria de agentes | egnosis, agentmemory, mem0 |
| `agent` | harnesses de agentes como servicio | hermes |
| `front` | UIs y dashboards | openwebui |
| `media` | WebRTC / tiempo real | livekit, sip |
| `tools` | cajas de documentos/imagen/diagramas con UI+API+MCP; vault-ingest (script y units, sin compose) | stirling, jsoncrack, nextdraw, organon, vault-ingest |

Capacidades de los providers ↔ categoría del stack:

| Capacidad (módulo del port) | Categoría del stack |
|---|---|
| `database` | `rdb` |
| `store`, `cache` | `cdb` |
| `http` | — (transporte que componen otros drivers) |
| `queue` | `queue` |
| `telemetry` | `watch` |
| `documents`, `markdown`, `pages`, `extract` | `rag` |
| `embed`, `rerank`, `llm`, `ner` | `llm` |

El stack agrupa lo que se despliega, los providers agrupan contratos; los dos vocabularios se mantienen alineados y una capacidad nueva entra en ambos a la vez.

## Inventario

Puerto = default en host (`:container`). GPU = necesita `nvidia` runtime.

| Cat/Servicio | Imagen | Puerto(s) | GPU | Adjuntos |
|---|---|---|---|---|
| rdb/postgres | pgvector/pgvector:pg18 | 5432 | | PostgreSQL 18, el major de Cloud SQL; la tag flota sobre la última pgvector. Desde 18 el volumen monta `/var/lib/postgresql` (datos en `18/docker`); un volumen de otro major no arranca |
| rdb/paradedb | paradedb/paradedb:0.26.2-pg17 | 5433 | | Postgres + pg_search (BM25 sobre Tantivy, stemmers es/en) + pgvector; motor por defecto de e-gnosis (medido: scripts/bench.py) |
| rdb/pgtextsearch | build `pgtextsearch:house` (base `pgvector/pgvector` por digest) | 5434 | | PostgreSQL 18.7 + pgvector 0.8.7 + pg_textsearch 1.6.1 (BM25), `shared_preload_libraries=pg_textsearch`, como corre Cloud SQL; release zips fijados por sha256 (amd64 y arm64); findr-ground construye la misma imagen en CI. Nadie la publica aún |
| gdb/spanner | gcr.io/cloud-spanner-emulator/emulator:latest | 9010 / 9020 | | emulador oficial de Cloud Spanner: SQL + Spanner Graph (property graphs, GQL); los SDK oficiales lo usan con `SPANNER_EMULATOR_HOST=spanner:9010`. **En memoria**: instancias, schema y datos mueren con el contenedor; algoritmos de grafo validan pero devuelven vacío. Distroless, sin healthcheck |
| gdb/falkordb | falkordb/falkordb:latest | 6379 / 3000 | | grafo de propiedades (openCypher) como módulo de Redis, el de FalkorDB Cloud (6.0.4 a 2026-11-10); backend de Graphiti; browser en `:3000`. Auth `FALKORDB_PASSWORD`, AOF, datos en `falkordb-data`. Choca en el host con `cdb/redis` y `watch/grafana`: `FALKORDB_PORT`, `FALKORDB_BROWSER_PORT` |
| cdb/redis | redis:latest | 6379 | | `redis.conf` |
| vdb/qdrant | qdrant/qdrant:latest | 6333 / 6334 | | `config.yaml` |
| storage/gcs | fsouza/fake-gcs-server:latest | 4443 | | emulador de Google Cloud Storage (API JSON + XML, http); objetos en el volumen `gcs-data`; los SDK oficiales lo usan con `STORAGE_EMULATOR_HOST=http://gcs:4443`. `GCS_PUBLIC_HOST` = la dirección con que llegan los clientes |
| storage/minio | minio/minio:latest | 9000 / 9001 | | **aparcado** — imagen muerta aguas arriba, fuera de uso |
| llm/vllm | vllm/vllm-openai:latest | 8000 | ✓ | el slot por defecto (medido 2026-10-28): Gemma 4, alias `demian-model`; profesor de jev (logprobs) |
| llm/strata | build `strata:<tag>` (engine en local) | 8000 | ✓ | `setup.sh`; alternativa del slot: uno de {vllm, strata} en la tarjeta, nunca los dos |
| llm/clef | ghcr.io/ggml-org/llama.cpp:server-cuda | 8081 | ✓ | Clef-Flash, el modelo de decisión de jev (una pasada) |
| llm/jev | damvolkov/e-jev:latest | 45160 | | flota clef + lectura; necesita `llm/vllm` |
| llm/llamacpp | ggml-org/llama.cpp:server-cuda | 8080 | ✓ | `setup.sh` |
| llm/llama | ggml-org/llama.cpp:server-cuda | 8082 | ✓ | expertos MoE en RAM (`--n-cpu-moe`); candidato aparcado: la CPU no se acerca a vLLM (medido 2026-10-28); modelos en el volumen `llama-models` |
| llm/ikllama | ikawrakow/ik-llama-cpp:cu13-server | 8083 | ✓ | fork de llama.cpp afinado para CPU, mismos modelos (`llama-models`); `--parallel 1` hasta que la imagen traiga `-no-fidx` |
| llm/ellm | damvolkov/e-llm:latest | 80 | ✓ | `config.yaml` |
| llm/embed | hf/text-embeddings-inference:cpu-latest | 45110 | | tras `llm/gate` (`embed-tei`: sin puerto en el host, Sablier lo arranca y lo para) |
| llm/reranker | hf/text-embeddings-inference:89-1.9 | 80 | ✓ | cross-encoder (`POST /rerank`), gte-multilingual-reranker-base; ~1 GiB de GPU, en CPU demasiado lento para una consulta; tras `llm/gate` (`reranker-tei`, :45120) |
| llm/gate | build `caddy-sablier` (Caddy + sablier-caddy-plugin) + sablierapp/sablier:1.22.1 | 45110 · 45120 | | scale-to-zero de embed y reranker: la primera petición los despierta (bloquea hasta healthy), `GATE_SESSION` (15m) sin tráfico los para; alias `embed`/`reranker` en la red `stack`; Sablier arranca por el socket Docker de `llm/arbiter` (`GATE_DOCKER_HOST`) y publica `/metrics` en `sablier:10000` |
| llm/gliner | edamlabs/gliner:0.1.3 | 5800 | | NER zero-shot (GLiNER bi-encoder, ONNX, CPU); registro de modelos en el volumen `gliner-models` (`:ro`), relleno a mano: ver su README |
| speech/evoice | damvolkov/e-voice:latest | 80 | ✓ | `config.yaml` |
| speech/speaches | speaches-ai/speaches:latest-cuda | 8000 | ✓ | `entrypoint.sh` |
| speech/fwhisper | fedirz/faster-whisper-server:latest-cuda | 8000 | ✓ | |
| speech/wlive | collabora/whisperlive-gpu:latest | 9090 | ✓ | |
| speech/kokoro | remsky/kokoro-fastapi-gpu:latest | 8880 | ✓ | |
| rag/searxng | searxng/searxng:latest | 8080 | | `settings.yml`, `limiter.toml`; incluye `rag/yacy` |
| rag/yacy | yacy/yacy_search_server:latest | 8090 (loopback) | | índice propio P2P de searxng; no se levanta solo |
| rag/docling | docling-project/docling-serve:latest | 5001 | | |
| rag/docling-graph | build `docling-graph:local` (python:3.12-slim + docling-graph) | 45850 (loopback) | | red `host`; `docling-graph.service`; documento → grafo de conocimiento en FalkorDB (`POST /graph/file\|url`); usa `rag/docling`, el slot LLM (`llm/vllm`) y `gdb/falkordb`; plantillas Pydantic montadas desde `./templates` |
| rag/playwright | playwright:latest | 3000 | | |
| rag/pipelines | open-webui/pipelines:latest | 9099 | | |
| mem/egnosis | ghcr.io/damvolkov/e-gnosis:latest | 45200 (loopback) | | red `host`; `egnosis.service`; la memoria larga de la casa (REST + MCP); usa `rdb/paradedb`, `llm/embed`, `llm/reranker`, `llm/gliner`, `rag/docling` y el slot LLM |
| front/openwebui | open-webui/open-webui:latest | 8080 | | `static/` |
| media/livekit | livekit/livekit-server:latest | 7880 | | `livekit.yaml` |
| tools/stirling | docker.stirlingpdf.com/stirlingtools/stirling-pdf:latest-fat | 8080 | | motor de IA embebido (arranca sólo con `AIENGINE_ENABLED`); MCP en `/mcp`; con pgvector usa `rdb/postgres` + `llm/embed` + slot LLM |
| tools/nextdraw | build `nextdraw:local` (ghcr.io/dayuanjiang/next-ai-draw-io + brand) | 45860 (loopback) | | diagramas draw.io por prompt (chat + lienzo, versiones, deshacer); draw.io embebido, nada sale del host; usa el slot LLM (`demian-model`, tool calling); `nextdraw.service` |
| media/sip | livekit/sip:latest | 5060 | | red `host` |
| watch/otel-collector | otel/opentelemetry-collector-contrib:latest | 4317 / 4318 / 8889 | | `otel-collector-config.yaml` |
| watch/jaeger | jaegertracing/all-in-one:latest | 16686 | | |
| watch/phoenix | arizephoenix/phoenix:latest | 6006 | | trazas LLM (OpenInference) |
| watch/prometheus | prom/prometheus:latest | 9090 | | `prometheus.yml` |
| watch/loki | grafana/loki:latest | 3100 | | |
| watch/grafana | grafana/grafana:latest | 3000 | | `provisioning/` |
| watch/lazydocker | host: binario de jesseduffield/lazydocker (sha256) | — | | `setup.sh`, `config.yml`; mínimo del sistema: monitor fijado en el escritorio (autostart + Smart Auto Move en GNOME) |
| watch/ccam | ghcr.io/hoangsonww/claude-code-agent-monitor:latest | 4820 (loopback) | | Claude Code Agent Monitor: sesiones, árbol de subagentes, workflows y coste, leídos de `~/.claude` y `~/.claude.json` montados `:ro` — sin hooks, con retraso; `ccam.service`. Sus hooks de tiempo real entran sólo por e-nous (`taxis transpile`), nunca por su botón «Install hooks» |

## URLs entre servicios (red `stack`)

```
redis:6379        postgres:5432     qdrant:6333      minio:9000      gcs:4443      spanner:9010      falkordb:6379
llm:8000/v1          clef:8081  jev:45160  llamacpp:8080  llama:8082  ikllama:8083  ellm:80      embed:45110/v1  reranker:45120  gliner:5800
kokoro:8880/v1    fwhisper:8000     evoice:80        speaches:8000
searxng:8080      yacy:8090         docling:5001      playwright:3000  pipelines:9099
stirling:8080     nextdraw:3000
otel-collector:4317   jaeger:16686   phoenix:6006/v1/traces   prometheus:9090   loki:3100   grafana:3000
mem0:8000         agentmemory:3111
livekit:7880
```

## Uso

```bash
docker network create stack                 # una vez
cd stack/cdb/redis && docker compose up -d   # un servicio
cd stack/watch/lazydocker && ./setup.sh      # un servicio de host
cd stack/front/openwebui && docker compose up -d  # necesita llm+vdb+rag ya arriba
```

`openwebui` referencia por hostname a `vllm` (el slot: alias de `strata` o de `vllm`), `embed`, `qdrant`, `searxng`,
`playwright`, `docling`, `redis` y `kokoro`: levántalos antes o ajustá los env.
