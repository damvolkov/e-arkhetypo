# vLLM with kvcached: elastic KV — idle vLLM holds only its weights, and the KV never grows into the last
# (1 - KVCACHED_GPU_UTILIZATION) of the card. kvcached supports vLLM <= 0.30 (2026-12-02: 0.31 is refused).
ARG VLLM_TAG=v0.30.0
FROM vllm/vllm-openai:${VLLM_TAG}
ARG KVCACHED_REF=67096baa2cb043d1b02350bc2af96b41b6c5dab3
ADD https://github.com/ovg-project/kvcached.git#${KVCACHED_REF} /opt/kvcached
RUN cd /opt/kvcached \
 && LIBRARY_PATH=/usr/local/cuda/lib64/stubs:${LIBRARY_PATH} pip install --no-build-isolation --no-deps . \
 && pip install "posix_ipc>=1.0" "wrapt>=1.15"
ENV ENABLE_KVCACHED=true KVCACHED_AUTOPATCH=1
ENTRYPOINT ["vllm", "serve"]
