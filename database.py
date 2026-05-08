from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime

# ၁။ Database ချိတ်ဆက်မှု (Path ကို main.py နဲ့ ကိုက်အောင် စစ်ပါ)
SQLALCHEMY_DATABASE_URL = "sqlite:///./jbe_store.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, 
    connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# ၂။ Model များ သတ်မှတ်ခြင်း (Base အောက်မှာ အကုန်စုထားရပါမယ်)

class User(Base):
    __tablename__ = "users"
    __table_args__ = {'extend_existing': True}
    
    id = Column(Integer, primary_key=True, index=True)
    fullname = Column(String)
    email = Column(String, unique=True, index=True)
    password = Column(String, nullable=True)
    role = Column(String, default="user")
    provider = Column(String, default="local")
    profile_pic = Column(String, nullable=True)
    balance = Column(Integer, default=0)

class Package(Base):
    __tablename__ = "packages"
    __table_args__ = {'extend_existing': True}
    
    id = Column(Integer, primary_key=True, index=True)
    amount = Column(String)
    price = Column(String)
    image_url = Column(String, nullable=True) 

class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = {'extend_existing': True}
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    message = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

# ၃။ Table အားလုံး သတ်မှတ်ပြီးမှ create_all ကို ခေါ်ပါ
Base.metadata.create_all(bind=engine)