# pgtextsearch: Postgres 18 with pgvector and pg_textsearch (BM25), as Cloud SQL runs it (PG 18.7, pgvector 0.8.7, pg_textsearch 1.6.1).
# findr-ground builds this same image in CI (integration, migrations) and its sandbox; this is the house source of truth.
# pgvector/pgvector:0.8.7-pg18 (index digest, amd64 and arm64)
ARG TARGETARCH
ARG BASE=pgvector/pgvector@sha256:38681dc6eaf55308e2a4c6de392d131652dcfac70e1263e35cd9b5ea3fe39782

### the official release assets, each checked by sha256 (pg-textsearch-v1.6.1-pg18-<arch>.zip holds one .deb).
FROM scratch AS asset-amd64
ADD --checksum=sha256:752454dbdd822042320ed8476d40b1607ef5ec8b3c38dcb869828eee603a4994 \
    https://github.com/timescale/pg_textsearch/releases/download/v1.6.1/pg-textsearch-v1.6.1-pg18-amd64.zip /textsearch.zip

FROM scratch AS asset-arm64
ADD --checksum=sha256:23748b2e143ae73d209ee8a6d199e333d73173efd56b4cbd90b3ccba514c5b58 \
    https://github.com/timescale/pg_textsearch/releases/download/v1.6.1/pg-textsearch-v1.6.1-pg18-arm64.zip /textsearch.zip

FROM asset-${TARGETARCH} AS asset

FROM ${BASE} AS unpack
RUN apt-get update && apt-get install -y --no-install-recommends unzip
COPY --from=asset /textsearch.zip /tmp/textsearch.zip
RUN unzip -j /tmp/textsearch.zip '*.deb' -d /tmp/deb

FROM ${BASE}
COPY --from=unpack /tmp/deb/ /tmp/deb/
RUN apt-get update && apt-get install -y --no-install-recommends /tmp/deb/*.deb \
    && rm -rf /tmp/deb /var/lib/apt/lists/*
CMD ["postgres", "-c", "shared_preload_libraries=pg_textsearch"]
