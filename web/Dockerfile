FROM node:24-bookworm-slim
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
ENV API_URL=http://api:8000
COPY package*.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npx next build --webpack
CMD ["node","node_modules/next/dist/bin/next","start","-H","0.0.0.0"]

