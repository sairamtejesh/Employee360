from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class AssetCategory(models.Model):
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="asset_categories",
    )
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_asset_categories",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["organization_id", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "name"],
                name="asset_category_org_name_unique",
            ),
            models.UniqueConstraint(
                fields=["name"],
                condition=Q(organization__isnull=True),
                name="asset_category_global_name_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "is_active"], name="assetcat_org_active_idx"),
        ]

    def __str__(self):
        scope = self.organization_id or "global"
        return f"{self.name} ({scope})"


class CompanyAsset(models.Model):
    class Condition(models.TextChoices):
        NEW = "NEW", "New"
        GOOD = "GOOD", "Good"
        FAIR = "FAIR", "Fair"
        DAMAGED = "DAMAGED", "Damaged"
        LOST = "LOST", "Lost"
        SCRAP = "SCRAP", "Scrap"

    class Status(models.TextChoices):
        AVAILABLE = "AVAILABLE", "Available"
        ASSIGNED = "ASSIGNED", "Assigned"
        RETURNED = "RETURNED", "Returned"
        UNDER_REPAIR = "UNDER_REPAIR", "Under Repair"
        LOST = "LOST", "Lost"
        SCRAPPED = "SCRAPPED", "Scrapped"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="company_assets")
    category = models.ForeignKey(AssetCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets")
    main_category = models.CharField(max_length=80, blank=True)
    sub_category = models.CharField(max_length=80, blank=True)
    sub_categories = models.JSONField(default=list, blank=True)
    asset_name = models.CharField(max_length=160)
    asset_code = models.CharField(max_length=60)
    serial_number = models.CharField(max_length=120, blank=True)
    brand = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=100, blank=True)
    purchase_date = models.DateField(null=True, blank=True)
    purchase_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    warranty_expiry_date = models.DateField(null=True, blank=True)
    vendor_name = models.CharField(max_length=160, blank=True)
    invoice_number = models.CharField(max_length=100, blank=True)
    invoice_file = models.FileField(upload_to="asset-invoices/%Y/%m/", blank=True)
    condition = models.CharField(max_length=20, choices=Condition.choices, default=Condition.GOOD)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.AVAILABLE)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_company_assets",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "asset_code"], name="asset_org_code_unique"),
            models.UniqueConstraint(
                fields=["organization", "serial_number"],
                condition=~Q(serial_number=""),
                name="asset_org_serial_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["organization"], name="asset_org_idx"),
            models.Index(fields=["category"], name="asset_category_idx"),
            models.Index(fields=["asset_code"], name="asset_code_idx"),
            models.Index(fields=["serial_number"], name="asset_serial_idx"),
            models.Index(fields=["status"], name="asset_status_idx"),
            models.Index(fields=["condition"], name="asset_condition_idx"),
            models.Index(fields=["warranty_expiry_date"], name="asset_warranty_idx"),
        ]

    def clean(self):
        super().clean()
        self.asset_code = (self.asset_code or "").strip().upper()
        self.serial_number = (self.serial_number or "").strip()
        self.main_category = (self.main_category or "").strip()
        self.sub_category = (self.sub_category or "").strip()
        cleaned_subcategories = []
        for value in self.sub_categories or []:
            value = str(value).strip()
            if value and value.casefold() not in {item.casefold() for item in cleaned_subcategories}:
                cleaned_subcategories.append(value)
        self.sub_categories = cleaned_subcategories
        self.sub_category = ", ".join(cleaned_subcategories)[:80] if cleaned_subcategories else self.sub_category
        if self.purchase_cost is not None and self.purchase_cost < 0:
            raise ValidationError({"purchase_cost": "Purchase cost cannot be negative."})
        if self.category and self.category.organization_id not in {None, self.organization_id}:
            raise ValidationError({"category": "Category must be global or from the same organization."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    @property
    def active_assignment(self):
        return self.assignments.filter(assignment_status__in=AssetAssignment.ACTIVE_STATUSES).first()

    def __str__(self):
        return f"{self.asset_code} - {self.asset_name}"


class AssetAssignment(models.Model):
    class Status(models.TextChoices):
        ASSIGNED = "ASSIGNED", "Assigned"
        RETURN_REQUESTED = "RETURN_REQUESTED", "Return Requested"
        RETURNED = "RETURNED", "Returned"
        LOST = "LOST", "Lost"
        DAMAGED = "DAMAGED", "Damaged"

    class Condition(models.TextChoices):
        NEW = "NEW", "New"
        GOOD = "GOOD", "Good"
        FAIR = "FAIR", "Fair"
        DAMAGED = "DAMAGED", "Damaged"
        LOST = "LOST", "Lost"

    ACTIVE_STATUSES = [Status.ASSIGNED, Status.RETURN_REQUESTED]

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="asset_assignments")
    asset = models.ForeignKey(CompanyAsset, on_delete=models.CASCADE, related_name="assignments")
    employee = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="asset_assignments")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="asset_assignments_made",
    )
    assigned_date = models.DateField(default=timezone.localdate)
    expected_return_date = models.DateField(null=True, blank=True)
    returned_date = models.DateField(null=True, blank=True)
    returned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="asset_returns_received",
    )
    assignment_status = models.CharField(max_length=20, choices=Status.choices, default=Status.ASSIGNED)
    issue_condition = models.CharField(max_length=20, choices=Condition.choices, default=Condition.GOOD)
    return_condition = models.CharField(max_length=20, choices=Condition.choices, blank=True)
    issue_notes = models.TextField(blank=True)
    return_notes = models.TextField(blank=True)
    acknowledgement_required = models.BooleanField(default=True)
    employee_acknowledged = models.BooleanField(default=False)
    employee_acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-assigned_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["asset"],
                condition=Q(assignment_status__in=["ASSIGNED", "RETURN_REQUESTED"]),
                name="asset_one_active_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "assignment_status"], name="assetasg_org_status_idx"),
            models.Index(fields=["employee", "assignment_status"], name="assetasg_emp_status_idx"),
            models.Index(fields=["asset", "-created_at"], name="assetasg_asset_created_idx"),
        ]

    def clean(self):
        super().clean()
        if self.asset_id and self.organization_id and self.asset.organization_id != self.organization_id:
            raise ValidationError({"asset": "Asset must belong to the same organization."})
        if self.employee_id and self.organization_id and self.employee.user.organization_id != self.organization_id:
            raise ValidationError({"employee": "Employee must belong to the same organization."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.asset_id} -> {self.employee_id}"


class AssetMaintenanceLog(models.Model):
    class MaintenanceType(models.TextChoices):
        REPAIR = "REPAIR", "Repair"
        SERVICE = "SERVICE", "Service"
        WARRANTY_CLAIM = "WARRANTY_CLAIM", "Warranty Claim"
        UPGRADE = "UPGRADE", "Upgrade"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="asset_maintenance_logs")
    asset = models.ForeignKey(CompanyAsset, on_delete=models.CASCADE, related_name="maintenance_logs")
    maintenance_type = models.CharField(max_length=30, choices=MaintenanceType.choices)
    description = models.TextField()
    cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    vendor_name = models.CharField(max_length=160, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_asset_maintenance_logs",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "status"], name="assetmaint_org_status_idx"),
            models.Index(fields=["asset", "-created_at"], name="assetmaint_asset_created_idx"),
        ]

    def clean(self):
        super().clean()
        if self.cost is not None and self.cost < 0:
            raise ValidationError({"cost": "Maintenance cost cannot be negative."})
        if self.asset_id and self.organization_id and self.asset.organization_id != self.organization_id:
            raise ValidationError({"asset": "Asset must belong to the same organization."})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.asset_id} {self.maintenance_type}"
