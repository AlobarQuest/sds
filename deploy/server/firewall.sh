#!/bin/bash
# The standing firewall rules on a server for its clients' networks. Run as root on the server:
#
#   bash firewall.sh [--check] <reserved range> <launches' range> <apps' subnet> <link-local range> \
#     <private range>... [<another client's apps' subnet>...]
#
# Each client on the server has an apps' subnet of its own. A range after the link-local one is another
# client's when it's inside the reserved range, and smaller; no private range is. An earlier script
# takes such a one as more to refuse, so its rules stay whole on these ranges too.
#
# - D-161: a new connection from the reserved range to any of the server's own addresses is dropped,
#   on every port and every protocol.
# - A new connection from the reserved range to a link-local address, such as the hosting provider's
#   metadata service, is dropped.
# - D-164: a new connection from the launches' range, or from the apps' subnet, to each private range
#   is dropped, so a launch or a member's app reaches public addresses alone, and no other client's
#   app. An app still reaches its own subnet, where its database and the proxy are: with
#   `br_netfilter` on, traffic between two containers on one network passes here too. Each rule for
#   the apps holds that exception itself, so no rule's place in the chain matters, and an exception
#   never lets through what another drops.
#
# They're in PREROUTING of the `mangle` table, which is read before Docker rewrites a published
# port's address in `nat`, so they cover the server's own ports and its published ones alike. INPUT
# never sees a published port's traffic. Traffic to a container at its own address, such as to the
# proxy on a client's network, isn't to one of the server's addresses, so the first rule leaves it.
#
# It looks first and changes nothing when the rules are in place. Otherwise it puts each missing rule
# first, then takes out each older rule of SDS's own, in INPUT or for another range, known by its
# comment, and looks again. A rule that iptables refuses stops it there. The link-local rule goes in
# last: the landlord's probe often tries a link-local address, and must not find it refused while
# another rule has still to go in. `--check` only looks. The rules aren't kept across a reboot, so
# the kit's boot service, `sds-firewall.service`, runs this at each one.
#
# It prints one JSON object. Exit 0 is passed (the rules are in place, and no older one), 1 failed,
# and 3 couldn't check, as `make check` gives them.

set -u

COMMENT="sds-d161"
CIDR='^((25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])\.){3}(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])/([0-9]|[12][0-9]|3[0-2])$'
FEWEST_RANGES=5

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
  finish 3 "couldn't check" "give the reserved range, the launches', the apps', and those they're refused"
fi
for each in "$@"; do
  if [[ ! "$each" =~ $CIDR ]]; then
    finish 3 "couldn't check" "a range isn't an IPv4 one, such as 10.240.0.0/16"
  fi
done
reserved="$1"
launches="$2"
apps_of_each=("$3")
link_local="$4"
shift 4

ends_of() { # <range>: sets `first` and `last` to its first and last addresses, as numbers
  local a b c d bits mask
  IFS=./ read -r a b c d bits <<< "$1"
  mask=$((0xffffffff << (32 - bits) & 0xffffffff))
  first=$(((a << 24 | b << 16 | c << 8 | d) & mask))
  last=$((first | (mask ^ 0xffffffff)))
}

dotted() { # <number>
  echo "$(($1 >> 24 & 255)).$(($1 >> 16 & 255)).$(($1 >> 8 & 255)).$(($1 & 255))"
}

ends_of "$reserved"
lowest=$first
highest=$last
ends_of "${apps_of_each[0]}"
if ((first < lowest || last > highest)); then
  finish 3 "couldn't check" "the apps' subnet isn't inside the reserved range"
fi
refused=()
for each in "$@"; do
  ends_of "$each"
  if ((first >= lowest && last <= highest && last - first < highest - lowest)); then
    apps_of_each+=("$each")
  else
    refused+=("$each")
  fi
done
if ! command -v iptables > /dev/null; then
  finish 3 "couldn't check" "iptables isn't on this server's PATH"
fi

# Each rule is a match and this ending, as `iptables -S` prints them; no word holds a space.
ending="-m conntrack --ctstate NEW -m comment --comment $COMMENT -j DROP"
# The script puts them in in this order.
matches=("-s $reserved -m addrtype --dst-type LOCAL")
for each in "${refused[@]}"; do
  matches+=("-s $launches -d $each")
  for apps in "${apps_of_each[@]}"; do
    ends_of "$apps"
    own="$(dotted "$first")-$(dotted "$last")"
    matches+=("-s $apps -d $each -m iprange ! --dst-range $own")
  done
done
matches+=("-s $reserved -d $link_local")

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
  for match in "${matches[@]}"; do
    case "$2" in "-A PREROUTING $match -m conntrack "*) return 0 ;; esac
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
  for match in "${matches[@]}"; do
    is_in_place "$match $ending" || missing+=("$match $ending")
  done
  find_older mangle PREROUTING
  find_older filter INPUT
}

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
