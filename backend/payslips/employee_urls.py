from django.urls import path

from .views import EmployeePayslipDownloadView, EmployeePayslipListView

urlpatterns = [
    path("payslips/", EmployeePayslipListView.as_view()),
    path("payslips/<int:pk>/download/", EmployeePayslipDownloadView.as_view()),
]
