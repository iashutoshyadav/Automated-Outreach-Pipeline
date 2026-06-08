import os
import sys
from dotenv import load_dotenv

load_dotenv()
class Config:
    # API Keys
    OCEAN_API_KEY: str = os.getenv("OCEAN_API_KEY", "")
    PROSPEO_API_KEY: str = os.getenv("PROSPEO_API_KEY", "")
    EAZYREACH_CLIENT_ID: str = os.getenv("EAZYREACH_CLIENT_ID", "")
    EAZYREACH_CLIENT_SECRET: str = os.getenv("EAZYREACH_CLIENT_SECRET", os.getenv("EAZYREACH_API_KEY", ""))
    EMAIL_PROVIDER: str = os.getenv("EMAIL_PROVIDER", "resend")  # "resend" or "brevo"
    RESEND_API_KEY: str = os.getenv("RESEND_API_KEY", "")
    BREVO_API_KEY: str = os.getenv("BREVO_API_KEY", "")

    # Sender identity (must be a verified sender in Brevo)
    SENDER_EMAIL: str = os.getenv("SENDER_EMAIL", "")
    SENDER_NAME: str = os.getenv("SENDER_NAME", "")

    # Pipeline tuning
    OCEAN_MAX_COMPANIES: int = int(os.getenv("OCEAN_MAX_COMPANIES", "10"))
    PROSPEO_MAX_CONTACTS_PER_DOMAIN: int = int(os.getenv("PROSPEO_MAX_CONTACTS_PER_DOMAIN", "2"))
    SENIORITY_LEVELS: list = ["C-Suite", "Vice President", "Founder/Owner", "Director", "Head", "Partner"]

    # Rate limits — seconds between consecutive calls to each API
    OCEAN_RATE_LIMIT: float = float(os.getenv("OCEAN_RATE_LIMIT", "1.0"))
    PROSPEO_RATE_LIMIT: float = float(os.getenv("PROSPEO_RATE_LIMIT", "2.0"))
    EAZYREACH_RATE_LIMIT: float = float(os.getenv("EAZYREACH_RATE_LIMIT", "1.0"))
    BREVO_RATE_LIMIT: float = float(os.getenv("BREVO_RATE_LIMIT", "0.2"))

    # Base URLs (override if the provider changes their endpoints)
    OCEAN_BASE_URL: str = os.getenv("OCEAN_BASE_URL", "https://api.ocean.io")
    PROSPEO_BASE_URL: str = os.getenv("PROSPEO_BASE_URL", "https://api.prospeo.io")
    EAZYREACH_BASE_URL: str = os.getenv("EAZYREACH_BASE_URL", "https://api.superflow.run")
    BREVO_BASE_URL: str = os.getenv("BREVO_BASE_URL", "https://api.brevo.com/v3")

    def validate(self) -> None:
        provider_key = "RESEND_API_KEY" if self.EMAIL_PROVIDER == "resend" else "BREVO_API_KEY"
        provider_val = self.RESEND_API_KEY if self.EMAIL_PROVIDER == "resend" else self.BREVO_API_KEY
        required = {
            "OCEAN_API_KEY": self.OCEAN_API_KEY,
            "PROSPEO_API_KEY": self.PROSPEO_API_KEY,
            provider_key: provider_val,
            "SENDER_EMAIL": self.SENDER_EMAIL,
            "SENDER_NAME": self.SENDER_NAME,
        }
        missing = [k for k, v in required.items() if not v]
        if missing:
            print(f"[ERROR] Missing required .env keys: {', '.join(missing)}")
            print("Copy .env.example to .env and fill in all values.")
            sys.exit(1)
config = Config()
