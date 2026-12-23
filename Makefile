# Owned by this repository, not by code-standards: its shared template skips a tool it can't find.

.PHONY: check check-part check-others check-combined fix

# Each check command exits 0 for passed, 1 for failed, and 3 for couldn't check. The runner's own
# codes are 40, 41, and 43; any other code means that the runner stopped before it had an answer. -I
# keeps the caller's environment from choosing the code that runs.
define run_checks
	@if [ ! -x .venv/bin/python ]; then \
	  echo "all checks: couldn't check: there is no .venv; run 'uv sync'"; exit 3; fi; \
	.venv/bin/python -I -m $(1); code=$$?; \
	case $$code in \
	  40) exit 0 ;; \
	  41) exit 1 ;; \
	  43) exit 3 ;; \
	  *) echo "all checks: couldn't check: the runner stopped with exit code $$code"; exit 3 ;; \
	esac
endef

check:
	$(call run_checks,sds.checks.own_checks)

# What CI's jobs run in place of `check`. Each leaves its results in RESULTS for the last one.
check-part:
	$(call run_checks,sds.checks.ci_checks part "$(RESULTS)" "$(PART)")

check-others:
	$(call run_checks,sds.checks.ci_checks others "$(RESULTS)")

check-combined:
	$(call run_checks,sds.checks.ci_checks combine "$(RESULTS)")

fix:
	.venv/bin/ruff check --fix .
	.venv/bin/ruff format .
