# Change Manager's image, built from the repository's root:
#   docker build --build-arg COMMIT=<full commit id> -f images/change_manager/Dockerfile .
# Nothing secret goes in a layer or a build argument (D-168): the landlord places the settings file
# at /etc/sds/settings.toml, and each secret file under /run/sds, when it creates the container.

# python 3.12.16-slim-trixie
FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
# uv 0.10.9
COPY --from=ghcr.io/astral-sh/uv@sha256:10902f58a1606787602f303954cea099626a4adb02acbac4c69920fe9d278f82 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

# python 3.12.16-slim-trixie
FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin sds \
 && mkdir -p /run/sds /etc/sds /opt/sds \
 && chown sds:sds /run/sds \
 && chmod 0700 /run/sds
COPY --from=build /app/.venv /app/.venv
ARG COMMIT
RUN printf '%s' "$COMMIT" | grep -Eqx '[0-9a-f]{40}' \
 && printf '%s\n' "$COMMIT" > /opt/sds/commit
USER sds
EXPOSE 8000
ENTRYPOINT ["/app/.venv/bin/sds-change-manager", "--settings", "/etc/sds/settings.toml"]
