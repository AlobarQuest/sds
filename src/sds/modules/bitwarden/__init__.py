"""The Bitwarden module: one client's secret store at Bitwarden, read only.

`store.BitwardenStore` is a `SecretStore`. Its SDK makes its own HTTPS calls, so it doesn't send
through the outbound guard: the two addresses it's built with, the one read, and a check of every
reply confine it instead. A reply is used only for the secret asked for, in the client's
organization and project.
"""
