"""The list of words that aren't used here: a generated copy of the model's table."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from sds.checks.run_check import CouldntCheckError
from sds.checks.tree import text_of

LIST = Path("src/sds/checks/word_list.json")
ARTICLES = frozenset({"a", "an", "the"})
# The model file's SHA-256, and a git commit.
SHA256 = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
PHRASE = re.compile(r"[a-z]+(?:[ -][a-z]+)*", re.IGNORECASE)


@dataclass(frozen=True)
class Word:
    """A word or a phrase. `sense` is the one sense the model lists it in, if it names one."""

    word: str
    sense: str
    use: str

    @property
    def parts(self) -> tuple[str, ...]:
        parts = re.split("[ -]", self.word.lower())
        return tuple(part for part in parts if part not in ARTICLES)


@dataclass(frozen=True)
class WordList:
    model_sha256: str
    sds_hq_commit: str
    words: tuple[Word, ...]


def render(words: WordList) -> str:
    rows = [asdict(word) for word in words.words]
    contents = {
        "generated": "By sds.checks.word_list_generator, from the model. Never edited by hand.",
        "model_sha256": words.model_sha256,
        "sds_hq_commit": words.sds_hq_commit,
        "words_sha256": hashlib.sha256(json.dumps(rows).encode()).hexdigest(),
        "words": rows,
    }
    return json.dumps(contents, indent=2) + "\n"


def read_list(root: Path) -> WordList:
    text = text_of(root, LIST)
    try:
        contents = json.loads(text)
        rows = tuple(Word(**row) for row in contents["words"])
        words = WordList(contents["model_sha256"], contents["sds_hq_commit"], rows)
        problem = _problem(words, text)
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise CouldntCheckError(f"{LIST} isn't a list of words: {error!r}") from error
    if problem:
        raise CouldntCheckError(f"{LIST} {problem}")
    return words


def _problem(words: WordList, text: str) -> str:
    if not words.words:
        return "holds no words"
    if not SHA256.fullmatch(words.model_sha256) or not COMMIT.fullmatch(words.sds_hq_commit):
        return "doesn't say which model it came from"
    if word_problem := find_problem(words.words):
        return word_problem
    return "" if render(words) == text else "isn't what its generator writes"


def find_problem(words: tuple[Word, ...]) -> str:
    """Why these words can't be matched, if they can't."""
    seen = set()
    for word in words:
        if not PHRASE.fullmatch(word.word) or not word.parts:
            return f"has {word.word!r}, which isn't a word or a phrase"
        if not word.use.strip():
            return f"doesn't say what to use instead of {word.word!r}"
        if word.parts in seen:
            return f"has {word.word!r} twice"
        seen.add(word.parts)
    return ""
