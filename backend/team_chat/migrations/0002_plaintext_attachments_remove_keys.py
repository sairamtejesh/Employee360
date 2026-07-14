# Generated manually for plaintext team chat and attachment support.

import django.db.models.deletion
import tasks.storage
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("team_chat", "0001_initial"),
    ]

    operations = [
        migrations.RenameField(
            model_name="chatmessage",
            old_name="ciphertext",
            new_name="content",
        ),
        migrations.AlterField(
            model_name="chatmessage",
            name="content",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.RemoveField(
            model_name="chatmessage",
            name="iv",
        ),
        migrations.AddField(
            model_name="chatmessage",
            name="attachment",
            field=models.FileField(blank=True, storage=tasks.storage.TaskCommentAttachmentStorage(), upload_to="team-chat/%Y/%m/%d/"),
        ),
        migrations.AddField(
            model_name="chatmessage",
            name="attachment_name",
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name="chatmessage",
            name="attachment_content_type",
            field=models.CharField(blank=True, max_length=120),
        ),
        migrations.AddField(
            model_name="chatmessage",
            name="attachment_size",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AlterField(
            model_name="chatmessage",
            name="message_type",
            field=models.CharField(choices=[("TEXT", "Text"), ("ATTACHMENT", "Attachment")], default="TEXT", max_length=20),
        ),
        migrations.DeleteModel(
            name="ChatUserKey",
        ),
    ]
