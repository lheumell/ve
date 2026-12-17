# Ma prochaine voiture

Combien coûte vraiment une voiture électrique aux enchères, et laquelle acheter ?
Chaque matin, l'outil relève VPauto et Alcopa, note les prix adjugés et publie une page.

**La page : https://lheumell.github.io/ve/**, ou en local : `python3 -m http.server -d docs`, puis http://localhost:8000

- **Prix par modèle** : prix moyen, fourchette, part des ventes dans ton budget. Clique sur un modèle pour le détail
  (prix selon le kilométrage et l'année, meilleurs prix trouvés, annonces en cours).
- **En vente maintenant** : les annonces qui correspondent à tes critères, avec leur valeur et l'enchère à ne pas dépasser.
- **Vérifier une annonce** : le prix d'une annonce La Centrale, AutoScout24 ou autre est-il bon ? Sur ordinateur, glisse le bouton
  « Bon prix ? » dans tes favoris et clique dessus depuis l'annonce. Sur téléphone, colle le texte de l'annonce.
  Les annonces gardées forment un carnet privé, enregistré seulement dans ton navigateur.

## Régler sa recherche

Tout est dans `recherche.json` : budget tout compris, km, année, batterie, modèles suivis.
Ces valeurs servent de départ à la page et décident des alertes Telegram.
Les filtres et les ★ modifiés dans la page restent dans ton navigateur : ils ne changent pas les alertes.

`recherche_active_le` fixe le début de la recherche. Avant cette date, Telegram envoie un résumé le lundi.
À partir de cette date, il envoie au plus un message par jour : nouvelles voitures pour toi, ventes du jour et du lendemain.

## Commandes

```bash
./publish.sh                     # collecte, publie, alerte (c'est ce que lance cron)
python3 veille.py --sans-alerte  # collecte sans publier ni alerter
python3 veille.py --hors-ligne   # recalcule tout, après une modification de modeles.py
```

Il faut seulement Python 3.9 ou plus, sans rien installer. Cron : `0 9 * * * cd /home/lheumell/my/ve-site && ./publish.sh >> cron.log 2>&1`

## Fichiers

| Fichier | Rôle |
|---|---|
| `recherche.json` | tes critères |
| `veille.py` | collecte, calcul des prix, alertes |
| `modeles.py` | reconnaissance des modèles (un modèle = une ligne) |
| `docs/index.html` | la page |
| `docs/voitures.json` | toutes les voitures vues depuis octobre 2026 |
| `telegram.json` | `{"token": "...", "chat_id": "..."}`, facultatif, jamais publié |

## D'où viennent les prix

- **VPauto** publie le prix adjugé : c'est un prix réel.
- **Alcopa** ne le publie pas. Il est estimé d'après la dernière enchère vue et l'écart habituel avec le prix final,
  mesuré sur les voitures dont on connaît les deux. Si un modèle a au moins 3 prix réels, sa moyenne n'utilise qu'eux.
- **Interenchères** n'est plus relevé : le site bloque les robots et reprend souvent les annonces des deux autres.
  Son historique d'octobre à décembre 2026, avec 117 prix réels, est conservé.

- **La Centrale et AutoScout24** ne sont pas relevés : le premier bloque les robots, les conditions du second interdisent
  l'interrogation automatique. La page ne lit que l'annonce que tu as ouverte, et propose des liens de recherche par modèle.
  Le « prix normal chez un pro » est la valeur aux enchères plus 8 % (`REPERE` dans `docs/index.html`), écart mesuré sur 20 Tesla Model 3.

La **valeur** d'une voiture est la médiane des ventes du même modèle, ramenées à son âge, son kilométrage et sa batterie.
