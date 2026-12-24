Outcome: done

# The landlord's probe shows that the firewall's rules are in place

This holds the whole change: a member's app reaches public addresses and its own network alone ([first report](sds-vps-app-network-private-addresses-report.md)), and the order the rules go in.

## What it does now

- **`firewall.sh` puts the link-local rule in last.** On a server with no rules yet, or after a restart, a passing probe of a link-local address means that the script got through every other rule.
- **A rule that iptables refuses stops the script** with failed, before it tries a later one. The next run goes on from there. A read that errors is couldn't check, before any change.
- **`server-run.md`** says by `private_address` what a passing probe shows and what it doesn't. The comments in `firewall.sh`, `kit_networks.py`, and `launch_network.py` say the same.
- The rules, their ranges, and the kit's DNS check are as they were in the first report.

## What the probe shows during an upgrade from the rules on `main`

With a link-local `private_address`:

| Step | Rules in place | Probe |
|---|---|---|
| Before | The earlier set: the server's own addresses, and the launches' rules, a link-local one last | Passes; the launches' rules are whole |
| Each rule for the apps goes in | The earlier set, and some of the apps' | Passes, by the earlier link-local rule; the launches' rules are whole |
| The new link-local rule goes in | The earlier set and the whole new one | Passes |
| The launches' own link-local rule is taken out | The new set | Passes, by the new rule |

Nothing refused before is reachable at any step. If the script stops partway, the probe still passes, because the launches' rules are all there. It says nothing of the apps' rules: the kit's `firewall` step stops the run as failed, and `--check` fails. Taking the earlier link-local rule out first would show it in the probe, but would open those addresses.

## Checks

- `make check`: `all checks: passed`, exit 0; 23,893 tests collected, 23,893 passed, 0 recorded failures. A first run failed on its own test database, which allowed too few connections for tests in three parts, and on one test's time limit; a second was stopped for the same reason. The passing run had more connections, and the same code. Only this line changed after it, and the words check was run again.
- New tests, seen to fail on the earlier order first: the link-local rule is the last put in; each rule refused in turn stops the script there, leaves no link-local rule, and a later run finishes; an upgrade replayed change by change; an upgrade stopped at each new rule. The test that a second run changes nothing stands. No test is removed or weakened.
- `/code-review` (low): no findings. The risk check: `normal`.
- Not run: a real server, Docker, or systemd. The new order was tested with a fake `iptables`; the first report's run with a real one was on the earlier order, with the same rules.

## Concerns

- After an upgrade that stops partway, `systemctl is-active sds-firewall.service` can still say active from the earlier run. Go by the kit's answer or `verify.py --firewall`.
- If a launches' rule was taken out by hand before an upgrade, the link-local rule still stands, so the probe passes until the script puts the other back. `--check` finds it.
- With a private `private_address`, a passing probe shows the rule for that one range alone. A link-local one shows more, where it answers.
- The first report's concerns stand: read a server's DNS settings before it's moved to these rules.
- No standard given covers a host firewall. No rule disagrees with the repository's CLAUDE.md.

## Calls

- The order is the script's own list, with a comment, not a second list or a special case: one place holds it.
- The earlier link-local rule stays until the new set is whole: no gap comes before a clearer probe.

## Rules followed

- 5, 6, 11, 28, 35: no stage, record entry, or stop is touched.
- 14, 15: the same script and order on every server, run by the kit from its settings.
- 18, 23: no credential is read, passed, or printed.
- 19: an app is refused the instance's network by address too.
- 20: a missing or malformed `apps_subnet`, or one outside the reserved range, is refused by name.
- 21: a second run changes nothing, and one after a stop finishes the set.
- 26: an app and a launch reach only what they need.
- 30: the script's ranges, and Docker's settings and version, are checked before use.
- 32: no setting widens the rules beyond the apps' own subnet, which must be in the reserved range.
- 33: no image is named or added.

## Standards followed

- Code Brain 3: the script and the kit print one JSON object a line to stdout.
- Code Brain 4: no error is swallowed; each becomes failed or couldn't check, with its reason.
- Code Brain 5: nothing secret is printed.
- Infra Brain 3: no image is named.
- `STANDARDS.md`: existing patterns are followed; comments say why; the DNS check is a file of its own; tests check behavior and were seen to fail; no check is loosened.
- The repository's CLAUDE.md: code and tests sit in their areas; checks return the three answers and are compared with `is`; no suppression comment, word exception, recorded failure, or configuration change; the documents say what the code does.

Outcome: done
