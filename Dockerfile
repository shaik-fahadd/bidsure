FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY static static
COPY samples samples
COPY scripts scripts
ENV BIDSURE_DATA=/app/data PORT=10000 OMP_THREAD_LIMIT=1
# Build the demo database and page images into the image: restarts come back instantly.
RUN python scripts/build_seed.py
EXPOSE 10000
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --timeout-keep-alive 30
