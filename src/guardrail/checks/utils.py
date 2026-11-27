from __future__ import annotations

from typing import Any, Iterator


def iter_strings(obj: Any) -> Iterator[str]:
    """Every string (keys and values) anywhere in a nested structure."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from iter_strings(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from iter_strings(v)


def find_values(obj: Any, key: str) -> Iterator[Any]:
    """Every value stored under `key` anywhere in a nested structure (lists are flattened)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                if isinstance(v, (list, tuple)):
                    yield from v
                else:
                    yield v
            yield from find_values(v, key)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from find_values(v, key)
