"""Whether Docker's classic builder can build a Dockerfile as it's written. The landlord builds a
member's image with that builder, which is what Docker's Engine API gives without BuildKit. So what
needs BuildKit is found here, before a build: by onboarding's readiness checks, and by the landlord
before a deploy changes anything.

What the classic builder can't do is from its source (moby v28.5.1, `builder/dockerfile`) and from
the Dockerfile reference. Some of it the builder refuses itself, and some it passes over without a
word, which would build another image than the one written:

- Any option on `RUN` (`--mount`, `--network`, `--security`, `--device`).
- Any option on `COPY` or `ADD` but `--from` and `--chown`. It refuses `--chmod`, and passes over
  the others, such as `--link`, `--parents`, `--exclude`, and `--checksum`.
- An `ADD` of a Git repository, which it fetches as if it were one file.
- A heredoc on `RUN`, `COPY`, or `ADD`, whose lines it drops.
- The arguments that BuildKit alone gives (`BUILDKITS_ARGUMENTS`), when an `ARG` names one with no
  default of its own, or a `FROM` uses one that no `ARG` before it gives a default.
- A `# syntax=` line that names another frontend than Docker's own. Docker's own is a comment to it,
  and what it would add is found by the above.

Each holds in an `ONBUILD` too, but for one chained in another, which Docker refuses itself. What an
image the Dockerfile starts from has in its own `ONBUILD` isn't seen here. The reasons name the line
and what it uses, in this module's words, never the file's text.

A text past `MOST_CHARACTERS` isn't judged, and is couldn't check: the landlord judges a client's
own file in its own process, outside any build's limits, so this has to be quick for every file
(rule 21).
"""

import re
from collections.abc import Iterator
from itertools import takewhile
from typing import Final

from sds.checks.result import Answer, Result

CHECK: Final = "the Dockerfile"
# The most of a Dockerfile that's judged: many times the longest one a person writes.
MOST_CHARACTERS: Final = 65536
ESCAPES: Final = frozenset({"\\", "`"})
DIRECTIVE: Final = re.compile(r"#\s*([A-Za-z][A-Za-z0-9]*)\s*=\s*(.+)")
DOCKERS_FRONTEND: Final = re.compile(
    r"(?:docker\.io/)?docker/dockerfile(?:-upstream)?(?:[:@][\w.:@-]+)?"
)
COPIES: Final = frozenset({"COPY", "ADD"})
COPYS_OPTIONS: Final = frozenset({"--from", "--chown"})
OPTION: Final = re.compile(r"--[a-z][a-z-]*")
GIT: Final = re.compile(r"(?:git@|git://|ssh://).*|https?://[^?#]*\.git(?:[?#].*)?")
HEREDOC: Final = re.compile(r"\d*<<-?[^<]+")
BUILDKITS_ARGUMENTS: Final = frozenset(
    f"{which}{what}"
    for which in ("BUILD", "TARGET")
    for what in ("PLATFORM", "OS", "ARCH", "VARIANT")
)
VARIABLE: Final = re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)")


def classic_build(text: str) -> Result:
    """Passed when the classic builder builds the Dockerfile `text` as it's written; failed when it
    needs BuildKit, with each thing that does; couldn't check for a text that isn't one."""
    if len(text) > MOST_CHARACTERS:
        why = f"the Dockerfile is past {MOST_CHARACTERS} characters, the most that's judged"
        return Result(CHECK, Answer.COULDNT_CHECK, why)
    escape, syntax = "\\", None
    text = text.removeprefix("\ufeff")
    for name, value in _directives(text):
        if name == "escape":
            escape = value
        elif name == "syntax":
            syntax = value
    if escape not in ESCAPES or "\x00" in text:
        return Result(CHECK, Answer.COULDNT_CHECK, "the Dockerfile can't be read as one")
    found = []
    if syntax is not None and DOCKERS_FRONTEND.fullmatch(syntax) is None:
        found.append("its syntax line names a frontend that only BuildKit runs")
    given: set[str] = set()
    has_a_stage = False
    for number, instruction in _instructions(text, escape):
        word, _, rest = instruction.partition(" ")
        has_a_stage = has_a_stage or word.upper() == "FROM"
        # A default given in a stage holds in that stage alone, and for no `FROM`.
        takes = set(given) if has_a_stage else given
        found += [f"line {number} {why}" for why in _needs(word.upper(), rest, escape, takes)]
    if found:
        return Result(CHECK, Answer.FAILED, f"it needs BuildKit: {'; '.join(found)}")
    if not has_a_stage:
        return Result(CHECK, Answer.COULDNT_CHECK, "the Dockerfile has no FROM line")
    return Result(CHECK, Answer.PASSED)


def arguments_of(text: str) -> frozenset[str]:
    """The name of each argument that an `ARG` of the Dockerfile `text` takes, for a text that
    `classic_build` passes."""
    text = text.removeprefix("\ufeff")
    escape = dict(_directives(text)).get("escape", "\\")
    return frozenset(
        each.partition("=")[0]
        for _, instruction in _instructions(text, escape)
        if instruction.partition(" ")[0].upper() == "ARG"
        for each in _words(instruction.partition(" ")[2], escape)
    )


def _directives(text: str) -> Iterator[tuple[str, str]]:
    """The parser's directives: the comments of their shape before anything else."""
    for line in text.splitlines():
        directive = DIRECTIVE.fullmatch(line.strip())
        if directive is None:
            return
        yield directive[1].lower(), directive[2]


def _instructions(text: str, escape: str) -> Iterator[tuple[int, str]]:
    """Each instruction as one line, with the number of its first: a line that ends in the escape
    goes on, past comments and empty lines."""
    joined, first = "", 0
    for number, line in enumerate(text.split("\n"), start=1):
        bare = line.strip()
        if not bare or bare.startswith("#"):
            continue
        first = first if joined else number
        if bare.endswith(escape):
            joined += line.rstrip()[: -len(escape)] + " "
            continue
        yield first, " ".join((joined + line).split(maxsplit=1))
        joined = ""
    if joined.strip():
        yield first, " ".join(joined.split(maxsplit=1))


def _needs(word: str, rest: str, escape: str, given: set[str]) -> Iterator[str]:
    """What the instruction `word` with `rest` after it needs BuildKit for. `given` holds
    BuildKit's arguments that an `ARG` before every stage has given a default, and takes this
    one's."""
    if word == "ONBUILD":
        inner, _, after = " ".join(rest.split(maxsplit=1)).partition(" ")
        if inner.upper() != "ONBUILD":
            yield from _needs(inner.upper(), after, escape, given)
        return
    words = _words(rest, escape)
    if word == "RUN" or word in COPIES:
        yield from _not_built(word, words)
    elif word == "ARG":
        yield from _not_given(words, given)
    elif word == "FROM":
        used = set(VARIABLE.findall(rest)) & BUILDKITS_ARGUMENTS
        yield from (f"uses {each}, which only BuildKit gives" for each in sorted(used - given))


def _not_built(word: str, words: list[str]) -> Iterator[str]:
    """The options a `RUN`, a `COPY`, or an `ADD` uses that need BuildKit, and a heredoc."""
    options = list(takewhile(lambda each: each.startswith("--"), words))
    names = [each.partition("=")[0] for each in options]
    built = COPYS_OPTIONS if word in COPIES else frozenset()
    yield from (f"uses {_named(each)} on {word}" for each in names if each not in built)
    after = words[len(options) :]
    is_a_list = bool(after) and after[0].startswith("[")
    if not is_a_list and any(HEREDOC.fullmatch(each) for each in after):
        yield f"uses a heredoc on {word}"
    if word == "ADD" and any(GIT.fullmatch(each.strip("\"',[]")) for each in after[:-1]):
        yield "adds a Git repository"


def _not_given(words: list[str], given: set[str]) -> Iterator[str]:
    """Each of BuildKit's arguments that an `ARG` leaves for it to give. One with a default joins
    `given`."""
    for each in words:
        name, default, _ = each.partition("=")
        if name not in BUILDKITS_ARGUMENTS:
            continue
        if default:
            given.add(name)
        elif name not in given:
            yield f"takes {name}, which only BuildKit gives"


def _named(option: str) -> str:
    """The option's name, or words for one that isn't of an option's shape, so no text of the
    file's is repeated."""
    return option if OPTION.fullmatch(option) else "an option"


def _words(line: str, escape: str) -> list[str]:
    """`line`'s words, as a shell splits them, each as it's written, quotes and all."""
    words: list[str] = []
    word: list[str] = []
    quote, escaped = "", False
    for each in line:
        if not escaped and not quote and each.isspace():
            if word:
                words.append("".join(word))
            word = []
            continue
        word.append(each)
        if escaped:
            escaped = False
        elif each == escape and quote != "'":
            escaped = True
        elif quote:
            quote = "" if each == quote else quote
        elif each in "\"'":
            quote = each
    return [*words, "".join(word)] if word else words
