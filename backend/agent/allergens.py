"""Allergen normalisation and menu-item conflict detection.

The menu tags items with a small canonical vocabulary — `dairy`, `fish`,
`gluten`, `nuts`. Customers describe allergies in their own words: "peanuts",
"milk", "shellfish", "I'm coeliac". Comparing those strings directly against
the menu's tags silently fails: an allergy recorded as "peanuts" never matches
an item tagged "nuts", so the filter passes everything through and looks like
it works.

Every allergy string is therefore mapped onto the canonical vocabulary before
anything is compared. Unrecognised terms are kept verbatim (lower-cased) so a
menu that later introduces a new allergen tag still matches exactly.
"""

from __future__ import annotations

from typing import Any, Iterable

# Canonical tags. The current menu only uses the first four; the rest are here
# so a customer reporting them is still handled coherently if the menu grows.
CANONICAL_ALLERGENS = frozenset(
    {"dairy", "fish", "gluten", "nuts", "shellfish", "egg", "soy", "sesame"}
)

# A term may map to more than one canonical allergen — "seafood" in everyday
# use covers both fish and shellfish, so it blocks both.
_SYNONYMS: dict[str, tuple[str, ...]] = {
    # nuts
    "nut": ("nuts",),
    "nuts": ("nuts",),
    "peanut": ("nuts",),
    "peanuts": ("nuts",),
    "groundnut": ("nuts",),
    "groundnuts": ("nuts",),
    "tree nut": ("nuts",),
    "tree nuts": ("nuts",),
    "treenut": ("nuts",),
    "treenuts": ("nuts",),
    "almond": ("nuts",),
    "cashew": ("nuts",),
    "pistachio": ("nuts",),
    "walnut": ("nuts",),
    "hazelnut": ("nuts",),
    "pecan": ("nuts",),
    # dairy
    "dairy": ("dairy",),
    "milk": ("dairy",),
    "lactose": ("dairy",),
    "lactose intolerant": ("dairy",),
    "cheese": ("dairy",),
    "butter": ("dairy",),
    "cream": ("dairy",),
    "ghee": ("dairy",),
    "paneer": ("dairy",),
    "yoghurt": ("dairy",),
    "yogurt": ("dairy",),
    "curd": ("dairy",),
    # gluten
    "gluten": ("gluten",),
    "wheat": ("gluten",),
    "flour": ("gluten",),
    "barley": ("gluten",),
    "rye": ("gluten",),
    "celiac": ("gluten",),
    "coeliac": ("gluten",),
    # fish and shellfish, kept distinct
    "fish": ("fish",),
    "shellfish": ("shellfish",),
    "shrimp": ("shellfish",),
    "prawn": ("shellfish",),
    "crab": ("shellfish",),
    "lobster": ("shellfish",),
    "seafood": ("fish", "shellfish"),
    # others
    "egg": ("egg",),
    "eggs": ("egg",),
    "soy": ("soy",),
    "soya": ("soy",),
    "soybean": ("soy",),
    "sesame": ("sesame",),
}


def normalize_allergen(value: Any) -> set[str]:
    """Map one free-text allergen term onto canonical tags."""
    if not isinstance(value, str):
        return set()

    term = value.strip().lower().strip(".,!?;:")
    if not term:
        return set()

    # Strip a leading "allergic to " / "allergy to " if the model stored a phrase.
    for prefix in ("allergic to ", "allergy to ", "no ", "avoid "):
        if term.startswith(prefix):
            term = term[len(prefix):].strip()

    if term in _SYNONYMS:
        return set(_SYNONYMS[term])

    # Try a naive singular form ("almonds" -> "almond").
    if term.endswith("s") and term[:-1] in _SYNONYMS:
        return set(_SYNONYMS[term[:-1]])

    # Unknown term: keep it verbatim so it can still match a menu tag exactly.
    return {term}


def normalize_allergens(values: Any) -> set[str]:
    """Map a collection of free-text allergen terms onto canonical tags."""
    if values is None:
        return set()
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, Iterable):
        return set()

    out: set[str] = set()
    for value in values:
        out |= normalize_allergen(value)
    return out


def _item_allergens(item: Any) -> list[str]:
    """Read the allergens off a MenuItem model or its dict form."""
    if isinstance(item, dict):
        raw = item.get("allergens") or []
    else:
        raw = getattr(item, "allergens", None) or []
    return [a for a in raw if isinstance(a, str)]


def item_allergen_conflicts(item: Any, excluded: Any) -> list[str]:
    """Return the canonical allergens this item carries that the customer avoids.

    Empty list means the item is safe with respect to `excluded`.
    """
    blocked = normalize_allergens(excluded)
    if not blocked:
        return []
    present = normalize_allergens(_item_allergens(item))
    return sorted(present & blocked)


def is_item_safe(item: Any, excluded: Any) -> bool:
    """True when the item carries none of the excluded allergens."""
    return not item_allergen_conflicts(item, excluded)
