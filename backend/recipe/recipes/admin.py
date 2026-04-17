from django.contrib import admin

from recipes.models import RecipeRecord


@admin.register(RecipeRecord)
class RecipeRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "cuisine", "difficulty", "updated_at")
    search_fields = ("title", "url", "cuisine")
    readonly_fields = ("created_at", "updated_at")

