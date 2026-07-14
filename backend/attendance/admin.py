from django.contrib import admin

from .models import AttendanceAuditLog, AttendanceEvent, AttendancePolicy, AttendanceRecord, AttendanceRegularization, OfficeLocation


admin.site.register([OfficeLocation, AttendancePolicy, AttendanceRecord, AttendanceEvent, AttendanceRegularization, AttendanceAuditLog])
