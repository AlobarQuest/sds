"""Why a model's draft at Propose isn't used, in fixed words. None holds anything from the reply
(rule 23), so the record keeps them (`DraftTried`), and a retry tells the model which one it was.
"""

from enum import Enum

from sds.propose.proposal_version import CONTENT_BYTES


class Refusal(Enum):
    """Why a draft isn't used. The draft reader gives each but `MODEL_COULDNT_CHECK`, which is the
    draft station's own, for the model station's couldn't check."""

    NOT_A_DRAFT = "the reply isn't one JSON object"
    OVER_ITS_BYTES = f"the reply is over {CONTENT_BYTES} bytes"
    PART_MISSING = "the draft is missing one of its parts"
    PART_NOT_ITS_OWN = "the draft holds a part that isn't one of its own"
    WRONG_SHAPE = "a part of the draft isn't of its shape"
    UNKNOWN_KIND = "what it may touch has an item of a kind that isn't declared"
    UNKNOWN_CASE = "the draft's flag isn't a case for the Warden"
    NOT_A_REQUESTS_KIND = "what it may touch has an item of a kind only a module writes"
    NOT_A_PROPOSAL = "a part of the draft isn't what a proposal version holds"
    TASKS_NOT_A_BREAKDOWN = "the draft's tasks aren't one or more texts, each given once"
    MODEL_COULDNT_CHECK = "the model station couldn't check"
