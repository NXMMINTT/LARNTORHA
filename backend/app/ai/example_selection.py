"""Select a few trusted teaching examples for a Unicode/Thai text query."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from fractions import Fraction
from typing import Any

__all__ = ["select_examples"]

_EMPTY_TRIGRAMS: frozenset[str] = frozenset()


def _normalize(value: str) -> str:
    """Lowercase and remove all whitespace, without needing word segmentation."""
    return "".join(value.lower().split())


def _trigrams(value: Any) -> frozenset[str]:
    if not isinstance(value, str):
        return _EMPTY_TRIGRAMS
    normalized = _normalize(value)
    if not normalized:
        return _EMPTY_TRIGRAMS
    if len(normalized) < 3:
        return frozenset((normalized,))
    return frozenset(normalized[index : index + 3] for index in range(len(normalized) - 2))


def _similarity(query_trigrams: frozenset[str], text: Any) -> Fraction:
    text_trigrams = _trigrams(text)
    if not query_trigrams or not text_trigrams:
        return Fraction(0)
    shared = len(query_trigrams & text_trigrams)
    union = len(query_trigrams | text_trigrams)
    return Fraction(shared, union)


def _context_score(item_context: Any, context: Mapping[str, Any] | None) -> int:
    if not isinstance(context, Mapping) or not context:
        return 0
    if not isinstance(item_context, Mapping):
        return 0
    return sum(
        1 for key, value in context.items() if key in item_context and item_context[key] == value
    )


def select_examples(
    catalog: Iterable[Mapping[str, Any]],
    text: str,
    *,
    limit: int = 4,
    max_chars: int = 6500,
    context: Mapping[str, Any] | None = None,
    exclude_ids: Iterable[Any] = (),
) -> list[Mapping[str, Any]]:
    """Return up to ``limit`` ranked, eligible examples within ``max_chars``.

    Inputs are never mutated. The returned list is serialized exactly as
    ``json.dumps(result, ensure_ascii=False, separators=(",", ":"))`` when
    enforcing the character budget.
    """
    if limit <= 0 or max_chars < 2:
        return []

    excluded = set(exclude_ids)
    query_trigrams = _trigrams(text)
    seen_ids: set[Any] = set()
    ranked: list[tuple[Fraction, int, int, Mapping[str, Any]]] = []

    for index, item in enumerate(catalog):
        if not isinstance(item, Mapping):
            continue

        item_id = item.get("id")
        if item.get("eligible", True) is False:
            continue
        if item_id in excluded or item_id in seen_ids:
            continue
        seen_ids.add(item_id)

        ranked.append(
            (
                -_similarity(query_trigrams, item.get("text", "")),
                -_context_score(item.get("context"), context),
                index,
                item,
            )
        )

    ranked.sort(key=lambda entry: (entry[0], entry[1], entry[2]))

    selected: list[Mapping[str, Any]] = []
    for _, _, _, item in ranked:
        if len(selected) >= limit:
            break
        trial = [*selected, item]
        encoded = json.dumps(trial, ensure_ascii=False, separators=(",", ":"))
        if len(encoded) <= max_chars:
            selected = trial

    return selected
