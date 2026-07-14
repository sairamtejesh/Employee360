from rest_framework import serializers

from employees.serializers import EmployeeListSerializer
from .models import PayrollProfile, Payslip


class PayrollProfileSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)
    is_complete = serializers.BooleanField(read_only=True)

    class Meta:
        model = PayrollProfile
        fields = [
            "id",
            "employee",
            "employee_detail",
            "pan",
            "uan_number",
            "bank_account",
            "ifsc_code",
            "basic",
            "hra",
            "conveyance",
            "medical",
            "cca",
            "transport_allowance",
            "special_allowance",
            "other_allowance",
            "tds",
            "professional_tax",
            "advance_salary",
            "pf",
            "esi",
            "is_complete",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["employee", "created_at", "updated_at"]


class PayslipSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)
    pdf_url = serializers.SerializerMethodField()

    class Meta:
        model = Payslip
        fields = [
            "id",
            "employee",
            "employee_detail",
            "year",
            "month",
            "days_present",
            "working_days",
            "gross_salary",
            "total_deduction",
            "net_salary",
            "is_sent",
            "sent_at",
            "generated_at",
            "pdf_url",
        ]

    def get_pdf_url(self, obj):
        request = self.context.get("request")
        is_employee = getattr(getattr(request, "user", None), "role", "") == "EMPLOYEE"
        url = f"/api/employee/payslips/{obj.id}/download/" if is_employee else f"/api/admin/payroll/payslips/{obj.id}/download/"
        return request.build_absolute_uri(url) if request else url


class PayslipGenerateSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2020, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12)
    employee_ids = serializers.ListField(child=serializers.IntegerField(), required=False, allow_empty=True)
    send_email = serializers.BooleanField(default=False)
    working_days = serializers.IntegerField(min_value=1, max_value=31, required=False)


class PayslipAdjustSerializer(serializers.Serializer):
    days_present = serializers.DecimalField(max_digits=5, decimal_places=1, min_value=0, required=False)
    working_days = serializers.IntegerField(min_value=1, max_value=31, required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Provide days present or working days.")
        days_present = attrs.get("days_present")
        working_days = attrs.get("working_days")
        if days_present is not None and working_days is not None and days_present > working_days:
            raise serializers.ValidationError({"days_present": "Days present cannot be more than working days."})
        return attrs
