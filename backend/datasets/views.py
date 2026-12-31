from django.db.models import BooleanField, Q
from django.db.models.expressions import RawSQL
from rest_framework.exceptions import ValidationError
from rest_framework.generics import ListAPIView, RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import StartupCompany, SupportProgram
from .serializers import (
    SupportProgramSerializer,
    PatentRecordSerializer,
    StartupCompanyDetailSerializer,
    StartupCompanySerializer,
)
from .services.kipris_client import search_patents


class CompanyPagination(PageNumberPagination):
    page_size = 12
    page_size_query_param = "page_size"
    max_page_size = 100


class StartupCompanyList(ListAPIView):
    queryset = StartupCompany.objects.order_by("pk")
    serializer_class = StartupCompanySerializer
    permission_classes = [AllowAny]
    pagination_class = CompanyPagination

    def get_queryset(self):
        queryset = super().get_queryset()
        params = self.request.query_params

        term = params.get("q", "").strip()
        if term:
            queryset = queryset.filter(
                Q(company_name__icontains=term)
                | Q(description__icontains=term)
                | Q(summary_ko__icontains=term)
            )

        for param, field, choices in (
            ("source", "source_name", StartupCompany.Source.values),
            ("status", "operating_status", StartupCompany.OperatingStatus.values),
        ):
            values = [value.strip().upper() for value in params.get(param, "").split(",") if value.strip()]
            if values:
                if set(values).difference(choices):
                    raise ValidationError({param: ["지원하는 값만 입력해 주세요."]})
                queryset = queryset.filter(**{f"{field}__in": values})

        industry = params.get("industry", "").strip()
        if industry:
            queryset = queryset.filter(
                RawSQL(
                    "EXISTS (SELECT 1 FROM json_each(industry_tags) WHERE value = %s COLLATE NOCASE)",
                    (industry,),
                    output_field=BooleanField(),
                )
            )
        return queryset


class StartupCompanyDetail(RetrieveAPIView):
    queryset = StartupCompany.objects.prefetch_related("signals")
    serializer_class = StartupCompanyDetailSerializer
    permission_classes = [AllowAny]


class PatentSearchView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "patent_proxy"

    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if not query:
            raise ValidationError({"q": ["검색어(q)를 입력해 주세요."]})

        raw_limit = request.query_params.get("limit", "10")
        try:
            limit = int(raw_limit)
        except ValueError as exc:
            raise ValidationError({"limit": ["1에서 20 사이의 정수를 입력해 주세요."]}) from exc
        if not 1 <= limit <= 20:
            raise ValidationError({"limit": ["1에서 20 사이의 정수를 입력해 주세요."]})

        result = search_patents(query, limit=limit)
        return Response(
            {
                "query": result["keyword"],
                "cache_hit": result["cache_hit"],
                "status": result["status"],
                "source": "KIPRIS_PLUS",
                "match_count": result["match_count"],
                "results": PatentRecordSerializer(result["patents"], many=True).data,
            }
        )


class SupportProgramList(ListAPIView):
    queryset = SupportProgram.objects.all()
    serializer_class = SupportProgramSerializer
    permission_classes = [AllowAny]
    pagination_class = CompanyPagination

    def get_queryset(self):
        from django.utils import timezone
        from .services.program_status import active_condition

        queryset = super().get_queryset()
        params = self.request.query_params
        term = params.get("q", "").strip()
        if term:
            queryset = queryset.filter(
                Q(title__icontains=term) | Q(eligibility_summary__icontains=term)
                | Q(organization_name__icontains=term)
            )
        for param, field, choices in (
            ("category", "program_category", SupportProgram.Category.values),
            ("stage", "target_stage", SupportProgram.TargetStage.values),
        ):
            values = [value.strip().upper() for value in params.get(param, "").split(",") if value.strip()]
            if values:
                if set(values).difference(choices):
                    raise ValidationError({param: ["지원하는 분류·단계 값을 입력해주세요."]})
                if param == "stage":
                    values = list(set(values) | {SupportProgram.TargetStage.ALL})
                queryset = queryset.filter(**{f"{field}__in": values})
        active = params.get("active_only", "false").strip().lower()
        if active not in {"true", "false", "1", "0"}:
            raise ValidationError({"active_only": ["true 또는 false를 입력해주세요."]})
        if active in {"true", "1"}:
            queryset = queryset.filter(active_condition(timezone.localdate()))
        return queryset


class SupportProgramDetail(RetrieveAPIView):
    queryset = SupportProgram.objects.all()
    serializer_class = SupportProgramSerializer
    permission_classes = [AllowAny]
