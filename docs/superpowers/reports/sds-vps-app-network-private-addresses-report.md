Outcome: done

# A member's app reaches only what a launch reaches

## What it does now

- **`firewall.sh`** takes the apps' subnet and the link-local range as its third and fourth ranges. It refuses link-local addresses to the whole reserved range, and every private and shared range to the launches and to the apps' subnet.
- **The exception** for the apps' own subnet is inside each rule for the apps (`-m iprange ! --dst-range <first>-<last>`). No rule allows anything, so order and reruns don't matter, and nothing opens to another subnet or to the server's own addresses. An apps' subnet outside the reserved range is couldn't check, and changes nothing.
- **An earlier set of rules** is replaced by a rerun: new ones in first, then the one the wider rule replaces is taken out. The kit writes the boot service before the script, so a restart between the two never gives the new script the earlier ranges.
- **`kit_dns.py`**, a new step, `clients' DNS`, before the firewall, and in `kit.py --check`: it stops with a person's step when a client's container would ask a DNS server that the rules refuse.
- **`verify.py --firewall`** covers the new rules with no change to its code: it runs the installed script's `--check` on the boot service's ranges. New tests run the real script through it with a rule missing.
- **Docs:** `server-run.md` (the rules, DNS, bringing a running server to them, testing from each network), `server.example.toml`, `dev-coolify-run.md`, `proofs.md`.

## Checks

- `make check`: `all checks: passed`, exit 0; 23,876 tests collected, 23,876 passed, 0 recorded failures. Only this report's text changed after it, and the words and secrets checks were run again on that.
- Real `iptables` 1.8.11, legacy and nft, in a user and network namespace without root, with `br_netfilter` on. App to database: connects. App to link-local, to a private address, to the server, to the instance's network: refused. App to a public address: connects. Instance to link-local: refused; to a private and a public address: connects. With no rules every one connected, and a plain drop with no exception cut the database off. The earlier script's rules were replaced, and a second run changed nothing.
- `/code-review`: one finding, not taken. It said that Docker before 28 asks systemd's own list of servers; Docker's source reads `/etc/resolv.conf` for a user-defined network. The risk check answered `normal`.
- Not run: a real server, Docker, or systemd.

## DNS: what Docker does

Docker's documentation: a container on a user-defined network asks Docker's own DNS server, which forwards to the servers the host is configured with; one given by `--dns` is asked from the container's network. Docker's source, for what the documentation leaves out: servers in `daemon.json`'s `dns` are asked from the container's network too. Those in `/etc/resolv.conf` are asked from the host since version 28, and before that from the container's network unless they're loopback. So these rules can cut an app off from a private server, and the instance from a link-local one. The kit now stops before that. Giving each app `--dns` wouldn't be enough: Coolify's deploy helper runs on the app's network too.

## Concerns

- **Before a running server is moved:** read its Docker version and `dns` first. If the kit stops at `clients' DNS`, the fix restarts Docker, and with it every container there. Another tenant's names may need the private server.
- The DNS check doesn't see `--dns` on Docker's own command line, or on one container.
- **What needs a private address today.** Nothing SDS makes: the landlord calls Coolify from its own service's network, outside the reserved range, and onboarding puts a member's database on the apps' network. A person-made app with a database or service on a provider's private network, or on an overlay network in `100.64.0.0/10`, would lose it.
- The rules match a container by its address on the client's network. An app that a person also puts on another Docker network isn't held on that one.
- Code Brain and Infra Brain rules cover nothing about a host firewall or DNS.

## Your question: the scheduled probe

It shouldn't cover the apps' network: that puts a probe container among a client's apps every four minutes. `verify.py --firewall` checks those rules, and `server-run.md` gives a test by hand.

## Calls

- `iprange` in each rule, not an earlier accept rule or a chain: it's the one form with no order to keep.
- The launches' own link-local rule goes, since the wider one holds it.
- The kit stops on DNS and doesn't change Docker's settings: they're the whole server's.
- The DNS check goes by Docker's version, so a healthy server on 28 or later isn't stopped.

## Rules followed

- 5, 6, 11, 28, 35: no stage, record entry, or stop is touched.
- 14, 15: the same rules on every server, from its settings, by the kit.
- 18, 23: no credential is read, passed, or printed.
- 19: an app is refused the instance's network by address too.
- 20: a missing or malformed `apps_subnet`, or one outside the range, is refused by name (tests in `test_rule_20.py`).
- 21: a second run changes nothing; a stopped one goes on from there.
- 26: apps lose access they don't need.
- 30: Docker's settings and version are checked before use; unreadable is couldn't check.
- 32: no setting widens what the rules allow beyond the apps' own subnet, which must be in the reserved range.
- 33: no image is named or added.

## Standards followed

- Code Brain 3: the script and the kit still print one JSON object a line.
- Code Brain 4: each caught error becomes couldn't check with its reason, and says so in a comment.
- Code Brain 5: nothing secret is printed; a DNS server's address is.
- Infra Brain 3: no image is named.
- No suppression comment is added.
