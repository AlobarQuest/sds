"""The instance.

Takes in: The settings that each area declares, the path of a configuration file, and the settings
that the record says. For its own start read: the path of the instance's configuration file. For its
work alarm: the work to check, the time, the latest step of any of that work, the orchestrator, an
alert sender, and the caller's key and severity for each work and condition. For its web
application: the build it runs (or None when that's unknown), an engine that opens the record's
database as the running part, an alert sender, and the caller's key and severity for a server error,
from the route template and the exception's type name. For the client's paths, which Change Manager
calls: a login token checker, Change Manager's credential check, the record, the client's members (a
portfolio, or unread), the client's member record for its onboardings, and a clock. The record both
adds entries and lists every work it holds. Each call to a path brings Change Manager's credential
and the client's login token in headers, and an answer's, an onboarding's answer's, a change's to a
directive or a version limit, the Warden's switch's of a house rule, or a request's fields as a JSON
body; a read brings no body. For its wiring: the instance's checked settings, and its outside parts:
the record of work, which lists every work, the member's record, the client's members, what's known
of each, their version limits and footprint parts, the Warden's stop, the person's station, the
alert sender, the outbound guard, the npm members and their dependencies, Make's pinned launch image
(the npm toolchain module's), the landlord caller, and each member's GitHub repository with the
landlord's name for it; and a clock. For its outside parts at a start: the settings, the placed
Bitwarden token, the Bitwarden SDK, the outbound guard, the Warden's stop file, and the placed
landlord credential. For its heartbeat: the file a person places its address in, the outbound guard,
and the runner's health. For its runner: the wired instance, a clock, the record's runner lock, and
SIGTERM. For `sds-instance`: the path of the configuration file. For `sds-readiness`, which runs
with no instance: a clone of an app, the app's address if it's deployed, and a folder to write to.

Gives out:
The kinds a setting can be: a whole number, one that can be none, choices, a switch, a secret's
name, an https address, a name of listed characters, some names, a whole number for each of some
names, and a Bitwarden ID. Every declared setting, checked, or a
refusal that names each bad one. From its own start read: the instance's settings (the size limit,
the login settings, and the Bitwarden adapter's), checked one at a time and, when each passes,
checked for the pairs that must differ and for the secret IDs the inventory needs; or one refusal
that names each bad setting, each pair that doesn't differ, or each secret ID missing or unlisted.
It also gives out whether the settings in use differ from the record: passed, failed, or couldn't
check.

From its wiring: the orchestrator, with the seven stages, the stations of the modules that exist
(registered in one place, `wiring.module_stations`: health, running commit, GitHub, toolchain, and
secret store, where only the secret store station holds the landlord caller), the budget, and the
time limits; the work alarm; the book of its alerts; and the lanes, each by its name. From its
runner, on each pass: the reporters run unless the Warden's stop, asked before each, holds Intake,
when only the lanes that only alert do, each work stepped until it waits, and the alarm run, with
every call outside the instance run off the loop, so none holds up a pass (`off_the_loop`); one JSON
log line for each thing that happened, and one firing alert for a pass, a lane, or a step that
raised, for a report that couldn't check or was refused, for a work the alarm couldn't check, and
for a stop that's missing or can't be read. An alert that isn't taken is tried again in every pass,
one whose condition is still open is sent again only after a set time, and health says whether
alerts arrive (`alert_book`). Only one runner acts on a record: a second waits for the record's
lock, one that loses it acts no further and its process ends, and one asked to end lets it go once
its work under way has stopped (`one_runner`, `acting`). The web application answers either way.
What's known of the runner, whether its passes and each lane's runs finish in time
(`runner_health`), goes to the health answer and to the heartbeat, which says success, failure, or
nothing on a thread of its own (`heartbeat`). From its outside parts: the record on PostgreSQL, its
role's password read from the store at each new connection; alerts sent with alert-hub's token read
at each send; the Warden's stop, clear only for the file's exact text `clear`, and unreadable for
any text but that and `stop`; and the readers of the client's members and each one's parts on the
record, which answer couldn't check when it can't be read. From `sds-instance` with a bad setting:
one log line naming each bad setting, and exit code 2; on a record that lacks a migration its code
needs, one log line and exit code 2, or exit code 3 for one it can't read (`record_ready`); on a
secret that isn't there, one log line and exit code 2, or exit code 3 for one it couldn't check;
otherwise the loop, until SIGTERM, and exit code 0.

From `sds-readiness` (`readiness_report`): a draft footprint file and a checklist, or a refusal; the
clone is only read (`clone`).

From its two commands that act as the record's owner (`as_the_owner`): the answer of the check of
the migrations on a copy of the record (`check_record_copy`), and the migrations and grants applied,
to a record that holds entries only once that check passed (`migrate_record`).

From its lane for Change Manager's credential (`credential_lane`): the credential placed again when
the instance refuses what Change Manager holds, as after the hosting replaced its container, and one
alert for each way it isn't known to work, open until Change Manager's check passes.

From its lane for the record's own backup (`record_backup_lane`): one ask of the landlord each
night, made again the same night until it's stored; an entry in the record for each good night; and
one alert for a missed night, open until a backup is stored.

From its work alarm, for each work and condition: alerted, nothing to raise, couldn't check, or
couldn't send. Work past its limit, refused, stopped, or that came to the Warden, is sent as one
firing alert. The alarm never resolves an alert: how alerts are set up isn't settled. The Warden's
stop doesn't silence an alert, because an alarm reports and doesn't act.

From its web application, which doesn't start a server or listen: whether the process is live and
which build it runs; whether the record is ready and the runner's passes finish, or not, or couldn't
be checked; whether alerts arrive, the same way; and one JSON
error shape, with a fresh request id, for every error. An exception no handler answers is a 500,
one log line, and one firing alert, named by its type alone. That alarm also only fires.

From the client's paths, read the record, add an answer, and add a request: a credential that
doesn't open them is refused (403) before the token or the body is read. Otherwise the answer is the
path's: stored (200), refused (400, naming the refusal), or couldn't check (503). A read gives (200)
one JSON object, and reads only that: a page of the client's works, newest first, each by its name,
its member, and the person it waits for, with every work that waits, those that couldn't be read, by
name and why, each member with an onboarding proposed, and the exposed credentials SDS can't rotate;
one work, with its entries as the record's rows, where it stands, and its proposal versions, with
whether the client may answer each now; one onboarding, with its content, its fingerprint, and the
client's answer or none; or, for each onboarded member, its directives, its version limits, and its
switched-off house rules (for the Warden, each house rule that can be switched, with its last
switch), or that they couldn't be read. An answer to an onboarding is stored as the
client's, tied to the fingerprint of the onboarding proposed last, or refused. The client's change
to a directive or a version limit is stored as the client's, or refused, as when it was made on a
page that's out of date, and so is the Warden's switch of house rule 4 or 5 for a member, as the
Warden's. A refused token reads neither the members nor the record. No reply or log
line holds either secret, a reason, or what arrived.
"""
