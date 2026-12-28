"""Map a detector message back to ONE fault key (fix-list item 10).
Rule: "none" -> healthy; a message starting with "unclear" -> UNCLEAR (never named); otherwise the key whose name
(WANT / WANT_ALL) appears as a whole word earliest in the message head (text before the first " (" or ":"), a tie
going to the longest name; if no name is in the head, the earliest whole-word name in the full message; else "?".
"""
import re

UNCLEAR = "UNCLEAR"
# messages whose head names the evidence (and another fault as NOT at fault); fault name after the colon
OVERRIDES = {
    "specific power up with normal separator": "internal_wear",                 # 1.6
    "2x line-frequency vibration without eccentricity sidebands": "soft_foot",  # 2.1
}


def fault_key(msg, want):
    if msg == "none":
        return "healthy"
    if msg.lower().startswith("unclear"):
        return UNCLEAR
    for pre, k in OVERRIDES.items():
        if msg.startswith(pre) and k in want:
            return k
    low = msg.lower()
    head = re.split(r" \(|:", low, maxsplit=1)[0]
    for i, part in enumerate((head, low)):
        hits = []
        for k, name in want.items():
            if k == "healthy":
                continue
            nk = name.lower().strip(" (:")
            if i == 0:                  # 28 Dec: a name with its own " (" (e.g. "bearing current (EDM)") is matched
                nk = re.split(r" \(|:", nk, maxsplit=1)[0].strip()   # by its head too, as the message head is cut there
            m = re.search(r"(?<![a-z])" + re.escape(nk) + r"(?![a-z])", part)
            if m:
                hits.append((m.start(), -len(name), k))
        if hits:
            return min(hits)[2]
    return "?"
