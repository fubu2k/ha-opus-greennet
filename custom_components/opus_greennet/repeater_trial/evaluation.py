"""Tell from the counted answers whether a repeater made a difference.

Reception changes by itself from day to day, so a single difference between days
with and without the repeater says little. The days are therefore the unit: the
difference has to be larger than nearly all differences that come out when the same
days are divided into two groups in every other possible way (a permutation test).
All devices and both measures are tested together, because among many of them one
always looks better by chance.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
from statistics import fmean, pstdev
from typing import Final, TypedDict

from ..system_check.checks import WEAK_ACTUATOR_DBM

# So many requests on a day tell how reliably a device answers, and so many
# answers how strongly it is heard.
FEWEST_ASKED: Final = 8
FEWEST_ANSWERS: Final = 3
# Days a device needs with and without the repeater.
FEWEST_DAYS: Final = 3
# A chance of at most one in twenty that the days differ like this by themselves.
CHANCE: Final = 0.05
# Smaller differences are of no use to anybody, however certain they are.
ANSWERS_MATTER: Final = 0.05
STRENGTH_MATTERS: Final = 3.0


class Count(TypedDict):
    """What came of asking one device on one day."""

    asked: int
    # The signal strengths of the answers, heard directly and through a repeater.
    direct: list[int]
    repeater: list[int]


class Verdict(StrEnum):
    """What the trial says; the page has a text for each."""

    HELPS = "helps"
    HURTS = "hurts"
    # Better for one device and worse for another.
    MIXED = "mixed"
    NO_DIFFERENCE = "no_difference"
    UNCLEAR = "unclear"
    TOO_LITTLE = "too_little"


type Days = Sequence[tuple[bool, Mapping[str, Count]]]
# The value of each day; None where there is not enough for one.
type Series = list[float | None]


def answers(count: Count) -> int:
    """Return how many answers were heard."""
    return len(count["direct"]) + len(count["repeater"])


@dataclass(slots=True)
class _Difference:
    """One measure of one device, larger is better with the repeater."""

    values: Series
    on: float
    off: float

    @property
    def better(self) -> float:
        return self.on - self.off


def _split(values: Series, on: Sequence[bool]) -> tuple[list[float], list[float]]:
    known = [
        (v, with_it) for v, with_it in zip(values, on, strict=True) if v is not None
    ]
    return [v for v, with_it in known if with_it], [
        v for v, with_it in known if not with_it
    ]


def _difference(values: Series, on: Sequence[bool]) -> _Difference | None:
    """Return the measure if there are enough days of both kinds."""
    with_it, without = _split(values, on)
    if min(len(with_it), len(without)) < FEWEST_DAYS:
        return None
    return _Difference(values, fmean(with_it), fmean(without))


def _chances(series: Sequence[Series], on: Sequence[bool]) -> list[float]:
    """Return for each series how often chance alone does as well as the repeater.

    Compared is always the best series of an arrangement of the days, so a chance
    holds for all of them together.
    """
    spreads = [pstdev([v for v in values if v is not None]) for values in series]

    def size(values: Series, spread: float, arranged: Sequence[bool]) -> float:
        with_it, without = _split(values, arranged)
        if not spread or not with_it or not without:
            return 0.0
        return (fmean(with_it) - fmean(without)) / spread

    found = [size(*item, on) for item in zip(series, spreads, strict=True)]
    best = []
    for chosen in combinations(range(len(on)), sum(on)):
        arranged = [index in chosen for index in range(len(on))]
        best.append(
            max(size(*item, arranged) for item in zip(series, spreads, strict=True))
        )
    return [sum(one >= mine - 1e-9 for one in best) / len(best) for mine in found]


def _answered(count: Count | None) -> float | None:
    if count is None or count["asked"] < FEWEST_ASKED:
        return None
    return answers(count) / count["asked"]


def _strength(count: Count | None) -> float | None:
    if count is None or answers(count) < FEWEST_ANSWERS:
        return None
    return fmean((*count["direct"], *count["repeater"]))


def totals(days: Days, device_id: str, with_it: bool) -> dict[str, float | None]:
    """Return what the page shows for the days with or without the repeater."""
    counts = [c for on, c_of in days if on is with_it and (c := c_of.get(device_id))]
    direct = [dbm for count in counts for dbm in count["direct"]]
    repeated = [dbm for count in counts for dbm in count["repeater"]]
    heard = [*direct, *repeated]
    return {
        "asked": sum(count["asked"] for count in counts),
        "answered": len(heard),
        "repeated": len(repeated),
        "dbm": round(fmean(heard)) if heard else None,
    }


def _more_repeated(days: Days, device_id: str) -> bool:
    def share(with_it: bool) -> float:
        found = totals(days, device_id, with_it)
        return (found["repeated"] or 0) / (found["answered"] or 1)

    return share(True) > share(False)


def evaluate(days: Days, devices: Sequence[str]) -> tuple[Verdict, dict[str, Verdict]]:
    """Return what the trial says as a whole and for each device.

    ``days`` are only those on which the repeater was known to be on or off.
    """
    on = [with_it for with_it, _ in days]
    answered = {
        device_id: difference
        for device_id in devices
        if (
            difference := _difference(
                [_answered(counts.get(device_id)) for _, counts in days], on
            )
        )
    }
    if not answered:
        return Verdict.TOO_LITTLE, dict.fromkeys(devices, Verdict.TOO_LITTLE)
    strength = {
        device_id: difference
        for device_id in answered
        if (
            difference := _difference(
                [_strength(counts.get(device_id)) for _, counts in days], on
            )
        )
    }
    # Small changes of many devices only show in all of them together. Only days
    # with all of them: a day without the worst one would look better.
    each = [difference.values for difference in answered.values()]
    pooled = _difference(
        [
            None if None in day else fmean(v for v in day if v is not None)
            for day in zip(*each, strict=True)
        ],
        on,
    )
    everybody = [] if pooled is None else [pooled]
    by_answers = [*answered.values(), *everybody]
    chances = _chances([d.values for d in (*by_answers, *strength.values())], on)
    worse = _chances(
        [[None if v is None else -v for v in d.values] for d in by_answers], on
    )

    def certain(position: int) -> bool:
        return chances[position] <= CHANCE

    verdicts = dict.fromkeys(devices, Verdict.TOO_LITTLE)
    places = {device_id: len(by_answers) + i for i, device_id in enumerate(strength)}
    for position, (device_id, reached) in enumerate(answered.items()):
        louder = strength.get(device_id)
        weak = louder is not None and louder.off <= WEAK_ACTUATOR_DBM
        gain = louder.better if louder is not None else 0.0
        if worse[position] <= CHANCE and -reached.better >= ANSWERS_MATTER:
            verdict = Verdict.HURTS
        elif (certain(position) and reached.better >= ANSWERS_MATTER) or (
            weak
            and gain >= STRENGTH_MATTERS
            and certain(places[device_id])
            # Otherwise it has another reason.
            and _more_repeated(days, device_id)
        ):
            verdict = Verdict.HELPS
        elif abs(reached.better) < ANSWERS_MATTER and (
            not weak or gain < STRENGTH_MATTERS
        ):
            verdict = Verdict.NO_DIFFERENCE
        else:
            verdict = Verdict.UNCLEAR
        verdicts[device_id] = verdict

    found = set(verdicts.values())
    if pooled is not None:
        place = len(answered)
        if certain(place) and pooled.better >= ANSWERS_MATTER:
            found.add(Verdict.HELPS)
        if worse[place] <= CHANCE and -pooled.better >= ANSWERS_MATTER:
            found.add(Verdict.HURTS)
    if {Verdict.HELPS, Verdict.HURTS} <= found:
        return Verdict.MIXED, verdicts
    for verdict in (Verdict.HELPS, Verdict.HURTS):
        if verdict in found:
            return verdict, verdicts
    # A device nothing is known about could be the one that needs it.
    if found == {Verdict.NO_DIFFERENCE}:
        return Verdict.NO_DIFFERENCE, verdicts
    return Verdict.UNCLEAR, verdicts
