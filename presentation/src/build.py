"""Construit la présentation en un seul fichier : en-tête, pied de page, polices, logo, figures.

usage : python3 src/build.py SORTIE.html [template.html]
"""
import sys, os, base64, re

B = os.path.dirname(os.path.abspath(__file__))
FIGS = os.path.join(os.path.dirname(B), 'figs')
out = sys.argv[1]
t = open(os.path.join(B, sys.argv[2] if len(sys.argv) > 2 else 'template.html'), encoding='utf-8').read()

secs = ['Contexte', 'Architecture', 'Déploiement', 'Résultats', 'Administration', 'Bilan']
head = ('<header class="head"><div class="logos"><span class="logo enit" role="img" aria-label="ENIT"></span>'
        '<span class="course">Services et administration des réseaux</span></div>'
        '<nav class="sections" aria-label="Sections">' +
        ''.join('<button type="button">%s</button>' % s for s in secs) + '</nav></header>')
foot = ('<footer class="foot"><span>Fedi Ben Brahim · CRM cloud native en microservices · ENIT 2026–2027</span>'
        '<span class="num"></span></footer>')
t = t.replace('%%HEAD%%', head).replace('%%FOOT%%', foot)

for k, f in [('SERIF_ITALIC', 'serif_italic'), ('SERIF', 'serif'), ('MONO', 'mono'), ('ENIT', 'enit')]:
    t = t.replace('%%' + k + '%%', open(os.path.join(B, f + '.uri')).read().strip())

MIME = {'.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml'}

def img(m):
    name = m.group(1)
    data = base64.b64encode(open(os.path.join(FIGS, name), 'rb').read()).decode()
    return 'data:%s;base64,%s' % (MIME[os.path.splitext(name)[1]], data)

t = re.sub(r'%%IMG:([^%]+)%%', img, t)


def hpa_svg():
    """Graphique de l'essai 1, tracé depuis results/hpa.csv (un relevé toutes les 5 s)."""
    import csv
    path = os.path.join(os.path.dirname(os.path.dirname(B)), 'results', 'hpa.csv')
    rows = [(int(r['t']), int(r['replicas']), int(r['ready']), int(r['cpu_pct'])) for r in csv.DictReader(open(path))]
    X0, X1, TMAX = 100, 980, 380
    def x(t): return X0 + (X1 - X0) * t / TMAX
    C0, C1, CMAX = 330, 70, 800          # panneau CPU : y bas, y haut, % max
    def yc(v): return C0 - (C0 - C1) * v / CMAX
    P0, P1, PMAX = 680, 440, 5           # panneau pods
    def yp(v): return P0 - (P0 - P1) * v / PMAX
    def steps(col):
        d, prev = [], None
        for r in rows:
            v = r[col]
            if prev is None: d.append('M%.1f %.1f' % (x(r[0]), yp(v)))
            elif v != prev: d.append('H%.1f V%.1f' % (x(r[0]), yp(v)))
            prev = v
        d.append('H%.1f' % x(rows[-1][0]))
        return ' '.join(d)
    cpu = 'M' + ' L'.join('%.1f %.1f' % (x(r[0]), yc(r[3])) for r in rows)
    o = ['<svg class="dg" viewBox="0 0 1000 760" preserveAspectRatio="xMidYMid meet">']
    # grilles et axes
    o.append('<g class="grid">')
    for v in range(0, 801, 200): o.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (X0, X1, yc(v), yc(v)))
    for v in range(0, 6): o.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f"/>' % (X0, X1, yp(v), yp(v)))
    o.append('</g>')
    for v in range(0, 801, 200): o.append('<text class="sm" x="%d" y="%.1f" text-anchor="end">%d %%</text>' % (X0 - 12, yc(v) + 7, v))
    for v in range(0, 6): o.append('<text class="sm" x="%d" y="%.1f" text-anchor="end">%d</text>' % (X0 - 12, yp(v) + 7, v))
    for t in range(0, TMAX + 1, 60): o.append('<text class="sm" x="%.1f" y="%d" text-anchor="middle">%d s</text>' % (x(t), P0 + 34, t))
    o.append('<path class="axis" d="M%d %d H%d M%d %d H%d"/>' % (X0, C0, X1, X0, P0, X1))
    o.append('<text class="b" x="%d" y="22">CPU moyen des pods <tspan class="sm" style="font-weight:400">(%% de la requête CPU)</tspan></text>' % X0)
    o.append('<text class="b" x="%d" y="420">Pods de customer-service</text>' % X0)
    # cible 60 %
    o.append('<path d="M%d %.1f H%d" style="stroke:#c2410c;stroke-width:2.5;stroke-dasharray:9 7"/>' % (X0, yc(60), X1))
    o.append('<text x="%d" y="%.1f" text-anchor="end" style="font-size:21px;fill:#c2410c">cible 60 %%</text>' % (X1, yc(60) - 10))
    o.append('<path d="%s" style="fill:none;stroke:#0d3b6e;stroke-width:3;stroke-linejoin:round"/>' % cpu)
    peak = max(rows, key=lambda r: r[3])
    # étape 1 : pods demandés
    o.append('<g class="f" data-f="1">')
    o.append('<path d="%s" style="fill:none;stroke:#c2410c;stroke-width:3;stroke-dasharray:10 7"/>' % steps(1))
    o.append('<text x="%.1f" y="%.1f" style="font-size:21px;fill:#c2410c">demandés : 3 à 60 s, 5 à 76 s</text>' % (x(118), yp(3) + 8))
    o.append('</g>')
    # étape 2 : pods prêts
    o.append('<g class="f" data-f="2">')
    o.append('<path d="%s" style="fill:none;stroke:#0d3b6e;stroke-width:4"/>' % steps(2))
    o.append('<text x="%.1f" y="%.1f" style="font-size:21px;fill:#0d3b6e">prêts : 5 à 103 s</text>' % (x(118), yp(4) + 8))
    o.append('<text x="%.1f" y="%.1f" style="font-size:21px;fill:#0d3b6e">1 pod à 317 s</text>' % (x(322), yp(2) + 8))
    o.append('<circle cx="%.1f" cy="%.1f" r="7" style="fill:#0d3b6e"/>' % (x(peak[0]), yc(peak[3])))
    o.append('<text x="%.1f" y="%.1f" style="font-size:21px;fill:#0d3b6e">pic : %d %% à %d s</text>' % (x(peak[0]) + 14, yc(peak[3]) - 14, peak[3], peak[0]))
    o.append('</g>')
    o.append('<text class="sm" x="%d" y="752">Essai 1, relevé toutes les 5 s par tools/watch_hpa.sh. Tirets : pods demandés ; trait plein : pods prêts.</text>' % X0)
    o.append('</svg>')
    return '\n'.join(o)


t = t.replace('%%HPA_SVG%%', hpa_svg())


def mttr_svg():
    """Temps de réparation par cas, depuis rapport/donnees/mttr.csv (calculé à partir de results/pannes-run2/)."""
    import csv
    path = os.path.join(os.path.dirname(os.path.dirname(B)), 'rapport', 'donnees', 'mttr.csv')
    rows = list(csv.DictReader(open(path)))
    labels = ['customer · plantage isolé', 'customer · plantages rapprochés', 'customer · pod supprimé',
              'activity · plantage isolé', 'activity · plantages rapprochés', 'activity · pod supprimé']
    X0, X1, XMAX = 430, 1060, 50
    def x(v): return X0 + (X1 - X0) * v / XMAX
    o = ['<svg class="dg" viewBox="0 0 1180 560" preserveAspectRatio="xMidYMid meet">']
    for v in range(0, 51, 10):
        o.append('<line x1="%.1f" x2="%.1f" y1="10" y2="470" style="stroke:#e3e8ef;stroke-width:1.5"/>' % (x(v), x(v)))
        o.append('<text class="sm" x="%.1f" y="500" text-anchor="middle">%d s</text>' % (x(v), v))
    for i, (r, lab) in enumerate(zip(rows, labels)):
        y = 30 + i * 74
        a, d, rest, tot = float(r['attente']), float(r['demarrage']), float(r['reste']), float(r['mttr'])
        o.append('<text x="%d" y="%d" text-anchor="end">%s</text>' % (X0 - 16, y + 26, lab))
        o.append('<rect x="%.1f" y="%d" width="%.1f" height="38" style="fill:#c9d0da"/>' % (x(0), y, x(a) - x(0)))
        o.append('<rect x="%.1f" y="%d" width="%.1f" height="38" style="fill:#0d3b6e"/>' % (x(a), y, x(a + d) - x(a)))
        o.append('<rect x="%.1f" y="%d" width="%.1f" height="38" style="fill:#eef2f8;stroke:#8a94a3"/>' % (x(a + d), y, max(x(a + d + rest) - x(a + d), 0)))
        o.append('<text class="b" x="%.1f" y="%d">%s s</text>' % (x(tot) + 12, y + 27, ('%.1f' % tot).replace('.', ',')))
    o.append('<rect x="%d" y="528" width="22" height="22" style="fill:#c9d0da"/><text class="sm" x="%d" y="547">attente avant relance</text>' % (X0, X0 + 30))
    o.append('<rect x="%d" y="528" width="22" height="22" style="fill:#0d3b6e"/><text class="sm" x="%d" y="547">démarrage jusqu\'à prêt</text>' % (X0 + 260, X0 + 290))
    o.append('</svg>')
    return '\n'.join(o)


t = t.replace('%%MTTR_SVG%%', mttr_svg())

assert '%%' not in t, 'champ non rempli : ' + t[t.index('%%'):t.index('%%') + 40]
open(out, 'w', encoding='utf-8').write(t)
print('écrit', out, len(t), 'octets')
