from django.db.models.signals import m2m_changed, post_save
from django.dispatch import receiver

from .models import Task
from .work_tracking import sync_task_work_assignments


@receiver(post_save, sender=Task)
def create_task_work_assignments(sender, instance, **kwargs):
    sync_task_work_assignments(instance)


@receiver(m2m_changed, sender=Task.backend_developers.through)
@receiver(m2m_changed, sender=Task.frontend_developers.through)
@receiver(m2m_changed, sender=Task.testers.through)
def refresh_task_work_assignments(sender, instance, action, **kwargs):
    if action in {"post_add", "post_remove", "post_clear"}:
        sync_task_work_assignments(instance)
