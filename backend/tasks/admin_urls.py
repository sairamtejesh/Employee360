from django.urls import path

from .views import (
    AdminDailySummarySettingsView,
    AdminTaskCommentCreateView,
    AdminTaskCommentDetailView,
    AdminTaskCommentReadView,
    AdminTaskDetailView,
    AdminTaskListCreateView,
    AdminTaskMoveBacklogView,
    AdminTaskSendView,
)

urlpatterns = [
    path("report-summary-settings/", AdminDailySummarySettingsView.as_view()),
    path("tasks/", AdminTaskListCreateView.as_view()),
    path("tasks/<int:pk>/", AdminTaskDetailView.as_view()),
    path("tasks/<int:pk>/send/", AdminTaskSendView.as_view()),
    path("tasks/<int:pk>/move-backlog/", AdminTaskMoveBacklogView.as_view()),
    path("tasks/<int:pk>/comments/", AdminTaskCommentCreateView.as_view()),
    path("tasks/<int:pk>/comments/<int:comment_pk>/", AdminTaskCommentDetailView.as_view()),
    path("tasks/<int:pk>/comments/read/", AdminTaskCommentReadView.as_view()),
]
