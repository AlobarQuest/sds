"""The toolchain module: what runs a member's toolchain for a dependency update, for npm first
(D-125).

Takes in: a member's npm manifest's text and the approved dependency's name; and a dependency
update's `Dependency` with the form its spec keeps. For the spec form read: a dependency's name and
a commit, as a module call's ask, and a GitHub reader for the member's repository.
Gives out: the form of the dependency's spec in the manifest, exact, `^`, or `~`; refused, by a
named refusal, for a spec or manifest this module doesn't update; or couldn't check, for a manifest
that isn't a JSON object of the shape npm reads. And the install command that updates the
dependency, as an argument list, never a shell line. For the spec form read: the form, the refusal,
no manifest, or couldn't check, for npm's manifest at the repository's root at the commit, as a
reply that never holds the manifest's text.

`npm` holds both. It is pure: no call, no launch, no network. `spec_form_read` reads the manifest
through the GitHub reader it's handed and gives its text only to `npm`; `spec_form_call` holds that
call's ask and its reply, and `MODULE`, this module's name in a call. Called by: not yet; Make for
Update.
"""
