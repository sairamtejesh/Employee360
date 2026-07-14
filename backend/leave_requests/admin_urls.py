from django.urls import path

from .views import AdminAvailabilityTodayView, AdminLeaveBalanceReportView, AdminLeaveBalanceUpdateView, AdminLeaveRequestDecisionView, AdminLeaveRequestListView

urlpatterns = [
    path("leave-requests/", AdminLeaveRequestListView.as_view()),
    path("leave-requests/<int:pk>/decision/", AdminLeaveRequestDecisionView.as_view()),
    path("leave-requests/balances/", AdminLeaveBalanceReportView.as_view()),
    path("leave-requests/balances/<int:employee_id>/", AdminLeaveBalanceUpdateView.as_view()),
    path("availability/today/", AdminAvailabilityTodayView.as_view()),
]
