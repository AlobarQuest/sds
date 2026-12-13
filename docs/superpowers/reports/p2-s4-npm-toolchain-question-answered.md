# Question: p2-s4-npm-toolchain (W-559)

## Which stop point

"the area check or the word check refuses ... a file, or a name", and "a file outside the ones listed here must change".

## What I found

The handoff gives the install command as
`("npm", "install", f"{name}@{new}", "--ignore-scripts", "--package-lock-only", ...)`. The model's word list includes
"package", with "proposal" as its replacement. `sds.checks.word_matches` breaks identifiers and flags into parts, so it
finds "package" in `--package-lock-only`. The existing `[[exception]]` for `LOCK_FILE: Final = "package-lock.json"` in
`modules/github/reader.py` shows this. npm names the flag, so it can't be reworded, and the flag is the only way to tell
npm to write the lock file and manifest without `node_modules`. Splitting or building the text at run time to get past
the check would be evasion, so I haven't done it.

To avoid the word everywhere else, I'll call the handoff's `package_json` parameter `manifest` and describe the file in
prose as "npm's manifest". That is a small choice, not a question. The flag is the one place where the word is
unavoidable.

## What I'm asking

May I add one `[[exception]]` to `src/sds/checks/word_exceptions.toml`, a file the handoff says I may not touch? It would
look like this:

```toml
[[exception]]
file = "src/sds/modules/toolchain/npm.py"
phrase = "LOCK_ONLY: Final = \"--package-lock-only\""
reason = "npm names this flag so; this is the one place the flag is written."
```

The tests would import `LOCK_ONLY` from `npm.py` and not write the flag again, so this is the only exception needed. The
alternative is a second exception for a literal in `tests/modules/toolchain/`, so the exact-command test holds the
literal text. Which do you want: (a) one exception with the tests importing the constant, (b) two exceptions with the
test using the literal, or (c) something else?

## HQ's answer

(b): two `[[exception]]` entries in `src/sds/checks/word_exceptions.toml`. One is for the `LOCK_ONLY` constant in
`src/sds/modules/toolchain/npm.py`. The other is for the literal in the exact-command test under `tests/modules/toolchain/`.
The test has to hold npm's real flag text so that a typo in the constant fails a test. This amends the handoff's scope:
`word_exceptions.toml` may change by those two entries only, each with a reason naming npm's flag.
