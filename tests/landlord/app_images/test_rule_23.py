"""Rule 23, for an app the landlord builds: no secret is in its build, its image's labels, or a log
line."""

from tests.landlord.migrate.conftest import DOCKERFILE


def test_rule_23_a_build_is_given_no_setting_and_logs_none_of_the_members_files(built, capfd):
    built.code.files["Dockerfile"] = (
        "100644",
        DOCKERFILE + b"RUN --mount=type=secret,id=made-up-secret true\n",
    )
    assert built.deploy() == 403
    built.code.files["Dockerfile"] = ("100644", DOCKERFILE + b"RUN made-up-command\n")
    assert built.deploy() == 202
    said = capfd.readouterr()
    for text in (said.out, said.err):
        assert "made-up-secret" not in text and "made-up-command" not in text
    [build] = built.docker.builds
    assert set(build) == {
        "image",
        "context",
        "dockerfile",
        "cpu_millicores",
        "memory_mib",
        "timeout",
        "labels",
        "network",
    }
