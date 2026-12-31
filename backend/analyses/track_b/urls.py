from django.urls import path

from .api import (
    RecommendationCompletionView, TrackBRecommendationListView, TrackBResultView, TrackBRiskListView,
    TrackBProgramDetailView,
)

urlpatterns = [
    path("reports/<int:report_id>/programs/<int:program_id>/", TrackBProgramDetailView.as_view(),
         name="report-program-detail"),
    path("reports/<int:report_id>/track-b/", TrackBResultView.as_view(), name="report-track-b"),
    path("reports/<int:report_id>/risks/", TrackBRiskListView.as_view(), name="report-risks"),
    path("reports/<int:report_id>/recommendations/", TrackBRecommendationListView.as_view(), name="report-recommendations"),
    path("recommendations/<int:rec_id>/", RecommendationCompletionView.as_view(), name="recommendation-completion"),
]
