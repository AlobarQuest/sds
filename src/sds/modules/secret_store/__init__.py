"""The secret store module's station (D-126, D-130).

The secret store module's parts live where they were built: the landlord caller and its calls'
asks and replies in `sds.identity_and_secrets`, and the Bitwarden adapter in
`sds.modules.bitwarden`. `station.SecretStoreStation` takes a module call to the secret store
module, makes the landlord ask it names once through the landlord caller, and replies as the
module; the wiring builds it.
"""
