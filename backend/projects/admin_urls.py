from django.urls import path

from .views import (
    AdminProjectDetailView,
    AdminProjectListCreateView,
    AdminProjectPerformanceView,
    AdminNotificationListView,
    AdminNotificationDeleteAllView,
    AdminNotificationDeleteView,
    AdminNotificationMarkAllReadView,
    AdminNotificationReadView,
    AdminPushPublicKeyView,
    AdminPushSubscriptionView,
    AdminTeamDetailView,
    AdminTeamListCreateView,
    AdminTeamMemberDetailView,
    AdminTeamMemberListCreateView,
)

urlpatterns = [
    path("projects/", AdminProjectListCreateView.as_view()),
    path("projects/<int:pk>/", AdminProjectDetailView.as_view()),
    path("projects/<int:pk>/performance/", AdminProjectPerformanceView.as_view()),
    path("teams/", AdminTeamListCreateView.as_view()),
    path("teams/<int:pk>/", AdminTeamDetailView.as_view()),
    path("team-members/", AdminTeamMemberListCreateView.as_view()),
    path("team-members/<int:pk>/", AdminTeamMemberDetailView.as_view()),
    path("notifications/", AdminNotificationListView.as_view()),
    path("notifications/mark-all-read/", AdminNotificationMarkAllReadView.as_view()),
    path("notifications/delete-all/", AdminNotificationDeleteAllView.as_view()),
    path("notifications/<int:pk>/", AdminNotificationDeleteView.as_view()),
    path("notifications/<int:pk>/read/", AdminNotificationReadView.as_view()),
    path("push/public-key/", AdminPushPublicKeyView.as_view()),
    path("push/subscriptions/", AdminPushSubscriptionView.as_view()),
]
