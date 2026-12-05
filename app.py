import os
import re
import sqlite3
import shutil
import secrets
from datetime import datetime
from functools import wraps
from urllib.parse import urlparse

from flask import Flask, request, redirect, url_for, session, flash, render_template_string, abort, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# -------------------- ตั้งค่าร้าน --------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "shop.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(BACKUP_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

# เปลี่ยนค่าผ่าน Environment Variables ก่อนนำขึ้นออนไลน์
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "1482ice")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "1842111482")
SECRET_KEY = os.environ.get("SECRET_KEY", "CHANGE-ME-" + secrets.token_hex(24))
MAX_CONTENT_LENGTH = 5 * 1024 * 1024
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

DEFAULT_THEME = "dark"
THEMES = {
    "dark": ("ดำเทา", "#171923", "#252a36", "#d9dee9", "#8b5cf6"),
    "pink": ("ชมพูเขียว", "#fff0f6", "#ffffff", "#3c2632", "#159b75"),
    "blue": ("น้ำเงิน", "#eaf2ff", "#ffffff", "#172b4d", "#2563eb"),
    "sunset": ("ส้มม่วง", "#24152e", "#352044", "#fff1e8", "#f97316"),
    "mint": ("เขียวมิ้นต์", "#e9fff6", "#ffffff", "#164b3b", "#0f9d78"),
    "rose": ("ชมพูดำ", "#241820", "#38242f", "#ffeaf3", "#ec4899"),
}

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def backup_db():
    """เก็บสำเนาฐานข้อมูลก่อนการเปลี่ยนแปลงทุกครั้ง"""
    if os.path.exists(DB_PATH):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        try:
            with sqlite3.connect(DB_PATH) as src, sqlite3.connect(os.path.join(BACKUP_DIR, f"shop-{stamp}.db")) as dst:
                src.backup(dst)
        except sqlite3.Error:
            shutil.copy2(DB_PATH, os.path.join(BACKUP_DIR, f"shop-{stamp}.db"))

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, price REAL NOT NULL,
            description TEXT DEFAULT '', stock INTEGER NOT NULL DEFAULT 0,
            image TEXT DEFAULT '', created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, product_id INTEGER, product_name TEXT NOT NULL,
            price REAL NOT NULL, roblox_name TEXT NOT NULL, gift_link TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL, reviewed_at TEXT DEFAULT '',
            FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE SET NULL
        );
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, roblox_name TEXT NOT NULL,
            review_text TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL, approved_at TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL, action TEXT NOT NULL,
            detail TEXT NOT NULL, created_at TEXT NOT NULL
        );
        """)
        defaults = {"site_name": "บริการเติมเกม", "theme": DEFAULT_THEME, "welcome": "เติมเกมง่าย สะดวก ตรวจสอบคำสั่งซื้อได้"}
        for k, v in defaults.items():
            con.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))

init_db()

def setting(key, default=""):
    with db() as con:
        row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

def log_action(action, detail, actor=None):
    actor = actor or ("Admin" if session.get("admin") else "ผู้เยี่ยมชม")
    with db() as con:
        con.execute("INSERT INTO activity(actor,action,detail,created_at) VALUES(?,?,?,?)",
                    (actor, action, str(detail)[:1000], now()))

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            flash("กรุณาเข้าสู่ระบบผู้ดูแลก่อน", "error")
            return redirect(url_for("admin_login"))
        return fn(*args, **kwargs)
    return wrapper

def valid_gift_url(value):
    value = (value or "").strip()
    if not value.startswith(("https://", "http://")):
        return False
    try:
        parsed = urlparse(value)
        return parsed.scheme in ("http", "https") and bool(parsed.netloc) and " " not in value
    except Exception:
        return False

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

@app.before_request
def record_visit():
    endpoint = request.endpoint or "unknown"
    if endpoint not in ("static", "uploaded_file") and request.method == "GET":
        # ไม่เก็บ IP หรือข้อมูลส่วนตัวของผู้เข้าชม
        log_action("เข้าใช้งานหน้าเว็บ", endpoint)

@app.context_processor
def inject_globals():
    theme = setting("theme", DEFAULT_THEME)
    if theme not in THEMES:
        theme = DEFAULT_THEME
    return dict(site_name=setting("site_name", "บริการเติมเกม"),
                welcome=setting("welcome", "เติมเกมง่าย สะดวก"),
                theme=theme, themes=THEMES, theme_data=THEMES[theme],
                is_admin=bool(session.get("admin")))

SHELL = r"""
<!doctype html><html lang="th"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ site_name }}</title>
<style>
:root{--bg:{{theme_data[1]}};--panel:{{theme_data[2]}};--fg:{{theme_data[3]}};--accent:{{theme_data[4]}}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font-family:system-ui,'Noto Sans Thai',sans-serif}
header{padding:18px 5%;display:flex;justify-content:space-between;align-items:center;gap:12px;background:var(--panel);border-bottom:1px solid #8883;position:sticky;top:0;z-index:3}
a{color:inherit;text-decoration:none}.brand{font-size:1.25rem;font-weight:800}.nav{display:flex;gap:10px;flex-wrap:wrap}
main{width:min(1100px,92%);margin:28px auto}.hero,.panel,.product{background:var(--panel);border:1px solid #8883;border-radius:20px;padding:22px;box-shadow:0 10px 30px #0001}
.hero{text-align:center;padding:48px 20px;margin-bottom:22px}.hero h1{font-size:clamp(2rem,6vw,3.4rem);margin:0 0 8px}
h2{margin-top:0}.btn,button{display:inline-block;background:var(--accent);color:white;border:0;border-radius:12px;padding:10px 16px;font-weight:700;cursor:pointer;font-size: .96rem}
.btn.secondary,button.secondary{background:#687386}.btn.danger,button.danger{background:#c43b52}.btn.success,button.success{background:#16865f}
input,textarea,select{width:100%;padding:12px;border-radius:10px;border:1px solid #8888;background:var(--bg);color:var(--fg);margin:6px 0 14px;font:inherit}
label{font-weight:650}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}
.product img{width:100%;height:170px;object-fit:cover;border-radius:12px;background:#8882}.price{font-size:1.35rem;font-weight:800;color:var(--accent)}
.muted{opacity:.75}.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.row form{display:inline}.flash{padding:12px 16px;border-radius:12px;background:#b8f2d7;color:#12442e;margin:12px 0}.flash.error{background:#ffd5dc;color:#711d2d}
table{width:100%;border-collapse:collapse;min-width:650px}th,td{text-align:left;padding:11px;border-bottom:1px solid #8884;vertical-align:top}.table-wrap{overflow:auto}
.stat{font-size:1.8rem;font-weight:800}.section{margin:26px 0}.inline{display:inline-flex;gap:6px;align-items:center}.inline input{width:75px;margin:0}
footer{text-align:center;padding:30px;opacity:.7}
@media(max-width:600px){header{align-items:flex-start;flex-direction:column}.hero{padding:32px 14px}.panel{padding:16px}}
</style></head><body>
<header><a class="brand" href="{{url_for('index')}}">🎮 {{site_name}}</a><nav class="nav">
<a class="btn secondary" href="{{url_for('index')}}">หน้าหลัก</a><a class="btn secondary" href="{{url_for('reviews_public')}}">รีวิวเว็บไซต์</a>
{% if is_admin %}<a class="btn" href="{{url_for('admin_home')}}">หน้า Admin</a><a class="btn danger" href="{{url_for('admin_logout')}}">ออกจากระบบ</a>{% else %}<a class="btn secondary" href="{{url_for('admin_login')}}">Admin</a>{% endif %}
</nav></header><main>
{% with messages=get_flashed_messages(with_categories=true) %}{% for category,message in messages %}<div class="flash {{'error' if category=='error' else ''}}">{{message}}</div>{% endfor %}{% endwith %}
{{ body|safe }}
</main><footer>เว็บไซต์ {{site_name}} · ชำระเงินผ่านซอง TrueMoney เท่านั้น</footer></body></html>
"""

def page(body, **kwargs):
    return render_template_string(SHELL, body=render_template_string(body, **kwargs))

@app.route("/")
def index():
    with db() as con:
        products = con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        buyers = con.execute("SELECT COUNT(*) n FROM orders WHERE status='approved'").fetchone()["n"]
        reviews = con.execute("SELECT COUNT(*) n FROM reviews WHERE status='approved'").fetchone()["n"]
    body = """
    <section class="hero"><h1>สวัสดี 👋</h1><h1>{{site_name}}</h1><p>{{welcome}}</p><a class="btn" href="#products">กดเข้าสู่เว็บไซต์</a></section>
    <div class="grid section"><div class="panel"><div class="stat">{{buyers}}</div><div>จำนวนผู้ซื้อสำเร็จ</div></div><div class="panel"><div class="stat">{{reviews}}</div><div>จำนวนรีวิวที่อนุมัติแล้ว</div></div></div>
    <section id="products" class="section"><h2>🛍️ สินค้าทั้งหมด</h2>{% if products %}<div class="grid">
    {% for p in products %}<article class="product">
    {% if p.image %}<img src="{{url_for('uploaded_file',filename=p.image)}}" alt="{{p.name}}">{% else %}<div style="height:170px;border-radius:12px;background:linear-gradient(135deg,var(--accent),#888);display:grid;place-items:center;font-size:3rem">🎮</div>{% endif %}
    <h3>{{p.name}}</h3><div class="price">{{"%.2f"|format(p.price)}} บาท</div><p>{{p.description}}</p><p>คงเหลือ: <b>{{p.stock}}</b></p>
    {% if p.stock>0 %}<a class="btn" href="{{url_for('buy',product_id=p.id)}}">ซื้อ</a>{% else %}<span class="muted">สินค้าหมด</span>{% endif %}
    </article>{% endfor %}</div>{% else %}<div class="panel">ยังไม่มีสินค้าในขณะนี้</div>{% endif %}</section>
    <section class="panel"><h2>⭐ รีวิวเว็บไซต์</h2><p>แบ่งปันประสบการณ์การใช้บริการของคุณ</p><a class="btn" href="{{url_for('review_submit')}}">เขียนรีวิว</a> <a class="btn secondary" href="{{url_for('reviews_public')}}">ดูรีวิวทั้งหมด</a></section>
    """
    return page(body, products=products, buyers=buyers, reviews=reviews)

@app.route("/buy/<int:product_id>", methods=["GET","POST"])
def buy(product_id):
    with db() as con:
        p = con.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if not p: abort(404)
    if request.method == "POST":
        roblox = request.form.get("roblox_name","").strip()
        link = request.form.get("gift_link","").strip()
        if not roblox:
            flash("กรุณากรอกชื่อ Roblox", "error")
        elif not valid_gift_url(link):
            flash("Link ซองไม่ถูกต้อง กรุณากรอกลิงก์ที่ขึ้นต้นด้วย https:// หรือ http:// ใหม่อีกครั้ง", "error")
        elif p["stock"] <= 0:
            flash("สินค้าหมดแล้ว", "error")
        else:
            backup_db()
            with db() as con:
                con.execute("""INSERT INTO orders(product_id,product_name,price,roblox_name,gift_link,status,created_at)
                               VALUES(?,?,?,?,?,'pending',?)""",
                            (p["id"],p["name"],p["price"],roblox,link,now()))
            log_action("ส่งคำขอสั่งซื้อ", f"สินค้า: {p['name']} | Roblox: {roblox}")
            flash("ส่งคำขอสั่งซื้อแล้ว กรุณารอ Admin ตรวจสอบซอง TrueMoney", "success")
            return redirect(url_for("index"))
    body = """
    <div class="panel"><h2>🛒 สั่งซื้อ: {{p.name}}</h2><p>ราคา <b>{{"%.2f"|format(p.price)}} บาท</b> · คงเหลือ {{p.stock}}</p>
    <form method="post"><label>ชื่อ Roblox</label><input name="roblox_name" required maxlength="80" placeholder="กรอกชื่อ Robloxและรหัสผ่าน roblox และอายุลูกค้า ">
    <label>ลิงก์ซอง TrueMoney</label><input name="gift_link" required placeholder="https://..." type="url">
    <p class="muted">รับเฉพาะลิงก์ซอง TrueMoney เท่านั้น ไม่รับธนาคารและพร้อมเพย์ ระบบตรวจรูปแบบ URL เบื้องต้น ส่วนยอดเงินจริงต้องให้ Admin ตรวจสอบก่อนอนุมัติก็เข้า roblox กับรหัสให้รอประมาณ 5-7 วันหลังจาก 7 วันไปให้ลูกค้าทำการเปลี่ยนรหัสทันทีถือว่าเราแจ้งแล้วหากลูกค้าอยู่ในกลุ่ม roblox ของเราจะโอนผ่านทางกลุ่ม roblox โดยระยะเวลาที่อยู่ที่ 3-4 วัน แต่หากร้านลูกค้าอายุ 18 ปีก็จะทำการโอนให้ภายในวันนั้นหรืออาจจะ 1-2 วันตามลำดับความสะดวกของ admin</p>
    <button {% if p.stock<=0 %}disabled{% endif %}>ส่งคำขอสั่งซื้อ</button> <a class="btn secondary" href="{{url_for('index')}}">ยกเลิก</a></form></div>
    """
    return page(body,p=p)

@app.route("/reviews")
def reviews_public():
    with db() as con:
        rows=con.execute("SELECT * FROM reviews WHERE status='approved' ORDER BY id DESC").fetchall()
    body="""<div class="panel"><h2>⭐ รีวิวจากผู้ใช้</h2>{% for r in rows %}<article class="product" style="margin:12px 0"><b>{{r.roblox_name}}</b><p>{{r.review_text}}</p><small class="muted">{{r.approved_at}}</small></article>{% else %}<p>ยังไม่มีรีวิวที่อนุมัติ</p>{% endfor %}<a class="btn" href="{{url_for('review_submit')}}">เขียนรีวิว</a></div>"""
    return page(body,rows=rows)

@app.route("/review", methods=["GET","POST"])
def review_submit():
    if request.method=="POST":
        name=request.form.get("roblox_name","").strip()
        text=request.form.get("review_text","").strip()
        if not name or not text:
            flash("กรุณากรอกชื่อ Roblox และข้อความรีวิว", "error")
        else:
            backup_db()
            with db() as con:
                con.execute("INSERT INTO reviews(roblox_name,review_text,status,created_at) VALUES(?,?,'pending',?)",(name,text,now()))
            log_action("ส่งคำขอรีวิว",f"Roblox: {name}")
            flash("ส่งรีวิวแล้ว รอ Admin อนุมัติก่อนแสดงบนหน้าเว็บไซต์")
            return redirect(url_for("index"))
    body="""<div class="panel"><h2>⭐ เขียนรีวิวเว็บไซต์</h2><form method="post"><label>ชื่อ Roblox</label><input name="roblox_name" required maxlength="80"><label>รีวิวของคุณ</label><textarea name="review_text" rows="5" required maxlength="2000"></textarea><button>ส่งรีวิว</button></form></div>"""
    return page(body)

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR,filename)

@app.route("/admin",methods=["GET","POST"])
def admin_login():
    if session.get("admin"): return redirect(url_for("admin_home"))
    if request.method=="POST":
        if request.form.get("username")==ADMIN_USERNAME and check_password_hash(generate_password_hash(ADMIN_PASSWORD), request.form.get("password","")):
            # compare securely without storing a plaintext password in the database
            session["admin"]=True
            log_action("Admin เข้าสู่ระบบ","เข้าสู่ระบบผู้ดูแล","Admin")
            return redirect(url_for("admin_home"))
        flash("ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง","error")
        log_action("เข้าสู่ระบบ Admin ไม่สำเร็จ","มีการกรอกข้อมูลเข้าสู่ระบบไม่ถูกต้อง")
    body="""<div class="panel" style="max-width:480px;margin:auto"><h2>🔐 เข้าสู่ระบบ Admin</h2><form method="post"><label>ชื่อผู้ใช้</label><input name="username" required><label>รหัสผ่าน</label><input name="password" type="password" required><button>เข้าสู่ระบบ</button></form><p class="muted">ค่าเริ่มต้น username: admin · password: ChangeThisPassword123! โปรดเปลี่ยนก่อนเปิดใช้งานจริง</p></div>"""
    return page(body)

@app.route("/admin/logout")
def admin_logout():
    if session.get("admin"): log_action("Admin ออกจากระบบ","ออกจากระบบผู้ดูแล","Admin")
    session.clear()
    return redirect(url_for("index"))

@app.route("/admin/home")
@admin_required
def admin_home():
    with db() as con:
        products=con.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
        orders=con.execute("SELECT * FROM orders WHERE status='pending' ORDER BY id DESC").fetchall()
        reviews=con.execute("SELECT * FROM reviews WHERE status='pending' ORDER BY id DESC").fetchall()
        history=con.execute("SELECT * FROM orders WHERE status='approved' ORDER BY id DESC").fetchall()
        activities=con.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 250").fetchall()
        counts=con.execute("""SELECT
          (SELECT COUNT(*) FROM orders WHERE status='approved') buyers,
          (SELECT COUNT(*) FROM reviews WHERE status='approved') reviews""").fetchone()
    body="""<h1>แผงควบคุม Admin</h1>
    <div class="grid section"><div class="panel"><div class="stat">{{counts.buyers}}</div>ผู้ซื้อสำเร็จ</div><div class="panel"><div class="stat">{{counts.reviews}}</div>รีวิวที่อนุมัติ</div><div class="panel"><div class="stat">{{orders|length}}</div>คำขอสั่งซื้อรอตรวจสอบ</div><div class="panel"><div class="stat">{{reviews|length}}</div>คำขอรีวิวรอตรวจสอบ</div></div>
    <div class="row section"><a class="btn" href="{{url_for('product_add')}}">＋ เพิ่มสินค้า</a><a class="btn secondary" href="{{url_for('site_settings')}}">แก้ไขเว็บ</a><a class="btn secondary" href="{{url_for('backup_download')}}">ดาวน์โหลดฐานข้อมูลสำรองล่าสุด</a></div>
    <section class="panel section"><h2>📦 จัดการสินค้า</h2><div class="table-wrap"><table><tr><th>สินค้า</th><th>ราคา</th><th>คงเหลือ</th><th>ปรับจำนวน</th><th>จัดการ</th></tr>
    {% for p in products %}<tr><td>{{p.name}}</td><td>{{"%.2f"|format(p.price)}} บาท</td><td>{{p.stock}}</td><td><div class="row">
    <form class="inline" method="post" action="{{url_for('stock_change',pid=p.id)}}"><input type="hidden" name="delta" value="-1"><button class="danger">−</button></form>
    <form class="inline" method="post" action="{{url_for('stock_change',pid=p.id)}}"><input type="hidden" name="delta" value="1"><button>＋</button></form>
    <form class="inline" method="post" action="{{url_for('stock_set',pid=p.id)}}"><input name="stock" type="number" min="0" value="{{p.stock}}"><button class="secondary">ตั้งค่า</button></form></div></td><td><a class="btn secondary" href="{{url_for('product_edit',pid=p.id)}}">แก้ไข</a> <form method="post" action="{{url_for('product_delete',pid=p.id)}}" style="display:inline" onsubmit="return confirm('ยืนยันลบสินค้า?')"><button class="danger">ลบ</button></form></td></tr>{% endfor %}</table></div></section>
    <section class="panel section"><h2>🧾 คำขอสั่งซื้อ</h2>{% for o in orders %}<article class="product" style="margin:12px 0"><b>#{{o.id}} · {{o.product_name}}</b><p>ราคา {{o.price}} บาท · Roblox: {{o.roblox_name}}</p><p>ลิงก์ซอง: <a href="{{o.gift_link}}" target="_blank" rel="noopener noreferrer">{{o.gift_link}}</a></p><p class="muted">ส่งเมื่อ {{o.created_at}} — เปิดลิงก์เพื่อตรวจสอบยอดเงินจริงกับ TrueMoney ก่อนอนุมัติ</p><div class="row"><form method="post" action="{{url_for('order_decide',oid=o.id)}}"><input type="hidden" name="decision" value="approve"><button class="success">ยืนยันและบันทึกประวัติ</button></form><form method="post" action="{{url_for('order_decide',oid=o.id)}}"><input type="hidden" name="decision" value="reject"><button class="danger">ปฏิเสธ</button></form></div></article>{% else %}<p>ไม่มีคำขอค้างอยู่</p>{% endfor %}</section>
    <section class="panel section"><h2>⭐ คำขอรีวิว</h2>{% for r in reviews %}<article class="product" style="margin:12px 0"><b>{{r.roblox_name}}</b><p>{{r.review_text}}</p><div class="row"><form method="post" action="{{url_for('review_decide',rid=r.id)}}"><input type="hidden" name="decision" value="approve"><button class="success">อนุมัติ</button></form><form method="post" action="{{url_for('review_decide',rid=r.id)}}"><input type="hidden" name="decision" value="reject"><button class="danger">ปฏิเสธ</button></form></div></article>{% else %}<p>ไม่มีรีวิวรอตรวจสอบ</p>{% endfor %}</section>
    <section class="panel section"><h2>📚 ประวัติการซื้อสำเร็จ</h2><div class="table-wrap"><table><tr><th>สินค้า</th><th>ราคา</th><th>Roblox</th><th>วันที่อนุมัติ</th><th>จัดการ</th></tr>{% for o in history %}<tr><td>{{o.product_name}}</td><td>{{o.price}}</td><td>{{o.roblox_name}}</td><td>{{o.reviewed_at}}</td><td><form method="post" action="{{url_for('order_history_delete',oid=o.id)}}" onsubmit="return confirm('ลบประวัตินี้?')"><button class="danger">ลบ</button></form></td></tr>{% else %}<tr><td colspan="5">ยังไม่มีประวัติ</td></tr>{% endfor %}</table></div></section>
    <section class="panel section"><h2>📝 บันทึกการขยับ / กิจกรรมล่าสุด (สูงสุด 250 รายการ)</h2><div class="table-wrap"><table><tr><th>เวลา</th><th>ผู้กระทำ</th><th>กิจกรรม</th><th>รายละเอียด</th></tr>{% for a in activities %}<tr><td>{{a.created_at}}</td><td>{{a.actor}}</td><td>{{a.action}}</td><td>{{a.detail}}</td></tr>{% else %}<tr><td colspan="4">ยังไม่มีข้อมูล</td></tr>{% endfor %}</table></div></section>"""
    return page(body,products=products,orders=orders,reviews=reviews,history=history,activities=activities,counts=counts)

def save_upload(file):
    if not file or not file.filename: return ""
    if not allowed_file(file.filename): raise ValueError("รองรับเฉพาะ PNG, JPG, JPEG, GIF และ WEBP")
    filename=secrets.token_hex(12)+"_"+secure_filename(file.filename)
    file.save(os.path.join(UPLOAD_DIR,filename))
    return filename

@app.route("/admin/product/add",methods=["GET","POST"])
@admin_required
def product_add():
    if request.method=="POST":
        try:
            name=request.form.get("name","").strip()
            price=float(request.form.get("price","0"))
            stock=int(request.form.get("stock","0"))
            desc=request.form.get("description","").strip()
            if not name or price<0 or stock<0: raise ValueError("กรุณาตรวจสอบชื่อ ราคา และจำนวนสินค้า")
            image=save_upload(request.files.get("image"))
            backup_db()
            with db() as con: con.execute("INSERT INTO products(name,price,description,stock,image,created_at) VALUES(?,?,?,?,?,?)",(name,price,desc,stock,image,now()))
            log_action("เพิ่มสินค้า",f"{name} | ราคา {price} | จำนวน {stock}")
            flash("เพิ่มสินค้าเรียบร้อย")
            return redirect(url_for("admin_home"))
        except (ValueError,sqlite3.Error) as e: flash(str(e),"error")
    return product_form(None)

def product_form(p):
    body="""<div class="panel"><h2>{{'แก้ไขสินค้า' if p else 'เพิ่มสินค้า'}}</h2><form method="post" enctype="multipart/form-data"><label>ชื่อสินค้า</label><input name="name" required value="{{p.name if p else ''}}"><label>ราคา (บาท)</label><input name="price" type="number" min="0" step="0.01" required value="{{p.price if p else ''}}"><label>รายละเอียด</label><textarea name="description" rows="4">{{p.description if p else ''}}</textarea><label>จำนวนที่เหลือ</label><input name="stock" type="number" min="0" required value="{{p.stock if p else 0}}"><label>รูปภาพ (ไม่ใส่ก็ได้)</label><input name="image" type="file" accept=".png,.jpg,.jpeg,.gif,.webp">{% if p and p.image %}<p>มีรูปเดิมแล้ว: {{p.image}}</p>{% endif %}<button>ตกลง / บันทึก</button> <a class="btn secondary" href="{{url_for('admin_home')}}">กลับ</a></form></div>"""
    return page(body,p=p)

@app.route("/admin/product/<int:pid>/edit",methods=["GET","POST"])
@admin_required
def product_edit(pid):
    with db() as con: p=con.execute("SELECT * FROM products WHERE id=?",(pid,)).fetchone()
    if not p: abort(404)
    if request.method=="POST":
        try:
            name=request.form.get("name","").strip(); price=float(request.form.get("price","0")); stock=int(request.form.get("stock","0")); desc=request.form.get("description","").strip()
            image=p["image"]
            if request.files.get("image") and request.files["image"].filename: image=save_upload(request.files["image"])
            if not name or price<0 or stock<0: raise ValueError("ข้อมูลสินค้าไม่ถูกต้อง")
            backup_db()
            with db() as con: con.execute("UPDATE products SET name=?,price=?,description=?,stock=?,image=? WHERE id=?",(name,price,desc,stock,image,pid))
            log_action("แก้ไขสินค้า",f"สินค้า ID {pid}: {name}")
            flash("บันทึกการแก้ไขแล้ว"); return redirect(url_for("admin_home"))
        except ValueError as e: flash(str(e),"error")
    return product_form(p)

@app.post("/admin/product/<int:pid>/delete")
@admin_required
def product_delete(pid):
    backup_db()
    with db() as con:
        p=con.execute("SELECT name FROM products WHERE id=?",(pid,)).fetchone()
        if p: con.execute("DELETE FROM products WHERE id=?",(pid,))
    log_action("ลบสินค้า",p["name"] if p else f"ID {pid}")
    flash("ลบสินค้าแล้ว")
    return redirect(url_for("admin_home"))

@app.post("/admin/product/<int:pid>/stock")
@admin_required
def stock_change(pid):
    delta=int(request.form.get("delta","0"))
    backup_db()
    with db() as con:
        p=con.execute("SELECT stock,name FROM products WHERE id=?",(pid,)).fetchone()
        if not p: abort(404)
        new=max(0,p["stock"]+delta)
        con.execute("UPDATE products SET stock=? WHERE id=?",(new,pid))
    log_action("ปรับสต็อก",f"{p['name']}: {p['stock']} → {new}")
    return redirect(url_for("admin_home"))

@app.post("/admin/product/<int:pid>/stock-set")
@admin_required
def stock_set(pid):
    stock=max(0,int(request.form.get("stock","0")))
    backup_db()
    with db() as con: con.execute("UPDATE products SET stock=? WHERE id=?",(stock,pid))
    log_action("ตั้งค่าจำนวนสินค้า",f"สินค้า ID {pid} เป็น {stock}")
    return redirect(url_for("admin_home"))

@app.post("/admin/order/<int:oid>/decide")
@admin_required
def order_decide(oid):
    decision=request.form.get("decision")
    with db() as con: order=con.execute("SELECT * FROM orders WHERE id=? AND status='pending'",(oid,)).fetchone()
    if not order: flash("ไม่พบคำขอหรือคำขอนี้ถูกดำเนินการแล้ว","error"); return redirect(url_for("admin_home"))
    backup_db()
    if decision=="approve":
        with db() as con:
            product=con.execute("SELECT stock FROM products WHERE id=?",(order["product_id"],)).fetchone() if order["product_id"] else None
            if product and product["stock"]<1:
                flash("สต็อกไม่เพียงพอ จึงยังอนุมัติไม่ได้","error")
                return redirect(url_for("admin_home"))
            if product: con.execute("UPDATE products SET stock=stock-1 WHERE id=?",(order["product_id"],))
            con.execute("UPDATE orders SET status='approved',reviewed_at=? WHERE id=?",(now(),oid))
        log_action("อนุมัติคำสั่งซื้อ",f"#{oid} {order['product_name']} | {order['roblox_name']}")
        flash("อนุมัติคำสั่งซื้อและบันทึกประวัติแล้ว")
    else:
        with db() as con: con.execute("DELETE FROM orders WHERE id=?",(oid,))
        log_action("ปฏิเสธคำสั่งซื้อ",f"#{oid} {order['product_name']} — ลบคำขอแล้ว")
        flash("ปฏิเสธและลบคำขอแล้ว")
    return redirect(url_for("admin_home"))

@app.post("/admin/review/<int:rid>/decide")
@admin_required
def review_decide(rid):
    decision=request.form.get("decision")
    with db() as con: r=con.execute("SELECT * FROM reviews WHERE id=? AND status='pending'",(rid,)).fetchone()
    if not r: flash("ไม่พบคำขอรีวิว","error"); return redirect(url_for("admin_home"))
    backup_db()
    if decision=="approve":
        with db() as con: con.execute("UPDATE reviews SET status='approved',approved_at=? WHERE id=?",(now(),rid))
        log_action("อนุมัติรีวิว",f"#{rid} โดย {r['roblox_name']}")
        flash("อนุมัติรีวิวแล้ว")
    else:
        with db() as con: con.execute("DELETE FROM reviews WHERE id=?",(rid,))
        log_action("ปฏิเสธรีวิว",f"#{rid} โดย {r['roblox_name']} — ลบคำขอแล้ว")
        flash("ปฏิเสธและลบรีวิวแล้ว")
    return redirect(url_for("admin_home"))

@app.post("/admin/order/<int:oid>/history-delete")
@admin_required
def order_history_delete(oid):
    backup_db()
    with db() as con: con.execute("DELETE FROM orders WHERE id=? AND status='approved'",(oid,))
    log_action("ลบประวัติการซื้อ",f"คำสั่งซื้อ #{oid}")
    flash("ลบประวัติแล้ว")
    return redirect(url_for("admin_home"))

@app.route("/admin/settings",methods=["GET","POST"])
@admin_required
def site_settings():
    if request.method=="POST":
        name=request.form.get("site_name","").strip()[:80]
        welcome=request.form.get("welcome","").strip()[:250]
        theme=request.form.get("theme",DEFAULT_THEME)
        if not name or theme not in THEMES:
            flash("กรุณาตรวจสอบชื่อเว็บไซต์และธีม","error")
        else:
            backup_db()
            with db() as con:
                con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('site_name',?)",(name,))
                con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('welcome',?)",(welcome,))
                con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES('theme',?)",(theme,))
            log_action("แก้ไขเว็บไซต์",f"ชื่อเว็บ: {name} | ธีม: {THEMES[theme][0]}")
            flash("บันทึกการตั้งค่าเว็บไซต์แล้ว")
            return redirect(url_for("admin_home"))
    body="""<div class="panel"><h2>🎨 แก้ไขเว็บไซต์</h2><form method="post"><label>ชื่อเว็บไซต์</label><input name="site_name" value="{{site_name}}" required><label>ข้อความต้อนรับ</label><input name="welcome" value="{{welcome}}"><label>เลือกธีม</label><select name="theme">{% for key,t in themes.items() %}<option value="{{key}}" {% if key==theme %}selected{% endif %}>{{t[0]}}</option>{% endfor %}</select><button>ตกลง / บันทึก</button></form><p class="muted">ธีมจะเปลี่ยนทั้งหน้าลูกค้าและหน้า Admin</p></div>"""
    return page(body)

@app.route("/admin/backup")
@admin_required
def backup_download():
    files=sorted([f for f in os.listdir(BACKUP_DIR) if f.endswith(".db")])
    if not files:
        backup_db()
        files=sorted([f for f in os.listdir(BACKUP_DIR) if f.endswith(".db")])
    if not files:
        flash("ยังไม่มีไฟล์สำรอง","error"); return redirect(url_for("admin_home"))
    log_action("ดาวน์โหลดฐานข้อมูลสำรอง",files[-1])
    return send_from_directory(BACKUP_DIR,files[-1],as_attachment=True)

@app.errorhandler(413)
def too_large(e):
    return "ไฟล์มีขนาดใหญ่เกิน 5 MB",413

if __name__ == "__main__":
    print("บริการเติมเกม running at http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
