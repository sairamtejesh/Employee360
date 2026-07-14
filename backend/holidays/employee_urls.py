from django.urls import path

from .views import EmployeeHolidayListView


urlpatterns = [
    path("holidays/", EmployeeHolidayListView.as_view()),
]
