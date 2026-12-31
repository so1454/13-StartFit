from django.contrib import admin

from .models import Comment, CommunityPost, CommunityPostBookmark, CommunityPostLike

admin.site.register(CommunityPost)
admin.site.register(CommunityPostLike)
admin.site.register(CommunityPostBookmark)
admin.site.register(Comment)
