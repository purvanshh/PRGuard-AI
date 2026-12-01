FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PORT=8000

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir semgrep

COPY src/ src/
# Runtime assets loaded relative to the package (agent prompts, Semgrep rules, router config).
COPY prompts/ prompts/
COPY rules/ rules/
COPY model_router.yaml .

EXPOSE 8000

CMD ["sh", "-c", "uvicorn prguard_ai.main:app --host 0.0.0.0 --port ${PORT}"]
