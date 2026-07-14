from django.urls import path

from .views import EmployeeAssetAcknowledgeView, EmployeeAssetListView, EmployeeAssetReturnRequestView

urlpatterns = [
    path("assets/", EmployeeAssetListView.as_view()),
    path("assets/<int:pk>/acknowledge/", EmployeeAssetAcknowledgeView.as_view()),
    path("assets/<int:pk>/return-request/", EmployeeAssetReturnRequestView.as_view()),
]
