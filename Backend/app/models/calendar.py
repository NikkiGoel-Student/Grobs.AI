from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from app.database.session import Base

class CalendarEvent(Base):
    __tablename__ = "calendar_events"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    start_time = Column(DateTime, nullable=True)
    end_time = Column(DateTime, nullable=True)
    event_type = Column(String, default="interview") # interview, networking, preparation
    date = Column(String, nullable=True) # Store as YYYY-MM-DD
    time = Column(String, nullable=True) # Store as HH:MM
    platform = Column(String, default="Google Meet")
    type = Column(String, default="interview") # interview, networking, preparation
    status = Column(String, default="scheduled") # scheduled, completed, cancelled
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="calendar_events")
