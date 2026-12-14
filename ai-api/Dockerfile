FROM python:3.12-slim

ARG PIPER_VOICE=en_US-lessac-medium
ARG WHISPER_MODEL=small

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIPER_VOICE=${PIPER_VOICE} \
    PIPER_VOICES_DIR=/app/voices \
    WHISPER_MODEL=${WHISPER_MODEL} \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

# Build-time dependencies (webrtcvad)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download Piper voice and Whisper model to avoid startup timeouts
RUN mkdir -p /app/voices /app/.cache/huggingface \
    && python -m piper.download_voices "${PIPER_VOICE}" --data-dir /app/voices \
    && python -c "import os; from faster_whisper import WhisperModel; WhisperModel(os.environ['WHISPER_MODEL'], device='cpu', compute_type='int8')"

COPY app.py orchestrator.py tools.py core_api_client.py security.py ./
COPY pipeline ./pipeline
COPY static ./static

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
