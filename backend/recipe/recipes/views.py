import json

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods

from recipes.models import RecipeRecord
from recipes.services import (
    RecipeProcessingError,
    generate_meal_plan,
    get_recipe_history,
    process_recipe_url,
    serialize_recipe,
)


def parse_json_body(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise RecipeProcessingError("Request body must be valid JSON.") from exc


@require_GET
def health(request):
    frontend_ready = settings.FRONTEND_DIST_DIR.exists()
    return JsonResponse(
        {
            "status": "ok",
            "frontend_ready": frontend_ready,
            "debug": bool(settings.DEBUG),
        }
    )


@require_GET
def frontend_app(request):
    index_path = settings.FRONTEND_DIST_DIR / "index.html"
    if index_path.exists():
        return render(request, "index.html")
    return JsonResponse(
        {
            "service": "deepklarity",
            "status": "frontend_not_built",
            "message": "Build the React frontend to serve the app from Django in production.",
            "links": {
                "health": "/api/health/",
                "history": "/api/recipes/history/",
            },
        }
    )


@csrf_exempt
@require_http_methods(["POST"])
def extract_recipe(request):
    try:
        payload = parse_json_body(request)
        url = str(payload.get("url", "")).strip()
        if not url:
            raise RecipeProcessingError("A recipe URL is required.")
        recipe = process_recipe_url(url)
        return JsonResponse(serialize_recipe(recipe), status=200)
    except RecipeProcessingError as exc:
        return JsonResponse({"detail": str(exc)}, status=400)


@require_GET
def recipe_history(request):
    history = [
        {
            "id": recipe.id,
            "url": recipe.url,
            "title": recipe.title,
            "cuisine": recipe.cuisine,
            "difficulty": recipe.difficulty,
            "date_extracted": recipe.updated_at.isoformat(),
        }
        for recipe in get_recipe_history()
    ]
    return JsonResponse(history, safe=False)


@require_GET
def recipe_detail(request, recipe_id: int):
    recipe = get_object_or_404(RecipeRecord, pk=recipe_id)
    return JsonResponse(serialize_recipe(recipe))


@csrf_exempt
@require_http_methods(["POST"])
def meal_plan(request):
    try:
        payload = parse_json_body(request)
        recipe_ids = payload.get("recipe_ids")
        if not isinstance(recipe_ids, list) or not recipe_ids:
            raise RecipeProcessingError("recipe_ids must be a non-empty list.")
        if not 3 <= len(recipe_ids) <= 5:
            raise RecipeProcessingError("Select 3 to 5 recipes for the meal planner.")
        plan = generate_meal_plan([int(recipe_id) for recipe_id in recipe_ids])
        return JsonResponse(plan, status=200)
    except (RecipeProcessingError, ValueError) as exc:
        return JsonResponse({"detail": str(exc)}, status=400)
