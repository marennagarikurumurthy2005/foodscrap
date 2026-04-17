from django.contrib import admin
from django.urls import include, path, re_path

from recipes import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path("api/health/", views.health, name="health"),
    path("api/", include("recipes.urls")),
    re_path(r"^(?!api/|admin/).*$", views.frontend_app, name="frontend-app"),
]
