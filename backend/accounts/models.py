from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class StartupStage(models.TextChoices):
        PRE_STARTUP = "PRE_STARTUP", "예비창업"
        EARLY = "EARLY", "초기창업"
        GROWTH = "GROWTH", "도약기"
        ETC = "ETC", "기타"

    nickname = models.CharField(max_length=50, blank=True, default="")
    startup_stage = models.CharField(
        max_length=20, choices=StartupStage.choices, default=StartupStage.PRE_STARTUP
    )
    interest_fields = models.JSONField(default=list, blank=True)
    bio = models.TextField(blank=True, default="")


class UserFollowing(models.Model):
    from_user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="following_relations"
    )
    to_user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="follower_relations"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["from_user", "to_user"], name="unique_user_following"
            ),
        ]

    def __str__(self):
        return f"{self.from_user.username} -> {self.to_user.username}"
