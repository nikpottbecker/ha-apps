FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils antiword tesseract-ocr tesseract-ocr-deu tesseract-ocr-spa && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY client.py reader.py server.py /app/
CMD ["python3", "-u", "/app/server.py"]
