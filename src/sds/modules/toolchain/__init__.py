"""The toolchain module: what runs a member's toolchain for a dependency update, for npm first
(D-125).

Takes in: a member's npm manifest's text and the approved dependency's name; and a dependency
update's `Dependency` with the form its spec keeps.
Gives out: the form of the dependency's spec in the manifest, exact, `^`, or `~`; refused, by a
named refusal, for a spec or manifest this module doesn't update; or couldn't check, for a manifest
that isn't a JSON object of the shape npm reads. And the install command that updates the
dependency, as an argument list, never a shell line.

`npm` holds both. It is pure: no call, no launch, no network. Called by: not yet; Make for Update.
"""
