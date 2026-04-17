from unittest.mock import patch

from django.test import TestCase

from recipes.models import RecipeRecord

SAMPLE_RECIPE_HTML = """
<!doctype html>
<html>
  <head>
    <title>Classic Grilled Cheese Sandwich</title>
    <link rel="canonical" href="https://example.com/classic-grilled-cheese/" />
    <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": "Classic Grilled Cheese Sandwich",
        "description": "A buttery, crisp grilled cheese sandwich.",
        "recipeCuisine": "American",
        "prepTime": "PT5M",
        "cookTime": "PT10M",
        "totalTime": "PT15M",
        "recipeYield": "2 servings",
        "recipeIngredient": [
          "4 slices white bread",
          "2 slices cheddar cheese",
          "2 tbsp butter"
        ],
        "recipeInstructions": [
          {"@type": "HowToStep", "text": "Butter one side of each bread slice."},
          {"@type": "HowToStep", "text": "Place cheese between two slices, butter side facing out."},
          {"@type": "HowToStep", "text": "Heat a skillet over medium heat."},
          {"@type": "HowToStep", "text": "Cook sandwich 3 to 4 minutes per side until golden brown and the cheese melts."},
          {"@type": "HowToStep", "text": "Slice and serve hot."}
        ],
        "nutrition": {
          "calories": "350 calories",
          "proteinContent": "12 g",
          "carbohydrateContent": "30 g",
          "fatContent": "20 g"
        }
      }
    </script>
  </head>
  <body>
    <h1>Classic Grilled Cheese Sandwich</h1>
  </body>
</html>
"""


class FakeResponse:
    def __init__(self, text: str, url: str):
        self.text = text
        self.url = url
        self.headers = {"Content-Type": "text/html; charset=utf-8"}

    def raise_for_status(self):
        return None


class RecipeApiTests(TestCase):
    def test_health_endpoint_reports_service_status(self):
        response = self.client.get("/api/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    @patch("recipes.services.requests.get")
    def test_extract_recipe_endpoint_saves_recipe(self, mock_get):
        mock_get.return_value = FakeResponse(
            SAMPLE_RECIPE_HTML,
            "https://example.com/classic-grilled-cheese/",
        )

        response = self.client.post(
            "/api/recipes/extract/",
            data='{"url": "https://example.com/classic-grilled-cheese/?ref=test"}',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["title"], "Classic Grilled Cheese Sandwich")
        self.assertEqual(payload["difficulty"], "easy")
        self.assertEqual(payload["ingredients"][0]["quantity"], "4")
        self.assertEqual(payload["ingredients"][0]["unit"], "slice")
        self.assertEqual(payload["nutrition_estimate"]["calories"], 350)
        self.assertEqual(RecipeRecord.objects.count(), 1)

    @patch("recipes.services.requests.get")
    def test_history_and_detail_endpoints(self, mock_get):
        mock_get.return_value = FakeResponse(
            SAMPLE_RECIPE_HTML,
            "https://example.com/classic-grilled-cheese/",
        )
        extract_response = self.client.post(
            "/api/recipes/extract/",
            data='{"url": "https://example.com/classic-grilled-cheese/"}',
            content_type="application/json",
        )
        recipe_id = extract_response.json()["id"]

        history_response = self.client.get("/api/recipes/history/")
        detail_response = self.client.get(f"/api/recipes/{recipe_id}/")

        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(len(history_response.json()), 1)
        self.assertEqual(history_response.json()[0]["title"], "Classic Grilled Cheese Sandwich")
        self.assertEqual(detail_response.status_code, 200)
        self.assertEqual(len(detail_response.json()["instructions"]), 5)

    def test_meal_plan_merges_ingredients(self):
        first = RecipeRecord.objects.create(
            url="https://example.com/a",
            title="Recipe A",
            cuisine="American",
            difficulty="easy",
            ingredients=[
                {"quantity": "2", "unit": "tbsp", "item": "butter"},
                {"quantity": "1", "unit": "loaf", "item": "bread"},
            ],
            instructions=["Cook."],
            nutrition_estimate={"calories": 100, "protein": "2g", "carbs": "10g", "fat": "5g"},
        )
        second = RecipeRecord.objects.create(
            url="https://example.com/b",
            title="Recipe B",
            cuisine="Italian",
            difficulty="medium",
            ingredients=[
                {"quantity": "1", "unit": "tbsp", "item": "butter"},
                {"quantity": "2", "unit": "cup", "item": "pasta"},
            ],
            instructions=["Cook."],
            nutrition_estimate={"calories": 200, "protein": "8g", "carbs": "30g", "fat": "6g"},
        )
        third = RecipeRecord.objects.create(
            url="https://example.com/c",
            title="Recipe C",
            cuisine="Mexican",
            difficulty="easy",
            ingredients=[
                {"quantity": "3", "unit": "piece", "item": "tomato"},
            ],
            instructions=["Cook."],
            nutrition_estimate={"calories": 90, "protein": "2g", "carbs": "12g", "fat": "1g"},
        )

        response = self.client.post(
            "/api/recipes/meal-plan/",
            data=f'{{"recipe_ids": [{first.id}, {second.id}, {third.id}]}}',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        dairy = response.json()["combined_shopping_list"]["dairy"]
        butter = next(item for item in dairy if item["item"] == "butter")
        self.assertEqual(butter["quantity"], "3")
        self.assertEqual(butter["unit"], "tbsp")
