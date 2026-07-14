from django.db import models

from employees.models import EmployeeProfile
from tasks.models import Task


class DailyWorkUpdate(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        COMPLETED = "COMPLETED", "Completed"
        BLOCKED = "BLOCKED", "Blocked"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="work_updates")
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="work_updates")
    work_date = models.DateField()
    title = models.CharField(max_length=200)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices)
    time_spent_minutes = models.PositiveIntegerField(default=0)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-work_date", "-created_at"]
        indexes = [
            models.Index(fields=["employee", "-work_date", "-created_at"], name="workupd_emp_date_created_idx"),
            models.Index(fields=["work_date", "status"], name="workupd_date_status_idx"),
            models.Index(fields=["task", "work_date"], name="workupd_task_date_idx"),
        ]

    def __str__(self):
        return f"{self.employee} - {self.work_date}"
