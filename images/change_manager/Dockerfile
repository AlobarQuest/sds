# Change Manager's image, built from the repository's root as the `Images` workflow's
# Build step does, which gives it the images it's built from and the full commit id.
# Nothing secret goes in a layer or a build argument (D-168): the landlord places the settings file
# at /etc/sds/settings.toml, and each secret file under /run/sds, when it creates the container.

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
