# Question: may the existing one-GET test's assertions change?

Worker W-427, handoff `p2-s4-github-compare-first-page`. The work is built and pushed as PR #66
(https://github.com/AlobarQuest/sds/pull/66, commit `6a6bd09`, not merged). `make check` passes locally with 5400 tests
(5395 on `main`); CI was still running when I wrote this.

## What hit a stop point

Your stop points include "an existing test must change an assertion (a fake reply gaining `commits` isn't one)". One
existing test can't keep its assertions once the read asks for the first page:
`tests/modules/github/test_files_changed.py::test_the_read_sends_one_get_to_the_comparison_through_the_permit`.

Its two assertions that had to change:

```python
assert sent.url == f"https://{API_HOST}{made.REPO}/compare/{BASE}...{CANDIDATE}"
assert sent.query == {}
```

On the PR, they're replaced by:

```python
assert sent.path == f"{made.REPO}/{COMPARISON}"
assert urlsplit(sent.url).netloc == API_HOST
assert sorted(parse_qsl(urlsplit(sent.url).query)) == [("page", "1"), ("per_page", "1")]
```

Its other assertions are kept: one send (`[sent] = github.sent`), `GET`, and no body.

Two changes go past what was forced:

- I renamed the test to `test_the_read_sends_one_get_for_the_comparisons_first_page_through_the_permit`.
- I added `assert reader.files_changed(BASE, CANDIDATE).answer is Read.THE_ANSWER`, so the test shows the reply was read.

I read your first listed test ("the comparison's GET carries `page=1` and `per_page=1` and nothing else in its query;
still one GET only, through the permit") as this test's replacement. The stop point names exactly this kind of change, so
it's your call.

## What I need

Answer one of these:

1. **Keep it as on the PR.** I finish the report as `Outcome: done`.
2. **Keep the old test's name, and only the forced assertions changed.** I drop the rename and the added assertion, then
   finish.
3. **Something else.** Tell me what.

No other existing assertion changed. Every other change to existing tests adds `commits` to a fake reply or gives a fake
route the first page's query; the report names each one.
