from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    detail = data.get("detail") if isinstance(data, dict) else None
    status_code = response.status_code
    if status_code == 409 and isinstance(detail, str):
        response.data = {"error": {"code": detail.code.upper(), "message": str(detail),
                                   "details": getattr(exc, "conflict_details", {})}}
        return response
    if isinstance(detail, str):
        code = getattr(detail, "code", "error").upper()
        message = str(detail)
        details = {}
    else:
        code = "VALIDATION_ERROR" if status_code == 400 else "ERROR"
        message = "요청 내용을 처리할 수 없습니다."
        details = data

    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response
