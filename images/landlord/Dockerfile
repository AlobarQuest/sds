# The landlord's image, built from the repository's root:
#   docker build --build-arg COMMIT=<full commit id> -f images/landlord/Dockerfile .
# Nothing secret goes in a layer or a build argument: the landlord reads its settings from its
# environment, and the GitHub App's key and Coolify's token from the files those settings name,
# placed under /run/sds after its container is created, with Docker's socket mounted in. Its list,
# hashes, and launches' record are on a volume at /var/lib/sds-landlord: a new named volume starts
# owned by its user, as this folder is; a host folder mounted there keeps its own owner.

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
 && mkdir -p /run/sds /var/lib/sds-landlord \
 && chown sds:sds /run/sds /var/lib/sds-landlord \
 && chmod 0700 /run/sds /var/lib/sds-landlord
COPY --from=build /app/.venv /app/.venv
ARG COMMIT
RUN printf '%s' "$COMMIT" | grep -Eqx '[0-9a-f]{40}'
# The commit it was built from, which its settings read (`sds.landlord.settings`).
ENV SDS_LANDLORD_COMMIT=$COMMIT
USER sds
EXPOSE 8080
ENTRYPOINT ["/app/.venv/bin/python", "-m", "sds.landlord"]
