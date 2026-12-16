#!/bin/bash
# A client's two Docker networks on the dev server (D-155): `sds-<client>-apps`, for the client's
# apps and their databases, and `sds-<client>-instance`, for the instance, its Change Manager, and
# its record database. Each is cut from the reserved client range, so D-161's firewall rule
# (`firewall.sh`) covers it, and the shared proxy, Coolify's `coolify-proxy`, joins both. Run as
# root on the server:
#
#   bash networks.sh <client> <reserved range> <apps subnet> <instance subnet>
#
# It checks each network first. A network in place in its subnet is left as it is, and the proxy
# joins it if it hasn't; a missing one is made. A network of that name with any other subnet, or
# with a second one, is failed and left as it is, since an address outside the reserved range
# escapes the firewall rule: a person decides what to do with it.
#
# Each line it prints is one JSON object. Exit 0 is passed, 1 failed, and 3 couldn't check, as
# `make check` gives them.

set -u

PROXY="coolify-proxy"
LABEL='^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$'
OCTET='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
CIDR="^($OCTET\.){3}$OCTET/([0-9]|[12][0-9]|3[0-2])$"

say() { # <network> <changed> <answer> [reason]
  printf '{"step": "networks", "network": "%s", "changed": %s, "answer": "%s"' "$1" "$2" "$3"
  if [ $# -gt 3 ]; then printf ', "reason": "%s"' "$4"; fi
  printf '}\n'
}

refuse() { # <reason>
  say "" false "couldn't check" "$1"
  exit 3
}

# An IPv4 range's first address and last address, as whole numbers.
first=0
last=0
bounds() { # <cidr>
  local address="${1%/*}" bits="${1#*/}" a b c d
  IFS=. read -r a b c d <<< "$address"
  local number=$(((a << 24) | (b << 16) | (c << 8) | d))
  local size=$((1 << (32 - bits)))
  if ((number % size != 0)); then return 1; fi
  first=$number
  last=$((number + size - 1))
}

[ $# -eq 4 ] || refuse "give the client, the reserved range, the apps subnet, and the instance subnet"
client="$1"
reserved="$2"
[[ "$client" =~ $LABEL ]] || refuse "the client's name isn't a lowercase DNS label"
for each in "$reserved" "$3" "$4"; do
  [[ "$each" =~ $CIDR ]] || refuse "every range is an IPv4 network, such as 10.240.250.0/24"
  bounds "$each" || refuse "a range isn't its network's own address"
done
bounds "$reserved"
reserved_first=$first
reserved_last=$last
for subnet in "$3" "$4"; do
  bounds "$subnet"
  if ((first < reserved_first || last > reserved_last)); then
    refuse "a subnet isn't inside the reserved range"
  fi
done
bounds "$3"
apps_first=$first
apps_last=$last
bounds "$4"
if ((first <= apps_last && apps_first <= last)); then
  refuse "the two subnets overlap"
fi

answers=()

one_network() { # <purpose> <subnet>
  local name="sds-$client-$1" changed=false found subnets joined
  if ! found="$(docker network ls --filter "name=^$name\$" --format '{{.Name}}')"; then
    say "$name" false "couldn't check" "docker couldn't list the networks"
    answers+=(3)
    return
  fi
  if [ "$found" = "$name" ]; then
    if ! subnets="$(docker network inspect --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}' "$name")"; then
      say "$name" false "couldn't check" "docker couldn't read the network"
      answers+=(3)
      return
    fi
    if [ "$subnets" != "$2 " ]; then
      say "$name" false "failed" "the network is in place in another subnet; it's left as it is"
      answers+=(1)
      return
    fi
  else
    if ! docker network create --driver bridge --subnet "$2" \
      --label "sds.client=$client" --label "sds.network=$1" "$name" > /dev/null; then
      say "$name" false "failed" "docker refused to make the network"
      answers+=(1)
      return
    fi
    changed=true
  fi
  if ! joined="$(docker network inspect --format '{{range .Containers}}{{.Name}} {{end}}' "$name")"; then
    say "$name" "$changed" "couldn't check" "docker couldn't read who joined the network"
    answers+=(3)
    return
  fi
  if [[ " $joined" != *" $PROXY "* ]]; then
    if ! docker network connect "$name" "$PROXY"; then
      say "$name" "$changed" "failed" "the proxy couldn't join the network"
      answers+=(1)
      return
    fi
    changed=true
  fi
  say "$name" "$changed" "passed"
  answers+=(0)
}

one_network apps "$3"
one_network instance "$4"

# Failed outranks couldn't check, which outranks passed.
case " ${answers[*]} " in
  *" 1 "*) printf '{"step": "networks", "answer": "failed"}\n'; exit 1 ;;
  *" 3 "*) printf '{"step": "networks", "answer": "couldn'"'"'t check"}\n'; exit 3 ;;
esac
printf '{"step": "networks", "answer": "passed"}\n'
