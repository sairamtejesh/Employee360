from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.views import APIView
from rest_framework.generics import ListAPIView, RetrieveUpdateAPIView

from accounts.permissions import IsAdminUserRole, IsEmployeeUserRole
from employees.models import EmployeeProfile
from office_work_tracker.pagination import paginated_api_response
from office_work_tracker.responses import api_response
from office_work_tracker.tenancy import scope_employees_for_admin
from .models import PayrollProfile, Payslip
from .serializers import PayrollProfileSerializer, PayslipAdjustSerializer, PayslipGenerateSerializer, PayslipSerializer
from .services import build_payslip, notify_payslip_available, payslip_filename, refresh_payslip_pdf, render_payslip_pdf_for_download


class AdminPayrollProfileListView(ListAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = PayrollProfileSerializer
    required_admin_screen = "payroll"

    def get_queryset(self):
        employees = scope_employees_for_admin(
            EmployeeProfile.objects.select_related("user").filter(user__is_active=True),
            self.request.user,
        )
        PayrollProfile.objects.bulk_create(
            [PayrollProfile(employee=employee) for employee in employees if not hasattr(employee, "payroll_profile")],
            ignore_conflicts=True,
        )
        queryset = PayrollProfile.objects.select_related("employee__user").filter(employee__in=employees)
        search = self.request.query_params.get("search")
        if search:
            queryset = queryset.filter(
                Q(employee__user__full_name__icontains=search)
                | Q(employee__c_code__icontains=search)
                | Q(pan__icontains=search)
            )
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Payroll profiles fetched.")


class AdminPayrollProfileDetailView(RetrieveUpdateAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = PayrollProfileSerializer
    required_admin_screen = "payroll"
    lookup_url_kwarg = "employee_id"

    def get_object(self):
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), self.request.user)
        employee = get_object_or_404(employees, pk=self.kwargs["employee_id"])
        profile, _ = PayrollProfile.objects.get_or_create(employee=employee)
        return profile

    def retrieve(self, request, *args, **kwargs):
        return api_response(True, "Payroll profile fetched.", self.get_serializer(self.get_object()).data)

    def update(self, request, *args, **kwargs):
        serializer = self.get_serializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return api_response(True, "Payroll profile updated.", self.get_serializer(serializer.save()).data)


class AdminPayslipListView(ListAPIView):
    permission_classes = [IsAdminUserRole]
    serializer_class = PayslipSerializer
    required_admin_screen = "payroll"

    def get_queryset(self):
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), self.request.user)
        queryset = Payslip.objects.select_related("employee__user", "payroll_profile").filter(employee__in=employees)
        year = self.request.query_params.get("year")
        month = self.request.query_params.get("month")
        employee = self.request.query_params.get("employee")
        if year:
            queryset = queryset.filter(year=year)
        if month:
            queryset = queryset.filter(month=month)
        if employee:
            queryset = queryset.filter(employee_id=employee)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Payslips fetched.")


class AdminPayslipGenerateView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "payroll"

    def post(self, request):
        serializer = PayslipGenerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        year = serializer.validated_data["year"]
        month = serializer.validated_data["month"]
        send_email = serializer.validated_data["send_email"]
        working_days = serializer.validated_data.get("working_days")
        employees = scope_employees_for_admin(
            EmployeeProfile.objects.select_related("user").filter(user__is_active=True),
            request.user,
        )
        employee_ids = serializer.validated_data.get("employee_ids") or []
        if employee_ids:
            employees = employees.filter(id__in=employee_ids)
        generated = []
        skipped = []
        for employee in employees:
            profile, _ = PayrollProfile.objects.get_or_create(employee=employee)
            if not profile.is_complete:
                skipped.append({"employee": employee.id, "reason": "Payroll profile is incomplete."})
                continue
            payslip = build_payslip(employee, profile, year, month, generated_by=request.user, working_days=working_days)
            if send_email:
                notify_payslip_available(payslip, send_email=True)
            generated.append(payslip)
        return api_response(
            True,
            "Payslips generated.",
            {
                "generated": PayslipSerializer(generated, many=True, context={"request": request}).data,
                "skipped": skipped,
            },
            201,
        )


class AdminPayslipDownloadView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "payroll"

    def get(self, request, pk):
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), request.user)
        payslip = get_object_or_404(Payslip.objects.select_related("employee__user", "payroll_profile").filter(employee__in=employees), pk=pk)
        response = HttpResponse(render_payslip_pdf_for_download(payslip), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{payslip_filename(payslip)}"'
        return response


class AdminPayslipSendView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "payroll"

    def post(self, request, pk):
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), request.user)
        payslip = get_object_or_404(Payslip.objects.select_related("employee__user", "payroll_profile").filter(employee__in=employees), pk=pk)
        send_email = request.data.get("send_email", True)
        notify_payslip_available(payslip, send_email=send_email)
        return api_response(True, "Payslip sent to employee panel.", PayslipSerializer(payslip, context={"request": request}).data)


class AdminPayslipAdjustView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "payroll"

    def patch(self, request, pk):
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), request.user)
        payslip = get_object_or_404(
            Payslip.objects.select_related("employee__user", "payroll_profile").filter(employee__in=employees),
            pk=pk,
        )
        serializer = PayslipAdjustSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if "working_days" in serializer.validated_data:
            payslip.working_days = serializer.validated_data["working_days"]
        if "days_present" in serializer.validated_data:
            payslip.days_present = serializer.validated_data["days_present"]
        if payslip.days_present > payslip.working_days:
            return api_response(False, "Days present cannot be more than working days.", None, 400)
        payslip.save(update_fields=["days_present", "working_days"])
        refresh_payslip_pdf(payslip)
        return api_response(True, "Payslip attendance days updated.", PayslipSerializer(payslip, context={"request": request}).data)


class AdminPayslipDeleteView(APIView):
    permission_classes = [IsAdminUserRole]
    required_admin_screen = "payroll"

    def delete(self, request, pk):
        employees = scope_employees_for_admin(EmployeeProfile.objects.select_related("user"), request.user)
        payslip = get_object_or_404(Payslip.objects.filter(employee__in=employees), pk=pk)
        payslip.delete()
        return api_response(True, "Payslip deleted.", None)


class EmployeePayslipListView(ListAPIView):
    permission_classes = [IsEmployeeUserRole]
    serializer_class = PayslipSerializer
    required_employee_screen = "payslips"

    def get_queryset(self):
        queryset = Payslip.objects.select_related("employee__user", "payroll_profile").filter(
            employee__user=self.request.user,
            is_sent=True,
        )
        year = self.request.query_params.get("year")
        if year:
            queryset = queryset.filter(year=year)
        return queryset

    def list(self, request, *args, **kwargs):
        return paginated_api_response(self, self.get_queryset(), "Payslips fetched.")


class EmployeePayslipDownloadView(APIView):
    permission_classes = [IsEmployeeUserRole]
    required_employee_screen = "payslips"

    def get(self, request, pk):
        payslip = get_object_or_404(Payslip.objects.select_related("employee__user", "payroll_profile").filter(employee__user=request.user, is_sent=True), pk=pk)
        response = HttpResponse(render_payslip_pdf_for_download(payslip), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{payslip_filename(payslip)}"'
        return response
