"""`FACT_TEXTS`, the one list of every fact's declared proposal texts (D-120), which the wiring
joins: the npm updates' and house rule 7's, house rule 4's restart, and house rule 5's backup."""

from typing import Final

from sds.intake.backup_texts import BACKUP_TEXT
from sds.intake.npm_texts import NPM_TEXT_LIST
from sds.intake.restart_texts import RESTART_TEXT
from sds.propose.proposal_texts import ProposalTexts

FACT_TEXTS: Final = ProposalTexts((*NPM_TEXT_LIST, RESTART_TEXT, BACKUP_TEXT))
