"""ROUGE and set-matching metrics for summaries, decisions and action items."""

import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

_TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _f1(p: float, r: float) -> float:
    return 2 * p * r / (p + r) if p + r else 0.0


def rouge_n(reference: str, candidate: str, n: int = 1) -> float:
    def grams(t):
        return Counter(tuple(t[i : i + n]) for i in range(len(t) - n + 1))

    ref, cand = grams(tokens(reference)), grams(tokens(candidate))
    if not ref or not cand:
        return 0.0
    overlap = sum((ref & cand).values())
    return _f1(overlap / sum(cand.values()), overlap / sum(ref.values()))


def _lcs(a: Sequence[str], b: Sequence[str]) -> int:
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b, 1):
            cur.append(prev[j - 1] + 1 if x == y else max(prev[j], cur[j - 1]))
        prev = cur
    return prev[-1]


def rouge_l(reference: str, candidate: str) -> float:
    ref, cand = tokens(reference), tokens(candidate)
    if not ref or not cand:
        return 0.0
    lcs = _lcs(ref, cand)
    return _f1(lcs / len(cand), lcs / len(ref))


def rouge(reference: str, candidate: str) -> dict:
    return {
        "rouge1": rouge_n(reference, candidate, 1),
        "rouge2": rouge_n(reference, candidate, 2),
        "rougeL": rouge_l(reference, candidate),
    }


@dataclass
class MatchCounts:
    gold: int
    predicted: int
    matched: int

    @property
    def precision(self) -> float:
        return self.matched / self.predicted if self.predicted else 0.0

    @property
    def recall(self) -> float:
        return self.matched / self.gold if self.gold else 0.0

    @property
    def f1(self) -> float:
        return _f1(self.precision, self.recall)

    def __add__(self, other: "MatchCounts") -> "MatchCounts":
        return MatchCounts(
            self.gold + other.gold, self.predicted + other.predicted, self.matched + other.matched
        )

    def as_dict(self) -> dict:
        return {
            "gold": self.gold,
            "predicted": self.predicted,
            "matched": self.matched,
            "precision": self.precision,
            "recall": self.recall,
            "f1": self.f1,
        }


def one_to_one(pairs: list[tuple[int, int]], n_gold: int, n_pred: int) -> list[tuple[int, int]]:
    """Keep the first pair for each gold and each predicted item; drop out-of-range indexes."""
    used_g, used_p, out = set(), set(), []
    for g, p in pairs:
        if 0 <= g < n_gold and 0 <= p < n_pred and g not in used_g and p not in used_p:
            used_g.add(g)
            used_p.add(p)
            out.append((g, p))
    return out


def lexical_matches(
    gold: list[str],
    predicted: list[str],
    threshold: float = 0.3,
    score: Callable[[str, str], float] = rouge_l,
) -> list[tuple[int, int]]:
    """Greedy best-first matching on ROUGE-L; a cheap stand-in for the LLM judge."""
    scored = sorted(
        ((score(g, p), gi, pi) for gi, g in enumerate(gold) for pi, p in enumerate(predicted)),
        reverse=True,
    )
    return one_to_one(
        [(gi, pi) for s, gi, pi in scored if s >= threshold], len(gold), len(predicted)
    )


def match_counts(
    gold: list[str], predicted: list[str], pairs: list[tuple[int, int]]
) -> MatchCounts:
    return MatchCounts(len(gold), len(predicted), len(one_to_one(pairs, len(gold), len(predicted))))
