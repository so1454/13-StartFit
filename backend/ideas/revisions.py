from rest_framework.exceptions import APIException


class Conflict(APIException):
    status_code = 409

    def __init__(self, code, message, **details):
        self.conflict_details = details
        super().__init__(message, code=code)


def check_revision(obj, revision):
    if revision != obj.revision:
        raise Conflict("REVISION_CONFLICT", "다른 화면에서 변경된 내용이 있어요. 최신 내용을 확인해 주세요.",
                       current_revision=obj.revision)


def save_derived(version, fields):
    updated = type(version).objects.filter(pk=version.pk, revision=version.revision).update(
        **{key: getattr(version, key) for key in fields}
    )
    if not updated:
        raise Conflict("REVISION_CONFLICT", "분석 입력이 변경됐어요. 최신 내용을 확인해 주세요.")
