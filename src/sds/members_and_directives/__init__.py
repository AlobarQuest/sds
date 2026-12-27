"""Members and directives.

Takes in: An act's member and its kind of change, and what's known of that member: its directives,
the kinds of change each house rule covers, and which house rules are turned off for it. Each part
is read whole or marked unread. Code declares the features and the kinds of change: SDS's real kinds
are the two dependency-update kinds, in the Update service, house rule 7's patch, the rotation of a
secret SDS makes for itself, the restart of a member's app, and house rule 5's backup. A version
limit takes in a member, a dependency's name, and the release version to stay below. A reader of a
member's version limits takes in the member's name. A footprint's Release part takes in a member
and, for an app that deploys, the landlord's name for the app and the host and path where it reports
its running commit; a reader of a member's Release part takes in the member's name. A footprint's
Make part takes in a member, the landlord's name for the member's repository, and, by name, the
commands the member picks from those the npm toolchain module declares; a reader of a member's Make
part takes in the member's name. A footprint's databases take in a member and the landlord's names
for its databases; a reader of them takes in the member's name. The readers on the record
(`on_the_record`, `npm_on_the_record`) take in the member's record, the instance's client, and, for
the npm members' dependencies, the secret store's GitHub tokens, the outbound guard, and a clock.
A footprint file (`onboarding_file`) takes in the Warden's TOML text, the client's name, the Warden,
and the landlord's name for the client's Change Manager. The onboarding command's steps (`onboard`)
take in onboarding's entry and its creates from that file, the member's record, the landlord's
creates, readers for the readiness checks, and a clock; and, for an app that already runs, the
landlord's list of it (`take_over_file`) and what the landlord printed of its move
(`take_over_move`). Onboarding's readiness checks
(`readiness_checks`) take in onboarding's entry, the landlord's names of the app and databases
onboarding creates, the Warden's answer whether a check that runs on a pushed branch holds a
production secret, readers of the member's repository and the app's two addresses, and what pushes a
branch to see which checks run on it. Those for Update are `update_readiness`'s. An onboarding
proposed (`onboarding_proposal`) takes in a footprint and the readiness checks' result: each
feature's answer, and what's missing for it with who adds it. The readiness report's parts take in
reads of a clone of an app: `found_in_app` its files, `draft_footprint` what was found in them, and
`readiness_checklist` the readiness checks' reads and the app's address, if it has one.

Gives out: What covers the act: covered, naming each directive and house rule that covers it; not
covered, with a reason; or couldn't check, with a reason. It also gives out clients, members, a
client's portfolio, grants, directives, the seven house rules, the kinds of change each house rule
covers (house rule 7 covers its patch, house rules 1 and 2 the rotation, house rule 4 the restart,
and house rule 5 the backup), the house rules that cover a kind for the client's instance's own
work, which names no member, and version limits, each refusing what the model doesn't allow. A
reader of a member's version limits gives out the member and its limits, or raises when they can't
be read. A footprint's Release part says whether the member's app deploys, refusing a name, host, or
path of another shape; its reader gives out the member and that part, or raises when the footprint
can't be read, including when none is kept. A footprint's Make part gives out the member's
repository and its picks, in order, refusing a name of another shape and picks that aren't distinct
names the npm module declares; its reader gives out the member and that part, or raises when the
footprint can't be read, including when none is kept. A footprint's databases give out the
landlord's names for the member's databases, each once, or none, refusing a name of another shape;
their reader gives out the member and them, or raises as the others do. The readers on the record
give out the client's members, what's known of each, its version limits, its footprint's parts, its
repository, the npm members, and what each one's lock file installs at its default branch, with why
Make can't update a direct dependency it can't, from the entries stored: none stored is none, and a
record or reply that can't be read is couldn't check. A footprint file gives out onboarding's entry,
the landlord's asks onboarding makes, and the Warden's answer about the checks' secrets, refusing a
file that fails its checks or gives no answer. The onboarding command's steps give out where a run
stopped: Change Manager asked for and the onboarding proposed; the client's answer awaited; refused,
by the client or with a reason; couldn't check, with a reason; an app to be moved, with the approval
the landlord's move reads; or onboarding's entry on the record,
once, with the features on, after the client's approval and the landlord's creates. The readiness
checks give out each feature's readiness (`readiness`): passed, failed, or couldn't check, what's
missing and who adds it, what couldn't be read and why, and which features are on. An onboarding
proposed gives out its stored content's encoding and the fingerprint of it, refusing content without
exactly its parts. The readiness report's parts give out each value onboarding needs, with where it
was found or a question for a person; a draft of the footprint file, which is refused while a
question is left; and whether SDS serves the app's kind, with each feature's readiness and what to
do about it. None gives out a setting's value or any other text of the app's.
"""
