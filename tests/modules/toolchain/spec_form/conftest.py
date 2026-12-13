"""A stand-in GitHub reader for the spec form read, and a made-up commit. Nothing here is real.

The stand-in stands where `GitHubReader.manifest_text` stands, giving one read's answer and keeping
each commit it was asked for.
"""

from dataclasses import dataclass, field

from sds.modules.github.answers import GitHubAnswer, Read

COMMIT = "a" * 40
OTHER_COMMIT = "b" * 40
ASKED = "npm's manifest at the commit"


@dataclass
class StandInReader:
    read: GitHubAnswer[str]
    asked_for: list[str] = field(default_factory=list)

    def manifest_text(self, commit: str) -> GitHubAnswer[str]:
        self.asked_for.append(commit)
        return self.read


def holding(text: str) -> StandInReader:
    return StandInReader(GitHubAnswer(ASKED, Read.THE_ANSWER, text))


def not_there() -> StandInReader:
    return StandInReader(GitHubAnswer(ASKED, Read.NOT_THERE))


def couldnt_read() -> StandInReader:
    return StandInReader(GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="GitHub answered 500"))
