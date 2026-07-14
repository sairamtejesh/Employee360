from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0006_pushsubscription_user_nullable_employee"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="image",
            field=models.FileField(blank=True, upload_to="project-images/"),
        ),
    ]
