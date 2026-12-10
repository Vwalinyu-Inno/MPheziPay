import os
from decimal import Decimal
from dotenv import load_dotenv

load_dotenv()

class Config:
    APP_ENV = os.getenv("APP_ENV", "development").lower()
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-change-me")
    
    # Supabase PostgreSQL Config
    _db_url = os.getenv("DATABASE_URL", "sqlite:///supplierpay.db")
    # Supabase/Heroku sometimes provides postgres:// instead of postgresql://
    if _db_url.startswith("postgres://"):
        _db_url = _db_url.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_DATABASE_URI = _db_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    MAVAPAY_API_KEY = os.getenv("MAVAPAY_API_KEY", "").strip()
    MAVAPAY_WEBHOOK_SECRET = os.getenv("MAVAPAY_WEBHOOK_SECRET", "").strip()
    MAVAPAY_BASE_URL = os.getenv("MAVAPAY_BASE_URL", "https://staging.api.mavapay.co/api/v1").rstrip("/")
    REQUEST_TIMEOUT = 15

    PLATFORM_FEE_RATE = Decimal(os.getenv("PLATFORM_FEE_RATE", "0.015"))
    QUOTE_EXPIRY_MINUTES = int(os.getenv("QUOTE_EXPIRY_MINUTES", "2"))
    
    SUPPORTED_CURRENCIES = {"NGN", "ZAR", "KES"}
    COMPLETE_STATES = {"complete", "completed", "paid", "success", "settled"}

    ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "changeme")