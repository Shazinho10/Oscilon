# Dev-mode container: runs the Vite dev server with hot reload against a
# bind-mounted source tree (see docker-compose.app.yml at the repo root).
FROM node:20-slim

WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install
COPY . .

EXPOSE 5173
CMD ["npm", "run", "dev"]
