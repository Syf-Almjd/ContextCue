# syntax=docker/dockerfile:1
# ContextCue HTTP server. Build from packages/contextcue:
#   docker build -t contextcue-server packages/contextcue

FROM python:3.15-slim AS build
WORKDIR /src
RUN pip install --no-cache-dir "build>=1.2"
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m build --wheel --outdir /dist

FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CONTEXTCUE_STORE=neo4j \
    CONTEXTCUE_NEO4J_URI=bolt://neo4j:7687
RUN useradd --create-home --uid 10001 contextcue
COPY --from=build /dist/*.whl /tmp/
RUN pip install --no-cache-dir "$(ls /tmp/contextcue-*.whl)[server]" && rm /tmp/*.whl
USER contextcue
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1
CMD ["contextcue", "serve", "--host", "0.0.0.0", "--port", "8000"]
