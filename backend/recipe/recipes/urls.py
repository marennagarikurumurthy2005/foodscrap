from django.urls import path

from recipes import views

urlpatterns = [
    path("recipes/extract/", views.extract_recipe, name="recipes-extract"),
    path("recipes/history/", views.recipe_history, name="recipes-history"),
    path("recipes/<int:recipe_id>/", views.recipe_detail, name="recipes-detail"),
    path("recipes/meal-plan/", views.meal_plan, name="recipes-meal-plan"),
]

