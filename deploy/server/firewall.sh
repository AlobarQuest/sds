#!/bin/bash
# The standing firewall rules on a server for its clients' networks. Run as root on the server:
#
#   bash firewall.sh [--check] <reserved range> <launches' range> <range a launch is refused>...
#
# - D-161: a new connection from the reserved range to any of the server's own addresses is dropped,
#   on every port and every protocol.
# - D-164: a new connection from the launches' range, which is inside the reserved one, to each range
#   given after it is dropped, so a launch reaches public addresses alone.
#
# They're in PREROUTING of the `mangle` table, which is read before Docker rewrites a published
# port's address in `nat`, so they cover the server's own ports and its published ones alike. INPUT
# never sees a published port's traffic. Traffic to a container at its own address, such as to the
# proxy on a client's network, isn't to one of the server's addresses, so the first rule leaves it.
#
# It looks first and changes nothing when the rules are in place. Otherwise it puts each missing rule
# first, then takes out each older rule of SDS's own, in INPUT or for another range, known by its
# comment, and looks again. `--check` only looks. The rules aren't kept across a reboot, so the kit's
# boot service, `sds-firewall.service`, runs this at each one.
#
# It prints one JSON object. Exit 0 is passed (the rules are in place, and no older one), 1 failed,
# and 3 couldn't check, as `make check` gives them.

set -u

COMMENT="sds-d161"
CIDR='^((25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\.){3}(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])/([0-9]|[12][0-9]|3[0-2])$'
FEWEST_RANGES=3

changed=false
reserved=""

finish() { # <exit code> <answer> [reason]
  printf '{"step": "firewall", "range": "%s", "changed": %s, "answer": "%s"' \
    "$reserved" "$changed" "$2"
  if [ $# -gt 2 ]; then printf ', "reason": "%s"' "$3"; fi
  printf '}\n'
  exit "$1"
}

look_only=false
if [ "${1:-}" = "--check" ]; then
  look_only=true
  shift
fi
if [ $# -lt "$FEWEST_RANGES" ]; then
  finish 3 "couldn't check" "give the reserved range, the launches', and each a launch is refused"
fi
for each in "$@"; do
  if [[ ! "$each" =~ $CIDR ]]; then
    finish 3 "couldn't check" "a range isn't an IPv4 one, such as 10.240.0.0/16"
  fi
done
reserved="$1"
launches="$2"
shift 2
if ! command -v iptables > /dev/null; then
  finish 3 "couldn't check" "iptables isn't on this server's PATH"
fi

# Each rule's words, as `iptables -S` prints them after the chain's name; no word holds a space.
ending="-m conntrack --ctstate NEW -m comment --comment $COMMENT -j DROP"
rules=("-s $reserved -m addrtype --dst-type LOCAL $ending")
for each in "$@"; do rules+=("-s $launches -d $each $ending"); done

is_in_place() { # <rule>
  local words
  read -ra words <<< "$1"
  # -C exits 0 when the rule is there and 1 when it isn't; anything else is iptables' own error.
  iptables -w -t mangle -C PREROUTING "${words[@]}" 2> /dev/null
  case $? in
    0) return 0 ;;
    1) return 1 ;;
    *) finish 3 "couldn't check" "iptables couldn't read PREROUTING" ;;
  esac
}

is_ours_now() { # <chain> <line>
  [ "$1" = PREROUTING ] || return 1
  case "$2" in *" -s $reserved "*"--dst-type LOCAL "*) return 0 ;; esac
  for each in "${refused[@]}"; do
    case "$2" in *" -s $launches "*"-d $each "*) return 0 ;; esac
  done
  return 1
}

find_older() { # <table> <chain>: adds each older rule of SDS's own there to `older`
  local listed line
  if ! listed=$(iptables -w -t "$1" -S "$2"); then
    finish 3 "couldn't check" "iptables couldn't list $2"
  fi
  while IFS= read -r line; do
    line="${line//\"/}"
    case "$line " in
      "-A $2 "*" --comment $COMMENT "*) is_ours_now "$2" "$line" || older+=("$1 ${line#-A }") ;;
    esac
  done <<< "$listed"
}

look() { # sets `missing` and `older`
  missing=()
  older=()
  for rule in "${rules[@]}"; do is_in_place "$rule" || missing+=("$rule"); done
  find_older mangle PREROUTING
  find_older filter INPUT
}

refused=("$@")
look
if ! $look_only; then
  for rule in "${missing[@]}"; do
    read -ra words <<< "$rule"
    iptables -w -t mangle -I PREROUTING 1 "${words[@]}" ||
      finish 1 "failed" "iptables refused a rule"
    changed=true
  done
  for rule in "${older[@]}"; do
    read -ra words <<< "$rule"
    iptables -w -t "${words[0]}" -D "${words[@]:1}" ||
      finish 1 "failed" "iptables couldn't take out an older rule"
    changed=true
  done
  if $changed; then look; fi
fi
if [ ${#missing[@]} -gt 0 ]; then finish 1 "failed" "a rule isn't in place"; fi
if [ ${#older[@]} -gt 0 ]; then finish 1 "failed" "an older rule of SDS's is still there"; fi
finish 0 "passed"
