from django.conf import settings
from django.db import models


class Holiday(models.Model):
    class HolidayType(models.TextChoices):
        NATIONAL = "NATIONAL", "National Holiday"
        FESTIVAL = "FESTIVAL", "Festival"
        COMPANY = "COMPANY", "Company Holiday"
        OPTIONAL = "OPTIONAL", "Optional Holiday"
        OTHER = "OTHER", "Other"

    class Color(models.TextChoices):
        EMERALD = "EMERALD", "Emerald"
        BLUE = "BLUE", "Blue"
        VIOLET = "VIOLET", "Violet"
        AMBER = "AMBER", "Amber"
        ROSE = "ROSE", "Rose"
        CYAN = "CYAN", "Cyan"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="holidays")
    title = models.CharField(max_length=150)
    date = models.DateField()
    holiday_type = models.CharField(max_length=20, choices=HolidayType.choices, default=HolidayType.COMPANY)
    color = models.CharField(max_length=20, choices=Color.choices, default=Color.EMERALD)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_holidays",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["date", "title"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "date", "title"], name="unique_org_holiday_date_title"),
        ]
        indexes = [
            models.Index(fields=["organization", "date"], name="holiday_org_date_idx"),
        ]

    def __str__(self):
        return f"{self.title} - {self.date}"
