"""The labels the kit gives each client's network, and the landlord knows one by: whose it is, and
what it's for."""

from typing import Final

CLIENT_LABEL: Final = "sds.client"
PURPOSE_LABEL: Final = "sds.network"
# What `PURPOSE_LABEL` says of the network that the landlord shares with one client's instance.
LANDLORDS: Final = "landlord"
