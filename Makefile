# Owned by this repository, not by code-standards: its shared template skips a tool it can't find.

.PHONY: check fix

# The command exits 0 for passed, 1 for failed, and 3 for couldn't check. The runner's own codes are
# 40, 41, and 43; any other code means that the runner stopped before it had an answer. -I keeps the
# caller's environment from choosing the code that runs.
check:
	@if [ ! -x .venv/bin/python ]; then \
	  echo "all checks: couldn't check: there is no .venv; run 'uv sync'"; exit 3; fi; \
	.venv/bin/python -I -m sds.checks.own_checks; code=$$?; \
	case $$code in \
	  40) exit 0 ;; \
	  41) exit 1 ;; \
	  43) exit 3 ;; \
	  *) echo "all checks: couldn't check: the runner stopped with exit code $$code"; exit 3 ;; \
	esac

fix:
	.venv/bin/ruff check --fix .
	.venv/bin/ruff format .
