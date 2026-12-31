from rest_framework.exceptions import ValidationError

from .models import IdeaVersion


def validate_version_choices(*, preparation_stage, has_mvp, has_funding_need, supplemental_inputs):
    """Apply the same checks to new inputs and stored versions before AI calls."""
    errors = {}
    stage = IdeaVersion.PreparationStage
    if (preparation_stage == stage.IDEA and has_mvp is True) or (
        preparation_stage == stage.MVP and has_mvp is False
    ):
        errors["has_mvp"] = ["제품 준비 단계와 시제품 보유 여부가 맞는지 다시 확인해 주세요."]

    funding = supplemental_inputs.get("responses", {}).get("has_funding_need")
    if has_funding_need is None:
        valid = (
            funding is not None
            and funding.get("answer_status") == "UNKNOWN"
            and funding.get("selected_option") == "COST_NOT_ESTIMATED"
            and funding.get("value") is None
        )
    else:
        valid = funding is None or (
            funding.get("answer_status") == "ANSWERED"
            and funding.get("value") is has_funding_need
            and funding.get("selected_option") != "COST_NOT_ESTIMATED"
        )
    if not valid:
        errors["has_funding_need"] = ["자금 지원 필요, 현재 예산으로 진행, 비용 미산정 중 하나를 선택해 주세요."]
    if errors:
        raise ValidationError(errors)


def validate_stored_choices(version):
    validate_version_choices(
        preparation_stage=version.preparation_stage,
        has_mvp=version.has_mvp,
        has_funding_need=version.has_funding_need,
        supplemental_inputs=version.supplemental_inputs,
    )
