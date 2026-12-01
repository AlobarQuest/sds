# Question: p2-s4-member-entries (W-380)

## The question

May I add two entries to `src/sds/checks/word_exceptions.toml` for the new migration file
`src/sds/record/schema/versions/0002_member_entries.py`? The exact entries are in "What I
propose". That file is outside the files
this handoff gives me, so I've stopped.

## Why it's needed

The handoff's item 1 asks for "a new migration after `0001_baseline`". Alembic reads a migration's
name and its parent's name from two module variables, `revision` and `down_revision`. "revision" is
on the model's "Don't use these words" list.

The handoff says the word check "already has exceptions for `revision` and `down_revision`". It
does, but each exception in `word_exceptions.toml` names one file
(`src/sds/record/schema/versions/0001_baseline.py`), and `words_check.py` applies an exception
only in its own file (`entry.file != path.as_posix()` skips it). So the exceptions don't cover a
second migration.

I checked this rather than reading it off the code alone. I wrote a two-line skeleton
`src/sds/record/schema/versions/0002_member_entries.py` holding only those two variables, ran
`sds.checks.words_check.check_words` on the tree, and removed the file. The check gave these two
problems:

```
src/sds/record/schema/versions/0002_member_entries.py:3 says "revision"; use: proposal version
src/sds/record/schema/versions/0002_member_entries.py:4 says "revision"; use: proposal version
```

The worktree is clean again. No other code is written yet.

## What I propose

I recommend adding these two entries to `src/sds/checks/word_exceptions.toml`. Each copies the
reason that the baseline's matching entry gives:

```toml
[[exception]]
file = "src/sds/record/schema/versions/0002_member_entries.py"
phrase = "revision = \"0002_member_entries\""
reason = "Alembic reads a migration's name from this variable."

[[exception]]
file = "src/sds/record/schema/versions/0002_member_entries.py"
phrase = "down_revision = \"0001_baseline\""
reason = "Alembic reads the name of the migration before this one from this variable."
```

This is the smallest change, and it follows the list's own pattern: one phrase in one file, with the
reason a tool requires it. Each migration added later would need the same two entries.

## Other ways, and why I don't recommend them

- **Put the new table in `0001_baseline`.** The handoff says to keep that migration unchanged. An
  instance already at `0001` would also never get the table, which works against rule 29.
- **Set the two variables without writing the word,** for example through `globals()`. That gets
  around the words check instead of satisfying it, so I won't do it.
- **Let one exception cover every migration file,** for example by a pattern in `file`. That changes
  `words_check.py` and `word_exceptions.py` in the checks area. It's a bigger change than this
  piece needs, and it's another area's decision.

## What I'll do once answered

If you answer yes to the proposal, I'll add the two entries in this branch as their own commit,
and name the change under concerns in the report. Then I'll carry out the rest of the handoff. My
plan for the rest is settled, and has no other stop point that I know of.
