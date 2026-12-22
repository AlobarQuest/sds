"""The runner's settings: the instance's name, how often a pass runs, the model Make calls and on
whose credential (D-170), a model's budget on one piece of work (rule 37), and how long a module's
read may take (rules 20, 21, and 32).

None has a default: an instance doesn't start without each (rule 20). Each range is the code's, and
a value can only narrow it (rule 32). A model's cost may be zero, which allows no model spend.

`MODEL_WAY` picks one of two ways: the client's own key at Anthropic's API, `CLIENT_KEY`, whose
spend is counted in US cents against `MODEL_COST`, at the two prices; or the Warden's subscription,
`WARDENS_SUBSCRIPTION`, whose spend is counted in tokens against `MODEL_TOKEN_LIMIT`. Either way,
`MODEL_SECRET` is the Bitwarden ID, in the client's other project, of the one credential it sends.
`check_one_model_way` refuses a value that picks both, naming the setting; `budget_cost` gives the
budget's cost for the way picked.
"""

from typing import Final

from sds.instance.kinds import BitwardenId, BoundedName, Choices, WholeNumber
from sds.instance.settings import Settings, SettingsRefusedError

CLIENT_KEY: Final = "client_key"
WARDENS_SUBSCRIPTION: Final = "wardens_subscription"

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
    meaning="The US cents a model may spend on one piece of work, on the client's own key.",
    lowest=1,
    highest=1_000_000,
    zero_allowed=True,
)
READ_TIMEOUT: Final = WholeNumber(
    name="read_timeout",
    meaning=(
        "The seconds one request to an app, the npm registry, or alert-hub may take in all, headers"
        " and body."
    ),
    lowest=1,
    highest=120,
    zero_allowed=False,
)

MODEL_WAY: Final = Choices(
    name="model_way",
    meaning=(
        "Whose credential Make's model is called on: the client's own key at Anthropic's API, or"
        " the Warden's Claude subscription. Exactly one."
    ),
    allowed=frozenset({CLIENT_KEY, WARDENS_SUBSCRIPTION}),
    none_allowed=False,
)
MODEL_NAME: Final = BoundedName(
    name="model_name",
    meaning="The model Make calls, by its vendor's name for it, such as claude-sonnet-5-5.",
    longest=100,
)
MODEL_INPUT_PRICE: Final = WholeNumber(
    name="model_input_price",
    meaning="The US cents a million input tokens cost on the client's own key.",
    lowest=1,
    highest=1_000_000,
    zero_allowed=False,
)
MODEL_OUTPUT_PRICE: Final = WholeNumber(
    name="model_output_price",
    meaning="The US cents a million output tokens cost on the client's own key.",
    lowest=1,
    highest=1_000_000,
    zero_allowed=False,
)
MODEL_TOKEN_LIMIT: Final = WholeNumber(
    name="model_token_limit",
    meaning="The tokens a model may spend on one piece of work, on the Warden's subscription.",
    lowest=1,
    highest=1_000_000_000,
    zero_allowed=True,
)
MODEL_SECRET: Final = BitwardenId(
    name="model_secret",
    meaning=(
        "The Bitwarden ID, in the client's other project, of the credential the model is called"
        " on: the client's key, or the subscription's token."
    ),
)

RUN_SETTINGS: Final = (
    INSTANCE_NAME,
    PASS_EVERY,
    MODEL_ATTEMPTS,
    MODEL_COST,
    MODEL_WAY,
    MODEL_NAME,
    MODEL_INPUT_PRICE,
    MODEL_OUTPUT_PRICE,
    MODEL_TOKEN_LIMIT,
    MODEL_SECRET,
    READ_TIMEOUT,
)


def check_one_model_way(settings: Settings) -> None:
    """Refuse a model way that picks more than one, naming the setting."""
    if len(settings.value_of(MODEL_WAY)) != 1:
        raise SettingsRefusedError((f"{MODEL_WAY.name}: it picks more than one way",))


def model_way(settings: Settings) -> str:
    """The one way the settings pick. Only for settings `check_one_model_way` passed."""
    [way] = settings.value_of(MODEL_WAY)
    return way


def budget_cost(settings: Settings) -> int:
    """The budget's cost, counted as the way picked counts it: cents, or tokens."""
    if model_way(settings) == CLIENT_KEY:
        return settings.value_of(MODEL_COST)
    return settings.value_of(MODEL_TOKEN_LIMIT)
