from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("payslips", "0001_initial"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="payslip",
            name="pdf",
        ),
    ]
