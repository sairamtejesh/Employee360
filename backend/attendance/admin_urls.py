from django.urls import path

from .views import (
    AdminAttendanceAuditListView, AdminAttendanceDashboardView, AdminAttendanceEventListView,
    AdminAttendanceExportView, AdminAttendancePolicyDetailView, AdminAttendancePolicyListCreateView,
    AdminAttendanceLookupView,
    AdminAttendanceRecordDetailView, AdminAttendanceRecordListView, AdminOfficeLocationDetailView,
    AdminOfficeLocationListCreateView, AdminRegularizationDecisionView, AdminRegularizationDetailView, AdminRegularizationListView,
)

urlpatterns = [
    path("attendance/dashboard/", AdminAttendanceDashboardView.as_view()),
    path("attendance/lookups/", AdminAttendanceLookupView.as_view()),
    path("attendance/records/", AdminAttendanceRecordListView.as_view()),
    path("attendance/records/<int:pk>/", AdminAttendanceRecordDetailView.as_view()),
    path("attendance/policies/", AdminAttendancePolicyListCreateView.as_view()),
    path("attendance/policies/<int:pk>/", AdminAttendancePolicyDetailView.as_view()),
    path("attendance/locations/", AdminOfficeLocationListCreateView.as_view()),
    path("attendance/locations/<int:pk>/", AdminOfficeLocationDetailView.as_view()),
    path("attendance/regularizations/", AdminRegularizationListView.as_view()),
    path("attendance/regularizations/<int:pk>/", AdminRegularizationDetailView.as_view()),
    path("attendance/regularizations/<int:pk>/decision/", AdminRegularizationDecisionView.as_view()),
    path("attendance/events/", AdminAttendanceEventListView.as_view()),
    path("attendance/audit-logs/", AdminAttendanceAuditListView.as_view()),
    path("attendance/export/<str:file_type>/", AdminAttendanceExportView.as_view()),
]
