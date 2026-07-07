import sqlite3
import hashlib
import os

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def create_database():
    DB_PATH = os.path.join(os.path.dirname(__file__), "stock_v4.db")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Table produits
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS produits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nom TEXT NOT NULL,
        reference TEXT NOT NULL,
        stock INTEGER DEFAULT 0,
        stock_min INTEGER DEFAULT 0,
        categorie TEXT DEFAULT 'Autre',
        entrepot TEXT DEFAULT 'Principal'
    )
    """)

    # Table mouvements
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mouvements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        produit_id INTEGER NOT NULL,
        type TEXT NOT NULL,
        quantite INTEGER NOT NULL,
        date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Table alertes email
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alertes_email (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL,
        actif INTEGER DEFAULT 1
    )
    """)

    # Table utilisateurs
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS utilisateurs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT DEFAULT 'operateur',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Table smtp_config
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS smtp_config (
        id INTEGER PRIMARY KEY,
        server TEXT,
        port INTEGER,
        username TEXT,
        password TEXT,
        use_tls INTEGER DEFAULT 1
    )
    """)

    # Insérer utilisateurs par défaut
    cursor.execute("SELECT COUNT(*) FROM utilisateurs")
    if cursor.fetchone()[0] == 0:
        admin_hash = hash_password("admin123")
        op_hash = hash_password("operateur123")
        cursor.execute("INSERT INTO utilisateurs (username, password_hash, role) VALUES (?, ?, ?)", 
                      ("admin", admin_hash, "admin"))
        cursor.execute("INSERT INTO utilisateurs (username, password_hash, role) VALUES (?, ?, ?)", 
                      ("operateur", op_hash, "operateur"))

    conn.commit()
    conn.close()
    print("✅ Base créée ! admin/admin123 | operateur/operateur123")

create_database()