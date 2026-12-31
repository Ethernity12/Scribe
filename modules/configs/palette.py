from enum import IntEnum


class Palette(IntEnum):
    """Embed colors."""

    FACADE = 0xFACADE   # panels, tickets, neutral messages
    SUCCESS = 0xA8DFC0  # the action is done
    WARNING = 0xFFD28A  # refusal, nothing is broken
    ERROR = 0xE5556F    # something failed
    NY = 0xC8102E       # New Year announcements
