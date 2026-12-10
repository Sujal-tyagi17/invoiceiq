# Build from the repository root:  docker build -f backend/Dockerfile -t invoiceiq-api .
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY sample_data sample_data
WORKDIR /srv/backend
ENV PORT=8000
CMD python seed.py && uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
