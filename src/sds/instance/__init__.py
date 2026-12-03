"""The instance.

Takes in:
The settings that each area declares, the path of a configuration file, and the settings that the
record says. For its work alarm: the work to check, the time, the latest step of any of that work,
the orchestrator, an alert sender, and the caller's key and severity for each work and condition.
For its web application: the build it runs (or None when that's unknown), an engine that opens the
record's database as the running part, an alert sender, and the caller's key and severity for a
server error, from the route template and the exception's type name.

Gives out:
The kinds a setting can be: a whole number, one that can be none, choices, a switch, a secret's
name, an https address, and a name of listed characters. Every declared setting, checked, or a
refusal that names each bad one. It also gives out whether the settings in use differ from the
record: passed, failed, or couldn't check.

From its work alarm, for each work and condition: alerted, nothing to raise, couldn't check, or
couldn't send. Work past its limit, refused, stopped, or that came to the Warden, is sent as one
firing alert. The alarm never resolves an alert: knowing what's open needs a place to remember it,
which isn't settled. The Warden's stop doesn't silence an alert, because an alarm reports and
doesn't act.

From its web application, which doesn't start a server or listen: whether the process is live and
which build it runs; whether the record is ready, not ready, or couldn't be checked; and one JSON
error shape, with a fresh request id, for every error. An exception no handler answers is a 500,
one log line, and one firing alert, named by its type alone. That alarm also only fires.
"""
