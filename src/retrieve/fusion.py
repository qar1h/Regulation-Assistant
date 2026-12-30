"""Exact-text grouping, deterministic tie handling and reciprocal rank fusion for S5.

Stage S5 of `data/notes/phase5_architecture_plan.md` (§4.D, and the S4 decisions of 2026-12-23).

**Grouping is by exact text only.** Entries are grouped by `text_hash`, and every member's text is
compared character for character with the group's: a hash collision or a stale hash fails loudly.
Two different texts are never grouped because their scores are equal. Within a group the members
have the same text, so the same vector and the same tokens, and therefore the same dense and BM25
score; a score spread above `tolerance` inside one group is an error.

**Every eligible member is kept.** A selected group lists all entries with that text that are
eligible on the segment's date (`eligible_by_hash`), including members the method did not return
(`recovered_members`). Each member is a separate source: its own document, unit, offsets and
validity. Nothing is merged.

**Deterministic order.** Groups are ordered by score, best first; equal scores are ordered by the
group's stable key, its smallest member `entry_id`. The order never depends on the order a
backend returned tied results in.

**The boundary.** `budget` groups are selected. If the group in the last selected place ties with
groups beyond it, the whole tie set is recorded (`boundary_ties`) with which of its groups were
selected and which were left out, so a cut inside a tie is visible, and the stable key, not the
backend, decided it. A ranking passed in as not exhausted must cover the boundary: every selected
group must score strictly above the lowest score fetched (`dense.DenseSearcher` fetches until it
does). Otherwise a group tied with the last selected one might not have been fetched at all, and
`BoundaryNotCovered` is raised.

**RRF.** `rrf` fuses the selected dense groups and the selected BM25 groups: a group gets
`weight / (k + rank)` from each list it is in, and nothing from a list it is not in. Raw scores are
never combined. Original ranks, scores and each contribution are kept. Equal fused scores are
ordered by the better of the two ranks, then the stable key. Parameters are in `FusionParams`;
the defaults are the approved plan's (50, 50, k=60, equal weights, 30) and are not tuned.
"""
from dataclasses import dataclass, field


class GroupingError(ValueError):
    """Members of one group differ in text, or in score beyond the tolerance."""


class BoundaryNotCovered(ValueError):
    """A truncated ranking does not reach past the selection's boundary."""


@dataclass(frozen=True)
class FusionParams:
    """No default values: the approved ones are in `config.yaml` (`settings.load()`)."""
    dense_budget: int
    bm25_budget: int
    rrf_k: int
    dense_weight: float
    bm25_weight: float
    fused_budget: int
    forced_per_document: int
    group_score_tolerance: float

    def to_dict(self):
        return dict(self.__dict__)


@dataclass(frozen=True)
class RankedGroup:
    text_hash: str
    rank: int                       # 1-based, after deterministic ordering
    score: float
    stable_key: str                 # smallest member entry id
    members: tuple[str, ...]        # every eligible entry with this text, sorted
    returned_members: tuple[str, ...]
    recovered_members: tuple[str, ...]   # eligible members the method did not return

    def to_dict(self):
        return {"text_hash": self.text_hash, "rank": self.rank, "score": self.score,
                "stable_key": self.stable_key, "members": list(self.members),
                "returned_members": list(self.returned_members),
                "recovered_members": list(self.recovered_members)}


@dataclass(frozen=True)
class GroupedRanking:
    method: str
    selected: tuple[RankedGroup, ...]
    total_groups: int               # distinct texts in what was ranked
    candidates: int                 # entries ranked (returned) by the method
    exhausted: bool                 # the whole eligible candidate set was ranked
    boundary_ties: dict | None = None
    all_ranks: dict = field(default_factory=dict)   # text_hash -> (rank, score), every group

    floor: float | None = None      # when not exhausted: every entry above it was fetched

    def rank_of(self, text_hash):
        r = self.all_ranks.get(text_hash)
        return r[0] if r else None

    def rank_exact(self, text_hash):
        """True when the group's rank cannot change by fetching more: the ranking was exhausted,
        or the group scores strictly above the covered floor. None when not ranked."""
        r = self.all_ranks.get(text_hash)
        if r is None:
            return None
        return self.exhausted or r[1] > self.floor

    def recovered(self, text_hash):
        """Members of a selected group that the method did not return, or None if not selected."""
        for g in self.selected:
            if g.text_hash == text_hash:
                return list(g.recovered_members)
        return None

    def to_dict(self):
        return {"method": self.method, "selected": [g.to_dict() for g in self.selected],
                "total_groups": self.total_groups, "candidates": self.candidates,
                "exhausted": self.exhausted, "floor": self.floor,
                "boundary_ties": self.boundary_ties}


def group_ranking(method, scored, eligible_by_hash, text_of, hash_of, budget, exhausted,
                  tolerance, covered_above=None):
    """Group `scored` [(entry_id, score)] by exact text and select `budget` groups.
    `covered_above`: for a truncated ranking, the score above which every eligible entry is known
    to have been fetched (default: the lowest score fetched)."""
    best, returned = {}, {}
    for eid, s in scored:
        h = hash_of[eid]
        returned.setdefault(h, []).append(eid)
        if h not in best:
            best[h] = (s, s)
        else:
            lo, hi = best[h]
            best[h] = (min(lo, s), max(hi, s))
    groups = []
    for h, (lo, hi) in best.items():
        if hi - lo > tolerance:
            raise GroupingError(f"{method}: members of text {h[:12]} score {lo} to {hi}; identical "
                                "texts must score identically")
        members = tuple(sorted(eligible_by_hash.get(h, ())))
        missing = set(returned[h]) - set(members)
        if missing:
            raise GroupingError(f"{method}: {sorted(missing)[0]} was ranked but is not eligible")
        text = text_of[members[0]]
        for m in members[1:]:
            if text_of[m] != text:
                raise GroupingError(f"{method}: {m} shares hash {h[:12]} but not the text")
        groups.append((h, hi, members, tuple(sorted(returned[h]))))
    groups.sort(key=lambda g: (-g[1], g[2][0]))
    ranked = []
    for i, (h, s, members, ret) in enumerate(groups, 1):
        rec = tuple(m for m in members if m not in set(ret))
        ranked.append(RankedGroup(h, i, s, members[0], members, ret, rec))
    selected = tuple(ranked[:budget])
    floor = None
    if not exhausted and scored:
        floor = covered_above if covered_above is not None else min(s for _, s in scored)
    if not exhausted and selected:
        if not all(g.score > floor for g in selected):
            raise BoundaryNotCovered(f"{method}: the selection reaches the lowest fetched score "
                                     f"{floor}; fetch more before cutting")
    ties = None
    if len(ranked) > budget and budget > 0:
        edge = ranked[budget - 1].score
        tied = [g for g in ranked if g.score == edge]
        if len(tied) > 1 and any(g.rank > budget for g in tied):
            ties = {"score": edge, "selected": [g.text_hash for g in tied if g.rank <= budget],
                    "left_out": [g.text_hash for g in tied if g.rank > budget],
                    "decided_by": "stable_key (smallest member entry_id)"}
    return GroupedRanking(method=method, selected=selected, total_groups=len(ranked),
                          candidates=len(scored), exhausted=exhausted, boundary_ties=ties,
                          all_ranks={g.text_hash: (g.rank, g.score) for g in ranked},
                          floor=floor)


@dataclass(frozen=True)
class FusedGroup:
    text_hash: str
    fused_rank: int
    rrf_score: float
    stable_key: str
    dense_rank: int | None
    dense_score: float | None
    dense_contribution: float
    bm25_rank: int | None
    bm25_score: float | None
    bm25_contribution: float

    def to_dict(self):
        return dict(self.__dict__)


def rrf(dense, bm25, params):
    """Every group in either selected list, fused and ordered; the caller keeps the first
    `params.fused_budget`. `dense` and `bm25` are `GroupedRanking`s (either may be empty)."""
    rows = {}
    for gr, w, name in ((dense, params.dense_weight, "dense"), (bm25, params.bm25_weight, "bm25")):
        for g in gr.selected:
            r = rows.setdefault(g.text_hash, {"stable_key": g.stable_key, "dense": None, "bm25": None})
            r[name] = (g.rank, g.score, w / (params.rrf_k + g.rank))
    out = []
    for h, r in rows.items():
        d = r["dense"] or (None, None, 0.0)
        b = r["bm25"] or (None, None, 0.0)
        out.append((h, d[2] + b[2], r["stable_key"], d, b))
    out.sort(key=lambda x: (-x[1], min(v for v in (x[3][0], x[4][0]) if v is not None), x[2]))
    return [FusedGroup(text_hash=h, fused_rank=i, rrf_score=s, stable_key=k,
                       dense_rank=d[0], dense_score=d[1], dense_contribution=d[2],
                       bm25_rank=b[0], bm25_score=b[1], bm25_contribution=b[2])
            for i, (h, s, k, d, b) in enumerate(out, 1)]
