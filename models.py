from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    college = Column(String, default="NIT Trichy")
    city = Column(String, default="Tiruchirappalli")
    created_at = Column(DateTime, default=datetime.utcnow)

    books = relationship("Book", back_populates="owner")

class Book(Base):
    __tablename__ = "books"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, index=True, nullable=False)
    author = Column(String, nullable=False)
    category = Column(String, index=True, nullable=False)
    condition = Column(String, default="Good")
    listing_type = Column(String, nullable=False)  # Sell, Exchange, Donate
    price = Column(Float, default=0.0)
    location = Column(String, default="Campus Library")
    description = Column(Text, default="")
    image_url = Column(String, default="")
    status = Column(String, default="Available")   # Available, Completed
    owner_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="books")

class BookRequest(Base):
    __tablename__ = "book_requests"

    id = Column(Integer, primary_key=True, index=True)
    book_id = Column(Integer, ForeignKey("books.id"))
    requester_id = Column(Integer, ForeignKey("users.id"))
    owner_id = Column(Integer, ForeignKey("users.id"))
    request_type = Column(String, nullable=False)
    message = Column(Text, default="")
    status = Column(String, default="Pending")     # Pending, Accepted, Rejected, Completed
    otp_code = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id = Column(Integer, primary_key=True, index=True)
    user_email = Column(String, nullable=True)
    message = Column(Text, nullable=False)
    status = Column(String, default="Open")
    created_at = Column(DateTime, default=datetime.utcnow)