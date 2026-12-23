Outcome: done

# The instance and the landlord have no public address

## What I built
- **One private host for each caller.** `sds.identity_and_secrets.private_hosts` names the two, the client's instance and the landlord, and fixes the port of each. The outbound guard takes at most one, sends to that exact name over plain HTTP, and refuses another name, a look-alike, and any port. Every other host still needs a public DNS name and goes over HTTPS. The time limit and body caps hold for both. Plain HTTP connects only to a host on the process's own networks: an address past a gateway is refused with nothing sent.
- **Settings checked at start.** Change Manager's `instance_address` and the instance's `landlord_host` are container names now (new kind `PrivateName`).
- **The landlord** creates an app only at its client's app names, and a Change Manager only at its client's Change Manager names. No setting can list an instance's or the landlord's name.
- **The kit and runbook.** Neither has a domain. `networks.sh` makes `sds-landlord`, a network with no way out, and fails if anything but one landlord and instances, each running its own image, is on it. The compose file, examples, host entries, and both runbook pages match.
- **Carried tests**, in `tests/landlord/isolation/` and `tests/record/time_limit/`. They showed no fault.

## Checks
- The fault was at main: two temporary tests failed there, one for a Change Manager created at the instance's domain, one for `instance_address` refusing a container name.
- `make check`: `all checks: passed`, 20,816 tests passed. It ran on the final code; the checks that read documents ran again once this report was added.
- `shellcheck` on `networks.sh`: clean.
- `/code-review`: five findings. Four fixed: where plain HTTP may connect, a landlord check for its way out, the client name's length, and a control for the runbook's rule 19 check. The fifth is the first concern.
- `code-standards risk`: high-risk, so the vendor review ran twice, with Claude and Codex (agy off by configuration). Codex's findings on network membership by name alone, on addresses outside the process's networks, and on the runbook not comparing commits are fixed. The last is a runbook edit made after the second run. Two findings stay, as the first two concerns.

## Concerns
- Instances of different clients share `sds-landlord`, as the handoff asks, so one can connect to another's port 8000 there. The credential check is what stands between them, and the health routes have none. One landlord network for each client would end that.
- Plain HTTP doesn't prove who answered. If a wrong name lookup gave another container on the same network, that container would get the credential. Codex rates this high and suggests TLS with an internal certificate authority. The handoff asks for plain HTTP, so I left it for HQ to decide.
- An instance joins `sds-landlord` by hand after each deploy (N1 in the runbook), until the landlord creates instances. Until it's run, asks to the landlord are couldn't check.
- Coolify's and Docker's behaviour here comes from reading Coolify 4.7.11's source. Nothing ran on a server.
- Existing settings need the new shapes: `instance_address`, `landlord_host`, and `SDS_LANDLORD_CLIENT_NAMES`. `SDS_LANDLORD_PORT` is gone.
- When connecting to the database times out, the wait ends at the limit, but the driver's socket closes only when Python frees it.

## My calls
- Ports are fixed in code, so no setting picks one and `SDS_LANDLORD_PORT` had no use left.
- `instance_address` keeps its name, so only its value changes.
- The names setting is `change_manager` and `apps` for each client, so an instance's or the landlord's name has no place in it.
- A Change Manager gets no host entries: it calls nothing through the proxy (rule 26).
- The instance stays a Coolify application with a fixed container name: a service gets a network of its own, outside the firewall's range.
- The compose file gives `external` as a default value, which keeps Coolify's proxy off `sds-landlord`.
- The runbook checks both from inside their containers; `verify.py` reads public addresses only.

## Rules followed
- 5, 6, 9, 10, 27, 36: don't apply; no stage, acceptance, candidate, or rollback changed.
- 11, 28: don't apply; nothing written to the record changed.
- 12: each instance still holds only its own landlord credential.
- 14: the two hosts are settings; the code is the same for every instance.
- 15: the runbook's steps and `networks.sh` are safe to run again; N1 is by hand (concerns).
- 18: the landlord refuses a domain that isn't the client's own for that kind.
- 19: no route, label, or domain for the instance, tested over the kit and runbook.
- 20: a bad container name refuses the start and names the setting.
- 21: plain HTTP has the same limit on the whole request; the carried tests pass.
- 23: credentials travel as before, never in a URL, a log, or the record.
- 25: a create still acts only on what its ask names.
- 26: each process can reach one private host; a Change Manager gets no host entries.
- 30: replies from both hosts are checked as before, redirects refused.
- 32: a setting names one private host and can't add another, a port, or plain HTTP elsewhere.
- 33: images stay pinned.
- 35: the stop is untouched.
- Build qualities 1 to 8: one home for the names and ports, three answers from the script, dead settings removed, documents updated, and tests for each behaviour.

## Standards followed
- Code Brain 3: logs are still JSON on stdout. 4: nothing is swallowed silently. 5: no secret is logged.
- Infra Brain 212: every public domain is HTTPS; these two have none. 2, 591 to 593: no secret in a tracked file (the secrets check passed). 3: no `:latest`.
- `STANDARDS.md` and `CLAUDE.md`: followed, with no new suppression comment and no disagreement with a rule.
