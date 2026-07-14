from django.urls import path

from .views import (
    EmployeeNotificationListView,
    EmployeeNotificationDeleteAllView,
    EmployeeNotificationDeleteView,
    EmployeeNotificationMarkAllReadView,
    EmployeeNotificationReadView,
    EmployeeProjectListView,
    EmployeePushPublicKeyView,
    EmployeePushSubscriptionView,
)

urlpatterns = [
    path("projects/", EmployeeProjectListView.as_view()),
    path("notifications/", EmployeeNotificationListView.as_view()),
    path("notifications/mark-all-read/", EmployeeNotificationMarkAllReadView.as_view()),
    path("notifications/delete-all/", EmployeeNotificationDeleteAllView.as_view()),
    path("notifications/<int:pk>/", EmployeeNotificationDeleteView.as_view()),
    path("notifications/<int:pk>/read/", EmployeeNotificationReadView.as_view()),
    path("push/public-key/", EmployeePushPublicKeyView.as_view()),
    path("push/subscriptions/", EmployeePushSubscriptionView.as_view()),
]
