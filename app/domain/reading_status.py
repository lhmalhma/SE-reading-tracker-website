"""Reading status as a small state machine (Ch5 - behavioural / state models).

    WANT_TO_READ --start--> READING --finish--> FINISHED
         ^  |                 |  ^                  |
         |  +----abandon----> |  +-----re-read------+
         |                    v
         +----- shelve ---- ABANDONED
"""
from enum import Enum

from app.errors import InvalidTransitionError


class ReadingStatus(str, Enum):
    WANT_TO_READ = "want_to_read"
    READING = "reading"
    FINISHED = "finished"
    ABANDONED = "abandoned"

    @property
    def label(self):
        return {
            "want_to_read": "Want to read",
            "reading": "Currently reading",
            "finished": "Finished",
            "abandoned": "Paused / Abandoned",
        }[self.value]

    @classmethod
    def choices(cls):
        return [(s.value, s.label) for s in cls]

    @classmethod
    def parse(cls, value):
        try:
            return cls(value)
        except ValueError:
            raise InvalidTransitionError(f"Unknown reading status '{value}'.")


# Allowed transitions (a status can always stay the same).
_TRANSITIONS = {
    ReadingStatus.WANT_TO_READ: {ReadingStatus.READING, ReadingStatus.FINISHED, ReadingStatus.ABANDONED},
    ReadingStatus.READING: {ReadingStatus.FINISHED, ReadingStatus.ABANDONED, ReadingStatus.WANT_TO_READ},
    ReadingStatus.FINISHED: {ReadingStatus.READING, ReadingStatus.WANT_TO_READ},
    ReadingStatus.ABANDONED: {ReadingStatus.READING, ReadingStatus.WANT_TO_READ},
}


class ReadingStateMachine:
    """Validates status changes so data stays consistent."""

    @staticmethod
    def can_change(current, new):
        current, new = ReadingStatus(current), ReadingStatus(new)
        return current == new or new in _TRANSITIONS[current]

    @classmethod
    def change(cls, current, new):
        if not cls.can_change(current, new):
            raise InvalidTransitionError(
                f"Cannot move a book from '{ReadingStatus(current).label}' to '{ReadingStatus(new).label}'."
            )
        return ReadingStatus(new)
