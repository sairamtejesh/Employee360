import employees.storage
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("employees", "0008_employeeprofile_probation_end_date"),
    ]

    operations = [
        migrations.AddField(
            model_name="employeeprofile",
            name="profile_picture",
            field=models.FileField(blank=True, storage=employees.storage.EmployeeProfilePictureStorage(), upload_to="employee-profile-pictures/%Y/%m/"),
        ),
    ]
