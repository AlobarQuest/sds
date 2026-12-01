"""The instance.

Takes in:
The settings that each area declares, the path of a configuration file, and the settings that the
record says. For its work alarm: the work to check, the time, the latest step of any of that work,
the orchestrator, an alert sender, and the caller's key and severity for each work and condition.

Gives out:
Every declared setting, checked, or a refusal that names each bad one. It also gives out whether the
settings in use differ from the record: passed, failed, or couldn't check.

From its work alarm, for each work and condition: alerted, nothing to raise, couldn't check, or
couldn't send. Work past its limit, or refused or stopped, is sent as one firing alert. The alarm
never resolves an alert: knowing what's open needs a place to remember it, which isn't settled. The
Warden's stop doesn't silence an alert, because an alarm reports and doesn't act.
"""
