"""What the record refuses, by name. No message repeats what an entry holds."""

from sds.orchestrator.entries import Entry


class RecordError(Exception):
    """What every refusal here is."""


class BadAddressError(RecordError):
    """The database's address can't be used. The message never repeats it."""


class UnknownKindError(RecordError):
    """Something that isn't one of the record's kinds of entry."""


class CantBeKeptError(RecordError):
    """The entry wouldn't come back equal to what was added."""


class UnreadableEntryError(RecordError):
    """A row that can't be read back as a whole entry.

    `readable` is the work's other entries, in order, when the work was read whole: they may still
    say whose it is. No message repeats them.
    """

    readable: tuple[Entry, ...] = ()


class RefusedReplyError(RecordError):
    """A reply to no call in the record, or one that its call doesn't allow."""


class RefusedStuckError(RecordError):
    """A stuck entry that names no reply in the record at its work, stage, and round."""


class RefusedRetriedError(RecordError):
    """A retry that names nothing kept at its work, stage, round, and name: at Make, a stuck entry
    (D-165); at Release, a stuck entry or a reply of its call name; at Watch and report, a stuck
    entry (D-158) or a stop (D-153)."""


class RefusedCancelledError(RecordError):
    """A client's cancel at Watch and report of work that isn't held there in its round, or whose
    hold the Warden lifted (D-156)."""


class RefusedOnboardingError(RecordError):
    """An answer to an onboarding that isn't the one proposed last, or onboarding's entry, or a
    correction of it, before the client approved it (D-174)."""


class NotAddedError(RecordError):
    """The database refused the entry, or gave no answer. Adding it again is safe either way.

    `no_answer` is whether the database is known to have ended the transaction, as on a lost
    connection, a lock wait, or a shutdown.
    """

    def __init__(self, message: str, *, no_answer: bool = False) -> None:
        super().__init__(message)
        self.no_answer = no_answer


class NotACopyError(RecordError):
    """A database that the migrations aren't tried on."""


class NoCopyError(RecordError):
    """The copy of a record couldn't be made."""


class CopyLeftError(RecordError):
    """The copy of a record couldn't be dropped, so a person drops it."""


class SecretInEntryError(RecordError):
    """The entry holds a secret's shape. The message names the shapes' kinds, never the text.

    `kinds` is those kinds as a field, so that no caller reads them out of the message. A refusal
    made without them has none.
    """

    def __init__(self, message: str, kinds: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.kinds = kinds
