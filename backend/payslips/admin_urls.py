from django.urls import path

from .views import (
    AdminPayrollProfileDetailView,
    AdminPayrollProfileListView,
    AdminPayslipAdjustView,
    AdminPayslipDeleteView,
    AdminPayslipDownloadView,
    AdminPayslipGenerateView,
    AdminPayslipListView,
    AdminPayslipSendView,
)

urlpatterns = [
    path("payroll/profiles/", AdminPayrollProfileListView.as_view()),
    path("payroll/profiles/<int:employee_id>/", AdminPayrollProfileDetailView.as_view()),
    path("payroll/payslips/", AdminPayslipListView.as_view()),
    path("payroll/payslips/generate/", AdminPayslipGenerateView.as_view()),
    path("payroll/payslips/<int:pk>/download/", AdminPayslipDownloadView.as_view()),
    path("payroll/payslips/<int:pk>/send/", AdminPayslipSendView.as_view()),
    path("payroll/payslips/<int:pk>/adjust/", AdminPayslipAdjustView.as_view()),
    path("payroll/payslips/<int:pk>/delete/", AdminPayslipDeleteView.as_view()),
]
