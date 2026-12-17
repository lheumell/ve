#!/usr/bin/env python3
"""
veille.py — prix réels des voitures électriques aux enchères (VPauto, Alcopa).

    python3 veille.py                # collecte, calcule, écrit docs/voitures.json, alerte Telegram
    python3 veille.py --hors-ligne   # recalcule seulement (après un changement de modeles.py)
    python3 veille.py --sans-alerte  # n'envoie rien, affiche le message

Aucune dépendance : Python 3.9+ suffit. Tes critères sont dans recherche.json.

Tous les prix comparés sont des COÛTS TOTAUX : frais de vente et de dossier compris, hors carte grise et livraison.
"""
import argparse, collections, datetime as dt, html, http.cookiejar, json, math, pathlib, re, statistics, sys, time, urllib.request

from modeles import MODELES, PAS_UNE_VOITURE, identifier, norm

ICI = pathlib.Path(__file__).resolve().parent
DONNEES = ICI / "docs" / "voitures.json"
RECHERCHE = ICI / "recherche.json"
TELEGRAM = ICI / "telegram.json"
ALERTES = ICI / ".alertes.json"
PAUSE = 1.5                 # secondes entre deux pages, par politesse
PAGES_MAX = 15
JOURS_RESULTAT = 10         # on cherche le prix adjugé d'un lot VPauto jusqu'à 10 jours après la vente
AUJ = dt.date.today().isoformat()

# Frais en sus du prix : (taux, minimum, fixe). VPauto affiche « frais inclus » + dossier VE ; Alcopa : CGV 2026.
FRAIS = {"vpauto": (0, 0, 285), "alcopa": (0.144, 360, 185), "interencheres": (0.144, 360, 185)}

# Une enchère Alcopa monte jusqu'au matin de la vente : hausse médiane restante selon le nombre de jours avant la vente
# (mesurée sur 290 relevés d'octobre à décembre 2026). La mise à prix, elle, ne bouge pas.
HAUSSE = (1, 1.06, 1.11, 1.18, 1.20, 1.22, 1.30)

# Une voiture à problème fausse les moyennes : elle est signalée et écartée des calculs.
DEFAUT = re.compile(r"non roulant|accident(?!s? *: *non)|impossible de charger|batterie (?:de traction )?hs|moteur hs|hors service|en panne"
                    r"|vendu sur designation|pour pieces|ne demarre pas|epave|\bvei\b|\bvge\b|sans cle|grele|sinistre|defaut (?:de )?(?:charge|boite|batterie|moteur)")


# ─── Lecture des pages ───────────────────────────────────────────────────────
# VPauto retient le filtre « électrique » dans un cookie : sans lui, la page 2 montre tout le catalogue, diesels compris.
NAVIGATEUR = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def lire(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)", "Accept-Language": "fr-FR,fr;q=0.9"})
    with NAVIGATEUR.open(req, timeout=30) as r:
        page = r.read().decode("utf-8", "replace")
    time.sleep(PAUSE)
    return page


def en_texte(page):
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(html.unescape(re.sub(r"<[^>]+>", " ", page)))).strip()


def nombre(s):
    s = re.sub(r"[^\d,.]", "", s or "").strip(".,")
    s = re.sub(r"[.,](?=\d{3}\b)", "", s).replace(",", ".")
    return float(s) if s else None


def entier(s):
    v = nombre(s)
    return None if v is None else int(v)


def trouve(motif, texte):
    m = re.search(motif, texte, re.I)
    return m.group(1).strip() if m else None


def lire_soh(texte):
    t = norm(texte)
    m = re.search(r"(?:\bsoh\b|etat de sante|certificat batterie|\bmoba\b)[^\d%]{0,40}(\d{2,3}(?:[.,]\d+)?)\s*%", t)
    v = float(m.group(1).replace(",", ".")) if m else None
    return v if v and 50 <= v <= 100 else None


def prix_vpauto(t):
    """(prix, type) lus dans le texte d'une carte ou d'une fiche."""
    euros = r"\s*:?\s*(\d[\d\s.]*(?:,\d\d)?)\s*€"
    for motif, genre in ((r"v[ée]hicule adjug[ée]" + euros, "adjugé"), (r"ench[èe]re (?:courante|actuelle|en cours)" + euros, "enchère"),
                         (r"mise [àa] prix" + euros, "mise à prix"), (r"estimation\s*:?\s*\d[\d\s.]*€\s*-\s*(\d[\d\s.]*)€", "estimation")):
        v = entier(trouve(motif, t))
        if v:
            return v, genre
    return None, None


# ─── VPauto ──────────────────────────────────────────────────────────────────
def collecter_vpauto(connus):
    lots, total = {}, None
    for n in range(1, PAGES_MAX + 1):
        page = lire("https://www.vpauto.fr/vehicule/liste?energy=electrique" + (f"&page={n}" if n > 1 else ""))
        annonces = entier(trouve(r"\((\d[\d\s]*) véhicules\)", en_texte(page))) or 0
        total = total or annonces
        if annonces > 1.5 * total:
            print(f"  ! filtre « électrique » perdu en page {n} ({annonces} véhicules) : pages suivantes ignorées"); break
        neufs = 0
        for bloc in page.split('<article class="element"')[1:]:
            m = re.search(r'href="(/vehicule/(\w+)/[^"?]*)', bloc)
            if not m or f"vpauto:{m.group(2)}" in lots:
                continue
            neufs += 1
            bloc = bloc.split("</article>")[0]
            t, ident = en_texte(bloc), f"vpauto:{m.group(2)}"
            prix, genre = prix_vpauto(t)
            # titre : marque (h2) + version (h3)
            titre = " ".join(filter(None, (en_texte(trouve(r"<h2>(.*?)</h2>", bloc) or ""), en_texte(trouve(r"<h3>(.*?)</h3>", bloc) or ""))))
            lots[ident] = {"id": ident, "site": "vpauto", "url": "https://www.vpauto.fr" + m.group(1), "titre": titre,
                           "img": trouve(r'<img\s[^>]*?src="([^"]+)"', bloc), "annee": entier(trouve(r"\b(20\d\d) - \d[\d\s]*km", t)),
                           "km": entier(trouve(r"\b20\d\d - (\d[\d\s]*)km", t)) or None, "prix": prix, "type": genre}
        if not neufs:
            break
    # La fiche est lue une première fois, puis relue quand le km ou le prix vient d'être publié (cote et batterie arrivent avec).
    for ident, l in lots.items():
        ancien = connus.get(ident, {})
        if not ancien.get("vente") or any(l[k] and not ancien.get(k) for k in ("km", "prix")):
            try:
                l.update({k: v for k, v in fiche_vpauto(lire(l["url"])).items() if v is not None and k not in ("prix", "type")})
            except OSError as e:
                print(f"  ! {l['url']} : {e}")
    return lots


def fiche_vpauto(page):
    t = en_texte(page)
    prix, genre = prix_vpauto(t)
    mec = re.search(r"Mise en circulation : (\d\d)/(\d\d)/(\d{4})", t)
    vente = re.search(r'data-end-date="(\d{4})/(\d\d)/(\d\d) (\d\d:\d\d)', page)
    obs = trouve(r"Observation\(s\)(.*?)(?:Equipements/Options|Etat du véhicule)", t) or ""
    statut = "vendu" if genre == "adjugé" else "invendu" if re.search(r"n['’]a pas été adjugé", t) else None
    return {
        "prix": prix, "type": genre, "statut": statut,
        "mec": f"{mec.group(3)}-{mec.group(2)}" if mec else None, "annee": int(mec.group(3)) if mec else None,
        "km": entier(trouve(r"Kilométrage : (\d[\d\s]*)", t)) or None, "soh": lire_soh(t), "autonomie": entier(trouve(r"WLTP\D{0,12}(\d{3}) ?km", t)),
        "cote": entier(trouve(r"Cote(?: \d)? : (\d[\d\s]*)€", t)), "neuf": entier(trouve(r"Prix neuf(?: \d)? : (\d[\d\s]*)€", t)),
        "ch": entier(trouve(r"Puissance \(ch\) : (\d+)", t)), "kwh_lu": nombre(trouve(r"(\d{2,3}(?:[.,]\d)?)\s*kwh", t)),
        "dept": trouve(r"Localisation : (\d\d|2A|2B) -", t), "lieu": (trouve(r"Localisation : (?:\d\d|2A|2B) - ([^:]{2,30}?) (?:Type|Merci)", t) or "").title() or None,
        "fixe": entier(trouve(r"(\d+) € de frais de dossier", t)), "defaut": defaut(obs), "energie": trouve(r"Energie : (\S+)", t),
        "vente": f"{vente.group(1)}-{vente.group(2)}-{vente.group(3)} {vente.group(4)}" if vente else None,
    }


def defaut(texte):
    m = DEFAUT.search(norm(texte))
    return m.group(0) if m else None


def relever_resultats(lots):
    """Prix adjugé des lots VPauto dont la vente est passée (un invendu peut encore partir en après-vente)."""
    limite = (dt.date.today() - dt.timedelta(days=JOURS_RESULTAT)).isoformat()
    maintenant, n = dt.datetime.now().strftime("%Y-%m-%d %H:%M"), 0
    for l in lots.values():
        if l["site"] == "vpauto" and l["statut"] not in ("vendu", "retiré") and l.get("vente") and limite <= l["vente"] < maintenant:
            try:
                f = fiche_vpauto(lire(l["url"]))
            except OSError as e:
                print(f"  ! {l['url']} : {e}"); continue
            if f["statut"]:
                l["statut"] = f["statut"]
                if f["statut"] == "vendu":
                    if l.get("type") == "mise à prix":
                        l["map"] = l["prix"]             # sert à calibrer « mise à prix → prix final »
                    l["prix"], l["type"] = f["prix"], "adjugé"
                    n += 1
    print(f"  {n} nouveau(x) prix adjugé(s)")


# ─── Alcopa ──────────────────────────────────────────────────────────────────
def collecter_alcopa(connus):
    lots = {}
    for n in range(1, PAGES_MAX + 1):
        page = lire("https://www.alcopa-auction.fr/recherche?energy_families%5B%5D=EL&category_view=VP" + (f"&page={n}" if n > 1 else ""))
        neufs = 0
        for bloc in page.split('<div class="card h-100">')[1:]:
            m = re.search(r'href="(/voiture-occasion/[^"]+?-(\d+))"', bloc)
            if not m or f"alcopa:{m.group(2)}" in lots:
                continue
            neufs += 1
            t, ident = en_texte(bloc), f"alcopa:{m.group(2)}"
            marque = en_texte(trouve(r'<i class="fa fa-car[^>]*></i>([^<]*)', bloc) or "")
            version = en_texte(trouve(r'<p class="mb-2">(.*?)</p>', bloc.replace("\n", " ")) or "")
            date = re.search(r"\b(\d\d)/(\d\d)/(20\d\d)\b", t)
            ts = trouve(r'data-ts="(\d{10})"', bloc)
            enchere, depart = (entier(trouve(m_ + r" : (\d[\d\s]*)€", t)) for m_ in ("Enchère courante", "Mise à prix"))
            lots[ident] = {
                "id": ident, "site": "alcopa", "url": "https://www.alcopa-auction.fr" + m.group(1),
                "titre": f"{marque.split(' | ')[0]} {version or marque.split(' | ')[-1]}".strip(), "indice": marque,
                "img": trouve(r'<img src="(https://photos[^"]+)"', bloc), "annee": entier(trouve(r"1ère mise : (20\d\d)", t)),
                "km": entier(trouve(r"1ère mise : 20\d\d (\d[\d\s]*) km", t) or trouve(r"(\d{1,3}(?: \d{3})*) km", t)), "soh": lire_soh(t),
                "lieu": en_texte(trouve(r'title="Lieu de stockage"[^>]*>(.*?)</p>', bloc.replace("\n", " ")) or "") or None,
                "prix": enchere or depart, "type": "enchère" if enchere else "mise à prix" if depart else None, "defaut": defaut(t),
                "vente": (f"{date.group(3)}-{date.group(2)}-{date.group(1)}" if date else None),
            }
            if ts and date:
                lots[ident]["vente"] += dt.datetime.fromtimestamp(int(ts)).strftime(" %H:%M")
        if not neufs:
            break
    return lots


# ─── Base de lots ────────────────────────────────────────────────────────────
def fusionner(lots, trouves, site):
    for ident, l in trouves.items():
        l["au"] = AUJ                            # date du prix relevé
        ancien = lots.get(ident)
        if ancien:
            if ancien["statut"] == "vendu":
                continue
            if l["type"] == "enchère" and ancien.get("type") == "mise à prix":
                l["map"] = ancien["prix"]
            ancien.update({k: v for k, v in l.items() if v is not None})
            ancien["statut"] = "à venir"
        else:
            lots[ident] = {**l, "statut": "à venir", "vu": AUJ}
    for l in lots.values():                      # disparu du catalogue avant sa vente
        if l["site"] == site and l["statut"] == "à venir" and l["id"] not in trouves and (l.get("vente") or "")[:10] > AUJ:
            l["statut"] = "retiré"


def qualifier(lots):
    """Modèle, batterie et statut de chaque lot (recalculés à chaque passage : modeles.py peut évoluer)."""
    for l in lots.values():
        if (l.get("annee") or 9999) < 2009:      # aucune électrique de série avant : date mal saisie
            l["annee"] = l["mec"] = None
        l["modele"], kwh = identifier(f"{l['titre']} {l.get('indice') or ''}")
        l["kwh"] = kwh or l.get("kwh_lu")
        if l["modele"] is None and l["site"] != "interencheres" and not PAS_UNE_VOITURE.search(norm(l["titre"])):
            mots = re.sub(r"en pr[ée]paration ", "", l["titre"], flags=re.I).split()[:2]        # modèle inconnu de modeles.py : marque + premier mot
            l["modele"] = " ".join(mots).title() if len(mots) == 2 else None
        if l["statut"] == "à venir" and (l.get("vente") or "9")[:10] < AUJ:
            l["statut"] = "passé"                # vente passée, prix final inconnu


def frais(l):
    taux, mini, fixe = l.get("frais") or FRAIS[l["site"]]
    return taux, mini, l.get("fixe") or fixe


def cout_total(l, prix):
    taux, mini, fixe = frais(l)
    return prix + max(prix * taux, mini) + fixe


def enchere_pour(l, cout):
    """Enchère maximale pour ne pas dépasser ce coût total, arrondie à la centaine inférieure."""
    taux, mini, fixe = frais(l)
    return max(0, int(min(cout - fixe - mini, (cout - fixe) / (1 + taux)) // 100 * 100))


# ─── Prix : du prix affiché au prix final, puis valeur d'une voiture ─────────
def quantile(v, q):
    v = sorted(v); i = (len(v) - 1) * q; b = int(i)
    return v[b] + (v[min(b + 1, len(v) - 1)] - v[b]) * (i - b)


def calibrer(lots):
    """De combien le prix final dépasse-t-il le prix affiché avant la vente ? Mesuré sur les ventes dont on connaît les deux."""
    vehicule = {}
    for l in lots.values():                      # le même véhicule, vendu et relevé sur un autre site
        if l["statut"] == "vendu" and (l.get("km") or 0) > 100:
            vehicule[l["km"], l.get("annee"), l["vente"][:10]] = l["prix"]
    ecarts = collections.defaultdict(list)
    for l in lots.values():
        if l["statut"] == "vendu":
            for cle, genre in (("map", "mise à prix"), ("est", "estimation")):
                if (l.get(cle) or 0) >= 3000:
                    ecarts[l["site"], genre].append(l["prix"] / l[cle])
        elif l.get("vente") and (l.get("prix") or 0) >= 3000 and l.get("type"):
            final = vehicule.get((l.get("km"), l.get("annee"), l["vente"][:10]))
            if final:
                ecarts[l["site"], l["type"]].append(final / l["prix"])
    defauts = {"mise à prix": 1.12, "enchère": 1.12, "estimation": 1.05}
    return {(s, g): (statistics.median(ecarts[s, g]) if len(ecarts[s, g]) >= 8 else d) for s in FRAIS for g, d in defauts.items()}, ecarts


def prix_final(l, facteurs):
    """Prix final probable d'après le dernier prix affiché."""
    if l["reel"]:
        return l["prix"]
    p = l["prix"] * facteurs[l["site"], l["type"]]
    if l["site"] == "alcopa" and l["type"] == "enchère" and l.get("vente"):
        jours = (dt.date.fromisoformat(l["vente"][:10]) - dt.date.fromisoformat(l.get("au") or l["vente"][:10])).days
        p *= HAUSSE[max(0, min(jours, len(HAUSSE) - 1))]
    return p


def age(l):
    """Âge en années le jour de la vente."""
    a, m = (map(int, l["mec"].split("-")) if l.get("mec") else (l["annee"], 7))
    v = l.get("vente") or l.get("vu") or AUJ
    return max(0.0, int(v[:4]) + int(v[5:7]) / 12 - a - m / 12)


def resoudre(a, b):
    """Système linéaire par pivot de Gauss."""
    n = len(b); m = [r[:] + [b[i]] for i, r in enumerate(a)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(m[k][i])); m[i], m[p] = m[p], m[i]
        for k in range(i + 1, n):
            f = m[k][i] / m[i][i]
            m[k] = [x - f * y for x, y in zip(m[k], m[i])]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (m[i][n] - sum(m[i][k] * x[k] for k in range(i + 1, n))) / m[i][i]
    return x


def traits(l):
    return [age(l), l["km"] / 10000, math.log((l.get("kwh") or 50) / 50)]


def effets(ref):
    """Effet moyen de l'âge, du kilométrage et de la batterie sur le prix, à modèle égal (moindres carrés)."""
    groupes = collections.defaultdict(list)
    for l in ref:
        groupes[l["modele"]].append(l)
    xx, xy = [[0.0] * 3 for _ in range(3)], [0.0] * 3
    for g in groupes.values():
        p = [1 if l["reel"] else 0.4 for l in g]
        moy = [sum(w * v for w, v in zip(p, col)) / sum(p) for col in zip(*[traits(l) + [math.log(l["cout"])] for l in g])]
        for l, w in zip(g, p):
            d = [v - m for v, m in zip(traits(l) + [math.log(l["cout"])], moy)]
            for i in range(3):
                xy[i] += w * d[i] * d[3]
                for k in range(3):
                    xx[i][k] += w * d[i] * d[k]
    for i in range(3):
        xx[i][i] += 0.01
    return resoudre(xx, xy)


def valeur(l, par_modele, coefs):
    """Ce que vaut ce véhicule : médiane des ventes du même modèle, ramenées à son âge, son km et sa batterie.
    Renvoie (valeur, nombre de ventes proches) ou (None, 0)."""
    x, comparables = traits(l), []
    for r in par_modele.get(l["modele"], ()):
        if r["vehicule"] == l["vehicule"]:
            continue
        d = [a - b for a, b in zip(x, traits(r))]
        if abs(d[0]) > 3.5 or abs(d[1]) > 9:
            continue
        poids = (1 if r["reel"] else 0.4) * math.exp(-abs(d[0]) / 1.5 - abs(d[1]) / 4 - abs(d[2]) * 4)
        comparables.append((r["cout"] * math.exp(sum(c * v for c, v in zip(coefs, d))), poids))
    if len(comparables) < 3:
        return None, 0
    comparables.sort(); moitie, cumul = sum(p for _, p in comparables) / 2, 0
    for v, p in comparables:
        cumul += p
        if cumul >= moitie:
            return round(v, -2), len(comparables)


def calculer(lots):
    facteurs, ecarts = calibrer(lots)
    meilleurs = {}
    for l in lots.values():
        l["reel"] = l["statut"] == "vendu"
        l["cout"] = None
        if l.get("prix") and l.get("type"):
            l["cout"] = round(cout_total(l, prix_final(l, facteurs)))
        # un même véhicule est souvent annoncé sur deux sites ou remis en vente : il ne compte qu'une fois
        precis = l.get("km") and l["km"] > 100
        l["vehicule"] = f"{l['modele']}/{l.get('annee')}/{l['km']}" if precis else l["id"]
        rang = (l["statut"] == "à venir", l["reel"], l["site"] != "interencheres", l.get("vente") or "")
        if l["vehicule"] not in meilleurs or rang > meilleurs[l["vehicule"]][0]:
            meilleurs[l["vehicule"]] = (rang, l["id"])
    retenus = {i for _, i in meilleurs.values()}
    for l in lots.values():
        l["double"] = l["id"] not in retenus
    ref = [l for l in lots.values() if not l["double"] and l["modele"] and l["cout"] and l.get("km") is not None and l.get("annee")
           and not l.get("defaut") and l["statut"] in ("vendu", "passé") and l["prix"] >= 1000]
    for tour in range(2):
        coefs = effets(ref)
        par_modele = collections.defaultdict(list)
        for l in ref:
            par_modele[l["modele"]].append(l)
        for l in lots.values():
            l["valeur"], l["n"] = (valeur(l, par_modele, coefs) if l["modele"] and l.get("km") is not None and l.get("annee") else (None, 0))
            l["ref"] = False
        if tour == 0:                            # prix d'appel symbolique (« 1 000 € ») : ce n'est pas un prix de vente
            ref = [l for l in ref if l["reel"] or not l["valeur"] or l["cout"] >= 0.6 * l["valeur"]]
    for l in ref:
        l["ref"] = True
    return facteurs, ecarts, coefs


# ─── Alerte Telegram : un seul message par jour, au plus ─────────────────────
def correspond(l, r):
    """Le lot entre-t-il dans les critères de recherche.json ? Une information absente n'élimine pas."""
    return (l["statut"] == "à venir" and not l["double"] and not l.get("defaut") and l["modele"] in r["modeles"]
            and (l.get("km") or 0) <= r["km_max"] and (l.get("annee") or 9999) >= r["annee_min"]
            and (l.get("kwh") or 999) >= r["batterie_min"] and (l.get("soh") or 100) >= r["soh_min"]
            and (l["cout"] or l["valeur"] or 0) <= r["budget"])


def euros(x):
    return f"{x:,.0f} €".replace(",", " ")


def ligne(l, budget):
    d = l.get("vente")
    return (f'• <a href="{html.escape(l["url"], quote=True)}">{html.escape(l["modele"])}</a> {l.get("annee") or "?"}, '
            f'{euros(l["km"])[:-2] if l.get("km") is not None else "?"} km' + (f', {l["kwh"]:g} kWh' if l.get("kwh") else "")
            + (f"\n   vaut ~{euros(l['valeur'])}, n'enchéris pas au-delà de <b>{euros(min(l['max'], enchere_pour(l, budget)))}</b>" if l.get("max") else "")
            + (f"\n   vente le {d[8:10]}/{d[5:7]}{' à ' + d[11:] if d[11:] else ''}" if d else ""))


def alerter(lots, r, pannes, envoyer):
    etat = json.loads(ALERTES.read_text()) if ALERTES.exists() else {"vus": [], "rappels": [], "pannes": []}
    miens = sorted((l for l in lots.values() if correspond(l, r)), key=lambda l: (l["cout"] or 1e9) / (l["valeur"] or 1e9))
    parties = []
    if set(pannes) - set(etat["pannes"]):
        parties.append("⚠️ Plus aucune annonce reçue de : " + ", ".join(pannes) + ". Le site a peut-être changé.")
    if AUJ >= r["recherche_active_le"]:
        demain = (dt.date.today() + dt.timedelta(days=1)).isoformat()
        rappels = [l for l in miens if (l.get("vente") or "")[:10] in (AUJ, demain) and l["id"] not in etat["rappels"]]
        neufs = [l for l in miens if l.get("km") and l["id"] not in etat["vus"] and l not in rappels]   # sans km, on attend la fiche complète
        if rappels:
            parties.append("⏰ <b>Vente aujourd'hui ou demain</b>\n" + "\n".join(ligne(l, r["budget"]) for l in rappels[:6]))
        if neufs:
            parties.append(f"🆕 <b>{len(neufs)} nouvelle(s) voiture(s) pour toi</b>\n" + "\n".join(ligne(l, r["budget"]) for l in neufs[:6]))
        etat["rappels"] += [l["id"] for l in rappels]
    elif dt.date.today().weekday() == 0:          # avant la recherche active : un point le lundi
        semaine = (dt.date.today() - dt.timedelta(days=7)).isoformat()
        ventes = sorted((l for l in lots.values() if l["ref"] and l["reel"] and l["modele"] in r["modeles"] and l["vente"][:10] >= semaine
                         and (l.get("kwh") or 999) >= r["batterie_min"] and l["km"] <= r["km_max"]), key=lambda l: l["cout"])
        if ventes:
            parties.append(f"📊 <b>{len(ventes)} de tes modèles vendus cette semaine</b>, les moins chers (frais compris) :\n" + "\n".join(
                f'• {html.escape(l["modele"])} {l["annee"]}, {euros(l["km"])[:-2]} km : <b>{euros(l["cout"])}</b>' for l in ventes[:5]))
    etat["vus"] = sorted(set(etat["vus"]) | {l["id"] for l in miens if l.get("km")}) if AUJ >= r["recherche_active_le"] else []
    etat["pannes"] = pannes
    message = "\n\n".join(parties)
    print(re.sub(r"<[^>]+>", "", message) or "Aucune alerte aujourd'hui.")
    if not envoyer:
        return
    if message:
        if not TELEGRAM.exists():
            print("telegram.json absent : alerte non envoyée"); return
        c = json.loads(TELEGRAM.read_text())
        corps = json.dumps({"chat_id": c["chat_id"], "text": message, "parse_mode": "HTML", "disable_web_page_preview": True}).encode()
        urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{c['token']}/sendMessage", corps,
                                                      {"Content-Type": "application/json"}), timeout=20)
    ALERTES.write_text(json.dumps(etat, ensure_ascii=False))


# ─── Programme ───────────────────────────────────────────────────────────────
def main():
    a = argparse.ArgumentParser(description="Prix réels des voitures électriques aux enchères")
    a.add_argument("--hors-ligne", action="store_true", help="recalcule sans aller sur les sites")
    a.add_argument("--sans-alerte", action="store_true", help="n'envoie pas de message Telegram")
    a = a.parse_args()

    sys.stdout.reconfigure(line_buffering=True)   # le journal du cron se remplit au fur et à mesure
    r = json.loads(RECHERCHE.read_text(encoding="utf-8"))
    base = json.loads(DONNEES.read_text(encoding="utf-8")) if DONNEES.exists() else {"lots": []}
    lots, pannes = {l["id"]: l for l in base["lots"]}, []
    if not a.hors_ligne:
        for site, collecter in (("vpauto", collecter_vpauto), ("alcopa", collecter_alcopa)):
            print(f"[{site}]")
            try:
                trouves = collecter(lots)
            except OSError as e:
                print(f"  ! {e}"); trouves = {}
            print(f"  {len(trouves)} annonces")
            if trouves:
                fusionner(lots, trouves, site)
            else:
                pannes.append(site)              # site en panne : on garde ce qu'on savait
        print("[résultats des ventes]")
        relever_resultats(lots)

    qualifier(lots)
    facteurs, ecarts, coefs = calculer(lots)
    for l in lots.values():
        annonce = l["statut"] == "à venir" and l["valeur"]
        l["max"] = enchere_pour(l, l["valeur"]) if annonce else None
        l["bareme"] = frais(l) if annonce else None

    # une ligne par lot : les différences git restent petites ; les champs vides ne sont pas écrits
    # et une vente passée perd sa photo (le lien du site suffit).
    inutiles = {"vehicule", "reel"}
    lignes = [json.dumps({k: v for k, v in l.items() if v not in (None, False, "") and k not in (inutiles if l["statut"] == "à venir" else inutiles | {"img", "n"})}, ensure_ascii=False, separators=(",", ":"))
              for l in sorted(lots.values(), key=lambda l: l["id"])]
    tete = json.dumps({"maj": base.get("maj") if a.hors_ligne else dt.datetime.now().astimezone().isoformat(timespec="minutes"),
                       "recherche": r, "effets": [round(c, 5) for c in coefs],      # la page estime elle-même les annonces saisies
                       "motifs": [[nom, m.pattern, [[v.pattern, k] for v, k in versions]] for nom, m, versions in MODELES]}, ensure_ascii=False)
    provisoire = DONNEES.with_suffix(".tmp")     # écrit à côté puis renomme : jamais de fichier à moitié écrit
    provisoire.write_text(tete[:-1] + ',\n"lots":[\n' + ",\n".join(lignes) + "\n]}\n", encoding="utf-8")
    provisoire.replace(DONNEES)
    c = collections.Counter(l["statut"] for l in lots.values())
    print(f"{len(lots)} lots {dict(c)} ; {sum(l['ref'] for l in lots.values())} ventes utilisées pour les prix")
    print("Effets : " + ", ".join(f"{n} {100 * (math.exp(v) - 1):+.1f} %" for n, v in zip(("un an", "10 000 km"), coefs)))
    alerter(lots, r, pannes, not a.sans_alerte and not a.hors_ligne)
    if pannes:
        sys.exit(1 if len(pannes) == 2 else 0)


if __name__ == "__main__":
    main()
