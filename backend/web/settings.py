"""Django 설정. 센터·심사용 기본값이 안전한 쪽이 되도록 짰다(docs/00 16절).

- DEBUG는 기본 꺼짐. 개발할 때만 환경변수 JEJU_DEV=1로 켠다.
  센터·심사 실행 경로(run.bat)에는 JEJU_DEV를 넣지 않는다.
- 이 PC 안(127.0.0.1)에서만 접속을 받는다.
- 실행 중 생기는 파일(DB·실행 ID 폴더·비밀키)은 전부 runtime/에 둔다. runtime/은 git 제외.
"""
import os
from pathlib import Path

# 레포 루트 (backend/web/settings.py에서 두 단계 위)
BASE_DIR = Path(__file__).resolve().parent.parent.parent

FRONTEND_DIR = BASE_DIR / "frontend"
RUNTIME_DIR = BASE_DIR / "runtime"
RUNS_DIR = RUNTIME_DIR / "runs"  # 실행 ID별 임시 폴더 (D11)
RUNTIME_DIR.mkdir(exist_ok=True)


ENV_PREFIX = "EXTERNAL_AI_"  # .env에서 이 이름으로 시작하는 줄만 읽는다(JEJU_DEV=1 같은 안전 설정을 파일이 바꾸지 못하게)


def load_env_file(path, environ):
    """.env의 EXTERNAL_AI_* 줄을 환경변수로 옮긴다. 이미 있는 값이 우선이고, 파일이 없거나 깨져도 조용히 넘어간다.
    값은 어디에도 출력하지 않는다. shortcut: 줄 끝 주석(`값 # 설명`)은 못 알아본다, 필요하면 그때 추가.
    """
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return
    for line in text.splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip().startswith(ENV_PREFIX):
            environ.setdefault(name.strip(), value.strip().strip("\"'"))


load_env_file(BASE_DIR / ".env", os.environ)


def _load_secret_key():
    """비밀키는 레포에 넣지 않는다. 환경변수 → runtime/secret_key.txt → 처음이면 새로 만든다."""
    key = os.environ.get("JEJU_SECRET_KEY")
    if key:
        return key
    key_file = RUNTIME_DIR / "secret_key.txt"
    if key_file.exists():
        return key_file.read_text(encoding="utf-8").strip()
    from django.core.management.utils import get_random_secret_key

    key = get_random_secret_key()
    key_file.write_text(key, encoding="utf-8")
    return key


SECRET_KEY = _load_secret_key()

DEBUG = os.environ.get("JEJU_DEV") == "1"

ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "backend.web.apps.WebConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # DEBUG=False에서 CSS·JS 서빙
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",  # POST(fetch 포함)에 CSRF 토큰 필수
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "backend.web.urls"
WSGI_APPLICATION = "backend.web.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [FRONTEND_DIR / "templates"],  # 화면 템플릿은 C의 frontend/templates/
        "APP_DIRS": True,  # admin 템플릿용
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DB_PATH = RUNTIME_DIR / "db.sqlite3"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DB_PATH,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

# 정적 파일: C의 frontend/static/. 외부 CDN 금지.
STATIC_URL = "static/"
STATICFILES_DIRS = [FRONTEND_DIR / "static"]
STATIC_ROOT = RUNTIME_DIR / "staticfiles"
STATIC_ROOT.mkdir(exist_ok=True)  # 없으면 whitenoise가 경고를 낸다
# collectstatic 없이도 frontend/static/을 바로 서빙한다(설치 단계를 줄이기 위함).
WHITENOISE_USE_FINDERS = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 업로드: 작은 파일은 메모리에서 처리하고, 혹시 디스크로 넘치면 시스템 임시 폴더가 아니라
# runtime/ 아래에 두어 삭제 대상 안에 머물게 한다(D11).
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_TEMP_DIR = RUNTIME_DIR / "upload_tmp"
FILE_UPLOAD_TEMP_DIR.mkdir(exist_ok=True)
