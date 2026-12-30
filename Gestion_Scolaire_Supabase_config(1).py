"""Application locale de gestion des frais scolaires.
Installation : pip install flask reportlab
Lancement : python app_amelioree.py
Identifiants initiaux : admin / ChangeMoi123!
Modifiez ADMIN_PASSWORD et FLASK_SECRET_KEY dans vos variables d'environnement avant usage réel.
"""
import io, os, secrets, sqlite3, uuid
from datetime import date
from functools import wraps
from flask import Flask, g, request, redirect, render_template_string, session, flash, abort, send_file
from reportlab.lib.pagesizes import A5
from reportlab.pdfgen import canvas

# Configuration Supabase (les clés sensibles sont chargées depuis l’environnement)
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://tnqwknvelheryrqmhymm.supabase.co")
SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_TYQfSvqe6QXQyCfXOgIIaQ_wZTR161C")
# NE PAS inscrire la clé secrète directement dans le code ni la partager.
SUPABASE_SECRET_KEY = os.environ.get("SUPABASE_SECRET_KEY", "")
SUPABASE_JWKS_URL = os.environ.get("SUPABASE_JWKS_URL", f"{SUPABASE_URL}/auth/v1/.well-known/jwks.json")

ECOLE = os.environ.get("NOM_ECOLE", "Mon École, Brazzaville")
LIMITE = 100
ADMIN_USER = os.environ.get("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "ChangeMoi123!")
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", secrets.token_hex(32))

SCHEMA = """
CREATE TABLE IF NOT EXISTS classes(id INTEGER PRIMARY KEY, nom TEXT UNIQUE NOT NULL,
 inscription INTEGER NOT NULL, reinscription INTEGER NOT NULL, mensualite INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS eleves(id INTEGER PRIMARY KEY, nom TEXT NOT NULL, parent TEXT, telephone TEXT);
CREATE TABLE IF NOT EXISTS inscriptions(id INTEGER PRIMARY KEY, eleve_id INTEGER NOT NULL REFERENCES eleves,
 classe_id INTEGER NOT NULL REFERENCES classes, annee TEXT NOT NULL, type TEXT NOT NULL, UNIQUE(eleve_id, annee));
CREATE TABLE IF NOT EXISTS paiements(id INTEGER PRIMARY KEY, inscription_id INTEGER NOT NULL REFERENCES inscriptions,
 montant INTEGER NOT NULL CHECK(montant>0), jour TEXT NOT NULL, ref TEXT UNIQUE NOT NULL,
 motif_annulation TEXT, annule_le TEXT);
CREATE TRIGGER IF NOT EXISTS sans_suppression BEFORE DELETE ON paiements
 BEGIN SELECT RAISE(ABORT, 'Suppression interdite'); END;
"""

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("admin"):
            return redirect("/login")
        return fn(*args, **kwargs)
    return wrapper

def db():
    if "db" not in g:
        g.db = sqlite3.connect("ecole.db")
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def fermer(_):
    if "db" in g:
        g.db.close()

def annee():
    d = date.today()
    a = d.year if d.month >= 9 else d.year - 1
    return f"{a}-{a+1}"

def mois_dus():
    d = date.today()
    debut = int(annee()[:4])
    return max(0, min(9, (d.year - debut) * 12 + d.month - 9))

def dossiers(eleve_id=None):
    sql = """SELECT i.id iid, i.type, e.id, e.nom, e.parent, e.telephone, c.nom classe,
      c.inscription, c.reinscription, c.mensualite,
      (SELECT COALESCE(SUM(montant),0) FROM paiements p WHERE p.inscription_id=i.id AND p.annule_le IS NULL) paye
      FROM inscriptions i JOIN eleves e ON e.id=i.eleve_id JOIN classes c ON c.id=i.classe_id WHERE i.annee=?"""
    args = [annee()]
    if eleve_id:
        sql += " AND e.id=?"
        args.append(eleve_id)
    res = []
    for r in db().execute(sql + " ORDER BY e.nom", args):
        d = dict(r)
        d["du"] = d[d["type"]] + d["mensualite"] * mois_dus()
        d["reste"] = max(0, d["du"] - d["paye"])
        d["statut"] = "payé" if d["reste"] == 0 else ("partiel" if d["paye"] else "impayé")
        res.append(d)
    return res

@app.template_filter()
def fcfa(n):
    return f"{n:,}".replace(",", " ") + " FCFA"

@app.before_request
def anti_csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)

BASE = """<!doctype html><html lang=fr><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Caisse scolaire | Administration</title>
<style>
:root{--blue:#164e8a;--blue2:#2563eb;--bg:#f3f6fb;--ink:#172033;--muted:#64748b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
header{background:linear-gradient(120deg,#123d70,#2563eb);color:white;padding:20px 18px}
.top{max-width:1050px;margin:auto;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.brand{font-size:20px;font-weight:800}.subtitle{opacity:.8;font-size:13px}
nav{max-width:1050px;margin:auto;padding:12px 18px;display:flex;gap:8px;flex-wrap:wrap}
nav a{color:#164e8a;text-decoration:none;background:#fff;border:1px solid #dbe5f2;padding:9px 13px;border-radius:10px;font-weight:600}
main{max-width:1050px;margin:20px auto;padding:0 18px 40px}h1{font-size:26px;margin:10px 0 18px}h2{font-size:19px;margin-top:24px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px}
.card,.l,form{background:white;border:1px solid #e2e8f0;border-radius:14px;padding:17px;margin:12px 0;box-shadow:0 4px 16px #0f172a08}
.metric{color:var(--muted);font-size:13px}.value{font-size:23px;font-weight:800;color:var(--blue);margin-top:5px}
a{color:var(--blue2)}input,select,button{font:inherit;width:100%;padding:11px 12px;margin:6px 0;border:1px solid #cbd5e1;border-radius:9px;background:#fff}
button{background:var(--blue2);border:0;color:white;font-weight:700;cursor:pointer}button:hover{background:var(--blue)}
form{max-width:620px}.payé{border-left:5px solid #16a34a}.partiel{border-left:5px solid #f59e0b}.impayé{border-left:5px solid #ef4444}
.flash{background:#eff6ff;border:1px solid #bfdbfe;padding:12px;border-radius:10px;margin:12px 0}
footer{text-align:center;color:var(--muted);font-size:12px;padding:18px}
</style></head><body><header><div class=top><div><div class=brand>🏫 Caisse scolaire</div>
<div class=subtitle>Gestion des élèves, frais et reçus</div></div>
{% if session.admin %}<div>Connecté : <b>{{session.admin}}</b></div>{% endif %}</div></header>
{% if session.admin %}<nav><a href="/">Tableau de bord</a><a href="/eleves">Élèves</a>
<a href="/paiements">💳 Paiements</a><a href="/classes">Classes & tarifs</a><a href="/logout">Déconnexion</a></nav>{% endif %}
<main>{% for m in get_flashed_messages() %}<div class=flash role=alert><b>{{m}}</b></div>{% endfor %}
{% block c %}{% endblock %}</main><footer>Gestion locale • Données conservées dans SQLite</footer></body></html>"""
CSRF = "<input type=hidden name=csrf value='{{session.csrf}}'>"

def page(corps, **k):
    return render_template_string("{% extends 'base' %}{% block c %}" + corps + "{% endblock %}",
                                  annee=annee(), **k)

app.jinja_loader = __import__("jinja2").DictLoader({"base": BASE})

@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("admin"):
        return redirect("/")
    if request.method == "POST":
        if request.form.get("username") == ADMIN_USER and secrets.compare_digest(
                request.form.get("password", ""), ADMIN_PASSWORD):
            session.clear()
            session["admin"] = ADMIN_USER
            session["csrf"] = secrets.token_hex(16)
            flash("Connexion réussie.")
            return redirect("/")
        flash("Identifiant ou mot de passe incorrect.")
    return render_template_string("""<!doctype html><html lang=fr><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Connexion caisse scolaire</title>
<style>body{font:16px system-ui;background:#f3f6fb;display:grid;place-items:center;min-height:100vh;margin:0}
form{background:white;padding:28px;border-radius:16px;box-shadow:0 8px 30px #0001;width:min(90%,380px)}
input,button{width:100%;padding:12px;margin:8px 0;border:1px solid #ccd5e2;border-radius:9px;font:inherit}
button{background:#2563eb;color:white;border:0;font-weight:bold}h1{color:#164e8a}</style>
<form method=post><h1>🏫 Caisse scolaire</h1><p>Connexion administrateur</p>
<input name=csrf type=hidden value="{{session.csrf}}">
<input name=username placeholder="Identifiant" required autocomplete=username>
<input name=password type=password placeholder="Mot de passe" required autocomplete=current-password>
<button>Se connecter</button></form></html>""")

@app.get("/logout")
def logout():
    session.clear()
    flash("Vous êtes déconnecté.")
    return redirect("/login")

@app.get("/")
@login_required
def accueil():
    d = dossiers()
    jour = db().execute("SELECT COALESCE(SUM(montant),0) FROM paiements WHERE jour=? AND annule_le IS NULL",
                        [date.today().isoformat()]).fetchone()[0]
    return page("""<h1>Tableau de bord <small style="color:#64748b">• Année {{annee}}</small></h1>
<div class=cards><div class=card><div class=metric>Encaissé aujourd'hui</div><div class=value>{{jour|fcfa}}</div></div>
<div class=card><div class=metric>Encaissé sur les dossiers actifs</div><div class=value>{{d|sum(attribute='paye')|fcfa}}</div></div>
<div class=card><div class=metric>Reste à percevoir</div><div class=value>{{d|sum(attribute='reste')|fcfa}}</div></div></div>
{% for s in ['payé','partiel','impayé'] %}<p class="l {{s}}"><a href="/eleves?statut={{s}}">
{{s|capitalize}} : {{d|selectattr('statut','equalto',s)|list|length}} élève(s)</a></p>{% endfor %}""", d=d, jour=jour)

@app.route("/classes", methods=["GET", "POST"])
@login_required
def classes():
    f = request.form
    if f:
        try:
            v = [int(f[k]) for k in ("inscription", "reinscription", "mensualite")]
            if min(v) < 0 or not f["nom"].strip(): raise ValueError
            with db():
                db().execute("INSERT INTO classes(nom,inscription,reinscription,mensualite) VALUES(?,?,?,?)",
                            [f["nom"].strip(), *v])
        except (ValueError, sqlite3.IntegrityError):
            flash("Classe déjà existante ou montant invalide.")
        return redirect("/classes")
    return page("""<h1>Classes et tarifs</h1>
{% for c in l %}<p class=l><b>{{c.nom}}</b><br>Inscription {{c.inscription|fcfa}}, réinscription {{c.reinscription|fcfa}},
mensualité {{c.mensualite|fcfa}}</p>{% else %}<p>Ajoutez votre première classe.</p>{% endfor %}
<form method=post>""" + CSRF + """<input name=nom placeholder="Classe (ex. CM2)" required>
<input name=inscription type=number min=0 placeholder="Frais d'inscription" required>
<input name=reinscription type=number min=0 placeholder="Frais de réinscription" required>
<input name=mensualite type=number min=0 placeholder="Mensualité" required><button>Ajouter la classe</button></form>""",
        l=db().execute("SELECT * FROM classes").fetchall())

@app.route("/eleves", methods=["GET", "POST"])
@login_required
def eleves():
    f, x = request.form, db()
    if f:
        try:
            classe_id = int(f["classe"])
            if not f["nom"].strip() or not x.execute("SELECT id FROM classes WHERE id=?", [classe_id]).fetchone():
                raise ValueError
            if x.execute("SELECT COUNT(*) FROM eleves").fetchone()[0] >= LIMITE:
                flash("Limite de 100 élèves atteinte : passez à l'offre Premium.")
                return redirect("/eleves")
            with x:
                eid = x.execute("INSERT INTO eleves(nom,parent,telephone) VALUES(?,?,?)",
                                [f["nom"].strip(), f.get("parent","").strip(), f.get("telephone","").strip()]).lastrowid
                x.execute("INSERT INTO inscriptions(eleve_id,classe_id,annee,type) VALUES(?,?,?,'inscription')",
                          [eid, classe_id, annee()])
            return redirect(f"/eleve/{eid}")
        except (ValueError, sqlite3.IntegrityError):
            flash("Informations d'inscription invalides.")
            return redirect("/eleves")
    q, s = request.args.get("q", "").lower(), request.args.get("statut")
    l = [d for d in dossiers() if q in d["nom"].lower() and (not s or d["statut"] == s)]
    anciens = x.execute("""SELECT id,nom FROM eleves WHERE id NOT IN
      (SELECT eleve_id FROM inscriptions WHERE annee=?)""", [annee()]).fetchall()
    return page("""<h1>Élèves</h1><form><input name=q placeholder="Chercher un nom"></form>
{% for e in l %}<p class="l {{e.statut}}"><a href=/eleve/{{e.id}}>{{e.nom}}</a>, {{e.classe}}<br>
{{e.statut}}, reste {{e.reste|fcfa}}</p>{% else %}<p>Aucun élève trouvé.</p>{% endfor %}
{% if anciens %}<h2>À réinscrire</h2>{% for a in anciens %}<p><a href=/eleve/{{a.id}}>{{a.nom}}</a></p>{% endfor %}{% endif %}
<h2>Nouvelle inscription</h2><form method=post>""" + CSRF + """<input name=nom placeholder="Nom et prénom" required>
<select name=classe required>{% for c in cl %}<option value={{c.id}}>{{c.nom}}</option>{% endfor %}</select>
<input name=parent placeholder="Nom du parent"><input name=telephone type=tel placeholder="Téléphone">
<button>Inscrire l'élève</button></form>""", l=l, anciens=anciens, cl=x.execute("SELECT * FROM classes").fetchall())


@app.get("/paiements")
@login_required
def paiements():
    q = request.args.get("q", "").strip().lower()
    liste = [d for d in dossiers() if q in d["nom"].lower()]
    total_jour = db().execute("SELECT COALESCE(SUM(montant),0) FROM paiements WHERE jour=? AND annule_le IS NULL",
                              [date.today().isoformat()]).fetchone()[0]
    return page("""<h1>💳 Paiements scolaires</h1>
<p>Enregistrer un versement ou consulter le solde d'un élève.</p>
<div class=card><div class=metric>Encaissements du jour</div><div class=value>{{total_jour|fcfa}}</div></div>
<form method=get><input name=q value="{{q}}" placeholder="Rechercher un élève par son nom"><button>Rechercher</button></form>
{% for e in liste %}<div class="l {{e.statut}}"><b>{{e.nom}}</b> — {{e.classe}}<br>
Statut : {{e.statut}} | Déjà payé : {{e.paye|fcfa}} | Reste : {{e.reste|fcfa}}<br>
<a href="/eleve/{{e.id}}">Ouvrir le dossier et enregistrer un paiement →</a></div>
{% else %}<p>Aucun élève trouvé. Ajoutez d'abord un élève dans la rubrique Élèves.</p>{% endfor %}""",
        liste=liste, q=q, total_jour=total_jour)

@app.route("/eleve/<int:eid>", methods=["GET", "POST"])
@login_required
def eleve(eid):
    x, f = db(), request.form
    e = x.execute("SELECT * FROM eleves WHERE id=?", [eid]).fetchone() or abort(404)
    d = next(iter(dossiers(eid)), None)
    if f:
        try:
            with x:
                if f["action"] == "reinscrire":
                    classe_id = int(f["classe"])
                    if not x.execute("SELECT id FROM classes WHERE id=?", [classe_id]).fetchone():
                        raise ValueError
                    x.execute("INSERT INTO inscriptions(eleve_id,classe_id,annee,type) VALUES(?,?,?,'reinscription')",
                              [eid, classe_id, annee()])
                elif f["action"] == "payer" and d:
                    montant = int(f["montant"])
                    if montant <= 0: raise ValueError
                    x.execute("INSERT INTO paiements(inscription_id,montant,jour,ref) VALUES(?,?,?,?)",
                              [d["iid"], montant, date.today().isoformat(), f["ref"]])
                elif f["action"] == "annuler" and f["motif"].strip():
                    x.execute("""UPDATE paiements SET annule_le=?, motif_annulation=? WHERE id=? AND annule_le IS NULL
                      AND inscription_id IN (SELECT id FROM inscriptions WHERE eleve_id=?)""",
                              [date.today().isoformat(), f["motif"].strip(), int(f["pid"]), eid])
                else:
                    raise ValueError
        except (ValueError, sqlite3.IntegrityError):
            flash("Opération refusée : montant invalide ou déjà enregistrée.")
        return redirect(f"/eleve/{eid}")
    ps = x.execute("""SELECT p.* FROM paiements p JOIN inscriptions i ON i.id=p.inscription_id
      WHERE i.eleve_id=? ORDER BY p.id DESC""", [eid]).fetchall()
    return page("""<h1>{{e.nom}}</h1><p>Parent : {{e.parent or 'Non renseigné'}} • Téléphone : {{e.telephone or 'Non renseigné'}}</p>
{% if d %}<p class="l {{d.statut}}">{{d.classe}} : {{d.statut}}<br>Payé {{d.paye|fcfa}}, reste {{d.reste|fcfa}}</p>
<form method=post>""" + CSRF + """<input type=hidden name=action value=payer><input type=hidden name=ref value={{ref}}>
<input name=montant type=number min=1 placeholder="Montant en FCFA" required><button>Encaisser en espèces</button></form>
{% else %}<form method=post>""" + CSRF + """<input type=hidden name=action value=reinscrire>
<select name=classe>{% for c in cl %}<option value={{c.id}}>{{c.nom}}</option>{% endfor %}</select>
<button>Réinscrire</button></form>{% endif %}
<h2>Historique des paiements</h2>{% for p in ps %}<div class=l>{{p.jour}} : <b>{{p.montant|fcfa}}</b>
{% if p.annule_le %}<br>Annulé : {{p.motif_annulation}}{% else %} • <a href=/recu/{{p.id}}>Télécharger reçu PDF</a>
<details><summary>Annuler le paiement</summary><form method=post>""" + CSRF + """<input type=hidden name=action value=annuler>
<input type=hidden name=pid value={{p.id}}><input name=motif placeholder="Motif d'annulation" required>
<button>Confirmer l'annulation</button></form></details>{% endif %}</div>{% else %}<p>Aucun paiement.</p>{% endfor %}""",
        e=e, d=d, ps=ps, ref=uuid.uuid4().hex, cl=x.execute("SELECT * FROM classes").fetchall())

@app.get("/recu/<int:pid>")
@login_required
def recu(pid):
    p = db().execute("""SELECT p.*, e.nom, c.nom classe, i.annee FROM paiements p
      JOIN inscriptions i ON i.id=p.inscription_id JOIN eleves e ON e.id=i.eleve_id
      JOIN classes c ON c.id=i.classe_id WHERE p.id=? AND p.annule_le IS NULL""", [pid]).fetchone() or abort(404)
    numero = f"R-{p['jour'][:4]}-{p['id']:05d}"
    tampon = io.BytesIO()
    pdf = canvas.Canvas(tampon, pagesize=A5)
    lignes = [ECOLE, f"Reçu n° {numero}", f"Date : {p['jour']}", f"Élève : {p['nom']}",
              f"Classe : {p['classe']} ({p['annee']})", f"Montant : {fcfa(p['montant'])}", "Mode : espèces", "",
              "Signature du caissier :"]
    for n, texte in enumerate(lignes):
        pdf.drawString(40, 540 - 28 * n, texte)
    pdf.save()
    tampon.seek(0)
    return send_file(tampon, mimetype="application/pdf", download_name=f"{numero}.pdf")

with app.app_context():
    db().executescript(SCHEMA)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
