from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_file, session
from database import get_db, init_db, TYPES_CERTIFICATS, STATUTS_CERTIFICAT, hash_password, check_password
from datetime import datetime
import io, os, pyotp, qrcode, base64
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'khenifra_edu_2025_gestcert_v5_secret!')
app.url_map.strict_slashes = False

# ─── Auth helpers ────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('espace_user_login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('espace_admin_login'))
        if session.get('role') != 'admin':
            flash('Accès réservé aux administrateurs.', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated

def current_user():
    if 'user_id' not in session:
        return None
    db = get_db()
    u = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    db.close()
    return u

@app.context_processor
def inject_user():
    return dict(current_user=current_user(), now=datetime.now())

# ─── Auth routes ─────────────────────────────────────────────────────────────

@app.route('/login', methods=['GET','POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('index'))
    if request.method == 'POST':
        email = request.form.get('email','').strip().lower()
        password = request.form.get('password','').strip()
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE email=? AND active=1', (email,)).fetchone()
        db.close()
        if not user or not check_password(user['password_hash'], password):
            flash('Email ou mot de passe incorrect.', 'error')
            return redirect(url_for('login'))
        # If TOTP not yet set up, redirect to setup
        if not user['totp_secret']:
            session['pending_user_id'] = user['id']
            return redirect(url_for('totp_setup'))
        # TOTP already set up — ask for code
        session['pending_user_id'] = user['id']
        return redirect(url_for('totp_verify'))
    return render_template('login.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        email  = request.form.get('email','').strip().lower()
        nom    = request.form.get('nom','').strip()
        pw     = request.form.get('password','').strip()
        pw2    = request.form.get('password2','').strip()
        if not email or not nom or not pw:
            flash('Tous les champs sont obligatoires.', 'error')
            return redirect(url_for('register'))
        if pw != pw2:
            flash('Les mots de passe ne correspondent pas.', 'error')
            return redirect(url_for('register'))
        if len(pw) < 8:
            flash('Le mot de passe doit contenir au moins 8 caractères.', 'error')
            return redirect(url_for('register'))
        db = get_db()
        existing = db.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()
        if existing:
            db.close()
            flash('Cet email est déjà utilisé.', 'error')
            return redirect(url_for('register'))
        # Les nouveaux comptes sont toujours des utilisateurs — le rôle admin est uniquement géré via le compte par défaut
        role = 'user'
        db.execute('INSERT INTO users (email, nom, password_hash, role) VALUES (?,?,?,?)',
                   (email, nom, hash_password(pw), role))
        db.commit()
        user = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
        db.close()
        session['pending_user_id'] = user['id']
        flash('Compte créé avec succès. Configurez maintenant votre authentificateur.', 'success')
        return redirect(url_for('totp_setup'))
    return render_template('register.html')

@app.route('/totp/setup', methods=['GET','POST'])
def totp_setup():
    uid = session.get('pending_user_id')
    if not uid:
        return redirect(url_for('login'))
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    if not user:
        db.close()
        return redirect(url_for('login'))

    if request.method == 'POST':
        code = request.form.get('code','').strip()
        secret = request.form.get('secret','').strip()
        totp = pyotp.TOTP(secret)
        if totp.verify(code, valid_window=1):
            db.execute('UPDATE users SET totp_secret=?, totp_verified=1 WHERE id=?', (secret, uid))
            db.commit()
            db.close()
            pending_espace = session.pop('pending_espace', None)
            session.pop('pending_user_id', None)
            session['user_id'] = uid
            session['role'] = user['role']
            session['nom'] = user['nom']
            if pending_espace:
                session['espace'] = pending_espace
                flash('Authentificateur configuré avec succès ! Bienvenue.', 'success')
                return redirect(url_for('index'))
            flash('Authentificateur configuré avec succès ! Bienvenue.', 'success')
            return redirect(url_for('espace_choix'))
        else:
            db.close()
            flash('Code incorrect. Réessayez.', 'error')
            return redirect(url_for('totp_setup'))

    # Generate new TOTP secret
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    uri = totp.provisioning_uri(name=user['email'], issuer_name='GestCert Khénifra')
    # Generate QR code as base64
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    qr_b64 = base64.b64encode(buf.getvalue()).decode()
    db.close()
    return render_template('totp_setup.html', secret=secret, qr_b64=qr_b64, user=user)

@app.route('/totp/verify', methods=['GET','POST'])
def totp_verify():
    uid = session.get('pending_user_id')
    if not uid:
        return redirect(url_for('login'))
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    db.close()
    if not user or not user['totp_secret']:
        return redirect(url_for('totp_setup'))

    if request.method == 'POST':
        code = request.form.get('code','').strip()
        totp = pyotp.TOTP(user['totp_secret'])
        if totp.verify(code, valid_window=1):
            pending_espace = session.pop('pending_espace', None)
            session.pop('pending_user_id', None)
            session['user_id'] = user['id']
            session['role'] = user['role']
            session['nom'] = user['nom']
            if pending_espace:
                session['espace'] = pending_espace
                return redirect(url_for('index'))
            return redirect(url_for('espace_choix'))
        else:
            flash('Code incorrect. Réessayez.', 'error')
    return render_template('totp_verify.html', user=user, secret=user['totp_secret'])



@app.route('/totp/verify-key', methods=['POST'])
def totp_verify_key():
    """Allow login using the raw TOTP setup key (base32 secret) instead of a TOTP code."""
    uid = session.get('pending_user_id')
    if not uid:
        return redirect(url_for('login'))
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    db.close()
    if not user or not user['totp_secret']:
        return redirect(url_for('totp_setup'))

    setup_key = request.form.get('setup_key', '').strip().upper().replace(' ', '')
    if setup_key == user['totp_secret']:
        pending_espace = session.pop('pending_espace', None)
        session.pop('pending_user_id', None)
        session['user_id'] = user['id']
        session['role'] = user['role']
        session['nom'] = user['nom']
        if pending_espace:
            session['espace'] = pending_espace
            return redirect(url_for('index'))
        return redirect(url_for('espace_choix'))
    else:
        flash('Clé de configuration incorrecte. Réessayez.', 'error')
        return redirect(url_for('totp_verify'))


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

# ─── Main routes ─────────────────────────────────────────────────────────────


@app.route('/espace')
@login_required
def espace_choix():
    return render_template('espace_choix.html')

# ─── Espace-specific re-authentication routes (NO login_required — these ARE the login) ──

@app.route('/espace/admin', methods=['GET', 'POST'])
def espace_admin_login():
    """Re-authentication for admin space — only admins can enter."""
    # If already fully authenticated in admin espace, go directly
    if session.get('user_id') and session.get('espace') == 'admin' and session.get('role') == 'admin':
        return redirect(url_for('index'))

    if request.method == 'POST':
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip()
        db = get_db()
        # Check if ANY admin user exists first
        admin_count = db.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0]
        if admin_count == 0:
            db.close()
            flash('Aucun compte administrateur trouvé. Veuillez en créer un.', 'error')
            return redirect(url_for('register'))
        user = db.execute(
            "SELECT * FROM users WHERE email=? AND active=1 AND role='admin'",
            (email,)
        ).fetchone()
        db.close()
        if not user or not check_password(user['password_hash'], password):
            flash('Identifiants invalides ou compte non administrateur.', 'error')
            return redirect(url_for('espace_admin_login'))
        # Check TOTP
        if not user['totp_secret']:
            session['pending_user_id'] = user['id']
            session['pending_espace'] = 'admin'
            return redirect(url_for('totp_setup'))
        session['pending_user_id'] = user['id']
        session['pending_espace'] = 'admin'
        return redirect(url_for('totp_verify'))
    # Check if any admin account exists to show appropriate message
    db = get_db()
    has_admin = db.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1").fetchone()[0] > 0
    db.close()
    return render_template('login_admin.html', has_admin=has_admin)

@app.route('/espace/user', methods=['GET', 'POST'])
def espace_user_login():
    """Re-authentication for user space."""
    # If already fully authenticated in user espace, go directly
    if session.get('user_id') and session.get('espace') == 'user':
        return redirect(url_for('index'))

    if request.method == 'POST':
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '').strip()
        db = get_db()
        user = db.execute(
            "SELECT * FROM users WHERE email=? AND active=1",
            (email,)
        ).fetchone()
        db.close()
        if not user or not check_password(user['password_hash'], password):
            flash('Email ou mot de passe incorrect.', 'error')
            return redirect(url_for('espace_user_login'))
        # Check TOTP
        if not user['totp_secret']:
            session['pending_user_id'] = user['id']
            session['pending_espace'] = 'user'
            return redirect(url_for('totp_setup'))
        session['pending_user_id'] = user['id']
        session['pending_espace'] = 'user'
        return redirect(url_for('totp_verify'))
    return render_template('login_user.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('espace_choix'))
    if session.get('role') == 'admin':
        if session.get('espace') != 'admin':
            return redirect(url_for('espace_admin_login'))
    # Redirect to the Dash app mounted at /dashboard/
    return redirect('/dashboard/')

@app.route('/')
@login_required
def index():
    db = get_db()
    stats = {
        'total_enseignants': db.execute('SELECT COUNT(*) FROM enseignants').fetchone()[0],
        'total_certificats': db.execute('SELECT COUNT(*) FROM certificats').fetchone()[0],
        'total_jours':       db.execute('SELECT COALESCE(SUM(duree_jours),0) FROM certificats').fetchone()[0],
        'absences':          db.execute("SELECT COUNT(*) FROM certificats WHERE type_certificat='Absence non justifiée'").fetchone()[0],
        'en_attente':        db.execute("SELECT COUNT(*) FROM certificats WHERE statut='En attente'").fetchone()[0],
        'valides':           db.execute("SELECT COUNT(*) FROM certificats WHERE statut='Validé'").fetchone()[0],
        'rejetes':           db.execute("SELECT COUNT(*) FROM certificats WHERE statut='Rejeté'").fetchone()[0],
    }
    recent = db.execute('''
        SELECT c.*, e.nom, e.prenom, e.ppr
        FROM certificats c JOIN enseignants e ON c.enseignant_id = e.id
        ORDER BY c.created_at DESC LIMIT 6
    ''').fetchall()
    db.close()
    return render_template('index.html', stats=stats, recent=recent)

@app.route('/enseignants')
@login_required
def enseignants():
    search = request.args.get('search', '')
    db = get_db()
    if search:
        rows = db.execute(
            "SELECT * FROM enseignants WHERE nom LIKE ? OR prenom LIKE ? OR ppr LIKE ? ORDER BY nom",
            (f'%{search}%', f'%{search}%', f'%{search}%')
        ).fetchall()
    else:
        rows = db.execute("SELECT * FROM enseignants ORDER BY nom").fetchall()
    db.close()
    return render_template('enseignants.html', enseignants=rows, search=search)

@app.route('/enseignants/ajouter', methods=['POST'])
@login_required
def ajouter_enseignant():
    ppr    = request.form.get('ppr','').strip()
    nom    = request.form.get('nom','').strip().upper()
    prenom = request.form.get('prenom','').strip()
    if not ppr or not nom or not prenom:
        flash('PPR, Nom et Prénom sont obligatoires.', 'error')
        return redirect(url_for('enseignants'))
    try:
        db = get_db()
        db.execute("INSERT INTO enseignants (ppr, nom, prenom) VALUES (?,?,?)", (ppr, nom, prenom))
        db.commit()
        db.close()
        flash(f'Enseignant {prenom} {nom} ajouté avec succès.', 'success')
    except Exception:
        flash('Erreur : ce PPR existe déjà.', 'error')
    return redirect(url_for('enseignants'))

@app.route('/enseignants/<int:id>/modifier', methods=['POST'])
@login_required
def modifier_enseignant(id):
    nom    = request.form.get('nom','').strip().upper()
    prenom = request.form.get('prenom','').strip()
    db = get_db()
    db.execute("UPDATE enseignants SET nom=?, prenom=? WHERE id=?", (nom, prenom, id))
    db.commit()
    db.close()
    flash('Enseignant modifié.', 'success')
    return redirect(url_for('enseignants'))

@app.route('/enseignants/<int:id>/supprimer', methods=['POST'])
@admin_required
def supprimer_enseignant(id):
    db = get_db()
    db.execute("DELETE FROM certificats WHERE enseignant_id=?", (id,))
    db.execute("DELETE FROM enseignants WHERE id=?", (id,))
    db.commit()
    db.close()
    flash('Enseignant supprimé.', 'success')
    return redirect(url_for('enseignants'))

@app.route('/certificats')
@login_required
def certificats():
    type_filter   = request.args.get('type', '')
    statut_filter = request.args.get('statut', '')
    search        = request.args.get('search', '')
    db = get_db()
    query  = '''SELECT c.*, e.nom, e.prenom, e.ppr FROM certificats c
                JOIN enseignants e ON c.enseignant_id = e.id WHERE 1=1'''
    params = []
    if type_filter:
        query += ' AND c.type_certificat=?'
        params.append(type_filter)
    if statut_filter:
        query += ' AND c.statut=?'
        params.append(statut_filter)
    if search:
        query += ' AND (e.nom LIKE ? OR e.prenom LIKE ? OR e.ppr LIKE ?)'
        params += [f'%{search}%', f'%{search}%', f'%{search}%']
    query += ' ORDER BY c.created_at DESC'
    rows        = db.execute(query, params).fetchall()
    enseignants = db.execute("SELECT id, ppr, nom, prenom FROM enseignants ORDER BY nom").fetchall()
    db.close()
    return render_template('certificats.html', certificats=rows,
                           enseignants=enseignants, types=TYPES_CERTIFICATS,
                           statuts=STATUTS_CERTIFICAT,
                           type_filter=type_filter, statut_filter=statut_filter,
                           search=search)

@app.route('/certificats/ajouter', methods=['POST'])
@login_required
def ajouter_certificat():
    eid        = request.form.get('enseignant_id')
    type_c     = request.form.get('type_certificat')
    date_debut = request.form.get('date_debut')
    date_fin   = request.form.get('date_fin') or None
    remarques  = request.form.get('remarques','').strip()
    if not eid or not type_c or not date_debut:
        flash('Enseignant, type et date de début sont obligatoires.', 'error')
        return redirect(request.referrer or url_for('certificats'))
    duree_jours = None
    if date_debut and date_fin:
        try:
            d1 = datetime.strptime(date_debut, '%Y-%m-%d')
            d2 = datetime.strptime(date_fin,   '%Y-%m-%d')
            duree_jours = (d2 - d1).days + 1
        except Exception:
            pass
    db = get_db()
    db.execute(
        "INSERT INTO certificats (enseignant_id, type_certificat, date_debut, date_fin, duree_jours, remarques, statut) VALUES (?,?,?,?,?,?,?)",
        (eid, type_c, date_debut, date_fin, duree_jours, remarques, 'En attente')
    )
    db.commit()
    db.close()
    flash('Certificat enregistré avec succès.', 'success')
    return redirect(request.referrer or url_for('certificats'))

@app.route('/certificats/<int:id>/statut', methods=['POST'])
@login_required
def changer_statut(id):
    nouveau = request.form.get('statut')
    if nouveau not in STATUTS_CERTIFICAT:
        flash('Statut invalide.', 'error')
        return redirect(url_for('certificats'))
    db = get_db()
    db.execute("UPDATE certificats SET statut=? WHERE id=?", (nouveau, id))
    db.commit()
    db.close()
    flash(f'Statut mis à jour : {nouveau}', 'success')
    return redirect(request.referrer or url_for('certificats'))

@app.route('/certificats/<int:id>/supprimer', methods=['POST'])
@admin_required
def supprimer_certificat(id):
    db = get_db()
    db.execute("DELETE FROM certificats WHERE id=?", (id,))
    db.commit()
    db.close()
    flash('Certificat supprimé.', 'success')
    return redirect(url_for('certificats'))

@app.route('/enseignants/<int:id>/fiche')
@login_required
def fiche_enseignant(id):
    db = get_db()
    ens = db.execute("SELECT * FROM enseignants WHERE id=?", (id,)).fetchone()
    if not ens:
        flash('Enseignant introuvable.', 'error')
        return redirect(url_for('enseignants'))
    certs = db.execute(
        "SELECT * FROM certificats WHERE enseignant_id=? ORDER BY date_debut DESC", (id,)
    ).fetchall()
    total_jours = db.execute(
        "SELECT COALESCE(SUM(duree_jours),0) FROM certificats WHERE enseignant_id=?", (id,)
    ).fetchone()[0]
    db.close()
    return render_template('fiche.html', ens=ens, certs=certs,
                           total_jours=total_jours, types=TYPES_CERTIFICATS,
                           statuts=STATUTS_CERTIFICAT)

# ─── Admin: User management ──────────────────────────────────────────────────

@app.route('/admin/users')
@admin_required
def admin_users():
    db = get_db()
    users = db.execute('SELECT * FROM users ORDER BY created_at DESC').fetchall()
    db.close()
    return render_template('admin_users.html', users=users)

@app.route('/admin/users/<int:id>/role', methods=['POST'])
@admin_required
def change_role(id):
    role = request.form.get('role')
    if role not in ('admin', 'user'):
        flash('Rôle invalide.', 'error')
        return redirect(url_for('admin_users'))
    if id == session['user_id']:
        flash('Vous ne pouvez pas modifier votre propre rôle.', 'error')
        return redirect(url_for('admin_users'))
    db = get_db()
    db.execute('UPDATE users SET role=? WHERE id=?', (role, id))
    db.commit()
    db.close()
    flash('Rôle mis à jour.', 'success')
    return redirect(url_for('admin_users'))

@app.route('/admin/users/<int:id>/toggle', methods=['POST'])
@admin_required
def toggle_user(id):
    if id == session['user_id']:
        flash('Vous ne pouvez pas désactiver votre propre compte.', 'error')
        return redirect(url_for('admin_users'))
    db = get_db()
    user = db.execute('SELECT active FROM users WHERE id=?', (id,)).fetchone()
    new_active = 0 if user['active'] else 1
    db.execute('UPDATE users SET active=? WHERE id=?', (new_active, id))
    db.commit()
    db.close()
    flash('Compte mis à jour.', 'success')
    return redirect(url_for('admin_users'))

@app.route('/admin/profile', methods=['GET', 'POST'])
@admin_required
def admin_profile():
    uid = session['user_id']
    db  = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    db.close()
    return render_template('admin_profile.html', user=user)

@app.route('/admin/profile/email', methods=['POST'])
@admin_required
def update_email():
    uid       = session['user_id']
    new_email = request.form.get('email', '').strip().lower()
    password  = request.form.get('password', '').strip()
    if not new_email or not password:
        flash('Email et mot de passe actuels sont obligatoires.', 'error')
        return redirect(url_for('admin_profile'))
    db   = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    if not check_password(user['password_hash'], password):
        db.close()
        flash('Mot de passe incorrect.', 'error')
        return redirect(url_for('admin_profile'))
    existing = db.execute('SELECT id FROM users WHERE email=? AND id!=?', (new_email, uid)).fetchone()
    if existing:
        db.close()
        flash('Cet email est déjà utilisé par un autre compte.', 'error')
        return redirect(url_for('admin_profile'))
    db.execute('UPDATE users SET email=? WHERE id=?', (new_email, uid))
    db.commit()
    db.close()
    flash('Email mis à jour avec succès.', 'success')
    return redirect(url_for('admin_profile'))

@app.route('/admin/profile/password', methods=['POST'])
@admin_required
def update_password():
    uid      = session['user_id']
    old_pw   = request.form.get('old_password', '').strip()
    new_pw   = request.form.get('new_password', '').strip()
    new_pw2  = request.form.get('new_password2', '').strip()
    if not old_pw or not new_pw or not new_pw2:
        flash('Tous les champs sont obligatoires.', 'error')
        return redirect(url_for('admin_profile'))
    if new_pw != new_pw2:
        flash('Les nouveaux mots de passe ne correspondent pas.', 'error')
        return redirect(url_for('admin_profile'))
    if len(new_pw) < 8:
        flash('Le mot de passe doit contenir au moins 8 caractères.', 'error')
        return redirect(url_for('admin_profile'))
    db   = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    if not check_password(user['password_hash'], old_pw):
        db.close()
        flash('Mot de passe actuel incorrect.', 'error')
        return redirect(url_for('admin_profile'))
    db.execute('UPDATE users SET password_hash=? WHERE id=?', (hash_password(new_pw), uid))
    db.commit()
    db.close()
    flash('Mot de passe mis à jour avec succès.', 'success')
    return redirect(url_for('admin_profile'))

@app.route('/admin/users/<int:id>/delete', methods=['POST'])
@admin_required
def delete_user(id):
    if id == session['user_id']:
        flash('Vous ne pouvez pas supprimer votre propre compte.', 'error')
        return redirect(url_for('admin_users'))
    db = get_db()
    db.execute('DELETE FROM users WHERE id=?', (id,))
    db.commit()
    db.close()
    flash('Compte supprimé.', 'success')
    return redirect(url_for('admin_users'))

# ─── API stats ────────────────────────────────────────────────────────────────

@app.route('/api/stats')
@login_required
def api_stats():
    db = get_db()
    by_type       = db.execute("SELECT type_certificat, COUNT(*) as cnt FROM certificats GROUP BY type_certificat").fetchall()
    by_month      = db.execute("SELECT strftime('%Y-%m', date_debut) as mois, COUNT(*) as cnt FROM certificats GROUP BY mois ORDER BY mois").fetchall()
    by_type_jours = db.execute("SELECT type_certificat, COALESCE(SUM(duree_jours),0) as total FROM certificats GROUP BY type_certificat").fetchall()
    by_statut     = db.execute("SELECT statut, COUNT(*) as cnt FROM certificats GROUP BY statut").fetchall()
    db.close()
    return jsonify({
        'by_type':       [dict(r) for r in by_type],
        'by_month':      [dict(r) for r in by_month],
        'by_type_jours': [dict(r) for r in by_type_jours],
        'by_statut':     [dict(r) for r in by_statut],
    })

@app.route('/export/excel')
@login_required
def export_excel():
    db = get_db()
    rows = db.execute('''
        SELECT c.type_certificat, e.ppr, e.nom, e.prenom,
               c.date_debut, c.date_fin, c.duree_jours, c.remarques, c.statut, c.created_at
        FROM certificats c JOIN enseignants e ON c.enseignant_id = e.id
        ORDER BY c.type_certificat, e.nom, e.prenom, c.date_debut
    ''').fetchall()
    db.close()

    data_by_type = {t: [] for t in TYPES_CERTIFICATS}
    for r in rows:
        t = r['type_certificat']
        if t in data_by_type:
            data_by_type[t].append(r)

    TYPE_COLORS = {
        'Certificat de maladie':  'FBBF24',
        'Congé maternité':        '06B6D4',
        'Congé paternel':        '3B82F6',
        'Congé personnel':        '00843D',
        'Absence non justifiée':  'EF4444',
    }

    wb = Workbook()
    wb.remove(wb.active)
    header_font = Font(name='Arial', bold=True, color='FFFFFF', size=11)
    data_font   = Font(name='Arial', size=10)
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left   = Alignment(horizontal='left',   vertical='center', wrap_text=True)
    thin   = Side(style='thin', color='D1D5DB')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    COLUMNS = ['PPR','Nom','Prénom','Date début','Date fin','Durée (j)','Statut','Remarques','Enregistré le']
    COL_WIDTHS = [12,20,18,14,14,10,12,30,18]

    for type_cert in TYPES_CERTIFICATS:
        records = data_by_type[type_cert]
        color   = TYPE_COLORS.get(type_cert, '374151')
        safe_name = type_cert.replace('/', '-')[:31]
        ws = wb.create_sheet(title=safe_name)
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(COLUMNS))
        tc = ws.cell(row=1, column=1, value=f"📋 {type_cert}")
        tc.font=Font(name='Arial',bold=True,color='FFFFFF',size=13); tc.fill=PatternFill('solid',start_color=color); tc.alignment=center
        ws.row_dimensions[1].height=28
        ws.merge_cells(start_row=2,start_column=1,end_row=2,end_column=len(COLUMNS))
        total_j = sum(r['duree_jours'] or 0 for r in records)
        sub=ws.cell(row=2,column=1,value=f"Total: {len(records)} cert. | {total_j} jours | Exporté le {datetime.now().strftime('%d/%m/%Y à %H:%M')}")
        sub.font=Font(name='Arial',italic=True,size=9,color='6B7280'); sub.fill=PatternFill('solid',start_color='F9FAFB'); sub.alignment=left
        for ci, col in enumerate(COLUMNS, 1):
            c=ws.cell(row=3,column=ci,value=col); c.font=header_font; c.fill=PatternFill('solid',start_color='374151'); c.alignment=center; c.border=border
        alt=PatternFill('solid',start_color='F3F4F6')
        for ri,r in enumerate(records, 4):
            rf=PatternFill('solid',start_color='FFFFFF') if ri%2==0 else alt
            for ci,val in enumerate([r['ppr'],r['nom'],r['prenom'],r['date_debut'],r['date_fin'] or '—',r['duree_jours'] or '—',r['statut'],r['remarques'] or '',r['created_at'][:10] if r['created_at'] else ''],1):
                c=ws.cell(row=ri,column=ci,value=val); c.font=data_font; c.fill=rf; c.border=border; c.alignment=left if ci in(8,) else center
        for ci,w in enumerate(COL_WIDTHS,1):
            ws.column_dimensions[get_column_letter(ci)].width=w
        ws.freeze_panes='A4'

    # ─── FEUILLE RÉSUMÉ — Certificats par type ────────────────────────────
    ws_res = wb.create_sheet(title="Résumé — Par type", index=0)

    # En-tête principal bilingual
    ws_res.merge_cells('A1:H1')
    title_cell = ws_res.cell(row=1, column=1,
        value="Résumé des certificats par type — DPENSPS Khénifra")
    title_cell.font      = Font(name='Arial', bold=True, color='FFFFFF', size=13)
    title_cell.fill      = PatternFill('solid', start_color='1A1A14')
    title_cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws_res.row_dimensions[1].height = 32

    ws_res.merge_cells('A2:H2')
    sub_cell = ws_res.cell(row=2, column=1,
        value=f"Exporté le {datetime.now().strftime('%d/%m/%Y à %H:%M')} — DPENSPS Khénifra")
    sub_cell.font      = Font(name='Arial', italic=True, size=9, color='6B7280')
    sub_cell.fill      = PatternFill('solid', start_color='F9FAFB')
    sub_cell.alignment = Alignment(horizontal='center', vertical='center')
    ws_res.row_dimensions[2].height = 18

    # En-têtes colonnes résumé
    RES_COLS = ['Type de certificat', 'Nombre', 'Total jours',
                'Validés', 'En attente', 'Rejetés', 'Moy. jours/cert.', 'Couleur']
    RES_WIDTHS = [32, 10, 12, 10, 12, 10, 16, 10]
    thin2 = Side(style='thin', color='D1D5DB')
    brd2  = Border(left=thin2, right=thin2, top=thin2, bottom=thin2)
    for ci, col in enumerate(RES_COLS, 1):
        c = ws_res.cell(row=3, column=ci, value=col)
        c.font      = Font(name='Arial', bold=True, color='FFFFFF', size=11)
        c.fill      = PatternFill('solid', start_color='374151')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        c.border    = brd2
        ws_res.column_dimensions[get_column_letter(ci)].width = RES_WIDTHS[ci-1]
    ws_res.row_dimensions[3].height = 22

    # Données résumé par type
    alt_res = PatternFill('solid', start_color='F3F4F6')
    for ri, type_cert in enumerate(TYPES_CERTIFICATS, 4):
        recs  = data_by_type[type_cert]
        nb    = len(recs)
        jours = sum(r['duree_jours'] or 0 for r in recs)
        valides    = sum(1 for r in recs if r['statut'] == 'Validé')
        en_attente = sum(1 for r in recs if r['statut'] == 'En attente')
        rejetes    = sum(1 for r in recs if r['statut'] == 'Rejeté')
        moy   = round(jours / nb, 1) if nb else 0
        color_hex = TYPE_COLORS.get(type_cert, '374151')
        fill_row  = PatternFill('solid', start_color='FFFFFF') if ri % 2 == 0 else alt_res

        row_vals = [type_cert, nb, jours, valides, en_attente, rejetes, moy, '']
        for ci, val in enumerate(row_vals, 1):
            c = ws_res.cell(row=ri, column=ci, value=val)
            c.font      = Font(name='Arial', size=10)
            c.fill      = fill_row
            c.border    = brd2
            c.alignment = Alignment(horizontal='left' if ci==1 else 'center', vertical='center')
        # Color swatch in last column
        swatch = ws_res.cell(row=ri, column=8, value='')
        swatch.fill   = PatternFill('solid', start_color=color_hex)
        swatch.border = brd2
        ws_res.row_dimensions[ri].height = 18

    # Ligne TOTAL
    total_row = len(TYPES_CERTIFICATS) + 4
    all_recs = [r for recs in data_by_type.values() for r in recs]
    tot_nb    = len(all_recs)
    tot_j     = sum(r['duree_jours'] or 0 for r in all_recs)
    tot_val   = sum(1 for r in all_recs if r['statut'] == 'Validé')
    tot_att   = sum(1 for r in all_recs if r['statut'] == 'En attente')
    tot_rej   = sum(1 for r in all_recs if r['statut'] == 'Rejeté')
    tot_moy   = round(tot_j / tot_nb, 1) if tot_nb else 0

    ws_res.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=1)
    total_vals = ['TOTAL', tot_nb, tot_j, tot_val, tot_att, tot_rej, tot_moy, '']
    for ci, val in enumerate(total_vals, 1):
        c = ws_res.cell(row=total_row, column=ci, value=val)
        c.font      = Font(name='Arial', bold=True, color='FFFFFF', size=11)
        c.fill      = PatternFill('solid', start_color='1A1A14')
        c.alignment = Alignment(horizontal='center', vertical='center')
        c.border    = brd2
    ws_res.row_dimensions[total_row].height = 22
    ws_res.freeze_panes = 'A4'

    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    return send_file(buf, as_attachment=True,
                     download_name=f"certificats_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                     mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

if __name__ == '__main__':
    from dashboard import create_dash_app
    init_db()
    create_dash_app(app)
    app.run(debug=True, port=5000)
