from rest_framework import serializers

from employees.serializers import EmployeeListSerializer
from .models import LeaveRequest


class LeaveRequestSerializer(serializers.ModelSerializer):
    employee_detail = EmployeeListSerializer(source="employee", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.full_name", read_only=True)
    total_days = serializers.IntegerField(read_only=True)

    class Meta:
        model = LeaveRequest
        fields = [
            "id",
            "employee",
            "employee_detail",
            "request_type",
            "leave_category",
            "start_date",
            "end_date",
            "total_days",
            "paid_leave_days",
            "lop_days",
            "reason",
            "status",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "decision_note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "employee",
            "status",
            "reviewed_by",
            "reviewed_at",
            "decision_note",
            "created_at",
            "updated_at",
        ]

    def validate(self, attrs):
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end_date = attrs.get("end_date", getattr(self.instance, "end_date", None))
        request_type = attrs.get("request_type", getattr(self.instance, "request_type", None))
        leave_category = attrs.get("leave_category", getattr(self.instance, "leave_category", ""))
        if start_date and end_date and start_date > end_date:
            raise serializers.ValidationError({"end_date": "End date must be on or after start date."})
        if request_type == LeaveRequest.RequestType.LEAVE and not leave_category:
            raise serializers.ValidationError({"leave_category": "Leave category is required for leave requests."})
        if request_type == LeaveRequest.RequestType.WORK_FROM_HOME:
            attrs["leave_category"] = ""
        return attrs


class LeaveDecisionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[LeaveRequest.Status.APPROVED, LeaveRequest.Status.REJECTED])
    decision_note = serializers.CharField(required=False, allow_blank=True, max_length=1000)


class LeaveBalanceUpdateSerializer(serializers.Serializer):
    year = serializers.IntegerField(min_value=2000, max_value=2100, required=False)
    leave_year_start = serializers.IntegerField(min_value=2000, max_value=2100, required=False)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    monthly_credit = serializers.DecimalField(max_digits=5, decimal_places=2, required=False, min_value=0, max_value=31)
    carry_forward = serializers.DecimalField(max_digits=6, decimal_places=2, required=False, min_value=0, max_value=365)
    leave_balance = serializers.DecimalField(max_digits=6, decimal_places=2, required=False, min_value=0, max_value=365)
    lop_days = serializers.DecimalField(max_digits=6, decimal_places=2, required=False, min_value=0, max_value=365)
    paid_used = serializers.DecimalField(max_digits=6, decimal_places=2, required=False, min_value=0, max_value=365)
    probation_end_date = serializers.DateField(required=False, allow_null=True)
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000)

    def validate(self, attrs):
        if not attrs.get("year") and not attrs.get("leave_year_start"):
            raise serializers.ValidationError({"year": "Leave year is required."})
        if any(key in attrs for key in ["monthly_credit", "carry_forward", "leave_balance", "lop_days", "paid_used"]) and not attrs.get("month"):
            raise serializers.ValidationError({"month": "Month is required for ledger edits."})
        return attrs
