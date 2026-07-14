from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def first_validation_message(detail):
    if isinstance(detail, dict):
        for field, value in detail.items():
            message = first_validation_message(value)
            if message:
                label = str(field).replace("_", " ").title()
                return f"{label}: {message}"
    elif isinstance(detail, list) and detail:
        return first_validation_message(detail[0])
    elif detail:
        return str(detail)
    return ""


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        if isinstance(exc, DjangoValidationError):
            detail = getattr(exc, "message_dict", None) or getattr(exc, "messages", None) or str(exc)
            return Response(
                {
                    "success": False,
                    "message": first_validation_message(detail) or "Validation failed.",
                    "data": detail,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        return response

    detail = response.data
    message = "Request failed."
    if isinstance(detail, dict):
        message = detail.get("detail") or detail.get("message") or first_validation_message(detail) or message
    elif isinstance(detail, list) and detail:
        message = str(detail[0])

    response.data = {
        "success": False,
        "message": str(message),
        "data": detail,
    }
    return response
