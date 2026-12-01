"""A call, as JSON and back. Its name is the entry's, so it isn't here."""

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import Call, EntryKey, ModelCall, ModuleCall, PersonCall
from sds.orchestrator.stages import Stage
from sds.record.fields import FieldError, Fields


def body_of_call(call: Call) -> dict[str, object]:
    body: dict[str, object] = {
        "kind": type(call).__name__,
        "ask": call.ask,
        "passes": [_body_of_key(key) for key in call.passes],
    }
    if type(call) is PersonCall:
        return body | {"of": call.of.value}
    if type(call) is ModelCall:
        return body
    if type(call) is ModuleCall:
        return body | {
            "module": call.module,
            "may_act_on": list(call.may_act_on),
            "may_delete": list(call.may_delete),
        }
    raise FieldError("its call isn't a kind of call")


def call_of(name: str, body: object) -> Call:
    fields = Fields(body)
    call = _call_of(name, fields)
    fields.end()
    return call


def _call_of(name: str, fields: Fields) -> Call:
    kind = fields.text("kind")
    ask = fields.text("ask")
    passes = fields.each("passes", _key_of)
    if kind == PersonCall.__name__:
        return PersonCall(name=name, ask=ask, passes=passes, of=ActorKind(fields.text("of")))
    if kind == ModelCall.__name__:
        return ModelCall(name=name, ask=ask, passes=passes)
    if kind == ModuleCall.__name__:
        return ModuleCall(
            name=name,
            ask=ask,
            passes=passes,
            module=fields.text("module"),
            may_act_on=fields.texts("may_act_on"),
            may_delete=fields.texts("may_delete"),
        )
    raise FieldError("its call isn't a kind of call")


def _body_of_key(key: EntryKey) -> dict[str, object]:
    return {**key._asdict(), "stage": key.stage.value}


def _key_of(body: object) -> EntryKey:
    fields = Fields(body)
    key = EntryKey(
        kind=fields.text("kind"),
        work=fields.text("work"),
        stage=Stage(fields.text("stage")),
        round=fields.number("round"),
        name=fields.text("name"),
    )
    fields.end()
    return key
