"""The instance.

Takes in:
The settings that each area declares, the path of a configuration file, and the settings that the
record says. For its own start read: the path of the instance's configuration file. For its work
alarm: the work to check, the time, the latest step of any of that work, the orchestrator, an alert
sender, and the caller's key and severity for each work and condition.
For its web application: the build it runs (or None when that's unknown), an engine that opens the
record's database as the running part, an alert sender, and the caller's key and severity for a
server error, from the route template and the exception's type name. For the client's paths, which
Change Manager calls: a login token checker, Change Manager's credential check, the record, the
client's members (a portfolio, or unread), and a clock. The record both adds entries and lists
every work it holds. Each call to a path brings Change Manager's credential and the client's login
token in headers, and an answer's or a request's fields as a JSON body; a read brings no body.

Gives out:
The kinds a setting can be: a whole number, one that can be none, choices, a switch, a secret's
name, an https address, and a name of listed characters. Every declared setting, checked, or a
refusal that names each bad one. From its own start read: the instance's settings (the size limit,
the login settings, and the Bitwarden adapter's), checked one at a time and, when each passes,
checked for the pairs that must differ; or one refusal that names each bad setting, or each pair
that doesn't differ. It also gives out whether the settings in use differ from the record: passed,
failed, or couldn't check.

From its work alarm, for each work and condition: alerted, nothing to raise, couldn't check, or
couldn't send. Work past its limit, refused, stopped, or that came to the Warden, is sent as one
firing alert. The alarm never resolves an alert: knowing what's open needs a place to remember it,
which isn't settled. The Warden's stop doesn't silence an alert, because an alarm reports and
doesn't act.

From its web application, which doesn't start a server or listen: whether the process is live and
which build it runs; whether the record is ready, not ready, or couldn't be checked; and one JSON
error shape, with a fresh request id, for every error. An exception no handler answers is a 500,
one log line, and one firing alert, named by its type alone. That alarm also only fires.

From the client's paths, read the record, add an answer, and add a request: a credential that
doesn't open them is refused (403) before the token or the body is read. Otherwise the answer is the
path's: stored (200), refused (400, naming the refusal), or couldn't check (503). A read gives the
client's works (200) as one JSON object, each with its member, its entries as the record's rows,
where it stands, and its proposal versions, with whether the client may answer each now; and the
works that couldn't be read, by name and why. A refused token reads neither the members nor the
record. No reply or log line holds either secret, a reason, or what arrived.
"""
