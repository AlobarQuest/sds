"""How Coolify labels each container of an application's or a database's. An image can set any label
too, so a label alone never says whose a container is."""

from typing import Final

# Each names the application or the database by its uuid.
APP_LABEL: Final = "coolify.applicationUuid"
DATABASE_LABEL: Final = "coolify.databaseUuid"
# The label of a preview's container, `0` for the application itself.
PREVIEW_LABEL: Final = "coolify.pullRequestId"
NOT_A_PREVIEW: Final = "0"
