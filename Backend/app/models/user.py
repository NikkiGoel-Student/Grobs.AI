"""
User models for authentication and subscriptions.
"""
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Float, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from app.database.session import Base


class User(Base):
    """User model for authentication."""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    stripe_customer_id = Column(String, nullable=True)
    
    # Profile fields
    full_name = Column(String, nullable=True)
    phone = Column(String, nullable=True)
    location = Column(String, nullable=True)
    title = Column(String, nullable=True)
    linkedin_url = Column(String, nullable=True)
    avatar_url = Column(String, nullable=True)
    bio = Column(Text, nullable=True)  # User bio/summary
    website = Column(String, nullable=True)  # Portfolio or personal website
    experience_level = Column(String, nullable=True)  # e.g., entry, mid, senior, lead
    
    email_verified_at = Column(DateTime, nullable=True)
    # Tokens issued before this moment are rejected (set on password change or reset)
    tokens_valid_after = Column(DateTime, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    resumes = relationship("Resume", back_populates="user", cascade="all, delete-orphan")
    subscriptions = relationship("UserSubscription", back_populates="user", cascade="all, delete-orphan")
    calendar_events = relationship("CalendarEvent", back_populates="user", cascade="all, delete-orphan")
    usage_events = relationship("UsageEvent", cascade="all, delete-orphan")
    applications = relationship("JobApplication", back_populates="user", cascade="all, delete-orphan")
    saved_jobs = relationship("SavedJob", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")
    interview_sessions = relationship("InterviewSession", back_populates="user", cascade="all, delete-orphan")


class SubscriptionPlan(Base):
    """Subscription plan model."""
    __tablename__ = "subscription_plans"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(Text)
    price = Column(Float)  # Price
    duration_days = Column(Integer)  # Subscription duration in days
    duration_months = Column(Integer, default=1)
    features = Column(JSON)  # Store as JSON
    is_active = Column(Boolean, default=True)
    stripe_price_id = Column(String, nullable=True)
    code = Column(String, nullable=True, unique=True)     # "free", "pro": what the code refers to
    limits = Column(JSON, nullable=True)                  # quota name -> number, null = unlimited
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user_subscriptions = relationship("UserSubscription", back_populates="plan")


class UserSubscription(Base):
    """User subscription model."""
    __tablename__ = "user_subscriptions"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    plan_id = Column(Integer, ForeignKey("subscription_plans.id"))
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    is_active = Column(Boolean, default=True)
    status = Column(String, default="active")  # active, cancelled, expired
    stripe_subscription_id = Column(String, nullable=True)
    cancel_at_period_end = Column(Boolean, default=False, server_default="false", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="subscriptions")
    plan = relationship("SubscriptionPlan", back_populates="user_subscriptions")


class UsageEvent(Base):
    """One use of a metered feature (plan limits, P5.4)."""
    __tablename__ = "usage_events"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class StripeEvent(Base):
    """Webhook events already applied: Stripe delivers some of them more than once."""
    __tablename__ = "stripe_events"

    id = Column(String, primary_key=True)
    type = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserSettings(Base):
    """User settings model for storing preferences."""
    __tablename__ = "user_settings"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    
    # Notification settings
    email_notifications = Column(Boolean, default=True)
    push_notifications = Column(Boolean, default=False)
    job_alerts = Column(Boolean, default=True)
    weekly_digest = Column(Boolean, default=True)
    marketing_emails = Column(Boolean, default=False)
    
    # Job preferences (Q7.3): empty country = taken from the latest resume
    job_country = Column(String(2), nullable=True)
    job_city = Column(String(100), nullable=True)
    include_remote = Column(Boolean, default=True, server_default="true", nullable=False)

    # UI preferences (stored server-side for consistency)
    dark_mode = Column(Boolean, default=True)
    theme = Column(String, default="dark")
    language = Column(String, default="en")
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="settings")


# Add settings relationship to User model
User.settings = relationship("UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan")

