import os
import json
import sqlite3
import smtplib
from email.message import EmailMessage
from uuid import uuid4
from datetime import date, datetime, timedelta
from functools import wraps
try:
    import bcrypt
    BCRYPT_AVAILABLE = True
except ImportError:
    BCRYPT_AVAILABLE = False
    print("[INFO] bcrypt not available. Using basic password storage (not recommended for production)")
from io import BytesIO
import base64
from dotenv import load_dotenv

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file, flash
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

# PostgreSQL support
try:
    import psycopg2
    import psycopg2.extras
    POSTGRESQL_AVAILABLE = True
except ImportError:
    POSTGRESQL_AVAILABLE = False
    print("[INFO] PostgreSQL not available. Using SQLite.")

# PDF generation - Optional dependency
try:
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False
    print("[INFO] ReportLab not available. PDF generation will be disabled.")

# SMS functionality - Optional dependency
try:
    from twilio.rest import Client
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False
    print("[INFO] Twilio not available. SMS functionality will be disabled.")

# QR Code generation - Optional dependency
try:
    import qrcode
    from PIL import Image
    QRCODE_AVAILABLE = True
except ImportError:
    QRCODE_AVAILABLE = False
    print("[INFO] QR Code libraries not available. QR code generation will be disabled.")

load_dotenv()


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

UPLOAD_FOLDER = os.path.join(BASE_DIR, "public", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


app = Flask(
    __name__, template_folder="templates", static_folder="public", static_url_path=""
)

# Production-ready configuration
app.secret_key = os.environ.get("SECRET_KEY", "akaah-session-secret-change-in-production")
app.permanent_session_lifetime = timedelta(minutes=int(os.environ.get("SESSION_TIMEOUT_MINUTES", "30")))

# Security headers for production
@app.after_request
def after_request(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    return response

BRAND_NAME = os.environ.get("BRAND_NAME", "Akaah Casket and Funeral Services")
CEO_NAME = os.environ.get("CEO_NAME", "Joseph Kwame Aehnkora")
BRAND_ACCENT_COLOR = os.environ.get("BRAND_ACCENT_COLOR", "#ffffff")
LOGO_URL = os.environ.get("LOGO_URL")

CONTACT_RECIPIENT_EMAIL = os.environ.get(
    "CONTACT_RECIPIENT_EMAIL", "mckeownahenkora@gmail.com"
)

# Database configuration
DATABASE_URL = os.environ.get("DATABASE_URL")
USE_POSTGRESQL = DATABASE_URL is not None and POSTGRESQL_AVAILABLE

if USE_POSTGRESQL:
    print("[INFO] Using PostgreSQL database")
else:
    print("[INFO] Using SQLite database")
    # Database path - adapt to different hosting platforms
    if os.environ.get("FLASK_ENV") == "production":
        # Use /tmp for most cloud platforms
        temp_data_dir = "/tmp/data"
        os.makedirs(temp_data_dir, exist_ok=True)
        DB_PATH = os.path.join(temp_data_dir, "akaah.sqlite3")
    else:
        DB_PATH = os.path.join(DATA_DIR, "akaah.sqlite3")


def get_db_connection():
    if USE_POSTGRESQL:
        conn = psycopg2.connect(DATABASE_URL)
        conn.cursor_factory = psycopg2.extras.RealDictCursor
        return conn
    else:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        return conn


def init_db():
    conn = get_db_connection()
    cur = conn.cursor()
    
    # Existing tables
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS casket_sales (
            id TEXT PRIMARY KEY,
            customer_id TEXT,
            customer_name TEXT NOT NULL,
            contact TEXT,
            casket_type TEXT NOT NULL,
            purchase_date TEXT,
            pickup_date TEXT,
            price REAL,
            payment_status TEXT DEFAULT 'pending',
            invoice_id TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers (id)
        )
        """
    )
    
    # Add invoice_id column if it doesn't exist
    try:
        if USE_POSTGRESQL:
            cur.execute("ALTER TABLE casket_sales ADD COLUMN IF NOT EXISTS invoice_id TEXT")
        else:
            cur.execute("ALTER TABLE casket_sales ADD COLUMN invoice_id TEXT")
    except:
        pass
    
    # Add balance column if it doesn't exist
    try:
        if USE_POSTGRESQL:
            cur.execute("ALTER TABLE casket_sales ADD COLUMN IF NOT EXISTS balance REAL")
        else:
            cur.execute("ALTER TABLE casket_sales ADD COLUMN balance REAL")
    except:
        pass
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS ambulance_services (
            id TEXT PRIMARY KEY,
            customer_id TEXT,
            customer_name TEXT NOT NULL,
            contact TEXT NOT NULL,
            destination TEXT NOT NULL,
            date_taken TEXT,
            price REAL,
            payment_status TEXT DEFAULT 'pending',
            invoice_id TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers (id)
        )
        """
    )
    
    # Add invoice_id column if it doesn't exist
    try:
        cur.execute("ALTER TABLE ambulance_services ADD COLUMN invoice_id TEXT")
    except sqlite3.OperationalError:
        pass
    
    # Add balance column if it doesn't exist
    try:
        cur.execute("ALTER TABLE ambulance_services ADD COLUMN balance REAL")
    except sqlite3.OperationalError:
        pass
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS gallery_items (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            price REAL,
            image_url TEXT
        )
        """
    )
    
    # New tables for enhanced functionality
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS customers (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            address TEXT,
            emergency_contact TEXT,
            emergency_phone TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS invoices (
            id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            invoice_number TEXT UNIQUE NOT NULL,
            service_type TEXT NOT NULL,
            service_id TEXT NOT NULL,
            subtotal REAL NOT NULL,
            tax_rate REAL DEFAULT 0.0,
            tax_amount REAL DEFAULT 0.0,
            total_amount REAL NOT NULL,
            status TEXT DEFAULT 'draft',
            issue_date TEXT NOT NULL,
            due_date TEXT,
            paid_date TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers (id)
        )
        """
    )
    
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            id TEXT PRIMARY KEY,
            invoice_id TEXT NOT NULL,
            amount REAL NOT NULL,
            payment_method TEXT NOT NULL,
            payment_date TEXT NOT NULL,
            reference_number TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (invoice_id) REFERENCES invoices (id)
        )
        """
    )
    
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS communication_logs (
            id TEXT PRIMARY KEY,
            customer_id TEXT NOT NULL,
            type TEXT NOT NULL,
            subject TEXT,
            message TEXT,
            method TEXT NOT NULL,
            status TEXT DEFAULT 'sent',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers (id)
        )
        """
    )
    
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            email TEXT,
            role TEXT DEFAULT 'admin',
            is_active BOOLEAN DEFAULT 1,
            last_login TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS notifications (
            id TEXT PRIMARY KEY,
            customer_id TEXT,
            type TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            scheduled_for TIMESTAMP,
            sent_at TIMESTAMP,
            status TEXT DEFAULT 'pending',
            method TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers (id)
        )
        """
    )

    # Seed gallery with initial items if empty
    cur.execute("SELECT COUNT(*) FROM gallery_items")
    count = cur.fetchone()[0]
    if count == 0:
        initial_items = [
            (
                str(uuid4()),
                "Classic Mahogany Casket",
                "casket",
                3500,
                "https://via.placeholder.com/600x400?text=Mahogany+Casket",
            ),
            (
                str(uuid4()),
                "Ambulance Service - Kumasi City",
                "ambulance",
                800,
                "https://via.placeholder.com/600x400?text=Ambulance+Service",
            ),
        ]
        cur.executemany(
            """
            INSERT INTO gallery_items (id, name, type, price, image_url)
            VALUES (?, ?, ?, ?, ?)
            """,
            initial_items,
        )

    conn.commit()
    conn.close()


def set_admin_password(new_password: str):
    conn = get_db_connection()
    cur = conn.cursor()
    if BCRYPT_AVAILABLE:
        password_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    else:
        password_hash = generate_password_hash(new_password)
    cur.execute("SELECT id FROM users WHERE username = ?", ("Akaah",))
    row = cur.fetchone()
    if not row:
        cur.execute(
            "INSERT INTO users (id, username, password_hash, email, role) VALUES (?, ?, ?, ?, ?)",
            (str(uuid4()), "Akaah", password_hash, "admin@akaah.com", "admin")
        )
    else:
        cur.execute(
            "UPDATE users SET password_hash = ? WHERE username = ?",
            (password_hash, "Akaah")
        )
    conn.commit()
    conn.close()

if os.environ.get("FLASK_ENV") != "production":
    @app.route("/dev/reset-admin", methods=["GET", "POST"])
    def dev_reset_admin():
        if request.remote_addr not in ("127.0.0.1", "::1"):
            return ("Forbidden", 403)
        message = None
        if request.method == "POST":
            new = request.form.get("new", "").strip()
            if not new:
                message = "Please enter a new password."
            else:
                set_admin_password(new)
                message = "Admin password updated."
        message_html = ("<div style='color: green;'>" + message + "</div>") if message else ""
        return """
<!doctype html>
<title>Reset Admin Password</title>
<div style='max-width:420px;margin:40px auto;font-family:sans-serif'>
  <h1>Reset Admin Password (Dev)</h1>
  <p>Only available locally in non-production.</p>
""" + message_html + """
  <form method='POST'>
    <label>New password</label><br/>
    <input type='password' name='new' style='width:100%;padding:8px' required />
    <label style='display:block;margin-top:8px'><input type='checkbox' id='show' /> Show password</label>
    <button type='submit' style='margin-top:12px;width:100%'>Reset</button>
  </form>
  <script>
    (function(){var p=document.querySelector("input[name='new']");var s=document.getElementById('show');if(p&&s){s.addEventListener('change',function(){p.type=s.checked?'text':'password';});}})();
  </script>
</div>
"""

# Initialize database safely - don't crash if it fails
try:
    init_db()
except Exception as e:
    print(f"[WARNING] Database initialization error: {e}")
    print("[INFO] Database will be initialized on first request")


CASKETS_FILE = os.path.join(DATA_DIR, "casketSales.json")
AMBULANCES_FILE = os.path.join(DATA_DIR, "ambulanceRecords.json")
GALLERY_FILE = os.path.join(DATA_DIR, "gallery.json")


def ensure_file(file_path, default_value):
    try:
        if not os.path.exists(file_path):
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(default_value, f, indent=2)
    except Exception as e:
        print(f"[WARNING] Could not create file {file_path}: {e}")


try:
    ensure_file(CASKETS_FILE, [])
    ensure_file(AMBULANCES_FILE, [])
    ensure_file(
        GALLERY_FILE,
        [
            {
                "id": str(uuid4()),
                "type": "casket",
                "name": "Classic Mahogany Casket",
                "price": 3500,
                "imageUrl": "https://via.placeholder.com/600x400?text=Mahogany+Casket",
            },
            {
                "id": str(uuid4()),
                "type": "ambulance",
                "name": "Ambulance Service - Kumasi City",
                "price": 800,
                "imageUrl": "https://via.placeholder.com/600x400?text=Ambulance+Service",
            },
        ],
    )
except Exception as e:
    print(f"[WARNING] Could not initialize JSON files: {e}")


def parse_date(value):
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def formatDate(value):
    d = parse_date(value)
    if not d:
        return ""
    return d.isoformat()


def get_upcoming_reminders():
    today = date.today().isoformat()

    conn = get_db_connection()
    cur = conn.cursor()

    reminders = []

    # Casket pickups
    cur.execute(
        """
        SELECT id, customer_name, casket_type, pickup_date
        FROM casket_sales
        WHERE pickup_date IS NOT NULL
          AND pickup_date != ''
          AND pickup_date >= ?
        """,
        (today,),
    )
    for row in cur.fetchall():
        reminders.append(
            {
                "id": row["id"],
                "type": "Casket Pickup",
                "customerName": row["customer_name"],
                "date": row["pickup_date"],
                "details": row["casket_type"],
            }
        )

    # Ambulance services
    cur.execute(
        """
        SELECT id, customer_name, destination, date_taken
        FROM ambulance_services
        WHERE date_taken IS NOT NULL
          AND date_taken != ''
          AND date_taken >= ?
        """,
        (today,),
    )
    for row in cur.fetchall():
        reminders.append(
            {
                "id": row["id"],
                "type": "Ambulance Service",
                "customerName": row["customer_name"],
                "date": row["date_taken"],
                "details": row["destination"],
            }
        )

    conn.close()
    reminders.sort(key=lambda x: x.get("date") or "")
    return reminders


# Utility functions for new features
def send_sms(phone_number: str, message: str) -> bool:
    """Send SMS using Twilio if configured."""
    if not twilio_client or not TWILIO_PHONE_NUMBER:
        print(f"[SMS] Twilio not configured, skipping SMS to {phone_number}")
        return False
    
    try:
        message = twilio_client.messages.create(
            body=message,
            from_=TWILIO_PHONE_NUMBER,
            to=phone_number
        )
        print(f"[SMS] Sent SMS to {phone_number}: {message.sid}")
        return True
    except Exception as e:
        print(f"[SMS] Error sending SMS to {phone_number}: {e}")
        return False

def log_communication(customer_id: str, comm_type: str, subject: str, message: str, method: str, status: str = 'sent'):
    """Log communication with customer."""
    conn = get_db_connection()
    conn.execute(
        """
        INSERT INTO communication_logs (id, customer_id, type, subject, message, method, status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (str(uuid4()), customer_id, comm_type, subject, message, method, status)
    )
    conn.commit()
    conn.close()

def generate_invoice_number():
    """Generate unique invoice number."""
    today = date.today()
    prefix = f"INV-{today.strftime('%Y%m%d')}"
    
    conn = get_db_connection()
    count = conn.execute(
        "SELECT COUNT(*) FROM invoices WHERE invoice_number LIKE ?",
        (f"{prefix}%",)
    ).fetchone()[0]
    conn.close()
    
    return f"{prefix}-{count + 1:04d}"

def create_invoice_pdf(invoice_id: str) -> BytesIO:
    """Generate PDF invoice."""
    if not REPORTLAB_AVAILABLE:
        print("[ERROR] PDF generation not available. Install reportlab: pip install reportlab")
        return None
        
    conn = get_db_connection()
    invoice = conn.execute(
        """
        SELECT i.*, c.name as customer_name, c.email, c.phone, c.address
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        WHERE i.id = ?
        """,
        (invoice_id,)
    ).fetchone()
    
    if not invoice:
        conn.close()
        return None
    
    # Get payments
    payments = conn.execute(
        "SELECT * FROM payments WHERE invoice_id = ? ORDER BY payment_date",
        (invoice_id,)
    ).fetchall()
    conn.close()
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    story = []
    
    # Header
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        textColor=colors.darkblue
    )
    
    story.append(Paragraph(BRAND_NAME, title_style))
    story.append(Paragraph(f"Invoice #{invoice['invoice_number']}", styles['Heading2']))
    story.append(Spacer(1, 20))
    
    # Invoice details
    invoice_data = [
        ['Invoice Date:', invoice['issue_date']],
        ['Due Date:', invoice['due_date'] or 'Upon Receipt'],
        ['Status:', invoice['status'].title()],
        ['Customer:', invoice['customer_name']],
        ['Phone:', invoice['phone'] or 'N/A'],
        ['Email:', invoice['email'] or 'N/A'],
    ]
    
    invoice_table = Table(invoice_data, colWidths=[2*inch, 4*inch])
    invoice_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    
    story.append(invoice_table)
    story.append(Spacer(1, 30))
    
    # Service details
    story.append(Paragraph("Service Details", styles['Heading3']))
    
    service_data = [
        ['Service Type', 'Amount'],
        [invoice['service_type'].replace('_', ' ').title(), f"${invoice['subtotal']:.2f}"],
    ]
    
    if invoice['tax_rate'] > 0:
        service_data.append(['Tax', f"${invoice['tax_amount']:.2f}"])
    
    service_data.append(['Total', f"${invoice['total_amount']:.2f}"])
    
    service_table = Table(service_data, colWidths=[4*inch, 2*inch])
    service_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ('BACKGROUND', (0, -1), (-1, -1), colors.lightgrey),
        ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
    ]))
    
    story.append(service_table)
    
    # Payment history
    if payments:
        story.append(Spacer(1, 30))
        story.append(Paragraph("Payment History", styles['Heading3']))
        
        payment_data = [['Date', 'Amount', 'Method', 'Reference']]
        for payment in payments:
            payment_data.append([
                payment['payment_date'],
                f"${payment['amount']:.2f}",
                payment['payment_method'],
                payment['reference_number'] or 'N/A'
            ])
        
        payment_table = Table(payment_data, colWidths=[1.5*inch, 1.5*inch, 1.5*inch, 1.5*inch])
        payment_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('ALIGN', (1, 0), (1, -1), 'RIGHT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
        ]))
        
        story.append(payment_table)
    
    doc.build(story)
    buffer.seek(0)
    return buffer

def send_contact_email(name: str, email: str, message_body: str) -> bool:
    """Send contact form details via email using SMTP settings.

    Returns True on success, False if sending failed or SMTP not configured.
    """

    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    smtp_use_tls = os.environ.get("SMTP_USE_TLS", "true").lower() == "true"
    smtp_from = os.environ.get("SMTP_FROM", CONTACT_RECIPIENT_EMAIL)

    if not smtp_host or not smtp_user or not smtp_password:
        # SMTP not configured; skip sending but don't break the form
        print("[contact] SMTP not configured; skipping email send.")
        return False

    msg = EmailMessage()
    msg["Subject"] = f"New contact form message from {name}".strip()
    msg["From"] = smtp_from
    msg["To"] = CONTACT_RECIPIENT_EMAIL
    msg.set_content(
        f"Name: {name}\nEmail: {email}\n\nMessage:\n{message_body}",
    )

    try:
        if smtp_use_tls:
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.starttls()
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP_SSL(smtp_host, smtp_port) as server:
                server.login(smtp_user, smtp_password)
                server.send_message(msg)
        return True
    except Exception as exc:  # pragma: no cover - best-effort logging
        print(f"[contact] Error sending email: {exc}")
        return False


@app.context_processor
def inject_globals():
    return {
        "brandName": BRAND_NAME,
        "ceoName": CEO_NAME,
        "brandAccentColor": BRAND_ACCENT_COLOR,
        "logoUrl": LOGO_URL,
        "isAuthenticated": bool(session.get("user")),
        "currentPath": request.path,
    }


def login_required(view_func):
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not session.get("user"):
            return redirect(url_for("admin_login"))
        return view_func(*args, **kwargs)

    return wrapper


# Ensure database is initialized before first request
@app.before_request
def ensure_db_initialized():
    """Initialize database on first request if not already done."""
    if not hasattr(app, '_db_initialized'):
        try:
            # Check if database exists and is accessible
            conn = get_db_connection()
            conn.execute("SELECT 1 FROM users LIMIT 1")
            conn.close()
            app._db_initialized = True
        except Exception:
            # Database not initialized, do it now
            try:
                init_db()
                create_default_admin()
                app._db_initialized = True
            except Exception as e:
                print(f"[ERROR] Failed to initialize database: {e}")


@app.route("/")
def home():
    return render_template("home.html", title="Home")


@app.route("/gallery")
def gallery():
    conn = get_db_connection()
    rows = conn.execute(
        "SELECT id, name, type, price, image_url FROM gallery_items ORDER BY name"
    ).fetchall()
    conn.close()

    gallery_items = [
        {
            "id": row["id"],
            "name": row["name"],
            "type": row["type"],
            "price": row["price"],
            "imageUrl": row["image_url"],
        }
        for row in rows
    ]

    return render_template("gallery.html", title="Gallery", gallery=gallery_items)


@app.route("/about")
def about():
    return render_template("about.html", title="About Us")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    success_message = None
    form_data = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        message = request.form.get("message", "").strip()
        form_data = {"name": name, "email": email, "message": message}

        # Send notification email (best-effort)
        send_contact_email(name, email, message)

        success_message = "Thank you for reaching out. We will contact you shortly."

    return render_template(
        "contact.html",
        title="Contact",
        successMessage=success_message,
        formData=form_data,
    )


@app.route("/settings")
def settings():
    return render_template("settings.html", title="Settings")


# Create default admin user if not exists
def create_default_admin():
    conn = get_db_connection()
    cur = conn.cursor()
    
    # Check if admin user exists
    cur.execute("SELECT id, password_hash FROM users WHERE username = ?", ("Akaah",))
    row = cur.fetchone()
    if not row:
        # Create default admin with hashed password
        admin_id = str(uuid4())
        
        if BCRYPT_AVAILABLE:
            password_hash = bcrypt.hashpw("Nana123".encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        else:
            # Fallback to werkzeug password hashing
            password_hash = generate_password_hash("Nana123")
            
        cur.execute(
            "INSERT INTO users (id, username, password_hash, email, role) VALUES (?, ?, ?, ?, ?)",
            (admin_id, "Akaah", password_hash, "admin@akaah.com", "admin")
        )
        conn.commit()
    else:
        stored_hash = row[1] or ''
        is_bcrypt = stored_hash.startswith('$2a$') or stored_hash.startswith('$2b$') or stored_hash.startswith('$2y$')
        is_werkzeug = stored_hash.startswith('pbkdf2:') or stored_hash.startswith('scrypt:')
        if not (is_bcrypt or is_werkzeug):
            try:
                new_hash = generate_password_hash("Nana123")
                cur.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, row[0]))
                conn.commit()
                print("[INFO] Repaired admin password hash. Use default credentials to log in.")
            except Exception as e:
                print(f"[WARNING] Could not repair admin password hash: {e}")
    conn.close()

# SMS Configuration
TWILIO_ACCOUNT_SID = os.environ.get('TWILIO_ACCOUNT_SID')
TWILIO_AUTH_TOKEN = os.environ.get('TWILIO_AUTH_TOKEN')
TWILIO_PHONE_NUMBER = os.environ.get('TWILIO_PHONE_NUMBER')

if TWILIO_AVAILABLE and TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN:
    twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)
else:
    twilio_client = None

# Initialize default admin user
create_default_admin()


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("user"):
        return redirect(url_for("admin_overview"))

    error_message = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        
        conn = get_db_connection()
        user = conn.execute(
            "SELECT id, username, password_hash, email, role FROM users WHERE username = ? AND is_active = 1",
            (username,)
        ).fetchone()
        conn.close()
        
        # Check password using available method
        password_valid = False
        if user:
            stored_hash = user['password_hash'] or ''
            is_bcrypt = stored_hash.startswith('$2a$') or stored_hash.startswith('$2b$') or stored_hash.startswith('$2y$')
            is_werkzeug = stored_hash.startswith('pbkdf2:') or stored_hash.startswith('scrypt:')

            if is_bcrypt:
                if BCRYPT_AVAILABLE:
                    try:
                        password_valid = bcrypt.checkpw(password.encode('utf-8'), stored_hash.encode('utf-8'))
                    except:
                        # Fallback to werkzeug if bcrypt fails
                        password_valid = check_password_hash(stored_hash, password)
                else:
                    password_valid = False
            elif is_werkzeug:
                try:
                    password_valid = check_password_hash(stored_hash, password)
                except:
                    password_valid = False
            else:
                password_valid = False
            
        if user and password_valid:
            # Update last login
            conn = get_db_connection()
            conn.execute(
                "UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?",
                (user['id'],)
            )
            conn.commit()
            conn.close()
            
            session["user"] = {
                "id": user['id'],
                "username": user['username'],
                "email": user['email'],
                "role": user['role']
            }
            session.permanent = True
            return redirect(url_for("admin_overview"))
        error_message = "Invalid username or password."

    return render_template("admin/login.html", title="Admin Login", errorMessage=error_message)


@app.route("/admin/logout", methods=["POST"])
@login_required
def admin_logout():
    session.pop("user", None)
    return redirect(url_for("admin_login"))


@app.route("/admin")
@login_required
def admin_root():
    return redirect(url_for("admin_overview"))


@app.route("/admin/overview")
@login_required
def admin_overview():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM casket_sales")
    total_caskets = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM ambulance_services")
    total_ambulances = cur.fetchone()[0]
    conn.close()

    reminders = get_upcoming_reminders()

    chart_data = {
        "labels": ["Casket Sales", "Ambulance Services"],
        "values": [total_caskets, total_ambulances],
    }

    return render_template(
        "admin/overview.html",
        title="Dashboard Overview",
        totalCaskets=total_caskets,
        totalAmbulances=total_ambulances,
        reminders=reminders,
        chartData=chart_data,
    )


@app.route("/admin/caskets", methods=["GET", "POST"])
@login_required
def admin_caskets():
    if request.method == "POST":
        customer_name = request.form.get("customerName", "")
        contact = request.form.get("contact", "")
        casket_type = request.form.get("casketType", "")
        purchase_date = request.form.get("purchaseDate") or ""
        pickup_date = request.form.get("pickupDate") or ""
        price_raw = request.form.get("price") or "0"
        balance_raw = request.form.get("balance") or "0"

        try:
            price = float(price_raw)
        except ValueError:
            price = 0.0
            
        try:
            balance = float(balance_raw)
        except ValueError:
            balance = 0.0

        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO casket_sales (id, customer_name, contact, casket_type, purchase_date, pickup_date, price, balance)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid4()), customer_name, contact, casket_type, purchase_date, pickup_date, price, balance),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("admin_caskets"))

    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT id, customer_name, contact, casket_type, purchase_date, pickup_date, price, balance
        FROM casket_sales
        ORDER BY purchase_date DESC
        """
    ).fetchall()
    conn.close()

    caskets = [
        {
            "id": row["id"],
            "customerName": row["customer_name"],
            "contact": row["contact"],
            "casketType": row["casket_type"],
            "purchaseDate": row["purchase_date"],
            "pickupDate": row["pickup_date"],
            "price": row["price"],
            "balance": row["balance"] or row["price"],
        }
        for row in rows
    ]

    return render_template(
        "admin/caskets.html",
        title="Casket Sales Records",
        caskets=caskets,
        formatDate=formatDate,
    )


@app.route("/admin/caskets/<id>/delete", methods=["POST"])
@login_required
def admin_caskets_delete(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM casket_sales WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_caskets"))


@app.route("/admin/ambulances", methods=["GET", "POST"])
@login_required
def admin_ambulances():
    if request.method == "POST":
        customer_name = request.form.get("customerName", "")
        contact = request.form.get("contact", "")
        destination = request.form.get("destination", "")
        date_taken = request.form.get("dateTaken") or ""
        price_raw = request.form.get("price") or "0"
        balance_raw = request.form.get("balance") or "0"

        try:
            price = float(price_raw)
        except ValueError:
            price = 0.0
            
        try:
            balance = float(balance_raw)
        except ValueError:
            balance = 0.0

        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO ambulance_services (id, customer_name, contact, destination, date_taken, price, balance)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (str(uuid4()), customer_name, contact, destination, date_taken, price, balance),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("admin_ambulances"))

    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT id, customer_name, contact, destination, date_taken, price, balance
        FROM ambulance_services
        ORDER BY date_taken DESC
        """
    ).fetchall()
    conn.close()

    ambulances = [
        {
            "id": row["id"],
            "customerName": row["customer_name"],
            "contact": row["contact"],
            "destination": row["destination"],
            "dateTaken": row["date_taken"],
            "price": row["price"],
            "balance": row["balance"] or row["price"],
        }
        for row in rows
    ]

    return render_template(
        "admin/ambulances.html",
        title="Ambulance Service Records",
        ambulances=ambulances,
        formatDate=formatDate,
    )


@app.route("/admin/ambulances/<id>/delete", methods=["POST"])
@login_required
def admin_ambulances_delete(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM ambulance_services WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_ambulances"))


@app.route("/admin/gallery", methods=["GET", "POST"])
@login_required
def admin_gallery():
    if request.method == "POST":
        name = request.form.get("name", "")
        price_raw = request.form.get("price") or "0"
        item_type = request.form.get("type") or "casket"
        image_url = request.form.get("imageUrl", "")
        image_file = request.files.get("imageFile")

        try:
            price = float(price_raw)
        except ValueError:
            price = 0.0

        # If a file is uploaded, save it and override image_url
        if image_file and image_file.filename:
            filename = secure_filename(image_file.filename)
            unique_name = f"{uuid4().hex}_{filename}"
            save_path = os.path.join(UPLOAD_FOLDER, unique_name)
            image_file.save(save_path)
            image_url = f"/uploads/{unique_name}"

        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO gallery_items (id, name, type, price, image_url)
            VALUES (?, ?, ?, ?, ?)
            """,
            (str(uuid4()), name, item_type, price, image_url),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("admin_gallery"))

    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT id, name, type, price, image_url
        FROM gallery_items
        ORDER BY name
        """
    ).fetchall()
    conn.close()

    gallery_items = [
        {
            "id": row["id"],
            "name": row["name"],
            "type": row["type"],
            "price": row["price"],
            "imageUrl": row["image_url"],
        }
        for row in rows
    ]

    return render_template(
        "admin/gallery.html",
        title="Gallery Management",
        gallery=gallery_items,
    )


@app.route("/admin/gallery/<id>/edit", methods=["GET", "POST"])
@login_required
def admin_gallery_edit(id):
    conn = get_db_connection()
    row = conn.execute(
        "SELECT id, name, type, price, image_url FROM gallery_items WHERE id = ?",
        (id,),
    ).fetchone()

    if not row:
        conn.close()
        return redirect(url_for("admin_gallery"))

    if request.method == "POST":
        name = request.form.get("name", "")
        price_raw = request.form.get("price") or "0"
        image_url = request.form.get("imageUrl", row["image_url"])
        item_type = request.form.get("type") or "casket"
        image_file = request.files.get("imageFile")

        try:
            price = float(price_raw)
        except ValueError:
            price = 0.0

        # If new file uploaded, save and override image_url
        if image_file and image_file.filename:
            filename = secure_filename(image_file.filename)
            unique_name = f"{uuid4().hex}_{filename}"
            save_path = os.path.join(UPLOAD_FOLDER, unique_name)
            image_file.save(save_path)
            image_url = f"/uploads/{unique_name}"

        conn.execute(
            """
            UPDATE gallery_items
            SET name = ?, type = ?, price = ?, image_url = ?
            WHERE id = ?
            """,
            (name, item_type, price, image_url, id),
        )
        conn.commit()
        conn.close()
        return redirect(url_for("admin_gallery"))

    item = {
        "id": row["id"],
        "name": row["name"],
        "type": row["type"],
        "price": row["price"],
        "imageUrl": row["image_url"],
    }
    conn.close()

    return render_template(
        "admin/gallery_edit.html", title="Edit Gallery Item", item=item
    )


@app.route("/admin/gallery/<id>/delete", methods=["POST"])
@login_required
def admin_gallery_delete(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM gallery_items WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for("admin_gallery"))


@app.route("/admin/reminders")
@login_required
def admin_reminders():
    reminders = get_upcoming_reminders()
    return render_template("admin/reminders.html", title="Reminders", reminders=reminders)


# Customer Management Routes
@app.route("/admin/customers")
@login_required
def admin_customers():
    search = request.args.get('search', '')
    conn = get_db_connection()
    
    if search:
        customers = conn.execute(
            """
            SELECT * FROM customers 
            WHERE name LIKE ? OR email LIKE ? OR phone LIKE ?
            ORDER BY name
            """,
            (f'%{search}%', f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        customers = conn.execute(
            "SELECT * FROM customers ORDER BY name"
        ).fetchall()
    
    conn.close()
    return render_template("admin/customers.html", title="Customer Management", customers=customers, search=search)

@app.route("/admin/customers/new", methods=["GET", "POST"])
@login_required
def admin_customers_new():
    if request.method == "POST":
        customer_data = {
            'id': str(uuid4()),
            'name': request.form.get('name', ''),
            'email': request.form.get('email', ''),
            'phone': request.form.get('phone', ''),
            'address': request.form.get('address', ''),
            'emergency_contact': request.form.get('emergency_contact', ''),
            'emergency_phone': request.form.get('emergency_phone', ''),
            'notes': request.form.get('notes', '')
        }
        
        conn = get_db_connection()
        conn.execute(
            """
            INSERT INTO customers (id, name, email, phone, address, emergency_contact, emergency_phone, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            tuple(customer_data.values())
        )
        conn.commit()
        conn.close()
        
        flash('Customer created successfully!', 'success')
        return redirect(url_for('admin_customers'))
    
    return render_template("admin/customer_form.html", title="New Customer", customer=None)

@app.route("/admin/customers/<customer_id>")
@login_required
def admin_customer_detail(customer_id):
    conn = get_db_connection()
    
    customer = conn.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    
    if not customer:
        conn.close()
        flash('Customer not found!', 'error')
        return redirect(url_for('admin_customers'))
    
    # Get customer's services
    casket_sales = conn.execute(
        "SELECT * FROM casket_sales WHERE customer_id = ? ORDER BY purchase_date DESC",
        (customer_id,)
    ).fetchall()
    
    ambulance_services = conn.execute(
        "SELECT * FROM ambulance_services WHERE customer_id = ? ORDER BY date_taken DESC",
        (customer_id,)
    ).fetchall()
    
    # Get communication logs
    communications = conn.execute(
        "SELECT * FROM communication_logs WHERE customer_id = ? ORDER BY created_at DESC",
        (customer_id,)
    ).fetchall()
    
    # Get invoices
    invoices = conn.execute(
        "SELECT * FROM invoices WHERE customer_id = ? ORDER BY issue_date DESC",
        (customer_id,)
    ).fetchall()
    
    conn.close()
    
    return render_template("admin/customer_detail.html", 
                         title=f"Customer: {customer['name']}", 
                         customer=customer,
                         casket_sales=casket_sales,
                         ambulance_services=ambulance_services,
                         communications=communications,
                         invoices=invoices)

@app.route("/admin/customers/<customer_id>/edit", methods=["GET", "POST"])
@login_required
def admin_customer_edit(customer_id):
    conn = get_db_connection()
    customer = conn.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    
    if not customer:
        conn.close()
        flash('Customer not found!', 'error')
        return redirect(url_for('admin_customers'))
    
    if request.method == "POST":
        conn.execute(
            """
            UPDATE customers 
            SET name = ?, email = ?, phone = ?, address = ?, 
                emergency_contact = ?, emergency_phone = ?, notes = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                request.form.get('name', ''),
                request.form.get('email', ''),
                request.form.get('phone', ''),
                request.form.get('address', ''),
                request.form.get('emergency_contact', ''),
                request.form.get('emergency_phone', ''),
                request.form.get('notes', ''),
                customer_id
            )
        )
        conn.commit()
        conn.close()
        
        flash('Customer updated successfully!', 'success')
        return redirect(url_for('admin_customer_detail', customer_id=customer_id))
    
    conn.close()
    return render_template("admin/customer_form.html", title="Edit Customer", customer=customer)

@app.route("/admin/customers/<customer_id>/communicate", methods=["POST"])
@login_required
def admin_customer_communicate(customer_id):
    method = request.form.get('method')  # 'email' or 'sms'
    subject = request.form.get('subject', '')
    message = request.form.get('message', '')
    
    conn = get_db_connection()
    customer = conn.execute(
        "SELECT * FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    conn.close()
    
    if not customer:
        flash('Customer not found!', 'error')
        return redirect(url_for('admin_customers'))
    
    success = False
    if method == 'sms' and customer['phone']:
        success = send_sms(customer['phone'], message)
    elif method == 'email' and customer['email']:
        success = send_contact_email(customer['name'], customer['email'], message)
    
    # Log the communication attempt
    status = 'sent' if success else 'failed'
    log_communication(customer_id, 'manual', subject, message, method, status)
    
    if success:
        flash(f'{method.upper()} sent successfully!', 'success')
    else:
        flash(f'Failed to send {method.upper()}. Please check configuration.', 'error')
    
    return redirect(url_for('admin_customer_detail', customer_id=customer_id))

# Financial Management Routes
@app.route("/admin/invoices")
@login_required
def admin_invoices():
    status_filter = request.args.get('status', '')
    conn = get_db_connection()
    
    if status_filter:
        invoices = conn.execute(
            """
            SELECT i.*, c.name as customer_name 
            FROM invoices i
            JOIN customers c ON i.customer_id = c.id
            WHERE i.status = ?
            ORDER BY i.issue_date DESC
            """,
            (status_filter,)
        ).fetchall()
    else:
        invoices = conn.execute(
            """
            SELECT i.*, c.name as customer_name 
            FROM invoices i
            JOIN customers c ON i.customer_id = c.id
            ORDER BY i.issue_date DESC
            """
        ).fetchall()
    
    conn.close()
    return render_template("admin/invoices.html", title="Invoice Management", invoices=invoices, status_filter=status_filter)

@app.route("/admin/invoices/<invoice_id>")
@login_required
def admin_invoice_detail(invoice_id):
    conn = get_db_connection()
    
    invoice = conn.execute(
        """
        SELECT i.*, c.name as customer_name, c.email, c.phone, c.address
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        WHERE i.id = ?
        """,
        (invoice_id,)
    ).fetchone()
    
    if not invoice:
        conn.close()
        flash('Invoice not found!', 'error')
        return redirect(url_for('admin_invoices'))
    
    payments = conn.execute(
        "SELECT * FROM payments WHERE invoice_id = ? ORDER BY payment_date DESC",
        (invoice_id,)
    ).fetchall()
    
    conn.close()
    
    total_paid = sum(payment['amount'] for payment in payments)
    balance = invoice['total_amount'] - total_paid
    
    return render_template("admin/invoice_detail.html", 
                         title=f"Invoice #{invoice['invoice_number']}", 
                         invoice=invoice,
                         payments=payments,
                         total_paid=total_paid,
                         balance=balance)

@app.route("/admin/invoices/<invoice_id>/pdf")
@login_required
def admin_invoice_pdf(invoice_id):
    if not REPORTLAB_AVAILABLE:
        flash('PDF generation not available. Please install reportlab: pip install reportlab', 'error')
        return redirect(url_for('admin_invoice_detail', invoice_id=invoice_id))
        
    pdf_buffer = create_invoice_pdf(invoice_id)
    if not pdf_buffer:
        flash('Invoice not found!', 'error')
        return redirect(url_for('admin_invoices'))
    
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name=f'invoice_{invoice_id}.pdf',
        mimetype='application/pdf'
    )

@app.route("/admin/invoices/<invoice_id>/payment", methods=["POST"])
@login_required
def admin_invoice_payment(invoice_id):
    amount = float(request.form.get('amount', 0))
    method = request.form.get('method', '')
    reference = request.form.get('reference', '')
    notes = request.form.get('notes', '')
    
    conn = get_db_connection()
    
    # Add payment
    payment_id = str(uuid4())
    conn.execute(
        """
        INSERT INTO payments (id, invoice_id, amount, payment_method, payment_date, reference_number, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (payment_id, invoice_id, amount, method, date.today().isoformat(), reference, notes)
    )
    
    # Check if invoice is fully paid
    invoice = conn.execute(
        "SELECT total_amount FROM invoices WHERE id = ?", (invoice_id,)
    ).fetchone()
    
    total_paid = conn.execute(
        "SELECT SUM(amount) FROM payments WHERE invoice_id = ?", (invoice_id,)
    ).fetchone()[0] or 0
    
    if total_paid >= invoice['total_amount']:
        conn.execute(
            "UPDATE invoices SET status = 'paid', paid_date = ? WHERE id = ?",
            (date.today().isoformat(), invoice_id)
        )
    elif total_paid > 0:
        conn.execute(
            "UPDATE invoices SET status = 'partial' WHERE id = ?",
            (invoice_id,)
        )
    
    conn.commit()
    conn.close()
    
    flash('Payment recorded successfully!', 'success')
    return redirect(url_for('admin_invoice_detail', invoice_id=invoice_id))

@app.route("/admin/create-invoice/<service_type>/<service_id>")
@login_required
def admin_create_invoice(service_type, service_id):
    conn = get_db_connection()
    
    if service_type == 'casket':
        service = conn.execute(
            "SELECT * FROM casket_sales WHERE id = ?", (service_id,)
        ).fetchone()
        service_name = f"Casket Sale - {service['casket_type']}"
    elif service_type == 'ambulance':
        service = conn.execute(
            "SELECT * FROM ambulance_services WHERE id = ?", (service_id,)
        ).fetchone()
        service_name = f"Ambulance Service - {service['destination']}"
    else:
        conn.close()
        flash('Invalid service type!', 'error')
        return redirect(url_for('admin_overview'))
    
    if not service or service['invoice_id']:
        conn.close()
        flash('Service not found or already invoiced!', 'error')
        return redirect(url_for('admin_overview'))
    
    # Find or create customer
    customer = None
    if service['customer_id']:
        customer = conn.execute(
            "SELECT * FROM customers WHERE id = ?", (service['customer_id'],)
        ).fetchone()
    
    if not customer:
        # Create customer from service data
        customer_id = str(uuid4())
        conn.execute(
            """
            INSERT INTO customers (id, name, phone)
            VALUES (?, ?, ?)
            """,
            (customer_id, service['customer_name'], service['contact'])
        )
        
        # Update service with customer_id
        conn.execute(
            f"UPDATE {service_type}_sales SET customer_id = ? WHERE id = ?" if service_type == 'casket' 
            else f"UPDATE {service_type}_services SET customer_id = ? WHERE id = ?",
            (customer_id, service_id)
        )
    else:
        customer_id = customer['id']
    
    # Create invoice
    invoice_id = str(uuid4())
    invoice_number = generate_invoice_number()
    
    conn.execute(
        """
        INSERT INTO invoices (id, customer_id, invoice_number, service_type, service_id, 
                            subtotal, total_amount, status, issue_date, due_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'draft', ?, ?)
        """,
        (
            invoice_id, customer_id, invoice_number, service_type, service_id,
            service['price'], service['price'], 
            date.today().isoformat(),
            (date.today() + timedelta(days=30)).isoformat()
        )
    )
    
    # Update service with invoice_id
    table_name = f"{service_type}_sales" if service_type == 'casket' else f"{service_type}_services"
    conn.execute(
        f"UPDATE {table_name} SET invoice_id = ? WHERE id = ?",
        (invoice_id, service_id)
    )
    
    conn.commit()
    conn.close()
    
    flash('Invoice created successfully!', 'success')
    return redirect(url_for('admin_invoice_detail', invoice_id=invoice_id))

# Communication & Notification Routes
@app.route("/admin/communications")
@login_required
def admin_communications():
    conn = get_db_connection()
    
    communications = conn.execute(
        """
        SELECT cl.*, c.name as customer_name
        FROM communication_logs cl
        JOIN customers c ON cl.customer_id = c.id
        ORDER BY cl.created_at DESC
        LIMIT 100
        """
    ).fetchall()
    
    conn.close()
    return render_template("admin/communications.html", title="Communication History", communications=communications)

@app.route("/admin/notifications")
@login_required
def admin_notifications():
    conn = get_db_connection()
    
    notifications = conn.execute(
        """
        SELECT n.*, c.name as customer_name
        FROM notifications n
        LEFT JOIN customers c ON n.customer_id = c.id
        ORDER BY n.scheduled_for DESC
        """
    ).fetchall()
    
    conn.close()
    return render_template("admin/notifications.html", title="Notifications", notifications=notifications)

@app.route("/admin/send-reminder/<service_type>/<service_id>")
@login_required
def admin_send_reminder(service_type, service_id):
    conn = get_db_connection()
    
    if service_type == 'casket':
        service = conn.execute(
            "SELECT cs.*, c.phone FROM casket_sales cs LEFT JOIN customers c ON cs.customer_id = c.id WHERE cs.id = ?",
            (service_id,)
        ).fetchone()
        message = f"Reminder: Your casket ({service['casket_type']}) is ready for pickup on {service['pickup_date']}. - {BRAND_NAME}"
    elif service_type == 'ambulance':
        service = conn.execute(
            "SELECT as_, c.phone FROM ambulance_services as_ LEFT JOIN customers c ON as_.customer_id = c.id WHERE as_.id = ?",
            (service_id,)
        ).fetchone()
        message = f"Reminder: Your ambulance service to {service['destination']} is scheduled for {service['date_taken']}. - {BRAND_NAME}"
    
    if service and service['phone']:
        success = send_sms(service['phone'], message)
        if service['customer_id']:
            log_communication(service['customer_id'], 'reminder', f'{service_type.title()} Reminder', message, 'sms', 'sent' if success else 'failed')
        
        if success:
            flash('Reminder sent successfully!', 'success')
        else:
            flash('Failed to send reminder. Please check SMS configuration.', 'error')
    else:
        flash('No phone number available for this customer.', 'error')
    
    conn.close()
    return redirect(url_for('admin_reminders'))

# API Routes for mobile optimization
@app.route("/api/customers")
@login_required
def api_customers():
    search = request.args.get('search', '')
    conn = get_db_connection()
    
    if search:
        customers = conn.execute(
            """
            SELECT id, name, phone, email FROM customers 
            WHERE name LIKE ? OR email LIKE ? OR phone LIKE ?
            ORDER BY name LIMIT 20
            """,
            (f'%{search}%', f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        customers = conn.execute(
            "SELECT id, name, phone, email FROM customers ORDER BY name LIMIT 20"
        ).fetchall()
    
    conn.close()
    return jsonify([dict(customer) for customer in customers])

@app.route("/api/dashboard-stats")
@login_required
def api_dashboard_stats():
    conn = get_db_connection()
    
    stats = {
        'total_customers': conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
        'total_caskets': conn.execute("SELECT COUNT(*) FROM casket_sales").fetchone()[0],
        'total_ambulances': conn.execute("SELECT COUNT(*) FROM ambulance_services").fetchone()[0],
        'pending_invoices': conn.execute("SELECT COUNT(*) FROM invoices WHERE status = 'draft'").fetchone()[0],
        'total_revenue': conn.execute("SELECT SUM(amount) FROM payments").fetchone()[0] or 0,
        'pending_reminders': len(get_upcoming_reminders())
    }
    
    conn.close()
    return jsonify(stats)

@app.errorhandler(404)
def not_found(error):
    return render_template("404.html", title="Page Not Found"), 404


if __name__ == "__main__":
    # For local development
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV") != "production"
    app.run(debug=debug, host="0.0.0.0", port=port)
