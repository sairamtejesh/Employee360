from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("projects", "0013_team_chat_notification_type")]

    operations = [
        migrations.AddField(model_name="notification", name="chat_conversation_id", field=models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="notification", name="chat_message_id", field=models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="adminnotification", name="chat_conversation_id", field=models.PositiveBigIntegerField(blank=True, null=True)),
        migrations.AddField(model_name="adminnotification", name="chat_message_id", field=models.PositiveBigIntegerField(blank=True, null=True)),
    ]
