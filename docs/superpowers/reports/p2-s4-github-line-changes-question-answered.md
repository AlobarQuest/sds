# Question: p2-s4-github-line-changes

## The stop point

HQ's choice 1 asks for one new public read on `GitHubReader`. A rule's listed test already pins the
reader's public methods to an exact set:

`tests/modules/github/test_rule_25.py:13-26`

```python
READS = {
    "check_run",
    "is_ancestor",
    "files_changed",
    "locked_version",
    "pull_request",
    "workflow_runs",
    "required_checks",
}


def test_rule_25_the_reader_has_its_reads_and_no_other_method():
    public = {name for name in dir(GitHubReader) if not name.startswith("_")}
    assert public == READS
```

Any new public method fails `test_rule_25_the_reader_has_its_reads_and_no_other_method`. The
handoff's stop points name this exact case: "a registry test's read set, such as a `test_rule_23.py`
or `test_rule_25.py` list". I haven't written any code.

## What I propose

1. Add the new read's name to `READS` in `tests/modules/github/test_rule_25.py`. The assertion
   itself doesn't change: the reader still has its reads and no other method.
2. Add a call to the new read in the two lists that cover every read, so the rules' guarantees
   reach it:
   - `every_read` in `tests/modules/github/test_rule_23.py` (the token goes only in the
     Authorization header, and never into a reason).
   - `test_rule_25_every_request_is_a_get_with_no_body_on_the_one_repository` in
     `tests/modules/github/test_rule_25.py`.
3. Leave `test_rule_30.py`'s every-read list as it is, since it already leaves out `files_changed`
   and the new read's 404 and 5xx cases are in its own test file (as the handoff asks).

The read's name, as I plan it: `lines_changed(base, candidate)`, returning
`GitHubAnswer[tuple[FileChange, ...]]`. If HQ prefers different names, say so in the answer.

## What I need

May I make changes 1 and 2? If not, how does HQ want the new read to stand with rule 25's read set?
