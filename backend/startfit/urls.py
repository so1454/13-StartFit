from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/accounts/", include("accounts.urls")),
    path("api/v1/ideas/", include("ideas.urls")),
    path("api/v1/", include("analyses.urls")),
    path("api/v1/datasets/", include("datasets.urls")),
    path("api/v1/community/", include("community.urls")),
]
