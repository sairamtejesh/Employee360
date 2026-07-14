from datetime import timedelta
from pathlib import Path
import os
import sys

from celery.schedules import crontab
from decouple import AutoConfig, Csv

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BASE_DIR.parent
config = AutoConfig(search_path=PROJECT_DIR)


def env_bool(name, default=False):
    value = config(name, default=str(default))
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on", "debug", "development"}


DEBUG = env_bool("DEBUG", False)
SECRET_KEY = config("SECRET_KEY", default="dev-secret-key")
USING_TEST_SETTINGS = os.environ.get("DJANGO_SETTINGS_MODULE", "").endswith(".test_settings")
if not DEBUG and SECRET_KEY == "dev-secret-key" and "test" not in sys.argv and not USING_TEST_SETTINGS:
    raise RuntimeError("SECRET_KEY must be configured for production.")

DEFAULT_ALLOWED_HOSTS = "localhost,127.0.0.1"
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default=DEFAULT_ALLOWED_HOSTS, cast=Csv())
CSRF_TRUSTED_ORIGINS = config(
    "CSRF_TRUSTED_ORIGINS",
    default="http://localhost:5173,http://127.0.0.1:5173",
    cast=Csv(),
)

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "accounts",
    "organizations",
    "employees",
    "employee_copilot",
    "team_chat",
    "tasks",
    "work_updates",
    "leave_requests",
    "holidays",
    "reports",
    "projects",
    "attendance",
    "payslips",
    "assets",
    "cafeteria",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "office_work_tracker.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "office_work_tracker.wsgi.application"
ASGI_APPLICATION = "office_work_tracker.asgi.application"

REDIS_URL = config("REDIS_URL", default="redis://127.0.0.1:6379/0")
CHANNEL_LAYER_BACKEND = config("CHANNEL_LAYER_BACKEND", default="redis").strip().lower()
if CHANNEL_LAYER_BACKEND in {"memory", "inmemory", "in_memory"}:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        },
    }
else:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {
                "hosts": [REDIS_URL],
            },
        },
    }

DB_OPTIONS = {}
DB_SSLMODE = config("DB_SSLMODE", default="")
DB_SSLROOTCERT = config("DB_SSLROOTCERT", default="")

if DB_SSLMODE:
    DB_OPTIONS["sslmode"] = DB_SSLMODE
if DB_SSLROOTCERT:
    DB_OPTIONS["sslrootcert"] = str((PROJECT_DIR / DB_SSLROOTCERT).resolve())

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("DB_NAME", default="office_work_tracker"),
        "USER": config("DB_USER", default="postgres"),
        "PASSWORD": config("DB_PASSWORD", default="postgres"),
        "HOST": config("DB_HOST", default="localhost"),
        "PORT": config("DB_PORT", default="5432"),
        "OPTIONS": DB_OPTIONS,
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
TASK_COMMENT_S3_BUCKET_NAME = config("TASK_COMMENT_S3_BUCKET_NAME", default=config("AWS_STORAGE_BUCKET_NAME", default=""))
TASK_COMMENT_S3_REGION_NAME = config("TASK_COMMENT_S3_REGION_NAME", default=config("AWS_S3_REGION_NAME", default="ap-south-1"))
TASK_COMMENT_S3_ACCESS_KEY_ID = config("TASK_COMMENT_S3_ACCESS_KEY_ID", default=config("AWS_ACCESS_KEY_ID", default=""))
TASK_COMMENT_S3_SECRET_ACCESS_KEY = config("TASK_COMMENT_S3_SECRET_ACCESS_KEY", default=config("AWS_SECRET_ACCESS_KEY", default=""))
TASK_COMMENT_S3_ENDPOINT_URL = config("TASK_COMMENT_S3_ENDPOINT_URL", default="")
TASK_COMMENT_S3_PUBLIC_URL = config("TASK_COMMENT_S3_PUBLIC_URL", default=TASK_COMMENT_S3_ENDPOINT_URL)
TASK_COMMENT_S3_PRESIGN_URLS = config("TASK_COMMENT_S3_PRESIGN_URLS", default=True, cast=bool)
TASK_COMMENT_S3_URL_EXPIRE_SECONDS = config("TASK_COMMENT_S3_URL_EXPIRE_SECONDS", default=3600, cast=int)
TASK_COMMENT_ATTACHMENT_MAX_SIZE_MB = config("TASK_COMMENT_ATTACHMENT_MAX_SIZE_MB", default=100, cast=int)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "auth": config("THROTTLE_AUTH_RATE", default="20/minute"),
        "auth_otp": config("THROTTLE_AUTH_OTP_RATE", default="8/minute"),
        "password_reset": config("THROTTLE_PASSWORD_RESET_RATE", default="5/minute"),
    },
    "DEFAULT_PAGINATION_CLASS": "office_work_tracker.pagination.DefaultCursorPagination",
    "PAGE_SIZE": 10,
    "EXCEPTION_HANDLER": "office_work_tracker.exceptions.custom_exception_handler",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=60),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=90),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

CORS_DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
CORS_ALLOWED_ORIGINS = config("CORS_ALLOWED_ORIGINS", default=CORS_DEFAULT_ORIGINS, cast=Csv())

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", not DEBUG)
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", not DEBUG)
SECURE_HSTS_SECONDS = config("SECURE_HSTS_SECONDS", default=0 if DEBUG else 31536000, cast=int)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", not DEBUG)
SECURE_HSTS_PRELOAD = env_bool("SECURE_HSTS_PRELOAD", False)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False
SESSION_ENGINE = "django.contrib.sessions.backends.db"

EMAIL_BACKEND = config("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = config("EMAIL_HOST", default="")
EMAIL_PORT = config("EMAIL_PORT", default=587, cast=int)
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_HOST_USER = config("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = config("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="no-reply@officeworktracker.local")
ROOT_SUPER_ADMIN_EMAIL = config("ROOT_SUPER_ADMIN_EMAIL", default="superadmin@example.com").strip().lower()
ROOT_SUPER_ADMIN_PASSWORD = config("ROOT_SUPER_ADMIN_PASSWORD", default="")
BUILTIN_MYHUB_ADMIN_EMAIL = config("BUILTIN_ORG_ADMIN_EMAIL", default="orgadmin@example.com").strip().lower()
BUILTIN_MYHUB_ADMIN_NAME = config("BUILTIN_ORG_ADMIN_NAME", default="Organization Admin")
BUILTIN_MYHUB_ORGANIZATION_NAME = config("BUILTIN_ORGANIZATION_NAME", default="Demo Organization")
BUILTIN_MYHUB_ORGANIZATION_EMAIL = config("BUILTIN_ORGANIZATION_EMAIL", default="organization@example.com")
ASSET_INVOICE_MAX_SIZE_MB = config("ASSET_INVOICE_MAX_SIZE_MB", default=5, cast=int)
DEFAULT_NOTIFICATION_CC = config(
    "EMAIL_CC_RECIPIENTS",
    default=config("DEFAULT_NOTIFICATION_CC", default=""),
    cast=Csv(),
)
FRONTEND_BASE_URL = config("FRONTEND_BASE_URL", default="http://localhost:5173")
DEFAULT_EMPLOYEE_OTP = config("DEFAULT_EMPLOYEE_OTP", default="123456")
DEFAULT_LOGIN_OTP = config("DEFAULT_LOGIN_OTP", default=DEFAULT_EMPLOYEE_OTP)
WEB_PUSH_VAPID_PUBLIC_KEY = config("WEB_PUSH_VAPID_PUBLIC_KEY", default="")
WEB_PUSH_VAPID_PRIVATE_KEY = config("WEB_PUSH_VAPID_PRIVATE_KEY", default="")
WEB_PUSH_VAPID_SUBJECT = config("WEB_PUSH_VAPID_SUBJECT", default=f"mailto:{DEFAULT_FROM_EMAIL}")
AI_PROVIDER = config("AI_PROVIDER", default="ollama")
AI_MODEL = config("AI_MODEL", default="qwen2.5:7b")
OLLAMA_BASE_URL = config("OLLAMA_BASE_URL", default="http://localhost:11434")
GROQ_API_KEY = config("GROQ_API_KEY", default="")
GROQ_BASE_URL = config("GROQ_BASE_URL", default="https://api.groq.com/openai/v1")
AI_REQUEST_TIMEOUT_SECONDS = config("AI_REQUEST_TIMEOUT_SECONDS", default=45, cast=int)
EMPLOYEE_COPILOT_ENABLED = env_bool("EMPLOYEE_COPILOT_ENABLED", False)

CELERY_BROKER_URL = config("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = config("CELERY_RESULT_BACKEND", default=REDIS_URL)
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", False)
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "send-daily-admin-summary": {
        "task": "tasks.tasks.queue_due_daily_summary_emails",
        "schedule": 60.0,
    },
    "expire-stale-employee-presence": {
        "task": "employees.tasks.expire_stale_presence",
        "schedule": 60.0,
    },
      "retry-failed-task-assignment-emails": {
        "task": "tasks.tasks.retry_failed_task_assignment_emails",
        "schedule": 300.0,
      },
      "process-attendance-automation": {
          "task": "attendance.tasks.process_attendance_automation",
          "schedule": 300.0,
      },
      "cafeteria-open-notification": {
          "task": "cafeteria.tasks.send_cafeteria_open_notification",
          "schedule": crontab(hour=12, minute=0),
      },
      "cafeteria-booking-reminders": {
          "task": "cafeteria.tasks.send_cafeteria_booking_reminders",
          "schedule": 60.0,
      },
      "cafeteria-expiry-notifications": {
          "task": "cafeteria.tasks.notify_expired_cafeteria_bookings",
          "schedule": 60.0,
      },
      "monthly-leave-credits": {
          "task": "leave_requests.tasks.process_monthly_leave_credits",
          "schedule": crontab(day_of_month=1, hour=0, minute=15),
      },
  }
