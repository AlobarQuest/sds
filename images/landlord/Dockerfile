# The landlord's image, built from the repository's root as the `Images` workflow's
# Build step does, which gives it the images it's built from and the full commit id.
# Nothing secret goes in a layer or a build argument: the landlord reads its settings from its
# environment, and the GitHub App's key and Coolify's token from the files those settings name,
# placed under /run/sds after its container is created, with Docker's socket mounted in. Its list,
# hashes, and launches' record are on a volume at /var/lib/sds-landlord. Its root file system is
# read-only where it runs, so /run/sds is on a volume too. A new named volume starts owned by its
# user, as each folder is; a host folder mounted there keeps its own owner.

# Their one home is images/base/Dockerfile.
ARG PYTHON_IMAGE
ARG UV_IMAGE

FROM ${UV_IMAGE} AS uv

FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
# uv leaves its lock where any user can write it, and nothing in `/app` is the image's user's to write
# (rule 3).
RUN uv sync --frozen --no-dev --no-editable && rm /app/.venv/.lock

FROM ${PYTHON_IMAGE}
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
