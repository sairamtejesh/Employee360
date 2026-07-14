from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("employees", "0010_policy"),
        ("tasks", "0019_taskcomment_attachment_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="task",
            name="status",
            field=models.CharField(
                choices=[
                    ("PENDING", "Pending"),
                    ("IN_PROGRESS", "In Progress"),
                    ("PUSHED_TO_TESTING", "Pushed to Testing"),
                    ("REOPENED", "Reopened"),
                    ("TESTING_VERIFIED", "Testing Verified"),
                    ("FRONTEND_PENDING", "Frontend Pending"),
                    ("FRONTEND_IN_PROGRESS", "Frontend In Progress"),
                    ("PRODUCTION_REQUESTED", "Production Requested"),
                    ("PRODUCTION", "Production"),
                    ("COMPLETED", "Completed"),
                    ("BLOCKED", "Blocked"),
                    ("CANCELLED", "Cancelled"),
                ],
                default="PENDING",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="task",
            name="testing_status",
            field=models.CharField(
                blank=True,
                choices=[
                    ("PENDING", "Pending"),
                    ("IN_PROGRESS", "In Progress"),
                    ("PUSHED_TO_TESTING", "Pushed to Testing"),
                    ("REOPENED", "Reopened"),
                    ("TESTING_VERIFIED", "Testing Verified"),
                    ("FRONTEND_PENDING", "Frontend Pending"),
                    ("FRONTEND_IN_PROGRESS", "Frontend In Progress"),
                    ("PRODUCTION_REQUESTED", "Production Requested"),
                    ("PRODUCTION", "Production"),
                    ("COMPLETED", "Completed"),
                    ("BLOCKED", "Blocked"),
                    ("CANCELLED", "Cancelled"),
                ],
                max_length=20,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="task",
            name="frontend_developers",
            field=models.ManyToManyField(blank=True, related_name="frontend_tasks", to="employees.employeeprofile"),
        ),
        migrations.AddField(
            model_name="task",
            name="testers",
            field=models.ManyToManyField(blank=True, related_name="multi_testing_tasks", to="employees.employeeprofile"),
        ),
    ]
