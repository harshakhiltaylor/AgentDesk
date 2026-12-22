# AgentDesk API
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Packages first, so code changes do not reinstall them
COPY requirements.txt .
RUN pip install --root-user-action=ignore -r requirements.txt

COPY . .
RUN useradd --system --no-create-home agentdesk
USER agentdesk

ENV PORT=5001
EXPOSE 5001
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import os, urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health', timeout=4)"]

# One process: the rate limiter counts inside the process. Render sets PORT.
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port $PORT"]
