# GestCert — DPENSPS Khénifra
## Système Intelligent de Gestion des Certificats des Enseignants

---

## 🚀 Installation & Démarrage

### 1. Prérequis
- Python 3.9+
- pip

### 2. Installer les dépendances
```bash
pip install -r requirements.txt
```

### 3. (Optionnel) Insérer des données de test
```bash
python seed.py
```

### 4. Lancer l'application
```bash
python main.py
```

### 5. Accès
- **Application principale** : http://localhost:5000
- **Dashboard analytique** : http://localhost:5000/dashboard/

---

## 📁 Structure du projet

```
edu_cert/
├── main.py            # Point d'entrée principal (Flask + Dash)
├── app.py             # Routes et logique Flask
├── dashboard.py       # Dashboard Dash / Plotly
├── database.py        # Modèle de base de données SQLite
├── seed.py            # Données de test
├── requirements.txt
├── edu_cert.db        # Base SQLite (créée automatiquement)
└── templates/
    ├── base.html
    ├── index.html
    ├── enseignants.html
    ├── certificats.html
    ├── fiche.html
    ├── _badge_type.html
    └── _badge_statut.html
```

---

## 🎯 Fonctionnalités

### Gestion des Enseignants
- Ajouter / Modifier / Supprimer un enseignant
- Champs : **PPT** (identifiant unique), **Nom**, **Prénom**, Grade, Matière
- Recherche par nom ou PPT
- Fiche individuelle avec historique complet

### Types de Certificats gérés
| Type | Description |
|------|-------------|
| 🏥 Certificat de maladie | Arrêt maladie avec justificatif |
| 👶 Congé maternité | 98 jours pour les enseignantes |
| 👨‍👶 Congé paternité | 3 jours pour les pères |
| 🏖️ Congé personnel | Motif personnel, durée variable |
| ⚠️ Absence non justifiée | Sans justificatif |

### Dashboard Analytique (Dash/Plotly)
- Répartition en camembert par type
- Évolution mensuelle (graphe en barres empilées)
- Statut des dossiers
- Top 10 enseignants par jours d'absence
- KPIs en temps réel

---

## 🗄️ Base de données (SQLite)

### Table `enseignants`
| Champ | Type | Description |
|-------|------|-------------|
| id | INTEGER | Clé primaire |
| ppt | TEXT | Identifiant unique |
| nom | TEXT | Nom de famille (majuscule) |
| prenom | TEXT | Prénom |
| grade | TEXT | Grade professionnel |
| matiere | TEXT | Matière enseignée |

### Table `certificats`
| Champ | Type | Description |
|-------|------|-------------|
| id | INTEGER | Clé primaire |
| enseignant_id | INTEGER | FK → enseignants |
| type_certificat | TEXT | Type parmi les 5 définis |
| date_debut | TEXT | Date début (YYYY-MM-DD) |
| date_fin | TEXT | Date fin (optionnel) |
| nb_jours | INTEGER | Calculé automatiquement |
| motif | TEXT | Motif de la demande |
| statut | TEXT | En cours / Approuvé / Refusé / Terminé |
| observations | TEXT | Notes complémentaires |
