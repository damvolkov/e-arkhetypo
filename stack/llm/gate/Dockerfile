# Caddy carrying the Sablier module (the plugin ships no prebuilt Caddy: github.com/sablierapp/sablier-caddy-plugin README).
# Caddy 2.11.2, not the README's 2.10.2: plugin v1.0.2 requires caddy/v2 v2.11.2 (xcaddy refuses 2.10.2, 2026-12-02).
# Tag-pinned like ../vllm: plugin and Caddy move together.
ARG CADDY_TAG=2.11.2
FROM caddy:${CADDY_TAG}-builder AS builder
ARG SABLIER_PLUGIN=v1.0.2
RUN xcaddy build --with github.com/sablierapp/sablier-caddy-plugin@${SABLIER_PLUGIN}

FROM caddy:${CADDY_TAG}
COPY --from=builder /usr/bin/caddy /usr/bin/caddy
