"""Tests for allergen normalisation and menu-item conflict detection."""

import pytest

from agent.allergens import (
    is_item_safe,
    item_allergen_conflicts,
    normalize_allergen,
    normalize_allergens,
)


class TestNormalisation:
    """The menu tags items with dairy/fish/gluten/nuts. Customers do not talk
    like that, so free text has to be mapped onto that vocabulary."""

    @pytest.mark.parametrize(
        "term,expected",
        [
            ("peanuts", {"nuts"}),
            ("peanut", {"nuts"}),
            ("Peanuts", {"nuts"}),
            ("  PEANUTS  ", {"nuts"}),
            ("groundnuts", {"nuts"}),
            ("cashews", {"nuts"}),
            ("tree nuts", {"nuts"}),
            ("milk", {"dairy"}),
            ("lactose", {"dairy"}),
            ("paneer", {"dairy"}),
            ("wheat", {"gluten"}),
            ("coeliac", {"gluten"}),
            ("fish", {"fish"}),
            ("shrimp", {"shellfish"}),
        ],
    )
    def test_synonyms_map_to_canonical_tags(self, term, expected):
        assert normalize_allergen(term) == expected

    def test_peanuts_matches_the_menus_nuts_tag(self):
        """The exact bug this module exists to prevent."""
        assert "nuts" in normalize_allergen("peanuts")

    def test_seafood_blocks_both_fish_and_shellfish(self):
        assert normalize_allergen("seafood") == {"fish", "shellfish"}

    def test_phrasing_is_stripped(self):
        assert normalize_allergen("allergic to peanuts") == {"nuts"}
        assert normalize_allergen("no dairy") == {"dairy"}

    def test_unknown_terms_are_preserved_verbatim(self):
        assert normalize_allergen("mustard") == {"mustard"}

    def test_non_strings_are_ignored(self):
        assert normalize_allergen(None) == set()
        assert normalize_allergen(42) == set()
        assert normalize_allergens(None) == set()
        assert normalize_allergens([None, "peanuts", 7]) == {"nuts"}

    def test_a_bare_string_is_accepted(self):
        assert normalize_allergens("peanuts") == {"nuts"}


class TestConflictDetection:
    NUT_ITEM = {"id": "d-1", "name": "Pistachio Kulfi", "allergens": ["dairy", "nuts"]}
    SAFE_ITEM = {"id": "s-2", "name": "Chicken Seekh Kebab", "allergens": []}

    def test_nut_allergy_conflicts_with_a_nut_item(self):
        assert item_allergen_conflicts(self.NUT_ITEM, ["peanuts"]) == ["nuts"]

    def test_safe_item_has_no_conflicts(self):
        assert item_allergen_conflicts(self.SAFE_ITEM, ["peanuts"]) == []
        assert is_item_safe(self.SAFE_ITEM, ["peanuts"])

    def test_multiple_conflicts_are_all_reported(self):
        assert item_allergen_conflicts(self.NUT_ITEM, ["milk", "cashews"]) == [
            "dairy",
            "nuts",
        ]

    def test_no_exclusions_means_nothing_conflicts(self):
        assert item_allergen_conflicts(self.NUT_ITEM, []) == []
        assert item_allergen_conflicts(self.NUT_ITEM, None) == []

    def test_item_without_an_allergens_key_is_safe(self):
        assert is_item_safe({"id": "x", "name": "Water"}, ["nuts"])
