#!/usr/bin/env python3
"""Données de démonstration : un portefeuille crédible, saisi par l'API comme le ferait un commercial.

Passer par l'API (et non par SQL) fait jouer toute la chaîne : chaque client crée son appel de bienvenue
(customer-created), chaque affaire gagnée crée sa facture (deal-won). Les données sont fictives ;
les téléphones utilisent la série 555.

Usage : tools/seed_demo.py            ajoute les données
        tools/seed_demo.py --reset    vide d'abord les tables (faire une sauvegarde avant : pg_dump)
"""
import json, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API, CTX = "http://localhost:8088/api", "kind-crm"
env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))


def call(method, path, body=None, tok=None):
    req = urllib.request.Request(API + path, json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + tok} if tok else {})})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r) if r.status != 204 else None


def reset():
    for db, tables in [("customers", "customers"), ("deals", "deals"), ("invoices", "invoices"), ("activities", "activities")]:
        subprocess.run(["kubectl", "--context", CTX, "-n", "crm-data", "exec", f"{db}-db-0", "--", "psql", "-U", "crm", "-d", db,
                        "-c", f"TRUNCATE {tables} RESTART IDENTITY"], check=True, capture_output=True)
    subprocess.run(["kubectl", "--context", CTX, "-n", "crm-data", "exec", "deploy/redis", "--", "redis-cli", "DEL", "crm:notifications"],
                   check=True, capture_output=True)
    print("tables vidées")


PRODUCTS = [
    ("RES-SW24", "Commutateur 24 ports PoE", "Commutateur administrable, 24 ports Gigabit PoE+", 2450.000),
    ("RES-AP6", "Borne Wi-Fi 6", "Point d'accès intérieur, gestion centralisée", 690.000),
    ("RES-FW", "Pare-feu de site", "Pare-feu nouvelle génération, jusqu'à 200 utilisateurs", 5800.000),
    ("SRV-CAB", "Câblage par prise", "Câblage catégorie 6A, recette et certification", 85.000),
    ("SRV-AUD", "Audit réseau", "Inventaire, mesures et rapport de recommandations", 3200.000),
    ("SRV-MCO", "Maintenance annuelle", "Maintien en condition opérationnelle, intervention sous 8 h", 4800.000),
    ("FOR-JOUR", "Formation, une journée", "Formation sur site, jusqu'à 8 participants", 1100.000),
    ("LIC-SUP", "Licence de supervision", "Licence annuelle de supervision, 50 équipements", 1900.000),
]

CUSTOMERS = [
    ("Leila Gharbi", "Huilerie du Sahel", "Sousse"), ("Karim Ben Salah", "Atlas Emballage", "Tunis"),
    ("Sana Trabelsi", "Clinique Les Oliviers", "Sfax"), ("Youssef Mejri", "Transports Mejri", "Bizerte"),
    ("Amira Ben Ammar", "Ben Ammar Textile", "Monastir"), ("Hichem Jaziri", "AgriSud", "Gabès"),
    ("Rania Chaabane", "Médina Conseil", "Tunis"), ("Mehdi Haddad", "Haddad Bâtiment", "Nabeul"),
    ("Ines Mejri", "Djerba Hôtels", "Djerba"), ("Nour Gharbi", "Pharmacie centrale de Kairouan", "Kairouan"),
    ("Sami Trabelsi", "Carthage Logistique", "Radès"), ("Mounir Ferchichi", "Ferchichi Industries", "Sfax"),
    ("Khaled Ounissi", "Médina Conseil", "Tunis"), ("Walid Bouzid", "École privée Ibn Khaldoun", "Ariana"),
    ("Olfa Dridi", "Dridi Agroalimentaire", "Béja"), ("Anis Belhaj", "Belhaj Automobiles", "Sousse"),
    ("Hela Saidi", "Cabinet comptable Saidi", "Tunis"), ("Fares Ayari", "Ayari Céramique", "Nabeul"),
    ("Imen Zouari", "Zouari Distribution", "Sfax"), ("Bilel Mansour", "Mansour Pièces Auto", "Monastir"),
    ("Nadia Hammami", "Hôtel Yasmine", "Hammamet"), ("Tarek Jlassi", "Jlassi Matériaux", "Kairouan"),
    ("Asma Kefi", "Kefi Imprimerie", "Ben Arous"), ("Riadh Sassi", "Sassi Électricité", "Gafsa"),
]

# (client, intitulé, montant HT, étape finale)
DEALS = [
    (0, "Réseau Wi-Fi des trois ateliers", 18200, "WON"), (1, "Pare-feu et segmentation du site", 9400, "WON"),
    (2, "Câblage du nouveau bloc opératoire", 26500, "WON"), (4, "Maintenance annuelle du réseau", 4800, "WON"),
    (10, "Supervision des entrepôts de Radès", 7600, "WON"), (3, "Audit réseau des agences", 3200, "LOST"),
    (5, "Wi-Fi des serres et du bureau", 6900, "NEGOTIATION"), (11, "Remplacement des commutateurs", 14700, "NEGOTIATION"),
    (8, "Wi-Fi des chambres, aile nord", 31400, "PROPOSAL"), (13, "Câblage de douze salles de classe", 11800, "PROPOSAL"),
    (20, "Pare-feu et Wi-Fi invités", 8650, "PROPOSAL"), (6, "Formation des équipes au poste de travail", 2200, "QUALIFIED"),
    (15, "Réseau du showroom", 5300, "QUALIFIED"), (18, "Audit et plan de maintenance", 8000, "QUALIFIED"),
    (9, "Supervision des officines", 3800, "NEW"), (14, "Câblage de l'unité de conditionnement", 12750, "NEW"),
    (21, "Wi-Fi du dépôt", 4140, "NEW"), (17, "Commutateurs du four et du magasin", 7350, "NEW"),
]
ORDER = ["NEW", "QUALIFIED", "PROPOSAL", "NEGOTIATION", "WON"]


def main():
    if "--reset" in sys.argv:
        reset()
    tok = call("POST", "/auth/login", {"username": env["SALES_USER"], "password": env["SALES_PASSWORD"]})["accessToken"]
    if not call("GET", "/products", tok=tok):
        for sku, name, desc, price in PRODUCTS:
            call("POST", "/products", {"sku": sku, "name": name, "description": desc, "unitPrice": price, "active": True}, tok)
    ids = []
    for n, (name, company, city) in enumerate(CUSTOMERS):
        first, last = name.split(" ", 1)
        domain = company.lower().replace("é", "e").replace("è", "e").replace("â", "a").replace("ô", "o").replace("'", "")
        domain = [w for w in "".join(ch for ch in domain if ch.isalnum() or ch == " ").split()
                  if w not in ("du", "de", "des", "les", "la", "le", "et")]
        email = f"{first.lower()}.{last.lower().replace(' ', '')}@{'-'.join(domain[:2])}.tn".replace("é", "e").replace("ï", "i")
        c = call("POST", "/customers", {"fullName": name, "email": email, "phone": f"+216 71 555 {100 + n:03d}",
                                        "company": company, "city": city}, tok)
        ids.append(c["id"])
    print(len(ids), "clients")
    for cust, title, amount, final in DEALS:
        d = call("POST", "/deals", {"customerId": ids[cust], "title": title, "amount": amount}, tok)
        target = ORDER.index(final) if final in ORDER else ORDER.index("QUALIFIED")
        for st in ORDER[1:target + 1]:
            call("PATCH", f"/deals/{d['id']}/stage", {"stage": st}, tok)
        if final == "LOST":
            call("PATCH", f"/deals/{d['id']}/stage", {"stage": "LOST"}, tok)
    print(len(DEALS), "affaires")
    time.sleep(8)                                    # laisser les événements produire factures et appels
    invoices = call("GET", "/invoices", tok=tok)
    for inv in sorted(invoices, key=lambda i: i["number"])[:2]:
        call("PATCH", f"/invoices/{inv['id']}/pay", None, tok)
    acts = sorted(call("GET", "/activities", tok=tok), key=lambda a: a["id"])
    for a in acts[:10]:
        call("PATCH", f"/activities/{a['id']}/done", None, tok)
    from datetime import datetime, timedelta, timezone
    base = datetime.now(timezone.utc).replace(hour=9, minute=0, second=0, microsecond=0)
    for cust, kind, subject, days in [(8, "MEETING", "Visite de l'aile nord avec le directeur technique", 2),
                                      (11, "CALL", "Relance sur la remise pour les commutateurs", 1),
                                      (13, "EMAIL", "Envoyer le plan de câblage révisé", 3),
                                      (5, "MEETING", "Démonstration du Wi-Fi dans une serre", 5)]:
        call("POST", "/activities", {"customer_id": ids[cust], "kind": kind, "subject": subject,
                                     "due_at": (base + timedelta(days=days)).isoformat()}, tok)
    print(len(invoices), "factures,", len(acts) + 4, "activités")


if __name__ == "__main__":
    main()
