"""The process that Bitwarden's SDK runs in, started by `stoppable.StoppableSdk` (rules 21, 23).

The SDK has no time limit and holds Python's lock for a whole call, so it runs here, where the
process that asks can kill it. Everything passes over standard input and output, one JSON string to
a line: first the SDK's settings, then a command for each call, and back the SDK's reply to each.
A command can hold the access token or a secret's value, and a reply a value, so neither is logged,
printed, or put in an argument or the environment. The process ends when its input does.
"""

import json
import os
import sys

from bitwarden_sdk import BitwardenClient, ClientSettings


def main() -> None:
    # The replies go to a copy of standard output, and standard output to standard error, which
    # goes nowhere, so nothing the SDK prints is taken for a reply.
    replies = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)
    settings = ClientSettings.from_dict(json.loads(json.loads(sys.stdin.readline())))
    client = BitwardenClient(settings).inner
    for line in sys.stdin:
        print(json.dumps(client.run_command(json.loads(line))), file=replies, flush=True)


if __name__ == "__main__":
    main()
