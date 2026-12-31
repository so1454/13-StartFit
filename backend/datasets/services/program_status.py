"""접수 상태만 판정한다. 신청자 적격 여부나 다음 모집 일정을 예측하지 않는다."""
from django.db.models import Q


def application_status(start, end, always_open, recruiting, as_of, period_valid=True):
    if not period_valid or (start and end and start > end):
        return "UNKNOWN"
    if (end and end < as_of) or recruiting == "N":
        return "CLOSED"
    if start and start > as_of:
        return "SCHEDULED"
    if recruiting == "Y" and ((start and end) or always_open):
        return "OPEN"
    return "UNKNOWN"


def active_condition(as_of):
    """위 판정과 동일한 모집 중 조건. 마감 당일은 포함한다."""
    period = (
        Q(apply_start_date__lte=as_of, apply_end_date__gte=as_of)
        | (
            Q(is_always_open=True)
            & (Q(apply_start_date__isnull=True) | Q(apply_start_date__lte=as_of))
            & (Q(apply_end_date__isnull=True) | Q(apply_end_date__gte=as_of))
        )
    )
    return (
        Q(source_payload__normalization__recruiting_flag="Y")
        & Q(source_payload__normalization__period_valid=True)
        & period
    )
