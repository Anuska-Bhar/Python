"""Exclusion + history-aware Secret Santa pairing."""
import random
import json
import logging
from pathlib import Path

logger = logging.getLogger("secret_santa.matching")


class MatchingError(Exception):
    pass


def load_history(path: Path) -> list[dict]:
    return json.load(open(path, encoding="utf-8")) if path.exists() else []


def save_history(path: Path, history: list[dict], new_round: dict) -> None:
    history.append(new_round)
    json.dump(history, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)


def _forbidden_pairs(participants: list[dict], history: list[dict], lookback_years: int) -> set[tuple[str, str]]:
    """Pairs that can't be matched: self, same exclude_group, or matched in recent history."""
    forbidden = {
        (a["email"], b["email"])
        for a in participants for b in participants
        if a["email"] == b["email"] or (a.get("exclude_group") and a["exclude_group"] == b.get("exclude_group"))
    }
    for round_record in (history[-lookback_years:] if lookback_years > 0 else []):
        forbidden.update((x["giver_email"], x["receiver_email"]) for x in round_record.get("assignments", []))
    return forbidden


def assign_secret_santas(participants, history=None, lookback_years=2, max_attempts=2000, seed=None):
    """Randomized retry until a valid (exclusion-safe, repeat-safe) shuffle is found."""
    if len(participants) < 3:
        raise MatchingError("Need at least 3 participants (any exclusion needs 4+).")
    if len(participants) == 3 and any(p.get("exclude_group") for p in participants):
        raise MatchingError("3 participants with an exclusion is unsolvable — add a 4th or drop the exclusion.")

    forbidden = _forbidden_pairs(participants, history or [], lookback_years)
    rng = random.Random(seed)
    receivers = list(participants)

    for attempt in range(1, max_attempts + 1):
        rng.shuffle(receivers)
        if all((g["email"], r["email"]) not in forbidden for g, r in zip(participants, receivers)):
            logger.info("Valid assignment found on attempt %d", attempt)
            return [{"giver": g["name"], "giver_email": g["email"],
                     "receiver": r["name"], "receiver_email": r["email"]}
                    for g, r in zip(participants, receivers)]

    raise MatchingError(f"No valid assignment after {max_attempts} attempts — exclusions/lookback too strict.")