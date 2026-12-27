"""Fail-closed metadata predicates shared by graph and lexical retrieval."""
from typing import Any


def metadata_matches(metadata: dict | None, filters: dict | None) -> bool:
    if not filters:
        return True
    if not isinstance(filters, dict):
        return False
    metadata = metadata or {}
    for key, expected in filters.items():
        if key in ("$and", "$or"):
            if not isinstance(expected, list) or not expected:
                return False
            matches = [metadata_matches(metadata, part) if isinstance(part, dict) and part else False
                       for part in expected]
            if not (all(matches) if key == "$and" else any(matches)):
                return False
        elif not isinstance(key, str) or key.startswith("$"):
            return False
        elif key not in metadata:
            return False
        elif isinstance(expected, dict):
            if len(expected) != 1:
                return False
            operator, value = next(iter(expected.items()))
            actual = metadata.get(key)
            if operator == "$eq":
                if actual != value:
                    return False
            elif operator == "$ne":
                if key not in metadata or actual == value:
                    return False
            elif operator == "$in":
                if not isinstance(value, list) or key not in metadata or actual not in value:
                    return False
            else:
                return False
        elif metadata.get(key) != expected:
            return False
    return True
