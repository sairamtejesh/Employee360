from django.urls import path

from .views import (
    EmployeeAttendanceCalendarView, EmployeeAttendanceHistoryView, EmployeeAttendanceTodayView,
    EmployeeCheckInView, EmployeeCheckOutView, EmployeeRegularizationListCreateView,
)

urlpatterns = [
    path("attendance/today/", EmployeeAttendanceTodayView.as_view()),
    path("attendance/check-in/", EmployeeCheckInView.as_view()),
    path("attendance/check-out/", EmployeeCheckOutView.as_view()),
    path("attendance/history/", EmployeeAttendanceHistoryView.as_view()),
    path("attendance/calendar/", EmployeeAttendanceCalendarView.as_view()),
    path("attendance/regularizations/", EmployeeRegularizationListCreateView.as_view()),
]
