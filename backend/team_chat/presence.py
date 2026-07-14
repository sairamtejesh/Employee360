from django.core.cache import cache


ACTIVE_CHAT_TTL_SECONDS = 90


def active_chat_cache_key(user_id, conversation_id):
    return f"chat_active:{int(user_id)}:{int(conversation_id)}"


def is_chat_active(user_id, conversation_id):
    if not user_id or not conversation_id:
        return False
    return int(cache.get(active_chat_cache_key(user_id, conversation_id), 0) or 0) > 0


def open_chat(user_id, conversation_id):
    key = active_chat_cache_key(user_id, conversation_id)
    if cache.add(key, 0, timeout=ACTIVE_CHAT_TTL_SECONDS):
        count = cache.incr(key)
    else:
        try:
            count = cache.incr(key)
        except ValueError:
            cache.set(key, 1, timeout=ACTIVE_CHAT_TTL_SECONDS)
            count = 1
    cache.touch(key, timeout=ACTIVE_CHAT_TTL_SECONDS)
    return count


def touch_chat(user_id, conversation_id):
    key = active_chat_cache_key(user_id, conversation_id)
    if cache.get(key):
        cache.touch(key, timeout=ACTIVE_CHAT_TTL_SECONDS)
        return True
    return False


def close_chat(user_id, conversation_id):
    key = active_chat_cache_key(user_id, conversation_id)
    try:
        count = max(cache.decr(key), 0)
    except ValueError:
        count = 0
    if count:
        cache.set(key, count, timeout=ACTIVE_CHAT_TTL_SECONDS)
    else:
        cache.delete(key)
    return count
