FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements /app/requirements
RUN pip install --upgrade pip && pip install -r /app/requirements/prod.txt

COPY . /app

RUN useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "manage.py", "healthcheck"] || exit 1

CMD ["sh", "scripts/docker-entrypoint.sh"]