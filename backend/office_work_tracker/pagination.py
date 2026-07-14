from rest_framework.pagination import PageNumberPagination

from office_work_tracker.responses import api_response


class DefaultPageNumberPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
    page_query_param = "page"


DefaultCursorPagination = DefaultPageNumberPagination


def pagination_payload(paginator, serializer):
    page = paginator.page
    page_size = paginator.get_page_size(paginator.request) or len(serializer.data) or paginator.page_size
    total_count = paginator.page.paginator.count
    total_pages = paginator.page.paginator.num_pages
    return {
        "count": total_count,
        "page_count": len(serializer.data),
        "page": page.number,
        "page_size": page_size,
        "total_pages": total_pages,
        "has_next": page.has_next(),
        "has_previous": page.has_previous(),
        "next": paginator.get_next_link(),
        "previous": paginator.get_previous_link(),
        "results": serializer.data,
    }


def paginated_api_response(view, queryset, message):
    page = view.paginate_queryset(queryset)
    if page is None:
        return api_response(True, message, view.get_serializer(queryset, many=True).data)
    serializer = view.get_serializer(page, many=True)
    return api_response(True, message, pagination_payload(view.paginator, serializer))


def manual_paginated_api_response(request, queryset, serializer_class, message, context=None):
    paginator = DefaultPageNumberPagination()
    page = paginator.paginate_queryset(queryset, request)
    if page is None:
        return api_response(True, message, serializer_class(queryset, many=True, context=context or {}).data)
    serializer = serializer_class(page, many=True, context=context or {})
    return api_response(True, message, pagination_payload(paginator, serializer))
