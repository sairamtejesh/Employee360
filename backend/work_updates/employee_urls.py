from django.urls import path

from .views import EmployeeTodayWorkUpdateView, EmployeeWorkUpdateDetailView, EmployeeWorkUpdateListCreateView

urlpatterns = [
    path("work-updates/", EmployeeWorkUpdateListCreateView.as_view()),
    path("work-updates/today/", EmployeeTodayWorkUpdateView.as_view()),
    path("work-updates/<int:pk>/", EmployeeWorkUpdateDetailView.as_view()),
]
