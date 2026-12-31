from django.urls import path

from .views import (
    DraftQuestionView,
    InterviewTurnView,
    IdeaDetailView,
    IdeaListCreateView,
    IdeaVersionCompareView,
    IdeaVersionCreateView,
)

from .drafts import DraftListView, DraftDetailView, SubmitDraftView, VersionEditView

app_name = "ideas"

urlpatterns = [
    path("interview-turn/", InterviewTurnView.as_view(), name="interview-turn"),
    path("drafts/", DraftListView.as_view(), name="draft-list"),
    path("drafts/<uuid:draft_id>/", DraftDetailView.as_view(), name="draft-detail"),
    path("drafts/<uuid:draft_id>/submit/", SubmitDraftView.as_view(), name="draft-submit"),
    path("<int:idea_id>/versions/<int:version_no>/", VersionEditView.as_view(), name="version-edit"),
    path("", IdeaListCreateView.as_view(), name="idea-list-create"),
    path("draft-questions/", DraftQuestionView.as_view(), name="draft-questions"),
    path("<int:idea_id>/", IdeaDetailView.as_view(), name="idea-detail"),
    path("<int:idea_id>/versions/", IdeaVersionCreateView.as_view(), name="idea-version-create"),
    path("<int:idea_id>/compare/", IdeaVersionCompareView.as_view(), name="idea-compare"),
]
