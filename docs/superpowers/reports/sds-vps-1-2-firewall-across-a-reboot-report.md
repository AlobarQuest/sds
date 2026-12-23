Outcome: done

# Client networks can't reach the server or private addresses, across a reboot

## What I built
- **The fault was still on `main`:** the kit's rule sat in `INPUT`, and the boot service was enabled but never started.
- **The rules** (`firewall.sh`) are in `mangle PREROUTING`. The reserved range is refused the server's own addresses, published ports included. The launches' own part of it, `launch_subnet`, is also refused private, shared, link-local, and metadata addresses. An older rule of ours is taken out once the new ones are in, and a second run changes nothing.
- **The boot service** runs before Docker, retries until it works, never holds Docker back, and is active once the kit has run.
- **The probe** tries a host port, a published port, and a private address, before each launch and every 4 minutes. If one connects, or it couldn't check, no launch starts. The landlord's new `/health/ready` gives the last result and its age.
- **The proxy** has one fixed address on each client network, which Docker gives nothing else. The landlord puts a replaced proxy back within 30 seconds.
- **Public names on the same server:** the instance and Change Manager reach those in `served_here`, such as the login service's, through the proxy.
- **The kit** waits for the landlord to be ready, and its last line says when the Warden's stop holds and how to clear it.
- **`verify.py --firewall`** checks the installed script, the boot service, and the rules on the server.

## Checks
- `make check`, with `main` merged in: `all checks: passed`, 21,663 tests among them, before the commit that changes this line. Two runs before it were ended from outside partway, by what isn't known, and gave no answer.
- `firewall.sh` ran for real against a fake iptables; the probe's own code ran against local ports.
- `shellcheck` and `systemd-analyze verify` are clean.
- `/code-review`: 6 findings. 5 fixed; the sixth, a server an earlier kit set up, is in the runbook.
- `code-standards risk`: normal, so no vendor review.

## Concerns
- **Only a real server can show:** that the rules refuse both kinds of port on Docker 29.9.2; that they survive a reboot; that Docker's own network reaches a published port, which the probe's control needs; that Coolify's restart of the proxy is put right; and that a launch's DNS works.
- **Docker 29's documentation** lists its chains in `filter`, `nat`, and `raw`. It doesn't mention `mangle`, so it doesn't say Docker leaves it alone. Its nftables backend is off by default, and its page says a packet iptables drops stays dropped.
- **A server needs a private address, off the server, that answers.** Without one the probe couldn't check, and no launch starts.
- **A server an earlier kit set up must be undone first:** its networks keep no address back for the proxy.
- **CI's first run gave no answer:** pytest passed its limit of 1500 seconds. Passing runs that day took about 1,085 to 1,370, so a slow runner can pass it again. This change's tests add about 3 seconds; I left the limit alone.
- **Most tests came after the code they cover.** The firewall script's came first.

## My calls
- Launches get their own subnet, so one rule can hold them and not members' apps.
- A launch is refused the client's own private addresses too: D-164 says public addresses only.
- A launch asks public DNS servers, a new setting: its questions leave from its own network, which can't reach a private one.
- `served_here` is a list a person fills in, not worked out from DNS, so a second run never changes by a lookup.
- The kit refuses a private address of the server's own, which would prove nothing of the second rule.
- `/health/ready` gives the reason in the log only. A result over 12 minutes old is couldn't check.
- IPv6 is turned off on each network by name, so a Docker default can't add it.

## Rules followed
- 5, 6, 28, 34, 37: don't apply; no stage, record, check at Verify, or model budget changes.
- 11: doesn't apply; nothing here writes to the record.
- 18: the landlord alone moves the proxy, on the networks its own list gives.
- 21: every probe and command has a time limit, a failed pass is logged and tried again, and every step can run twice.
- 23: no secret is in a setting, a command, or a log line added here.
- 30: Docker's subnets, addresses, and exit codes are checked before use.
- 35: the kit never clears the stop; it says that it holds. Tested in `test_rule_35.py`.
- Build qualities: the refused ranges and the proxy's address each have one home (1); every check has three answers (2).

## Standards followed
- Code Brain 3: the script, kit, landlord, and `verify.py` print JSON lines on stdout.
- Code Brain 4: every caught error is logged or answered as couldn't check, with a comment.
- Code Brain 5: a log line holds a name and a reason, never Docker's text.
- Infra Brain 2, 591-593: no secret in a tracked file.
- Infra Brain 3: no image was added; the probe's is pinned by digest.
- Infra Brain 212: unchanged; the instance and the landlord still have no domain.
- STANDARDS.md: no new suppression comments.
