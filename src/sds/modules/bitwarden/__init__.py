"""The Bitwarden module: one client's secret store at Bitwarden.

`store.BitwardenStore` is a `SecretStore` and only reads. `writer.BitwardenWriter` is a
`SecretWriter`: it writes a value into an existing secret whose name is in the set it was built
with, and refuses every other name before Bitwarden is asked. It never makes or deletes a secret.
`temporary.BitwardenTemporarySecrets` is a `TemporarySecrets`: it makes, reads, writes, and deletes
a rotation's temporary secret, by the work and the main secret's name and then by its ID, in SDS's
own project for the client only. Each holds an `account.Account`: the checked parts, the login, and
the calls.

The SDK makes its own HTTPS calls, so it doesn't send through the outbound guard: the two addresses
it's built with, the calls it's asked for, and a check of every reply confine it instead. A reply
is used only for the secret asked for, in the client's organization and the project its part is
built with.
"""
