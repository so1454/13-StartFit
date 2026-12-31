from django.contrib import admin

from .models import AnalysisReport, SimilarCompanyMatch

admin.site.register(AnalysisReport)
admin.site.register(SimilarCompanyMatch)
