#!/bin/bash
# D-161's one standing firewall rule on the dev server: refuse new connections from the reserved
# client range to the server's own addresses, on every port and every protocol. Run as root on the
# server:
#
#   bash firewall.sh <reserved range, such as 10.240.0.0/16>
#
# It checks for the rule first and changes nothing when the rule is in place. Otherwise it puts the
# rule first in INPUT, where traffic to the server's own addresses goes, and checks again. Traffic
# between containers, such as to the proxy at its address on their own network, goes through
# FORWARD, so the rule doesn't touch it. The rule isn't kept across a reboot: run this again after
# one, and the landlord's probe refuses every new launch network until it is (fails closed).
#
# Each line it prints is one JSON object. Exit 0 is passed (the rule is in place), 1 failed, and 3
# couldn't check, as `make check` gives them.

set -u

COMMENT="sds-d161"
CIDR='^((25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\.){3}(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])/([0-9]|[12][0-9]|3[0-2])$'

answer() { # <range> <changed> <answer> [reason]
  printf '{"step": "firewall", "range": "%s", "changed": %s, "answer": "%s"' "$1" "$2" "$3"
  if [ $# -gt 3 ]; then printf ', "reason": "%s"' "$4"; fi
  printf '}\n'
}

range="${1:-}"
if [[ $# -ne 1 || ! "$range" =~ $CIDR ]]; then
  answer "" false "couldn't check" "give one IPv4 range, such as 10.240.0.0/16"
  exit 3
fi
if ! command -v iptables > /dev/null; then
  answer "$range" false "couldn't check" "iptables isn't on this server's PATH"
  exit 3
fi

rule=(-s "$range" -m addrtype --dst-type LOCAL -m conntrack --ctstate NEW
  -m comment --comment "$COMMENT" -j REJECT)

# -C exits 0 when the rule is there and 1 when it isn't; anything else is iptables' own error.
iptables -w -C INPUT "${rule[@]}"
case $? in
  0) answer "$range" false "passed"; exit 0 ;;
  1) ;;
  *) answer "$range" false "couldn't check" "iptables couldn't read INPUT"; exit 3 ;;
esac

if ! iptables -w -I INPUT 1 "${rule[@]}"; then
  answer "$range" false "failed" "iptables refused the rule"
  exit 1
fi
if iptables -w -C INPUT "${rule[@]}"; then
  answer "$range" true "passed"
  exit 0
fi
answer "$range" true "failed" "the rule isn't in INPUT after it was put there"
exit 1
