# syntax=docker/dockerfile:1.7
FROM python:3.12-slim-bookworm AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /build
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential pkg-config default-libmysqlclient-dev \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./requirements.txt
RUN pip wheel --wheel-dir=/wheels -r requirements.txt

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_SETTINGS_MODULE=config.settings \
    PATH="/opt/venv/bin:$PATH"
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates libmariadb3 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m venv /opt/venv
COPY --from=builder /wheels /wheels
COPY requirements.txt ./requirements.txt
RUN /opt/venv/bin/pip install --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels
COPY manage.py ./manage.py
COPY config ./config
COPY market ./market
COPY --chmod=755 ops/entrypoint.sh /app/ops/entrypoint.sh
RUN if ! getent group 1000 >/dev/null; then groupadd --gid 1000 render-secrets; fi \
    && groupadd --gid 10001 stocksite \
    && useradd --uid 10001 --gid stocksite --groups 1000 --no-create-home --shell /usr/sbin/nologin stocksite \
    && chown -R stocksite:stocksite /app /opt/venv \
    && DJANGO_DEBUG=1 /opt/venv/bin/python manage.py collectstatic --noinput
USER stocksite
EXPOSE 10000
ENTRYPOINT ["/app/ops/entrypoint.sh"]
