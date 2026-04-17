from django.db import models


class RecipeRecord(models.Model):
    DIFFICULTY_CHOICES = [
        ("easy", "Easy"),
        ("medium", "Medium"),
        ("hard", "Hard"),
    ]

    url = models.URLField(max_length=1000, unique=True)
    source_domain = models.CharField(max_length=255, blank=True)
    title = models.CharField(max_length=255)
    cuisine = models.CharField(max_length=120, blank=True)
    prep_time = models.CharField(max_length=50, blank=True)
    cook_time = models.CharField(max_length=50, blank=True)
    total_time = models.CharField(max_length=50, blank=True)
    servings = models.PositiveIntegerField(null=True, blank=True)
    difficulty = models.CharField(max_length=20, choices=DIFFICULTY_CHOICES, blank=True)
    ingredients = models.JSONField(default=list, blank=True)
    instructions = models.JSONField(default=list, blank=True)
    nutrition_estimate = models.JSONField(default=dict, blank=True)
    substitutions = models.JSONField(default=list, blank=True)
    shopping_list = models.JSONField(default=dict, blank=True)
    related_recipes = models.JSONField(default=list, blank=True)
    raw_scraped_text = models.TextField(blank=True)
    raw_scraped_payload = models.JSONField(default=dict, blank=True)
    llm_provider = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.title or self.url

