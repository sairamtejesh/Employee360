from django.urls import path

from .views import (
    DashboardReportView,
    DailyReportView,
    MonthlyReportView,
    PerformanceReportView,
    ProjectAnalyticsDashboardView,
    TaskAnalyticsReportView,
)

urlpatterns = [
    path("dashboard/", DashboardReportView.as_view()),
    path("project-dashboard/", ProjectAnalyticsDashboardView.as_view()),
    path("daily/", DailyReportView.as_view()),
    path("monthly/", MonthlyReportView.as_view()),
    path("performance/", PerformanceReportView.as_view()),
    path("tasks/", TaskAnalyticsReportView.as_view()),
]
