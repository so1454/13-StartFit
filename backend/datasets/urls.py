from django.urls import path

from .views import (
    PatentSearchView, StartupCompanyDetail, StartupCompanyList,
    SupportProgramList, SupportProgramDetail,
)

app_name = "datasets"

urlpatterns = [
    path("startups/", StartupCompanyList.as_view(), name="startup-list"),
    path("startups/<int:pk>/", StartupCompanyDetail.as_view(), name="startup-detail"),
    path("patents/search/", PatentSearchView.as_view(), name="patent-search"),
    path("programs/", SupportProgramList.as_view(), name="program-list"),
    path("programs/<int:pk>/", SupportProgramDetail.as_view(), name="program-detail"),
]
