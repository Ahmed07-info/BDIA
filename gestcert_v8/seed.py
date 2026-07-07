"""Données de test — python seed.py"""
import sqlite3, os, random
from database import init_db
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), 'edu_cert.db')

ENSEIGNANTS = [
    ('A123456', 'BENAISSA', 'Fatima'),
    ('B234567', 'MOUHIB',   'Ahmed'),
    ('C345678', 'TALBI',    'Khadija'),
    ('D456789', 'OUALI',    'Youssef'),
    ('E567890', 'ZAKI',     'Nadia'),
    ('F678901', 'HADDAD',   'Omar'),
    ('G789012', 'BERRADA',  'Samira'),
    ('H890123', 'CHRAIBI',  'Hassan'),
]

TYPES = [
    'Certificat de maladie',
    'Congé maternité',
    'Congé paternel',
    'Congé personnel',
    'Absence non justifiée',
]

DURATIONS = {
    'Certificat de maladie':  (3, 15),
    'Congé maternité':        (98, 98),
    'Congé paternel':        (3, 3),
    'Congé personnel':        (1, 5),
    'Absence non justifiée':  (1, 3),
}

def seed():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    for ppr, nom, prenom in ENSEIGNANTS:
        try:
            c.execute("INSERT INTO enseignants (ppr,nom,prenom) VALUES (?,?,?)", (ppr, nom, prenom))
        except Exception:
            pass
    conn.commit()

    ids = [r[0] for r in c.execute("SELECT id FROM enseignants").fetchall()]
    base = datetime(2024, 1, 10)
    for _ in range(40):
        eid  = random.choice(ids)
        t    = random.choice(TYPES)
        lo, hi = DURATIONS[t]
        nb   = random.randint(lo, hi)
        dd   = base + timedelta(days=random.randint(0, 330))
        df   = dd + timedelta(days=nb)
        rem  = random.choice(['Justificatif fourni', 'En attente de document', '', '', ''])
        try:
            c.execute(
                'INSERT INTO certificats (enseignant_id,type_certificat,date_debut,date_fin,duree_jours,remarques) VALUES (?,?,?,?,?,?)',
                (eid, t, dd.strftime('%Y-%m-%d'), df.strftime('%Y-%m-%d'), nb, rem)
            )
        except Exception:
            pass
    conn.commit()
    conn.close()
    print("✅ Données de test insérées.")

if __name__ == '__main__':
    seed()
