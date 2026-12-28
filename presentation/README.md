# Présentation : CRM cloud native en microservices

Deck HTML en un seul fichier (polices, logo ENIT et captures intégrés, fonctionne hors ligne),
même moteur que les présentations ShopLab et Command, avec des étapes par diapo.

- `presentation_crm.html` : la présentation complète (29 diapos). **Ouvrir ce fichier dans un navigateur.**
- `src/template.html` : le contenu et le moteur ; les schémas sont des SVG écrits à la main dans le template.
- `src/build.py` : insère en-tête, pied de page, polices, logo, captures (`figs/`) et trace les
  graphiques de l'autoscaling (`../results/hpa.csv`) et des temps de réparation (`../rapport/donnees/mttr.csv`).

## Reconstruire après modification

    python3 src/build.py "$PWD/presentation_crm.html"

## Pendant la présentation

| Touche | Effet |
| --- | --- |
| Flèches, Espace | Étape suivante du schéma, puis diapo suivante |
| `F` | Plein écran |
| `P` | Mode présentateur (notes minutées, diapo suivante, chronomètre) |
| `Début` / `Fin` | Première / dernière diapo |

`presentation_crm.html?static` affiche chaque diapo complète, sans étapes.
`presentation_crm.html?audit` vérifie débordements et taille du texte : `AUDIT []` = rien à corriger.

## Minutage

Environ 28 min 40 de présentation et 3 min 30 de démonstration (32 min au total). Pour raccourcir,
les diapos 8 (code Dapr), 9 (données), 15 (deux essais k6) et 17 (traces) peuvent être passées rapidement. Chaque note commence par la durée
de la diapo et l'heure de fin visée, par exemple « 1:30, fin à 3:40 ».
