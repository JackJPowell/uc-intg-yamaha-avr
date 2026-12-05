FROM python:3.14-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /usr/local/bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app

# Reload source changes without placing the environment under the bind mount.
RUN apt-get update && apt-get install -y --no-install-recommends npm \
    && npm install -g nodemon@3.1.11 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-install-project
RUN /opt/venv/bin/python -c "import ucapi, ucapi_framework, aiohttp, async_timeout, pyee, pyamaha, defusedxml, ssdpy"

COPY . .
RUN mkdir -p /config

ENV UC_DISABLE_MDNS_PUBLISH="false" \
    UC_MDNS_LOCAL_HOSTNAME="" \
    UC_INTEGRATION_INTERFACE="0.0.0.0" \
    UC_INTEGRATION_HTTP_PORT="9090" \
    UC_CONFIG_HOME="/config"
LABEL org.opencontainers.image.source="https://github.com/jackjpowell/uc-intg-yamaha-avr"

CMD ["/opt/venv/bin/python", "-u", "intg-yamaha-avr/driver.py"]
