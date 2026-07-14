from django.urls import path

from .views import EmployeePolicyListView, EmployeeProfilePictureView, EmployeeProfileSelfView

urlpatterns = [
    path("policies/", EmployeePolicyListView.as_view()),
    path("profile/", EmployeeProfileSelfView.as_view()),
    path("profile/picture/", EmployeeProfilePictureView.as_view()),
]
