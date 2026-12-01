# PRGuard AI backend for a Hugging Face Docker Space.
# Single container: FastAPI + in-process agents, SQLite, in-memory Redis (fakeredis),
# eager Celery. Build context is the staged directory produced by scripts/deploy_hf.sh.
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends git build-essential \
    && rm -rf /var/lib/apt/lists/*

# Spaces run containers as uid 1000.
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/home/user/app/src \
    PORT=7860 \
    APP_ENV=production \
    LLM_PROVIDER=openai \
    LLM_MODEL=gpt-5.4-mini \
    LLM_REASONING_EFFORT=low \
    REDIS_MODE=memory \
    REDIS_FALLBACK_TO_MEMORY=true \
    CELERY_EAGER=true \
    DATABASE_URL=sqlite+aiosqlite:////tmp/prguard.db \
    CHROMA_PERSIST_DIR=/tmp/chroma \
    REPO_CACHE_DIR=/tmp/repo_cache \
    PRGUARD_FLAG_SEMGREP_INTEGRATION=false \
    MAX_TOKENS_PER_PR=400000 \
    TRUST_PROXY_HEADERS=true \
    TRUSTED_PROXIES=10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.1/32 \
    GLOBAL_DAILY_TOKEN_LIMIT=2000000 \
    LLM_INPUT_PRICE_PER_M=0 \
    LLM_OUTPUT_PRICE_PER_M=0

WORKDIR $HOME/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=user src/ src/
COPY --chown=user prompts/ prompts/
COPY --chown=user rules/ rules/
COPY --chown=user model_router.yaml .

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:7860/health/live', timeout=4)" || exit 1

# No --proxy-headers: the app itself decides which peer may set X-Forwarded-For
# (TRUSTED_PROXIES), instead of uvicorn trusting the client-supplied leftmost entry.
CMD ["sh", "-c", "uvicorn prguard_ai.main:app --host 0.0.0.0 --port ${PORT}"]
