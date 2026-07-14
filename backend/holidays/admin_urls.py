from django.urls import path

from .views import AdminHolidayDetailView, AdminHolidayListCreateView


urlpatterns = [
    path("holidays/", AdminHolidayListCreateView.as_view()),
    path("holidays/<int:pk>/", AdminHolidayDetailView.as_view()),
]
