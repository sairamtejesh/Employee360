from django.urls import path

from .views import SuperAdminAssetCategoryListCreateView, SuperAdminAssetSummaryView

urlpatterns = [
    path("assets/summary/", SuperAdminAssetSummaryView.as_view()),
    path("assets/categories/", SuperAdminAssetCategoryListCreateView.as_view()),
]
