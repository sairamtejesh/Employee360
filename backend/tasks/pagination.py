from office_work_tracker.pagination import DefaultPageNumberPagination


class TaskCommentPagination(DefaultPageNumberPagination):
    page_size = 20
    max_page_size = 20
