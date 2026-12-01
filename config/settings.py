"""Configurações do Restaura+.

Os valores vêm de variáveis de ambiente (ou do arquivo .env). Veja .env.example.
"""
from pathlib import Path
import os
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _carregar_env(caminho: Path) -> None:
    """Lê um arquivo .env simples (CHAVE=valor) sem dependências externas."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


_carregar_env(BASE_DIR / ".env")


def env(nome, padrao=None):
    return os.environ.get(nome, padrao)


def env_bool(nome, padrao=False):
    valor = os.environ.get(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "sim", "yes", "on"}


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-inseguro-troque-em-producao")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,*").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [u.strip() for u in env("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if u.strip()]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "apps.core",
    "apps.propriedades",
    "apps.monitoramento",
    "apps.carbono",
    "apps.financiamento",
    "apps.mercado",
    "apps.relatorios",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.UsuarioAtualMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.plataforma",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# ---------------------------------------------------------------------------
# Banco de dados
# Padrão: SQLite (funciona sem instalar nada). Para PostgreSQL/PostGIS, defina
# DATABASE_URL=postgres://usuario:senha@host:5432/banco e instale psycopg.
# ---------------------------------------------------------------------------
DATABASE_URL = env("DATABASE_URL", "")
if DATABASE_URL.startswith(("postgres://", "postgresql://", "postgis://")):
    from urllib.parse import parse_qs, unquote, urlparse

    _u = urlparse(DATABASE_URL)
    _query = parse_qs(_u.query)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(_u.path.lstrip("/")),
            "USER": unquote(_u.username or ""),
            "PASSWORD": unquote(_u.password or ""),
            "HOST": _u.hostname or "localhost",
            "PORT": str(_u.port or 5432),
            "CONN_MAX_AGE": 60,
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {
                # Neon exige TLS; respeita sslmode explícito na URL quando informado.
                "sslmode": _query.get("sslmode", ["require"])[0],
            },
        }
    }
else:
    if not DEBUG:
        raise ImproperlyConfigured(
            "DATABASE_URL precisa estar configurada em produção. "
            "A aplicação não pode alternar silenciosamente para SQLite, pois isso causa perda de dados nos deploys."
        )
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_USER_MODEL = "core.Usuario"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]
LOGIN_URL = "core:login"
LOGIN_REDIRECT_URL = "core:inicio"
LOGOUT_REDIRECT_URL = "core:login"

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Cuiaba"
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# ---------------------------------------------------------------------------
# Arquivos enviados (documentos, fotos, evidências)
# Padrão: disco local em media/. Para nuvem (S3 compatível), instale
# django-storages + boto3 e defina STORAGE_BACKEND=s3 com as variáveis AWS_*.
# ---------------------------------------------------------------------------
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGE_BACKEND = env("STORAGE_BACKEND", "local")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
if STORAGE_BACKEND == "s3":
    STORAGES["default"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": env("AWS_STORAGE_BUCKET_NAME", ""),
            "region_name": env("AWS_S3_REGION_NAME", ""),
            "endpoint_url": env("AWS_S3_ENDPOINT_URL") or None,
            "querystring_auth": True,
        },
    }

FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
EXTENSOES_DOCUMENTO = [".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx", ".csv", ".kml", ".geojson", ".zip"]
TAMANHO_MAXIMO_UPLOAD_MB = 10

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

# ---------------------------------------------------------------------------
# Plataforma
# ---------------------------------------------------------------------------
# Quando ligado, todo registro criado é marcado como DEMONSTRAÇÃO e a faixa de aviso aparece.
MODO_DEMONSTRACAO = env_bool("MODO_DEMONSTRACAO", True)

# Copernicus Data Space Ecosystem (Sentinel-2). Sem credenciais, a integração fica desligada.
COPERNICUS_CLIENT_ID = env("COPERNICUS_CLIENT_ID", "")
COPERNICUS_CLIENT_SECRET = env("COPERNICUS_CLIENT_SECRET", "")
COPERNICUS_TOKEN_URL = env(
    "COPERNICUS_TOKEN_URL",
    "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token",
)
COPERNICUS_SH_URL = env("COPERNICUS_SH_URL", "https://sh.dataspace.copernicus.eu")

# INPE (focos de calor). Endereço do CSV diário configurável; {data} = AAAAMMDD.
INPE_FOCOS_ATIVO = env_bool("INPE_FOCOS_ATIVO", False)
INPE_FOCOS_CSV_URL = env(
    "INPE_FOCOS_CSV_URL",
    "https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/focos_diario_br_{data}.csv",
)
INPE_RAIO_BUSCA_KM = float(env("INPE_RAIO_BUSCA_KM", "2"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"apps": {"handlers": ["console"], "level": "INFO"}},
}
