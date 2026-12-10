"""Members and directives.

Takes in:
An act's member and its kind of change, and what's known of that member: its directives, the kinds
of change each house rule covers, and which house rules are turned off for it. Each part is read
whole or marked unread. Code declares the features and the kinds of change: SDS's real kinds are
the two dependency-update kinds, in the Update service. A version limit takes in a member, a
dependency's name, and the release version to stay below. A reader of a member's version limits
takes in the member's name.

Gives out:
What covers the act: covered, naming each directive and house rule that covers it; not covered,
with a reason; or couldn't check, with a reason. It also gives out clients, members, a client's
portfolio, grants, directives, the seven house rules, and version limits, each refusing what the
model doesn't allow. A reader of a member's version limits gives out the member and its limits, or
raises when they can't be read.
"""
