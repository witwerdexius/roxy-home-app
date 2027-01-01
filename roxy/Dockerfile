FROM python:3.13-alpine

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ROXY_DATA=/data
WORKDIR /app

# Nur fertige Pakete: Auf dem Raspberry Pi soll nichts übersetzt werden.
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt

COPY app/ .

ARG BUILD_VERSION=dev
ARG BUILD_ARCH
LABEL io.hass.type="app" io.hass.version="${BUILD_VERSION}" io.hass.arch="${BUILD_ARCH}"

EXPOSE 8099
CMD ["python", "-m", "roxy_app"]
