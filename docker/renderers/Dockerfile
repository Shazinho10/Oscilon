ARG BASE_IMAGE=manimcommunity/manim:stable
FROM ${BASE_IMAGE}

ARG PROFILE

USER root

COPY requirements /opt/oscilon/requirements
RUN test -n "${PROFILE}" \
    && python -m pip install --no-cache-dir \
        -r "/opt/oscilon/requirements/${PROFILE}.txt" \
    && rm -rf /root/.cache /opt/oscilon/requirements

USER manimuser

LABEL org.opencontainers.image.title="Oscilon STEM renderer"
LABEL org.opencontainers.image.description="Curated offline Manim renderer profile"
