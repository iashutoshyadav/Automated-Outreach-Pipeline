from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime

@dataclass
class Company:
    domain: str
    name: str = ""
    industry: str = ""
    employee_count: int = 0
    linkedin_url: str = ""
    country: str = ""

@dataclass
class Contact:
    first_name: str
    last_name: str
    full_name: str
    title: str
    linkedin_url: str
    company_domain: str
    company_name: str = ""
    company_industry: str = ""
    email: Optional[str] = None
    email_verified: bool = False

    @property
    def display_name(self) -> str:
        return self.full_name or f"{self.first_name} {self.last_name}".strip()

@dataclass
class SendResult:
    contact: Contact
    status: str          # "sent" | "failed" | "skipped"
    message_id: Optional[str] = None
    error: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)
