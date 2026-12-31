from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsIdeaOwner(BasePermission):
    """Allow access only to the owner of an idea, version, report, or report child."""

    message = "비공개 아이디어 및 보고서는 작성자만 조회할 수 있습니다."

    def has_object_permission(self, request, view, obj):
        if not request.user or not request.user.is_authenticated:
            return False

        user_id = request.user.id
        if hasattr(obj, "user_id"):
            return obj.user_id == user_id
        if hasattr(obj, "idea"):
            return obj.idea.user_id == user_id
        if hasattr(obj, "idea_version"):
            return obj.idea_version.idea.user_id == user_id
        if hasattr(obj, "report"):
            return obj.report.idea_version.idea.user_id == user_id
        return False


class IsAuthorOrReadOnly(BasePermission):
    """Allow safe reads, and restrict write operations to the resource author."""

    message = "작성자만 수정하거나 삭제할 수 있습니다."

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        return getattr(obj, "author_id", None) == request.user.id
