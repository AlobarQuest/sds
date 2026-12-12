# Question 2: p2-s4-health-read (W-525)

Everything in the handoff and HQ's first answer is built and committed on `hq/p2-s4-health-read`, at
`013af5e` and the commit after it. Lint and format pass. My tests and a full-suite comparison with the base
show no new failure. No PR is open yet. The vendor review (Claude and Codex) found one more case where the
guard raises instead of giving back a status. The handoff says to stop and ask about that case.

## A reply whose body runs past the sender's limit

The real sender (`src/sds/identity_and_secrets/https_sender.py`) reads at most `LARGEST_BODY` bytes, which is
16 MiB, of every reply's body. Past that, it raises `BodyTooLarge` instead of returning a `Reply`, even though
the status line has already arrived. The guard catches any non-`OSError` from the sender and raises
`NoAnswer("the request got no answer: BodyTooLarge")`, and it doesn't try again. So the health read never sees
the status, and gives **couldn't check**:

- a 200 with a body over 16 MiB gives couldn't check, not passed;
- a 500 with a body over 16 MiB gives couldn't check, not failed.

I reproduced both through the real `HttpsSender`, with an opener handler standing in for the network, as
`tests/identity_and_secrets/test_https_sender.py` does. Both read `HealthAnswer(COULDNT_CHECK, reason='the
request got no answer: BodyTooLarge')`. Right now `tests/modules/health/test_rule_30.py` holds this as
couldn't check, in the same way `running_commit` does.

Couldn't check is never passed and never failed, so nothing unsafe follows: the caller asks again, then the
Warden gets an alert. But the health read is meant to judge the status alone, and here a body it never reads
changes the answer.

Which do you want?

- **(a)** Keep it as couldn't check. Change nothing outside the allowed files. I'd note in the report, as a
  concern for a later piece, that an app with an oversized health body is always couldn't check.
  **This is my recommendation for this piece.** It's the smallest change. A health reply over 16 MiB is very
  unlikely. And the answer stays on the safe side.
- **(b)** Give the status back. `BodyTooLarge` would hold the reply's `status` as an int field. The guard would
  raise a `NoAnswer` subclass, for example `BodyTooLargeReply`, that holds the status and keeps today's reason
  text, so every existing `NoAnswer` catcher is unchanged. The health reader would catch it before `NoAnswer`
  and answer by status, as it does for `Redirected`. This touches `https_sender.py`, its test, `outbound.py`,
  and its test.
