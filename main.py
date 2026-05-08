# --- Imports စုစည်းခြင်း ---
import os, shutil, re, json, threading, asyncio, httpx
import aiofiles
from datetime import datetime, timedelta
from fastapi import FastAPI, Request, Form, Depends, HTTPException, File, UploadFile, Query, BackgroundTasks
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
import telebot
from pydantic import BaseModel

from database import SessionLocal, User, Package, engine, Base, Notification

class OrderRequest(BaseModel):
    package_id: int
    game_id: str
    server_id: str

# --- Config ---
TELEGRAM_BOT_TOKEN = "8792933057:AAHQ2VyKqZ3b3Ym8ikIOVl7KjBKSRohLfaI"
ADMIN_CHAT_ID = "6294900652"
bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)

def get_current_user(request: Request, db: Session):
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    return db.query(User).filter(User.id == user_id).first()

# ၁။ Database Tables တည်ဆောက်ခြင်း
try:
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"Error creating tables: {e}")

app = FastAPI()

app.add_middleware(SessionMiddleware, secret_key="JBE_MLBB_SECRET_2026")

# ၂။ Static files နဲ့ Upload directory setup
app.mount("/static", StaticFiles(directory="static"), name="static")
UPLOAD_DIR = "static/uploads"
if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)

templates = Jinja2Templates(directory="templates")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Admin Account Auto-create
@app.on_event("startup")
def create_admin():
    db = SessionLocal()
    try:
        admin_exists = db.query(User).filter(User.email == "admin@jbe.com").first()
        if not admin_exists:
            admin = User(
                fullname="System Admin", 
                email="admin@jbe.com", 
                password="adminpassword123", 
                role="admin",
                provider="local"
            )
            db.add(admin)
            db.commit()
            # db.commit() ရဲ့ အောက်မှာ ထည့်ရန်
            bot.edit_message_caption(
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                caption=call.message.caption + "\n\n✅ **Approved By Admin**",
                reply_markup=None # ခလုတ်တွေကို ဖျောက်လိုက်တာ
            )
    finally:
        db.close()

# --- Home Page ---
@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: Session = Depends(get_db)):
    db_packages = db.query(Package).all()
    user_id = request.session.get("user_id")
    user = None
    if user_id:
        user = db.query(User).filter(User.id == user_id).first()
        
    return templates.TemplateResponse(
        request=request, 
        name="index.html", 
        context={"packages": db_packages, "user": user}
    )
from datetime import datetime, timedelta

# User အတွက် Notification List ပေးမည့် API
@app.get("/api/notifications")
async def get_notifications(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    if not user_id:
        return []

    # ရက်ကျော်နေတဲ့ Notification ဟောင်းတွေကို ဖျက်ထုတ်ခြင်း (Optional)
    time_threshold = datetime.utcnow() - timedelta(days=7)
    db.query(Notification).filter(Notification.created_at < time_threshold).delete()
    db.commit()

    notifications = (
        db.query(Notification)
        .filter(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc())
        .all()
    )

    # JSON-safe output (avoid raw SQLAlchemy models / datetime serialization issues)
    return [
        {
            "id": n.id,
            "user_id": n.user_id,
            "message": n.message,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in notifications
    ]

# --- [အသစ်ပြင်ဆင်ထားသော] MLBB ID Verification API ---
@app.get("/api/mlbb-verify")
async def verify_mlbb_user(game_id: str = Query(...), server_id: str = Query(...)):
    # Testing အတွက် Sample Data သီးသန့်ပြန်ပေးမယ်
    if game_id and server_id:
        return {"success": True, "name": "Erick"} 
    return {"success": False, "msg": "ID/Server ထည့်သွင်းရန် လိုအပ်ပါသည်။"}

# --- Purchase Route ---
@app.get("/buy/{pkg_id}")
async def buy_package(
    pkg_id: int, 
    request: Request, 
    game_id: str = Query(None), 
    server_id: str = Query(None), 
    db: Session = Depends(get_db)
):
    if not request.session.get("user_id"):
        return RedirectResponse(url="/login", status_code=303)
    
    pkg = db.query(Package).filter(Package.id == pkg_id).first()
    
    # ဒီနေရာမှာ ID, Server, Package တို့ကို သုံးပြီး Order table ထဲ သိမ်းတဲ့ logic ထည့်နိုင်ပါတယ်
    return {
        "status": "success", 
        "pkg_amount": pkg.amount,
        "game_id": game_id,
        "server_id": server_id,
        "message": "Order လက်ခံရရှိပါပြီ။ Payment အပိုင်း ဆက်သွားပါမည်။"
    }

# --- Authentication Routes ---

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")

@app.post("/auth/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == username, User.password == password).first()
    
    if not user:
        request.session["flash_msg"] = {"type": "error", "text": "အီးမေးလ် သို့မဟုတ် စကားဝှက် မှားယွင်းနေပါသည်။"}
        return RedirectResponse(url="/login", status_code=303)
    
    request.session["user_id"] = user.id
    request.session["user_role"] = user.role
    
    if user.role == "admin":
        return RedirectResponse(url="/admin/dashboard", status_code=303)
    return RedirectResponse(url="/", status_code=303)

@app.get("/register")
async def register_page(request: Request):
    return templates.TemplateResponse(request=request, name="register.html")

@app.post("/auth/register")
async def handle_register(request: Request, fullname: str = Form(...), email: str = Form(...), password: str = Form(...), db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.email == email).first()
    if existing_user:
        return {"status": "error", "error": "ဒီ Email က ရှိပြီးသား ဖြစ်နေပါတယ်ဗျ။"}
    
    new_user = User(fullname=fullname, email=email, password=password, role="user", provider="local")
    db.add(new_user)
    db.commit()
    return {"status": "success"}

# --- Admin Dashboard ---
@app.get("/admin/dashboard")
async def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    if request.session.get("user_role") != "admin":
        return RedirectResponse(url="/login", status_code=303)

    users = db.query(User).all()
    packages = db.query(Package).all()
    
    return templates.TemplateResponse(
        request=request,
        name="admin_dashboard.html",
        context={
            "user_count": len(users),
            "package_count": len(packages),
            "users": users,
            "packages": packages
        }
    )

# --- Package Management ---

@app.post("/admin/package/create")
async def create_package(request: Request, amount: str = Form(...), price: str = Form(...), image: UploadFile = File(...), db: Session = Depends(get_db)):
    # ... (သင့် code အဟောင်းအတိုင်း) ...
    file_path = os.path.join(UPLOAD_DIR, image.filename)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(image.file, buffer)
    
    new_pkg = Package(amount=amount, price=price, image_url=f"/static/uploads/{image.filename}")
    db.add(new_pkg)
    db.commit()
    
    request.session["flash_msg"] = {"category": "success", "message": "Package အသစ်ကို အောင်မြင်စွာ ဖန်တီးပြီးပါပြီ။"}
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.post("/admin/package/update/{pkg_id}")
async def update_package(
    pkg_id: int, 
    amount: str = Form(...), 
    price: str = Form(...), 
    image: UploadFile = File(None), 
    db: Session = Depends(get_db)
):
    pkg = db.query(Package).filter(Package.id == pkg_id).first()
    if pkg:
        pkg.amount = amount
        pkg.price = price
        if image and image.filename:
            file_path = os.path.join(UPLOAD_DIR, image.filename)
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(image.file, buffer)
            pkg.image_url = f"/static/uploads/{image.filename}"
        db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.post("/admin/package/delete/{pkg_id}")
async def delete_package(pkg_id: int, db: Session = Depends(get_db)):
    pkg = db.query(Package).filter(Package.id == pkg_id).first()
    if pkg:
        db.delete(pkg)
        db.commit()
    return RedirectResponse(url="/admin/dashboard", status_code=303)

@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=302)

# --- Order Confirmation & Balance Logic (Updated) ---
# --- Order Confirmation & Balance Logic (Updated) ---
@app.post("/api/confirm-order")
async def confirm_order(
    order_data: OrderRequest, 
    request: Request, 
    db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")
    if not user_id:
        return {"success": False, "message": "Login သက်တမ်းကုန်ဆုံးသွားပါပြီ။"}

    user = db.query(User).filter(User.id == user_id).first()
    # Frontend က package_id လို့ ပို့တာမို့ order_data.package_id နဲ့ ယူပါ
    pkg = db.query(Package).filter(Package.id == order_data.package_id).first()
    
    if not user or not pkg:
        return {"success": False, "message": "အချက်အလက် မှားယွင်းနေပါသည်။"}

    try:
        # ၁။ Package Price ကို Clean လုပ်ခြင်း (ကော်မာ သို့မဟုတ် MMK စာသားများ ဖယ်ထုတ်ရန်)
        # pkg.price က "5,000 MMK" ဖြစ်နေရင်တောင် "5000" ပဲ ကျန်အောင်လုပ်ပေးပါတယ်
        raw_price = str(pkg.price).replace(',', '') 
        package_price = int(re.sub(r'[^0-9]', '', raw_price))
        
        # ၂။ User Balance ကို Float/Int သေချာပြောင်းခြင်း
        current_balance = int(float(user.balance)) 
        
    except (ValueError, TypeError) as e:
        return {"success": False, "message": f"Data Format Error: ဈေးနှုန်းတွက်ချက်၍မရပါ။"}

    # ၃။ Balance စစ်ဆေးခြင်း Logic
    if current_balance >= package_price:
        # Balance နှုတ်ခြင်း
        user.balance = current_balance - package_price
        
        # Notification မှတ်တမ်းသွင်းခြင်း
        order_msg = f"✅ Order Success: {pkg.amount} Diamonds (User ID: {order_data.game_id}) ဝယ်ယူမှု အောင်မြင်ပါသည်။"
        new_noti = Notification(user_id=user.id, message=order_msg)
        
        db.add(new_noti)
        db.commit() # Database မှာ အတည်ပြုသိမ်းဆည်းခြင်း
        db.refresh(user) # နောက်ဆုံး balance ကို ပြန်ယူခြင်း
        
        return {
            "success": True, 
            "message": "Order တင်ခြင်း အောင်မြင်ပါသည်။",
            "new_balance": user.balance
        }
    else:
        # ငွေမလုံလောက်ပါက အသေးစိတ်ပြရန်
        return {
            "success": False, 
            "message": f"လက်ကျန်ငွေ မလုံလောက်ပါ။ လိုအပ်ငွေ: {package_price} MMK၊ လက်ရှိလက်ကျန်: {current_balance} MMK"
        }
     
# Admin က User Balance ကို Update လုပ်ရန်
@app.post("/admin/user/update_balance/{user_id}")
async def update_user_balance(request: Request, user_id: int, balance: int = Form(...), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    
    if user:
        user.balance = balance
        db.commit()
        # Session ထဲမှာ message သိမ်းမယ်
        request.session["flash_msg"] = {"category": "success", "message": "User Balance ကို Update လုပ်ပြီးပါပြီ။"}
    
    return RedirectResponse(url="/admin/dashboard?users", status_code=303)

# /approve_user_id_amount command (ဥပမာ - /approve_1_5000)
# /approve_ID_Amount command အတွက်
@bot.message_handler(func=lambda message: message.text.startswith('/approve_'))
def command_approve(message):
    if str(message.chat.id) != ADMIN_CHAT_ID:
        return

    try:
        # /approve_1_5000 ကို ခွဲထုတ်ခြင်း
        parts = message.text.split('_')
        if len(parts) < 3:
            bot.reply_to(message, "❌ Format မှားနေပါတယ်။ ဥပမာ - /approve_1_5000")
            return

        user_id = int(parts[1])
        amount = int(parts[2])

        db = SessionLocal()
        user = db.query(User).filter(User.id == user_id).first()

        if user:
            user.balance += amount
            msg = f"✅ သင်၏ {amount} MMK ငွေသွင်းမှု အောင်မြင်ပါသည်။ (လက်ရှိလက်ကျန်: {user.balance} MMK)"
            new_noti = Notification(user_id=user.id, message=msg)
            db.add(new_noti)
            db.commit()
            bot.reply_to(message, f"✅ User {user.fullname} (ID: {user_id}) အတွက် {amount} MMK ကို Approve လုပ်ပြီးပါပြီ။")
        else:
            bot.reply_to(message, "❌ User ကို ရှာမတွေ့ပါ။")
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {str(e)}")
    finally:
        db.close()

# /reject_ID command အတွက်
@bot.message_handler(func=lambda message: message.text.startswith('/reject_'))
def command_reject(message):
    if str(message.chat.id) != ADMIN_CHAT_ID:
        return

    try:
        parts = message.text.split('_')
        if len(parts) < 2:
            bot.reply_to(message, "❌ Format မှားနေပါတယ်။ ဥပမာ - /reject_1")
            return

        user_id = int(parts[1])

        db = SessionLocal()
        user = db.query(User).filter(User.id == user_id).first()

        if user:
            msg = "❌ သင်၏ ငွေသွင်းမှု တောင်းဆိုချက်ကို Admin မှ ငြင်းပယ်လိုက်ပါသည်။"
            new_noti = Notification(user_id=user.id, message=msg)
            db.add(new_noti)
            db.commit()
            bot.reply_to(message, f"❌ User {user.fullname} (ID: {user_id}) ရဲ့ Request ကို Reject လုပ်ပြီးပါပြီ။")
        else:
            bot.reply_to(message, "❌ User ကို ရှာမတွေ့ပါ။")
    except Exception as e:
        bot.reply_to(message, f"❌ Error: {str(e)}")
    finally:
        db.close()

@app.post("/submit-form")
async def handle_form(request_data: dict):
    # ၁။ Telegram ပို့မည့် အလုပ်ကို background ပို့လိုက်သည် (await မလုပ်ပါ)
    asyncio.create_task(send_telegram_msg_background("New Order Received!"))
    
    # ၂။ User ကို Success Alert ချက်ချင်းပြရန် response ပြန်သည်
    return {"status": "success", "message": "Form တင်တာ အောင်မြင်ပါသည်။"}

# Telegram ကို စာပို့တဲ့ function
async def send_telegram_msg(message: str, photo_bytes=None, reply_markup=None):
    async with httpx.AsyncClient() as client:
        if photo_bytes:
            # ပုံပါရင် sendPhoto ကို သုံးမယ်
            files = {'photo': ('screenshot.jpg', photo_bytes, 'image/jpeg')}
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
            data = {
                "chat_id": ADMIN_CHAT_ID, 
                "caption": message, 
                "parse_mode": "Markdown", 
                "reply_markup": reply_markup
            }
            return await client.post(url, data=data, files=files)
        else:
            # ပုံမပါရင် sendMessage ကို သုံးမယ်
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
            data = {
                "chat_id": ADMIN_CHAT_ID, 
                "text": message, 
                "parse_mode": "Markdown", 
                "reply_markup": reply_markup
            }
            return await client.post(url, data=data)
        
# အပေါ်ဆုံးက import မှာ BackgroundTasks ပါရပါမယ်
from fastapi import BackgroundTasks

@app.post("/api/deposit")
async def handle_deposit(
    request: Request,
    background_tasks: BackgroundTasks,
    amount: int = Form(...),
    screenshot: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    photo_bytes = await screenshot.read()
    
    # ခလုတ် (Inline Keyboard) ကို ဖြုတ်လိုက်ပါပြီ
    # keyboard = { ... }  <-- ဒါကို ဖြုတ်လိုက်ပါ

    # Admin ဆီကို ပို့မယ့် စာသား (Reminder သက်သက်)
    caption = (f"🔔 *ငွေသွင်းတောင်းဆိုမှုအသစ် (Reminder)*\n\n"
               f"👤 အမည်: {user.fullname} (ID: {user.id})\n"
               f"👤 အမည်: {user.email} (ID: {user.id})\n"
               f"💰 ပမာဏ: {amount} MMK\n\n"
               f"ကျေးဇူးပြု၍ Admin Panel (Website) သို့သွားပြီး အတည်ပြုပေးပါ။")

    # background_tasks မှာ reply_markup နေရာမှာ None ထားခဲ့ပါ
    background_tasks.add_task(
        send_telegram_msg, 
        caption, 
        photo_bytes=photo_bytes, 
        reply_markup=None 
    )
    
    return {"status": "success", "message": "ငွေသွင်းမှုအတွက် Admin ဆီသို့ အကြောင်းကြားပြီးပါပြီ။ ခဏစောင့်ပေးပါ။"}


async def send_telegram_msg_background(message, photo_bytes=None):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/"
        async with httpx.AsyncClient(timeout=10.0) as client:
            if photo_bytes:
                files = {'photo': photo_bytes}
                data = {'chat_id': ADMIN_CHAT_ID, 'caption': message}
                await client.post(url + "sendPhoto", data=data, files=files)
            else:
                data = {'chat_id': ADMIN_CHAT_ID, 'text': message}
                await client.post(url + "sendMessage", data=data)
    except Exception as e:
        print(f"Telegram Error: {e}")
        
# --- Bot Runner ---
def run_bot():
    print("🤖 Telegram Bot is starting...")
    while True:
        try:
            bot.remove_webhook()
            bot.polling(none_stop=True, timeout=60)
        except Exception as e:
            print(f"❌ Bot Error: {e}")
            import time
            time.sleep(5)

if __name__ == "__main__":
    import uvicorn
    # Bot ကို Thread ထဲမှာ run မယ်
    bot_thread = threading.Thread(target=run_bot, daemon=True)
    bot_thread.start()
    
    # FastAPI ကို uvicorn နဲ့ run မယ်
    uvicorn.run(app, host="127.0.0.1", port=8000)
