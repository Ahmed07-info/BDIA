import sqlite3
import os
import hashlib
import secrets

DB_PATH = os.path.join(os.path.dirname(__file__), 'edu_cert.db')

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS enseignants (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        ppr        TEXT NOT NULL UNIQUE,
        nom        TEXT NOT NULL,
        prenom     TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS certificats (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        enseignant_id    INTEGER NOT NULL,
        type_certificat  TEXT NOT NULL,
        date_debut       TEXT NOT NULL,
        date_fin         TEXT,
        duree_jours      INTEGER,
        remarques        TEXT,
        statut           TEXT NOT NULL DEFAULT 'En attente',
        created_at       TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (enseignant_id) REFERENCES enseignants(id)
    )''')

    try:
        c.execute("ALTER TABLE certificats ADD COLUMN statut TEXT NOT NULL DEFAULT 'En attente'")
    except Exception:
        pass

    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        email           TEXT NOT NULL UNIQUE,
        nom             TEXT NOT NULL,
        password_hash   TEXT NOT NULL,
        role            TEXT NOT NULL DEFAULT 'user',
        totp_secret     TEXT,
        totp_verified   INTEGER NOT NULL DEFAULT 0,
        active          INTEGER NOT NULL DEFAULT 1,
        created_at      TEXT DEFAULT CURRENT_TIMESTAMP
    )''')

    # ─── Compte administrateur par défaut ────────────────────────────────────
    existing_admin = c.execute("SELECT id FROM users WHERE email='admin@gestcert.ma'").fetchone()
    if not existing_admin:
        default_pw = hash_password('Admin@2025')
        c.execute(
            "INSERT INTO users (email, nom, password_hash, role, active) VALUES (?,?,?,?,?)",
            ('admin@gestcert.ma', 'Administrateur', default_pw, 'admin', 1)
        )
        conn.commit()

    conn.commit()
    conn.close()

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}:{h}"

def check_password(stored: str, password: str) -> bool:
    try:
        salt, h = stored.split(':', 1)
        return hashlib.sha256((salt + password).encode()).hexdigest() == h
    except Exception:
        return False

TYPES_CERTIFICATS = [
    'Certificat de maladie',
    'Congé maternité',
    'Congé paternel',
    'Congé personnel',
    'Absence non justifiée'
]

STATUTS_CERTIFICAT = ['En attente', 'Validé', 'Rejeté']
