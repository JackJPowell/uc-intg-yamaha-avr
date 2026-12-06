FROM python:3.15-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /usr/local/bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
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
