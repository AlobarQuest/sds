# An exposed secret

What the Warden does when a secret an instance uses may have been seen by someone who shouldn't have it,
and what SDS does next for each secret.

## Report it

One command, in the instance's container, on its server. Give the secret's **name** from
[the table below](#what-happens-next), and never its value:

```sh
docker exec <client>-instance /app/.venv/bin/sds-report-exposure \
  --settings /etc/sds/settings.toml --secret <name> --by "<the Warden's name>"
```

For a secret of the client's own that one member uses, add `--member <the member's name>`.

It ends in one JSON line. `response` says what started, and `work` is the name it has in the record:

| Exit | What it means | What to do |
|---|---|---|
| 0 | The exposure is on the record, also when the line has a `waits`, which says what its rotation waits for. `response` is `SDS rotates it`, or `SDS can't rotate it, so the Warden and the client are told until it's marked rotated in Change Manager` | [What happens next](#what-happens-next) |
| 2 | Refused, and nothing was recorded: `reason` says why. Nothing you gave is repeated, in case it was a value | Give the name as the table does, and the command as it is above |
| 3 | Couldn't check, and nothing is known to be recorded: `reason` says why | Run it again. It adds nothing that's there already |

- **Reported again** while its notice is open, or its rotation for an exposure hasn't reached its switch, a secret
  finds that one, and nothing more starts.
- **While another rotation of the secret is open,** such as one for its age, or one for an exposure that may have
  switched already, the report is a rotation of its own. It touches nothing until the open one has ended, and then
  rotates the secret again, by itself. `waits` names the open one, and so do the alerts. If that one is stuck,
  [retry it or close it](#a-rotation-thats-stuck): the exposed value may work until you do.
- **With the Warden's stop set,** the report is recorded. A notice is still raised to the Warden and the client. A
  rotation doesn't start until the stop is cleared, and the line's `waits` says so: the Warden gets an alert that
  the secret is exposed, and the client sees the work in Change Manager. Clear it as
  [The Warden's stop](server-run.md#the-wardens-stop) says.

If the instance doesn't run, or can't open its record, rotate the secret by hand first, and report it once the
instance is back.

## What happens next

| Name | What it is | What SDS does |
|---|---|---|
| `change_manager_credential` | What Change Manager calls the instance with | Rotates it at once |
| `record_password` | The password of the instance's own role in its record | Rotates it at once, through the landlord |
| `change_manager_credential_kept`, `record_password_kept` | The old value a rotation keeps until it ends | Rotates the secret it's a copy of |
| `model_secret` | The client's model key | Tells the client and the Warden |
| `alert_hub_token` | The instance's alert-hub token | Tells the Warden and the client |
| `bitwarden_token` | The instance's Bitwarden access token | Tells the Warden and the client |
| `landlord_credential` | What the instance asks the landlord with | Tells the Warden and the client |

**A rotation** is a work of its own, on the client's list in Change Manager as `your instance of SDS`, and on the
Warden's as `the client's instance of SDS`, newest work first. Its page says what was done, to which secret, by its
name, and when. It shows no ID of a secret in Bitwarden, and no fingerprint of a value: those have `(not shown)` in
their place, or are left out, and only the record keeps them. The Warden gets an alert, `A secret SDS rotates is
exposed`, at once, and again every `alert_again_after` until the rotation ends. It makes a new value, checks it,
switches to it, and checks that the new value works and the old one is refused. If a check fails it puts the old
value back, and tries again. One that's interrupted goes on by itself after a restart. One that's stuck is raised as
an alert: the exposed value may still work, so look at it at once, as below.

### A rotation that's stuck

The alert names the work. The Warden's view in Change Manager lists it first, under `Work waiting for a person`, on
every page of its list, and its record there says why. Mend the cause first. A
retry goes on with the same rotation, and a close ends it, so that one that waits for it starts. The work's page in the
Warden's view has a form for each, with a box to confirm it. If neither helps, change the secret by hand while the
exposed value still works. When the page says that a temporary secret is kept, it's in SDS's own project for the client
in Bitwarden, under a name that starts with `sds-temporary-` and the secret's name.

A password that's changed closes no connection that's already open. If someone may be connected to the record with
the old one, restart the record's database once the rotation has finished.

**A notice** is raised to the Warden as an alert, and shown to the client in Change Manager, at once and then at
each `exposure_raised_again_every`, a day at most, until the client marks it rotated there. SDS can't see that it
was. Each telling is an alert of its own in alert-hub, so the Warden hears of each one, and closes each one there: SDS
resolves none of them, also once the secret is marked. For the client's own secret, the settings can leave the
Warden out; for the other three they can't. For those, the Warden rotates it as below, and then tells the client to
mark it.

## Rotating every client's at once

When more than one client's secrets may have been seen, or to renew them all, one command on the server rotates the
ones SDS can, for each client in turn: [Rotating every client's secrets](server-run.md#rotating-every-clients-secrets).
It doesn't tell a client that a secret is exposed, so report an exposure as above as well.

## Rotating the ones only the Warden can

Each value is made and typed by a person, and never goes on a command line, into a file in a repository, or into a
message. The old one is revoked last, but at once.

- **`alert_hub_token`.** Make a new token in alert-hub, put it in the same Bitwarden secret, so that its ID stays,
  and revoke the old one. The instance reads it at its next alert.
- **`bitwarden_token`.** Make a new access token for the client's machine account in Bitwarden, and put it in the
  secret the server's settings file names. Remove the file from the instance's container, and run
  [the kit](server-run.md), which places the new one. Then revoke the old token:

  ```sh
  docker exec --user 0 <client>-instance rm /run/sds/bitwarden-token
  .venv/bin/python deploy/server/kit.py <settings file>
  ```

- **`landlord_credential`.** Have the landlord make a new one. It keeps when, and the old one is refused from then on. The kit then
  makes the one the instance uses, places it, and removes the first:

  ```sh
  docker exec <landlord> /app/.venv/bin/python -m sds.landlord.issue_credential \
    --hashes /var/lib/sds-landlord/hashes.json --client <client> \
    --to /var/lib/sds-landlord/<client>-credential
  .venv/bin/python deploy/server/kit.py <settings file>
  ```

  The put-back pass doesn't do this: it leaves [a credential the landlord doesn't
  know](server-run.md#the-instances-landlord-credential), and says so until the kit has run.
- **`model_secret`** is the client's: they make a new key at their model's vendor, put it in the same Bitwarden
  secret, and revoke the old one.

## A secret that's only old

The instance reads when each secret last changed every `rotation_lane_every`, and its limit is `rotation_age`. The
landlord watches its own credentials, one for each client, with `SDS_LANDLORD_CREDENTIAL_AGE_DAYS` as the limit. Both
are 90 days, and a setting can only shorten the landlord's:

| Name | Past its age | Its age can't be read |
|---|---|---|
| `change_manager_credential`, `record_password` | Rotated, and an alert to the Warden | An alert to the Warden |
| `alert_hub_token` | An alert to the Warden | An alert to the Warden |
| `model_secret` | An alert to the Warden | An alert to the Warden |
| `landlord_credential` | An alert to the Warden, from the landlord | An alert to the Warden, from the landlord |
| `bitwarden_token` | **Not watched.** The Warden makes it, and SDS can't read when. Write the date down when you make one, and rotate it by hand in that time | |

An age that couldn't be read is never taken as a young one, and holds back no other secret's.

**The landlord's alert** is [its heartbeat's](server-run.md#the-landlords-health-and-heartbeat): it reports a failure
for a credential past its age, and sends nothing for one whose time it doesn't know, which alerts too. So it needs the
heartbeat's address. `/health/ready` gives `credential_ages`, and the landlord's log names the client. The landlord
stays ready, and answers every ask. **A credential made before the landlord kept these times has no known time,** so
the alert opens when this release's landlord starts. Until it's resolved, the same heartbeat can't tell you of
another fault. For each client the log names, make a new credential,
[as above](#rotating-the-ones-only-the-warden-can). The next heartbeat resolves the alert.
