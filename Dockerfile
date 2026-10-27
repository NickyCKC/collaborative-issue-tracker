FROM node:22-bookworm-slim@sha256:de170b39439eb0e5a3444ad7d60b015614a381e10fecae2e30ec9e735122f38d AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
COPY frontend/package.json frontend/package.json
RUN npm ci
COPY frontend frontend
RUN npm run build

FROM python:3.13.14-slim-bookworm@sha256:67a1e1f215ccda113cfc024e8639049257e88f273898f595b61476d128d387e8
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production APP_ROLE=web APP_BIND=0.0.0.0
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home tracker
COPY backend backend
COPY migrations migrations
COPY scripts scripts
COPY alembic.ini ./
COPY --from=frontend /app/frontend/dist frontend/dist
ARG SOURCE_REVISION=unrecorded
ENV APP_REVISION=$SOURCE_REVISION
USER 10001
EXPOSE 8000
CMD ["python", "-m", "scripts.serve", "--with-worker", "--migrate", "--worker-poll-seconds", "15"]
