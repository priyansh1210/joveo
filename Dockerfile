# One container: Node builds the web UI, then a slim Python image serves the API and the built UI.

FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PORT=7860
COPY pyproject.toml constraints.txt ./
COPY src/ src/
# Editable install keeps the package under /app/src, so PROJECT_ROOT (and web/dist, .data) resolve to /app.
# -c constraints.txt: the exact versions CI tested, not whatever is newest on the day of a deploy.
RUN pip install -c constraints.txt -e .
COPY --from=web /web/dist web/dist
# The saved sample runs, served as example briefs that need no model or jobs-API call.
COPY samples/ samples/
# Hugging Face Spaces runs as uid 1000. It must be able to write .data (checkpoints, preferences) and .cache (LLM cache).
RUN useradd -m -u 1000 scout && mkdir -p .data .cache && chown scout .data .cache
USER scout
EXPOSE 7860
# Keys come from the platform's secret settings as environment variables, never from a file in the image.
CMD ["sh", "-c", "uvicorn scout.server:app --host 0.0.0.0 --port ${PORT}"]
