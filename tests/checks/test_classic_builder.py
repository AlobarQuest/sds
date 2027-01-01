"""What needs BuildKit in a Dockerfile, which Docker's classic builder can't build as written."""

import pytest

from sds.checks.classic_builder import classic_build
from sds.checks.result import Answer

FROM = "FROM registry.example.test/made-up/node@sha256:" + "ab" * 32 + "\n"
PLAIN = f"""\
# syntax=docker/dockerfile:1
# A made-up app.
ARG TARGETARCH=amd64
{FROM.strip()} AS build
WORKDIR /app
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci \\
    # a comment between
    --omit=dev \\

    && echo "$((1 << 2)) <<EOF" '<<EOF' && cat <<<here
ADD ["<<made-up", "./"]
HEALTHCHECK --interval=5s CMD ["node", "health.js"]
FROM --platform=linux/$TARGETARCH scratch
COPY --from=build /app /app
CMD ["node", "server.js"]
"""


def test_a_plain_dockerfile_passes():
    assert classic_build(PLAIN).answer is Answer.PASSED
    assert classic_build("\ufeff" + PLAIN.replace("\n", "\r\n")).answer is Answer.PASSED


@pytest.mark.parametrize(
    ("lines", "why"),
    [
        ("RUN --mount=type=cache,target=/made-up npm ci", "line 2 uses --mount on RUN"),
        ("run --network=none true", "line 2 uses --network on RUN"),
        ("RUN \\\n  --mount=type=secret,id=a true", "line 2 uses --mount on RUN"),
        ("COPY --link a b", "line 2 uses --link on COPY"),
        ("COPY --from=x --chmod=755 a b", "line 2 uses --chmod on COPY"),
        ("ADD --checksum=sha256:00 https://example.test/a /a", "line 2 uses --checksum on ADD"),
        ("ADD https://example.test/a.git#v1 /a", "line 2 adds a Git repository"),
        ("ADD git@example.test:a/b /a", "line 2 adds a Git repository"),
        ("RUN <<EOF\necho made-up\nEOF", "line 2 uses a heredoc on RUN"),
        ('RUN cat 3<<-"EOF" > /a\nmade-up\nEOF', "line 2 uses a heredoc on RUN"),
        ("COPY <<EOF /a\nmade-up\nEOF", "line 2 uses a heredoc on COPY"),
        ("ONBUILD RUN --mount=type=ssh true", "line 2 uses --mount on RUN"),
        ("ARG TARGETARCH", "line 2 takes TARGETARCH, which only BuildKit gives"),
        ("RUN --MADEUP=zz-secret true", "line 2 uses an option on RUN"),
    ],
)
def test_what_needs_buildkit_fails_by_its_line(lines, why):
    found = classic_build(f"{FROM}{lines}\n")
    assert (found.answer, found.reason) == (Answer.FAILED, f"it needs BuildKit: {why}")


def test_a_from_on_an_argument_only_buildkit_gives_fails():
    found = classic_build("FROM --platform=$BUILDPLATFORM scratch\n")
    assert found.reason == "it needs BuildKit: line 1 uses BUILDPLATFORM, which only BuildKit gives"


def test_another_frontend_fails_and_isnt_named():
    found = classic_build(f"# syntax=registry.example.test/made-up:1\n{FROM}")
    assert found.answer is Answer.FAILED
    assert "registry" not in found.reason


def test_the_escape_a_directive_names_is_the_one_that_goes_on():
    text = f"# escape=`\n{FROM}RUN `\n --mount=type=cache true\nRUN dir c:\\\nCOPY --link a b\n"
    reason = classic_build(text).reason
    assert reason == "it needs BuildKit: line 3 uses --mount on RUN; line 6 uses --link on COPY"


@pytest.mark.parametrize("text", ["", "# made up\n", "RUN true\n", f"# escape=x\n{FROM}", "\x00"])
def test_what_isnt_a_dockerfile_couldnt_be_checked(text):
    assert classic_build(text).answer is Answer.COULDNT_CHECK
