#!/usr/bin/env python3
"""Enregistre la vidéo de démonstration : une vraie session de navigateur sur le cluster.

Interface du CRM (client, affaire gagnée, facture), puis salle de contrôle (pannes provoquées),
puis montée en charge avec k6. Les légendes et le curseur sont dessinés dans la page, donc présents
dans la vidéo. Le script note le début et la fin de chaque partie dans marqueurs.json pour que
assemble.sh accélère la partie longue (autoscaling).

Usage : python3 tools/video/record_demo.py      ->  docs/video/brut/images/ + images.json + marqueurs.json
Les images viennent du « screencast » de Chrome (protocole DevTools) : une image à chaque changement
de la page, avec son horodatage ; assemble.py en fait une vidéo avec le ffmpeg du système.
Le mot de passe n'apparaît jamais à l'écran : le jeton est déposé dans le sessionStorage.
"""
import json, os, subprocess, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "video" / ("brut-" + os.environ.get("PRISE", "1"))  # une prise par dossier
BASE = "http://localhost:8088"
W, H = 1600, 900
env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))


def token():
    req = urllib.request.Request(BASE + "/api/auth/login", json.dumps(
        {"username": env["ADMIN_USER"], "password": env["ADMIN_PASSWORD"]}).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))["accessToken"]


def control(action, service=None, tok=None):
    req = urllib.request.Request(BASE + "/control/api/action", json.dumps({"type": action, "service": service}).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    urllib.request.urlopen(req).read()


OVERLAY = """
(() => {
  const mk = () => {
    if (document.getElementById('__cap')) return;
    const c = document.createElement('div'); c.id = '__cap';
    c.style.cssText = 'position:fixed;left:50%;bottom:28px;transform:translateX(-50%);max-width:1250px;z-index:99999;' +
      'background:rgba(13,27,45,.92);color:#fff;font:600 25px/1.35 Georgia,serif;padding:14px 26px;border-radius:10px;' +
      'box-shadow:0 8px 30px rgba(0,0,0,.25);text-align:center;transition:opacity .3s;opacity:0';
    document.body.appendChild(c);
    const k = document.createElement('div'); k.id = '__cur';
    k.style.cssText = 'position:fixed;left:800px;top:450px;width:22px;height:22px;z-index:100000;pointer-events:none;' +
      'transition:left .55s ease, top .55s ease;';
    k.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M2 2 L2 19 L7 14 L11 21 L14 19.5 L10 12.8 L17 12.8 Z" fill="#111" stroke="#fff" stroke-width="1.5"/></svg>';
    document.body.appendChild(k);
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mk); else mk();
  window.__caption = (t) => { mk(); const c = document.getElementById('__cap'); c.style.opacity = t ? 1 : 0; if (t) c.textContent = t; };
  window.__move = (x, y) => { mk(); const k = document.getElementById('__cur'); k.style.left = x + 'px'; k.style.top = y + 'px'; };
})();
"""


class Demo:
    def __init__(self, page):
        self.p, self.t0, self.marks = page, time.time(), []

    def cap(self, text, wait=0):
        self.p.evaluate("t => window.__caption && window.__caption(t)", text)
        if wait:
            self.p.wait_for_timeout(int(wait * 1000))

    def mark(self, name):
        self.marks.append({"nom": name, "t": round(time.time() - self.t0, 2)})

    def click(self, loc, pause=0.6):
        loc.scroll_into_view_if_needed()
        b = loc.bounding_box()
        self.p.evaluate("([x, y]) => window.__move(x, y)", [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2])
        self.p.wait_for_timeout(650)
        loc.click()
        self.p.wait_for_timeout(int(pause * 1000))

    def type(self, sel, text):
        self.click(self.p.locator(sel), 0.2)
        self.p.locator(sel).press_sequentially(text, delay=35)

    def hl(self, loc):
        """Entoure en orange l'élément qui vient d'apparaître et le centre à l'écran."""
        loc.scroll_into_view_if_needed()
        loc.evaluate("e => { e.scrollIntoView({block: 'center'}); e.style.outline = '4px solid #c2410c'; e.style.outlineOffset = '3px'; }")

    def wait_until(self, pred, max_s, step=1.0):
        """Attend une condition sans bloquer le screencast (les images continuent d'arriver)."""
        t = time.time()
        while time.time() - t < max_s:
            try:
                if pred():
                    return True
            except Exception:
                pass
            self.p.wait_for_timeout(int(step * 1000))
        return False

    def goto(self, url, settle=1.5):
        self.p.goto(url)
        self.p.wait_for_timeout(int(settle * 1000))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tok = token()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": W, "height": H}, locale="fr-FR")
        ctx.add_init_script(f"sessionStorage.setItem('crm-token', {json.dumps(tok)});")
        ctx.add_init_script(OVERLAY)
        page = ctx.new_page()
        d = Demo(page)
        frames_dir = OUT / "images"; frames_dir.mkdir(exist_ok=True)
        frames = []
        cdp = ctx.new_cdp_session(page)

        def on_frame(ev):
            n = len(frames)
            (frames_dir / f"{n:06d}.jpg").write_bytes(__import__("base64").b64decode(ev["data"]))
            frames.append(round(time.time() - d.t0, 3))
            try:
                cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
            except Exception:
                pass
        cdp.on("Page.screencastFrame", on_frame)
        cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 80, "maxWidth": W, "maxHeight": H, "everyNthFrame": 3})

        # 0. Titre
        page.set_content("""<body style="margin:0;height:100vh;display:flex;flex-direction:column;justify-content:center;
          padding:0 140px;font-family:Georgia,serif;background:#fff;color:#0d3b6e">
          <div style="font-size:26px;color:#47505c">Mini-projet · Services et administration des réseaux</div>
          <div style="font-size:66px;font-weight:700;line-height:1.08;margin-top:14px">Déploiement d'un CRM cloud native<br>en microservices : démonstration</div>
          <div style="font-size:26px;color:#15191f;margin-top:40px">Fedi Ben Brahim · 3AINFO2 · ENIT 2026–2027</div></body>""")
        page.wait_for_timeout(4000)
        d.mark("titre")

        # 1. Interface
        NAME, MAIL, DEAL = "Salma Khelifi", "salma.khelifi@medina-conseil.tn", "Câblage réseau de l'agence de Sousse"
        d.goto(BASE + "/#tableau", 2.5)
        d.cap("L'interface du CRM, servie derrière l'entrée Istio sur localhost:8088.", 4)
        d.cap("")
        d.click(page.locator('a[data-view="clients"]'), 1.2)
        d.cap("Nouveau client : customer-service l'enregistre et publie l'événement customer-created.")
        d.type("#c-name", NAME); d.type("#c-email", MAIL)
        d.type("#c-phone", "+216 71 555 064"); d.type("#c-company", "Médina Conseil"); d.type("#c-city", "Sousse")
        d.click(page.locator("#customer-form button").first, 1.5)
        d.type("#customer-search", "Khelifi"); page.wait_for_timeout(1500)
        d.hl(page.locator("#customers tr", has_text=NAME).first); page.wait_for_timeout(2500)
        d.cap("")
        d.click(page.locator('a[data-view="activites"]'), 2)
        d.cap("activity-service a reçu l'événement et a planifié l'appel de bienvenue.")
        d.hl(page.locator("#activities li", has_text=NAME).first); page.wait_for_timeout(4500)
        d.cap("")
        d.click(page.locator('a[data-view="affaires"]'), 1.5)
        d.cap("Une affaire pour ce client : deal-service vérifie d'abord le client, par Dapr.")
        page.locator("#d-customer").select_option(label=page.locator("#d-customer option", has_text=NAME).first.inner_text())
        d.type("#d-title", DEAL); d.type("#d-amount", "18500")
        d.click(page.locator("#deal-form button").first, 2)
        d.cap("L'affaire avance jusqu'à « Gagnée » : deal-service publie alors deal-won sur Kafka.")
        for _ in range(4):   # Nouvelle -> Qualifiée -> Proposition -> Négociation -> Gagnée
            b = page.locator("#board .deal", has_text=DEAL).locator("button[data-move]:not([data-to='LOST'])").first
            if b.count() == 0:
                break
            d.hl(page.locator("#board .deal", has_text=DEAL).first)
            d.click(b, 1.4)
        d.hl(page.locator("#board .deal", has_text=DEAL).first); page.wait_for_timeout(2000)
        d.cap("")
        d.click(page.locator('a[data-view="factures"]'), 2)
        d.cap("invoice-service a reçu deal-won : facture créée, TVA de 19 % comprise.")
        d.hl(page.locator("#invoices tr", has_text=DEAL[:20]).first); page.wait_for_timeout(5000)
        d.cap("")
        d.click(page.locator('a[data-view="tableau"]'), 2)
        d.cap("Le tableau de bord reprend les notifications des trois sujets Kafka.", 4.5)
        d.cap("")
        d.mark("interface")

        # 2. Salle de contrôle : chaque attente suit l'état réel du cluster
        def st():
            req = urllib.request.Request(BASE + "/control/api/state?since=" + str(time.time() - 20),
                                         headers={"Authorization": "Bearer " + tok})
            return json.load(urllib.request.urlopen(req, timeout=5))
        def last_incident_done():
            inc = st()["incidents"]
            return inc and not inc[-1]["en_cours"]
        def deal_posts(code):
            return any(r["svc"] == "deal-service" and r["path"] == "POST /deals" and r["code"] == code
                       and r["t"] > t_action for r in st()["requetes"])

        d.goto(BASE + "/control/", 3)
        d.cap("La salle de contrôle : chaque point vert est une requête réelle de l'activité simulée.", 6)
        page.select_option("#svc", "customer-service")
        d.cap("Je supprime le pod de customer-service : Kubernetes en recrée un aussitôt.")
        d.click(page.get_by_role("button", name="Supprimer un pod"), 1)
        page.wait_for_timeout(6000)
        d.cap("Pendant le démarrage de Spring Boot, les requêtes vers customer-service échouent : points rouges.")
        d.wait_until(last_incident_done, 90)
        d.cap("Pod prêt : le temps de réparation mesuré s'affiche dans le tableau des pannes.", 6)
        page.select_option("#svc", "invoice-service")
        d.cap("J'arrête la facturation : les affaires gagnées restent en attente dans Kafka.")
        d.click(page.get_by_role("button", name="Arrêter"), 1)
        d.wait_until(lambda: st()["attente_facture"]["n"] >= 2, 50)
        page.wait_for_timeout(3000)
        d.cap("Je relance invoice-service : il rattrape les événements en attente, aucune facture n'est perdue.")
        d.click(page.get_by_role("button", name="Relancer"), 1)
        d.wait_until(lambda: st()["attente_facture"]["n"] == 0, 120)
        page.wait_for_timeout(4000)
        d.cap("Istio coupe le lien deal → customer : la création d'affaire est refusée en 503, le reste répond.")
        t_action = time.time()
        d.click(page.locator("#bcut"), 1)
        d.wait_until(lambda: deal_posts(503), 75)
        page.wait_for_timeout(6000)
        d.cap("Tout réparer : Istio retire la règle et les affaires sont de nouveau créées.")
        t_action = time.time()
        d.click(page.get_by_role("button", name="Tout réparer"), 1)
        d.wait_until(lambda: deal_posts(201), 60)
        page.wait_for_timeout(4000)
        d.cap("")
        d.mark("salle")

        # 3. Montée en charge (k6), accélérée au montage
        d.cap("Charge k6 : jusqu'à 150 requêtes par seconde sur la recherche de clients.")
        k6 = subprocess.Popen(["k6", "run", "--quiet", str(ROOT / "loadtest" / "customers.js")],
                              env=dict(os.environ, CRM_USER=env["SALES_USER"], CRM_PASSWORD=env["SALES_PASSWORD"]),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page.wait_for_timeout(4000)
        d.mark("charge_debut")
        d.cap("Accéléré ×6. L'HPA ajoute des pods à customer-service : les points sous le service passent de 1 à 5.")
        page.wait_for_timeout(150000)
        d.goto("http://localhost:3000/d/crm-overview?orgId=1&refresh=5s&from=now-10m&to=now&kiosk", 6)
        d.cap("Grafana pendant le test : débit par service, latence p95 et pods prêts.", 8)
        d.goto(BASE + "/control/", 2)
        d.cap("Fin de la charge : l'HPA revient progressivement à 1 pod.")
        k6.wait(timeout=240)
        page.wait_for_timeout(5000)
        d.mark("charge_fin")
        d.cap("", 0)

        # 4. Fin
        page.set_content("""<body style="margin:0;height:100vh;display:flex;flex-direction:column;justify-content:center;
          padding:0 140px;font-family:Georgia,serif;background:#fff;color:#0d3b6e">
          <div style="font-size:52px;font-weight:700;line-height:1.1">Huit microservices, Kafka, Istio, Dapr,<br>autoscaling et pannes mesurées.</div>
          <div style="font-size:26px;color:#47505c;margin-top:34px">Code, manifestes et mesures : dossier crm/ · rapport : rapport_crm.pdf</div></body>""")
        page.wait_for_timeout(4500)
        d.mark("fin")
        cdp.send("Page.stopScreencast")
        total = round(time.time() - d.t0, 3)
        ctx.close(); browser.close()
    (OUT / "images.json").write_text(json.dumps({"t": frames, "fin": total}))
    (OUT / "marqueurs.json").write_text(json.dumps({"marqueurs": d.marks}, ensure_ascii=False, indent=1))
    print("images :", len(frames), "durée :", total)
    print(json.dumps(d.marks, ensure_ascii=False))


if __name__ == "__main__":
    main()
