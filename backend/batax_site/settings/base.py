"""BaTax Django settings. Module name `config` does not conflict with root config.py."""
from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / '.env', override=False)
load_dotenv(PROJECT_ROOT / '.env.local', override=False)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {'1', 'true', 'yes', 'on'}


def env_list(name: str, default: str = '') -> list[str]:
    raw = os.getenv(name, default)
    return [item.strip() for item in raw.split(',') if item.strip()]


SECRET_KEY = (
    os.getenv('DJANGO_SECRET_KEY')
    or os.getenv('SECRET_KEY')
    or 'dev-only-insecure-change-me-32b-minimum!!'
)
DEBUG = env_bool('DJANGO_DEBUG', env_bool('DEBUG', False))
APP_ENV = os.getenv('APP_ENV', 'development').strip().lower() or 'development'
ALLOWED_HOSTS = env_list('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1')

# Vercel injects deployment hostnames; keep same-origin cookie/CSRF working without
# manually listing every preview URL. Bindings are not used — the SPA calls /api
# over public rewrites on the shared domain.
if env_bool('VERCEL', False) or os.getenv('VERCEL') == '1':
    for host in (
        os.getenv('VERCEL_URL'),
        os.getenv('VERCEL_BRANCH_URL'),
        os.getenv('VERCEL_PROJECT_PRODUCTION_URL'),
    ):
        if host and host not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(host)
    if '.vercel.app' not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append('.vercel.app')


INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'corsheaders',
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',
    'apps.accounts',
    'apps.wallet',
    'apps.subscriptions',
    'apps.billing',
    'apps.chats',
    'apps.assistant',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'batax_site.urls'
WSGI_APPLICATION = 'batax_site.wsgi.application'
ASGI_APPLICATION = 'batax_site.asgi.application'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

LANGUAGE_CODE = 'fa'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BACKEND_DIR / 'staticfiles'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'accounts.User'

# Database: PostgreSQL when DATABASE_HOST is set; otherwise SQLite for local/unit tests.
if os.getenv('DATABASE_HOST'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('DATABASE_NAME', 'batax'),
            'USER': os.getenv('DATABASE_USER', 'batax'),
            'PASSWORD': os.getenv('DATABASE_PASSWORD', ''),
            'HOST': os.getenv('DATABASE_HOST'),
            'PORT': os.getenv('DATABASE_PORT', '5432'),
            'CONN_MAX_AGE': 60,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': str(BACKEND_DIR / 'db.sqlite3'),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'apps.accounts.authentication.CookieJWTAuthentication',
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.getenv('THROTTLE_ANON', '60/min'),
        'user': os.getenv('THROTTLE_USER', '120/min'),
        'auth': os.getenv('THROTTLE_AUTH', '20/min'),
        'message': os.getenv('THROTTLE_MESSAGE', '30/min'),
        'checkout': os.getenv('THROTTLE_CHECKOUT', '20/min'),
    },
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'EXCEPTION_HANDLER': 'apps.assistant.exceptions.persian_exception_handler',
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=int(os.getenv('JWT_ACCESS_TOKEN_MINUTES', '15'))),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=int(os.getenv('JWT_REFRESH_TOKEN_DAYS', '7'))),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# Same-origin via Nginx in Docker / Vercel rewrites; permissive only for local Vite proxy.
CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173')
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env_list(
    'CSRF_TRUSTED_ORIGINS',
    'http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080',
)
if env_bool('VERCEL', False) or os.getenv('VERCEL') == '1':
    for host in (
        os.getenv('VERCEL_URL'),
        os.getenv('VERCEL_BRANCH_URL'),
        os.getenv('VERCEL_PROJECT_PRODUCTION_URL'),
    ):
        if not host:
            continue
        origin = host if host.startswith('http') else f'https://{host}'
        if origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(origin)
        if origin not in CORS_ALLOWED_ORIGINS:
            CORS_ALLOWED_ORIGINS.append(origin)

CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = 'Lax'
# Secure cookies on Vercel HTTPS unless explicitly overridden.
_cookie_secure_default = env_bool('VERCEL', False) or os.getenv('VERCEL') == '1'
CSRF_COOKIE_SECURE = env_bool('COOKIE_SECURE', _cookie_secure_default)
SESSION_COOKIE_SECURE = env_bool('COOKIE_SECURE', _cookie_secure_default)
SESSION_COOKIE_SAMESITE = 'Lax'

REFRESH_COOKIE_NAME = os.getenv('REFRESH_COOKIE_NAME', 'batax_refresh')
REFRESH_COOKIE_PATH = '/api/v1/auth/'
REFRESH_COOKIE_SAMESITE = 'Lax'
REFRESH_COOKIE_SECURE = env_bool('COOKIE_SECURE', _cookie_secure_default)
REFRESH_COOKIE_HTTPONLY = True

TAX_COIN_MESSAGE_COST = int(os.getenv('TAX_COIN_MESSAGE_COST', '100'))
FREE_PLAN_COINS = int(os.getenv('FREE_PLAN_COINS', '400'))
PRO_PLAN_COINS = int(os.getenv('PRO_PLAN_COINS', '4000'))
PRO_PLAN_PRICE_MINOR_UNITS = int(os.getenv('PRO_PLAN_PRICE_MINOR_UNITS', '990000'))  # demo Rial
PRO_PLAN_CURRENCY = os.getenv('PRO_PLAN_CURRENCY', 'IRR')
ENABLE_DEVELOPMENT_COUPONS = env_bool('ENABLE_DEVELOPMENT_COUPONS', False)
ENABLE_BATAX100_COUPON = env_bool('ENABLE_BATAX100_COUPON', False)
DEVELOPMENT_COUPON_CODE = os.getenv('DEVELOPMENT_COUPON_CODE', 'BATAX100').strip().upper()
RAG_LIVE_ENABLED = env_bool('RAG_LIVE_ENABLED', False)
RAG_STALE_REQUEST_MINUTES = int(os.getenv('RAG_STALE_REQUEST_MINUTES', '15'))
RAG_MAX_QUERY_CHARS = int(os.getenv('RETRIEVAL_QUERY_MAX_CHARS', '4000'))
DAILY_AI_REQUEST_LIMIT = int(os.getenv('DAILY_AI_REQUEST_LIMIT', '40'))

if APP_ENV == 'production' and ENABLE_DEVELOPMENT_COUPONS:
    raise RuntimeError('ENABLE_DEVELOPMENT_COUPONS must be false in production')
if APP_ENV == 'production' and (not SECRET_KEY or SECRET_KEY.startswith('dev-only')):
    raise RuntimeError('DJANGO_SECRET_KEY must be set securely in production')

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'console': {'class': 'logging.StreamHandler'}},
    'root': {'handlers': ['console'], 'level': os.getenv('LOG_LEVEL', 'INFO')},
    'loggers': {
        'django.request': {'handlers': ['console'], 'level': 'WARNING', 'propagate': False},
        'batax': {'handlers': ['console'], 'level': 'INFO', 'propagate': False},
    },
}
