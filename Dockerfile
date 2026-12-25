FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POLYGLOT_ENV=production \
    POLYGLOT_QA_THRESHOLD=0.80

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

COPY sql/ ./sql/
COPY i18n_sdk/ ./i18n_sdk/
COPY pipeline/ ./pipeline/
COPY cli/ ./cli/
COPY web/ ./web/
COPY tests/ ./tests/
COPY run_pipeline.py ./

RUN mkdir -p data/raw outputs/object_storage_bundles

EXPOSE 8080

CMD ["python3", "run_pipeline.py"]
