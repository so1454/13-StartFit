from django.contrib import admin

from .models import IdeaVersion, StartupIdea

admin.site.register(StartupIdea)
admin.site.register(IdeaVersion)
