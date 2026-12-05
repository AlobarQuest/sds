# Question: p2-s5-write-routes (W-444)

## The question

Choice 6 makes the factory's new inputs required, with no defaults. `tests/instance/web/test_errors.py`
calls `web_application` directly, with the four arguments it takes today, at two places:

- `tests/instance/web/test_errors.py:78` (`test_an_environment_variable_cant_turn_on_fastapis_telemetry`)
- `tests/instance/web/test_errors.py:89` (`test_a_build_that_names_nothing_is_refused`, inside
  `pytest.raises(ValueError, match="a build is a name")`)

Any required new input turns both calls into a `TypeError`. The second test would then fail its
`pytest.raises(ValueError)`. That file isn't on the handoff's list: only `conftest.py` has the carve-out
for fixture construction. That makes it a stop point.

**May I change those two call sites in `tests/instance/web/test_errors.py`?** I'd pass the new inputs
there, from conftest fixtures (a fake login checker, the real credential check, a record, members, and a
clock), and change no assertion, no test name, and nothing else in the file.

The alternative I won't take without a yes is to keep the four-argument factory working, through a
`None` default or a second factory. Both depart from choice 6.

## What I've settled, for HQ to see now (no answer needed)

- **Tests' place.** The new tests go in a sub-directory, `tests/instance/web/client_paths/`, with its own
  `conftest.py`. `tests/instance/web/test_rule_23.py` exists and isn't mine to edit. The rule-test
  pattern in `checks/recorded_failures.py` allows sub-directories. `tests/modules/github/put/` is the
  precedent, and pytest runs with `--import-mode=importlib`.
- **Names (none is on the word list):**
  - Paths: `POST /answers` and `POST /requests`, on one router.
  - Change Manager's credential header: `X-Change-Manager-Credential`.
  - Answer body: `work`, `number`, `fingerprint` (as `sha256:<hex>`), `answer` (`approve` or `refuse`),
    and `reason` (optional).
  - Request body: `name`, `text`, and `member`.
  - Reply body: `taken` (`stored`, `refused`, or `couldn't check`), and `refusal` (the `Refusal` member's
    name) for a refusal only.
- **Statuses:** stored is 200, refused is 400, couldn't check is 503, and the credential refusal is 403,
  in the app's error shape. After a good credential and a bearer token, a body that isn't JSON, or
  lacks a field, is refused by the path function as not a whole answer or request, after its token
  check. It doesn't get the app's 422.
- **Order.** A declared FastAPI body is read and parsed before any dependency runs. For that reason, the
  handlers declare no body model. An async step checks the credential first and refuses before the body
  is read, so an unproven caller's body is never read. Next it checks that `Authorization` is one
  `Bearer` value, wrapped in `SecretValue` at once. Only then does it read the body. The path function
  always gets a real arrival holding the token, with the fields as they arrived, so its own token check
  runs before its field checks. A refused token with a malformed body gives `LOGIN_REFUSED`.
