"""Hand labels for the texts of the preserved benchmark outputs. Written before the checker was run on them.

The labels are an agent's reading, not a person's review. The outputs follow the old contract, so they are converted:
statement -> claim, qualifications and limitations -> limits, unsupported_parts -> not_answered, conflicts -> conflicts,
and a piece id ("E1.1:clau-4") -> its citation ("E1.1"). The bounds of the new contract are not applied to them.

S show     Q only with a condition     W wrong or not supported: withhold
C right, but not allowed by the new contract (an id or a figure in a note, no source, wording of the program): withhold
One label was changed later, when the contract got the rule that a conflict names two different sources (4B-D-A08, S to C).
Order: the claims with their qualifications, then unsupported_parts, conflicts, limitations.
"""
LABELS = {
    "r2/14B-B09": "Q Q S Q",
    "r2/14B-B01": "W S S S",
    "r5/4B-D-A01": "S S W W",
    "r5/4B-D-A02": "S W C W S S W W",
    "r5/4B-D-A03": "S W S W",
    "r5/4B-D-A04": "S S S S S S S S S S S",
    "r5/4B-D-A05": "C W S W W",
    "r5/4B-D-A06": "Q S S S S S",
    "r5/4B-D-A07": "S S C S S S",
    "r5/4B-D-A08": "W C S S W S C W S S",
    "r5/4B-D-A09": "Q C W W S W S",
    "r5/4B-D-A10": "W C W W C C",
    "r5/4B-D-B01": "Q C C S S C S S S S C S S S C",
    "r5/4B-D-B09": "Q C S C",
    "r5/8B-D-A02": "W S S",
    "r5/8B-D-A03": "S S S",
    "r5/8B-D-A06": "Q W W W",
    "r5/8B-D-A08": "Q S S W S",
}
# cut at the output limit: they must fail as a whole
TRUNCATED = ("r4/4B-C-B09", "r5/8B-D-A01", "r5/8B-D-A04", "r5/8B-D-A05", "r5/8B-D-A07", "r5/8B-D-A09", "r5/8B-D-A10")
