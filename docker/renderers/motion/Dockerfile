FROM node:20-bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        chromium \
        fonts-liberation \
        fonts-noto-core \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ENV PUPPETEER_SKIP_DOWNLOAD=true
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
ENV REMOTION_BROWSER=/usr/bin/chromium

WORKDIR /app
COPY package.json ./
RUN npm install --omit=dev
COPY src ./src

LABEL org.opencontainers.image.title="Oscilon motion renderer"
LABEL org.opencontainers.image.description="Offline Remotion wrapper compositor"

CMD ["npx", "remotion", "render", "src/index.jsx", "Wrapper", "/output/wrapped.mp4", "--props=/input/props.json", "--browser-executable=/usr/bin/chromium"]
