"""End-to-end allergen safety tests against the real menu.

These assert the property the product actually promises: a customer with a
recorded allergy cannot be shown, recommended, or sold a dish containing it.
"""

import json
from pathlib import Path

import pytest

from agent.allergens import item_allergen_conflicts
from agent.tools import (
    add_to_order,
    execute_tool,
    get_item_details,
    get_recommendations,
    search_menu,
)

MENU_PATH = Path(__file__).resolve().parents[2] / "menu.json"


def _all_items():
    menu = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    return [item for cat in menu["categories"] for item in cat["items"]]


def _items_with(allergen: str):
    return [i for i in _all_items() if allergen in i.get("allergens", [])]


class TestMenuFixture:
    """Guard the assumptions the rest of the suite relies on."""

    def test_menu_contains_nut_items(self):
        assert _items_with("nuts"), "menu must contain a nut item for these tests"

    def test_menu_uses_the_expected_allergen_vocabulary(self):
        vocab = {a for i in _all_items() for a in i.get("allergens", [])}
        assert vocab <= {"dairy", "fish", "gluten", "nuts"}


class TestSearchFiltering:
    def test_search_excludes_nut_items_for_a_peanut_allergy(self):
        results = search_menu(exclude_allergens=["peanuts"])
        assert results, "filter must not empty the whole menu"
        for item in results:
            assert "nuts" not in item["allergens"], item["name"]

    def test_search_without_exclusions_still_returns_nut_items(self):
        """Proves the filter is doing real work rather than the menu being empty."""
        unfiltered = search_menu()
        assert any("nuts" in i["allergens"] for i in unfiltered)

    def test_filter_actually_removes_something(self):
        before = len(search_menu())
        after = len(search_menu(exclude_allergens=["peanuts"]))
        assert after < before


class TestRecommendationFiltering:
    """Note: `get_recommendations` returns only the top 5 by score, and the
    unconditional 'popular'/'best-seller' boosts mean the nut-bearing dessert
    never reaches that cut. Asserting "no nuts in the top 5" would therefore
    pass even with the filter deleted. These tests use dairy and gluten, which
    are present in the top-ranked items, so each one genuinely fails if the
    filter is removed."""

    def test_dairy_exclusion_actually_changes_the_results(self):
        unfiltered = [i["name"] for i in get_recommendations("popular")]
        filtered = [i["name"] for i in get_recommendations("popular", exclude_allergens=["milk"])]
        assert filtered != unfiltered, "filter had no observable effect"
        assert set(filtered) < set(unfiltered)

    def test_no_recommendation_contains_an_excluded_allergen(self):
        for allergen, tag in (("milk", "dairy"), ("wheat", "gluten")):
            recs = get_recommendations("popular", exclude_allergens=[allergen])
            assert recs, f"{allergen}: filter emptied the recommendations entirely"
            for item in recs:
                assert tag not in item["allergens"], (allergen, item["name"])

    def test_unfiltered_recommendations_do_contain_those_allergens(self):
        """Proves the assertions above are not vacuous."""
        unfiltered = get_recommendations("popular")
        assert any("dairy" in i["allergens"] for i in unfiltered)

    def test_nut_items_are_never_recommended(self):
        for criteria in ("dessert", "popular", "vegetarian", ""):
            for item in get_recommendations(criteria, exclude_allergens=["peanuts"]):
                assert "nuts" not in item["allergens"], (criteria, item["name"])


class TestAddToOrderIsBlocked:
    def test_adding_a_nut_item_is_refused(self):
        nut_item = _items_with("nuts")[0]
        order: list[dict] = []
        result = add_to_order(order, nut_item["id"], exclude_allergens=["peanuts"])

        assert result["success"] is False
        assert result["blocked_reason"] == "allergen"
        assert "nuts" in result["conflicting_allergens"]
        assert order == [], "blocked item must not reach the cart"

    def test_a_safe_item_is_still_addable(self):
        safe = next(i for i in _all_items() if not item_allergen_conflicts(i, ["nuts"]))
        order: list[dict] = []
        result = add_to_order(order, safe["id"], exclude_allergens=["peanuts"])

        assert result["success"] is True
        assert len(order) == 1

    def test_no_allergy_means_the_nut_item_is_addable(self):
        nut_item = _items_with("nuts")[0]
        order: list[dict] = []
        assert add_to_order(order, nut_item["id"])["success"] is True


class TestItemDetailsWarn:
    def test_conflicting_item_is_flagged_not_hidden(self):
        nut_item = _items_with("nuts")[0]
        data = get_item_details(nut_item["id"], exclude_allergens=["peanuts"])
        assert data["allergen_conflict"] == ["nuts"]
        assert "UNSAFE" in data["allergen_warning"]

    def test_safe_item_carries_no_warning(self):
        safe = next(i for i in _all_items() if not item_allergen_conflicts(i, ["nuts"]))
        data = get_item_details(safe["id"], exclude_allergens=["peanuts"])
        assert "allergen_warning" not in data


class TestServerSideEnforcement:
    """The guarantee must not depend on the model passing the right argument."""

    def test_enforcement_applies_when_the_model_passes_nothing(self):
        result, _ = execute_tool("search_menu", {}, [], exclude_allergens=["peanuts"])
        for item in result["results"]:
            assert "nuts" not in item["allergens"]

    def test_model_cannot_narrow_the_restriction(self):
        """A model passing an empty exclude list must not clear the server's."""
        result, _ = execute_tool(
            "search_menu", {"exclude_allergens": []}, [], exclude_allergens=["peanuts"]
        )
        for item in result["results"]:
            assert "nuts" not in item["allergens"]

    def test_model_can_widen_the_restriction(self):
        result, _ = execute_tool(
            "search_menu",
            {"exclude_allergens": ["dairy"]},
            [],
            exclude_allergens=["peanuts"],
        )
        for item in result["results"]:
            assert "nuts" not in item["allergens"]
            assert "dairy" not in item["allergens"]

    def test_add_to_order_is_blocked_through_the_dispatcher(self):
        nut_item = _items_with("nuts")[0]
        order: list[dict] = []
        result, _ = execute_tool(
            "add_to_order", {"item_id": nut_item["id"]}, order, exclude_allergens=["peanuts"]
        )
        assert result["success"] is False
        assert order == []


class TestNoAllergyRegression:
    """A customer with no recorded allergy must see an unfiltered menu."""

    def test_all_available_items_are_reachable(self):
        available = [i for i in _all_items() if i.get("available", True)]
        assert len(search_menu()) == len(available)
