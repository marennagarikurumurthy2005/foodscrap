from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import json
import logging
import math
import os
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse, urlunparse

from bs4 import BeautifulSoup
from django.db import transaction
from pydantic import BaseModel, ConfigDict, Field, ValidationError
import requests

from recipes.models import RecipeRecord

try:
    from langchain_core.prompts import ChatPromptTemplate
except Exception:  # pragma: no cover
    ChatPromptTemplate = None

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
except Exception:  # pragma: no cover
    ChatGoogleGenerativeAI = None

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROMPTS_DIR = PROJECT_ROOT / "prompts"
SCRAPE_TEXT_LIMIT = 18000
REQUEST_TIMEOUT_SEC = 20
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/135.0 Safari/537.36"
)
MEASUREMENT_UNITS = {
    "teaspoon", "teaspoons", "tsp", "tablespoon", "tablespoons", "tbsp",
    "cup", "cups", "ounce", "ounces", "oz", "pound", "pounds", "lb", "lbs",
    "gram", "grams", "g", "kilogram", "kilograms", "kg", "milliliter",
    "milliliters", "ml", "liter", "liters", "l", "clove", "cloves", "slice",
    "slices", "can", "cans", "package", "packages", "packet", "packets",
    "piece", "pieces", "stick", "sticks", "sprig", "sprigs", "bunch",
    "bunches", "fillet", "fillets", "loaf",
}
UNIT_ALIASES = {
    "tablespoons": "tbsp", "tablespoon": "tbsp", "teaspoons": "tsp",
    "teaspoon": "tsp", "cups": "cup", "ounces": "oz", "ounce": "oz",
    "pounds": "lb", "pound": "lb", "grams": "g", "gram": "g",
    "milliliters": "ml", "milliliter": "ml", "liters": "l", "liter": "l",
    "slices": "slice", "cloves": "clove", "sticks": "stick", "cans": "can",
    "packages": "package", "packets": "packet", "pieces": "piece",
    "sprigs": "sprig", "bunches": "bunch", "fillets": "fillet",
}
SHOPPING_CATEGORY_KEYWORDS = {
    "produce": ["onion", "garlic", "tomato", "spinach", "lettuce", "cilantro", "parsley", "basil", "carrot", "carrots", "peas", "pepper", "potato", "lime", "lemon", "avocado", "ginger", "mushroom", "cucumber", "apple", "banana", "broccoli", "cauliflower"],
    "dairy": ["milk", "cream", "cheese", "butter", "yogurt", "egg", "parmesan", "mozzarella", "cheddar"],
    "bakery": ["bread", "bun", "roll", "tortilla", "bagel", "pita", "brioche", "loaf"],
    "protein": ["chicken", "beef", "pork", "turkey", "tofu", "shrimp", "salmon", "tuna", "beans", "lentils", "sausage"],
    "pantry": ["peanut butter", "tamari", "sesame oil", "avocado oil", "oil", "olive oil", "flour", "sugar", "rice", "pasta", "salt", "vinegar", "broth", "stock", "soy sauce", "mustard", "ketchup", "mayo", "mayonnaise", "tomato paste", "coconut milk", "breadcrumbs", "oats"],
    "spices": ["paprika", "cumin", "oregano", "thyme", "cinnamon", "pepper flakes", "garam masala", "turmeric", "nutmeg", "chili", "coriander", "black pepper"],
    "frozen": ["frozen", "ice cream"],
}
SUBSTITUTION_RULES = [
    (["butter"], "Replace butter with olive oil for a lighter, dairy-free option."),
    (["cream", "milk"], "Swap dairy milk or cream with unsweetened oat milk for a lactose-friendly version."),
    (["cheese"], "Use a plant-based cheese or a sharper cheese in a smaller amount to change the richness."),
    (["white bread"], "Trade white bread for sourdough or whole wheat for extra texture and fiber."),
    (["pasta"], "Use chickpea or lentil pasta for a protein boost."),
    (["sugar"], "Reduce the sugar slightly or use maple syrup for a warmer sweetness."),
    (["flour"], "Use a 1:1 gluten-free flour blend if you need a gluten-free version."),
    (["beef"], "Replace beef with mushrooms or lentils for a vegetarian spin."),
    (["chicken"], "Swap chicken for chickpeas or tofu if you want a meat-free variation."),
    (["egg"], "Use a flax egg or an extra spoon of yogurt where the texture allows."),
]
RELATED_DISHES = {
    "sandwich": ["Tomato Soup", "Simple Green Salad", "Crispy Oven Fries"],
    "pasta": ["Garlic Bread", "Caesar Salad", "Roasted Vegetables"],
    "curry": ["Steamed Basmati Rice", "Cucumber Raita", "Warm Naan"],
    "fried rice": ["Cucumber Salad", "Vegetable Dumplings", "Miso Soup"],
    "soup": ["Grilled Cheese Sandwich", "Herb Croutons", "Roasted Vegetable Salad"],
    "salad": ["Lemon Herb Chicken", "Tomato Basil Soup", "Roasted Sweet Potatoes"],
    "burger": ["Sweet Potato Fries", "Coleslaw", "Pickled Onions"],
    "taco": ["Mexican Rice", "Black Beans", "Corn Salad"],
    "stir fry": ["Jasmine Rice", "Sesame Cucumbers", "Miso Soup"],
}
CUISINE_PAIRINGS = {
    "american": ["Roasted Corn Salad", "Tomato Soup", "Crispy Potato Wedges"],
    "italian": ["Caesar Salad", "Garlic Green Beans", "Bruschetta"],
    "mexican": ["Cilantro Lime Rice", "Charred Corn Salad", "Black Beans"],
    "indian": ["Jeera Rice", "Cucumber Raita", "Masala Roasted Potatoes"],
    "thai": ["Sticky Rice", "Papaya Salad", "Coconut Soup"],
    "mediterranean": ["Greek Salad", "Hummus Plate", "Lemon Potatoes"],
}


class RecipeProcessingError(Exception):
    pass


@dataclass
class ScrapedPage:
    url: str
    title: str
    description: str
    raw_text: str
    ingredient_candidates: list[str]
    instruction_candidates: list[str]
    schema_recipe: dict[str, Any]
    schema_nutrition: dict[str, Any]


class IngredientSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    quantity: str = ""
    unit: str = ""
    item: str


class RecipeStructureSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str
    cuisine: str = ""
    prep_time: str = ""
    cook_time: str = ""
    total_time: str = ""
    servings: int | None = None
    difficulty: str = "medium"
    ingredients: list[IngredientSchema] = Field(default_factory=list)
    instructions: list[str] = Field(default_factory=list)


class NutritionSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    calories: int | None = None
    protein: str = ""
    carbs: str = ""
    fat: str = ""


class EnhancementSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    substitutions: list[str] = Field(default_factory=list)
    shopping_list: dict[str, list[str]] = Field(default_factory=dict)
    related_recipes: list[str] = Field(default_factory=list)


class MealPlanSchema(BaseModel):
    model_config = ConfigDict(extra="ignore")

    combined_shopping_list: dict[str, list[IngredientSchema]] = Field(default_factory=dict)
    meal_schedule: list[str] = Field(default_factory=list)
    prep_tips: list[str] = Field(default_factory=list)


def serialize_recipe(recipe: RecipeRecord) -> dict[str, Any]:
    return {
        "id": recipe.id,
        "url": recipe.url,
        "title": recipe.title,
        "cuisine": recipe.cuisine,
        "prep_time": recipe.prep_time,
        "cook_time": recipe.cook_time,
        "total_time": recipe.total_time,
        "servings": recipe.servings,
        "difficulty": recipe.difficulty,
        "ingredients": recipe.ingredients,
        "instructions": recipe.instructions,
        "nutrition_estimate": recipe.nutrition_estimate,
        "substitutions": recipe.substitutions,
        "shopping_list": recipe.shopping_list,
        "related_recipes": recipe.related_recipes,
        "created_at": recipe.created_at.isoformat(),
        "updated_at": recipe.updated_at.isoformat(),
    }


def process_recipe_url(url: str) -> RecipeRecord:
    scraped_page = scrape_recipe_page(url)
    recipe_payload = build_recipe_payload(scraped_page)
    return save_recipe_payload(recipe_payload)


def build_recipe_payload(scraped_page: ScrapedPage) -> dict[str, Any]:
    structure, provider = extract_recipe_structure(scraped_page)
    nutrition = generate_nutrition_estimate(scraped_page, structure)
    enhancements = generate_recipe_enhancements(scraped_page, structure)

    payload = {
        "url": scraped_page.url,
        "source_domain": urlparse(scraped_page.url).netloc,
        "title": structure.title.strip() or scraped_page.title,
        "cuisine": structure.cuisine.strip(),
        "prep_time": structure.prep_time.strip(),
        "cook_time": structure.cook_time.strip(),
        "total_time": structure.total_time.strip(),
        "servings": structure.servings,
        "difficulty": normalize_difficulty(structure.difficulty),
        "ingredients": [normalize_ingredient_dict(item.model_dump()) for item in structure.ingredients],
        "instructions": [clean_text(step) for step in structure.instructions if clean_text(step)],
        "nutrition_estimate": nutrition.model_dump(),
        "substitutions": [clean_text(item) for item in enhancements.substitutions if clean_text(item)][:3],
        "shopping_list": normalize_shopping_list(enhancements.shopping_list),
        "related_recipes": [clean_text(item) for item in enhancements.related_recipes if clean_text(item)][:3],
        "raw_scraped_text": scraped_page.raw_text,
        "raw_scraped_payload": {
            "title": scraped_page.title,
            "description": scraped_page.description,
            "ingredient_candidates": scraped_page.ingredient_candidates[:40],
            "instruction_candidates": scraped_page.instruction_candidates[:40],
            "schema_recipe": scraped_page.schema_recipe,
            "schema_nutrition": scraped_page.schema_nutrition,
        },
        "llm_provider": provider,
    }
    if not payload["ingredients"] or not payload["instructions"]:
        raise RecipeProcessingError("The page did not contain enough recipe structure to extract ingredients and instructions.")
    if not payload["shopping_list"]:
        payload["shopping_list"] = fallback_shopping_list(payload["ingredients"])
    if not payload["related_recipes"]:
        payload["related_recipes"] = fallback_related_recipes(payload["title"], payload["cuisine"])
    if not payload["substitutions"]:
        payload["substitutions"] = fallback_substitutions(payload["ingredients"])
    if not payload["nutrition_estimate"].get("calories"):
        payload["nutrition_estimate"] = fallback_nutrition_estimate(payload["ingredients"], payload.get("servings")).model_dump()
    return payload


def save_recipe_payload(payload: dict[str, Any]) -> RecipeRecord:
    with transaction.atomic():
        recipe, _ = RecipeRecord.objects.update_or_create(
            url=payload["url"],
            defaults={
                "source_domain": payload.get("source_domain", ""),
                "title": payload.get("title", ""),
                "cuisine": payload.get("cuisine", ""),
                "prep_time": payload.get("prep_time", ""),
                "cook_time": payload.get("cook_time", ""),
                "total_time": payload.get("total_time", ""),
                "servings": payload.get("servings"),
                "difficulty": payload.get("difficulty", ""),
                "ingredients": payload.get("ingredients", []),
                "instructions": payload.get("instructions", []),
                "nutrition_estimate": payload.get("nutrition_estimate", {}),
                "substitutions": payload.get("substitutions", []),
                "shopping_list": payload.get("shopping_list", {}),
                "related_recipes": payload.get("related_recipes", []),
                "raw_scraped_text": payload.get("raw_scraped_text", ""),
                "raw_scraped_payload": payload.get("raw_scraped_payload", {}),
                "llm_provider": payload.get("llm_provider", ""),
            },
        )
    return recipe


def get_recipe_history() -> list[RecipeRecord]:
    return list(RecipeRecord.objects.all().order_by("-updated_at"))


def generate_meal_plan(recipe_ids: list[int]) -> dict[str, Any]:
    recipes = list(RecipeRecord.objects.filter(id__in=recipe_ids).order_by("id"))
    if len(recipes) != len(set(recipe_ids)):
        raise RecipeProcessingError("One or more selected recipes could not be found.")
    llm_output = generate_meal_plan_with_llm(recipes)
    if llm_output:
        combined_shopping_list = {
            category: [normalize_ingredient_dict(item.model_dump()) for item in items]
            for category, items in llm_output.combined_shopping_list.items()
        }
        meal_schedule = [clean_text(item) for item in llm_output.meal_schedule if clean_text(item)]
        prep_tips = [clean_text(item) for item in llm_output.prep_tips if clean_text(item)]
    else:
        combined_shopping_list = merge_ingredients_for_meal_plan(recipes)
        meal_schedule = [f"Day {index + 1}: {recipe.title}" for index, recipe in enumerate(recipes)]
        prep_tips = build_meal_prep_tips(recipes, combined_shopping_list)
    return {
        "recipe_ids": recipe_ids,
        "recipes": [{"id": recipe.id, "title": recipe.title, "servings": recipe.servings, "cuisine": recipe.cuisine} for recipe in recipes],
        "combined_shopping_list": combined_shopping_list,
        "meal_schedule": meal_schedule,
        "prep_tips": prep_tips,
    }


def scrape_recipe_page(url: str) -> ScrapedPage:
    normalized_input = normalize_url(url)
    try:
        response = requests.get(
            normalized_input,
            headers={"User-Agent": DEFAULT_USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
            timeout=REQUEST_TIMEOUT_SEC,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RecipeProcessingError(f"Could not fetch the recipe page: {exc}") from exc

    content_type = (response.headers.get("Content-Type") or "").lower()
    if "html" not in content_type:
        raise RecipeProcessingError("The URL did not return an HTML recipe page.")

    soup = BeautifulSoup(response.text, "html.parser")
    schema_recipe = extract_schema_recipe(soup)
    schema_nutrition = schema_recipe.get("nutrition") if isinstance(schema_recipe, dict) else {}
    title = clean_text(
        schema_recipe.get("name")
        or (soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else "")
        or (soup.title.get_text(" ", strip=True) if soup.title else "")
    )
    description = clean_text(
        schema_recipe.get("description")
        or get_meta_content(soup, "description")
        or get_meta_content(soup, "og:description", attribute="property")
    )
    ingredient_candidates = extract_ingredient_candidates(schema_recipe, soup)
    instruction_candidates = extract_instruction_candidates(schema_recipe, soup)
    raw_text = build_scrape_text(title, description, ingredient_candidates, instruction_candidates, soup)
    canonical_url = extract_canonical_url(soup, response.url) or response.url

    return ScrapedPage(
        url=normalize_url(canonical_url),
        title=title,
        description=description,
        raw_text=raw_text,
        ingredient_candidates=ingredient_candidates,
        instruction_candidates=instruction_candidates,
        schema_recipe=schema_recipe,
        schema_nutrition=schema_nutrition if isinstance(schema_nutrition, dict) else {},
    )


def extract_recipe_structure(scraped_page: ScrapedPage) -> tuple[RecipeStructureSchema, str]:
    llm_payload = invoke_llm_prompt(
        "recipe_extraction.txt",
        {
            "url": scraped_page.url,
            "title": scraped_page.title,
            "description": scraped_page.description,
            "schema_recipe": safe_json_dump(scraped_page.schema_recipe),
            "ingredient_candidates": safe_json_dump(scraped_page.ingredient_candidates),
            "instruction_candidates": safe_json_dump(scraped_page.instruction_candidates),
            "scraped_text": scraped_page.raw_text,
        },
    )
    if llm_payload:
        try:
            structure = RecipeStructureSchema.model_validate(llm_payload)
            if structure.ingredients and structure.instructions:
                return structure, "gemini"
        except ValidationError:
            logger.exception("Recipe extraction validation failed. Falling back to schema extraction.")
    return fallback_recipe_structure(scraped_page), "fallback"


def generate_nutrition_estimate(scraped_page: ScrapedPage, structure: RecipeStructureSchema) -> NutritionSchema:
    llm_payload = invoke_llm_prompt(
        "nutrition_estimation.txt",
        {
            "url": scraped_page.url,
            "title": structure.title,
            "servings": structure.servings or "",
            "ingredients": safe_json_dump([item.model_dump() for item in structure.ingredients]),
            "instructions": safe_json_dump(structure.instructions),
            "schema_nutrition": safe_json_dump(scraped_page.schema_nutrition),
        },
    )
    if llm_payload:
        try:
            return NutritionSchema.model_validate(llm_payload)
        except ValidationError:
            logger.exception("Nutrition estimate validation failed. Falling back to heuristics.")
    return fallback_nutrition_estimate([item.model_dump() for item in structure.ingredients], structure.servings, scraped_page.schema_nutrition)


def generate_recipe_enhancements(scraped_page: ScrapedPage, structure: RecipeStructureSchema) -> EnhancementSchema:
    llm_payload = invoke_llm_prompt(
        "substitution_generation.txt",
        {
            "url": scraped_page.url,
            "title": structure.title,
            "cuisine": structure.cuisine,
            "ingredients": safe_json_dump([item.model_dump() for item in structure.ingredients]),
            "instructions": safe_json_dump(structure.instructions),
            "description": scraped_page.description,
        },
    )
    if llm_payload:
        try:
            return EnhancementSchema.model_validate(llm_payload)
        except ValidationError:
            logger.exception("Enhancement validation failed. Falling back to heuristics.")
    ingredient_dicts = [item.model_dump() for item in structure.ingredients]
    return EnhancementSchema(
        substitutions=fallback_substitutions(ingredient_dicts),
        shopping_list=fallback_shopping_list(ingredient_dicts),
        related_recipes=fallback_related_recipes(structure.title, structure.cuisine),
    )


def generate_meal_plan_with_llm(recipes: list[RecipeRecord]) -> MealPlanSchema | None:
    llm_payload = invoke_llm_prompt(
        "meal_planner.txt",
        {
            "recipes": safe_json_dump(
                [
                    {"id": recipe.id, "title": recipe.title, "cuisine": recipe.cuisine, "servings": recipe.servings, "ingredients": recipe.ingredients, "shopping_list": recipe.shopping_list}
                    for recipe in recipes
                ]
            ),
        },
    )
    if not llm_payload:
        return None
    try:
        return MealPlanSchema.model_validate(llm_payload)
    except ValidationError:
        logger.exception("Meal plan validation failed. Falling back to deterministic merge.")
        return None


def fallback_recipe_structure(scraped_page: ScrapedPage) -> RecipeStructureSchema:
    schema = scraped_page.schema_recipe or {}
    ingredients = [normalize_ingredient_dict(parse_ingredient_line(item)) for item in schema.get("recipeIngredient", []) or scraped_page.ingredient_candidates]
    instructions = schema.get("recipeInstructions") or scraped_page.instruction_candidates
    prep_time = humanize_duration(schema.get("prepTime", ""))
    cook_time = humanize_duration(schema.get("cookTime", ""))
    total_time = humanize_duration(schema.get("totalTime", ""))
    servings = parse_servings(schema.get("recipeYield"))
    if not total_time:
        total_time = infer_total_time(prep_time, cook_time)
    if not prep_time and not cook_time and total_time:
        prep_time = total_time
    cleaned_ingredients = [IngredientSchema(**item) for item in ingredients if item.get("item")]
    cleaned_instructions = [clean_text(item) for item in instructions if clean_text(item)]
    difficulty = guess_difficulty(cleaned_ingredients, cleaned_instructions, total_time)
    return RecipeStructureSchema(
        title=schema.get("name") or scraped_page.title or "Untitled Recipe",
        cuisine=clean_text(schema.get("recipeCuisine") or infer_cuisine(scraped_page)),
        prep_time=prep_time,
        cook_time=cook_time,
        total_time=total_time,
        servings=servings,
        difficulty=difficulty,
        ingredients=cleaned_ingredients,
        instructions=cleaned_instructions,
    )


def fallback_nutrition_estimate(
    ingredients: list[dict[str, Any]],
    servings: int | None,
    schema_nutrition: dict[str, Any] | None = None,
) -> NutritionSchema:
    schema_nutrition = schema_nutrition or {}
    calories = parse_int(schema_nutrition.get("calories"))
    protein = stringify_macro(schema_nutrition.get("proteinContent"))
    carbs = stringify_macro(schema_nutrition.get("carbohydrateContent"))
    fat = stringify_macro(schema_nutrition.get("fatContent"))
    if calories and protein and carbs and fat:
        return NutritionSchema(calories=calories, protein=protein, carbs=carbs, fat=fat)

    total_calories = total_protein = total_carbs = total_fat = 0.0
    for ingredient in ingredients:
        quantity = parse_quantity_value(ingredient.get("quantity", "")) or 1.0
        item = (ingredient.get("item") or "").lower()
        unit = normalize_unit(ingredient.get("unit", ""))
        estimate = estimate_macros_for_ingredient(item, quantity, unit)
        total_calories += estimate["calories"]
        total_protein += estimate["protein"]
        total_carbs += estimate["carbs"]
        total_fat += estimate["fat"]

    divisor = max(servings or 1, 1)
    return NutritionSchema(
        calories=max(1, int(round(total_calories / divisor))),
        protein=f"{max(1, int(round(total_protein / divisor)))}g",
        carbs=f"{max(1, int(round(total_carbs / divisor)))}g",
        fat=f"{max(1, int(round(total_fat / divisor)))}g",
    )


def fallback_substitutions(ingredients: list[dict[str, Any]]) -> list[str]:
    items = [clean_text(ingredient.get("item", "")).lower() for ingredient in ingredients if clean_text(ingredient.get("item", ""))]
    suggestions: list[str] = []
    for keywords, suggestion in SUBSTITUTION_RULES:
        if any(ingredient_has_keyword(items, keyword) for keyword in keywords) and suggestion not in suggestions:
            suggestions.append(suggestion)
        if len(suggestions) == 3:
            break
    for suggestion in [
        "Season with fresh herbs or citrus at the end if you want a brighter finish.",
        "Use a whole-grain base where possible to make the dish more filling.",
        "Add extra vegetables from the same flavor family if you want more volume without changing the dish too much.",
    ]:
        if len(suggestions) == 3:
            break
        if suggestion not in suggestions:
            suggestions.append(suggestion)
    return suggestions[:3]


def fallback_shopping_list(ingredients: list[dict[str, Any]]) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for ingredient in ingredients:
        item = clean_text(ingredient.get("item", ""))
        if item:
            category = categorize_item(item)
            if item not in grouped[category]:
                grouped[category].append(item)
    return normalize_shopping_list(grouped)


def fallback_related_recipes(title: str, cuisine: str) -> list[str]:
    title_lower = title.lower()
    for keyword, suggestions in RELATED_DISHES.items():
        if keyword in title_lower:
            return suggestions[:3]
    cuisine_lower = cuisine.lower()
    for key, suggestions in CUISINE_PAIRINGS.items():
        if key in cuisine_lower:
            return suggestions[:3]
    return ["Seasonal Salad", "Simple Soup", "Roasted Vegetables"]


def merge_ingredients_for_meal_plan(recipes: list[RecipeRecord]) -> dict[str, list[dict[str, str]]]:
    merged: dict[str, dict[tuple[str, str], dict[str, Any]]] = defaultdict(dict)
    for recipe in recipes:
        for ingredient in recipe.ingredients:
            item = clean_text(ingredient.get("item", ""))
            if not item:
                continue
            category = categorize_item(item)
            unit = normalize_unit(ingredient.get("unit", ""))
            key = (item.lower(), unit)
            current = merged[category].get(key)
            quantity_text = ingredient.get("quantity", "")
            quantity_value = parse_quantity_value(quantity_text)
            if current is None:
                merged[category][key] = {"item": item, "unit": unit, "quantity_value": quantity_value, "quantity_text": quantity_text}
                continue
            if current["quantity_value"] is not None and quantity_value is not None:
                current["quantity_value"] += quantity_value
                current["quantity_text"] = format_quantity(current["quantity_value"])
            else:
                parts = [value for value in [current["quantity_text"], quantity_text] if value]
                current["quantity_text"] = " + ".join(dict.fromkeys(parts))
                current["quantity_value"] = None
    return {
        category: [
            normalize_ingredient_dict({"quantity": payload["quantity_text"], "unit": payload["unit"], "item": payload["item"]})
            for payload in sorted(items.values(), key=lambda entry: entry["item"].lower())
        ]
        for category, items in sorted(merged.items())
    }


def build_meal_prep_tips(recipes: list[RecipeRecord], combined_shopping_list: dict[str, list[dict[str, str]]]) -> list[str]:
    tips: list[str] = []
    if combined_shopping_list.get("produce"):
        tips.append("Wash and chop the produce for the full set of meals in one prep session.")
    if combined_shopping_list.get("pantry"):
        tips.append("Measure pantry staples together before cooking so each recipe moves faster.")
    cuisines = ", ".join(sorted({recipe.cuisine for recipe in recipes if recipe.cuisine}))
    if cuisines:
        tips.append(f"Keep shared seasonings handy because this plan leans on {cuisines} flavors.")
    while len(tips) < 3:
        tips.append("Store prepped ingredients in labeled containers so you can move from one meal to the next without rework.")
    return tips[:3]


def estimate_macros_for_ingredient(item: str, quantity: float, unit: str) -> dict[str, float]:
    default = {"calories": 35.0, "protein": 1.0, "carbs": 4.0, "fat": 1.0}
    multipliers = [
        (["butter", "oil"], {"calories": 119.0, "protein": 0.0, "carbs": 0.0, "fat": 13.5}, {"tbsp", ""}),
        (["cheese"], {"calories": 113.0, "protein": 7.0, "carbs": 1.0, "fat": 9.0}, {"slice", "oz", ""}),
        (["bread", "bun", "roll", "tortilla"], {"calories": 80.0, "protein": 3.0, "carbs": 15.0, "fat": 1.0}, {"slice", "piece", "loaf", ""}),
        (["chicken", "turkey"], {"calories": 165.0, "protein": 31.0, "carbs": 0.0, "fat": 4.0}, {"lb", "oz", "piece", ""}),
        (["beef", "steak"], {"calories": 250.0, "protein": 26.0, "carbs": 0.0, "fat": 15.0}, {"lb", "oz", "piece", ""}),
        (["beans", "lentils"], {"calories": 120.0, "protein": 8.0, "carbs": 20.0, "fat": 0.5}, {"cup", "can", ""}),
        (["rice", "pasta"], {"calories": 200.0, "protein": 6.0, "carbs": 42.0, "fat": 1.0}, {"cup", ""}),
        (["milk", "cream"], {"calories": 60.0, "protein": 3.0, "carbs": 5.0, "fat": 3.0}, {"cup", "tbsp", ""}),
        (["egg"], {"calories": 72.0, "protein": 6.0, "carbs": 0.5, "fat": 5.0}, {"piece", ""}),
        (["vegetable", "onion", "tomato", "spinach", "pepper", "mushroom"], {"calories": 25.0, "protein": 1.0, "carbs": 5.0, "fat": 0.0}, {"cup", "piece", ""}),
    ]
    for keywords, macros, allowed_units in multipliers:
        if any(keyword in item for keyword in keywords):
            factor = quantity if unit in allowed_units else max(quantity / 2, 1.0)
            return {name: amount * factor for name, amount in macros.items()}
    return {name: amount * quantity for name, amount in default.items()}


def categorize_item(item: str) -> str:
    lowered = item.lower()
    best_match = ("other", 0)
    for category, keywords in SHOPPING_CATEGORY_KEYWORDS.items():
        for keyword in keywords:
            if keyword_matches_text(keyword, lowered):
                match_length = len(keyword)
                if match_length > best_match[1]:
                    best_match = (category, match_length)
    return best_match[0]


def invoke_llm_prompt(prompt_name: str, variables: dict[str, Any]) -> dict[str, Any] | None:
    llm = get_llm()
    if not llm or not ChatPromptTemplate:
        return None
    prompt_text = load_prompt_text(prompt_name)
    if not prompt_text:
        return None
    try:
        prompt = ChatPromptTemplate.from_template(prompt_text)
        chain = prompt | llm
        response = chain.invoke(variables)
        raw_text = coerce_llm_text(getattr(response, "content", response))
        if not raw_text:
            return None
        return extract_json_payload(raw_text)
    except Exception:
        logger.exception("LLM call failed for prompt %s", prompt_name)
        return None


@lru_cache(maxsize=1)
def get_llm():
    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key or not ChatGoogleGenerativeAI:
        return None
    model_name = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
    try:
        return ChatGoogleGenerativeAI(model=model_name, google_api_key=api_key, temperature=0.2)
    except Exception:
        logger.exception("Could not initialize Gemini client.")
        return None


@lru_cache(maxsize=8)
def load_prompt_text(prompt_name: str) -> str:
    prompt_path = PROMPTS_DIR / prompt_name
    if not prompt_path.exists():
        return ""
    return prompt_path.read_text(encoding="utf-8")


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise RecipeProcessingError("Please provide a valid recipe URL.")
    cleaned = parsed._replace(fragment="", query="")
    path = cleaned.path or "/"
    cleaned = cleaned._replace(path=re.sub(r"/{2,}", "/", path))
    return urlunparse(cleaned).rstrip("/")


def extract_canonical_url(soup: BeautifulSoup, fallback_url: str) -> str:
    link = soup.find("link", rel=lambda value: value and "canonical" in str(value).lower())
    href = clean_text(link.get("href", "")) if link else ""
    return href or fallback_url


def get_meta_content(soup: BeautifulSoup, name: str, attribute: str = "name") -> str:
    tag = soup.find("meta", attrs={attribute: name})
    return clean_text(tag.get("content", "")) if tag else ""


def extract_schema_recipe(soup: BeautifulSoup) -> dict[str, Any]:
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_content = script.string or script.get_text(strip=True)
        if not raw_content:
            continue
        try:
            payload = json.loads(raw_content)
        except json.JSONDecodeError:
            continue
        recipe = find_recipe_object(payload)
        if recipe:
            return normalize_schema_recipe(recipe)
    return {}


def find_recipe_object(payload: Any) -> dict[str, Any] | None:
    if isinstance(payload, list):
        for item in payload:
            recipe = find_recipe_object(item)
            if recipe:
                return recipe
        return None
    if isinstance(payload, dict):
        if is_recipe_type(payload.get("@type")):
            return payload
        for key in ("@graph", "itemListElement", "mainEntity", "hasPart"):
            value = payload.get(key)
            if value:
                recipe = find_recipe_object(value)
                if recipe:
                    return recipe
    return None


def is_recipe_type(value: Any) -> bool:
    if isinstance(value, list):
        return any(is_recipe_type(item) for item in value)
    return isinstance(value, str) and value.lower() == "recipe"


def normalize_schema_recipe(recipe: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(recipe)
    normalized["recipeIngredient"] = [clean_text(item) for item in recipe.get("recipeIngredient", []) or [] if clean_text(item)]
    normalized["recipeInstructions"] = extract_instruction_texts(recipe.get("recipeInstructions"))
    if isinstance(recipe.get("recipeCuisine"), list):
        normalized["recipeCuisine"] = ", ".join(clean_text(item) for item in recipe["recipeCuisine"] if clean_text(item))
    else:
        normalized["recipeCuisine"] = clean_text(recipe.get("recipeCuisine", ""))
    normalized["name"] = clean_text(recipe.get("name", ""))
    normalized["description"] = clean_text(recipe.get("description", ""))
    normalized["nutrition"] = recipe["nutrition"] if isinstance(recipe.get("nutrition"), dict) else {}
    return normalized


def extract_instruction_texts(value: Any) -> list[str]:
    if isinstance(value, str):
        return [clean_text(value)] if clean_text(value) else []
    if isinstance(value, list):
        instructions: list[str] = []
        for item in value:
            instructions.extend(extract_instruction_texts(item))
        return instructions
    if isinstance(value, dict):
        if "text" in value:
            text = clean_text(value.get("text", ""))
            return [text] if text else []
        if "itemListElement" in value:
            return extract_instruction_texts(value["itemListElement"])
        if "name" in value:
            text = clean_text(value.get("name", ""))
            return [text] if text else []
    return []


def extract_ingredient_candidates(schema_recipe: dict[str, Any], soup: BeautifulSoup) -> list[str]:
    if schema_recipe.get("recipeIngredient"):
        return schema_recipe["recipeIngredient"]
    candidates: list[str] = []
    for item in soup.find_all(["li", "p", "span"]):
        text = clean_text(item.get_text(" ", strip=True))
        if not text or len(text) < 3:
            continue
        lowered = text.lower()
        if any(unit in lowered for unit in MEASUREMENT_UNITS) or re.match(r"^\d", text):
            candidates.append(text)
        if len(candidates) >= 40:
            break
    return dedupe_preserve_order(candidates)


def extract_instruction_candidates(schema_recipe: dict[str, Any], soup: BeautifulSoup) -> list[str]:
    if schema_recipe.get("recipeInstructions"):
        return schema_recipe["recipeInstructions"]
    candidates: list[str] = []
    for item in soup.find_all(["li", "p"]):
        text = clean_text(item.get_text(" ", strip=True))
        lowered = text.lower()
        if len(text.split()) < 4:
            continue
        if any(marker in lowered for marker in ("mix", "stir", "cook", "bake", "heat", "serve", "whisk", "slice", "place", "preheat")):
            candidates.append(text)
        if len(candidates) >= 30:
            break
    return dedupe_preserve_order(candidates)


def build_scrape_text(title: str, description: str, ingredient_candidates: list[str], instruction_candidates: list[str], soup: BeautifulSoup) -> str:
    cloned = BeautifulSoup(str(soup), "html.parser")
    for tag in cloned(["script", "style", "noscript", "svg"]):
        tag.decompose()
    paragraphs = []
    for item in cloned.find_all(["h1", "h2", "h3", "p", "li"]):
        text = clean_text(item.get_text(" ", strip=True))
        if text:
            paragraphs.append(text)
        if len(paragraphs) >= 120:
            break
    parts = [title, description, "Ingredients:"] + ingredient_candidates + ["Instructions:"] + instruction_candidates + paragraphs
    return "\n".join(dedupe_preserve_order([part for part in parts if part]))[:SCRAPE_TEXT_LIMIT]


def infer_cuisine(scraped_page: ScrapedPage) -> str:
    haystack = " ".join([scraped_page.title.lower(), scraped_page.description.lower(), scraped_page.raw_text.lower()])
    cues = {
        "Italian": ["parmesan", "basil", "pasta", "risotto"],
        "Mexican": ["taco", "quesadilla", "cilantro", "chipotle"],
        "Indian": ["garam masala", "curry", "turmeric", "naan"],
        "Thai": ["lemongrass", "coconut milk", "fish sauce", "thai"],
        "American": ["burger", "grilled cheese", "bbq", "mac and cheese"],
        "Mediterranean": ["feta", "olive", "tahini", "oregano"],
    }
    for cuisine, keywords in cues.items():
        if any(keyword in haystack for keyword in keywords):
            return cuisine
    return ""


def parse_ingredient_line(line: str) -> dict[str, str]:
    cleaned = normalize_fraction_text(clean_text(line))
    pattern = re.compile(
        r"^(?P<quantity>\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?)?\s*"
        r"(?P<unit>[A-Za-z]+\.?)?\s*(?P<item>.+)$"
    )
    match = pattern.match(cleaned)
    if not match:
        return {"quantity": "", "unit": "", "item": cleaned}
    unit = normalize_unit(match.group("unit") or "")
    item = clean_text((match.group("item") or "").lstrip("/, "))
    quantity = clean_text(match.group("quantity") or "")
    if unit and unit not in MEASUREMENT_UNITS and unit not in UNIT_ALIASES.values():
        item = clean_text(f"{unit} {item}")
        unit = ""
    if not unit:
        tokens = item.split()
        if len(tokens) >= 2:
            candidate_unit = normalize_unit(tokens[1])
            if candidate_unit in MEASUREMENT_UNITS or candidate_unit in UNIT_ALIASES.values():
                unit = candidate_unit
                item = clean_text(" ".join([tokens[0], *tokens[2:]]))
    return {"quantity": quantity, "unit": unit, "item": item}


def normalize_ingredient_dict(ingredient: dict[str, Any]) -> dict[str, str]:
    return {
        "quantity": clean_text(str(ingredient.get("quantity", ""))),
        "unit": normalize_unit(str(ingredient.get("unit", ""))),
        "item": clean_text(str(ingredient.get("item", ""))),
    }


def humanize_duration(value: Any) -> str:
    text = clean_text(value if isinstance(value, str) else "")
    if not text or not text.upper().startswith("P"):
        return text
    match = re.fullmatch(r"P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?", text.upper())
    if not match:
        return text
    parts = []
    for label, suffix in (("days", "day"), ("hours", "hr"), ("minutes", "min")):
        value_int = int(match.group(label) or 0)
        if value_int:
            unit = suffix if value_int == 1 else f"{suffix}s" if suffix == "day" else suffix
            parts.append(f"{value_int} {unit}")
    return " ".join(parts)


def infer_total_time(prep_time: str, cook_time: str) -> str:
    total = sum(filter(None, [duration_to_minutes(prep_time), duration_to_minutes(cook_time)]))
    return f"{total} mins" if total else ""


def duration_to_minutes(text: str) -> int:
    lowered = text.lower()
    hours = re.search(r"(\d+)\s*h", lowered)
    minutes = re.search(r"(\d+)\s*m", lowered)
    total = 0
    if hours:
        total += int(hours.group(1)) * 60
    if minutes:
        total += int(minutes.group(1))
    if total:
        return total
    number = re.search(r"(\d+)", lowered)
    return int(number.group(1)) if number else 0


def parse_servings(value: Any) -> int | None:
    if isinstance(value, (int, float)) and value:
        return int(value)
    text = clean_text(value if isinstance(value, str) else "")
    match = re.search(r"(\d+)", text)
    return int(match.group(1)) if match else None


def parse_int(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(round(value))
    text = clean_text(value if isinstance(value, str) else "")
    match = re.search(r"(\d+)", text)
    return int(match.group(1)) if match else None


def stringify_macro(value: Any) -> str:
    text = clean_text(value if isinstance(value, str) else "")
    if not text:
        return ""
    if text.endswith("g"):
        return text
    number = parse_int(text)
    return f"{number}g" if number is not None else text


def normalize_difficulty(value: str) -> str:
    lowered = value.lower().strip()
    return lowered if lowered in {"easy", "medium", "hard"} else "medium"


def guess_difficulty(ingredients: list[IngredientSchema], instructions: list[str], total_time: str) -> str:
    score = len(ingredients) + len(instructions) + math.ceil(duration_to_minutes(total_time) / 20)
    if score <= 10:
        return "easy"
    if score <= 20:
        return "medium"
    return "hard"


def normalize_shopping_list(value: dict[str, list[str]] | defaultdict[str, list[str]]) -> dict[str, list[str]]:
    normalized: dict[str, list[str]] = {}
    for category, items in sorted(value.items()):
        cleaned = dedupe_preserve_order([clean_text(item) for item in items if clean_text(item)])
        if cleaned:
            normalized[category] = cleaned
    return normalized


def normalize_unit(value: str) -> str:
    cleaned = clean_text(value).lower().rstrip(".")
    return UNIT_ALIASES.get(cleaned, cleaned)


def parse_quantity_value(value: str) -> float | None:
    text = normalize_fraction_text(clean_text(value))
    if not text:
        return None
    text = re.sub(r"\s+to\s+", "-", text)
    if "-" in text:
        parts = [parse_quantity_value(part) for part in text.split("-")]
        numeric_parts = [part for part in parts if part is not None]
        return sum(numeric_parts) / len(numeric_parts) if numeric_parts else None
    try:
        if " " in text and "/" in text:
            whole, fraction = text.split(" ", 1)
            return float(whole) + float(Fraction(fraction))
        if "/" in text:
            return float(Fraction(text))
        return float(text)
    except Exception:
        return None


def format_quantity(value: float) -> str:
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return f"{value:.2f}".rstrip("0").rstrip(".")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_fraction_text(text: str) -> str:
    for source, target in {"\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4", "\u2153": "1/3", "\u2154": "2/3"}.items():
        text = text.replace(source, target)
    return text


def dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        key = value.lower()
        if key not in seen:
            seen.add(key)
            ordered.append(value)
    return ordered


def safe_json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, indent=2)


def keyword_matches_text(keyword: str, text: str) -> bool:
    pattern = rf"(?<![a-z]){re.escape(keyword.lower())}(?![a-z])"
    return re.search(pattern, text.lower()) is not None


def ingredient_has_keyword(items: list[str], keyword: str) -> bool:
    blocked_pairs = {
        "butter": {"peanut butter", "almond butter", "cashew butter"},
    }
    exclusions = blocked_pairs.get(keyword, set())
    for item in items:
        if any(exclusion in item for exclusion in exclusions):
            continue
        if keyword_matches_text(keyword, item):
            return True
    return False


def coerce_llm_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(value)


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    fenced = re.search(r"```(?:json)?\s*(\{.*\}|\[.*\])\s*```", raw_text, re.DOTALL)
    candidate = fenced.group(1) if fenced else raw_text
    try:
        payload = json.loads(candidate)
        return payload if isinstance(payload, dict) else {"items": payload}
    except json.JSONDecodeError:
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        payload = json.loads(candidate[start : end + 1])
        return payload if isinstance(payload, dict) else {"items": payload}
