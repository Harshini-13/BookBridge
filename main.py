import os
import re
import math
import uuid
import random
from collections import Counter
from datetime import datetime, timedelta
from typing import Optional

import jwt
from passlib.context import CryptContext
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import Base, engine, get_db, SessionLocal
from models import User, Book, BookRequest, SupportTicket

SECRET_KEY = "bookbridge-dev-secret-key-change-in-production"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(FRONTEND_DIR, exist_ok=True)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

app = FastAPI(title="BookBridge API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

Base.metadata.create_all(bind=engine)


class UserCreate(BaseModel):
    name: str
    email: str
    password: str
    college: str = "NIT Trichy"
    city: str = "Tiruchirappalli"

class RequestCreate(BaseModel):
    message: str = ""

class OTPVerify(BaseModel):
    otp: str

class ChatQuery(BaseModel):
    question: str

class TicketCreate(BaseModel):
    email: Optional[str] = "student@bookbridge.edu"
    message: str


def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except jwt.PyJWTError:
        raise credentials_exception
    user = db.query(User).filter(User.id == int(user_id)).first()
    if user is None:
        raise credentials_exception
    return user


CHAT_KB = [
    ("how to upload sell exchange donate post book list",
     "Click '+ Post Book' in the navbar. Fill in title, author, category, condition, choose Sell, Exchange, or Donate, and optionally attach a cover photo."),
    ("how does 4 digit otp handover verification work meetup",
     "When the owner accepts a request in their Dashboard, a 4-digit OTP is generated for the requester. At the meetup, the owner enters that OTP to mark the book Completed."),
    ("price cost free donate cheap discount affordable",
     "Donate listings are free. Exchange lets you swap books. Sell listings are discounted student prices."),
    ("login signup account register password dashboard",
     "Click 'Login' to sign in or register. Open Dashboard to manage requests and 4-digit OTP handovers."),
    ("search filter category tnpsc engineering novels",
     "Use the search bar, category pills, or listing type tabs (All, Sell, Exchange, Donate)."),
    ("location campus handover shipping courier delivery",
     "BookBridge supports hyper-local campus handovers with no courier fees."),
    ("developer support bug issue help contact ticket",
     "Click 'Report to Dev' in the chat widget to submit a support ticket."),
]

def _tokenize(text: str):
    return re.findall(r"[a-z0-9]+", text.lower())

def match_chatbot_answer(question: str) -> str:
    q_tokens = _tokenize(question)
    if not q_tokens:
        return "Please type a question about uploading books, OTP handovers, or exchanges."
    q_counts = Counter(q_tokens)
    best_score = 0.0
    best_answer = None
    for keywords, answer in CHAT_KB:
        k_counts = Counter(_tokenize(keywords))
        common = set(q_counts) & set(k_counts)
        if not common:
            continue
        dot = sum(q_counts[w] * k_counts[w] for w in common)
        q_norm = math.sqrt(sum(v * v for v in q_counts.values()))
        k_norm = math.sqrt(sum(v * v for v in k_counts.values()))
        score = dot / (q_norm * k_norm) if q_norm and k_norm else 0.0
        if score > best_score:
            best_score = score
            best_answer = answer
    if best_score >= 0.15 and best_answer:
        return best_answer
    return "I'm not sure about that yet. Ask about posting books or 4-digit OTP handovers, or click 'Report to Dev'."


def seed_data():
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            demo1 = User(
                name="Priya Sharma", email="priya@bookbridge.edu",
                password_hash=hash_password("student123"),
                college="NIT Trichy", city="Tiruchirappalli",
            )
            demo2 = User(
                name="Arjun Kumar", email="arjun@bookbridge.edu",
                password_hash=hash_password("student123"),
                college="Anna University", city="Chennai",
            )
            db.add_all([demo1, demo2])
            db.commit()
            db.refresh(demo1)
            db.refresh(demo2)

            db.add_all([
                Book(title="Data Structures & Algorithms", author="Narasimha Karumanchi", category="Engineering",
                     condition="Like New", listing_type="Sell", price=250, location="NIT Trichy",
                     description="Clean copy with minimal highlights.", owner_id=demo1.id),
                Book(title="TNPSC Group 4 Complete Guide", author="Sura Publications", category="TNPSC",
                     condition="Good", listing_type="Donate", price=0, location="Trichy Central",
                     description="Free donation after prelims.", owner_id=demo1.id),
                Book(title="Atomic Habits", author="James Clear", category="Non-Fiction",
                     condition="Like New", listing_type="Exchange", price=0, location="PSG Tech",
                     description="Open to swap for Deep Work.", owner_id=demo2.id),
                Book(title="Engineering Mathematics I", author="B.S. Grewal", category="Engineering",
                     condition="Good", listing_type="Sell", price=320, location="Anna University",
                     description="44th edition, all pages intact.", owner_id=demo2.id),
            ])
            db.commit()
    finally:
        db.close()

seed_data()


@app.post("/auth/signup")
def signup(payload: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email is already registered.")
    user = User(
        name=payload.name.strip(), email=payload.email.lower().strip(),
        password_hash=hash_password(payload.password),
        college=payload.college.strip(), city=payload.city.strip(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token({"sub": str(user.id)})
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email, "college": user.college, "city": user.city}}

@app.post("/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username.lower().strip()).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token({"sub": str(user.id)})
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "name": user.name, "email": user.email, "college": user.college, "city": user.city}}

@app.get("/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    return {"id": current_user.id, "name": current_user.name, "email": current_user.email, "college": current_user.college, "city": current_user.city}


def serialize_book(book: Book, db: Session):
    owner = db.query(User).filter(User.id == book.owner_id).first()
    return {
        "id": book.id, "title": book.title, "author": book.author, "category": book.category,
        "condition": book.condition, "listing_type": book.listing_type, "price": book.price,
        "location": book.location, "description": book.description, "image_url": book.image_url,
        "status": book.status, "owner_id": book.owner_id,
        "owner_name": owner.name if owner else "Student",
        "owner_college": owner.college if owner else book.location,
    }

@app.get("/books")
def list_books(
    category: Optional[str] = None, listing_type: Optional[str] = None,
    search: Optional[str] = None, db: Session = Depends(get_db),
):
    query = db.query(Book)
    if category and category.lower() != "all":
        query = query.filter(Book.category.ilike(category))
    if listing_type and listing_type.lower() != "all":
        query = query.filter(Book.listing_type.ilike(listing_type))
    if search:
        term = f"%{search.strip()}%"
        query = query.filter((Book.title.ilike(term)) | (Book.author.ilike(term)) | (Book.location.ilike(term)))
    return [serialize_book(b, db) for b in query.order_by(Book.created_at.desc()).all()]

@app.post("/books")
async def create_book(
    title: str = Form(...), author: str = Form(...), category: str = Form(...),
    condition: str = Form("Good"), listing_type: str = Form(...), price: float = Form(0.0),
    location: str = Form("NIT Trichy"), description: str = Form(""),
    image: Optional[UploadFile] = File(None),
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    image_url = ""
    if image and image.filename:
        ext = os.path.splitext(image.filename)[1].lower()
        filename = f"{uuid.uuid4().hex}{ext}"
        with open(os.path.join(UPLOAD_DIR, filename), "wb") as f:
            f.write(await image.read())
        image_url = f"/uploads/{filename}"
    final_price = 0.0 if listing_type in ("Donate", "Exchange") else max(0.0, price)
    book = Book(
        title=title.strip(), author=author.strip(), category=category.strip(),
        condition=condition, listing_type=listing_type, price=final_price,
        location=location.strip(), description=description.strip(), image_url=image_url,
        owner_id=current_user.id,
    )
    db.add(book)
    db.commit()
    db.refresh(book)
    return serialize_book(book, db)

@app.delete("/books/{book_id}")
def delete_book(book_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")
    if book.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own listings.")
    db.delete(book)
    db.commit()
    return {"message": "Book deleted."}


@app.post("/books/{book_id}/request")
def request_book(book_id: int, payload: RequestCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    book = db.query(Book).filter(Book.id == book_id).first()
    if not book:
        raise HTTPException(status_code=404, detail="Book not found.")
    if book.owner_id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot request your own book.")
    if book.status == "Completed":
        raise HTTPException(status_code=400, detail="Book already handed over.")
    existing = db.query(BookRequest).filter(
        BookRequest.book_id == book_id, BookRequest.requester_id == current_user.id,
        BookRequest.status.in_(["Pending", "Accepted"]),
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Active request already exists.")
    req = BookRequest(
        book_id=book.id, requester_id=current_user.id, owner_id=book.owner_id,
        request_type="Buy" if book.listing_type == "Sell" else book.listing_type,
        message=payload.message.strip(), status="Pending",
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return {"message": "Request sent!", "request_id": req.id}

@app.get("/requests/me")
def my_requests(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    def format_req(r: BookRequest, is_owner: bool):
        book = db.query(Book).filter(Book.id == r.book_id).first()
        other_id = r.requester_id if is_owner else r.owner_id
        other = db.query(User).filter(User.id == other_id).first()
        return {
            "id": r.id, "book_id": r.book_id, "book_title": book.title if book else "Removed Book",
            "listing_type": book.listing_type if book else r.request_type, "price": book.price if book else 0,
            "status": r.status, "message": r.message,
            "other_user": other.name if other else "Student", "other_college": other.college if other else "",
            "otp_code": r.otp_code if (not is_owner and r.status == "Accepted") else None,
        }
    received = db.query(BookRequest).filter(BookRequest.owner_id == current_user.id).order_by(BookRequest.created_at.desc()).all()
    sent = db.query(BookRequest).filter(BookRequest.requester_id == current_user.id).order_by(BookRequest.created_at.desc()).all()
    return {"received": [format_req(r, True) for r in received], "sent": [format_req(r, False) for r in sent]}

@app.patch("/requests/{request_id}/accept")
def accept_request(request_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = db.query(BookRequest).filter(BookRequest.id == request_id).first()
    if not req or req.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Request not found.")
    req.status = "Accepted"
    req.otp_code = f"{random.randint(1000, 9999)}"
    db.commit()
    return {"message": "Request accepted! 4-digit OTP sent to requester.", "status": req.status}

@app.patch("/requests/{request_id}/reject")
def reject_request(request_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = db.query(BookRequest).filter(BookRequest.id == request_id).first()
    if not req or req.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Request not found.")
    req.status = "Rejected"
    db.commit()
    return {"message": "Request rejected."}

@app.post("/requests/{request_id}/verify-otp")
def verify_otp(request_id: int, payload: OTPVerify, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    req = db.query(BookRequest).filter(BookRequest.id == request_id).first()
    if not req or req.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="Request not found.")
    if req.status != "Accepted":
        raise HTTPException(status_code=400, detail="Request must be accepted first.")
    if payload.otp.strip() != req.otp_code:
        raise HTTPException(status_code=400, detail="Invalid 4-digit OTP.")
    req.status = "Completed"
    book = db.query(Book).filter(Book.id == req.book_id).first()
    if book:
        book.status = "Completed"
    db.commit()
    return {"message": "OTP verified! Handover Completed."}


@app.post("/chatbot/ask")
def chatbot_ask(payload: ChatQuery):
    return {"reply": match_chatbot_answer(payload.question)}

@app.post("/support/tickets")
def create_ticket(payload: TicketCreate, db: Session = Depends(get_db)):
    ticket = SupportTicket(user_email=payload.email, message=payload.message.strip())
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return {"message": "Ticket submitted!", "ticket_id": ticket.id}

@app.get("/admin/tickets")
def list_tickets(db: Session = Depends(get_db)):
    tickets = db.query(SupportTicket).order_by(SupportTicket.created_at.desc()).all()
    return [{"id": t.id, "email": t.user_email, "message": t.message, "status": t.status} for t in tickets]


@app.get("/")
def serve_index():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if not os.path.isfile(index_path):
        raise HTTPException(status_code=404, detail=f"Missing frontend file: {index_path}")
    return FileResponse(index_path)