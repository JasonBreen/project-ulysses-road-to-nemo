"""Keep source-layer notes out of player-facing text (docs/WRITING_STYLE.md).

Generators may keep provenance sentences in their content sources and ledgers
("Provisional gameplay: no official source ..."). strip_layer_notes() removes a
trailing run of such notes from a localisation value before it is written, so
the provenance stays with the developer-facing source and the player sees only
the in-world text.
"""
import re

_COLOUR = r"(?:§[A-Za-z!])?"
_LEAD = (r"Provisional gameplay|Mod provenance|Official(?= ?:)|Alternate history(?=[;:,.])|"
         r"Alternate-history(?= )|This is provisional gameplay|All values are provisional gameplay|"
         r"Capacity indices are provisional gameplay")
# A note starts a paragraph or follows a sentence end, and runs to the end of the value.
_SEP = r"(?:\n\n|\\n\\n)"
_NOTE = re.compile(r"(?:^|(?<=[.!?\"])[ \t]+|" + _SEP + r")" + _COLOUR + r"(?:" + _LEAD + r")\b(?:(?!\n|\\n).)*(?:" + _SEP + _COLOUR + r"(?:" + _LEAD + r")\b(?:(?!\n|\\n).)*)*\s*$",
                   re.IGNORECASE)


def strip_layer_notes(text):
    """Return text without a trailing source-layer note; other text is unchanged."""
    stripped = _NOTE.sub("", text).rstrip()
    return stripped if stripped else text
