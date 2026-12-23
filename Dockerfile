FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY config ./config
COPY src ./src

# The Qdrant index and chat history live outside the image and are mounted at runtime
# (the default relative paths resolve to /app/qdrant_data and /app/data).
RUN mkdir -p /app/data /app/qdrant_data

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
