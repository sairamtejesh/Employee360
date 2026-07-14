from django.urls import path

from accounts.views import AdminActivityLogListView, LoginAuditListView
from .views import OrganizationDetailView, OrganizationListCreateView, SuperAdminDashboardView

urlpatterns = [
    path("dashboard/", SuperAdminDashboardView.as_view()),
    path("security/login-audits/", LoginAuditListView.as_view()),
    path("security/activity-logs/", AdminActivityLogListView.as_view()),
    path("organizations/", OrganizationListCreateView.as_view()),
    path("organizations/<int:pk>/", OrganizationDetailView.as_view()),
]
