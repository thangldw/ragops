FROM python:3.15-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml README.md LICENSE ./
COPY schemas ./schemas
COPY src ./src
COPY apps ./apps
RUN pip install --no-cache-dir '.[api,mcp]' && useradd --create-home --uid 10001 ragops
USER ragops
EXPOSE 8000
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
