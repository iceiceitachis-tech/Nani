ADMIN_USER = "ice1482et"
ADMIN_PASS = "1842111482"
PORT = 5000

import os, json, time, threading, random, string, shutil, re
from flask import Flask, request, jsonify, session, Response

app = Flask(__name__)
app.secret_key = "change-this-secret-key-2026"
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
L = threading.RLock()
F = "data.json"
BK = "backups"
CATS = {"robux": "ซื้อ Robux", "ff": "ซื้อเพชร Free Fire", "id": "ซื้อ ID เกม (รวม Roblox / Free Fire)"}


def fresh():
    return {
        "site": {"name": "บริการเติมเกม", "logo": "", "theme": "dark"},
        "pass": "", "products": [], "orders": [], "history": [], "revq": [], "reviews": [],
        "topups": [], "gachas": [], "logs": [], "chats": {}, "notifs": {}, "users": {},
        "coupon": {"code": "", "amt": 0}, "cats": {"robux": True, "ff": True, "id": True},
        "rates": {
            "10": [["Robux 20", 15], ["Robux 50", 8], ["Robux 100", 3], ["เพชร Free Fire 20", 15],
                   ["เพชร Free Fire 50", 8], ["เพชร Free Fire 100", 3], ["โบ๊เบ๊", 48]],
            "100": [["Robux 200", 15], ["Robux 400", 8], ["Robux 600", 3], ["โบ๊เบ๊", 74]],
        },
        "promo": "", "sold": 0, "revn": 0, "survey": {"on": False, "res": []},
    }


D = fresh()


def load():
    global D
    if os.path.exists(F):
        try:
            with open(F, encoding="utf-8") as f:
                x = json.load(f)
            D = fresh()
            D.update(x)
        except Exception:
            D = fresh()


load()


def save(bk=True):
    with open(F + ".tmp", "w", encoding="utf-8") as f:
        json.dump(D, f, ensure_ascii=False)
    os.replace(F + ".tmp", F)
    if bk:
        os.makedirs(BK, exist_ok=True)
        shutil.copy(F, os.path.join(BK, "backup_%s.json" % time.strftime("%Y%m%d_%H%M%S")))
        fs = sorted(os.listdir(BK))
        for x in fs[:-30]:
            try:
                os.remove(os.path.join(BK, x))
            except Exception:
                pass


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def uid():
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=9))


def log(who, text):
    if len(D["logs"]) >= 100:
        D["logs"] = []
    D["logs"].append({"t": now(), "w": who, "m": text})


def bad(m):
    return {"ok": 0, "msg": m}


def good(m=""):
    return {"ok": 1, "msg": m}


def uobj():
    return D["users"].get(session.get("u"))


def tmok(l):
    return bool(re.match(r"^https?://\S+$", l or "")) and "truemoney" in (l or "").lower()


def chat(k, f, t="", i=""):
    D["chats"].setdefault(k, []).append({"f": f, "t": t, "i": i, "ts": now()})


def notify(k, title, rc=None, text=""):
    D["notifs"].setdefault(k, []).append({"id": uid(), "ts": now(), "title": title, "rc": rc, "text": text})


def pick(ws):
    t = sum(float(w) for _, w in ws)
    if t <= 0:
        return ws[-1][0]
    r = random.uniform(0, t)
    c = 0
    for n, w in ws:
        c += float(w)
        if r <= c:
            return n
    return ws[-1][0]


def use_code(code, price):
    code = (code or "").strip().upper()
    if not code:
        return 0, None
    cp = D["coupon"]
    if cp["code"] and cp["code"] == code and cp["amt"] > 0:
        return min(cp["amt"], price), None
    return 0, "โค้ดส่วนลดไม่ถูกต้อง"


def pay(d, price, what):
    u = uobj()
    m = d.get("method")
    if m == "tm":
        if not tmok((d.get("link") or "").strip()):
            return "link ซองไม่ถูกต้อง กรุณากรอกใหม่ (ต้องขึ้นต้นด้วย https:// หรือ http://)"
    elif m == "wallet":
        if u["bal"] < price:
            return "ยอดเงินในเว็บไซต์ไม่พอ"
        u["bal"] -= price
    elif m == "bank":
        chat(session["u"], "u", "ขอชำระผ่านธนาคาร: " + what)
    else:
        return "กรุณาเลือกช่องทางชำระเงิน"
    return None


def refund(r):
    if r.get("method") == "wallet" and r["key"] in D["users"]:
        D["users"][r["key"]]["bal"] += r["price"]


ACT = {}


def act(n, admin=False, sv=1):
    def w(f):
        ACT[n] = (f, admin, sv)
        return f
    return w


@app.route("/api/<a>", methods=["POST"])
def api(a):
    d = request.get_json(silent=True) or {}
    if a not in ACT:
        return jsonify(bad("ไม่พบคำสั่ง"))
    f, ad, sv = ACT[a]
    if ad and not session.get("adm"):
        return jsonify(bad("ไม่มีสิทธิ์ใช้งาน"))
    try:
        with L:
            r = f(d)
            if sv and r.get("ok"):
                save(sv == 1)
            return jsonify(r)
    except Exception as e:
        return jsonify(bad("เกิดข้อผิดพลาด: " + str(e)))


@app.route("/backup")
def backup():
    if not session.get("adm"):
        return "forbidden", 403
    with L:
        data = json.dumps(D, ensure_ascii=False)
    return Response(data, mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=backup_%s.json" % time.strftime("%Y%m%d_%H%M%S")})


@act("state", sv=0)
def _state(d):
    ad = bool(session.get("adm"))
    prods = [p for p in D["products"] if ad or D["cats"].get(p["cat"], True)]
    cats = {k: v for k, v in D["cats"].items() if ad or v}
    u = uobj()
    return {"ok": 1, "site": D["site"], "cats": cats, "catnames": CATS, "products": prods, "sold": D["sold"],
            "revn": D["revn"], "reviews": D["reviews"], "promo": D["promo"], "survey": D["survey"]["on"],
            "user": u, "adm": ad, "notifs": D["notifs"].get(session.get("u"), []), "rates": D["rates"]}


@act("poll", sv=0)
def _poll(d):
    k = session.get("u")
    u = D["users"].get(k)
    r = {"ok": 1, "notifs": D["notifs"].get(k, []), "bal": u["bal"] if u else 0, "sold": D["sold"], "revn": D["revn"]}
    if session.get("adm"):
        r["cnt"] = [len(D["orders"]), len(D["topups"]), len(D["gachas"]), len(D["revq"]), len(D["chats"])]
    return r


@act("visit", sv=2)
def _visit(d):
    log("ผู้เข้าชม", "มีผู้เข้าใช้งานเว็บไซต์")
    return good()


@act("login")
def _login(d):
    name = (d.get("name") or "").strip()
    rid = (d.get("rid") or "").strip()
    if not name or not rid:
        return bad("กรุณากรอกชื่อและรหัส ID Roblox")
    k = name.lower() + "#" + rid
    if k not in D["users"]:
        D["users"][k] = {"key": k, "name": name, "id": rid, "bal": 0}
    session["u"] = k
    log(name, "เข้าสู่ระบบ")
    return good("เข้าสู่ระบบสำเร็จ")


@act("logout", sv=0)
def _logout(d):
    session.pop("u", None)
    return good()


@act("adm_login", sv=2)
def _adm_login(d):
    if (d.get("user") or "") == ADMIN_USER and (d.get("pw") or "") == (D["pass"] or ADMIN_PASS):
        session["adm"] = True
        log("แอดมิน", "เข้าสู่ระบบแอดมิน")
        return good("เข้าสู่ระบบแอดมินแล้ว")
    return bad("ชื่อหรือรหัสผ่านแอดมินไม่ถูกต้อง")


@act("adm_logout", sv=0)
def _adm_logout(d):
    session.pop("adm", None)
    return good()


@act("buy")
def _buy(d):
    u = uobj()
    if not u:
        return bad("กรุณาเข้าสู่ระบบก่อน")
    p = next((x for x in D["products"] if x["id"] == d.get("pid")), None)
    if not p or p["stock"] <= 0:
        return bad("สินค้าหมดหรือไม่พบสินค้า")
    contact = (d.get("contact") or "").strip()
    if len(contact) < 4:
        return bad("กรุณาระบุช่องทางติดต่อ")
    disc, e = use_code(d.get("code"), p["price"])
    if e:
        return bad(e)
    price = p["price"] - disc
    e = pay(d, price, p["name"])
    if e:
        return bad(e)
    p["stock"] -= 1
    D["orders"].append({"id": uid(), "key": session["u"], "rname": u["name"], "rid": u["id"], "pid": p["id"],
                        "item": p["name"], "price": price, "disc": disc, "method": d["method"],
                        "link": (d.get("link") or "").strip(), "contact": contact, "ts": now()})
    log(u["name"], "สั่งซื้อ " + p["name"])
    return good("ส่งคำขอสั่งซื้อแล้ว รอแอดมินอนุมัติ")


@act("review")
def _review(d):
    name = (d.get("name") or "").strip()
    text = (d.get("text") or "").strip()
    if not name or not text:
        return bad("กรุณากรอกข้อมูลให้ครบ")
    D["revq"].append({"id": uid(), "name": name, "text": text[:500], "ts": now()})
    log(name, "ส่งคำขอรีวิว")
    return good("ส่งรีวิวแล้ว รอแอดมินอนุมัติ")


@act("topup")
def _topup(d):
    u = uobj()
    if not u:
        return bad("กรุณาเข้าสู่ระบบก่อน")
    if d.get("method") not in ("tm", "bank"):
        return bad("เลือกช่องทางเติมเงิน")
    e = pay(d, 0, "เติมเงินเข้าเว็บไซต์")
    if e:
        return bad(e)
    D["topups"].append({"id": uid(), "key": session["u"], "rname": u["name"], "method": d["method"],
                        "link": (d.get("link") or "").strip(), "ts": now()})
    log(u["name"], "ส่งคำขอเติมเงิน")
    return good("ส่งคำขอเติมเงินแล้ว")


@act("gacha")
def _gacha(d):
    u = uobj()
    if not u:
        return bad("กรุณาเข้าสู่ระบบก่อน")
    pr = str(d.get("price"))
    if pr not in ("10", "100"):
        return bad("ราคาไม่ถูกต้อง")
    contact = (d.get("contact") or "").strip()
    if len(contact) < 4:
        return bad("กรุณาระบุช่องทางติดต่อ")
    price = float(pr)
    disc, e = use_code(d.get("code"), price)
    if e:
        return bad(e)
    price -= disc
    e = pay(d, price, "สุ่ม %s บาท" % pr)
    if e:
        return bad(e)
    D["gachas"].append({"id": uid(), "key": session["u"], "rname": u["name"], "price": price, "tier": pr,
                        "method": d["method"], "link": (d.get("link") or "").strip(), "contact": contact,
                        "res": pick(D["rates"][pr]), "ts": now()})
    log(u["name"], "สุ่มรางวัล %s บาท" % pr)
    return good("ส่งคำขอสุ่มแล้ว รอแอดมินอนุมัติเพื่อรับผล")


@act("survey_send")
def _survey_send(d):
    D["survey"]["res"].append(d.get("ans") or [])
    log("ผู้ใช้", "ทำแบบประเมินความพึงพอใจ")
    return good("ขอบคุณสำหรับการประเมิน")


@act("chat_send", sv=2)
def _chat_send(d):
    t = (d.get("t") or "").strip()[:2000]
    i = d.get("i") or ""
    if not t and not i:
        return bad("ข้อความว่าง")
    if session.get("adm"):
        k = d.get("to")
        if k not in D["chats"] and k not in D["users"]:
            return bad("ไม่พบแชท")
        chat(k, "a", t, i)
    else:
        if not uobj():
            return bad("กรุณาเข้าสู่ระบบก่อน")
        chat(session["u"], "u", t, i)
    return good()


@act("chat_get", sv=0)
def _chat_get(d):
    k = d.get("to") if session.get("adm") else session.get("u")
    ms = D["chats"].get(k, [])
    s = int(d.get("since") or 0)
    return {"ok": 1, "m": ms[s:], "n": len(ms)}


@act("chat_list", admin=True, sv=0)
def _chat_list(d):
    r = []
    for k, ms in D["chats"].items():
        if ms:
            r.append({"k": k, "name": D["users"].get(k, {}).get("name", k), "last": ms[-1]["t"] or "[รูปภาพ]", "ts": ms[-1]["ts"]})
    r.sort(key=lambda x: x["ts"], reverse=True)
    return {"ok": 1, "l": r}


@act("chat_del", admin=True)
def _chat_del(d):
    D["chats"].pop(d.get("k"), None)
    log("แอดมิน", "ลบแชท")
    return good("ลบแชทแล้ว")


@act("adm", admin=True, sv=0)
def _adm(d):
    return {"ok": 1, "orders": D["orders"], "topups": D["topups"], "gachas": D["gachas"], "revq": D["revq"],
            "history": D["history"][::-1], "logs": D["logs"][::-1], "coupon": D["coupon"],
            "svn": len(D["survey"]["res"]), "svres": D["survey"]["res"]}


@act("p_add", admin=True)
def _p_add(d):
    name = (d.get("name") or "").strip()
    if not name or d.get("cat") not in CATS:
        return bad("กรุณากรอกชื่อสินค้าและเลือกหมวดหมู่")
    try:
        price = float(d.get("price"))
        stock = int(d.get("stock"))
    except Exception:
        return bad("ราคาและจำนวนต้องเป็นตัวเลข")
    D["products"].append({"id": uid(), "name": name, "price": price, "desc": (d.get("desc") or "")[:500],
                          "stock": max(0, stock), "img": d.get("img") or "", "cat": d["cat"]})
    log("แอดมิน", "เพิ่มสินค้า " + name)
    return good("เพิ่มสินค้าแล้ว")


@act("p_del", admin=True)
def _p_del(d):
    D["products"] = [p for p in D["products"] if p["id"] != d.get("id")]
    log("แอดมิน", "ลบสินค้า")
    return good("ลบสินค้าแล้ว")


@act("p_stock", admin=True)
def _p_stock(d):
    p = next((x for x in D["products"] if x["id"] == d.get("id")), None)
    if not p:
        return bad("ไม่พบสินค้า")
    p["stock"] = max(0, p["stock"] + int(d.get("delta") or 0))
    log("แอดมิน", "ปรับจำนวน %s เป็น %s" % (p["name"], p["stock"]))
    return good()


@act("order_act", admin=True)
def _order_act(d):
    o = next((x for x in D["orders"] if x["id"] == d.get("id")), None)
    if not o:
        return bad("ไม่พบคำขอ")
    D["orders"].remove(o)
    if d.get("ok"):
        o["at"] = now()
        D["history"].append(o)
        D["sold"] += 1
        notify(o["key"], "ใบเสร็จการสั่งซื้อของคุณ",
               {"shop": D["site"]["name"], "name": o["rname"], "item": o["item"], "price": o["price"],
                "ts": o["ts"], "rts": now()})
        log("แอดมิน", "อนุมัติคำสั่งซื้อ " + o["item"])
    else:
        p = next((x for x in D["products"] if x["id"] == o["pid"]), None)
        if p:
            p["stock"] += 1
        refund(o)
        log("แอดมิน", "ปฏิเสธคำสั่งซื้อ " + o["item"])
    return good("ดำเนินการแล้ว")


@act("hist_del", admin=True)
def _hist_del(d):
    D["history"] = [h for h in D["history"] if h["id"] != d.get("id")]
    log("แอดมิน", "ลบประวัติการซื้อ")
    return good("ลบประวัติแล้ว")


@act("topup_act", admin=True)
def _topup_act(d):
    t = next((x for x in D["topups"] if x["id"] == d.get("id")), None)
    if not t:
        return bad("ไม่พบคำขอ")
    if d.get("ok"):
        try:
            amt = float(d.get("amt"))
        except Exception:
            return bad("กรุณาใส่จำนวนเงิน")
        if amt <= 0:
            return bad("จำนวนเงินต้องมากกว่า 0")
        if t["key"] in D["users"]:
            D["users"][t["key"]]["bal"] += amt
        notify(t["key"], "เติมเงินสำเร็จ", None, "เติมเงินเข้าเว็บไซต์ %s บาท" % amt)
        log("แอดมิน", "อนุมัติเติมเงิน %s บาท ให้ %s" % (amt, t["rname"]))
    else:
        log("แอดมิน", "ปฏิเสธเติมเงิน")
    D["topups"].remove(t)
    return good("ดำเนินการแล้ว")


@act("gacha_act", admin=True)
def _gacha_act(d):
    g = next((x for x in D["gachas"] if x["id"] == d.get("id")), None)
    if not g:
        return bad("ไม่พบคำขอ")
    D["gachas"].remove(g)
    if d.get("ok"):
        if g["res"].startswith("โบ๊เบ"):
            notify(g["key"], "ผลการสุ่ม", None, "เสียใจด้วย รอบนี้ได้ โบ๊เบ๊ ลองใหม่อีกครั้งนะ")
        else:
            notify(g["key"], "ใบเสร็จการสุ่มของคุณ",
                   {"shop": D["site"]["name"], "name": g["rname"], "item": "สุ่ม %s บาท ได้ %s" % (g["tier"], g["res"]),
                    "price": g["price"], "ts": g["ts"], "rts": now()})
        D["sold"] += 1
        log("แอดมิน", "อนุมัติการสุ่ม ผล " + g["res"])
    else:
        refund(g)
        log("แอดมิน", "ปฏิเสธการสุ่ม")
    return good("ดำเนินการแล้ว")


@act("rev_act", admin=True)
def _rev_act(d):
    r = next((x for x in D["revq"] if x["id"] == d.get("id")), None)
    if not r:
        return bad("ไม่พบคำขอ")
    D["revq"].remove(r)
    if d.get("ok"):
        D["reviews"].append(r)
        D["revn"] += 1
        log("แอดมิน", "อนุมัติรีวิวของ " + r["name"])
    else:
        log("แอดมิน", "ปฏิเสธรีวิว")
    return good("ดำเนินการแล้ว")


@act("cat_toggle", admin=True)
def _cat_toggle(d):
    k = d.get("k")
    if k in D["cats"]:
        D["cats"][k] = not D["cats"][k]
        log("แอดมิน", "%s หมวด %s" % ("เปิด" if D["cats"][k] else "ปิด", CATS[k]))
    return good()


@act("rates_set", admin=True)
def _rates_set(d):
    try:
        for t in ("10", "100"):
            for i, w in enumerate(d["rates"][t]):
                D["rates"][t][i][1] = max(0.0, float(w))
    except Exception:
        return bad("ข้อมูลอัตราไม่ถูกต้อง")
    log("แอดมิน", "ปรับอัตราการสุ่ม")
    return good("บันทึกอัตราแล้ว")


@act("coupon_new", admin=True)
def _coupon_new(d):
    D["coupon"] = {"code": "".join(random.choices(string.ascii_uppercase + string.digits, k=8)), "amt": 0}
    log("แอดมิน", "สร้างโค้ดส่วนลดใหม่")
    return good("สร้างโค้ดใหม่แล้ว โค้ดเก่าใช้ไม่ได้")


@act("coupon_set", admin=True)
def _coupon_set(d):
    try:
        a = float(d.get("amt"))
    except Exception:
        return bad("กรอกจำนวนเงินที่ลด")
    if not D["coupon"]["code"] or a <= 0:
        return bad("ต้องสร้างโค้ดก่อน และส่วนลดต้องมากกว่า 0")
    D["coupon"]["amt"] = a
    log("แอดมิน", "ตั้งส่วนลดโค้ด %s บาท" % a)
    return good("บันทึกส่วนลดแล้ว")


@act("survey_toggle", admin=True)
def _survey_toggle(d):
    D["survey"]["on"] = not D["survey"]["on"]
    if D["survey"]["on"]:
        D["survey"]["res"] = []
    log("แอดมิน", "เริ่มแบบประเมิน" if D["survey"]["on"] else "หยุดแบบประเมิน")
    return good()


@act("site_set", admin=True)
def _site_set(d):
    s = D["site"]
    if (d.get("name") or "").strip():
        s["name"] = d["name"].strip()[:60]
    if d.get("theme") in ("dark", "pg", "bp", "or", "mix"):
        s["theme"] = d["theme"]
    if d.get("logo") is not None:
        s["logo"] = d["logo"]
    if d.get("promo") is not None:
        D["promo"] = d["promo"]
    log("แอดมิน", "แก้ไขเว็บไซต์")
    return good("บันทึกแล้ว")


@act("pass_set", admin=True)
def _pass_set(d):
    if (d.get("old") or "") != (D["pass"] or ADMIN_PASS):
        return bad("รหัสเก่าไม่ถูกต้อง")
    if len(d.get("new") or "") < 4:
        return bad("รหัสใหม่ต้องมีอย่างน้อย 4 ตัวอักษร")
    D["pass"] = d["new"]
    log("แอดมิน", "เปลี่ยนรหัสผ่าน")
    return good("เปลี่ยนรหัสผ่านแล้ว")


@act("restore", admin=True)
def _restore(d):
    global D
    x = d.get("data")
    if not isinstance(x, dict) or "products" not in x or "site" not in x:
        return bad("ไฟล์สำรองไม่ถูกต้อง")
    n = fresh()
    n.update(x)
    D = n
    log("แอดมิน", "กู้คืนข้อมูลจากไฟล์สำรอง")
    return good("กู้คืนข้อมูลสำเร็จ")


@app.route("/")
def index():
    return Response(HTML, mimetype="text/html")


HTML = r"""<!DOCTYPE html>
<html lang="th"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>บริการเติมเกม</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;font-family:'Sarabun','Prompt',system-ui,sans-serif;color:#fff;min-height:100vh;padding-bottom:84px;
background:linear-gradient(135deg,var(--g1),var(--g2),var(--g1));background-size:300% 300%;animation:bg 14s ease infinite;overflow-x:hidden}
body[data-t=dark]{--a:#aab0bb;--g1:#08080b;--g2:#34363e}
body[data-t=pg]{--a:#ff5fa8;--g1:#3a0f2b;--g2:#0f5a3c}
body[data-t=bp]{--a:#7aa8ff;--g1:#141a4a;--g2:#5a2090}
body[data-t=or]{--a:#ffa24d;--g1:#3b0d0d;--g2:#6a3406}
body[data-t=mix]{--a:#4dffd0;--g1:#2a0f4a;--g2:#0f4a5a}
@keyframes bg{0%{background-position:0 50%}50%{background-position:100% 50%}100%{background-position:0 50%}}
@keyframes rise{from{transform:translateY(0) rotate(0);opacity:0}10%{opacity:.8}to{transform:translateY(-115vh) rotate(360deg);opacity:0}}
@keyframes pop{from{transform:scale(.9);opacity:0}to{transform:scale(1);opacity:1}}
@keyframes glow{0%,100%{box-shadow:0 0 12px var(--a)}50%{box-shadow:0 0 28px var(--a)}}
.fl{position:fixed;bottom:-40px;z-index:0;pointer-events:none;animation:rise linear forwards}
#app,.wl{position:relative;z-index:1}
.card{background:rgba(255,255,255,.09);backdrop-filter:blur(10px);border:1px solid rgba(255,255,255,.15);border-radius:18px;padding:14px;margin:10px 0;animation:pop .3s}
button{font:inherit;color:#fff;border:0;border-radius:12px;padding:10px 16px;cursor:pointer;background:linear-gradient(135deg,var(--a),rgba(255,255,255,.25));font-weight:700}
button:active{transform:scale(.96)}
.b2{background:rgba(255,255,255,.15);width:100%;margin-top:8px}
.bs{padding:6px 12px;font-size:14px}.red{background:#dc2626}.grn{background:#16a34a}
input,select,textarea{width:100%;font:inherit;padding:11px;margin:5px 0;border-radius:12px;border:1px solid rgba(255,255,255,.25);background:rgba(0,0,0,.35);color:#fff}
option{color:#000}
.wl{min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:20px}
.av{width:120px;height:120px;border-radius:50%;object-fit:cover;background:#22c55e;animation:glow 3s infinite;border:3px solid #fff}
.sm{width:38px;height:38px;border-radius:50%;object-fit:cover;background:#22c55e}
.top{display:flex;align-items:center;gap:8px;padding:10px 12px;position:sticky;top:0;z-index:5;background:rgba(0,0,0,.45);backdrop-filter:blur(10px)}
.top b{flex:1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
main{padding:6px 12px;max-width:760px;margin:auto}
nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:rgba(0,0,0,.65);backdrop-filter:blur(12px);z-index:6;padding-bottom:env(safe-area-inset-bottom)}
nav div{flex:1;text-align:center;padding:10px 2px;font-size:13px;cursor:pointer;position:relative}
nav div.on{color:var(--a);font-weight:700}nav span{font-size:20px;display:block}
.bd{position:absolute;top:4px;right:18%;background:#ef4444;border-radius:10px;font-size:11px;padding:0 6px}
.pi{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:12px;display:block;background:rgba(0,0,0,.3)}
.ph{display:flex;align-items:center;justify-content:center;font-size:44px}
.row{display:flex;gap:8px;align-items:center}.row>*{flex:1}
.pr{color:var(--a);font-weight:800;font-size:20px}
.ov{position:fixed;inset:0;background:rgba(0,0,0,.7);z-index:20;display:flex;align-items:center;justify-content:center;padding:14px}
.md{background:#15161c;border:1px solid var(--a);border-radius:20px;padding:16px;width:100%;max-width:460px;max-height:92vh;overflow:auto;animation:pop .25s}
.full{position:fixed;inset:0;background:#000;z-index:30;display:flex;align-items:center;justify-content:center}
.full img{max-width:100%;max-height:100%;object-fit:contain}
.x{position:absolute;top:14px;right:14px;width:44px;height:44px;border-radius:50%;font-size:22px;padding:0;background:rgba(255,255,255,.25)}
.cl{height:56vh;overflow:auto;display:flex;flex-direction:column;gap:6px;padding:6px}
.m{max-width:80%;padding:8px 12px;border-radius:16px;background:rgba(255,255,255,.14);align-self:flex-start;word-break:break-word}
.m.me{align-self:flex-end;background:linear-gradient(135deg,var(--a),rgba(255,255,255,.2))}
.m img{max-width:100%;border-radius:10px;display:block;margin-top:4px}.m small{display:block;opacity:.6;font-size:11px}
.ci{display:flex;gap:6px}.ci input{margin:0}
.toast{position:fixed;top:14px;left:50%;transform:translateX(-50%);background:#111;border:1px solid var(--a);padding:10px 18px;border-radius:14px;z-index:50;animation:pop .2s;max-width:90%}
.sw{position:relative;overflow:hidden;border-radius:14px;margin:6px 0}
.sw .it{position:relative;background:rgba(255,255,255,.12);padding:12px;transition:transform .2s;touch-action:pan-y;cursor:pointer}
.sw .dl{position:absolute;right:0;top:0;bottom:0;width:90px;background:#dc2626;border-radius:0}
.sw.o .it{transform:translateX(-90px)}
.rcv{width:100%;border-radius:12px;background:#fff}
.tag{display:inline-block;background:rgba(255,255,255,.18);border-radius:8px;padding:1px 8px;font-size:12px}
small.d{opacity:.7;display:block}
</style></head><body data-t="dark"><div id="root"></div>
<script>
const $=s=>document.querySelector(s);
const v=id=>{const e=document.getElementById(id);return e?e.value.trim():''};
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fm=n=>Number(n).toLocaleString('th-TH');
const TH={dark:['ดำเทา','🎮⭐💎🕹️'],pg:['ชมพูเขียว','🌸🍀💖🎮'],bp:['ม่วงฟ้า','💜💎🌌🎮'],or:['ส้มแดง','🔥🍊⭐🎮'],mix:['รวมสี','🌈💎🎮✨']};
const SQ=[['คุณพอใจกับความรวดเร็วในการเติมเกมของเรามากแค่ไหน?',['มากที่สุด','มาก','ปานกลาง','น้อย']],
['ราคา Robux และเพชร Free Fire เมื่อเทียบกับที่อื่น เป็นอย่างไร?',['ถูกกว่า','เท่ากัน','แพงกว่า']],
['การชำระเงินด้วย TrueMoney และเงินในเว็บไซต์สะดวกแค่ไหน?',['สะดวกมาก','สะดวก','พอใช้','ไม่สะดวก']],
['แอดมินตอบแชทและดูแลลูกค้าเป็นอย่างไร?',['ดีเยี่ยม','ดี','พอใช้','ควรปรับปรุง']],
['คุณจะแนะนำร้านเติมเกมนี้ให้เพื่อนหรือไม่?',['แนะนำแน่นอน','อาจจะแนะนำ','ไม่แนะนำ']]];
const CT=[['robux','🪙'],['ff','💎'],['id','🆔']];
let S=null,A=null,tab='home',entered=false,catOpen=null,chatTo=null,chatN=0,op={},pimg='',sig='';
async function api(a,d){try{const r=await fetch('/api/'+a,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d||{})});return await r.json()}catch(e){return{ok:0,msg:'เชื่อมต่อเซิร์ฟเวอร์ไม่ได้'}}}
function toast(m){if(!m)return;const t=document.createElement('div');t.className='toast';t.textContent=m;document.body.appendChild(t);setTimeout(()=>t.remove(),2600)}
async function call(a,d,after){const r=await api(a,d);toast(r.msg);if(r.ok){await load();if(after)after(r)}return r}
async function load(){S=await api('state');if(S.adm)A=await api('adm');render()}
function modal(h){closeM();const m=document.createElement('div');m.className='ov';m.id='ov';m.innerHTML='<div class="md">'+h+'<button class="b2" onclick="closeM()">ปิด</button></div>';document.body.appendChild(m)}
function closeM(){const m=$('#ov');if(m)m.remove()}
function pickImg(cb,max){const i=document.createElement('input');i.type='file';i.accept='image/*';i.onchange=()=>{const f=i.files[0];if(!f)return;const r=new FileReader();r.onload=()=>{const im=new Image();im.onload=()=>{const s=Math.min(1,(max||1280)/im.width);const c=document.createElement('canvas');c.width=Math.round(im.width*s);c.height=Math.round(im.height*s);c.getContext('2d').drawImage(im,0,0,c.width,c.height);cb(c.toDataURL('image/jpeg',.82))};im.src=r.result};r.readAsDataURL(f)};i.click()}
function av(c){return S.site.logo?'<img class="'+c+'" src="'+S.site.logo+'">':'<div class="'+c+'" style="background:#22c55e"></div>'}
function floaters(){setInterval(()=>{if(!S)return;const e=Array.from(TH[S.site.theme][1]);const s=document.createElement('span');s.className='fl';s.textContent=e[Math.floor(Math.random()*e.length)];s.style.left=Math.random()*100+'vw';s.style.fontSize=(18+Math.random()*26)+'px';s.style.animationDuration=(8+Math.random()*8)+'s';document.body.appendChild(s);setTimeout(()=>s.remove(),17000)},900)}
function render(){
document.body.dataset.t=S.site.theme;document.title=S.site.name;
if(!entered){$('#root').innerHTML='<div class="wl">'+av('av')+'<h2 style="margin:16px 0 0">สวัสดี</h2><h1 style="margin:4px 0 18px">'+esc(S.site.name)+'</h1><button onclick="enter()" style="font-size:18px;padding:14px 34px">กดเข้าสู่เว็บไซต์</button><p style="opacity:.6;margin-top:30px;cursor:pointer" onclick="admLogin()">ผู้ดูแลระบบ</p></div>';return}
const u=S.user;
let h='<div id="app"><div class="top">'+av('sm')+'<b>'+esc(S.site.name)+'</b>'+(u?'<span class="tag">💰 <span id="bal">'+fm(u.bal)+'</span></span><button class="bs" onclick="topupM()">เติมเงิน</button>':'')+'</div><main id="pg"></main>';
h+='<nav>'+[['home','🏠','หน้าแรก'],['gacha','🎁','สุ่ม'],['notif','🔔','แจ้งเตือน'],['chat','💬','แชท']].concat(S.adm?[['admin','⚙️','แอดมิน']]:[]).map(t=>'<div class="'+(tab==t[0]?'on':'')+'" onclick="go(\''+t[0]+'\')"><span>'+t[1]+'</span>'+t[2]+(t[0]=='notif'&&S.notifs.length?'<i class="bd" id="nb">'+S.notifs.length+'</i>':'')+'</div>').join('')+'</nav></div>';
$('#root').innerHTML=h;page()}
function go(t){tab=t;chatTo=null;chatN=0;render()}
function page(){const p=$('#pg');if(tab=='home')p.innerHTML=homeH();else if(tab=='gacha')p.innerHTML=gachaH();else if(tab=='notif')p.innerHTML=notifH();else if(tab=='chat')chatH(p);else if(tab=='admin')p.innerHTML=adminH()}
function enter(){entered=true;api('visit');const f=()=>{render();if(S.survey&&!S.adm&&!sessionStorage.sv){sessionStorage.sv=1;modal('<h3>สะดวกทำแบบประเมินความพึงพอใจไหม?</h3><div class="row"><button class="grn" onclick="closeM();svForm()">สะดวก</button><button class="red" onclick="closeM()">ไม่สะดวก</button></div>')}};
if(S.promo){const d=document.createElement('div');d.className='full';d.innerHTML='<img src="'+S.promo+'"><button class="x" onclick="this.parentNode.remove()">✕</button>';document.body.appendChild(d);f()}else f()}
function admLogin(){modal('<h3>เข้าสู่ระบบแอดมิน</h3><input id="au" placeholder="ชื่อแอดมิน"><input id="ap" type="password" placeholder="รหัสผ่าน"><button class="b2" onclick="admGo()">เข้าสู่ระบบ</button>')}
async function admGo(){const r=await call('adm_login',{user:v('au'),pw:document.getElementById('ap').value},()=>{closeM();entered=true;tab='admin';render()})}
function homeH(){let h='<div class="row"><div class="card" style="text-align:center">✅ ซื้อสำเร็จแล้ว<br><b class="pr" id="sold">'+fm(S.sold)+'</b></div><div class="card" style="text-align:center">⭐ รีวิวแล้ว<br><b class="pr" id="revn">'+fm(S.revn)+'</b></div></div>';
if(!S.user)h+='<div class="card"><h3 style="margin:0">เข้าสู่ระบบ</h3><input id="ln" placeholder="ชื่อ Roblox"><input id="li" placeholder="รหัส ID Roblox"><button class="b2" onclick="login()">เข้าสู่ระบบ</button></div>';
h+=CT.filter(c=>S.cats[c[0]]!==undefined).map(c=>'<div class="card"><button style="width:100%;text-align:left" onclick="catOpen=catOpen==\''+c[0]+'\'?null:\''+c[0]+'\';page()">'+c[1]+' '+esc(S.catnames[c[0]])+(S.adm&&!S.cats[c[0]]?' (ปิดอยู่)':'')+'</button>'+(catOpen==c[0]?prodsH(c[0]):'')+'</div>').join('');
h+='<div class="row"><button onclick="revM()">✍️ รีวิวเว็บไซต์</button><button onclick="op.rv=!op.rv;page()">📋 ดูรีวิว</button></div>';
if(op.rv)h+=S.reviews.slice().reverse().map(r=>'<div class="card"><b>'+esc(r.name)+'</b><small class="d">'+r.ts+'</small>'+esc(r.text)+'</div>').join('')||'<div class="card">ยังไม่มีรีวิว</div>';
return h}
function prodsH(c){const l=S.products.filter(p=>p.cat==c);if(!l.length)return '<p>ยังไม่มีสินค้า</p>';return l.map(p=>'<div class="card">'+(p.img?'<img class="pi" src="'+p.img+'">':'<div class="pi ph">🎮</div>')+'<h3 style="margin:8px 0 2px">'+esc(p.name)+'</h3><span class="pr">฿'+fm(p.price)+'</span><p style="margin:4px 0">'+esc(p.desc)+'</p><span class="tag">คงเหลือ '+p.stock+'</span> '+(S.adm?'<button class="bs red" onclick="pdel(\''+p.id+'\')">ลบ</button> <button class="bs" onclick="stk(\''+p.id+'\',-1)">−</button> <button class="bs" onclick="stk(\''+p.id+'\',1)">+</button>':'')+'<button class="b2" '+(p.stock<=0?'disabled style="opacity:.4"':'')+' onclick="buyM(\''+p.id+'\')">'+(p.stock<=0?'สินค้าหมด':'ซื้อ')+'</button></div>').join('')}
async function login(){await call('login',{name:v('ln'),rid:v('li')})}
function payF(w){return '<select id="pm" onchange="pmc()"><option value="tm">TrueMoney Wallet (ซองอั่งเปา)</option><option value="bank">ธนาคาร (คุยกับแอดมินในแชท)</option>'+(w?'<option value="wallet">เงินในเว็บไซต์ (คงเหลือ '+fm(S.user.bal)+')</option>':'')+'</select><input id="lk" placeholder="ลิงก์ซอง TrueMoney (ขึ้นต้น https://)">'}
function pmc(){const l=$('#lk');if(l)l.style.display=v('pm')=='tm'?'block':'none'}
function cf(){return '<select id="cp"><option>Messenger</option><option>TikTok</option><option>Instagram</option></select><input id="ct" placeholder="ชื่อ/ไอดีช่องทางติดต่อ">'}
function pd(){return{method:v('pm'),link:v('lk'),contact:v('cp')+': '+v('ct'),code:v('cd')}}
function chk(d){if(d.method=='tm'&&!/^https?:\/\/\S+$/.test(d.link)){toast('link ซองไม่ถูกต้อง กรุณากรอกใหม่');return false}return true}
function needLogin(){if(!S.user){toast('กรุณาเข้าสู่ระบบก่อน');return true}return false}
function buyM(id){if(needLogin())return;const p=S.products.find(x=>x.id==id);modal('<h3>ซื้อ: '+esc(p.name)+' ฿'+fm(p.price)+'</h3><small class="d">ชื่อ Roblox: '+esc(S.user.name)+' | ID: '+esc(S.user.id)+'</small>'+cf()+payF(1)+'<input id="cd" placeholder="โค้ดส่วนลด (ถ้ามี)"><button class="b2 grn" onclick="buy(\''+id+'\')">ยืนยันสั่งซื้อ</button>');pmc()}
async function buy(id){const d=pd();if(!chk(d))return;d.pid=id;const r=await call('buy',d,()=>{closeM();if(d.method=='bank')go('chat')})}
function revM(){modal('<h3>รีวิวเว็บไซต์</h3><input id="rn" placeholder="ชื่อ Roblox" value="'+esc(S.user?S.user.name:'')+'"><textarea id="rt" rows="4" placeholder="เขียนรีวิวของคุณ"></textarea><button class="b2 grn" onclick="rev()">ตกลง</button>')}
async function rev(){await call('review',{name:v('rn'),text:v('rt')},closeM)}
function topupM(){modal('<h3>เติมเงินเข้าเว็บไซต์</h3><small class="d">ชื่อ Roblox: '+esc(S.user.name)+'</small>'+payF(0)+'<button class="b2 grn" onclick="topup()">ส่งคำขอเติมเงิน</button>');pmc()}
async function topup(){const d=pd();if(!chk(d))return;await call('topup',d,()=>{closeM();if(d.method=='bank')go('chat')})}
function gachaH(){let h='<div class="card" style="text-align:center"><h2 style="margin:0">🎁 สุ่มรางวัล</h2></div>';[['10','Robux / เพชร Free Fire'],['100','Robux ใหญ่']].forEach(t=>{h+='<div class="card"><h3 style="margin:0">สุ่ม '+t[0]+' บาท</h3><p>'+t[1]+'</p><p>'+S.rates[t[0]].map(x=>'<span class="tag">'+esc(x[0])+'</span>').join(' ')+'</p><button class="b2" onclick="gM(\''+t[0]+'\')">สุ่มเลย</button></div>'});return h}
function gM(t){if(needLogin())return;modal('<h3>สุ่ม '+t+' บาท</h3>'+cf()+payF(1)+'<input id="cd" placeholder="โค้ดส่วนลด (ถ้ามี)"><button class="b2 grn" onclick="gs(\''+t+'\')">ยืนยันการสุ่ม</button>');pmc()}
async function gs(t){const d=pd();if(!chk(d))return;d.price=t;await call('gacha',d,()=>{closeM();if(d.method=='bank')go('chat')})}
function notifH(){if(!S.user)return '<div class="card">กรุณาเข้าสู่ระบบเพื่อดูการแจ้งเตือน</div>';if(!S.notifs.length)return '<div class="card">ยังไม่มีการแจ้งเตือน</div>';return S.notifs.slice().reverse().map((n,i)=>'<div class="card"><b>'+esc(n.title)+'</b><small class="d">'+n.ts+'</small>'+(n.text?esc(n.text):'')+(n.rc?'<button class="b2" onclick="rcM('+(S.notifs.length-1-i)+')">ดูใบเสร็จ</button>':'')+'</div>').join('')}
function rcM(i){modal('<canvas id="rc" class="rcv"></canvas><button class="b2 grn" onclick="rdl()">⬇️ ดาวน์โหลดใบเสร็จ</button>');draw($('#rc'),S.notifs[i].rc)}
function rdl(){$('#rc').toBlob(b=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='receipt.png';a.click()})}
function draw(c,r){c.width=600;c.height=860;const x=c.getContext('2d');
const go=im=>{x.fillStyle='#f4f7fb';x.fillRect(0,0,600,860);const g=x.createLinearGradient(0,0,600,0);g.addColorStop(0,'#16a34a');g.addColorStop(1,'#22d3ee');x.fillStyle=g;x.fillRect(0,0,600,210);
x.save();x.beginPath();x.arc(300,105,62,0,7);x.clip();if(im){const s=Math.min(im.width,im.height);x.drawImage(im,(im.width-s)/2,(im.height-s)/2,s,s,238,43,124,124)}else{x.fillStyle='#22c55e';x.fillRect(238,43,124,124)}x.restore();
x.lineWidth=6;x.strokeStyle='#fff';x.beginPath();x.arc(300,105,62,0,7);x.stroke();
x.textAlign='center';x.fillStyle='#111';x.font='bold 34px Sarabun,sans-serif';x.fillText('ใบเสร็จการสั่งซื้อ',300,285);
x.font='bold 26px Sarabun,sans-serif';x.fillStyle='#16a34a';x.fillText(String(r.shop).slice(0,30),300,325);
x.strokeStyle='#bbb';x.setLineDash([8,6]);x.lineWidth=2;x.beginPath();x.moveTo(40,355);x.lineTo(560,355);x.stroke();x.setLineDash([]);
const rows=[['ชื่อ Roblox',r.name],['รายการ',r.item],['ราคา','฿'+fm(r.price)],['วันที่/เวลาที่ซื้อ',r.ts],['เวลาที่ออกใบเสร็จ',r.rts]];
rows.forEach((q,i)=>{const y=410+i*85;x.textAlign='left';x.fillStyle='#777';x.font='22px Sarabun,sans-serif';x.fillText(q[0],45,y);x.textAlign='right';x.fillStyle='#111';x.font='bold 26px Sarabun,sans-serif';x.fillText(String(q[1]).slice(0,28),555,y+34)});
x.beginPath();x.moveTo(40,810);x.lineTo(560,810);x.strokeStyle='#bbb';x.setLineDash([8,6]);x.stroke();x.setLineDash([]);x.textAlign='center';x.fillStyle='#16a34a';x.font='bold 24px Sarabun,sans-serif';x.fillText('ขอบคุณที่ใช้บริการ ✔',300,845)};
if(S.site.logo){const im=new Image();im.onload=()=>go(im);im.onerror=()=>go(null);im.src=S.site.logo}else go(null)}
async function chatH(p){if(!S.user&&!S.adm){p.innerHTML='<div class="card">กรุณาเข้าสู่ระบบเพื่อใช้แชท</div>';return}
if(S.adm&&!chatTo){const r=await api('chat_list');p.innerHTML='<div class="card"><b>แชททั้งหมด</b><small class="d">เลื่อนไปทางขวา/ซ้ายแล้วกดลบ</small></div>'+(r.l.map((c,i)=>'<div class="sw" data-k="'+i+'"><div class="it"><b>'+esc(c.name)+'</b><small class="d">'+esc(c.last).slice(0,60)+'</small></div><button class="dl" onclick="cdel('+i+')">ลบ</button></div>').join('')||'<div class="card">ยังไม่มีแชท</div>');window._cl=r.l;
document.querySelectorAll('.sw').forEach(el=>{let sx=0,mv=0;const it=el.querySelector('.it');it.onpointerdown=e=>{sx=e.clientX;mv=0};it.onpointermove=e=>{if(sx)mv=e.clientX-sx};it.onpointerup=()=>{if(Math.abs(mv)>50)el.classList.toggle('o');else if(Math.abs(mv)<8){chatTo=window._cl[+el.dataset.k].k;chatN=0;chatH(p)}sx=0;mv=0}});return}
p.innerHTML='<div class="card">'+(S.adm?'<button class="bs" onclick="chatTo=null;chatH($(\'#pg\'))">← กลับ</button> <b>'+esc((window._cl.find(c=>c.k==chatTo)||{name:chatTo}).name)+'</b>':'<b>💬 แชทกับ admin</b>')+'<div class="cl" id="cl"></div><div class="ci"><button onclick="sImg()">🖼️</button><input id="cm" placeholder="พิมพ์ข้อความ" onkeydown="if(event.key==\'Enter\')sTxt()"><button onclick="sTxt()">ส่ง</button></div></div>';chatN=0;chatLoop()}
async function cdel(i){const c=window._cl[i];if(confirm('ต้องการลบแชทของ '+c.name+' ใช่หรือไม่?')&&confirm('ยืนยันอีกครั้ง: ลบแชทนี้ถาวร')){await call('chat_del',{k:c.k},()=>chatH($('#pg')))}}
async function chatLoop(){const cl=$('#cl');if(tab!='chat'||!cl)return;const r=await api('chat_get',{to:chatTo,since:chatN});if(!r.ok||!r.m.length)return;chatN=r.n;r.m.forEach(m=>{const me=S.adm?m.f=='a':m.f=='u';const nm=S.adm?(m.f=='a'?'admin':'ลูกค้า'):(m.f=='a'?'admin':'คุณ');const d=document.createElement('div');d.className='m'+(me?' me':'');d.innerHTML='<small>'+nm+' · '+m.ts.slice(11,16)+'</small>'+esc(m.t)+(m.i?'<img src="'+m.i+'">':'');cl.appendChild(d)});cl.scrollTop=cl.scrollHeight}
async function sTxt(){const t=v('cm');if(!t)return;$('#cm').value='';const r=await api('chat_send',{to:chatTo,t:t});if(!r.ok)toast(r.msg);chatLoop()}
function sImg(){pickImg(async d=>{const r=await api('chat_send',{to:chatTo,i:d,t:''});if(!r.ok)toast(r.msg);chatLoop()},1024)}
function svForm(){modal('<h3>แบบประเมินความพึงพอใจ</h3>'+SQ.map((q,i)=>'<p style="margin:10px 0 2px"><b>'+(i+1)+'. '+q[0]+'</b></p><select id="sq'+i+'">'+q[1].map(o=>'<option>'+o+'</option>').join('')+'</select>').join('')+'<button class="b2 grn" onclick="svSend()">ส่งแบบประเมิน</button>')}
async function svSend(){await call('survey_send',{ans:SQ.map((q,i)=>v('sq'+i))},closeM)}
function pdel(id){if(confirm('ลบสินค้านี้?'))call('p_del',{id:id})}
function stk(id,d){call('p_stock',{id:id,delta:d})}
function sec(t,h){return '<div class="card"><button style="width:100%;text-align:left" onclick="op[\''+t+'\']=!op[\''+t+'\'];page()">'+t+'</button>'+(op[t]?'<div style="margin-top:8px">'+h()+'</div>':'')+'</div>'}
function adminH(){if(!A||!A.ok)return '<div class="card">กำลังโหลด...</div>';
const R=(a,o)=>'<button class="bs grn" onclick="'+a+'(\''+o.id+'\',1)">ยืนยัน</button> <button class="bs red" onclick="'+a+'(\''+o.id+'\',0)">ปฏิเสธ</button>';
const mt=o=>o.method=='tm'?'TrueMoney: '+esc(o.link):o.method=='bank'?'ธนาคาร':'เงินในเว็บไซต์';
let h='<div class="card"><b>👑 แอดมิน</b> <button class="bs red" style="float:right" onclick="call(\'adm_logout\',{},()=>{entered=false;render()})">ออก</button></div>';
h+=sec('➕ เพิ่มสินค้า',()=>'<input id="pn" placeholder="ชื่อสินค้า"><input id="pp" type="number" placeholder="ราคา"><textarea id="pd" rows="2" placeholder="รายละเอียด"></textarea><input id="ps" type="number" placeholder="จำนวนที่เหลือ"><select id="pc">'+CT.map(c=>'<option value="'+c[0]+'">'+esc(S.catnames[c[0]])+'</option>').join('')+'</select><button class="b2" onclick="pickImg(d=>{pimg=d;toast(\'เลือกรูปแล้ว\')})">🖼️ เลือกรูป (ไม่ใส่ก็ได้ 16:9)</button><button class="b2 grn" onclick="padd()">ตกลง</button>');
h+=sec('📦 จัดการสินค้า/จำนวน',()=>S.products.map(p=>'<div class="row" style="margin:6px 0"><span>'+esc(p.name)+' <span class="tag">เหลือ '+p.stock+'</span></span><span style="flex:none"><button class="bs" onclick="stk(\''+p.id+'\',-1)">−</button> <button class="bs" onclick="stk(\''+p.id+'\',1)">+</button> <button class="bs red" onclick="pdel(\''+p.id+'\')">ลบ</button></span></div>').join('')||'ไม่มีสินค้า');
h+=sec('🧾 คำขอสั่งซื้อ ('+A.orders.length+')',()=>A.orders.map(o=>'<div class="card"><b>'+esc(o.item)+'</b> ฿'+fm(o.price)+(o.disc?' (ลด '+o.disc+')':'')+'<small class="d">Roblox: '+esc(o.rname)+' | ID: '+esc(o.rid)+'<br>ติดต่อ: '+esc(o.contact)+'<br>'+mt(o)+'<br>'+o.ts+'</small>'+R('oa',o)+'</div>').join('')||'ไม่มีคำขอ');
h+=sec('💰 คำขอเติมเงิน ('+A.topups.length+')',()=>A.topups.map(o=>'<div class="card"><b>'+esc(o.rname)+'</b><small class="d">'+mt(o)+'<br>'+o.ts+'</small>'+R('ta',o)+'</div>').join('')||'ไม่มีคำขอ');
h+=sec('🎁 คำขอสุ่ม ('+A.gachas.length+')',()=>A.gachas.map(o=>'<div class="card"><b>สุ่ม '+o.tier+' บาท → ผล: '+esc(o.res)+'</b><small class="d">Roblox: '+esc(o.rname)+'<br>ติดต่อ: '+esc(o.contact)+'<br>'+mt(o)+'<br>'+o.ts+'</small>'+R('ga',o)+'</div>').join('')||'ไม่มีคำขอ');
h+=sec('⭐ คำขอรีวิว ('+A.revq.length+')',()=>A.revq.map(o=>'<div class="card"><b>'+esc(o.name)+'</b><br>'+esc(o.text)+'<br>'+R('ra',o)+'</div>').join('')||'ไม่มีคำขอ');
h+=sec('📜 ประวัติการซื้อ',()=>A.history.map(o=>'<div class="card"><b>'+esc(o.item)+'</b> ฿'+fm(o.price)+'<small class="d">'+esc(o.rname)+' | '+esc(o.contact)+'<br>'+o.at+'</small><button class="bs red" onclick="if(confirm(\'ลบประวัตินี้?\'))call(\'hist_del\',{id:\''+o.id+'\'})">ลบ</button></div>').join('')||'ไม่มีประวัติ');
h+=sec('🕒 บันทึกการขยับ ('+A.logs.length+'/100)',()=>A.logs.map(l=>'<small class="d" style="margin:4px 0">'+l.t+' · <b>'+esc(l.w)+'</b>: '+esc(l.m)+'</small>').join('')||'ว่าง');
h+=sec('🏷️ โค้ดส่วนลด',()=>'<p>โค้ดปัจจุบัน: <b>'+(A.coupon.code||'-')+'</b> | ลด '+A.coupon.amt+' บาท</p><button class="b2" onclick="call(\'coupon_new\')">เริ่มสร้างโค้ดใหม่</button><input id="ca" type="number" placeholder="ลดกี่บาท"><button class="b2 grn" onclick="call(\'coupon_set\',{amt:v(\'ca\')})">ตกลง</button>');
h+=sec('🎲 อัตราการสุ่ม',()=>['10','100'].map(t=>'<b>'+t+' บาท</b>'+S.rates[t].map((x,i)=>'<div class="row"><span>'+esc(x[0])+'</span><input type="number" min="0" class="rt'+t+'" value="'+x[1]+'"></div>').join('')).join('<br>')+'<small class="d">ใส่เลขมาก = ออกบ่อย, 0 = ไม่ออกเลย</small><button class="b2 grn" onclick="rsave()">บันทึกอัตรา</button>');
h+=sec('🔘 เปิด/ปิดหมวดหมู่',()=>CT.map(c=>'<div class="row" style="margin:6px 0"><span>'+esc(S.catnames[c[0]])+'</span><button class="bs '+(S.cats[c[0]]?'grn':'red')+'" onclick="call(\'cat_toggle\',{k:\''+c[0]+'\'})">'+(S.cats[c[0]]?'เปิดอยู่':'ปิดอยู่')+'</button></div>').join(''));
h+=sec('📝 แบบประเมิน',()=>'<button class="b2 '+(S.survey?'red':'grn')+'" onclick="call(\'survey_toggle\')">'+(S.survey?'หยุดแบบประเมิน':'เริ่ม')+'</button><p>จำนวนผู้ตอบ: '+A.svn+'</p>'+SQ.map((q,i)=>{const t={};A.svres.forEach(a=>{t[a[i]]=(t[a[i]]||0)+1});return '<small class="d"><b>'+(i+1)+'.</b> '+Object.keys(t).map(k=>esc(k)+': '+t[k]).join(' | ')+'</small>'}).join(''));
h+=sec('🎨 แก้ไขเว็บ',()=>'<input id="sn" value="'+esc(S.site.name)+'" placeholder="ชื่อเว็บไซต์"><select id="st">'+Object.keys(TH).map(k=>'<option value="'+k+'"'+(S.site.theme==k?' selected':'')+'>ธีม '+TH[k][0]+'</option>').join('')+'</select><button class="b2" onclick="pickImg(d=>{window._lg=d;toast(\'เลือกรูปโปรไฟล์แล้ว\')},400)">🖼️ รูปโปรไฟล์เว็บไซต์</button><button class="b2" onclick="pickImg(d=>{window._pr=d;toast(\'เลือกรูปประกาศแล้ว\')},1600)">📢 รูปประกาศโปรโมท</button><button class="b2" onclick="window._pr=\'\';toast(\'จะลบประกาศเมื่อกดตกลง\')">ลบประกาศ</button><button class="b2 grn" onclick="ssave()">ตกลง</button>');
h+=sec('💾 สำรอง/กู้คืนข้อมูล',()=>'<a href="/backup"><button class="b2">⬇️ ดาวน์โหลดไฟล์สำรอง</button></a><button class="b2" onclick="rest()">📂 เลือกไฟล์สำรองเพื่อกู้คืน</button>');
h+=sec('🔑 เปลี่ยนรหัสแอดมิน',()=>'<input id="po" type="password" placeholder="รหัสเก่า"><input id="pn2" type="password" placeholder="รหัสใหม่"><button class="b2 grn" onclick="call(\'pass_set\',{old:document.getElementById(\'po\').value,new:document.getElementById(\'pn2\').value})">ตกลง</button>');
return h}
async function padd(){await call('p_add',{name:v('pn'),price:v('pp'),desc:v('pd'),stock:v('ps'),cat:v('pc'),img:pimg},r=>{pimg=''})}
const oa=(id,ok)=>call('order_act',{id:id,ok:ok});
const ga=(id,ok)=>call('gacha_act',{id:id,ok:ok});
const ra=(id,ok)=>call('rev_act',{id:id,ok:ok});
function ta(id,ok){if(ok){const a=prompt('ใส่จำนวนเงินที่เติม (บาท)');if(!a)return;call('topup_act',{id:id,ok:1,amt:a})}else call('topup_act',{id:id,ok:0})}
function rsave(){const g=t=>Array.from(document.querySelectorAll('.rt'+t)).map(e=>e.value||0);call('rates_set',{rates:{'10':g('10'),'100':g('100')}})}
async function ssave(){const d={name:v('sn'),theme:v('st')};if(window._lg!==undefined)d.logo=window._lg;if(window._pr!==undefined)d.promo=window._pr;await call('site_set',d);window._lg=undefined;window._pr=undefined}
function rest(){const i=document.createElement('input');i.type='file';i.accept='.json,application/json';i.onchange=()=>{const f=i.files[0];if(!f)return;const r=new FileReader();r.onload=()=>{let j;try{j=JSON.parse(r.result)}catch(e){toast('ไฟล์ไม่ถูกต้อง');return}if(confirm('กู้คืนข้อมูลจากไฟล์นี้? ข้อมูลปัจจุบันจะถูกแทนที่'))call('restore',{data:j})};r.readAsText(f)};i.click()}
async function poll(){if(!S)return;const r=await api('poll');if(!r.ok)return;const old=S.notifs.length;S.notifs=r.notifs;if(S.user)S.user.bal=r.bal;S.sold=r.sold;S.revn=r.revn;
const set=(i,t)=>{const e=document.getElementById(i);if(e)e.textContent=t};set('bal',fm(r.bal));set('sold',fm(r.sold));set('revn',fm(r.revn));
if(r.notifs.length!=old){const n=$('#nb');if(n)n.textContent=r.notifs.length;else if(entered)render();if(r.notifs.length>old)toast('🔔 มีการแจ้งเตือนใหม่');if(tab=='notif')page()}
if(S.adm&&r.cnt){const s=r.cnt.join(',');if(s!=sig){sig=s;A=await api('adm');if(entered&&tab=='admin'&&!$('#ov')&&!document.activeElement.matches('input,textarea,select'))page()}}}
load().then(()=>{floaters();setInterval(poll,3000);setInterval(chatLoop,1500)});
</script></body></html>
"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT, threaded=True)
