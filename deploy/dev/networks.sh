#!/bin/bash
# A client's two Docker networks on the dev server (D-155): `sds-<client>-apps`, for the client's
# apps and their databases, and `sds-<client>-instance`, for the instance, its Change Manager, and
# its record database; and the one network every client's instance shares with the landlord,
# `sds-landlord`, on which instances call it. Each is cut from the reserved client range, so D-161's
# firewall rule (`firewall.sh`) covers it. The shared proxy, Coolify's `coolify-proxy`, joins the
# client's two. The landlord's has no way out (`--internal`), and only one landlord
# (`landlord-<uuid>`) and instances (`<client>-instance`), each running its own image, may be on it.
# Run as root on the server, with the same landlord subnet for every client:
#
#   bash networks.sh <client> <reserved range> <apps subnet> <instance subnet> <landlord subnet>
#
# It checks each network first. A network in place in its subnet is left as it is, and the proxy
# joins a client's if it hasn't; a missing one is made. A landlord's network that has a way out, or
# that any other container is on, is failed. A network of that name with any other subnet, or
# with a second one, is failed and left as it is, since an address outside the reserved range
# escapes the firewall rule: a person decides what to do with it.
#
# Each line it prints is one JSON object. Exit 0 is passed, 1 failed, and 3 couldn't check, as
# `make check` gives them.

set -u

PROXY="coolify-proxy"
LANDLORD_NETWORK="sds-landlord"
IMAGES="ghcr.io/alobarquest"
# `<client>-instance` is a container's name that a setting gives (`private_hosts.py`): a DNS label
# that starts with a letter, so the client's own part does too, and is at most 54 characters.
CLIENT='^[a-z]([a-z0-9-]{0,52}[a-z0-9])?$'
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

[ $# -eq 5 ] || refuse "give the client, the reserved range, and the apps, instance, and landlord subnets"
client="$1"
reserved="$2"
[[ "$client" =~ $CLIENT ]] || refuse "the client's name isn't a lowercase label of at most 54 characters that starts with a letter"
for each in "$reserved" "$3" "$4" "$5"; do
  [[ "$each" =~ $CIDR ]] || refuse "every range is an IPv4 network, such as 10.240.250.0/24"
  bounds "$each" || refuse "a range isn't its network's own address"
done
bounds "$reserved"
reserved_first=$first
reserved_last=$last
firsts=()
lasts=()
for subnet in "$3" "$4" "$5"; do
  bounds "$subnet"
  if ((first < reserved_first || last > reserved_last)); then
    refuse "a subnet isn't inside the reserved range"
  fi
  for before in "${!firsts[@]}"; do
    if ((first <= lasts[before] && firsts[before] <= last)); then
      refuse "two of the subnets overlap"
    fi
  done
  firsts+=("$first")
  lasts+=("$last")
done

answers=()

one_network() { # <name> <subnet> [an option of `docker network create`]...
  local name="$1" subnet="$2" changed=false found subnets joined inside image landlords=0
  shift 2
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
    if [ "$subnets" != "$subnet " ]; then
      say "$name" false "failed" "the network is in place in another subnet; it's left as it is"
      answers+=(1)
      return
    fi
  else
    if ! docker network create --driver bridge --subnet "$subnet" "$@" "$name" > /dev/null; then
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
  if [ "$name" = "$LANDLORD_NETWORK" ]; then
    if ! inside="$(docker network inspect --format '{{.Internal}}' "$name")"; then
      say "$name" "$changed" "couldn't check" "docker couldn't read whether the network has a way out"
      answers+=(3)
      return
    fi
    if [ "$inside" != "true" ]; then
      say "$name" "$changed" "failed" "the landlord's network has a way out; it's left as it is"
      answers+=(1)
      return
    fi
    for each in $joined; do
      if ! image="$(docker inspect --format '{{.Config.Image}}' "$each")"; then
        say "$name" "$changed" "couldn't check" "docker couldn't read a joined container's image"
        answers+=(3)
        return
      fi
      case "$each $image" in
        landlord-*" $IMAGES/sds-landlord"[:@]*) landlords=$((landlords + 1)) ;;
        *-instance" $IMAGES/sds-instance"[:@]*) ;;
        *)
          say "$name" "$changed" "failed" "a container that isn't the landlord or an instance is on it"
          answers+=(1)
          return ;;
      esac
    done
    if ((landlords > 1)); then
      say "$name" "$changed" "failed" "more than one landlord is on it"
      answers+=(1)
      return
    fi
  elif [[ " $joined" != *" $PROXY "* ]]; then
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

for purpose in apps instance; do
  [ "$purpose" = apps ] && subnet="$3" || subnet="$4"
  one_network "sds-$client-$purpose" "$subnet" \
    --label "sds.client=$client" --label "sds.network=$purpose"
done
one_network "$LANDLORD_NETWORK" "$5" --internal --label "sds.network=landlord"

# Failed outranks couldn't check, which outranks passed.
case " ${answers[*]} " in
  *" 1 "*) printf '{"step": "networks", "answer": "failed"}\n'; exit 1 ;;
  *" 3 "*) printf '{"step": "networks", "answer": "couldn'"'"'t check"}\n'; exit 3 ;;
esac
printf '{"step": "networks", "answer": "passed"}\n'
