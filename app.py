"""
Unlock IQ — Practice Paper Store (papers.unlockiqinstitute.com)
----------------------------------------------------------------
One order = one parent (name, mobile, optional email, DPDP consent) + 1..MAX_CHILDREN children,
each child choosing Class + AMO / REAL / BOTH. The server prices the order, creates a Razorpay
Order, verifies the payment signature, and serves each child's personalised PDF(s):
watermarked with the CHILD's name + parent's mobile, password = parent's mobile.

Adding a paper set = upload a PDF to papers/ named  AMO_Class-7_Level-1_Practice_Papers.pdf
or REAL_Class-7_Practice_Papers.pdf. Nothing else to edit. Prices live in pricing.json.

Routes
  GET  /buy                       Order form (multi-child). ?exam=AMO&class=5 pre-selects.
  GET  /catalog                   JSON: prices + which classes are on sale (website reads this)
  POST /order                     Validate + price + create Razorpay order
  POST /verify                    Checkout success handler: verify signature -> mark paid
  POST /webhook                   Razorpay order.paid / payment.captured (backup if browser closed)
  GET  /d/{token}                 Download page for an order (all children, all files)
  GET  /f/{token}/{item}/{exam}   Personalised PDF for one child + one exam
  GET  /find  POST /find          "Find my order": order ID + mobile -> fresh download page
  GET  /download?pid=  /success   Legacy Razorpay Payment Page flow (papers.json), kept working
  GET  /kids  POST /kids/order    Unlock IQ Kids ebooks (kids.json + papers/kids/<folder>/*.pdf), footer-stamped, password = mobile
  GET  /print POST /print/order  Printed-book orders with shipping address (print.json); /admin/print?key= lists paid orders
  GET  /health

Env vars
  CASHFREE_CLIENT_ID, CASHFREE_CLIENT_SECRET, CASHFREE_ENV=production|sandbox   (main gateway)
  RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET   (alternative gateway; PAYMENT_PROVIDER=cashfree|razorpay picks one)
  No gateway keys at all -> MOCK MODE: full flow works, no money moves.
  PUBLIC_URL=https://papers.unlockiqinstitute.com   (this store's own address, for Cashfree return/webhook)
  RAZORPAY_WEBHOOK_SECRET                (webhook signature check)
  LINK_SECRET                            (long random string; signs download links)
  MAX_DOWNLOADS=2   LINK_DAYS=7          (downloads per child per file; link validity)
  ALLOW_PRINT=1                          (0 = PDFs cannot be printed)
  SITE_URL=https://www.unlockiqinstitute.com
  PAPERS_DIR=./papers   DB_PATH=./data/store.sqlite   PRICING_PATH=./pricing.json
"""
import os, io, re, json, hmac, hashlib, sqlite3, datetime, secrets, html, base64, time
from typing import Optional
import requests
from fastapi import FastAPI, Request, HTTPException, Query, Form
from fastapi.responses import StreamingResponse, JSONResponse, HTMLResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from stamp import personalize
from flatten import master_bytes, warm as warm_flat, FLATTEN
import mailer
import shiprocket

HERE = os.path.dirname(os.path.abspath(__file__))
KEY_ID       = os.getenv("RAZORPAY_KEY_ID")
KEY_SECRET   = os.getenv("RAZORPAY_KEY_SECRET")
WH_SECRET    = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
LINK_SECRET  = os.getenv("LINK_SECRET", "change-me-to-a-long-random-string")
MAX_DL       = int(os.getenv("MAX_DOWNLOADS", "2"))
LINK_DAYS    = int(os.getenv("LINK_DAYS", "7"))
ALLOW_PRINT  = os.getenv("ALLOW_PRINT", "1") != "0"
SITE_URL     = os.getenv("SITE_URL", "https://www.unlockiqinstitute.com").rstrip("/")
PAPERS_DIR   = os.getenv("PAPERS_DIR", os.path.join(HERE, "papers"))
DB_PATH      = os.getenv("DB_PATH", os.path.join(HERE, "data", "store.sqlite"))
FLAT_DIR     = os.getenv("FLAT_DIR", "/tmp/uiq-flat")   # flattened masters: a re-buildable cache, kept OFF the (small) volume
_OLD_FLAT    = os.path.join(os.path.dirname(DB_PATH), "flat")    # earlier versions cached here, on the volume
if os.path.abspath(_OLD_FLAT) != os.path.abspath(FLAT_DIR) and os.path.isdir(_OLD_FLAT):
    import shutil; shutil.rmtree(_OLD_FLAT, ignore_errors=True)   # free the volume space; the cache rebuilds on demand
PRICING_PATH = os.getenv("PRICING_PATH", os.path.join(HERE, "pricing.json"))
KIDS_PATH    = os.getenv("KIDS_PATH", os.path.join(HERE, "kids.json"))
RANK_PATH    = os.getenv("RANK_PATH", os.path.join(HERE, "rank_holders.json"))   # AMO top-25 list (private) for the one-time ₹50 practice-paper discount
KIDS_DIR     = os.getenv("KIDS_DIR", os.path.join(PAPERS_DIR, "kids"))
CF_ID        = (os.getenv("CASHFREE_CLIENT_ID") or "").strip().strip('"').strip() or None
CF_SECRET    = (os.getenv("CASHFREE_CLIENT_SECRET") or "").strip().strip('"').strip() or None
CF_ENV       = (os.getenv("CASHFREE_ENV") or "production").strip().lower()   # "sandbox" for Cashfree test keys
# Test keys look like  TEST1234…  /  cfsk_ma_test_…  → always use the sandbox for them, whatever CASHFREE_ENV says.
if CF_ID and (CF_ID.upper().startswith("TEST") or "_test_" in (CF_SECRET or "")): CF_ENV = "sandbox"
elif CF_SECRET and "_prod_" in CF_SECRET: CF_ENV = "production"
CF_VERSION   = os.getenv("CASHFREE_API_VERSION", "2026-01-01")
CF_BASE      = "https://sandbox.cashfree.com/pg" if CF_ENV == "sandbox" else "https://api.cashfree.com/pg"
PUBLIC_URL   = os.getenv("PUBLIC_URL", "https://papers.unlockiqinstitute.com").rstrip("/")   # this store's own address
# Which gateway takes the money: PAYMENT_PROVIDER=cashfree|razorpay (default: whichever has keys, Cashfree first)
PROVIDER     = (os.getenv("PAYMENT_PROVIDER") or ("cashfree" if CF_ID and CF_SECRET else "razorpay" if KEY_ID and KEY_SECRET else "mock")).lower()
if PROVIDER == "cashfree" and not (CF_ID and CF_SECRET): PROVIDER = "mock"
if PROVIDER == "razorpay" and not (KEY_ID and KEY_SECRET): PROVIDER = "mock"
MOCK         = PROVIDER == "mock"
CONSENT_VERSION = "childrens-privacy-notice v1 (2026-09)"
KIDS_WARNING = ("These ebooks carry your name, mobile number and order ID on every page. They are licensed for your "
                "own family's use only; sharing them further is strictly prohibited and against the law.")
WARNING = ("These personalised papers have the child's name, mobile number and class printed on them. "
           "Sharing them further is strictly prohibited and against the law.")

EXAMS = {"AMO": "AMO Level-1 Practice Papers (5 full papers)", "REAL": "REAL Olympiad Practice Papers (5 full papers)"}
CHOICES = {"AMO": ["AMO"], "REAL": ["REAL"], "BOTH": ["AMO", "REAL"]}
FILE_RE = re.compile(r"^(AMO|REAL)_Class-(\d{1,2})(?:_.*)?\.pdf$", re.I)

signer = URLSafeTimedSerializer(LINK_SECRET, salt="uiq-paper-store")          # order page links (shown in the browser)
mail_signer = URLSafeTimedSerializer(LINK_SECRET, salt="uiq-paper-mail")     # download links (only ever sent by email)
EMAIL_ON = mailer.ENABLED          # Brevo key present -> download link goes ONLY to the parent's email
MAX_EMAILS = int(os.getenv("MAX_EMAILS", "4"))   # sends per order: first email + 3 resends
ADMIN_KEY = (os.getenv("ADMIN_KEY") or "").strip()
LEAD_TO = (os.getenv("LEAD_TO") or mailer.REPLY_TO).strip()   # where school enquiries and printed-book orders are emailed
app = FastAPI(title="Unlock IQ Practice Paper Store", docs_url=None, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=[SITE_URL, SITE_URL.replace("://www.", "://"), "http://localhost:8000"],
                   allow_methods=["GET"], allow_headers=["*"])

# ---------------- catalogue + pricing (read fresh each time: upload a PDF and it's on sale) ----------------
def catalog() -> dict:
    """{('AMO', 5): 'AMO_Class-5_Level-1_Practice_Papers.pdf', ...} from files present in PAPERS_DIR."""
    out = {}
    if os.path.isdir(PAPERS_DIR):
        for fn in sorted(os.listdir(PAPERS_DIR)):
            m = FILE_RE.match(fn)
            if m and 1 <= int(m.group(2)) <= 11:
                out[(m.group(1).upper(), int(m.group(2)))] = fn
    return out

def _ts(v):
    try: return datetime.datetime.fromisoformat(v) if v else None
    except ValueError: return None

def pricing(at=None) -> dict:
    """Effective prices right now. pricing.json may hold:
       sales_open_from: ISO time before which papers are not on sale
       offer: {name, start, end, off_per_set}: flat discount per set (BOTH = 2 sets) inside the window"""
    p = {"AMO": 220, "REAL": 220, "BOTH": 400, "sibling_discount": 0, "max_children": 4}
    try:
        with open(PRICING_PATH) as f: p.update(json.load(f))
    except FileNotFoundError: pass
    now = at or datetime.datetime.now(datetime.timezone.utc)
    p["regular"] = {k: p[k] for k in ("AMO", "REAL", "BOTH")}
    opens = _ts(p.get("sales_open_from"))
    p["sales_open"] = not opens or now >= opens
    o = p.get("offer") or {}
    st, en = _ts(o.get("start")), _ts(o.get("end"))
    p["offer_active"] = bool(st and en and st <= now <= en)
    if p["offer_active"]:
        off = int(o.get("off_per_set", 0))
        p["AMO"], p["REAL"], p["BOTH"] = p["AMO"] - off, p["REAL"] - off, p["BOTH"] - 2 * off
    return p

def available(cat=None) -> dict:
    cat = cat or catalog()
    return {e: sorted(c for (x, c) in cat if x == e) for e in EXAMS}

def price_order(children: list, pr: dict) -> int:
    """Total in rupees. Sibling discount applies to every child after the first."""
    total = sum(int(pr[c["choice"]]) for c in children)
    total -= int(pr.get("sibling_discount", 0)) * max(0, len(children) - 1)
    return max(total, 1)

# ---------------- Rank-holder discount (rank_holders.json) ----------------
_RANK = {"mtime": None, "data": None}
def rank_cfg() -> dict:
    try:
        m = os.path.getmtime(RANK_PATH)
        if _RANK["mtime"] != m:
            with open(RANK_PATH) as f: _RANK["data"] = json.load(f)
            _RANK["mtime"] = m
        return _RANK["data"] or {}
    except (FileNotFoundError, ValueError): return {}

def _name_tokens(n) -> set:
    return {t for t in re.sub(r"[^a-z ]", " ", str(n or "").lower()).split() if len(t) >= 2}

def rank_used(key: str, exclude_order: str = "") -> bool:
    with db() as con:
        return con.execute("SELECT 1 FROM items i JOIN orders o ON o.id=i.order_id WHERE i.rank_key=? AND o.status='paid' AND o.id<>? LIMIT 1",
                           (key, exclude_order)).fetchone() is not None

def rank_match(roll, child_name, mobile) -> dict:
    """One-time ₹50 off for AMO 2025-26 top-25 rank holders. Needs TWO matching details:
       roll number + registered mobile; when no Indian mobile is on record, roll number + child's name.
       Returns {status: ok|partial|used|notfound|none, key, off, msg}. Never reveals the registered mobile."""
    cfg = rank_cfg(); holders = cfg.get("holders") or []; off = int(cfg.get("discount", 50))
    roll = re.sub(r"\s+", "", str(roll or "")).upper(); mobile = norm_mobile(mobile); kid = _name_tokens(child_name)
    if not holders or (not roll and not re.fullmatch(r"[6-9]\d{9}", mobile)):
        return {"status": "none", "off": 0, "msg": ""}
    valid_mob = lambda h: bool(re.fullmatch(r"[6-9]\d{9}", h.get("mobile") or ""))
    by_roll = [h for h in holders if roll and h["roll"] == roll]
    by_mob = [h for h in holders if valid_mob(h) and h["mobile"] == mobile]
    tag = "an AMO 2025-26 top-25 rank holder"
    if by_roll:
        h = by_roll[0]
        if valid_mob(h):
            ok2, miss = h["mobile"] == mobile, "the mobile number on this order doesn't match the one registered for this roll number"
        else:
            ok2, miss = bool(kid & _name_tokens(h["name"])), "the child's name doesn't match our records for this roll number"
        if not ok2:
            return {"status": "partial", "off": 0, "msg": f"This roll number belongs to {tag}, so a ₹{off} discount is available, but {miss}. Please use the registered details, or WhatsApp +91 77740 66642."}
        if rank_used(h["roll"]):
            return {"status": "used", "off": 0, "msg": "The rank-holder discount for this roll number has already been used."}
        return {"status": "ok", "key": h["roll"], "off": off, "msg": f"🎉 AMO 2025-26 top-25 rank holder: ₹{off} off applied."}
    if by_mob:
        # same mobile can belong to siblings: prefer the holder whose name matches this child
        h = next((x for x in by_mob if kid & _name_tokens(x["name"])), None)
        if h is None:
            if not roll: return {"status": "none", "off": 0, "msg": ""}
            h = by_mob[0]
        miss = "the roll number is missing" if not roll else "the roll number doesn't match"
        return {"status": "partial", "off": 0, "msg": f"This mobile number is registered to {tag}, so a ₹{off} discount is available, but {miss}. Please enter the roll number printed on the AMO certificate."}
    if roll:
        return {"status": "notfound", "off": 0, "msg": "This roll number isn't on the AMO 2025-26 top-25 list. Please check it, or leave the field empty."}
    return {"status": "none", "off": 0, "msg": ""}

_RCHK = {}
def _rank_rate_ok(ip: str) -> bool:
    t = time.time(); q = [x for x in _RCHK.get(ip, []) if t - x < 600]
    if len(q) >= 40: _RCHK[ip] = q; return False
    q.append(t); _RCHK[ip] = q; return True

# ---------------- Unlock IQ Kids ebooks (kids.json + papers/kids/<folder>/*.pdf) ----------------
def kids_cfg() -> dict:
    try:
        with open(KIDS_PATH) as f: return json.load(f)
    except (FileNotFoundError, ValueError): return {"products": {}}

def kids_files(prod: dict) -> list:
    """[(display title, absolute path), ...] for every PDF in the product's folders, in name order."""
    out = []
    for folder in prod.get("folders", []):
        d = os.path.join(KIDS_DIR, folder)
        if os.path.isdir(d):
            for fn in sorted(os.listdir(d)):
                if fn.lower().endswith(".pdf"):
                    title = re.sub(r"^\d+[\s._-]*", "", os.path.splitext(fn)[0]).replace("_", " ").replace("-", " ").strip()
                    out.append((title or fn, os.path.join(d, fn)))
    return out

def kids_sale():
    """Active kids-ebook sale from kids.json -> sale (name, start, end, prices), or None."""
    s = kids_cfg().get("sale") or {}
    st, en = _ts(s.get("start")), _ts(s.get("end")); n = datetime.datetime.now(datetime.timezone.utc)
    return s if (st and en and st <= n <= en and s.get("prices")) else None

def kids_catalog() -> dict:
    """{slug: {title, blurb, price, files: [...], on_sale}}"""
    out = {}; sale = kids_sale()
    for slug, p in (kids_cfg().get("products") or {}).items():
        files = kids_files(p)
        price = p.get("price"); opens = _ts(p.get("opens_from")); regular = price
        if sale and slug in sale["prices"] and isinstance(price, (int, float)): price = int(sale["prices"][slug])
        is_open = not opens or datetime.datetime.now(datetime.timezone.utc) >= opens
        out[slug] = {"title": p.get("title", slug), "blurb": p.get("blurb", ""), "contents": p.get("contents", ""), "price": price, "regular": regular, "files": files,
                     "on_sale": bool(isinstance(price, (int, float)) and price > 0 and files and is_open),
                     "opens_label": p.get("opens_label", "") if not is_open else ""}
    return out

def kids_max_dl() -> int:
    return int(kids_cfg().get("max_downloads", 2))

def is_kids(item) -> bool:
    return str(item["choice"]).startswith("K:")

# ---------------- Printed books (print.json): orders with shipping address ----------------
PRINT_PATH = os.getenv("PRINT_PATH", os.path.join(HERE, "print.json"))
def print_cfg() -> dict:
    try:
        with open(PRINT_PATH) as f: return json.load(f)
    except (FileNotFoundError, ValueError): return {"products": {}}

def print_prices(at=None) -> dict:
    """{'open': bool, 'offer_active': bool, 'offer': {...}, 'pair_discount': int, 'products': {slug: {title, price, regular}}}"""
    c = print_cfg(); now_ = at or datetime.datetime.now(datetime.timezone.utc)
    opens = _ts(c.get("opens_from")); o = c.get("offer") or {}
    st, en = _ts(o.get("start")), _ts(o.get("end"))
    act = bool(st and en and st <= now_ <= en); off = int(o.get("off_per_book", 0)) if act else 0
    prods = {}
    for k, v in (c.get("products") or {}).items():
        o_ = off if v.get("offer", True) else 0
        if v.get("variants"):        # e.g. REAL books: one entry per class, key "real:5"
            for vk, vp in v["variants"].items():
                prods[f"{k}:{vk}"] = {"title": f'{v.get("title", k)} — {v.get("variant_label", "")} {vk}'.replace("  ", " "), "blurb": v.get("blurb", ""),
                                      "regular": int(vp), "price": int(vp) - o_, "group": k, "variant": vk, "pair_group": v.get("pair_group")}
        elif v.get("price"):
            prods[k] = {"title": v.get("title", k), "blurb": v.get("blurb", ""), "regular": int(v["price"]), "price": int(v["price"]) - o_,
                        "group": k, "variant": None, "pair_group": v.get("pair_group")}
    return {"open": not opens or now_ >= opens, "offer_active": act, "offer": o, "pair_discount": int(c.get("pair_discount", 0)),
            "products": prods, "ship_note": c.get("ship_note", "")}

def price_print(picks, pp) -> int:
    total = sum(pp["products"][p]["price"] for p in picks)
    groups = {}
    for k, v in pp["products"].items():
        if v["pair_group"]: groups.setdefault(v["pair_group"], set()).add(k)
    for g, members in groups.items():          # pair discount only when the whole set (e.g. both Diwali books) is ordered
        if len(members) >= 2 and members <= set(picks): total -= pp["pair_discount"]
    total -= class_pair_off(picks)
    return max(total, 1)

def class_pair_off(picks) -> int:
    """print.json -> class_pair: e.g. REAL + AMO book of the same class ordered together = discount once per class."""
    cp = print_cfg().get("class_pair") or {}; gs = cp.get("groups") or []; off = int(cp.get("discount", 0))
    if len(gs) < 2 or not off: return 0
    classes = {p.split(":", 1)[1] for p in picks if ":" in p}
    return off * sum(1 for c in classes if all(f"{g}:{c}" in picks for g in gs))

def is_print(item) -> bool:
    return str(item["choice"]).startswith("P:")

def cross_sell(items) -> str:
    """Bright follow-up boxes: printed book bought -> matching practice papers; papers bought -> matching printed books."""
    out, seen = [], set()
    for i in items:
        ch = str(i["choice"])
        if ch.startswith("P:real") or ch.startswith("P:amo"):
            ex = "REAL" if ch.startswith("P:real") else "AMO"; cl = ch.split(":")[2] if ch.count(":") >= 2 else ""
            if ("p", ex) in seen: continue
            seen.add(("p", ex))
            out.append(f'<a class="xsell" href="/buy?exam={ex}{"&class=" + cl if cl.isdigit() else ""}"><b>Next step: {EXAMS[ex].replace(" (5 full papers)", "")}</b>'
                       f'<span>5 full papers with answer keys &amp; detailed solutions, personalised with your child\'s name — instant PDF download.</span><em>Get the practice papers →</em></a>')
        elif ch in CHOICES:
            for ex in CHOICES[ch]:
                if ("b", ex) in seen: continue
                seen.add(("b", ex))
                if ex == "REAL":
                    cl = i["class_n"]
                    out.append(f'<a class="xsell" href="/print?item=real:{cl}"><b>Add the printed REAL Olympiad book — Class {cl}</b>'
                               f'<span>Every REAL topic explained with worked examples and practice. Free shipping across India.</span><em>Order the book →</em></a>')
                else:
                    cl = i["class_n"]
                    out.append(f'<a class="xsell" href="/print?item=amo:{cl}"><b>Add the printed AMO Workbook — Class {cl}</b>'
                               f'<span>Topic notes, solved examples and olympiad-level practice. Free shipping across India.</span><em>Order the workbook →</em></a>')
    return "".join(out)

# ---------------- storage ----------------
def db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript("""
      CREATE TABLE IF NOT EXISTS orders(
        id TEXT PRIMARY KEY, rzp_order_id TEXT, rzp_payment_id TEXT, parent_name TEXT, mobile TEXT, email TEXT,
        amount INTEGER, status TEXT, consent_ts TEXT, consent_version TEXT, created_ts TEXT, paid_ts TEXT, ip TEXT);
      CREATE TABLE IF NOT EXISTS items(
        id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, child_name TEXT, class_n INTEGER, choice TEXT);
      CREATE TABLE IF NOT EXISTS downloads(
        id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT, item_id INTEGER, exam TEXT, ts TEXT, ip TEXT);
      CREATE TABLE IF NOT EXISTS legacy_downloads(
        id INTEGER PRIMARY KEY AUTOINCREMENT, payment_id TEXT, name TEXT, mobile TEXT, class_n TEXT,
        paper_code TEXT, amount INTEGER, ts TEXT, ip TEXT);
      CREATE INDEX IF NOT EXISTS ix_orders_rzp ON orders(rzp_order_id);
      CREATE TABLE IF NOT EXISTS school_leads(
        id INTEGER PRIMARY KEY AUTOINCREMENT, school TEXT, city TEXT, board TEXT, coordinator TEXT, designation TEXT,
        mobile TEXT, email TEXT, interest TEXT, ts TEXT, ip TEXT, emailed INTEGER);
    """)
    if "rank_key" not in [r[1] for r in con.execute("PRAGMA table_info(items)")]:
        con.execute("ALTER TABLE items ADD COLUMN rank_key TEXT")   # rank-holder roll number used for the one-time discount
    cols = [r[1] for r in con.execute("PRAGMA table_info(orders)")]
    if "payer" not in cols:
        con.execute("ALTER TABLE orders ADD COLUMN payer TEXT")   # who really paid: UPI ID / card / bank + bank reference
    if "address" not in cols:
        con.execute("ALTER TABLE orders ADD COLUMN address TEXT")   # printed-book orders: shipping address (JSON)
    if "email_sends" not in cols:
        con.execute("ALTER TABLE orders ADD COLUMN email_sends INTEGER DEFAULT 0")
        con.execute("ALTER TABLE orders ADD COLUMN emailed_ts TEXT")
    if "sr_order_id" not in cols:   # Shiprocket link for printed-book orders
        for c in ("sr_order_id", "sr_shipment_id", "sr_status", "sr_awb", "sr_ts", "sr_error"):
            con.execute(f"ALTER TABLE orders ADD COLUMN {c} TEXT")
    return con

def now(): return datetime.datetime.utcnow().isoformat(timespec="seconds")
def ip_of(r: Request): return (r.headers.get("x-forwarded-for", "").split(",")[0].strip() or (r.client.host if r.client else ""))

def norm_mobile(m) -> str:
    d = "".join(ch for ch in str(m or "") if ch.isdigit())
    if len(d) == 12 and d.startswith("91"): d = d[2:]
    if len(d) == 11 and d.startswith("0"):  d = d[1:]
    return d

def get_order(oid):
    with db() as con:
        o = con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        items = con.execute("SELECT * FROM items WHERE order_id=? ORDER BY id", (oid,)).fetchall() if o else []
    return o, items

def send_download_email(oid) -> bool:
    """Email the download link (the only route to the files when EMAIL_ON). Counts toward MAX_EMAILS."""
    o, items = get_order(oid)
    if not (EMAIL_ON and o and o["status"] == "paid" and o["email"]): return False
    if (o["email_sends"] or 0) >= MAX_EMAILS: return False
    if any(is_print(i) for i in items): return send_print_email(o, items)
    kc = kids_catalog()
    kids = [({"name": i["child_name"], "class_n": None, "sets": f"{len(kc.get(i['choice'][2:], {}).get('files', []))} PDF(s)"} if is_kids(i) else
             {"name": i["child_name"], "class_n": i["class_n"], "sets": " + ".join(EXAMS[e].replace(" Practice Papers", "") for e in CHOICES[i["choice"]])}) for i in items]
    only_kids = all(is_kids(i) for i in items)
    subj, body = mailer.download_email(o["parent_name"], oid, f"{PUBLIC_URL}/d/{mail_signer.dumps(oid)}", kids, o["mobile"], LINK_DAYS,
                                       KIDS_WARNING if only_kids else WARNING, what="Unlock IQ Kids ebooks" if only_kids else "practice papers")
    ok = mailer.send(o["email"], o["parent_name"], subj, body)
    with db() as con:
        con.execute("UPDATE orders SET email_sends=COALESCE(email_sends,0)+1, emailed_ts=COALESCE(?, emailed_ts) WHERE id=?", (now() if ok else None, oid))
    return ok

def addr_text(o) -> str:
    try: a = json.loads(o["address"] or "{}")
    except ValueError: a = {}
    return ", ".join(x for x in [a.get("line1"), a.get("line2"), a.get("city"), a.get("state"), a.get("pin")] if x)

def send_print_email(o, items) -> bool:
    books = "".join(f"<li>{html.escape(i['child_name'])}</li>" for i in items)
    note = html.escape(print_cfg().get("ship_note", ""))
    body = f"""<div style="font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#1F2328;line-height:1.5">
<h2 style="color:#0F766E;margin:0 0 8px">Your order is confirmed</h2><p>Dear {html.escape(o['parent_name'])},</p>
<p>Thank you for ordering:</p><ul>{books}</ul><p><b>Amount paid:</b> ₹{o['amount'] // 100}<br><b>Shipping to:</b> {html.escape(addr_text(o))}</p>
<p>{note}</p><p style="font-size:13px;color:#4B525C">Order ID: <b>{html.escape(o['id'])}</b>. Questions: WhatsApp +91 77740 66642 or reply to this email.</p>
<p style="font-size:13px;color:#4B525C">Unlock IQ Institute Pvt. Ltd.</p></div>"""
    ok = mailer.send(o["email"], o["parent_name"], f"Order confirmed — Order {o['id']}", body)
    rows = "".join(f"<li>{html.escape(i['child_name'])}</li>" for i in items)
    mailer.send(LEAD_TO, "Unlock IQ", f"New printed-book order {o['id']} (₹{o['amount'] // 100})",
                f"<p><b>{html.escape(o['parent_name'])}</b> · {o['mobile']} · {html.escape(o['email'] or '')}</p><ul>{rows}</ul><p>Ship to: {html.escape(addr_text(o))}</p>")
    with db() as con:
        con.execute("UPDATE orders SET email_sends=COALESCE(email_sends,0)+1, emailed_ts=COALESCE(?, emailed_ts) WHERE id=?", (now() if ok else None, o["id"]))
    return ok

def mark_paid(oid, payment_id):
    o, _ = get_order(oid)
    was_paid = bool(o and o["status"] == "paid")
    _mark_paid(oid, payment_id)
    if not was_paid and EMAIL_ON:
        send_download_email(oid)

def _mark_paid(oid, payment_id):
    with db() as con:
        con.execute("UPDATE orders SET status='paid', rzp_payment_id=?, paid_ts=COALESCE(paid_ts, ?) WHERE id=?",
                    (payment_id, now(), oid))

# ---------------- Razorpay ----------------
def rzp(method, path, **kw):
    r = requests.request(method, f"https://api.razorpay.com/v1{path}", auth=(KEY_ID, KEY_SECRET), timeout=15, **kw)
    if r.status_code >= 400:
        raise HTTPException(502, f"Payment gateway error ({r.status_code}). Please try again or WhatsApp +91 77740 66642.")
    return r.json()

def cf(method, path, **kw):
    r = requests.request(method, f"{CF_BASE}{path}", timeout=15, headers={
        "x-client-id": CF_ID, "x-client-secret": CF_SECRET, "x-api-version": CF_VERSION,
        "Content-Type": "application/json", "Accept": "application/json"}, **kw)
    if r.status_code >= 400:
        print(f"[cashfree] {method} {path} -> {r.status_code} {r.text[:300]}", flush=True)   # visible in Railway → Logs
        raise HTTPException(502, f"Payment gateway error ({r.status_code}). Please try again or WhatsApp +91 77740 66642.")
    return r.json()

def cf_payer(oid) -> str:
    """The real payer behind a Cashfree order (UPI ID, masked card or bank, + bank reference / UTR).
    Whatever name and mobile were typed in the form, this identifies who actually paid."""
    try:
        pays = cf("GET", f"/orders/{oid}/payments")
        p = next((x for x in pays if x.get("payment_status") == "SUCCESS"), None)
        if not p: return ""
        m = p.get("payment_method") or {}
        upi, card, nb = m.get("upi") or {}, m.get("card") or {}, m.get("netbanking") or {}
        how = (f"UPI {upi.get('upi_id')}" if upi.get("upi_id") else
               f"Card {card.get('card_network', '')} {card.get('card_number', '')}".strip() if card else
               f"Netbanking {nb.get('netbanking_bank_name', '')}".strip() if nb else p.get("payment_group", ""))
        return json.dumps({"how": how, "bank_ref": p.get("bank_reference", ""), "cf_payment_id": p.get("cf_payment_id", ""),
                           "time": p.get("payment_time", "")})
    except Exception as e:
        print(f"[cashfree] payer lookup failed for {oid}: {e}", flush=True)
        return ""

def cf_mark_paid(oid):
    mark_paid(oid, "cf:" + oid)
    payer = cf_payer(oid)
    if payer:
        with db() as con: con.execute("UPDATE orders SET payer=? WHERE id=?", (payer, oid))

def cf_confirm(oid, amount_paise) -> str:
    """Ask Cashfree for the order's real status. Returns 'PAID', 'ACTIVE', 'EXPIRED', ... ; checks the amount."""
    o = cf("GET", f"/orders/{oid}")
    if o.get("order_status") == "PAID" and round(float(o.get("order_amount", 0)) * 100) != amount_paise:
        raise HTTPException(400, "Payment does not match this order")
    return o.get("order_status", "")

def confirm_payment(payment_id, rzp_order_id, amount_paise):
    """Server-side check: payment belongs to this order, amount matches, captured (capture if only authorized)."""
    if MOCK: return True
    p = rzp("GET", f"/payments/{payment_id}")
    if p.get("order_id") != rzp_order_id or int(p.get("amount", 0)) != amount_paise:
        raise HTTPException(400, "Payment does not match this order")
    if p.get("status") == "authorized":
        p = rzp("POST", f"/payments/{payment_id}/capture", json={"amount": amount_paise, "currency": "INR"})
    if p.get("status") != "captured":
        raise HTTPException(402, "Payment not completed")
    return True

# ---------------- API ----------------
@app.get("/catalog")
def get_catalog():
    pr = pricing()
    o = pr.get("offer") or {}
    return {"prices": {k: pr[k] for k in ("AMO", "REAL", "BOTH")}, "regular": pr["regular"], "sibling_discount": pr["sibling_discount"],
            "sales_open": pr["sales_open"], "opens_at": pr.get("sales_open_from"),
            "offer": {"active": pr["offer_active"], "name": o.get("name", ""), "end": o.get("end"), "off_per_set": o.get("off_per_set", 0)},
            "max_children": pr["max_children"], "available": available(), "titles": EXAMS, "mock_mode": MOCK,
            "kids": {k: {"title": v["title"], "price": v["price"], "on_sale": v["on_sale"], "files": len(v["files"])} for k, v in kids_catalog().items()}}

@app.post("/order")
async def create_order(request: Request):
    body = await request.json()
    pr, avail = pricing(), available()
    if not pr["sales_open"] and not (ADMIN_KEY and hmac.compare_digest(str(body.get("preview_key", "")), ADMIN_KEY)):
        raise HTTPException(403, "Practice papers go on sale on 11 October 2026.")
    name   = str(body.get("parent_name", "")).strip()[:60]
    mobile = norm_mobile(body.get("mobile"))
    email  = str(body.get("email", "")).strip()[:120]
    kids   = body.get("children") or []
    errs = []
    if len(name) < 2: errs.append("Please enter the parent's name.")
    if not re.fullmatch(r"[6-9]\d{9}", mobile): errs.append("Please enter a valid 10-digit Indian mobile number.")
    if EMAIL_ON and not email: errs.append("Please enter your email address - the download link is sent there.")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): errs.append("Please check the email address.")
    if not body.get("consent"): errs.append("Please tick the parent/guardian consent box.")
    if not (1 <= len(kids) <= int(pr["max_children"])): errs.append(f"Add between 1 and {pr['max_children']} children.")
    children = []
    for i, k in enumerate(kids, 1):
        cn, cl, ch = str(k.get("name", "")).strip()[:60], k.get("class"), str(k.get("choice", "")).upper()
        try: cl = int(cl)
        except (TypeError, ValueError): cl = 0
        if len(cn) < 2: errs.append(f"Child {i}: please enter the child's name.")
        if ch not in CHOICES: errs.append(f"Child {i}: choose AMO, REAL or Both.")
        elif not (1 <= cl <= 11): errs.append(f"Child {i}: choose a class.")
        else:
            missing = [e for e in CHOICES[ch] if cl not in avail[e]]
            if missing: errs.append(f"Child {i}: {' & '.join(missing)} papers for Class {cl} are not on sale yet.")
        children.append({"name": cn, "class": cl, "choice": ch, "roll": str(k.get("roll", ""))[:20], "rank_key": None})
    if errs: raise HTTPException(422, " ".join(errs))

    amount = price_order(children, pr)
    seen = set()
    for c in children:                     # one-time ₹50 rank-holder discount, verified server-side
        m = rank_match(c["roll"], c["name"], mobile)
        if m["status"] == "ok" and m["key"] not in seen:
            seen.add(m["key"]); c["rank_key"] = m["key"]; amount -= m["off"]
    amount = max(amount, 1)
    oid = "UIQ-" + datetime.datetime.utcnow().strftime("%y%m%d") + "-" + secrets.token_hex(3).upper()
    session = None
    if MOCK:
        rzp_oid = "order_MOCK" + secrets.token_hex(5)
    elif PROVIDER == "cashfree":
        body_cf = {"order_id": oid, "order_amount": amount, "order_currency": "INR",
                   "customer_details": {"customer_id": "m" + mobile, "customer_phone": mobile, "customer_name": name,
                                        **({"customer_email": email} if email else {})},
                   "order_meta": {"return_url": f"{PUBLIC_URL}/return?uiq={oid}", "notify_url": f"{PUBLIC_URL}/cf-webhook"},
                   "order_note": f"Unlock IQ practice papers ({len(children)} child{'ren' if len(children) > 1 else ''})",
                   "order_tags": {"children": str(len(children))}}
        o = cf("POST", "/orders", json=body_cf)
        rzp_oid, session = o.get("cf_order_id", oid), o["payment_session_id"]
    else:
        o = rzp("POST", "/orders", json={"amount": amount * 100, "currency": "INR", "receipt": oid,
                                         "notes": {"uiq_order": oid, "mobile": mobile, "children": str(len(children))}})
        rzp_oid = o["id"]
    with db() as con:
        con.execute("INSERT INTO orders(id,rzp_order_id,rzp_payment_id,parent_name,mobile,email,amount,status,consent_ts,consent_version,created_ts,paid_ts,ip) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (oid, rzp_oid, None, name, mobile, email, amount * 100, "created", now(), CONSENT_VERSION, now(), None, ip_of(request)))
        con.executemany("INSERT INTO items(order_id,child_name,class_n,choice,rank_key) VALUES(?,?,?,?,?)",
                        [(oid, c["name"], c["class"], c["choice"], c["rank_key"]) for c in children])
    return {"order_id": oid, "rzp_order_id": rzp_oid, "amount": amount, "key_id": KEY_ID or "", "mock": MOCK,
            "provider": PROVIDER, "payment_session_id": session, "cf_mode": "sandbox" if CF_ENV == "sandbox" else "production",
            "prefill": {"name": name, "contact": mobile, "email": email}}

@app.post("/rank-check")
async def rank_check(request: Request):
    b = await request.json()
    if not _rank_rate_ok(ip_of(request)):
        raise HTTPException(429, "Too many checks - please wait a few minutes.")
    m = rank_match(b.get("roll", ""), b.get("name", ""), b.get("mobile", ""))
    return {"status": m["status"], "off": m["off"], "msg": m["msg"]}

@app.post("/verify")
async def verify(request: Request):
    b = await request.json()
    o, _ = get_order(b.get("order_id", ""))
    if not o: raise HTTPException(404, "Order not found")
    pid, roid, sig = b.get("razorpay_payment_id", ""), b.get("razorpay_order_id", ""), b.get("razorpay_signature", "")
    if PROVIDER not in ("razorpay", "mock"): raise HTTPException(400, "Not used with this payment gateway")
    if roid != o["rzp_order_id"]: raise HTTPException(400, "Order mismatch")
    if not MOCK:
        exp = hmac.new(KEY_SECRET.encode(), f"{roid}|{pid}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(exp, sig): raise HTTPException(400, "Payment signature invalid")
    else:
        pid = pid or "pay_MOCK" + secrets.token_hex(5)
    confirm_payment(pid, roid, o["amount"])
    mark_paid(o["id"], pid)
    return {"download_url": f"/d/{signer.dumps(o['id'])}"}

@app.post("/webhook")
async def webhook(request: Request):
    body = await request.body()
    if WH_SECRET:
        sig = request.headers.get("X-Razorpay-Signature", "")
        if not hmac.compare_digest(sig, hmac.new(WH_SECRET.encode(), body, hashlib.sha256).hexdigest()):
            raise HTTPException(400, "Bad webhook signature")
    evt = json.loads(body)
    if evt.get("event") in ("order.paid", "payment.captured"):
        pay = evt["payload"]["payment"]["entity"]
        with db() as con:
            o = con.execute("SELECT * FROM orders WHERE rzp_order_id=?", (pay.get("order_id"),)).fetchone()
        if o and int(pay.get("amount", 0)) == o["amount"]:
            mark_paid(o["id"], pay["id"])
            return {"ok": True, "order": o["id"], "download_url": f"/d/{signer.dumps(o['id'])}"}
    return {"ok": True, "ignored": evt.get("event")}

def token_kind(token):
    """('mail'|'page', order_id). Mail tokens are the ones that unlock files when email delivery is on."""
    for kind, s in (("mail", mail_signer), ("page", signer)):
        try: return kind, s.loads(token, max_age=LINK_DAYS * 86400)
        except SignatureExpired: raise HTTPException(410, "This download link has expired. Use 'Find my order' with your order ID and mobile number.")
        except BadSignature: continue
    raise HTTPException(403, "Invalid download link")

def order_from_token(token, need_mail=False):
    kind, oid = token_kind(token)
    if need_mail and EMAIL_ON and kind != "mail":
        raise HTTPException(403, "Please use the download link sent to your email.")
    return oid

@app.get("/f/{token}/{item_id}/{exam}")
def file(token: str, item_id: int, exam: str, request: Request):
    oid, exam = order_from_token(token, need_mail=True), exam.upper()
    o, items = get_order(oid)
    if not o: raise HTTPException(404, "Order not found")
    if o["status"] != "paid": raise HTTPException(402, "Payment not completed yet")
    it = next((i for i in items if i["id"] == item_id), None)
    if it and is_kids(it): return kids_file(oid, o, it, exam, request)
    if it and is_print(it): raise HTTPException(404, "Printed books are shipped, not downloaded")
    if not it or exam not in CHOICES[it["choice"]]: raise HTTPException(404, "File not part of this order")
    fn = catalog().get((exam, it["class_n"]))
    if not fn: raise HTTPException(404, "This paper set is being updated. WhatsApp +91 77740 66642 and we'll send it.")
    with db() as con:
        n = con.execute("SELECT COUNT(*) FROM downloads WHERE item_id=? AND exam=?", (item_id, exam)).fetchone()[0]
    if n >= MAX_DL: raise HTTPException(429, f"Download limit reached ({MAX_DL}). WhatsApp +91 77740 66642 with order {oid}.")
    master = master_bytes(os.path.join(PAPERS_DIR, fn), FLAT_DIR)
    pdf = personalize(master, {"name": it["child_name"], "mobile": o["mobile"], "class_n": it["class_n"],
                               "order_id": oid, "paper_code": EXAMS[exam].replace(" (5 full papers)", ""), "email": o["email"] or ""}, allow_print=ALLOW_PRINT)
    with db() as con:
        con.execute("INSERT INTO downloads(order_id,item_id,exam,ts,ip) VALUES(?,?,?,?,?)", (oid, item_id, exam, now(), ip_of(request)))
    safe = re.sub(r"[^A-Za-z0-9]+", "_", it["child_name"]).strip("_") or "Student"
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{exam}_Class-{it["class_n"]}_{safe}.pdf"', "Cache-Control": "no-store"})

def kids_file(oid, o, it, exam, request):
    """exam = 'K<n>': the n-th PDF of the product. Footer-only stamp (no diagonal), password = mobile."""
    prod = kids_catalog().get(it["choice"][2:])
    m = re.fullmatch(r"K(\d+)", exam)
    if not prod or not m or int(m.group(1)) >= len(prod["files"]): raise HTTPException(404, "File not part of this order")
    title, path = prod["files"][int(m.group(1))]
    with db() as con:
        n = con.execute("SELECT COUNT(*) FROM downloads WHERE item_id=? AND exam=?", (it["id"], exam)).fetchone()[0]
    if n >= kids_max_dl(): raise HTTPException(429, f"Download limit reached ({kids_max_dl()}). WhatsApp +91 77740 66642 with order {oid}.")
    pdf = personalize(master_bytes(path, FLAT_DIR), {"name": o["parent_name"], "mobile": o["mobile"], "class_n": "", "order_id": oid,
                      "paper_code": f"Unlock IQ Kids - {title}", "email": o["email"] or ""}, allow_print=True, kids=True)
    with db() as con:
        con.execute("INSERT INTO downloads(order_id,item_id,exam,ts,ip) VALUES(?,?,?,?,?)", (oid, it["id"], exam, now(), ip_of(request)))
    safe = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_") or "Unlock_IQ_Kids"
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{safe}.pdf"', "Cache-Control": "no-store"})

@app.on_event("startup")
def _warm_flattened():
    # Only practice-paper masters are pre-flattened. Kids ebooks (28 files, ~400 pages) are flattened on their
    # first download and cached, so start-up stays light and the site answers at once after every deploy.
    warm_flat([os.path.join(PAPERS_DIR, fn) for fn in catalog().values()], FLAT_DIR)

@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return RedirectResponse("https://www.unlockiqinstitute.com/favicon.ico", status_code=301)

@app.get("/health")
def health():
    return {"ok": True, "provider": PROVIDER, "mock_mode": MOCK, "cashfree_env": CF_ENV if PROVIDER == "cashfree" else None, "key_type": ("test" if CF_ENV == "sandbox" else "live") if PROVIDER == "cashfree" else None, "allow_print": ALLOW_PRINT, "copy_protection": "flattened pages" if FLATTEN else "permission lock only", "email_delivery": EMAIL_ON, "available": available(),
            "prices": {k: pricing()[k] for k in ("AMO", "REAL", "BOTH")}, "legacy_papers": list(LEGACY)}

# ---------------- pages ----------------
CSS = """
.rankmsg{font-size:.9rem;margin:8px 0 0}.rankmsg.ok{color:#0F766E;font-weight:700}.rankmsg.bad{color:#B42318;font-weight:600;background:#FEF3F2;border:1px solid #FECDCA;border-radius:10px;padding:8px 10px;animation:rflash 1s ease 2}@keyframes rflash{50%{background:#FDD}}.dispatch{background:#ECFDF3;border:2px solid #12B76A;color:#05603A;border-radius:14px;padding:14px 16px;margin:0 0 16px;font-weight:700;font-size:1.05rem}.xsell{display:block;text-decoration:none;background:linear-gradient(135deg,#6D049E,#C2410C);color:#fff;border-radius:16px;padding:16px 18px;margin:0 0 16px;box-shadow:0 6px 18px rgba(109,4,158,.25)}.xsell b{display:block;font-size:1.15rem;margin-bottom:4px}.xsell span{display:block;opacity:.95;font-size:.95rem}.xsell em{display:inline-block;margin-top:10px;background:#FFD166;color:#3B0764;font-style:normal;font-weight:800;padding:8px 16px;border-radius:999px}.xsell:hover{filter:brightness(1.07)}.okmsg{background:#E6F4F1;border:1px solid #0F766E;color:#0F766E;border-radius:12px;padding:10px 14px;margin:0 0 14px;font-weight:600}
:root{--coral:#FF6B35;--coral-d:#E04E1B;--teal:#0F766E;--sun:#FFC53D;--cream:#FFFBF5;--ink:#1F2328;--ink2:#4B525C;--line:#EADFD3}
*{box-sizing:border-box}body{margin:0;background:var(--cream);color:var(--ink);font:16px/1.55 "DM Sans",system-ui,sans-serif}
.top{background:#fff;border-bottom:1px solid var(--line);padding:12px 16px}.top a{color:var(--ink);text-decoration:none;font-weight:700}
.wrap{max-width:720px;margin:0 auto;padding:24px 16px 60px}h1{font-family:Fraunces,Georgia,serif;font-size:1.9rem;line-height:1.2;margin:.2em 0 .3em}
h2{font-family:Fraunces,Georgia,serif;font-size:1.2rem;margin:0 0 .6em}.lead{color:var(--ink2);margin:0 0 1.2em}
.card{background:#fff;border:1px solid var(--line);border-radius:16px;padding:18px;margin:0 0 16px}
label{display:block;font-weight:600;font-size:.92rem;margin:0 0 4px}input,select,textarea{width:100%;font:inherit;padding:11px 12px;border:1.5px solid #A78BDA;border-radius:10px;background:#fff}input:focus,select:focus,textarea:focus{outline:none;border-color:#6D049E;box-shadow:0 0 0 3px rgba(109,4,158,.15)}input[type=checkbox],input[type=radio]{width:auto;box-shadow:none}.bgroup{border:2px solid var(--bc);border-radius:14px;padding:12px 14px 4px;margin:0 0 14px}.bgroup h3{margin:0 0 10px;color:var(--bc);font-size:1rem}.bgroup.soon{border-style:dashed;padding-bottom:12px}
input:focus,select:focus{outline:2px solid var(--coral);border-color:var(--coral)}.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}.row>div{margin-bottom:12px}
@media(max-width:560px){.row{grid-template-columns:1fr}}.seg{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.seg label{margin:0;border:1.5px solid #D8CDBF;border-radius:12px;padding:10px 8px;text-align:center;cursor:pointer;font-weight:600;font-size:.9rem}
.seg input{display:none}.seg label:has(input:checked){border-color:var(--coral);background:#FFF1EA}.seg small{display:block;font-weight:500;color:var(--ink2)}
.seg label.off{opacity:.4;cursor:not-allowed}.child-h{display:flex;justify-content:space-between;align-items:center}
.x{background:none;border:0;color:var(--coral-d);font-family:inherit;font-weight:600;font-size:.9rem;cursor:pointer}
.btn{display:inline-block;border:0;border-radius:12px;padding:14px 22px;font-family:inherit;font-weight:700;font-size:1rem;cursor:pointer;text-decoration:none;text-align:center}
.btn-p{background:#C2410C;color:#fff}.btn-p:hover{background:#A93A0C}.btn-o{background:#fff;color:var(--teal);border:1.5px solid var(--teal)}
.total{display:flex;justify-content:space-between;align-items:center;font-size:1.15rem;font-weight:700;margin:6px 0 14px}
.check{display:flex;gap:10px;align-items:flex-start;font-weight:500;font-size:.92rem}.check input{width:auto;margin-top:4px}
.err{background:#FDECEC;color:#8A1C1C;border-radius:10px;padding:10px 12px;margin:0 0 12px;display:none}
.note{font-size:.88rem;color:var(--ink2)}.file{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px 0;border-top:1px solid var(--line)}.file .btn{flex:none;padding:12px 18px}
.file:first-of-type{border-top:0}.pill{display:inline-block;background:#E6F4F2;color:var(--teal);border-radius:999px;padding:2px 10px;font-size:.8rem;font-weight:700}
.warn{color:#B42318;font-weight:700;font-size:.92rem;margin:12px 0 0;padding:10px 12px;background:#FEF3F2;border:1px solid #FECDCA;border-radius:10px}
.kitem{display:flex;gap:12px;align-items:center;padding:12px 0;border-top:1px solid var(--line);margin:0;cursor:pointer}.kitem:first-of-type{border-top:0}
.kitem input{width:auto}.kth{width:58px;height:58px;object-fit:cover;border-radius:10px;border:1px solid var(--line);flex:none;background:#fff}.vgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px;margin-top:10px}
.vcell{display:flex;flex-direction:column;align-items:flex-start;gap:2px;border:1.5px solid #D8CDBF;border-radius:10px;padding:8px 10px;margin:0;cursor:pointer;font-weight:600;font-size:.9rem}
.vcell:has(input:checked){border-color:var(--coral);background:#FFF1EA}.vcell input{width:auto;margin:0 0 2px}.vcell small{font-weight:500;color:var(--ink2)}.kitem span{flex:1}.kitem small{display:block;font-weight:500;color:var(--ink2)}.kitem .kp{white-space:nowrap}.kitem.off{opacity:.55;cursor:not-allowed}.kitem .kc{font-size:.8rem;margin-top:2px}
.mock{background:var(--sun);padding:8px 12px;border-radius:10px;font-size:.88rem;margin-bottom:14px}
"""

def shell(title, body, extra_head="", back=None):
    back = back or (f"{SITE_URL}/books/practice-papers/", "Practice papers")
    return f"""<!doctype html><html lang="en-IN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} | Unlock IQ</title><meta name="robots" content="noindex"><link rel="icon" href="https://www.unlockiqinstitute.com/favicon.ico" sizes="any"><link rel="icon" type="image/png" sizes="32x32" href="https://www.unlockiqinstitute.com/favicon-32.png"><link rel="apple-touch-icon" href="https://www.unlockiqinstitute.com/apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,700&family=DM+Sans:wght@400;500;700&display=swap" rel="stylesheet">
<style>{CSS}</style>{extra_head}</head><body><div class="top"><a href="{back[0]}">← Unlock IQ · {back[1]}</a></div>
<div class="wrap">{body}</div></body></html>"""

BUY_JS = r"""
const $=s=>document.querySelector(s), kidsBox=$('#kids'); let CAT=null, n=0;
const qs=new URLSearchParams(location.search);
function choiceHTML(i,pre){return ['AMO','REAL','BOTH'].map(c=>`<label data-c="${c}"><input type="radio" name="choice${i}" value="${c}" ${c==pre?'checked':''}>${c=='BOTH'?'Both':c}<small>₹${CAT.prices[c]}</small></label>`).join('')}
function addKid(preExam,preClass){ if(document.querySelectorAll('.kid').length>=CAT.max_children) return; n++; const i=n;
  const d=document.createElement('div'); d.className='card kid'; d.dataset.i=i;
  d.innerHTML=`<div class="child-h"><h2>Child <span class="num"></span></h2><button type="button" class="x" onclick="rmKid(${i})">Remove</button></div>
  <div class="row"><div><label>Child's full name (printed on every page)</label><input name="cname${i}" maxlength="60" autocomplete="off" required></div>
  <div><label>Class</label><select name="class${i}"><option value="">Select class</option>${[...Array(11)].map((_,k)=>`<option value="${k+1}" ${preClass==k+1?'selected':''}>Class ${k+1}</option>`).join('')}</select></div></div>
  <label>Practice paper set <span class="note">(each set = 5 full papers with answer keys &amp; solutions)</span></label><div class="seg">${choiceHTML(i,preExam||'AMO')}</div>
  <label style="margin-top:12px">AMO 2025-26 rank holder? <span class="note">(top 25 in class — enter the roll number for a one-time ₹50 off)</span></label><input name="roll${i}" maxlength="20" autocomplete="off" placeholder="Roll number, e.g. RIA_123 (optional)">
  <div class="rankmsg" data-i="${i}"></div>`;
  kidsBox.appendChild(d); d.addEventListener('change',refresh);
  d.querySelector(`[name=roll${i}]`).addEventListener('input',()=>rankCheckSoon(i)); d.querySelector(`[name=cname${i}]`).addEventListener('input',()=>rankCheckSoon(i)); refresh(); }
const RANK={}, RT={};
function rankCheckSoon(i){ clearTimeout(RT[i]); RT[i]=setTimeout(()=>rankCheck(i),600); }
function rankAll(){ document.querySelectorAll('.kid').forEach(k=>rankCheckSoon(k.dataset.i)); }
async function rankCheck(i){ const k=document.querySelector(`.kid[data-i="${i}"]`); if(!k) return;
  const roll=k.querySelector(`[name=roll${i}]`).value.trim(), name=k.querySelector(`[name=cname${i}]`).value.trim(), mob=$('#mobile').value, box=k.querySelector('.rankmsg');
  if(!roll && mob.replace(/\D/g,'').length<10){ RANK[i]=null; box.className='rankmsg'; box.textContent=''; refresh(); return; }
  try{ const r=await fetch('/rank-check',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({roll,name,mobile:mob})}); const j=await r.json();
    RANK[i]=j; box.className='rankmsg'+(j.status==='ok'?' ok':(j.msg?' bad':'')); box.textContent=j.msg||(r.ok?'':j.detail||''); }catch(e){ RANK[i]=null; }
  refresh(); }
function rmKid(i){ const k=document.querySelector(`.kid[data-i="${i}"]`); if(k&&document.querySelectorAll('.kid').length>1){k.remove(); refresh();} }
function kids(){ return [...document.querySelectorAll('.kid')].map(k=>{const i=k.dataset.i;return{name:k.querySelector(`[name=cname${i}]`).value.trim(),
  class:+k.querySelector(`[name=class${i}]`).value,choice:(k.querySelector(`[name=choice${i}]:checked`)||{}).value,roll:k.querySelector(`[name=roll${i}]`).value.trim(),i:i}})}
function refresh(){ const ks=document.querySelectorAll('.kid');
  ks.forEach((k,j)=>{k.querySelector('.num').textContent=ks.length>1?j+1:''; k.querySelector('.x').style.display=ks.length>1?'':'none';
    const cl=+k.querySelector('select').value; k.querySelectorAll('.seg label').forEach(l=>{const c=l.dataset.c, need=c=='BOTH'?['AMO','REAL']:[c];
      const ok=!cl||need.every(e=>CAT.available[e].includes(cl)); l.classList.toggle('off',!ok); l.querySelector('input').disabled=!ok;
      if(!ok&&l.querySelector('input').checked) l.querySelector('input').checked=false;});});
  const list=kids(); let t=list.reduce((s,k)=>s+(k.choice?CAT.prices[k.choice]:0),0); t-=CAT.sibling_discount*Math.max(0,list.length-1);
  t-=list.reduce((s,k)=>s+(k.choice&&RANK[k.i]&&RANK[k.i].status==='ok'?RANK[k.i].off:0),0);
  $('#total').textContent='₹'+Math.max(t,0); $('#add').style.display=ks.length>=CAT.max_children?'none':''; }
function err(m){const e=$('#err'); e.textContent=m; e.style.display=m?'block':'none'; if(m) e.scrollIntoView({behavior:'smooth',block:'center'});}
async function pay(ev){ ev.preventDefault(); err(''); const btn=$('#paybtn'); btn.disabled=true; btn.textContent='Please wait…';
  const body={preview_key:qs.get('key')||'', parent_name:$('#pname').value, mobile:$('#mobile').value, email:$('#email').value, consent:$('#consent').checked, children:kids()};
  try{ const r=await fetch('/order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); const j=await r.json();
    if(!r.ok) throw new Error(j.detail||'Could not create the order');
    const done=async(resp)=>{ const v=await fetch('/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({order_id:j.order_id,...resp})});
      const vj=await v.json(); if(!v.ok) throw new Error(vj.detail||'Payment could not be verified'); location.href=vj.download_url; };
    if(j.mock){ await done({razorpay_order_id:j.rzp_order_id, razorpay_payment_id:'', razorpay_signature:'mock'}); return; }
    if(j.provider==='cashfree'){ Cashfree({mode:j.cf_mode}).checkout({paymentSessionId:j.payment_session_id, redirectTarget:'_self'}); return; }
    const rz=new Razorpay({key:j.key_id, order_id:j.rzp_order_id, amount:j.amount*100, currency:'INR', name:'Unlock IQ Institute',
      description:'Practice papers · '+j.order_id, prefill:j.prefill, theme:{color:'#FF6B35'}, notes:{uiq_order:j.order_id},
      handler:r=>done(r).catch(e=>err(e.message+' — your order ID is '+j.order_id+'. WhatsApp +91 77740 66642.')),
      modal:{ondismiss:()=>{btn.disabled=false;btn.textContent='Pay securely';}}});
    rz.on('payment.failed',r=>err('Payment failed: '+(r.error&&r.error.description||'please try again')+'. No money has been taken.')); rz.open();
  }catch(e){ err(e.message); btn.disabled=false; btn.textContent='Pay securely'; } }
fetch('/catalog').then(r=>r.json()).then(c=>{CAT=c; {const m=$('#mobile'); if(m) m.addEventListener('input',rankAll);} if(c.mock_mode) $('#mock').style.display='block';
  if(c.offer&&c.offer.active){const o=$('#offer'); o.innerHTML='<b>'+c.offer.name+':</b> ₹'+c.offer.off_per_set+' off every set — AMO ₹'+c.prices.AMO+' <s>₹'+c.regular.AMO+'</s> · REAL ₹'+c.prices.REAL+' <s>₹'+c.regular.REAL+'</s> · Both ₹'+c.prices.BOTH+' <s>₹'+c.regular.BOTH+'</s>. Offer ends 20 October.'; o.style.display='block';}
  if(!c.sales_open && !qs.get('key')){ $('form').style.display='none'; $('#closed').style.display='block'; }
  addKid((qs.get('exam')||'AMO').toUpperCase(), +qs.get('class')||0); });
"""

GATEWAY_NAME = {"cashfree": "Cashfree Payments", "razorpay": "Razorpay"}.get(PROVIDER, "our payment partner")
GATEWAY_JS = {"cashfree": '<script src="https://sdk.cashfree.com/js/v3/cashfree.js"></script>',
              "razorpay": '<script src="https://checkout.razorpay.com/v1/checkout.js"></script>'}.get(PROVIDER, "")

@app.get("/buy", response_class=HTMLResponse)
def buy():
    pr = pricing()
    body = f"""<h1>Buy practice papers</h1>
<p class="lead">A full set of practice papers for your child's class, as one personalised PDF. Pay once, download instantly. Buying for more than one child? Add them to the same order.</p>
<div id="mock" class="mock" style="display:none"><b>Test mode</b> — no real payment is taken.</div>
<div id="offer" class="okmsg" style="display:none"></div>
<div id="closed" class="card" style="display:none"><h2>Opens on 11 October 2026</h2><p>Practice papers go on sale on <b>11 October 2026</b>, with a launch offer of ₹50 off every set till 20 October. <a href="https://whatsapp.com/channel/0029VaKrLF2KLaHmQMpyef28">Follow our WhatsApp channel</a> to be reminded.</p></div>
<form onsubmit="pay(event)" novalidate>
<div class="card"><h2>Parent / guardian</h2>
<div class="row"><div><label for="pname">Your name</label><input id="pname" maxlength="60" autocomplete="name" required></div>
<div><label for="mobile">Mobile number <span class="note">(password to open the PDFs)</span></label><input id="mobile" inputmode="numeric" maxlength="14" autocomplete="tel" placeholder="10-digit mobile" required></div></div>
<div><label for="email">Email {'<span class="note">(your download link is sent here)</span>' if EMAIL_ON else '<span class="note">(optional — for your receipt)</span>'}</label><input id="email" type="email" maxlength="120" autocomplete="email" {'required' if EMAIL_ON else ''}></div></div>
<div id="kids"></div>
<button type="button" id="add" class="btn btn-o" style="width:100%;margin-bottom:16px" onclick="addKid('AMO',0)">+ Add another child</button>
<div class="card"><div class="total"><span>Total <span class="note">(incl. GST)</span></span><span id="total">₹0</span></div>
<label class="check"><input type="checkbox" id="consent"><span>I am the parent/guardian and agree to the <a href="{SITE_URL}/legal/childrens-privacy-notice/" target="_blank">children's privacy notice</a> and <a href="{SITE_URL}/legal/terms/" target="_blank">terms</a>. Each PDF is licensed for my child's personal use only. I understand that all sales are final (<a href="{SITE_URL}/legal/refund-policy/" target="_blank">no-refund policy</a>).</span></label>
<div id="err" class="err" role="alert"></div>
<button id="paybtn" class="btn btn-p" style="width:100%;margin-top:14px">Pay securely</button>
<p class="note" style="margin:10px 0 0">UPI, cards, net banking · secure checkout by {GATEWAY_NAME} · Both = AMO + REAL for ₹{pr['BOTH']}</p></div></form>
<p class="note">Already paid and lost the link? <a href="/find">Find my order</a>.</p>
{GATEWAY_JS}<script>{BUY_JS}</script>"""
    return shell("Buy practice papers", body)

# ---------------- Unlock IQ Kids: order form + order ----------------
@app.post("/kids/order")
async def kids_order(request: Request):
    body = await request.json()
    kc = kids_catalog()
    name, mobile = str(body.get("parent_name", "")).strip()[:60], norm_mobile(body.get("mobile"))
    email = str(body.get("email", "")).strip()[:120]
    picks = [str(x) for x in (body.get("items") or [])][:10]
    errs = []
    if len(name) < 2: errs.append("Please enter your name.")
    if not re.fullmatch(r"[6-9]\d{9}", mobile): errs.append("Please enter a valid 10-digit Indian mobile number.")
    if EMAIL_ON and not email: errs.append("Please enter your email address - the download link is sent there.")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): errs.append("Please check the email address.")
    if not body.get("consent"): errs.append("Please tick the consent box.")
    picks = list(dict.fromkeys(p for p in picks if p in kc))
    if not picks: errs.append("Please choose at least one ebook.")
    if any(not kc[p]["on_sale"] for p in picks): errs.append("One of the chosen ebooks is not on sale yet.")
    cfgp = kids_cfg().get("products") or {}
    for a in picks:            # a bigger pack already contains a smaller one (shared folders) -> don't charge twice
        for b in picks:
            fa, fb = set(cfgp.get(a, {}).get("folders", [])), set(cfgp.get(b, {}).get("folders", []))
            if a != b and fb and fb <= fa:
                errs.append(f"{kc[a]['title']} already includes {kc[b]['title']}.")
    if errs: raise HTTPException(422, " ".join(errs))
    amount = int(sum(kc[p]["price"] for p in picks))
    oid = "UIQ-" + datetime.datetime.utcnow().strftime("%y%m%d") + "-" + secrets.token_hex(3).upper()
    session = None
    if MOCK:
        rzp_oid = "order_MOCK" + secrets.token_hex(5)
    elif PROVIDER == "cashfree":
        o = cf("POST", "/orders", json={"order_id": oid, "order_amount": amount, "order_currency": "INR",
               "customer_details": {"customer_id": "m" + mobile, "customer_phone": mobile, "customer_name": name, **({"customer_email": email} if email else {})},
               "order_meta": {"return_url": f"{PUBLIC_URL}/return?uiq={oid}", "notify_url": f"{PUBLIC_URL}/cf-webhook"},
               "order_note": "Unlock IQ Kids ebooks: " + ", ".join(picks)[:180]})
        rzp_oid, session = o.get("cf_order_id", oid), o["payment_session_id"]
    else:
        rzp_oid = rzp("POST", "/orders", json={"amount": amount * 100, "currency": "INR", "receipt": oid, "notes": {"uiq_order": oid, "mobile": mobile, "kids": ",".join(picks)[:200]}})["id"]
    with db() as con:
        con.execute("INSERT INTO orders(id,rzp_order_id,rzp_payment_id,parent_name,mobile,email,amount,status,consent_ts,consent_version,created_ts,paid_ts,ip) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (oid, rzp_oid, None, name, mobile, email, amount * 100, "created", now(), "terms+privacy (kids ebooks)", now(), None, ip_of(request)))
        con.executemany("INSERT INTO items(order_id,child_name,class_n,choice) VALUES(?,?,?,?)", [(oid, kc[p]["title"], 0, "K:" + p) for p in picks])
    return {"order_id": oid, "rzp_order_id": rzp_oid, "amount": amount, "key_id": KEY_ID or "", "mock": MOCK, "provider": PROVIDER,
            "payment_session_id": session, "cf_mode": "sandbox" if CF_ENV == "sandbox" else "production", "prefill": {"name": name, "contact": mobile, "email": email}}

KIDS_JS = r"""
const $=s=>document.querySelector(s), qs=new URLSearchParams(location.search);
function picks(){return [...document.querySelectorAll('input[name=item]:checked')].map(x=>x.value)}
function refresh(){ const t=[...document.querySelectorAll('input[name=item]:checked')].reduce((s,x)=>s+(+x.dataset.price),0); $('#total').textContent='₹'+t;
  const all=[...document.querySelectorAll('input[name=item]')], f=x=>(x.dataset.folders||'').split(',').filter(Boolean);
  all.forEach(x=>{ const inside=all.some(y=>y!==x&&y.checked&&f(x).length&&f(x).every(z=>f(y).includes(z)));
    if(inside){x.checked=false;x.disabled=true;x.closest('label').classList.add('off')} else if(!x.dataset.soon){x.disabled=false;x.closest('label').classList.remove('off')} });
  const t2=all.filter(x=>x.checked).reduce((s,x)=>s+(+x.dataset.price),0); $('#total').textContent='₹'+t2; }
function err(m){const e=$('#err'); e.textContent=m; e.style.display=m?'block':'none'; if(m) e.scrollIntoView({behavior:'smooth',block:'center'});}
async function pay(ev){ ev.preventDefault(); err(''); const btn=$('#paybtn'); btn.disabled=true; btn.textContent='Please wait…';
  const body={parent_name:$('#pname').value, mobile:$('#mobile').value, email:$('#email').value, consent:$('#consent').checked, items:picks()};
  try{ const r=await fetch('/kids/order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}); const j=await r.json();
    if(!r.ok) throw new Error(j.detail||'Could not create the order');
    const done=async(resp)=>{ const v=await fetch('/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({order_id:j.order_id,...resp})});
      const vj=await v.json(); if(!v.ok) throw new Error(vj.detail||'Payment could not be verified'); location.href=vj.download_url; };
    if(j.mock){ await done({razorpay_order_id:j.rzp_order_id, razorpay_payment_id:'', razorpay_signature:'mock'}); return; }
    if(j.provider==='cashfree'){ Cashfree({mode:j.cf_mode}).checkout({paymentSessionId:j.payment_session_id, redirectTarget:'_self'}); return; }
    const rz=new Razorpay({key:j.key_id, order_id:j.rzp_order_id, amount:j.amount*100, currency:'INR', name:'Unlock IQ Institute',
      description:'Unlock IQ Kids ebooks · '+j.order_id, prefill:j.prefill, theme:{color:'#0F766E'}, notes:{uiq_order:j.order_id},
      handler:r=>done(r).catch(e=>err(e.message+' — your order ID is '+j.order_id+'. WhatsApp +91 77740 66642.')),
      modal:{ondismiss:()=>{btn.disabled=false;btn.textContent='Pay securely';}}});
    rz.on('payment.failed',r=>err('Payment failed: '+(r.error&&r.error.description||'please try again')+'. No money has been taken.')); rz.open();
  }catch(e){ err(e.message); btn.disabled=false; btn.textContent='Pay securely'; } }
document.querySelectorAll('input[name=item]').forEach(x=>{ if((x.value===qs.get('item')||(qs.get('item')&&x.value.startsWith(qs.get('item')+':')&&false))&&!x.disabled) x.checked=true; x.addEventListener('change',refresh)}); refresh();
"""

@app.get("/kids", response_class=HTMLResponse)
def kids_page():
    kc = kids_catalog()
    rows = ""
    for slug, p in kc.items():
        inkg = ' data-folders="' + html.escape(",".join((kids_cfg().get("products") or {}).get(slug, {}).get("folders", []))) + '"'
        _t = (kids_cfg().get("products") or {}).get(slug, {}).get("thumb")
        th = f'<img class="kth" src="{SITE_URL}/assets/img/web/{html.escape(_t)}-sm.webp" alt="" loading="lazy" width="58" height="58">' if _t else ""
        if p["on_sale"]:
            rows += (f'<label class="kitem"><input type="checkbox" name="item" value="{slug}" data-price="{int(p["price"])}"{inkg}>{th}'
                     f'<span><b>{html.escape(p["title"])}</b><small>{html.escape(p["blurb"])}</small>' + (f'<small class="kc">({html.escape(p["contents"])})</small>' if p["contents"] else "") + f'</span><b class="kp">₹{int(p["price"])}' + (f' <s class="note">₹{int(p["regular"])}</s>' if p.get("regular") and p["regular"] != p["price"] else "") + '</b></label>')
        else:
            rows += (f'<label class="kitem off"><input type="checkbox" name="item" value="{slug}" data-price="0" data-soon="1" disabled{inkg}>{th}'
                     f'<span><b>{html.escape(p["title"])}</b><small>{html.escape(p["blurb"])}</small>' + (f'<small class="kc">({html.escape(p["contents"])})</small>' if p["contents"] else "") + f'</span><span class="note">{html.escape(p["opens_label"] or "Coming soon")}</span></label>')
    any_on = any(p["on_sale"] for p in kc.values())
    _s = kids_sale()
    sale_html = (f'<div class="okmsg">🪔 <b>{html.escape(_s.get("name", "Sale"))}: up to 50% off</b> every ebook — sale prices shown below, till {html.escape(_s.get("end_label", ""))}.</div>') if _s else ""
    body = f"""<h1>Unlock IQ Kids ebooks</h1>
<p class="lead">Printable activity books for little learners. Pay once and the download link reaches your email in seconds. Print at home as often as you need for your own family.</p>
<div id="mock" class="mock" style="display:{'block' if MOCK else 'none'}"><b>Test mode</b> — no real payment is taken.</div>{sale_html}
<form onsubmit="pay(event)" novalidate>
<div class="card"><h2>Choose your ebooks</h2>{rows}</div>
<div class="card"><h2>Your details</h2>
<div class="row"><div><label for="pname">Your name</label><input id="pname" maxlength="60" autocomplete="name" required></div>
<div><label for="mobile">Mobile number <span class="note">(password to open the PDFs)</span></label><input id="mobile" inputmode="numeric" maxlength="14" autocomplete="tel" placeholder="10-digit mobile" required></div></div>
<div><label for="email">Email <span class="note">(your download link is sent here)</span></label><input id="email" type="email" maxlength="120" autocomplete="email" required></div></div>
<div class="card"><div class="total"><span>Total <span class="note">(incl. GST)</span></span><span id="total">₹0</span></div>
<label class="check"><input type="checkbox" id="consent"><span>I agree to the <a href="{SITE_URL}/legal/terms/" target="_blank">terms</a> and <a href="{SITE_URL}/legal/privacy-policy/" target="_blank">privacy policy</a>. The ebooks are licensed for my family's personal use only, with my name and order ID printed on every page. I understand that all sales are final (<a href="{SITE_URL}/legal/refund-policy/" target="_blank">no-refund policy</a>).</span></label>
<div id="err" class="err" role="alert"></div>
<button id="paybtn" class="btn btn-p" style="width:100%;margin-top:14px" {'' if any_on else 'disabled'}>{'Pay securely' if any_on else 'Opening soon'}</button>
<p class="note" style="margin:10px 0 0">UPI, cards, net banking · secure checkout by {GATEWAY_NAME}</p></div></form>
<p class="note">Already paid and lost the link? <a href="/find">Find my order</a>.</p>
{GATEWAY_JS}<script>{KIDS_JS}</script>"""
    return shell("Unlock IQ Kids ebooks", body, back=(f"{SITE_URL}/books/#digital", "Books"))

# ---------------- Printed books: page + order ----------------
STATES = ["Andaman & Nicobar Islands", "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chandigarh", "Chhattisgarh", "Dadra & Nagar Haveli and Daman & Diu",
          "Delhi", "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jammu & Kashmir", "Jharkhand", "Karnataka", "Kerala", "Ladakh", "Lakshadweep", "Madhya Pradesh",
          "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Puducherry", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
          "Uttar Pradesh", "Uttarakhand", "West Bengal"]

@app.post("/print/order")
async def print_order(request: Request):
    body = await request.json(); pp = print_prices()
    if not pp["open"] and not (ADMIN_KEY and hmac.compare_digest(str(body.get("preview_key", "")), ADMIN_KEY)):
        raise HTTPException(403, "Orders open on " + (print_cfg().get("opens_label") or "the launch date") + ".")
    name, mobile = str(body.get("parent_name", "")).strip()[:60], norm_mobile(body.get("mobile"))
    email = str(body.get("email", "")).strip()[:120]
    a = {k: str(body.get(k, "")).strip()[:120] for k in ("line1", "line2", "city", "state", "pin")}
    picks = list(dict.fromkeys(str(x) for x in (body.get("items") or []) if str(x) in pp["products"]))
    errs = []
    if len(name) < 2: errs.append("Please enter your name.")
    if not re.fullmatch(r"[6-9]\d{9}", mobile): errs.append("Please enter a valid 10-digit Indian mobile number.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): errs.append("Please enter a valid email address.")
    if len(a["line1"]) < 5 or len(a["city"]) < 2: errs.append("Please enter the full delivery address.")
    if a["state"] not in STATES: errs.append("Please choose the state.")
    if not re.fullmatch(r"[1-9]\d{5}", a["pin"]): errs.append("Please enter a valid 6-digit PIN code.")
    if not picks: errs.append("Please choose at least one book.")
    if not body.get("consent"): errs.append("Please tick the consent box.")
    if errs: raise HTTPException(422, " ".join(errs))
    amount = price_print(picks, pp)
    oid = "UIQ-" + datetime.datetime.utcnow().strftime("%y%m%d") + "-" + secrets.token_hex(3).upper()
    session = None
    if MOCK: rzp_oid = "order_MOCK" + secrets.token_hex(5)
    elif PROVIDER == "cashfree":
        o = cf("POST", "/orders", json={"order_id": oid, "order_amount": amount, "order_currency": "INR",
               "customer_details": {"customer_id": "m" + mobile, "customer_phone": mobile, "customer_name": name, "customer_email": email},
               "order_meta": {"return_url": f"{PUBLIC_URL}/return?uiq={oid}", "notify_url": f"{PUBLIC_URL}/cf-webhook"},
               "order_note": "Printed books: " + ", ".join(picks)})
        rzp_oid, session = o.get("cf_order_id", oid), o["payment_session_id"]
    else:
        rzp_oid = rzp("POST", "/orders", json={"amount": amount * 100, "currency": "INR", "receipt": oid, "notes": {"uiq_order": oid, "mobile": mobile, "print": ",".join(picks)}})["id"]
    with db() as con:
        con.execute("INSERT INTO orders(id,rzp_order_id,rzp_payment_id,parent_name,mobile,email,amount,status,consent_ts,consent_version,created_ts,paid_ts,ip,address) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (oid, rzp_oid, None, name, mobile, email, amount * 100, "created", now(), "terms+privacy (printed books)", now(), None, ip_of(request), json.dumps(a)))
        con.executemany("INSERT INTO items(order_id,child_name,class_n,choice) VALUES(?,?,?,?)", [(oid, pp["products"][p]["title"], 0, "P:" + p) for p in picks])
    return {"order_id": oid, "rzp_order_id": rzp_oid, "amount": amount, "key_id": KEY_ID or "", "mock": MOCK, "provider": PROVIDER,
            "payment_session_id": session, "cf_mode": "sandbox" if CF_ENV == "sandbox" else "production", "prefill": {"name": name, "contact": mobile, "email": email}}

PRINT_JS = KIDS_JS.replace("'/kids/order'", "'/print/order'").replace(
    "const body={parent_name:$('#pname').value, mobile:$('#mobile').value, email:$('#email').value, consent:$('#consent').checked, items:picks()};",
    "const body={preview_key:qs.get('key')||'', parent_name:$('#pname').value, mobile:$('#mobile').value, email:$('#email').value, consent:$('#consent').checked, items:picks(), line1:$('#l1').value, line2:$('#l2').value, city:$('#city').value, state:$('#state').value, pin:$('#pin').value};").replace(
    "description:'Unlock IQ Kids ebooks · '", "description:'Printed books · '") + r"""
const PAIR=+document.body.dataset.pair||0;
function refreshP(){ const ch=[...document.querySelectorAll('input[name=item]:checked')]; let t=ch.reduce((s,x)=>s+(+x.dataset.price),0);
  const all=[...document.querySelectorAll('input[name=item]')].filter(x=>x.dataset.pg), groups={};
  all.forEach(x=>{(groups[x.dataset.pg]=groups[x.dataset.pg]||[]).push(x)}); let pair=false;
  Object.values(groups).forEach(g=>{ if(g.length>=2&&g.every(x=>x.checked)){t-=PAIR;pair=true;} });
  const CP=+document.body.dataset.cp||0, CG=(document.body.dataset.cg||'').split(',').filter(Boolean); let np=0;
  if(CP&&CG.length>1){ const cls=new Set(ch.map(x=>x.value.split(':')[1]).filter(Boolean));
    cls.forEach(c=>{ if(CG.every(g=>ch.some(x=>x.value===g+':'+c))) np++; }); t-=CP*np; }
  $('#total').textContent='₹'+t; $('#pairnote').style.display=pair?'':'none';
  const cn=$('#cpnote'); if(cn){ cn.style.display=np?'':'none'; cn.innerHTML='🎁 Both books for the same class: <b>₹'+(CP*np)+' off</b> applied.'; } }
(function(){ const it=qs.get('item')||''; if(it.startsWith('both:')){ const c=it.slice(5); document.querySelectorAll('input[name=item]').forEach(x=>{ if((x.value==='real:'+c||x.value==='amo:'+c)&&!x.disabled) x.checked=true; }); } })();
document.querySelectorAll('input[name=item]').forEach(x=>x.addEventListener('change',refreshP)); refreshP();
"""

@app.get("/print", response_class=HTMLResponse)
def print_page(key: str = ""):
    pp = print_prices(); c = print_cfg(); rows = ""
    cfgp = c.get("products") or {}
    groups = {"real": "", "amo": "", "diwali": "", "other": ""}
    for g, v in cfgp.items():
        if v.get("variants"):
            cells = ""
            for vk in v["variants"]:
                p = pp["products"][f"{g}:{vk}"]
                reg = f' <s>₹{p["regular"]}</s>' if p["price"] != p["regular"] else ""
                cells += (f'<label class="vcell"><input type="checkbox" name="item" value="{g}:{vk}" data-price="{p["price"]}" data-pg="">'
                          f'<span>{html.escape(v.get("variant_label", ""))} {html.escape(vk)}</span><small>₹{p["price"]}{reg}</small></label>')
            groups[g if g in ("real", "amo") else "other"] += (f'<div class="kitem" style="display:block"><b>{html.escape(v.get("title", g))}</b><small style="display:block">{html.escape(v.get("blurb", ""))} Tick each class you need.</small>'
                     f'<div class="vgrid">{cells}</div></div>')
        elif g in pp["products"]:
            p = pp["products"][g]
            reg = f' <s class="note">₹{p["regular"]}</s>' if p["price"] != p["regular"] else ""
            groups["diwali" if (p["pair_group"] == "diwali" or g.startswith("diwali")) else "other"] += (
                     f'<label class="kitem"><input type="checkbox" name="item" value="{g}" data-price="{p["price"]}" data-pg="{html.escape(p["pair_group"] or "")}">'
                     f'<span><b>{html.escape(p["title"])}</b><small>{html.escape(p["blurb"])}</small></span><b class="kp">₹{p["price"]}{reg}</b></label>')
    def _grp(title, color, inner):
        return f'<div class="bgroup" style="--bc:{color}"><h3>{title}</h3>{inner}</div>' if inner else ""
    rows = (_grp("REAL Olympiad books", "#0F766E", groups["real"])
            + _grp("AMO Workbooks", "#6A0DAD", groups["amo"])
            + _grp("Unlock IQ Kids — Diwali activity books", "#C2410C", groups["diwali"])
            + _grp("More books", "#475467", groups["other"]))
    offer = (f'<div class="okmsg"><b>{html.escape(pp["offer"].get("name", ""))}:</b> ₹{pp["offer"].get("off_per_book", 0)} off REAL books till 20 October.</div>'
             if pp["offer_active"] else "")
    closed = not pp["open"] and not key
    _cp = c.get("class_pair") or {}
    cpbanner = (f'<div class="okmsg" style="font-size:1.05rem">🎁 <b>Buy both books &amp; save ₹{int(_cp.get("discount", 0))}</b> — tick the <b>REAL Olympiad</b> and <b>AMO</b> workbook for the same class and the discount is applied automatically.</div>') if _cp.get("discount") else ""
    st = "".join(f"<option>{html.escape(x)}</option>" for x in STATES)
    body = f"""<h1>Order printed books</h1>
<p class="lead">Printed REAL Olympiad and AMO workbooks, delivered to your door. {html.escape(pp['ship_note'])}</p>
<div id="mock" class="mock" style="display:{'block' if MOCK else 'none'}"><b>Test mode</b> — no real payment is taken.</div>{offer}{cpbanner}
{'<div class="card"><h2>Opening soon</h2><p>Orders open on <b>' + html.escape(c.get("opens_label", "")) + '</b>.</p></div>' if closed else ''}
<form onsubmit="pay(event)" novalidate style="display:{'none' if closed else 'block'}">
<div class="card"><h2>Choose your books</h2>{rows}<p class="note" id="pairnote" style="display:none;margin:8px 0 0">Pair discount: ₹{pp['pair_discount']} off.</p><div class="okmsg" id="cpnote" style="display:none;margin:10px 0 0"></div>
<p class="note" style="margin:8px 0 0">Ordering for a school or several copies? WhatsApp +91 77740 66642.</p></div>
<div class="card"><h2>Your details</h2>
<div class="row"><div><label for="pname">Your name</label><input id="pname" maxlength="60" autocomplete="name"></div>
<div><label for="mobile">Mobile number</label><input id="mobile" inputmode="numeric" maxlength="14" autocomplete="tel"></div></div>
<div><label for="email">Email <span class="note">(for your confirmation)</span></label><input id="email" type="email" maxlength="120" autocomplete="email"></div></div>
<div class="card"><h2>Delivery address</h2><p class="note">We deliver printed books <b>within India only</b> — please enter an Indian address with a valid 6-digit PIN code.</p>
<div style="margin-bottom:12px"><label for="l1">House / flat, building, street</label><input id="l1" maxlength="120" autocomplete="address-line1"></div>
<div style="margin-bottom:12px"><label for="l2">Area / landmark <span class="note">(optional)</span></label><input id="l2" maxlength="120" autocomplete="address-line2"></div>
<div class="row"><div><label for="city">City</label><input id="city" maxlength="60" autocomplete="address-level2"></div>
<div><label for="pin">PIN code</label><input id="pin" inputmode="numeric" maxlength="6" autocomplete="postal-code"></div></div>
<div><label for="state">State</label><select id="state"><option value="">Select state</option>{st}</select></div></div>
<div class="card"><div class="total"><span>Total <span class="note">(incl. GST and shipping)</span></span><span id="total">₹0</span></div>
<label class="check"><input type="checkbox" id="consent"><span>I agree to the <a href="{SITE_URL}/legal/terms/" target="_blank">terms</a>, <a href="{SITE_URL}/legal/privacy-policy/" target="_blank">privacy policy</a> and <a href="{SITE_URL}/legal/refund-policy/" target="_blank">no-refund and shipping policy</a>. I understand all sales are final.</span></label>
<div id="err" class="err" role="alert"></div>
<button id="paybtn" class="btn btn-p" style="width:100%;margin-top:14px">Pay securely</button>
<p class="note" style="margin:10px 0 0">UPI, cards, net banking · secure checkout by {GATEWAY_NAME}</p></div></form>
{GATEWAY_JS}<script>document.body.dataset.pair={pp['pair_discount']};document.body.dataset.cp={int(_cp.get('discount', 0))};document.body.dataset.cg="{','.join(_cp.get('groups') or [])}";{PRINT_JS}</script>"""
    return shell("Order printed books", body, back=(f"{SITE_URL}/books/", "Books"))

def apply_stock_fixes(con) -> list:
    """One-time order corrections from print.json -> stock.fixes. Each fix id is applied once (recorded in applied_fixes)."""
    con.execute("CREATE TABLE IF NOT EXISTS applied_fixes(id TEXT PRIMARY KEY, ts TEXT, detail TEXT)")
    done, pp = [], print_prices()
    for f in (print_cfg().get("stock") or {}).get("fixes") or []:
        fid = f.get("id")
        if not fid or con.execute("SELECT 1 FROM applied_fixes WHERE id=?", (fid,)).fetchone(): continue
        row = con.execute("""SELECT i.id, o.id oid FROM items i JOIN orders o ON o.id=i.order_id
                             WHERE o.status='paid' AND lower(o.parent_name) LIKE ? AND i.choice=? ORDER BY o.paid_ts, i.id LIMIT 1""",
                          (f"%{str(f.get('parent_contains', '')).lower()}%", "P:" + str(f.get("from")))).fetchone()
        to = str(f.get("to"))
        if not row or to not in pp["products"]: continue
        con.execute("UPDATE items SET choice=?, child_name=? WHERE id=?", ("P:" + to, pp["products"][to]["title"], row["id"]))
        detail = f"{row['oid']}: {f.get('from')} -> {to}"
        con.execute("INSERT INTO applied_fixes(id,ts,detail) VALUES(?,?,?)", (fid, now(), detail)); done.append(detail)
    return done

def stock_rows(con) -> list:
    """Opening stock vs copies in paid orders, for every book listed in print.json -> stock.opening."""
    st = print_cfg().get("stock") or {}; low = int(st.get("low_at", 2)); pp = print_prices()["products"]
    sold = {}
    for r in con.execute("SELECT i.choice, COUNT(*) FROM items i JOIN orders o ON o.id=i.order_id WHERE o.status='paid' AND i.choice LIKE 'P:%' GROUP BY i.choice"):
        sold[r[0][2:]] = r[1]
    out = []
    for k, n in (st.get("opening") or {}).items():
        av = int(n) - sold.get(k, 0)
        out.append({"key": k, "title": pp.get(k, {}).get("title", k), "opening": int(n), "sold": sold.get(k, 0), "available": av, "low": av <= low})
    return out

def ebook_rows(con) -> list:
    """One row per ebook on paid orders, with downloads used vs allowed (files x per-file limit)."""
    kc = kids_catalog(); per = kids_max_dl()
    dl = {}
    for r in con.execute("SELECT item_id, COUNT(*), MAX(ts) FROM downloads GROUP BY item_id"): dl[r[0]] = (r[1], r[2])
    out = []
    for r in con.execute("""SELECT o.id oid, o.paid_ts, o.parent_name, o.mobile, o.email, o.amount, i.id iid, i.choice
                            FROM items i JOIN orders o ON o.id=i.order_id
                            WHERE o.status='paid' AND i.choice LIKE 'K:%' ORDER BY o.paid_ts DESC, i.id"""):
        slug = r["choice"][2:]; p = kc.get(slug) or {}
        nfiles = max(len(p.get("files") or []), 1); used, last = dl.get(r["iid"], (0, None))
        out.append({"order": r["oid"], "paid": r["paid_ts"], "parent": r["parent_name"] or "", "mobile": r["mobile"] or "",
                    "email": r["email"] or "", "ebook": p.get("title", slug), "files": nfiles, "downloads": used,
                    "allowed": nfiles * per, "last": last or "", "amount": (r["amount"] or 0) // 100,
                    "status": "Not downloaded" if used == 0 else ("All used" if used >= nfiles * per else "Downloaded")})
    return out

def order_summary(con) -> list:
    """Printed books / practice papers / ebooks: orders, items, revenue (order totals), today and last 7 days."""
    ist_today = (datetime.datetime.utcnow() + datetime.timedelta(hours=5, minutes=30)).date()
    start_today = (datetime.datetime.combine(ist_today, datetime.time()) - datetime.timedelta(hours=5, minutes=30)).isoformat()
    start_7 = (datetime.datetime.combine(ist_today - datetime.timedelta(days=6), datetime.time()) - datetime.timedelta(hours=5, minutes=30)).isoformat()
    out = []
    for label, cond in (("Printed books", "i.choice LIKE 'P:%'"), ("Practice papers", "i.choice IN ('AMO','REAL','BOTH')"), ("Ebooks", "i.choice LIKE 'K:%'")):
        rows = con.execute(f"""SELECT o.id, o.amount, o.paid_ts, COUNT(i.id) n FROM orders o JOIN items i ON i.order_id=o.id
                               WHERE o.status='paid' AND {cond} GROUP BY o.id""").fetchall()
        out.append({"type": label, "orders": len(rows), "items": sum(r["n"] for r in rows),
                    "revenue": sum((r["amount"] or 0) for r in rows) // 100,
                    "today": sum(1 for r in rows if (r["paid_ts"] or "") >= start_today),
                    "week": sum(1 for r in rows if (r["paid_ts"] or "") >= start_7)})
    return out

def paper_rows(con) -> list:
    """One row per child per practice-paper set on paid orders (AMO / REAL / BOTH), newest first."""
    dl = {}
    for r in con.execute("SELECT item_id, COUNT(*) FROM downloads GROUP BY item_id"): dl[r[0]] = r[1]
    out = []
    for r in con.execute("""SELECT o.id oid, o.paid_ts, o.parent_name, o.mobile, o.email, o.amount, o.email_sends,
                                   i.id iid, i.child_name, i.class_n, i.choice, i.rank_key
                            FROM items i JOIN orders o ON o.id = i.order_id
                            WHERE o.status='paid' AND i.choice IN ('AMO','REAL','BOTH') ORDER BY o.paid_ts DESC, i.id"""):
        out.append({"order": r["oid"], "paid": r["paid_ts"], "parent": r["parent_name"] or "", "mobile": r["mobile"] or "",
                    "email": r["email"] or "", "child": r["child_name"] or "", "class": r["class_n"],
                    "papers": {"AMO": "AMO Level-1", "REAL": "REAL Olympiad", "BOTH": "AMO + REAL"}[r["choice"]],
                    "rank": "Yes" if r["rank_key"] else "", "amount": (r["amount"] or 0) // 100,
                    "downloads": dl.get(r["iid"], 0), "emails": r["email_sends"] or 0})
    return out

@app.get("/admin/print", response_class=HTMLResponse)
def admin_print(key: str = "", msg: str = ""):
    if not ADMIN_KEY or not hmac.compare_digest(key.strip(), ADMIN_KEY): raise HTTPException(403, "Add ?key=<ADMIN_KEY> to the address")
    k = html.escape(key.strip())
    with db() as con:
        fixed = apply_stock_fixes(con)
        stk = stock_rows(con); summ = order_summary(con)
        os_ = con.execute("SELECT * FROM orders WHERE status='paid' AND address IS NOT NULL ORDER BY paid_ts DESC LIMIT 500").fetchall()
        its = {}
        for r in con.execute("SELECT order_id, child_name FROM items WHERE choice LIKE 'P:%'"): its.setdefault(r[0], []).append(r[1])
        pr = paper_rows(con); er = ebook_rows(con)
    T = "<div style='overflow-x:auto'><table class='note' border='1' cellpadding='5' style='border-collapse:collapse;background:#fff'>"
    # summary
    srows = "".join(f"<tr><td><b>{x['type']}</b></td><td>{x['orders']}</td><td>{x['items']}</td><td>₹{x['revenue']:,}</td><td>{x['today']}</td><td>{x['week']}</td></tr>" for x in summ)
    tot = {f: sum(x[f] for x in summ) for f in ("orders", "items", "revenue", "today", "week")}
    srows += f"<tr style='background:#F3E8FF;font-weight:700'><td>Total</td><td>{tot['orders']}</td><td>{tot['items']}</td><td>₹{tot['revenue']:,}</td><td>{tot['today']}</td><td>{tot['week']}</td></tr>"
    summary_html = (f"<h2>Summary</h2>{T}<tr><th>Type</th><th>Paid orders</th><th>Items</th><th>Revenue</th><th>Today</th><th>Last 7 days</th></tr>{srows}</table></div>"
                    f"<p class='note'>Items = books (printed), children (papers) or ebooks. Revenue = order totals.</p>")
    # printed + shiprocket
    srcfg = print_cfg().get("shiprocket") or {}
    ready = shiprocket.configured() and bool(srcfg.get("pickup_location"))
    def srcell(o):
        if o["sr_order_id"]:
            return f"✅ SR {html.escape(o['sr_order_id'])}" + (f"<br><span class='note'>AWB {html.escape(o['sr_awb'])}</span>" if o["sr_awb"] else "")
        err = f"<br><span style='color:#B91C1C'>{html.escape(o['sr_error'] or '')}</span>" if o["sr_error"] else ""
        return (f"<form method='post' action='/admin/shiprocket' style='margin:0'><input type='hidden' name='key' value='{k}'>"
                f"<input type='hidden' name='oid' value='{html.escape(o['id'])}'><button class='btn btn-p' style='padding:4px 10px'>Send to Shiprocket</button></form>{err}")
    pending = sum(1 for o in os_ if not o["sr_order_id"])
    srbar = (f"<form method='post' action='/admin/shiprocket' style='display:inline'><input type='hidden' name='key' value='{k}'><input type='hidden' name='oid' value='ALL'>"
             f"<button class='btn btn-p'>Send all new orders to Shiprocket ({pending})</button></form>") if pending else ""
    if not ready:
        srbar = ("<div class='note' style='background:#FFF4D6;padding:8px 12px;border-radius:10px'>Shiprocket not set up yet: "
                 + ("add SHIPROCKET_EMAIL and SHIPROCKET_PASSWORD in Railway; " if not shiprocket.configured() else "")
                 + ("set shiprocket → pickup_location in print.json." if not srcfg.get("pickup_location") else "") + "</div>")
    tr = "".join(f"<tr><td>{o['paid_ts']}</td><td>{o['id']}</td><td>{html.escape(o['parent_name'])}</td><td>{o['mobile']}</td><td>{html.escape(o['email'] or '')}</td>"
                 f"<td>{html.escape(' + '.join(its.get(o['id'], [])))}</td><td>₹{o['amount'] // 100}</td><td>{html.escape(addr_text(o))}</td><td>{srcell(o)}</td></tr>" for o in os_)
    srow = "".join(f"<tr style='{'background:#FEE2E2;color:#B91C1C;font-weight:700' if x['low'] else ''}'><td>{html.escape(x['title'])}</td><td>{x['opening']}</td><td>{x['sold']}</td><td>{x['available']}{' — reprint' if x['available'] <= 0 else ''}</td></tr>" for x in stk)
    stock_html = (f"<h2 style='margin-top:32px'>Book stock</h2><p class='note'>Printed copies minus copies in paid orders. Red = 2 or fewer left.</p>"
                  f"{T}<tr><th>Book</th><th>Printed</th><th>Ordered</th><th>Available</th></tr>{srow}</table></div>") if stk else ""
    fixmsg = "".join(f"<div class='okmsg'>Order corrected: {html.escape(f)}</div>" for f in fixed)
    note = f"<div class='okmsg'>{html.escape(msg)}</div>" if msg else ""
    ptr = "".join(f"<tr><td>{p['paid']}</td><td>{p['order']}</td><td>{html.escape(p['parent'])}</td><td>{p['mobile']}</td><td>{html.escape(p['email'])}</td>"
                  f"<td>{html.escape(p['child'])}</td><td>{p['class']}</td><td>{p['papers']}</td><td>{p['rank']}</td><td>₹{p['amount']}</td><td>{p['downloads']}</td></tr>" for p in pr)
    col = {"Not downloaded": "#B91C1C", "Downloaded": "#0F766E", "All used": "#6B7280"}
    etr = "".join(f"<tr><td>{e['paid']}</td><td>{e['order']}</td><td>{html.escape(e['parent'])}</td><td>{e['mobile']}</td><td>{html.escape(e['email'])}</td>"
                  f"<td>{html.escape(e['ebook'])}</td><td>{e['downloads']} of {e['allowed']}</td><td style='color:{col[e['status']]};font-weight:700'>{e['status']}</td><td>{e['last']}</td><td>₹{e['amount']}</td></tr>" for e in er)
    return shell("Orders", f"<h1>Orders</h1>{fixmsg}{note}{summary_html}"
                 f"<p><a class='btn btn-p' href='/admin/print.xlsx?key={k}'>Download Excel</a></p>"
                 f"<h2 style='margin-top:28px'>Printed-book orders ({len(os_)})</h2><p>{srbar}</p>"
                 f"{T}<tr><th>Paid (UTC)</th><th>Order</th><th>Name</th><th>Mobile</th><th>Email</th><th>Books</th><th>Amount</th><th>Address</th><th>Shiprocket</th></tr>{tr}</table></div>{stock_html}"
                 f"<h2 style='margin-top:32px'>Practice-paper orders ({len(pr)})</h2><p class='note'>One row per child. Amount is the whole order. Rank = rank-holder discount used. Downloads: each file allows {MAX_DL}.</p>"
                 f"{T}<tr><th>Paid (UTC)</th><th>Order</th><th>Parent</th><th>Mobile</th><th>Email</th><th>Child</th><th>Class</th><th>Papers</th><th>Rank</th><th>Order amount</th><th>Downloads</th></tr>{ptr}</table></div>"
                 f"<h2 style='margin-top:32px'>Ebook orders ({len(er)})</h2><p class='note'>One row per ebook. Downloads = used of allowed ({kids_max_dl()} per PDF file in the ebook). Amount is the whole order.</p>"
                 f"{T}<tr><th>Paid (UTC)</th><th>Order</th><th>Parent</th><th>Mobile</th><th>Email</th><th>Ebook</th><th>Downloads</th><th>Status</th><th>Last download (UTC)</th><th>Order amount</th></tr>{etr}</table></div>")

@app.post("/admin/shiprocket")
def admin_shiprocket(key: str = Form(""), oid: str = Form("")):
    if not ADMIN_KEY or not hmac.compare_digest(key.strip(), ADMIN_KEY): raise HTTPException(403, "Bad admin key")
    cfg = print_cfg().get("shiprocket") or {}
    with db() as con:
        if oid == "ALL":
            os_ = con.execute("SELECT * FROM orders WHERE status='paid' AND address IS NOT NULL AND (sr_order_id IS NULL OR sr_order_id='') ORDER BY paid_ts").fetchall()
        else:
            os_ = con.execute("SELECT * FROM orders WHERE id=? AND status='paid' AND address IS NOT NULL", (oid,)).fetchall()
        ok, bad = 0, []
        for o in os_:
            if o["sr_order_id"]: continue
            titles = [r[0] for r in con.execute("SELECT child_name FROM items WHERE order_id=? AND choice LIKE 'P:%' ORDER BY id", (o["id"],))]
            try:
                res = shiprocket.create_order(o, titles, cfg)
                con.execute("UPDATE orders SET sr_order_id=?, sr_shipment_id=?, sr_status=?, sr_awb=?, sr_ts=?, sr_error=NULL WHERE id=?",
                            (res["sr_order_id"], res["sr_shipment_id"], res["sr_status"], res["sr_awb"], now(), o["id"])); ok += 1
            except (shiprocket.SRError, requests.RequestException) as e:
                con.execute("UPDATE orders SET sr_error=? WHERE id=?", (str(e)[:300], o["id"])); bad.append(o["id"])
    m = f"Sent to Shiprocket: {ok}." + (f" Failed: {', '.join(bad)} (see the red note in the row)." if bad else "")
    return RedirectResponse(f"/admin/print?key={key.strip()}&msg={requests.utils.quote(m)}", status_code=303)

@app.get("/admin/print.xlsx")
def admin_print_xlsx(key: str = ""):
    """Excel export of paid printed-book orders (orders, books, print summary, address labels, statistics)."""
    if not ADMIN_KEY or not hmac.compare_digest(key.strip(), ADMIN_KEY): raise HTTPException(403, "Add ?key=<ADMIN_KEY> to the address")
    import xlsx_export
    with db() as con:
        os_ = con.execute("SELECT * FROM orders WHERE status='paid' AND address IS NOT NULL ORDER BY paid_ts").fetchall()
        apply_stock_fixes(con)
        its = con.execute("SELECT order_id, child_name, choice FROM items WHERE choice LIKE 'P:%' ORDER BY id").fetchall()
        pr = paper_rows(con); stk = stock_rows(con); er = ebook_rows(con); summ = order_summary(con)
    data = xlsx_export.build(os_, [tuple(r) for r in its], pr, stk, er, summ)
    fn = "UIQ_printed_book_orders_" + datetime.datetime.now(xlsx_export.IST).strftime("%Y-%m-%d") + ".xlsx"
    return StreamingResponse(io.BytesIO(data), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fn}"'})

@app.get("/d/{token}", response_class=HTMLResponse)
def downloads(token: str, msg: str = ""):
    kind, oid = token_kind(token)
    o, items = get_order(oid)
    if not o: raise HTTPException(404, "Order not found")
    if o["status"] != "paid":
        return shell("Payment pending", f"""<h1>Confirming your payment…</h1><p class="lead">This usually takes a few seconds. This page refreshes automatically.</p>
<p class="note">Order {html.escape(oid)}</p><script>setTimeout(()=>location.reload(),5000)</script>""")
    if any(is_print(i) for i in items):
        books = "".join(f"<li>{html.escape(i['child_name'])}</li>" for i in items)
        return shell("Order confirmed", f"""<h1>Thank you — your order is confirmed</h1>
<div class="card"><p><b>Books:</b></p><ul>{books}</ul><p><b>Amount paid:</b> ₹{o['amount'] // 100}<br><b>Shipping to:</b> {html.escape(addr_text(o))}</p>
<p class="note">{html.escape(print_cfg().get('ship_note', ''))}</p></div>
<div class="dispatch">📦 Your book{'s' if len(items) > 1 else ''} will be dispatched within 3–4 days to the address above. We'll keep you posted by email.</div>{cross_sell(items)}
<div class="card note"><b>Order {html.escape(oid)}</b> — keep this ID. A confirmation has been emailed to {html.escape(mailer.mask(o['email'] or ''))}.
Questions? WhatsApp <a href="https://wa.me/917774066642?text=Order%20{html.escape(oid)}">+91 77740 66642</a>.</div>""", back=(f"{SITE_URL}/books/", "Books"))
    if EMAIL_ON and kind != "mail":
        left = max(MAX_EMAILS - (o["email_sends"] or 0), 0)
        m = f'<div class="okmsg">{html.escape(msg)}</div>' if msg else ""
        resend = (f'<form method="post" action="/resend"><input type="hidden" name="token" value="{token}">'
                  f'<button class="btn btn-o">Resend email</button> <span class="note">({left} left)</span></form>' if left else
                  '<p class="note">Resend limit reached - WhatsApp us and we will help.</p>')
        names = ", ".join(html.escape(i["child_name"]) for i in items)   # child names, or ebook titles for Kids orders
        return shell("Check your email", f"""<h1>Payment received - check your email</h1>{m}
<p class="lead">We've sent the download link for <b>{names}</b> to <b>{html.escape(mailer.mask(o['email']))}</b>.
It usually arrives within a minute. Please check the <b>Spam / Promotions</b> folder too.</p>
<div class="card">{resend}<p class="note" style="margin-top:12px">Wrong email address? WhatsApp <a href="https://wa.me/917774066642?text=Order%20{html.escape(oid)}%20-%20please%20correct%20my%20email">+91 77740 66642</a> with your order ID and the correct email.</p></div>
<div class="card note"><b>Order {html.escape(oid)}</b> - keep this ID. The PDFs open with the password <b>{o['mobile']}</b>.</div>{cross_sell(items)}""")
    with db() as con:
        used = {(r["item_id"], r["exam"]): r["n"] for r in con.execute(
            "SELECT item_id, exam, COUNT(*) n FROM downloads WHERE order_id=? GROUP BY item_id, exam", (oid,))}
    cat, rows, kc = catalog(), "", kids_catalog()
    for it in items:
        if is_kids(it):
            prod, files, kmax = kc.get(it["choice"][2:]) or {"files": []}, "", kids_max_dl()
            for k, (title, _) in enumerate(prod["files"]):
                left = kmax - used.get((it["id"], f"K{k}"), 0)
                btn = (f'<a class="btn btn-p" href="/f/{token}/{it["id"]}/K{k}">Download</a>' if left > 0 else '<span class="note">Limit reached — WhatsApp us</span>')
                files += f'<div class="file"><div><b>{html.escape(title)}</b><br><span class="note">{max(left,0)} of {kmax} downloads left</span></div>{btn}</div>'
            rows += (f'<div class="card"><h2>{html.escape(it["child_name"])} <span class="pill">Unlock IQ Kids</span></h2>'
                     f'{files or "<p class=note>Being updated — WhatsApp us</p>"}<p class="warn">{KIDS_WARNING}</p></div>')
            continue
        files = ""
        for ex in CHOICES[it["choice"]]:
            left = MAX_DL - used.get((it["id"], ex), 0)
            ready = (ex, it["class_n"]) in cat
            btn = (f'<a class="btn btn-p" href="/f/{token}/{it["id"]}/{ex}">Download</a>' if ready and left > 0
                   else '<span class="note">Limit reached — WhatsApp us</span>' if ready else '<span class="note">Being updated — WhatsApp us</span>')
            files += f'<div class="file"><div><b>{EXAMS[ex]}</b><br><span class="note">Class {it["class_n"]} · {max(left,0)} of {MAX_DL} downloads left</span></div>{btn}</div>'
        rows += (f'<div class="card"><h2>{html.escape(it["child_name"])} <span class="pill">Class {it["class_n"]}</span></h2>{files}'
                 f'<p class="warn">{WARNING}</p></div>')
    head = "Your ebooks are ready" if all(is_kids(i) for i in items) else "Your practice papers are ready"
    body = f"""<h1>{head}</h1>
<p class="lead">Each PDF opens with the password <b>{o['mobile']}</b> — the mobile number on the order.</p>{rows}
<div class="card note"><b>Order {html.escape(oid)}</b> — keep this ID. This link works for {LINK_DAYS} days; after that use <a href="/find">Find my order</a> with the order ID and mobile number.<br><br>
Each child's name is printed on every page: these copies are licensed for that child's personal use. Trouble opening a file? WhatsApp <a href="https://wa.me/917774066642?text=Order%20{html.escape(oid)}">+91 77740 66642</a>.</div>{cross_sell(items)}"""
    return shell("Your practice papers", body)

@app.get("/find", response_class=HTMLResponse)
def find_form(msg: str = ""):
    m = f'<div class="err" style="display:block">{html.escape(msg)}</div>' if msg else ""
    return shell("Find my order", f"""<h1>Find my order</h1><p class="lead">Enter the order ID (starts with UIQ-) and the mobile number used when paying.</p>
<form method="post" class="card">{m}<div class="row"><div><label>Order ID</label><input name="order_id" placeholder="UIQ-…" required></div>
<div><label>Mobile number</label><input name="mobile" inputmode="numeric" required></div></div><button class="btn btn-p">Show my downloads</button></form>""")

@app.post("/find")
def find(order_id: str = Form(...), mobile: str = Form(...)):
    o, _ = get_order(order_id.strip().upper())
    if not o or o["mobile"] != norm_mobile(mobile) or o["status"] != "paid":
        return RedirectResponse("/find?msg=" + requests.utils.quote("We couldn't find a paid order with those details."), status_code=303)
    if EMAIL_ON:
        ok = send_download_email(o["id"])
        msg = "We've emailed the download link again." if ok else "Email resend limit reached or failed — please WhatsApp us."
        return RedirectResponse(f"/d/{signer.dumps(o['id'])}?msg=" + requests.utils.quote(msg), status_code=303)
    return RedirectResponse(f"/d/{signer.dumps(o['id'])}", status_code=303)

@app.post("/resend")
def resend(token: str = Form(...)):
    kind, oid = token_kind(token)
    ok = send_download_email(oid)
    msg = "Sent again - please check your inbox and spam folder." if ok else "We couldn't send the email just now. Please WhatsApp us."
    return RedirectResponse(f"/d/{signer.dumps(oid)}?msg=" + requests.utils.quote(msg), status_code=303)

@app.get("/admin", response_class=HTMLResponse)
def admin_form(msg: str = ""):
    if not ADMIN_KEY: raise HTTPException(404)
    m = f'<div class="okmsg">{html.escape(msg)}</div>' if msg else ""
    return shell("Admin - fix email", f"""<h1>Correct a parent's email</h1>{m}
<p class="lead">Updates the email on a paid order and sends the download link to it.</p>
<form method="post" class="card"><div class="row"><div><label>Order ID</label><input name="order_id" placeholder="UIQ-..." required></div>
<div><label>Correct email</label><input name="email" type="email" required></div></div>
<div><label>Admin key</label><input name="key" type="password" required></div>
<button class="btn btn-p">Update &amp; send</button></form>""")

@app.post("/admin")
def admin_fix(order_id: str = Form(...), email: str = Form(...), key: str = Form(...)):
    if not ADMIN_KEY or not hmac.compare_digest(key.strip(), ADMIN_KEY): raise HTTPException(403, "Wrong admin key")
    oid, email = order_id.strip().upper(), email.strip()[:120]
    o, _ = get_order(oid)
    if not o or o["status"] != "paid": return RedirectResponse("/admin?msg=" + requests.utils.quote(f"No paid order {oid}"), status_code=303)
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email): return RedirectResponse("/admin?msg=Invalid%20email", status_code=303)
    with db() as con: con.execute("UPDATE orders SET email=?, email_sends=0 WHERE id=?", (email, oid))
    ok = send_download_email(oid)
    return RedirectResponse("/admin?msg=" + requests.utils.quote(f"{oid}: email changed to {email} - {'link sent' if ok else 'SEND FAILED, check Railway logs'}"), status_code=303)

# ---------------- School enquiry form (replaces a third-party form service; data stays with us) ----------------

@app.post("/school-interest", response_class=HTMLResponse)
def school_interest(request: Request, school: str = Form(""), city: str = Form(""), board: str = Form(""), coordinator: str = Form(""),
                    designation: str = Form(""), mobile: str = Form(""), email: str = Form(""), interest: str = Form(""),
                    consent: str = Form(""), website: str = Form("")):
    back = f'<a class="btn btn-o" href="{SITE_URL}/for-schools/">Back to the website</a>'
    if website:   # honeypot: real people never fill this hidden field
        return shell("Thank you", f"<h1>Thank you</h1><p class='lead'>We have received your details.</p>{back}")
    f = {k: v.strip()[:120] for k, v in dict(school=school, city=city, board=board, coordinator=coordinator, designation=designation,
                                              mobile=mobile, email=email, interest=interest).items()}
    if not (f["school"] and f["city"] and f["coordinator"] and f["mobile"] and f["email"] and consent):
        return shell("Please complete the form", f"<h1>A few details are missing</h1><p class='lead'>Please go back and fill in school, city, coordinator, mobile and email, and tick the consent box.</p>{back}")
    ip = ip_of(request)
    with db() as con:
        recent = con.execute("SELECT COUNT(*) FROM school_leads WHERE ip=? AND ts>?", (ip, (datetime.datetime.utcnow() - datetime.timedelta(hours=1)).isoformat())).fetchone()[0]
        if recent >= 5: raise HTTPException(429, "Too many submissions. Please WhatsApp +91 77740 66642.")
        cur = con.execute("INSERT INTO school_leads(school,city,board,coordinator,designation,mobile,email,interest,ts,ip,emailed) VALUES(?,?,?,?,?,?,?,?,?,?,0)",
                          (*f.values(), now(), ip))
        lead_id = cur.lastrowid
    rows = "".join(f"<tr><td><b>{k.title()}</b></td><td>{html.escape(v)}</td></tr>" for k, v in f.items())
    ok = mailer.send(LEAD_TO, "Unlock IQ", f"School interest: {f['school']}, {f['city']}",
                     f"<p>New school enquiry from the website (#{lead_id}):</p><table cellpadding='6'>{rows}</table>")
    if ok:
        with db() as con: con.execute("UPDATE school_leads SET emailed=1 WHERE id=?", (lead_id,))
    return shell("Thank you", f"""<h1>Thank you, {html.escape(f['coordinator'])}</h1>
<p class="lead">We have received the details for <b>{html.escape(f['school'])}</b>. Our team will contact you within two working days.</p>
<p>Prefer to talk now? Call or WhatsApp <a href="https://wa.me/917774066642">+91 77740 66642</a>.</p>{back}""")

@app.get("/admin/leads", response_class=HTMLResponse)
def admin_leads(key: str = ""):
    if not ADMIN_KEY or not hmac.compare_digest(key.strip(), ADMIN_KEY): raise HTTPException(403, "Add ?key=<ADMIN_KEY> to the address")
    with db() as con: rows = con.execute("SELECT * FROM school_leads ORDER BY id DESC LIMIT 200").fetchall()
    tr = "".join("<tr>" + "".join(f"<td>{html.escape(str(r[c] or ''))}</td>" for c in ("id","ts","school","city","board","coordinator","designation","mobile","email","interest")) + "</tr>" for r in rows)
    return shell("School enquiries", f"<h1>School enquiries ({len(rows)})</h1><div style='overflow-x:auto'><table class='note' border='1' cellpadding='5' style='border-collapse:collapse;background:#fff'><tr><th>#</th><th>Time (UTC)</th><th>School</th><th>City</th><th>Board</th><th>Coordinator</th><th>Designation</th><th>Mobile</th><th>Email</th><th>Interest</th></tr>{tr}</table></div>")

@app.get("/")
def root(): return RedirectResponse("/buy")

# ---------------- Cashfree: return page + webhook ----------------
@app.get("/return", response_class=HTMLResponse)
def cf_return(uiq: str):
    o, _ = get_order(uiq)
    if not o: raise HTTPException(404, "Order not found")
    if o["status"] == "paid": return RedirectResponse(f"/d/{signer.dumps(o['id'])}", status_code=303)
    st = "PAID" if MOCK else cf_confirm(o["id"], o["amount"])
    if st == "PAID":
        cf_mark_paid(o["id"]) if not MOCK else mark_paid(o["id"], "cf:" + o["id"])
        return RedirectResponse(f"/d/{signer.dumps(o['id'])}", status_code=303)
    _, its = get_order(o["id"])
    again = "/kids" if its and all(is_kids(i) for i in its) else "/print" if its and any(is_print(i) for i in its) else "/buy"
    return shell("Payment not completed", f"""<h1>Payment not completed</h1>
<p class="lead">No money has been taken for order {html.escape(o['id'])}. If your bank shows a debit, it is reversed automatically, or WhatsApp us and we'll check.</p>
<a class="btn btn-p" href="{again}">Try again</a> <a class="btn btn-o" href="https://wa.me/917774066642?text=Order%20{html.escape(o['id'])}">WhatsApp support</a>""")

@app.post("/cf-webhook")
async def cf_webhook(request: Request):
    raw = await request.body()
    ts, sig = request.headers.get("x-webhook-timestamp", ""), request.headers.get("x-webhook-signature", "")
    exp = base64.b64encode(hmac.new((CF_SECRET or "").encode(), ts.encode() + raw, hashlib.sha256).digest()).decode()
    if not CF_SECRET or not hmac.compare_digest(sig, exp): raise HTTPException(400, "Bad webhook signature")
    evt = json.loads(raw)
    oid = ((evt.get("data") or {}).get("order") or {}).get("order_id", "")
    o, _ = get_order(oid)
    if o and o["status"] != "paid" and cf_confirm(oid, o["amount"]) == "PAID":   # never trust the payload alone
        cf_mark_paid(oid)
        return {"ok": True, "order": oid}
    return {"ok": True, "ignored": evt.get("type")}

# ---------------- legacy: Razorpay Payment Page flow (papers.json) — kept so existing links keep working ----------------
try:
    with open(os.path.join(HERE, "papers.json")) as f: LEGACY = json.load(f)
except FileNotFoundError:
    LEGACY = {}
MOCK_PAYMENTS = {
    "pay_DEMO123": {"id": "pay_DEMO123", "status": "captured", "amount": 19900,
                    "notes": {"name": "Aarav Sharma", "mobile": "+91 98765 43210", "class": "5", "paper": "AMO_C5_MOCK1"}},
    "pay_UNPAID":  {"id": "pay_UNPAID", "status": "failed", "amount": 19900, "notes": {}},
}

@app.get("/download")
def legacy_download(request: Request, pid: Optional[str] = None):
    if not pid: raise HTTPException(400, "pid required")
    p = MOCK_PAYMENTS.get(pid) if MOCK else rzp("GET", f"/payments/{pid}")
    if not p: raise HTTPException(404, "Payment not found")
    if p.get("status") != "captured": raise HTTPException(402, "Payment not completed")
    n = p.get("notes") or {}
    paper = (n.get("paper") or "").strip()
    if paper not in LEGACY: raise HTTPException(400, f"Unknown paper '{paper}' on this payment")
    spec = LEGACY[paper]
    if int(p.get("amount", 0)) < int(spec.get("price_paise", 0)): raise HTTPException(402, "Amount paid is less than the paper price")
    mobile = norm_mobile(n.get("mobile") or p.get("contact"))
    if len(mobile) != 10: raise HTTPException(400, "Mobile number missing on payment")
    with db() as con:
        if con.execute("SELECT COUNT(*) FROM legacy_downloads WHERE payment_id=?", (pid,)).fetchone()[0] >= MAX_DL:
            raise HTTPException(429, f"Download limit reached ({MAX_DL}).")
    master = master_bytes(os.path.join(PAPERS_DIR, spec["file"]), FLAT_DIR)
    st = {"name": (n.get("name") or "Student").strip(), "mobile": mobile, "class_n": str(n.get("class") or spec.get("class_n", "")),
          "order_id": pid, "paper_code": spec["title"]}
    pdf = personalize(master, st, allow_print=ALLOW_PRINT)
    with db() as con:
        con.execute("INSERT INTO legacy_downloads(payment_id,name,mobile,class_n,paper_code,amount,ts,ip) VALUES(?,?,?,?,?,?,?,?)",
                    (pid, st["name"], mobile, st["class_n"], paper, p.get("amount", 0), now(), ip_of(request)))
    return StreamingResponse(io.BytesIO(pdf), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{paper}.pdf"', "Cache-Control": "no-store"})

@app.get("/success", response_class=HTMLResponse)
def legacy_success(razorpay_payment_id: str = Query(...)):
    pid = html.escape(razorpay_payment_id)
    return shell("Payment successful", f"""<h1>Payment successful</h1><p class="lead">Your personalised paper opens with your registered mobile number as the password.</p>
<a class="btn btn-p" href="/download?pid={pid}">Download my paper</a><p class="note">Payment ID: {pid}</p>""")
