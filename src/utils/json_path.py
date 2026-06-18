from __future__ import annotations

import re
from typing import Any

_TOKEN_RE = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


def get_by_path(data: Any, path: str, default: Any = None) -> Any:
    """Read nested values from dict/list using dot path and [index]."""
    if not path:
        return data

    current = data
    for match in _TOKEN_RE.finditer(path):
        key_token, index_token = match.groups()
        if key_token is not None:
            if not isinstance(current, dict) or key_token not in current:
                return default
            current = current[key_token]
            continue

        idx = int(index_token)
        if not isinstance(current, list) or idx >= len(current):
            return default
        current = current[idx]

    return current
