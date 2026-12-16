# nextdraw — upstream Next AI Draw.io with the house name and mark: the tab says NextDraw, the icon is Demian's delta.
# Prebuilt Next.js output, so both are patched in the built files; brand/icon.svg is the source of the rasters.
FROM ghcr.io/dayuanjiang/next-ai-draw-io:latest

USER root
COPY brand/ /tmp/brand/
RUN grep -rlE 'Next AI Draw\.io|AIDraw\.io' /app/.next /app/public | while read -r f; do \
        sed -i -E -e 's/Next AI Draw\.io - AI[^"<\\]*/NextDraw/g' -e 's/Next AI Draw\.io/NextDraw/g' -e 's/AIDraw\.io/NextDraw/g' "$f"; \
    done \
 && cp /tmp/brand/favicon.ico /app/public/favicon.ico \
 && cp /tmp/brand/favicon.ico /app/.next/server/app/favicon.ico.body \
 && cp /tmp/brand/favicon-192x192.png /tmp/brand/favicon-512x512.png /app/public/ \
 && chown -R nextjs /app/.next /app/public \
 && rm -rf /tmp/brand
USER nextjs
