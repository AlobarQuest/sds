"""The model station: SDS's one way to a model (D-163, D-170; rules 13, 30, 34).

Takes in: a conversation (`contract.Conversation`); and, for its check of a command a model asked to
run, the commands a work allows, as `allowed_commands.AllowedCommands`, and the command as the model
sent it.
Gives out: the model's reply and its cost, or couldn't check, from the adapter the instance's
setting picks: `anthropic_api.AnthropicApi` on a client's own key, or
`claude_subscription.ClaudeSubscription` on the Warden's subscription. Each adapter reads its
credential from the store at each send and alone holds it. The command check gives allowed, with the
command as a tuple of text; refused; or couldn't check, for a command that isn't the landlord
contract's shape; no answer repeats any argument of the command asked for.

Called by: Make for a change's model loop (`sds.make.model_loop`), and Propose's draft station
(`sds.propose.draft_station`), each of which the wiring builds over the adapter.
"""
