FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY DownFromEmail.py merge_pdfs.py validate_invoices.py http_server.py ./

RUN mkdir -p /app/.http_jobs

EXPOSE 8000

CMD ["python", "http_server.py"]