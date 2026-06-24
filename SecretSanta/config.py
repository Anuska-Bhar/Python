"""Loads and validates participants.json before any matching/sending happens."""
import json
import re
from pathlib import Path

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ConfigError(Exception):
    pass


def load_participants_config(path: Path) -> dict:
    if not path.exists():
        raise ConfigError(f"{path} not found. Copy participants.json.example and fill it in.")
    try:
        data = json.load(open(path, encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"Invalid JSON: {e}") from e
    _validate(data.get("participants", []))
    return data


def _validate(participants: list[dict]) -> None:
    if len(participants) < 3:
        raise ConfigError(f"Found {len(participants)} participant(s); need at least 3.")

    seen, groups = set(), {}
    for p in participants:
        name, email = p.get("name"), p.get("email")
        if not name or not isinstance(name, str):
            raise ConfigError(f"Participant missing a valid 'name': {p!r}")
        if not email or not EMAIL_RE.match(email):
            raise ConfigError(f"'{name}' has a missing/malformed email: {email!r}")
        if email in seen:
            raise ConfigError(f"Duplicate email: {email}")
        seen.add(email)

        group = p.get("exclude_group")
        if group is not None:
            if not isinstance(group, str):
                raise ConfigError(f"'{name}' has a non-string exclude_group: {group!r}")
            groups[group] = groups.get(group, 0) + 1

    lonely = [g for g, n in groups.items() if n == 1]
    if lonely:
        raise ConfigError(f"exclude_group(s) {lonely} have only one member — likely a typo.")