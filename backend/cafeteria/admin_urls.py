from django.urls import path

from .views import (
    AdminCafeteriaBookingsView,
    AdminCafeteriaCancelBookingView,
    AdminCafeteriaDashboardView,
    AdminCafeteriaTableDetailView,
    AdminCafeteriaTableListCreateView,
    CafeteriaActivityView,
    CafeteriaSettingsView,
    CafeteriaSlotsView,
    CafeteriaTodayLayoutView,
)

urlpatterns = [
    path("cafeteria/tables/", AdminCafeteriaTableListCreateView.as_view()),
    path("cafeteria/tables/<int:pk>/", AdminCafeteriaTableDetailView.as_view()),
    path("cafeteria/dashboard/", AdminCafeteriaDashboardView.as_view()),
    path("cafeteria/activity/", CafeteriaActivityView.as_view()),
    path("cafeteria/bookings/", AdminCafeteriaBookingsView.as_view()),
    path("cafeteria/bookings/<int:pk>/", AdminCafeteriaCancelBookingView.as_view()),
    path("cafeteria/settings/", CafeteriaSettingsView.as_view()),
    path("cafeteria/today-layout/", CafeteriaTodayLayoutView.as_view()),
    path("cafeteria/slots/", CafeteriaSlotsView.as_view()),
    path("hrm/cafeteria/tables/", AdminCafeteriaTableListCreateView.as_view()),
    path("hrm/cafeteria/tables/<int:pk>/", AdminCafeteriaTableDetailView.as_view()),
    path("hrm/cafeteria/dashboard/", AdminCafeteriaDashboardView.as_view()),
    path("hrm/cafeteria/settings/", CafeteriaSettingsView.as_view()),
    path("hrm/cafeteria/slots/", CafeteriaSlotsView.as_view()),
]
