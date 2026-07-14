from django.urls import path

from .views import (
    EmployeeCreatedTaskDetailView,
    EmployeeCreatedTaskListView,
    EmployeeProjectTaskListView,
    EmployeeTaskCommentCreateView,
    EmployeeTaskCommentDetailView,
    EmployeeTaskCommentReadView,
    EmployeeTaskDetailView,
    EmployeeTaskListView,
    EmployeeTaskProjectListView,
    EmployeeTaskProjectMemberListView,
    EmployeeTaskProjectTeamListView,
    EmployeeTaskProductionRequestView,
    EmployeeTaskProductionPushView,
    EmployeeTaskPushTestingView,
    EmployeeTaskStatusView,
)

urlpatterns = [
    path("task-projects/", EmployeeTaskProjectListView.as_view()),
    path("task-projects/<int:pk>/members/", EmployeeTaskProjectMemberListView.as_view()),
    path("task-projects/<int:pk>/teams/", EmployeeTaskProjectTeamListView.as_view()),
    path("tasks/created/", EmployeeCreatedTaskListView.as_view()),
    path("tasks/created/<int:pk>/", EmployeeCreatedTaskDetailView.as_view()),
    path("tasks/project/", EmployeeProjectTaskListView.as_view()),
    path("tasks/", EmployeeTaskListView.as_view()),
    path("tasks/<int:pk>/", EmployeeTaskDetailView.as_view()),
    path("tasks/<int:pk>/status/", EmployeeTaskStatusView.as_view()),
    path("tasks/<int:pk>/push-testing/", EmployeeTaskPushTestingView.as_view()),
    path("tasks/<int:pk>/production-request/", EmployeeTaskProductionRequestView.as_view()),
    path("tasks/<int:pk>/production-push/", EmployeeTaskProductionPushView.as_view()),
    path("tasks/<int:pk>/comments/", EmployeeTaskCommentCreateView.as_view()),
    path("tasks/<int:pk>/comments/<int:comment_pk>/", EmployeeTaskCommentDetailView.as_view()),
    path("tasks/<int:pk>/comments/read/", EmployeeTaskCommentReadView.as_view()),
]
