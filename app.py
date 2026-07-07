import streamlit as st
import sqlite3
from datetime import datetime
import pandas as pd
from io import BytesIO
import hashlib
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

# --- CONFIGURATION PAGE ---
st.set_page_config(
    page_title="Smart Logistics - Eleonetech", 
    page_icon="🏭", 
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- CSS PERSONNALISÉ ---
st.markdown("""
<style>
    @media (max-width: 768px) {
        .main-header { font-size: 1.5rem !important; }
        .eleonetech-logo { font-size: 1rem !important; }
    }
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
    }
    .eleonetech-logo {
        font-size: 1.5rem;
        font-weight: bold;
        color: #ff6b35;
        text-align: center;
        padding: 10px;
        border: 2px solid #ff6b35;
        border-radius: 10px;
        margin-bottom: 20px;
    }
    .alert-box {
        background-color: #ffebee;
        border-left: 5px solid #f44336;
        padding: 10px;
        border-radius: 5px;
    }
    .security-info {
        background-color: #e3f2fd;
        border-left: 5px solid #2196f3;
        padding: 10px;
        border-radius: 5px;
        margin-bottom: 15px;
    }
    .deploy-info {
        background-color: #e8f5e9;
        border-left: 5px solid #4caf50;
        padding: 10px;
        border-radius: 5px;
        margin-bottom: 15px;
    }
</style>
""", unsafe_allow_html=True)

# --- CHEMIN BASE DE DONNÉES ---
DB_PATH = os.path.join(os.path.dirname(__file__), "stock_v4.db")

# --- CRÉATION AUTOMATIQUE DES TABLES (au démarrage) ---
def init_database():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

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

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mouvements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        produit_id INTEGER NOT NULL,
        type TEXT NOT NULL,
        quantite INTEGER NOT NULL,
        date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alertes_email (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL,
        actif INTEGER DEFAULT 1
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS utilisateurs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT DEFAULT 'operateur',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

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

    cursor.execute("CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY, username TEXT, action TEXT, details TEXT, timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")

    # Insérer utilisateurs par défaut si vide
    cursor.execute("SELECT COUNT(*) FROM utilisateurs")
    if cursor.fetchone()[0] == 0:
        admin_hash = hashlib.sha256("admin123".encode()).hexdigest()
        op_hash = hashlib.sha256("operateur123".encode()).hexdigest()
        cursor.execute("INSERT INTO utilisateurs (username, password_hash, role) VALUES (?, ?, ?)", 
                      ("admin", admin_hash, "admin"))
        cursor.execute("INSERT INTO utilisateurs (username, password_hash, role) VALUES (?, ?, ?)", 
                      ("operateur", op_hash, "operateur"))

    conn.commit()
    conn.close()

# Initialiser la base au démarrage
init_database()

# --- FONCTIONS ---
def get_db_connection():
    return sqlite3.connect(DB_PATH)

def verify_user(username, password):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash, role FROM utilisateurs WHERE username = ?", (username,))
    result = cursor.fetchone()
    conn.close()
    if result:
        stored_hash, role = result
        if stored_hash == hashlib.sha256(password.encode()).hexdigest():
            return True, role
    return False, None

def get_all_produits():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM produits ORDER BY reference")
    produits = cursor.fetchall()
    conn.close()
    return produits

def get_produit_by_id(produit_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM produits WHERE id = ?", (produit_id,))
    produit = cursor.fetchone()
    conn.close()
    return produit

def update_stock(produit_id, new_stock):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE produits SET stock = ? WHERE id = ?", (new_stock, produit_id))
    conn.commit()
    conn.close()

def add_mouvement(produit_id, type_mouv, quantite):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO mouvements (produit_id, type, quantite) VALUES (?, ?, ?)", (produit_id, type_mouv, quantite))
    conn.commit()
    conn.close()

def get_mouvements(date_debut=None, date_fin=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    query = "SELECT m.id, p.nom, p.reference, m.type, m.quantite, m.date FROM mouvements m JOIN produits p ON m.produit_id = p.id WHERE 1=1"
    params = []
    if date_debut:
        query += " AND date(m.date) >= ?"
        params.append(date_debut)
    if date_fin:
        query += " AND date(m.date) <= ?"
        params.append(date_fin)
    query += " ORDER BY m.date DESC"
    cursor.execute(query, params)
    mouvements = cursor.fetchall()
    conn.close()
    return mouvements

def delete_produit(produit_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM produits WHERE id = ?", (produit_id,))
    conn.commit()
    conn.close()

def update_produit(produit_id, nom, reference, stock, stock_min, categorie, entrepot):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE produits SET nom = ?, reference = ?, stock = ?, stock_min = ?, categorie = ?, entrepot = ? WHERE id = ?", (nom, reference, stock, stock_min, categorie, entrepot, produit_id))
    conn.commit()
    conn.close()

def add_produit(nom, reference, stock, stock_min, categorie, entrepot):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO produits (nom, reference, stock, stock_min, categorie, entrepot) VALUES (?, ?, ?, ?, ?, ?)", (nom, reference, stock, stock_min, categorie, entrepot))
    conn.commit()
    conn.close()

def get_next_btu_reference():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT reference FROM produits WHERE reference LIKE 'BTU-%' ORDER BY reference DESC LIMIT 1")
    result = cursor.fetchone()
    conn.close()
    if result:
        last_num = int(result[0].replace("BTU-", ""))
        return f"BTU-{last_num + 1:03d}"
    return "BTU-001"

def get_alertes_email():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT email FROM alertes_email WHERE actif = 1")
    emails = [row[0] for row in cursor.fetchall()]
    conn.close()
    return emails

def add_alerte_email(email):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO alertes_email (email) VALUES (?)", (email,))
    conn.commit()
    conn.close()

def get_entrepots():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT entrepot FROM produits")
    entrepots = [row[0] for row in cursor.fetchall()]
    conn.close()
    return entrepots if entrepots else ["Principal"]

def log_action(username, action, details):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO audit_log (username, action, details) VALUES (?, ?, ?)", (username, action, details))
    conn.commit()
    conn.close()

def send_email_alert(to_emails, subject, body):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT server, port, username, password, use_tls FROM smtp_config WHERE id = 1")
        config = cursor.fetchone()
        conn.close()
        
        if not config:
            return False, "Configuration SMTP non définie"
        
        server, port, username, password, use_tls = config
        
        msg = MIMEMultipart()
        msg['From'] = username
        msg['To'] = ", ".join(to_emails)
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))
        
        with smtplib.SMTP(server, port) as s:
            if use_tls:
                s.starttls()
            s.login(username, password)
            s.send_message(msg)
        
        return True, "Email envoyé avec succès"
    except Exception as e:
        return False, str(e)

def save_smtp_config(server, port, username, password, use_tls=True):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM smtp_config WHERE id = 1")
    cursor.execute("INSERT INTO smtp_config (id, server, port, username, password, use_tls) VALUES (1, ?, ?, ?, ?, ?)",
                  (server, port, username, password, 1 if use_tls else 0))
    conn.commit()
    conn.close()

def get_smtp_config():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT server, port, username, password, use_tls FROM smtp_config WHERE id = 1")
    result = cursor.fetchone()
    conn.close()
    return result

# --- SESSION ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "username" not in st.session_state:
    st.session_state.username = ""
if "role" not in st.session_state:
    st.session_state.role = ""

# --- LOGIN ---
if not st.session_state.logged_in:
    st.markdown('<p class="eleonetech-logo">🏭 E L E O N E T E C H</p>', unsafe_allow_html=True)
    st.subheader("🔐 Smart Logistics - Connexion")
    
    st.markdown("""
    <div class="security-info">
        <b>🔒 Sécurité renforcée</b><br>
        • Mots de passe hashés (SHA-256)<br>
        • Deux rôles : Admin & Opérateur<br>
        • Journal d'audit des actions
    </div>
    """, unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        username = st.text_input("Nom d'utilisateur")
        password = st.text_input("Mot de passe", type="password")
        
        if st.button("Se connecter", use_container_width=True):
            valid, role = verify_user(username, password)
            if valid:
                st.session_state.logged_in = True
                st.session_state.username = username
                st.session_state.role = role
                log_action(username, "LOGIN", "Connexion réussie")
                st.success("✅ Connecté !")
                st.rerun()
            else:
                st.error("❌ Identifiants incorrects")
                log_action(username, "LOGIN_FAILED", "Tentative échouée")
    
    st.divider()
    st.info("""
    **Comptes de démo :**
    - 👤 **admin** / `admin123` (accès complet)
    - 👷 **operateur** / `operateur123` (entrées/sorties uniquement)
    """)
    
    st.markdown("""
    <div class="deploy-info">
        <b>🌐 Prêt pour le déploiement</b><br>
        Cette application peut être publiée sur :<br>
        • <b>Streamlit Cloud</b> (gratuit)<br>
        • <b>Heroku</b><br>
        • <b>AWS / Azure</b>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

# --- SIDEBAR ---
with st.sidebar:
    st.markdown('<p class="eleonetech-logo">🏭 E L E O N E T E C H</p>', unsafe_allow_html=True)
    st.write("📦 Smart Logistics Flow Manager")
    st.write(f"👤 Connecté : **{st.session_state.username}** ({st.session_state.role})")
    
    if st.button("🚪 Déconnexion", use_container_width=True):
        log_action(st.session_state.username, "LOGOUT", "Déconnexion")
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.session_state.role = ""
        st.rerun()
    
    st.divider()
    
    if st.session_state.role == "admin":
        st.subheader("📧 Alertes Email")
        emails = get_alertes_email()
        if emails:
            st.write("Emails actifs :")
            for e in emails:
                st.write(f"• {e}")
        else:
            st.write("Aucun email configuré")
        
        new_email = st.text_input("Ajouter un email")
        if st.button("➕ Ajouter email"):
            if new_email and "@" in new_email:
                add_alerte_email(new_email)
                log_action(st.session_state.username, "ADD_EMAIL", f"Email: {new_email}")
                st.success("✅ Email ajouté !")
                st.rerun()
            else:
                st.error("❌ Email invalide")
        
        st.divider()
    
    st.caption("© 2026 Eleonetech - Supply Chain")

# --- HEADER ---
st.markdown('<p class="main-header">📦 Smart Logistics Flow Manager</p>', unsafe_allow_html=True)
st.write("Système de gestion de stock - Eleonetech")

# --- ONGLETS ---
tabs = ["📦 Stock", "➕ Ajouter", "🔄 Mouvements", "📊 Dashboard"]
if st.session_state.role == "admin":
    tabs += ["🏭 Entrepôts", "📤 Export", "📋 Audit", "⚙️ Config"]

tab_objects = st.tabs(tabs)

# ==================== TAB 1 : STOCK ====================
with tab_objects[0]:
    st.subheader("📦 Stock actuel")
    
    produits = get_all_produits()
    
    if produits:
        col1, col2, col3 = st.columns(3)
        with col1:
            search_term = st.text_input("🔍 Rechercher")
        with col2:
            categories = list(set([p[5] if len(p) > 5 else "Autre" for p in produits]))
            cat_filter = st.selectbox("🏷️ Catégorie", ["Toutes"] + categories)
        with col3:
            entrepots = get_entrepots()
            ent_filter = st.selectbox("🏭 Entrepôt", ["Tous"] + entrepots)
        
        data = []
        alertes = []
        for p in produits:
            cat = p[5] if len(p) > 5 else "Autre"
            ent = p[6] if len(p) > 6 else "Principal"
            
            if search_term and search_term.lower() not in p[1].lower() and search_term.lower() not in p[2].lower():
                continue
            if cat_filter != "Toutes" and cat != cat_filter:
                continue
            if ent_filter != "Tous" and ent != ent_filter:
                continue
            
            alert = "🔴 CRITIQUE" if p[3] <= p[4] else "🟢 OK"
            if p[3] <= p[4]:
                alertes.append(f"**{p[1]}** ({p[2]}) - Stock: {p[3]} / Min: {p[4]} - Entrepôt: {ent}")
            
            data.append({
                "ID": p[0],
                "Nom": p[1],
                "Référence": p[2],
                "Stock": f"{alert} {p[3]}",
                "Stock Min": p[4],
                "Catégorie": cat,
                "Entrepôt": ent
            })
        
        if alertes:
            st.markdown('<div class="alert-box">', unsafe_allow_html=True)
            st.subheader("⚠️ ALERTES STOCK CRITIQUE")
            for a in alertes:
                st.error(a)
            st.markdown('</div>', unsafe_allow_html=True)
            st.divider()
        
        if data:
            st.table(data)
        else:
            st.info("Aucun résultat trouvé.")
    else:
        st.info("Aucun composant enregistré.")

# ==================== TAB 2 : AJOUTER (ADMIN) ====================
if st.session_state.role == "admin":
    with tab_objects[1]:
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("➕ Ajouter un composant BTU")
            
            with st.form("formulaire_ajout_btu"):
                nom = st.text_input("Nom du composant")
                reference_auto = get_next_btu_reference()
                st.info(f"📌 Référence auto : **{reference_auto}**")
                
                col_a, col_b = st.columns(2)
                with col_a:
                    stock = st.number_input("Stock initial", min_value=0, step=1)
                with col_b:
                    stock_min = st.number_input("Stock minimum", min_value=0, step=1)
                
                categorie = st.selectbox("🏷️ Catégorie", 
                    ["Résistance", "Condensateur", "PCB", "Connecteur", "Relais", "Microcontrôleur", "Transistor", "Diode", "Autre"])
                
                entrepots = get_entrepots()
                entrepot = st.selectbox("🏭 Entrepôt", entrepots + ["Nouveau..."])
                if entrepot == "Nouveau...":
                    entrepot = st.text_input("Nom du nouvel entrepôt")
                
                submitted = st.form_submit_button("➕ Ajouter le composant BTU", use_container_width=True)

                if submitted:
                    if nom:
                        add_produit(nom, reference_auto, stock, stock_min, categorie, entrepot or "Principal")
                        log_action(st.session_state.username, "ADD_PRODUCT", f"{reference_auto} - {nom}")
                        st.success(f"✅ Composant '{nom}' ajouté avec référence {reference_auto} !")
                        st.rerun()
                    else:
                        st.error("❌ Veuillez remplir le nom du composant.")
        
        with col2:
            st.subheader("⚙️ Modifier ou Supprimer")
            
            produits = get_all_produits()
            if produits:
                produit_choices = {f"{p[1]} ({p[2]})": p[0] for p in produits}
                selected = st.selectbox("Choisir un composant", list(produit_choices.keys()))
                produit_id = produit_choices[selected]
                
                produit = get_produit_by_id(produit_id)
                cat = produit[5] if len(produit) > 5 else "Autre"
                ent = produit[6] if len(produit) > 6 else "Principal"
                
                new_nom = st.text_input("Nom", value=produit[1])
                new_ref = st.text_input("Référence", value=produit[2])
                
                col_a, col_b = st.columns(2)
                with col_a:
                    new_stock = st.number_input("Stock", value=produit[3], min_value=0, step=1)
                with col_b:
                    new_stock_min = st.number_input("Stock min", value=produit[4], min_value=0, step=1)
                
                new_cat = st.selectbox("Catégorie", 
                    ["Résistance", "Condensateur", "PCB", "Connecteur", "Relais", "Microcontrôleur", "Transistor", "Diode", "Autre"],
                    index=["Résistance", "Condensateur", "PCB", "Connecteur", "Relais", "Microcontrôleur", "Transistor", "Diode", "Autre"].index(cat) if cat in ["Résistance", "Condensateur", "PCB", "Connecteur", "Relais", "Microcontrôleur", "Transistor", "Diode", "Autre"] else 8)
                
                entrepots = get_entrepots()
                new_ent = st.selectbox("Entrepôt", entrepots + ["Nouveau..."], 
                    index=entrepots.index(ent) if ent in entrepots else 0)
                if new_ent == "Nouveau...":
                    new_ent = st.text_input("Nouvel entrepôt")
                
                col_x, col_y = st.columns(2)
                with col_x:
                    if st.button("💾 Mettre à jour", use_container_width=True):
                        update_produit(produit_id, new_nom, new_ref, new_stock, new_stock_min, new_cat, new_ent or ent)
                        log_action(st.session_state.username, "UPDATE_PRODUCT", f"{new_ref} - {new_nom}")
                        st.success("✅ Mis à jour !")
                        st.rerun()
                with col_y:
                    if st.button("🗑️ Supprimer", type="primary", use_container_width=True):
                        delete_produit(produit_id)
                        log_action(st.session_state.username, "DELETE_PRODUCT", f"{produit[2]} - {produit[1]}")
                        st.success("🗑️ Supprimé !")
                        st.rerun()

# ==================== TAB 3 : MOUVEMENTS ====================
mouv_idx = 2 if st.session_state.role == "admin" else 1
with tab_objects[mouv_idx]:
    st.subheader("🔄 Gestion des mouvements")
    
    produits = get_all_produits()
    
    if produits:
        produit_choices = {f"{p[1]} ({p[2]}) - Stock: {p[3]} - {p[6] if len(p) > 6 else 'Principal'}": p[0] for p in produits}
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### 📥 Entrée de stock")
            selected_entree = st.selectbox("Produit", list(produit_choices.keys()), key="entree")
            produit_id_entree = produit_choices[selected_entree]
            qte_entree = st.number_input("Quantité reçue", min_value=1, step=1, key="qte_entree")
            
            if st.button("➕ Valider l'entrée", use_container_width=True):
                produit = get_produit_by_id(produit_id_entree)
                new_stock = produit[3] + qte_entree
                update_stock(produit_id_entree, new_stock)
                add_mouvement(produit_id_entree, "Entrée", qte_entree)
                log_action(st.session_state.username, "STOCK_IN", f"{produit[2]} +{qte_entree}")
                st.success(f"✅ Entrée de {qte_entree} unités enregistrée !")
                st.rerun()
        
        with col2:
            st.markdown("### 📤 Sortie de stock")
            selected_sortie = st.selectbox("Produit", list(produit_choices.keys()), key="sortie")
            produit_id_sortie = produit_choices[selected_sortie]
            qte_sortie = st.number_input("Quantité utilisée", min_value=1, step=1, key="qte_sortie")
            
            if st.button("➖ Valider la sortie", use_container_width=True):
                produit = get_produit_by_id(produit_id_sortie)
                if produit[3] >= qte_sortie:
                    new_stock = produit[3] - qte_sortie
                    update_stock(produit_id_sortie, new_stock)
                    add_mouvement(produit_id_sortie, "Sortie", qte_sortie)
                    log_action(st.session_state.username, "STOCK_OUT", f"{produit[2]} -{qte_sortie}")
                    
                    if new_stock <= produit[4]:
                        emails = get_alertes_email()
                        if emails:
                            success, msg = send_email_alert(
                                emails,
                                f"⚠️ ALERTE STOCK - {produit[1]}",
                                f"Stock critique détecté :\n\nProduit : {produit[1]} ({produit[2]})\nStock actuel : {new_stock}\nStock minimum : {produit[4]}\nEntrepôt : {produit[6] if len(produit) > 6 else 'Principal'}\n\nAction requise : Réapprovisionnement urgent !"
                            )
                            if success:
                                st.success(f"📧 Email d'alerte envoyé à {', '.join(emails)} !")
                            else:
                                st.warning(f"⚠️ Email non envoyé : {msg}")
                        else:
                            st.warning(f"⚠️ STOCK CRITIQUE pour {produit[1]} ! Configurez un email et le SMTP.")
                    
                    st.success(f"✅ Sortie de {qte_sortie} unités enregistrée !")
                    st.rerun()
                else:
                    st.error(f"❌ Stock insuffisant ! Stock actuel: {produit[3]}")
        
        st.divider()
        st.subheader("📜 Historique des mouvements")
        
        col1, col2 = st.columns(2)
        with col1:
            date_debut = st.date_input("Date début", value=None)
        with col2:
            date_fin = st.date_input("Date fin", value=None)
        
        date_debut_str = date_debut.strftime("%Y-%m-%d") if date_debut else None
        date_fin_str = date_fin.strftime("%Y-%m-%d") if date_fin else None
        
        mouvements = get_mouvements(date_debut_str, date_fin_str)
        
        if mouvements:
            hist_data = []
            for m in mouvements:
                icon = "📥" if m[3] == "Entrée" else "📤"
                hist_data.append({
                    "Date": m[5],
                    "Produit": m[1],
                    "Référence": m[2],
                    "Type": f"{icon} {m[3]}",
                    "Quantité": m[4]
                })
            st.table(hist_data)
        else:
            st.info("Aucun mouvement pour cette période.")
    else:
        st.info("Ajoutez d'abord des produits.")

# ==================== TAB 4 : DASHBOARD ====================
dash_idx = 3 if st.session_state.role == "admin" else 2
with tab_objects[dash_idx]:
    st.subheader("📊 Tableau de bord Eleonetech")
    
    produits = get_all_produits()
    
    if produits:
        total = len(produits)
        stock_faible = sum(1 for p in produits if p[3] <= p[4])
        stock_total = sum(p[3] for p in produits)
        
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("📦 Total composants", total)
        col2.metric("⚠️ Stock faible", stock_faible)
        col3.metric("📊 Quantité totale", stock_total)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT SUM(quantite) FROM mouvements WHERE type = 'Sortie'")
        conso = cursor.fetchone()[0] or 0
        conn.close()
        col4.metric("📉 Consommation totale", f"{conso} unités")
        
        if stock_faible > 0:
            st.subheader("🔴 Alertes de stock critique")
            for p in produits:
                if p[3] <= p[4]:
                    ent = p[6] if len(p) > 6 else "Principal"
                    st.error(f"**{p[1]}** ({p[2]}) — Stock: {p[3]} / Min: {p[4]} — Entrepôt: {ent}")
        
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("📈 Stock par produit")
            chart_data = {p[1]: p[3] for p in produits}
            st.bar_chart(chart_data)
        
        with col2:
            st.subheader("📊 Stock par catégorie")
            cat_data = {}
            for p in produits:
                cat = p[5] if len(p) > 5 else "Autre"
                cat_data[cat] = cat_data.get(cat, 0) + p[3]
            st.bar_chart(cat_data)
        
        st.subheader("🏭 Répartition par entrepôt")
        ent_data = {}
        for p in produits:
            ent = p[6] if len(p) > 6 else "Principal"
            ent_data[ent] = ent_data.get(ent, 0) + p[3]
        st.bar_chart(ent_data)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.nom, SUM(m.quantite) as total
            FROM mouvements m
            JOIN produits p ON m.produit_id = p.id
            WHERE m.type = 'Sortie'
            GROUP BY p.nom
            ORDER BY total DESC
            LIMIT 5
        """)
        top_conso = cursor.fetchall()
        conn.close()
        
        if top_conso:
            st.subheader("🔥 Top produits consommés")
            top_data = {p[0]: p[1] for p in top_conso}
            st.bar_chart(top_data)
    else:
        st.info("Pas de données disponibles.")

# ==================== TAB 5 : ENTREPÔTS (ADMIN) ====================
if st.session_state.role == "admin":
    with tab_objects[4]:
        st.subheader("🏭 Gestion des entrepôts")
        
        entrepots = get_entrepots()
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.write("### Entrepôts existants")
            for e in entrepots:
                with st.container():
                    st.write(f"🏭 **{e}**")
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    cursor.execute("SELECT COUNT(*), SUM(stock) FROM produits WHERE entrepot = ?", (e,))
                    count, total_stock = cursor.fetchone()
                    conn.close()
                    st.write(f"   • {count} produits | Stock total: {total_stock or 0}")
                    st.divider()
        
        with col2:
            st.write("### Vue par entrepôt")
            selected_ent = st.selectbox("Choisir un entrepôt", entrepots)
            
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM produits WHERE entrepot = ? ORDER BY reference", (selected_ent,))
            produits_ent = cursor.fetchall()
            conn.close()
            
            if produits_ent:
                data = []
                for p in produits_ent:
                    alert = "🔴" if p[3] <= p[4] else "🟢"
                    data.append({
                        "Référence": p[2],
                        "Nom": p[1],
                        "Stock": f"{alert} {p[3]}",
                        "Min": p[4],
                        "Catégorie": p[5] if len(p) > 5 else "Autre"
                    })
                st.table(data)
            else:
                st.info("Aucun produit dans cet entrepôt.")

# ==================== TAB 6 : EXPORT (ADMIN) ====================
if st.session_state.role == "admin":
    with tab_objects[5]:
        st.subheader("📤 Exporter les données Eleonetech")
        
        produits = get_all_produits()
        
        if produits:
            df_stock = pd.DataFrame(produits, columns=["ID", "Nom", "Référence", "Stock", "Stock Min", "Catégorie", "Entrepôt"])
            
            csv_buffer = BytesIO()
            df_stock.to_csv(csv_buffer, index=False, encoding='utf-8-sig')
            csv_buffer.seek(0)
            
            st.download_button(
                label="📥 Télécharger le stock BTU (CSV)",
                data=csv_buffer.getvalue(),
                file_name=f"Eleonetech_Stock_BTU_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
                use_container_width=True
            )
            
            st.write("📋 Aperçu du stock BTU :")
            st.dataframe(df_stock, use_container_width=True)
            
            st.write("### 📊 Statistiques rapides")
            col1, col2, col3 = st.columns(3)
            col1.metric("Produits BTU", len(df_stock))
            col2.metric("Entrepôts", df_stock['Entrepôt'].nunique())
            col3.metric("Stock total", int(df_stock['Stock'].sum()))
        else:
            st.info("Aucune donnée à exporter.")

# ==================== TAB 7 : AUDIT (ADMIN) ====================
if st.session_state.role == "admin":
    with tab_objects[6]:
        st.subheader("📋 Journal d'audit")
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT 100")
        logs = cursor.fetchall()
        conn.close()
        
        if logs:
            log_data = []
            for log in logs:
                log_data.append({
                    "Date": log[4],
                    "Utilisateur": log[1],
                    "Action": log[2],
                    "Détails": log[3]
                })
            st.table(log_data)
        else:
            st.info("Aucune action enregistrée.")

# ==================== TAB 8 : CONFIG SMTP (ADMIN) ====================
if st.session_state.role == "admin":
    with tab_objects[7]:
        st.subheader("⚙️ Configuration SMTP (Emails)")
        
        config = get_smtp_config()
        
        with st.form("smtp_config"):
            st.write("### Paramètres du serveur email")
            
            server = st.text_input("Serveur SMTP", value=config[0] if config else "smtp.gmail.com")
            port = st.number_input("Port", value=config[1] if config else 587, min_value=1, max_value=65535)
            username = st.text_input("Email", value=config[2] if config else "")
            password = st.text_input("Mot de passe / App Password", type="password", value=config[3] if config else "")
            use_tls = st.checkbox("Utiliser TLS", value=True if not config or config[4] else False)
            
            st.info("""
            **Exemples de configuration :**
            - **Gmail** : smtp.gmail.com:587 + App Password
            - **Outlook** : smtp.office365.com:587
            - **Yahoo** : smtp.mail.yahoo.com:587
            """)
            
            if st.form_submit_button("💾 Sauvegarder la configuration"):
                save_smtp_config(server, port, username, password, use_tls)
                st.success("✅ Configuration SMTP sauvegardée !")
                st.rerun()
        
        st.divider()
        st.write("### 📧 Test d'envoi")
        test_email = st.text_input("Email de test")
        if st.button("Envoyer un email de test"):
            if test_email and "@" in test_email:
                success, msg = send_email_alert(
                    [test_email],
                    "Test Smart Logistics - Eleonetech",
                    "Ceci est un email de test de votre système de gestion de stock.\n\nSi vous recevez ce message, la configuration SMTP fonctionne correctement !"
                )
                if success:
                    st.success(f"✅ Email de test envoyé à {test_email} !")
                else:
                    st.error(f"❌ Erreur : {msg}")
            else:
                st.error("❌ Email invalide")