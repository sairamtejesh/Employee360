from django.conf import settings
from django.db import models


class OfficeLocation(models.Model):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="office_locations")
    name = models.CharField(max_length=150)
    latitude = models.DecimalField(max_digits=10, decimal_places=7)
    longitude = models.DecimalField(max_digits=10, decimal_places=7)
    allowed_radius_meters = models.PositiveIntegerField(default=100)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_office_locations")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="unique_org_office_name")]
        indexes = [models.Index(fields=["organization", "is_active"], name="office_org_active_idx")]

    def __str__(self):
        return self.name


class AttendancePolicy(models.Model):
    class AssignmentScope(models.TextChoices):
        ORGANIZATION = "ORGANIZATION", "Organization"
        DEPARTMENT = "DEPARTMENT", "Department"
        TEAM = "TEAM", "Team"
        EMPLOYEE = "EMPLOYEE", "Employee"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="attendance_policies")
    name = models.CharField(max_length=150)
    assignment_scope = models.CharField(max_length=20, choices=AssignmentScope.choices, default=AssignmentScope.ORGANIZATION)
    department = models.CharField(max_length=100, blank=True)
    team = models.ForeignKey("projects.Team", null=True, blank=True, on_delete=models.CASCADE, related_name="attendance_policies")
    employee = models.ForeignKey("employees.EmployeeProfile", null=True, blank=True, on_delete=models.CASCADE, related_name="attendance_policies")
    priority = models.PositiveSmallIntegerField(default=0)
    office_start_time = models.TimeField()
    office_end_time = models.TimeField()
    grace_minutes = models.PositiveSmallIntegerField(default=15)
    minimum_work_minutes = models.PositiveSmallIntegerField(default=480)
    half_day_minutes = models.PositiveSmallIntegerField(default=240)
    maximum_early_checkout_minutes = models.PositiveSmallIntegerField(default=0)
    require_checkout = models.BooleanField(default=True)
    auto_checkout_time = models.TimeField(null=True, blank=True)
    allowed_late_count_per_month = models.PositiveSmallIntegerField(default=4)
    notify_hr_on_late_limit = models.BooleanField(default=True)
    notify_manager_on_late_limit = models.BooleanField(default=True)
    require_gps = models.BooleanField(default=True)
    gps_accuracy_threshold_meters = models.PositiveIntegerField(default=100)
    office_radius_meters = models.PositiveIntegerField(default=100)
    allow_multiple_office_locations = models.BooleanField(default=True)
    allow_gps_override = models.BooleanField(default=True)
    require_approved_wfh = models.BooleanField(default=True)
    allow_wfh_before_start_date = models.BooleanField(default=False)
    allow_wfh_after_end_date = models.BooleanField(default=False)
    allow_weekend_wfh = models.BooleanField(default=False)
    allow_holiday_wfh = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="created_attendance_policies")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-priority", "name"]
        indexes = [
            models.Index(fields=["organization", "is_active", "assignment_scope"], name="attpolicy_org_scope_idx"),
            models.Index(fields=["employee", "is_active"], name="attpolicy_employee_idx"),
            models.Index(fields=["team", "is_active"], name="attpolicy_team_idx"),
        ]

    def __str__(self):
        return self.name


class AttendanceRecord(models.Model):
    class Mode(models.TextChoices):
        OFFICE = "OFFICE", "Office"
        WORK_FROM_HOME = "WORK_FROM_HOME", "Work From Home"

    class Status(models.TextChoices):
        CHECKED_IN = "CHECKED_IN", "Checked In"
        PRESENT = "PRESENT", "Present"
        LATE = "LATE", "Late"
        HALF_DAY = "HALF_DAY", "Half Day"
        ABSENT = "ABSENT", "Absent"
        INCOMPLETE = "INCOMPLETE", "Incomplete"

    class Method(models.TextChoices):
        GPS = "GPS", "Browser GPS"
        FACE = "FACE", "Face Verification"
        QR = "QR", "QR Code"
        NFC = "NFC", "NFC"
        BIOMETRIC = "BIOMETRIC", "Biometric"
        API = "API", "API"
        ADMIN = "ADMIN", "Admin"

    employee = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="attendance_records")
    date = models.DateField()
    mode = models.CharField(max_length=20, choices=Mode.choices)
    attendance_status = models.CharField(max_length=20, choices=Status.choices, default=Status.CHECKED_IN)
    verification_method = models.CharField(max_length=20, choices=Method.choices, default=Method.GPS)
    policy = models.ForeignKey(AttendancePolicy, null=True, on_delete=models.SET_NULL, related_name="attendance_records")
    policy_snapshot = models.JSONField(default=dict)
    office = models.ForeignKey(OfficeLocation, null=True, blank=True, on_delete=models.SET_NULL, related_name="attendance_records")
    approved_wfh_request = models.ForeignKey("leave_requests.LeaveRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="attendance_records")
    check_in_at = models.DateTimeField()
    check_out_at = models.DateTimeField(null=True, blank=True)
    login_time = models.DateTimeField(null=True, blank=True)
    logout_time = models.DateTimeField(null=True, blank=True)
    check_in_latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    check_in_longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    check_in_accuracy_meters = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    check_out_latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    check_out_longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    check_out_accuracy_meters = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    check_in_distance_meters = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    check_out_distance_meters = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    browser = models.CharField(max_length=120, blank=True)
    operating_system = models.CharField(max_length=120, blank=True)
    session_id = models.CharField(max_length=255, blank=True)
    gross_work_minutes = models.PositiveIntegerField(default=0)
    net_work_minutes = models.PositiveIntegerField(default=0)
    is_late = models.BooleanField(default=False)
    late_minutes = models.PositiveIntegerField(default=0)
    gps_overridden = models.BooleanField(default=False)
    override_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-check_in_at"]
        constraints = [models.UniqueConstraint(fields=["employee", "date"], name="unique_employee_attendance_date")]
        indexes = [
            models.Index(fields=["employee", "-date"], name="attendance_emp_date_idx"),
            models.Index(fields=["date", "attendance_status"], name="attendance_date_status_idx"),
            models.Index(fields=["date", "mode"], name="attendance_date_mode_idx"),
            models.Index(fields=["is_late", "-date"], name="attendance_late_date_idx"),
        ]


class AttendanceEvent(models.Model):
    class EventType(models.TextChoices):
        CHECK_IN = "CHECK_IN", "Check In"
        CHECK_OUT = "CHECK_OUT", "Check Out"
        GPS_REJECTED = "GPS_REJECTED", "GPS Rejected"
        ATTENDANCE_REJECTED = "ATTENDANCE_REJECTED", "Attendance Rejected"

    attendance = models.ForeignKey(AttendanceRecord, null=True, blank=True, on_delete=models.CASCADE, related_name="events")
    employee = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="attendance_events")
    event_type = models.CharField(max_length=30, choices=EventType.choices)
    method = models.CharField(max_length=20, choices=AttendanceRecord.Method.choices, default=AttendanceRecord.Method.GPS)
    occurred_at = models.DateTimeField()
    latitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    accuracy_meters = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    distance_meters = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [models.Index(fields=["employee", "-occurred_at"], name="attevent_emp_time_idx")]


class AttendanceRegularization(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    employee = models.ForeignKey("employees.EmployeeProfile", on_delete=models.CASCADE, related_name="attendance_regularizations")
    attendance = models.ForeignKey(AttendanceRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="regularizations")
    date = models.DateField()
    requested_check_in = models.DateTimeField(null=True, blank=True)
    requested_check_out = models.DateTimeField(null=True, blank=True)
    reason = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_attendance_regularizations")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="attreg_status_created_idx"),
            models.Index(fields=["employee", "date", "status"], name="attreg_emp_date_status_idx"),
            models.Index(fields=["employee", "status", "-created_at"], name="attreg_emp_status_created_idx"),
        ]


class AttendanceAuditLog(models.Model):
    class Action(models.TextChoices):
        CREATED = "CREATED", "Created"
        EDITED = "EDITED", "Edited"
        DELETED = "DELETED", "Deleted"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CORRECTED = "CORRECTED", "Corrected"
        POLICY_CHANGED = "POLICY_CHANGED", "Policy Changed"
        LOCATION_CHANGED = "LOCATION_CHANGED", "Location Changed"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="attendance_audit_logs")
    attendance = models.ForeignKey(AttendanceRecord, null=True, blank=True, on_delete=models.SET_NULL, related_name="audit_logs")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="attendance_audit_logs")
    action = models.CharField(max_length=30, choices=Action.choices)
    old_value = models.JSONField(default=dict, blank=True)
    new_value = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["organization", "-created_at"], name="attaudit_org_created_idx")]
