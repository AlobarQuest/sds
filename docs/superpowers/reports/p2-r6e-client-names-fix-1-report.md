Outcome: done

# R6e fix 1: host entries by network and client (replaces #253)

## What I built

- Merged W-618's `hq/p2-r6e-client-names-2` (a merge, its report kept as `p2-r6e-client-names-cont-report.md`), then fixed HQ's finding.
- `SDS_LANDLORD_CLIENT_NAMES` is now one JSON object: `landlord` (the landlord's name) and, per client, `instance` (its instance's and Change Manager's names) and `apps` (its members' apps' names). `client_names.read_client_names` checks it at start. If any name is not a host (an empty entry is not a host) or appears twice anywhere in the setting, the start is refused and the log names `SDS_LANDLORD_CLIENT_NAMES`.
- Which names a container gets depends on the network it joins and its client (`create_asks._called`):
  - Apps network: its own client's `apps` names only.
  - Instance network: the landlord's name plus its own client's `instance` and `apps` names.
  - Database: no names.
  - Because no name appears twice, a container on the apps network can never get the landlord's, an instance's, a Change Manager's, or another client's name.
- `SDS_LANDLORD_PROXY` replaces the `PROXY` constant. It defaults to `coolify-proxy` and must be a lowercase DNS label.
- When there are no names, `host_entries` reads nothing from Docker.
- Runbook: gap 8 and H1 now give the entries for each network. H1's reach check now runs on `sds-devtest-instance`, not the apps network. It adds a check that the member's app holds only `member.dev.alobar.net`. The settings table and the example env have the new shape.

## Checks

- New tests:
  - `tests/landlord/creates/test_rule_19.py`: an apps container gets no landlord, instance, or Change Manager name.
  - `tests/landlord/test_rule_20.py`: an empty entry or a name given twice refuses the start and names the setting.
  - `test_client_names.py`:
    - an instance container gets its names;
    - an apps container gets its own client's apps' names only;
    - client-b's containers get none of client-a's names;
    - a database gets no names;
    - an unreadable address gives 503 and creates nothing.
  - `test_settings.py`: the setting's shapes, and the proxy's default.
- `pytest tests/landlord tests/end_to_end` (local DB `sds_test_hq_w_620`): all passed (642 landlord, 2 end-to-end).
- `make check` locally: lint, format, and types passed. Areas, words, secrets, secret files, pins, image pins, and exception text passed (run one by one through `own_checks`). Locally, the whole `make check` run was stopped by SIGTERM (exit 144) during tests, twice. So the full test suite ran detached: 17,991 passed. 19 failed and 1,190 errored, all in `tests/record` and `tests/instance` (the migrate and health tests). Each is the local Postgres refusing a password login (`fe_sendauth: no password supplied`), the same failure earlier reports record. None is in `tests/landlord`. CI's `make check` on #256 passed (12m9s), as did the three image builds.
- `code-standards risk`: `normal`. `/code-review` (low): no findings.

## Concerns

- When the proxy restarts, its address can go stale; W-618 raised this and it still stands. The runbook covers it by hand. No code checks it.
- I don't know whether a member's app needs its own client's apps' names. I gave them, since D-155 allows reach within one client. If it doesn't need them, leave a client's `apps` list empty (allowed).
- A client the setting doesn't list gets only the landlord's name on its instance network, and nothing on its apps network.

## My calls

- One JSON setting, not a file. It is read once at start, so rule 20 refuses it at start. Clients are DNS labels, so they can't be env-var suffixes.
- Names are grouped by the network their hosts are on, not by the network that calls them. This lets the code, not the config, guarantee the apps-network rule, and makes "a name given twice" mean one thing.
- An empty list is allowed. An empty entry (a name) is refused.
- The proxy name is a setting with a default, `SDS_LANDLORD_PROXY` (HQ's "if it fits").

## Rules followed

- 5: no flow change.
- 6: not applicable; no stage record.
- 21: a create asked again answers from the journal; the address is read again at each new create.
- 25: the read touches only the proxy on the asking client's own network; nothing is deleted.
- 30: the address comes from Docker, checked as IPv4, never from the ask. The setting is checked whole at start.
- 9, 10, 27, 36: not applicable; no Verify or Release change.
- 11, 28: not applicable; no record entries.
- 18: entries come from the landlord's own setting for the asking client only.
- 19: an apps-network container never gets the landlord's, instance's, or Change Manager's name (test_rule_19).
- 23: no secret involved.
- 26: each container gets only its own network's and client's names.
- 14: a setting every landlord has; no per-instance code.
- 15: H1 gives exact commands for each network.
- 33: no new image.
- 35: not affected.
- 20 (from HQ's fix text): a bad names setting refuses the start and names it (test_rule_20).
- 32 (from the original handoff's HQ calls): the setting only narrows which names a container gets.
- Build quality 2: an unreadable address is couldn't check. Quality 1: the proxy's name has one home, a setting.

## Standards followed

- Code Brain 5: no secret logged; the refusal names only the setting.
- Code Brain 4: no new swallow.
- Code Brain 3: JSON logging unchanged.
- Infra Brain 2, 591-593: no secrets or tokens committed.
- Infra Brain 3: no `:latest`; the check image stays pinned by digest.
- Infra Brain 211: the PR targets `main`.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: Ruff and Pyright pass; tests prove behavior.
- Secrets quickstart: no secret handled.
