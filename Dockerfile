FROM python:3.12-slim

WORKDIR /app

# git needed only at build time to clone the demo corpus; not needed at runtime
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Bake the corpus + index into the image so a fresh Cloud Run instance doesn't
# need to re-clone/re-ingest on cold start. Re-run this locally after any
# change to ingestion/ or the corpus itself.
RUN if [ ! -d corpus_pyjwt ]; then git clone --depth 1 https://github.com/jpadilla/pyjwt.git corpus_pyjwt; fi \
    && python -m ingestion.ingest_corpus

# Cloud Run injects $PORT; default to 8080 for local `docker run`
ENV PORT=8080
EXPOSE 8080

CMD exec uvicorn web.main:app --host 0.0.0.0 --port ${PORT}
