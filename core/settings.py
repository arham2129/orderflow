import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.getenv("SECRET_KEY", "local-demo-only-change-before-hosting-345982314")
DEBUG = os.getenv("DEBUG") == "1"
ALLOWED_HOSTS = os.getenv("HOSTS", "localhost,127.0.0.1,testserver").split(",")
INSTALLED_APPS = [
    "django.contrib." + x
    for x in ("admin", "auth", "contenttypes", "sessions", "messages", "staticfiles")
] + ["rest_framework", "drf_spectacular", "core"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "core.urls"
TEMPLATES = [
    dict(
        BACKEND="django.template.backends.django.DjangoTemplates",
        DIRS=[BASE_DIR / "templates"],
        APP_DIRS=True,
        OPTIONS={
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    )
]
DATABASES = {
    "default": dict(
        ENGINE="django.db.backends.postgresql",
        NAME=os.getenv("PGDATABASE", "orderflow"),
        USER=os.getenv("PGUSER", "postgres"),
        PASSWORD=os.getenv("PGPASSWORD", "postgres"),
        HOST=os.getenv("PGHOST", "localhost"),
        PORT=os.getenv("PGPORT", "5432"),
    )
}
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TIME_ZONE = "UTC"
USE_TZ = True
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
}
SPECTACULAR_SETTINGS = {
    "TITLE": "orderflow API",
    "VERSION": "1.0",
    "SERVE_INCLUDE_SCHEMA": False,
}
REDIS_URL = os.getenv("REDIS_URL")
CELERY_BROKER_URL = os.getenv("BROKER_URL", REDIS_URL or "memory://")
CELERY_TASK_ALWAYS_EAGER = not os.getenv("BROKER_URL") and not REDIS_URL
CELERY_BEAT_SCHEDULE = {
    "maintenance": {"task": "core.tasks.maintain", "schedule": 60.0}
}
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend"
)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
    if REDIS_URL
    else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
PAYMENT_SECRET = os.getenv("PAYMENT_SECRET", "")
