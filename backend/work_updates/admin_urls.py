from django.urls import path

from .views import AdminNotSubmittedView, AdminTodayWorkUpdateView, AdminWorkUpdateDetailView, AdminWorkUpdateListView

urlpatterns = [
    path("work-updates/", AdminWorkUpdateListView.as_view()),
    path("work-updates/<int:pk>/", AdminWorkUpdateDetailView.as_view()),
    path("work-updates/today/", AdminTodayWorkUpdateView.as_view()),
    path("work-updates/not-submitted/", AdminNotSubmittedView.as_view()),
]
