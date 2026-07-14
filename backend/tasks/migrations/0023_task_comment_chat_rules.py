from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("tasks", "0022_targeted_production_push")]

    operations = [
        migrations.AddField(
            model_name="taskcomment",
            name="client_message_id",
            field=models.CharField(blank=True, max_length=80, null=True),
        ),
        migrations.CreateModel(
            name="TaskCommentVisibility",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("hidden_at", models.DateTimeField(auto_now_add=True)),
                ("comment", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="visibility_overrides", to="tasks.taskcomment")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="hidden_task_comments", to="accounts.user")),
            ],
        ),
        migrations.AddConstraint(
            model_name="taskcomment",
            constraint=models.UniqueConstraint(
                condition=models.Q(("client_message_id__isnull", False)),
                fields=("task", "commented_by", "client_message_id"),
                name="unique_task_comment_client_message",
            ),
        ),
        migrations.AddConstraint(
            model_name="taskcommentvisibility",
            constraint=models.UniqueConstraint(fields=("comment", "user"), name="unique_task_comment_visibility"),
        ),
        migrations.AddIndex(
            model_name="taskcommentvisibility",
            index=models.Index(fields=["user", "comment"], name="taskcomment_vis_user_idx"),
        ),
    ]
