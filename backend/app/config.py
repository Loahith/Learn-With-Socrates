import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()


class Config:
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me-dev-secret-change-me")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-jwt-secret-change-me-dev-jwt-secret-change-me")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=12)

    MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    MONGODB_DB = os.getenv("MONGODB_DB", "socraticai")

    UPLOAD_FOLDER = os.path.abspath(os.getenv("UPLOAD_FOLDER", "uploads"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
    ALLOWED_EXTENSIONS = {"pdf", "docx", "pptx", "txt", "md", "png", "jpg", "jpeg", "tiff", "bmp", "webp"}

    _cors_raw = os.getenv("CORS_ORIGINS", "*")
    CORS_ORIGINS = "*" if _cors_raw.strip() == "*" else [o.strip() for o in _cors_raw.split(",") if o.strip()]

    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

    TESSERACT_CMD = os.getenv("TESSERACT_CMD", "")

    # Email / SMTP & HTTP API Configuration
    BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")
    RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
    EMAIL_WEBHOOK_URL = os.getenv("EMAIL_WEBHOOK_URL", "")
    EMAIL_WEBHOOK_SECRET = os.getenv("EMAIL_WEBHOOK_SECRET", "")

    MAIL_SERVER = os.getenv("SMTP_SERVER") or os.getenv("MAIL_SERVER", "")
    MAIL_PORT = int(os.getenv("SMTP_PORT") or os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("SMTP_USER") or os.getenv("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.getenv("SMTP_PASS") or os.getenv("MAIL_PASSWORD", "")
    MAIL_USE_TLS = os.getenv("SMTP_USE_TLS", os.getenv("MAIL_USE_TLS", "true")).lower() in ("true", "1", "yes")
    MAIL_USE_SSL = os.getenv("SMTP_USE_SSL", os.getenv("MAIL_USE_SSL", "false")).lower() in ("true", "1", "yes")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER") or os.getenv("MAIL_FROM", "")
