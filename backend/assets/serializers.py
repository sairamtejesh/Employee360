from django.conf import settings
from pathlib import Path
from rest_framework import serializers

from employees.models import EmployeeProfile
from employees.serializers import EmployeeListSerializer
from .models import AssetAssignment, AssetCategory, AssetMaintenanceLog, CompanyAsset


ALLOWED_INVOICE_TYPES = {"application/pdf", "image/jpeg", "image/png"}
ALLOWED_INVOICE_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
INVOICE_SIGNATURES = {
    "application/pdf": [b"%PDF-"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
}


class AssetCategorySerializer(serializers.ModelSerializer):
    scope = serializers.SerializerMethodField()

    class Meta:
        model = AssetCategory
        fields = ["id", "organization", "scope", "name", "description", "is_active", "created_at", "updated_at"]
        read_only_fields = ["organization", "scope", "created_at", "updated_at"]

    def get_scope(self, obj):
        return "GLOBAL" if obj.organization_id is None else "ORGANIZATION"

    def validate_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError("Category name must be at least 2 characters.")
        return value


class CompanyAssetSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    assigned_to = serializers.SerializerMethodField()
    invoice_file_url = serializers.SerializerMethodField()

    class Meta:
        model = CompanyAsset
        fields = [
            "id",
            "organization",
            "category",
            "category_name",
            "main_category",
            "sub_category",
            "sub_categories",
            "asset_name",
            "asset_code",
            "serial_number",
            "brand",
            "model",
            "purchase_date",
            "purchase_cost",
            "warranty_expiry_date",
            "vendor_name",
            "invoice_number",
            "invoice_file",
            "invoice_file_url",
            "condition",
            "status",
            "notes",
            "is_active",
            "assigned_to",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["organization", "category_name", "invoice_file_url", "assigned_to", "created_at", "updated_at"]
        extra_kwargs = {
            "serial_number": {"required": False, "allow_blank": True},
            "brand": {"required": False, "allow_blank": True},
            "model": {"required": False, "allow_blank": True},
            "vendor_name": {"required": False, "allow_blank": True},
            "invoice_number": {"required": False, "allow_blank": True},
            "notes": {"required": False, "allow_blank": True},
            "purchase_cost": {"required": False, "allow_null": True},
            "purchase_date": {"required": False, "allow_null": True},
            "warranty_expiry_date": {"required": False, "allow_null": True},
            "category": {"required": False, "allow_null": True},
            "main_category": {"required": False, "allow_blank": True},
            "sub_category": {"required": False, "allow_blank": True},
            "sub_categories": {"required": False},
            "invoice_file": {"required": False, "allow_empty_file": False},
        }

    def get_assigned_to(self, obj):
        assignment = getattr(obj, "_current_assignment", None) or obj.active_assignment
        if not assignment:
            return None
        return {
            "assignment_id": assignment.id,
            "employee_id": assignment.employee_id,
            "full_name": assignment.employee.user.full_name,
            "c_code": assignment.employee.c_code,
            "acknowledged": assignment.employee_acknowledged,
            "assigned_date": assignment.assigned_date,
        }

    def get_invoice_file_url(self, obj):
        if not obj.invoice_file:
            return ""
        request = self.context.get("request")
        path = f"/api/admin/assets/{obj.id}/invoice/"
        return request.build_absolute_uri(path) if request else path

    def validate_asset_code(self, value):
        return value.strip().upper()

    def validate_sub_categories(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Sub categories must be a list.")
        cleaned = []
        for item in value:
            item = str(item).strip()
            if not item:
                continue
            if len(item) > 80:
                raise serializers.ValidationError("Each sub category must be 80 characters or fewer.")
            if item.casefold() not in {existing.casefold() for existing in cleaned}:
                cleaned.append(item)
        if len(cleaned) > 25:
            raise serializers.ValidationError("Select no more than 25 sub categories.")
        return cleaned

    def validate_invoice_file(self, value):
        if not value:
            return value
        max_mb = getattr(settings, "ASSET_INVOICE_MAX_SIZE_MB", 5)
        if value.size > max_mb * 1024 * 1024:
            raise serializers.ValidationError(f"Invoice file must be {max_mb} MB or smaller.")
        content_type = getattr(value, "content_type", "")
        if content_type not in ALLOWED_INVOICE_TYPES:
            raise serializers.ValidationError("Invoice must be a PDF, JPG, JPEG, or PNG file.")
        extension = Path(value.name or "").suffix.lower()
        if extension not in ALLOWED_INVOICE_EXTENSIONS:
            raise serializers.ValidationError("Invoice file extension must be PDF, JPG, JPEG, or PNG.")
        header = value.read(16)
        value.seek(0)
        if not any(header.startswith(signature) for signature in INVOICE_SIGNATURES.get(content_type, [])):
            raise serializers.ValidationError("Invoice file content does not match the selected file type.")
        return value

    def validate(self, attrs):
        request = self.context.get("request")
        organization = getattr(getattr(request, "user", None), "organization", None)
        category = attrs.get("category", getattr(self.instance, "category", None))
        if organization and category and category.organization_id not in {None, organization.id}:
            raise serializers.ValidationError({"category": "Select a global or organization category."})
        return attrs


class AssetAssignmentSerializer(serializers.ModelSerializer):
    asset = CompanyAssetSerializer(read_only=True)
    employee = EmployeeListSerializer(read_only=True)

    class Meta:
        model = AssetAssignment
        fields = [
            "id",
            "asset",
            "employee",
            "assigned_date",
            "expected_return_date",
            "returned_date",
            "assignment_status",
            "issue_condition",
            "return_condition",
            "issue_notes",
            "return_notes",
            "acknowledgement_required",
            "employee_acknowledged",
            "employee_acknowledged_at",
            "created_at",
            "updated_at",
        ]


class AssetAssignSerializer(serializers.Serializer):
    employee_id = serializers.IntegerField()
    assigned_date = serializers.DateField(required=False)
    expected_return_date = serializers.DateField(required=False, allow_null=True)
    issue_condition = serializers.ChoiceField(choices=AssetAssignment.Condition.choices, default=AssetAssignment.Condition.GOOD)
    issue_notes = serializers.CharField(required=False, allow_blank=True)
    acknowledgement_required = serializers.BooleanField(default=True)

    def validate_employee_id(self, value):
        request = self.context["request"]
        try:
            employee = EmployeeProfile.objects.select_related("user").get(id=value, user__organization=request.user.organization, user__is_active=True)
        except EmployeeProfile.DoesNotExist:
            raise serializers.ValidationError("Select an active employee from your organization.")
        self.context["employee"] = employee
        return value


class AssetReturnSerializer(serializers.Serializer):
    returned_date = serializers.DateField(required=False)
    return_condition = serializers.ChoiceField(choices=AssetAssignment.Condition.choices)
    return_notes = serializers.CharField(required=False, allow_blank=True)


class AssetMaintenanceLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssetMaintenanceLog
        fields = [
            "id",
            "asset",
            "maintenance_type",
            "description",
            "cost",
            "vendor_name",
            "start_date",
            "end_date",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["asset", "created_at", "updated_at"]

    def validate(self, attrs):
        cost = attrs.get("cost", getattr(self.instance, "cost", None))
        if cost is not None and cost < 0:
            raise serializers.ValidationError({"cost": "Maintenance cost cannot be negative."})
        return attrs
