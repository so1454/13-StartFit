from django.urls import path

from .views import (
    CommunityCommentDetailView,
    CommunityPostBookmarkToggleView,
    CommunityPostCommentListCreateView,
    CommunityPostDetailView,
    CommunityPostLikeToggleView,
    CommunityPostListCreateView,
)

app_name = "community"

urlpatterns = [
    path("posts/", CommunityPostListCreateView.as_view(), name="post-list-create"),
    path("posts/<int:post_id>/", CommunityPostDetailView.as_view(), name="post-detail"),
    path("posts/<int:post_id>/like/", CommunityPostLikeToggleView.as_view(), name="post-like"),
    path(
        "posts/<int:post_id>/bookmark/",
        CommunityPostBookmarkToggleView.as_view(),
        name="post-bookmark",
    ),
    path(
        "posts/<int:post_id>/comments/",
        CommunityPostCommentListCreateView.as_view(),
        name="post-comments",
    ),
    path(
        "comments/<int:comment_id>/",
        CommunityCommentDetailView.as_view(),
        name="comment-detail",
    ),
]
