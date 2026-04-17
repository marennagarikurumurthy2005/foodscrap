from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="RecipeRecord",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("url", models.URLField(max_length=1000, unique=True)),
                ("source_domain", models.CharField(blank=True, max_length=255)),
                ("title", models.CharField(max_length=255)),
                ("cuisine", models.CharField(blank=True, max_length=120)),
                ("prep_time", models.CharField(blank=True, max_length=50)),
                ("cook_time", models.CharField(blank=True, max_length=50)),
                ("total_time", models.CharField(blank=True, max_length=50)),
                ("servings", models.PositiveIntegerField(blank=True, null=True)),
                (
                    "difficulty",
                    models.CharField(
                        blank=True,
                        choices=[("easy", "Easy"), ("medium", "Medium"), ("hard", "Hard")],
                        max_length=20,
                    ),
                ),
                ("ingredients", models.JSONField(blank=True, default=list)),
                ("instructions", models.JSONField(blank=True, default=list)),
                ("nutrition_estimate", models.JSONField(blank=True, default=dict)),
                ("substitutions", models.JSONField(blank=True, default=list)),
                ("shopping_list", models.JSONField(blank=True, default=dict)),
                ("related_recipes", models.JSONField(blank=True, default=list)),
                ("raw_scraped_text", models.TextField(blank=True)),
                ("raw_scraped_payload", models.JSONField(blank=True, default=dict)),
                ("llm_provider", models.CharField(blank=True, max_length=50)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-updated_at"]},
        ),
    ]

