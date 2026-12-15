"""The runner's settings: the instance's name, how often a pass runs, a model's budget on one piece
of work (rule 37), and how long a module's read may take (rules 20, 21, and 32).

None has a default: an instance doesn't start without each (rule 20). Each range is the code's, and
a value can only narrow it (rule 32). A model's cost may be zero, which allows no model spend.
"""

from typing import Final

from sds.instance.kinds import BoundedName, WholeNumber

INSTANCE_NAME: Final = BoundedName(
    name="instance_name",
    meaning="The instance's own name: the record names it as the instance that acted.",
    longest=60,
)
PASS_EVERY: Final = WholeNumber(
    name="pass_every",
    meaning="The seconds the runner waits after one pass before it starts the next.",
    lowest=5,
    highest=3600,
    zero_allowed=False,
)
MODEL_ATTEMPTS: Final = WholeNumber(
    name="model_attempts",
    meaning="The failed rounds, and the model calls at Make, one piece of work may have.",
    lowest=1,
    highest=20,
    zero_allowed=False,
)
MODEL_COST: Final = WholeNumber(
    name="model_cost",
    meaning="The cost a model may spend on one piece of work, as the model station counts it.",
    lowest=1,
    highest=1_000_000,
    zero_allowed=True,
)
READ_TIMEOUT: Final = WholeNumber(
    name="read_timeout",
    meaning="The seconds one request to an app, the npm registry, or alert-hub may take.",
    lowest=1,
    highest=120,
    zero_allowed=False,
)

RUN_SETTINGS: Final = (INSTANCE_NAME, PASS_EVERY, MODEL_ATTEMPTS, MODEL_COST, READ_TIMEOUT)
