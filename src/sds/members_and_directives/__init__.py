"""Members and directives.

Takes in: An act's member and its kind of change, and what's known of that member: its directives,
the kinds of change each house rule covers, and which house rules are turned off for it. Each part
is read whole or marked unread. Code declares the features and the kinds of change: SDS's real kinds
are the two dependency-update kinds, in the Update service, house rule 7's patch, and the rotation
of a secret SDS makes for itself. A version
limit takes in a member, a dependency's name, and the release version to stay below. A reader of a
member's version limits takes in the member's name. A footprint's Release part takes in a member
and, for an app that deploys, the landlord's name for the app and the host and path where it reports
its running commit; a reader of a member's Release part takes in the member's name. A footprint's
Make part takes in a member, the landlord's name for the member's repository, and, by name, the
commands the member picks from those the npm toolchain module declares; a reader of a member's Make
part takes in the member's name.

Gives out: What covers the act: covered, naming each directive and house rule that covers it; not
covered, with a reason; or couldn't check, with a reason. It also gives out clients, members, a
client's portfolio, grants, directives, the seven house rules, the kinds of change each house rule
covers (house rule 7 covers its patch, and house rules 1 and 2 the rotation), the house rules that
cover a kind for the client's instance's own work, which names no member, and version limits, each
refusing what the model doesn't allow. A reader of a member's version limits gives out the member
and its limits, or raises when they can't be read. A footprint's Release part says whether the
member's app deploys, refusing a name, host, or path of another shape; its reader gives out the
member and that part, or raises when the footprint can't be read, including when none is kept. A
footprint's Make part gives out the member's repository and its picks, in order, refusing a name of
another shape and picks that aren't distinct names the npm module declares; its reader gives out the
member and that part, or raises when the footprint can't be read, including when none is kept."""
