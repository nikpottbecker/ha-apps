FROM python:3.13-slim-bookworm
ARG BUILD_VERSION=dev
# Texterkennung (Tesseract mit Lageerkennung), PDF-Werkzeuge, altes Word
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils antiword tesseract-ocr tesseract-ocr-deu tesseract-ocr-spa \
    && rm -rf /var/lib/apt/lists/* /usr/share/doc/* /usr/share/man/*
COPY requirements.txt /app/
RUN pip install --no-cache-dir --no-compile -r /app/requirements.txt \
    && find /usr/local/lib/python3.13 -name tests -type d -prune -exec rm -rf {} +
COPY client.py reader.py server.py /app/
ENV APP_VERSION=$BUILD_VERSION PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --start-interval=3s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8098/health', timeout=4)"
CMD ["python3", "-u", "/app/server.py"]
