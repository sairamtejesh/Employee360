from django.urls import path

from .views import (
    AdminAssetAssignView,
    AdminAssetAssignmentsView,
    AdminAssetCategoryListCreateView,
    AdminAssetDetailView,
    AdminAssetInvoiceView,
    AdminAssetListCreateView,
    AdminAssetMaintenanceDetailView,
    AdminAssetMaintenanceView,
    AdminAssetMarkDamagedView,
    AdminAssetMarkLostView,
    AdminAssetReturnView,
    AdminAssetSummaryView,
    AdminAssetUnassignView,
)

urlpatterns = [
    path("assets/categories/", AdminAssetCategoryListCreateView.as_view()),
    path("assets/summary/", AdminAssetSummaryView.as_view()),
    path("assets/", AdminAssetListCreateView.as_view()),
    path("assets/<int:pk>/", AdminAssetDetailView.as_view()),
    path("assets/<int:pk>/invoice/", AdminAssetInvoiceView.as_view()),
    path("assets/<int:pk>/assign/", AdminAssetAssignView.as_view()),
    path("assets/<int:pk>/return/", AdminAssetReturnView.as_view()),
    path("assets/<int:pk>/unassign/", AdminAssetUnassignView.as_view()),
    path("assets/<int:pk>/mark-lost/", AdminAssetMarkLostView.as_view()),
    path("assets/<int:pk>/mark-damaged/", AdminAssetMarkDamagedView.as_view()),
    path("assets/<int:pk>/assignments/", AdminAssetAssignmentsView.as_view()),
    path("assets/<int:pk>/maintenance/", AdminAssetMaintenanceView.as_view()),
    path("assets/maintenance/<int:pk>/", AdminAssetMaintenanceDetailView.as_view()),
]
