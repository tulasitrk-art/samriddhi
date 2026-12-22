import enum
from sqlalchemy import Column, DateTime, Index, Integer, Numeric, String, Text, CheckConstraint
from sqlalchemy.sql import func
from app.db.base import Base


class SchemeCategory(str, enum.Enum):
    MICRO = "MICRO"
    MICRO_WOMEN = "MICRO_WOMEN"
    TERM = "TERM"
    EDU_DOMESTIC = "EDU_DOMESTIC"
    EDU_ABROAD = "EDU_ABROAD"
    GREEN_ENERGY = "GREEN_ENERGY"
    SMALL_BUSINESS = "SMALL_BUSINESS"
    SANITATION = "SANITATION"
    ARTISAN = "ARTISAN"
    AGRI_WOMEN = "AGRI_WOMEN"
    HEALTHCARE_PWD = "HEALTHCARE_PWD"
    EV_TRANSPORT = "EV_TRANSPORT"


class SchemeStatus(str, enum.Enum):
    ACTIVE = "active"
    DRAFT = "draft"


class Scheme(Base):
    """PostgreSQL model for dynamically synced statutory welfare & concessional schemes."""

    __tablename__ = "schemes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    scheme_code = Column(String(64), unique=True, nullable=False)
    title = Column(String(255), nullable=False)
    state = Column(String(16), nullable=False, default="ALL")
    caste_category = Column(String(32), nullable=False, default="ALL")
    sector = Column(String(64), nullable=False, default="MICRO")
    max_loan_amount = Column(Numeric(14, 2), nullable=False, default=140000.00)
    interest_rate = Column(Numeric(5, 2), nullable=False, default=5.50)
    income_limit = Column(Numeric(14, 2), nullable=False, default=500000.00)
    source_url = Column(Text, nullable=True)
    source_hash = Column(String(64), nullable=False)
    status = Column(String(16), nullable=False, default=SchemeStatus.ACTIVE.value)
    synced_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Extended Samriddhi financial & UI metadata
    interest_rate_male = Column(Numeric(5, 2), nullable=False, default=6.50)
    govt_share_percent = Column(Numeric(5, 2), nullable=False, default=90.00)
    beneficiary_margin_percent = Column(Numeric(5, 2), nullable=False, default=10.00)
    moratorium_months = Column(Integer, nullable=False, default=3)
    max_tenure_years = Column(Integer, nullable=False, default=3)
    apex_corp = Column(String(64), nullable=True)
    description = Column(Text, nullable=True)
    eligibility_criteria = Column(Text, nullable=True)
    icon = Column(String(16), nullable=False, default="✨")

    __table_args__ = (
        CheckConstraint("status IN ('active', 'draft')", name="ck_schemes_status"),
        Index("idx_schemes_state", "state", postgresql_using="btree"),
        Index("idx_schemes_caste_category", "caste_category", postgresql_using="btree"),
        Index("idx_schemes_sector", "sector", postgresql_using="btree"),
        Index("idx_schemes_income_limit", "income_limit", postgresql_using="btree"),
    )
