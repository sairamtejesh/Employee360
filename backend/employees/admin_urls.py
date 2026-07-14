from django.urls import path

from .views import (
    AdminDepartmentDetailView,
    AdminDepartmentListCreateView,
    AdminDesignationDetailView,
    AdminDesignationListCreateView,
    AdminEmployeeAnalyticsView,
    AdminEmployeeDetailView,
    AdminEmployeeListCreateView,
    AdminEmployeePresenceListView,
    AdminPolicyDetailView,
    AdminPolicyListCreateView,
)

urlpatterns = [
    path("employees/departments/", AdminDepartmentListCreateView.as_view()),
    path("employees/departments/<int:pk>/", AdminDepartmentDetailView.as_view()),
    path("employees/designations/", AdminDesignationListCreateView.as_view()),
    path("employees/designations/<int:pk>/", AdminDesignationDetailView.as_view()),
    path("policies/", AdminPolicyListCreateView.as_view()),
    path("policies/<int:pk>/", AdminPolicyDetailView.as_view()),
    path("employees/", AdminEmployeeListCreateView.as_view()),
    path("employees/presence/", AdminEmployeePresenceListView.as_view()),
    path("employees/<int:pk>/analytics/", AdminEmployeeAnalyticsView.as_view()),
    path("employees/<int:pk>/", AdminEmployeeDetailView.as_view()),
]
