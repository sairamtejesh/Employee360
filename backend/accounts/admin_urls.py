from django.urls import path

from .views import AdminActivityLogListView, GlobalSettingsView, LoginAuditListView, SubAdminDetailView, SubAdminListCreateView

urlpatterns = [
    path("global-settings/", GlobalSettingsView.as_view()),
    path("sub-admins/", SubAdminListCreateView.as_view()),
    path("sub-admins/<int:pk>/", SubAdminDetailView.as_view()),
    path("security/login-audits/", LoginAuditListView.as_view()),
    path("security/activity-logs/", AdminActivityLogListView.as_view()),
]
