from django.db.models import BooleanField, Count, Exists, F, OuterRef, Q, Value
from django.db.models.expressions import RawSQL
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListCreateAPIView, RetrieveUpdateDestroyAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from startfit.db_utils import toggle_unique_relation
from startfit.permissions import IsAuthorOrReadOnly

from .models import Comment, CommunityPost, CommunityPostBookmark, CommunityPostLike
from .serializers import CommentSerializer, CommunityPostSerializer


class CommunityPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100


def _annotated_post_queryset(user):
    queryset = CommunityPost.objects.select_related("author").annotate(
        annotated_like_count=Count("likes", distinct=True),
        annotated_bookmark_count=Count("bookmarks", distinct=True),
        annotated_comment_count=Count("comments", distinct=True),
    )
    if user is not None and user.is_authenticated:
        return queryset.annotate(
            annotated_is_liked=Exists(
                CommunityPostLike.objects.filter(post_id=OuterRef("pk"), user=user)
            ),
            annotated_is_bookmarked=Exists(
                CommunityPostBookmark.objects.filter(post_id=OuterRef("pk"), user=user)
            ),
        )
    return queryset.annotate(
        annotated_is_liked=Value(False, output_field=BooleanField()),
        annotated_is_bookmarked=Value(False, output_field=BooleanField()),
    )


class CommunityPostListCreateView(ListCreateAPIView):
    serializer_class = CommunityPostSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = CommunityPagination

    def get_queryset(self):
        queryset = _annotated_post_queryset(self.request.user)
        params = self.request.query_params

        category = params.get("category", "").strip().upper()
        if category:
            if category not in CommunityPost.Category.values:
                raise ValidationError({"category": ["지원하는 카테고리를 입력해 주세요."]})
            queryset = queryset.filter(category=category)

        tag = params.get("tag", "").strip()
        if tag:
            queryset = queryset.filter(
                RawSQL(
                    "EXISTS (SELECT 1 FROM json_each(tags) WHERE value = %s COLLATE NOCASE)",
                    (tag,),
                    output_field=BooleanField(),
                )
            )

        q = params.get("q", "").strip()
        if q:
            queryset = queryset.filter(Q(title__icontains=q) | Q(content__icontains=q))

        if params.get("mine", "").strip().lower() in {"1", "true", "yes"}:
            queryset = queryset.filter(author=self.request.user)

        if params.get("shared", "").strip().lower() in {"1", "true", "yes"}:
            queryset = queryset.filter(author=self.request.user).exclude(public_summary="")

        if params.get("bookmarked", "").strip().lower() in {"1", "true", "yes"}:
            queryset = queryset.filter(bookmarks__user=self.request.user)

        sort = params.get("sort", "latest").strip().lower()
        if sort == "likes":
            return queryset.order_by("-annotated_like_count", "-created_at", "-pk")
        if sort in {"", "latest"}:
            return queryset.order_by("-created_at", "-pk")
        raise ValidationError({"sort": ["sort는 latest 또는 likes만 지원합니다."]})

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class CommunityPostDetailView(RetrieveUpdateDestroyAPIView):
    serializer_class = CommunityPostSerializer
    permission_classes = [IsAuthenticated, IsAuthorOrReadOnly]
    lookup_url_kwarg = "post_id"
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return _annotated_post_queryset(self.request.user)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        CommunityPost.objects.filter(pk=instance.pk).update(view_count=F("view_count") + 1)
        instance.refresh_from_db(fields=["view_count"])
        serializer = self.get_serializer(instance)
        return Response(serializer.data)


class CommunityPostLikeToggleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, post_id):
        post = get_object_or_404(CommunityPost, pk=post_id)
        liked = toggle_unique_relation(CommunityPostLike, post=post, user=request.user)
        return Response(
            {"liked": liked, "like_count": post.likes.count()},
            status=status.HTTP_200_OK,
        )


class CommunityPostBookmarkToggleView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, post_id):
        post = get_object_or_404(CommunityPost, pk=post_id)
        bookmarked = toggle_unique_relation(
            CommunityPostBookmark, post=post, user=request.user
        )
        return Response(
            {"bookmarked": bookmarked, "bookmark_count": post.bookmarks.count()},
            status=status.HTTP_200_OK,
        )


class CommunityPostCommentListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, post_id):
        post = get_object_or_404(CommunityPost, pk=post_id)
        comments = Comment.objects.filter(post=post).select_related("author", "post").order_by(
            "created_at", "pk"
        )
        return Response(CommentSerializer(comments, many=True).data, status=status.HTTP_200_OK)

    def post(self, request, post_id):
        post = get_object_or_404(CommunityPost, pk=post_id)
        serializer = CommentSerializer(
            data=request.data,
            context={"request": request, "post": post},
        )
        serializer.is_valid(raise_exception=True)
        comment = serializer.save()
        return Response(CommentSerializer(comment).data, status=status.HTTP_201_CREATED)


class CommunityCommentDetailView(RetrieveUpdateDestroyAPIView):
    queryset = Comment.objects.select_related("author", "post")
    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated, IsAuthorOrReadOnly]
    lookup_url_kwarg = "comment_id"
    http_method_names = ["patch", "delete", "head", "options"]
