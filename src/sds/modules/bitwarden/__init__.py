"""The Bitwarden module: one client's secret store at Bitwarden.

`store.BitwardenStore` is a `SecretStore` and only reads. `writer.BitwardenWriter` is a
`SecretWriter`: it writes a value into an existing secret whose name is in the set it was built
with, and refuses every other name before Bitwarden is asked. It never makes or deletes a secret.
`temporary.BitwardenTemporarySecrets` is a `TemporarySecrets`: it makes, reads, writes, and deletes
a rotation's temporary secret, by the work and the main secret's name and then by its ID, in SDS's
own project for the client only. Each holds an `account.Account`: the checked parts, the login, and
the calls.

`settings` declares the adapter's settings: the organization, SDS's own project for the client,
the client's other project, and the API and identity servers' addresses. Its
`check_the_projects_differ` refuses the two projects equal; the instance's start read,
`sds.instance.the_instances_settings.read_the_instances_settings`, runs it. Building the store,
the writer, and the temporary secrets' part from those settings is the wiring piece's.

The SDK makes its own HTTPS calls, so it doesn't send through the outbound guard: the two addresses
it's built with, the calls it's asked for, and a check of every reply confine it instead. A reply
is used only for the secret asked for, in the client's organization and the project its part is
built with.
"""
