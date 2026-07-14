from django.core.cache import cache


ACTIVE_TASK_CHAT_TTL_SECONDS = 90


def active_task_chat_key(user_id, task_id):
    return f"task_chat_active:{int(user_id)}:{int(task_id)}"


def is_task_chat_active(user_id, task_id):
    if not user_id or not task_id:
        return False
    return bool(cache.get(active_task_chat_key(user_id, task_id)))


def open_task_chat(user_id, task_id):
    cache.set(active_task_chat_key(user_id, task_id), 1, timeout=ACTIVE_TASK_CHAT_TTL_SECONDS)
    return True


def touch_task_chat(user_id, task_id):
    key = active_task_chat_key(user_id, task_id)
    if cache.get(key):
        cache.touch(key, timeout=ACTIVE_TASK_CHAT_TTL_SECONDS)
        return True
    return False


def close_task_chat(user_id, task_id):
    cache.delete(active_task_chat_key(user_id, task_id))
    return True
