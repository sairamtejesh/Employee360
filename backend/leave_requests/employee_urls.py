from django.urls import path

from .views import EmployeeLeaveBalanceView, EmployeeLeaveHistoryView, EmployeeLeaveRequestCancelView, EmployeeLeaveRequestListCreateView

urlpatterns = [
    path("leave-requests/", EmployeeLeaveRequestListCreateView.as_view()),
    path("leave-requests/<int:pk>/cancel/", EmployeeLeaveRequestCancelView.as_view()),
    path("leave-balance/", EmployeeLeaveBalanceView.as_view()),
    path("leave-history/", EmployeeLeaveHistoryView.as_view()),
]
