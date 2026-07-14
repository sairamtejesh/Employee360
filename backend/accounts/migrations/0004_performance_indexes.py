from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0003_user_permitted_screens_alter_user_role_and_more"),
    ]

    operations = [
        migrations.AddIndex(
            model_name="user",
            index=models.Index(fields=["organization", "role", "is_active"], name="user_org_role_active_idx"),
        ),
        migrations.AddIndex(
            model_name="user",
            index=models.Index(fields=["role", "-created_at"], name="user_role_created_idx"),
        ),
        migrations.AddIndex(
            model_name="adminotpverification",
            index=models.Index(fields=["user", "is_used", "-created_at"], name="adminotp_user_used_idx"),
        ),
        migrations.AddIndex(
            model_name="adminotpverification",
            index=models.Index(fields=["user", "otp", "-created_at"], name="adminotp_verify_idx", condition=Q(is_used=False)),
        ),
    ]
