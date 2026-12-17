"""Reconnaît le modèle et la batterie d'une voiture électrique à partir du titre d'une annonce.

Ajouter un modèle = une ligne : (nom affiché, motif, [(motif de version, kWh), …]).
Le premier modèle dont le motif correspond gagne ; la première version qui correspond donne la batterie.
Les motifs s'appliquent à un texte en minuscules et sans accents.
"""
import re
import unicodedata

GRANDE = r"long.?range|grande autonomie|performance|dual motor|\bawd\b|\b7[5-9]\s*kwh"
PSA = [(r"\b15[4-8]\s*(?:ch|cv)?\b|54\s*kwh|51\s*kwh", 54), (r"", 50)]
R5 = [(r"\b150\b|52\s*kwh|autonomie.confort", 52), (r"", 40)]
VAG = [(r"\bpro s\b|7[79]\s*kwh|8[0-6]\s*kwh|\b286\b", 77), (r"\bpure\b|4[58]\s*kwh|5[0-5]\s*kwh|\b14[5-9]\b", 52)]

MODELES = [
    ("Tesla Model 3", r"model[e]?\s?3\b", [(GRANDE, 75), (r"", 57)]),
    ("Tesla Model Y", r"model[e]?\s?y\b", [(GRANDE, 75), (r"", 60)]),
    ("Tesla Model S", r"model[e]?\s?s\b", []),
    ("Tesla Model X", r"model[e]?\s?x\b", []),
    ("Renault Mégane E-Tech", r"megane.*(?:ev\s?[46]0|electri|autonomie|1[23]0\s*ch|220\s*ch|[46]0\s*kwh|e-?tech 100)|meg?ane e-?tech$",
     [(r"ev\s?40|\b40\s*kwh|\b130\b", 40), (r"", 60)]),
    ("Renault Scénic E-Tech", r"scenic.*(?:e-?tech|electri)", [(r"\b170\b|60\s*kwh", 60), (r"", 87)]),
    ("Renault Zoe", r"\bzoe\b", [(r"r110|r135|52\s*kwh|e-?tech", 52), (r"r90|q90|r75|z\.?e\.? ?40|4[01]\s*kwh", 41)]),
    ("Renault 5", r"\b(?:renault|r)\s?5\b", R5),
    ("Renault 4", r"\b(?:renault|r)\s?4\b", R5),
    ("Renault Twingo", r"\btwingo\b", [(r"", 22)]),
    ("Renault Kangoo", r"\bkangoo\b", []),
    ("Dacia Spring", r"\bspring\b|\bdacia (?:45|65) ?ch", [(r"", 27)]),
    ("Fiat 500e", r"\bfiat 500c?$|\b500c?\s?(?:e\b|elec|3\s?\+\s?1|42\s*kwh)|\b500\b.*(?:42\s*kwh|electri|\b118\b|\b95\s*ch)", [(r"\b95\b|2[34](?:[.,]\d)?\s*kwh", 24), (r"", 42)]),
    ("Fiat 600e", r"\b600\s?e\b|\b600\b.*electri", [(r"", 54)]),
    ("Peugeot 208", r"\b208\b", PSA),
    ("Peugeot 2008", r"\b2008\b", PSA),
    ("Peugeot 308", r"\b308\b", [(r"", 54)]),
    ("Peugeot 3008", r"\b3008\b", [(r"9[678]\s*kwh|\b230\b", 97), (r"", 73)]),
    ("Peugeot 408", r"\b408\b", [(r"", 58)]),
    ("Peugeot 5008", r"\b5008\b", [(r"", 73)]),
    ("Peugeot Rifter", r"rifter", [(r"", 50)]),
    ("Peugeot iOn", r"\bion\b", [(r"", 15)]),
    ("Citroën ë-C3", r"\be?-?c3\b", [(r"", 44)]),
    ("Citroën ë-C4", r"\be?-?c4\b", PSA),
    ("Citroën C-Zero", r"c-?zero", [(r"", 15)]),
    ("Citroën Berlingo", r"berlingo", [(r"", 50)]),
    ("DS 3", r"\bds\s?3\b", PSA),
    ("Opel Corsa", r"\bcorsa\b", PSA),
    ("Opel Mokka", r"\bmokka\b", PSA),
    ("Opel Astra", r"\bastra\b", [(r"", 54)]),
    ("Jeep Avenger", r"\bavenger\b", [(r"", 54)]),
    ("VW ID.3", r"\bid\.?\s?3\b", VAG + [(r"", 58)]),
    ("VW ID.4", r"\bid\.?\s?4\b", VAG + [(r"", 77)]),
    ("VW ID.5", r"\bid\.?\s?5\b", VAG + [(r"", 77)]),
    ("VW ID.7", r"\bid\.?\s?7\b", [(r"", 77)]),
    ("VW ID. Buzz", r"\bid\.?\s?buzz", [(r"", 77)]),
    ("VW e-Golf", r"e-?golf", [(r"", 32)]),
    ("VW e-Up", r"e-?up\b", []),
    ("Skoda Enyaq", r"enyaq", [(r"\b50\b", 52), (r"\b60\b", 58), (r"", 77)]),
    ("Skoda Elroq", r"elroq", [(r"\b50\b", 52), (r"\b60\b", 59), (r"", 77)]),
    ("Cupra Born", r"\bborn\b", [(r"7[79]\s*kwh|\b79\b", 77), (r"", 58)]),
    ("Cupra Tavascan", r"tavascan", [(r"", 77)]),
    ("Audi e-tron GT", r"e-?tron gt", []),
    ("Audi Q4 e-tron", r"\bq4\b", [(r"\b35\b|5[25]\s*kwh", 52), (r"", 77)]),
    ("Audi Q6 e-tron", r"\bs?q6\b", []),
    ("Audi Q8 e-tron", r"\bs?q8\b.*e-?tron|\bq8 e-?tron", []),
    ("Audi A6 e-tron", r"\bs?a?6\b.*e-?tron", []),
    ("Audi e-tron", r"audi.*\be-?\s?tron\b", [(r"\b50\b|71\s*kwh", 71), (r"", 95)]),
    ("Porsche Taycan", r"taycan", []),
    ("Porsche Macan", r"macan", []),
    ("MG MG4", r"\bmg\s?4\b", [(r"standard|5[01]\s*kwh|\b170\b", 51), (r"77\s*kwh|\b245\b", 77), (r"", 64)]),
    ("MG MG5", r"\bmg\s?5\b", []),
    ("MG ZS EV", r"\bzs\b", [(r"standard|51\s*kwh", 51), (r"", 70)]),
    ("MG Marvel R", r"marvel", [(r"", 70)]),
    ("Kia Niro EV", r"\bniro\b", [(r"\b39\s*kwh|\b136\b|\b100\s*kw\b", 39), (r"", 64)]),
    ("Kia Soul EV", r"\bsoul\b", [(r"64\s*kwh|\b204\b", 64), (r"39\s*kwh|\b136\b", 39), (r"\b110\b", 30)]),
    ("Kia EV3", r"\bev\s?3\b", [(r"58\s*kwh", 58), (r"", 81)]),
    ("Kia EV6", r"\bev\s?6\b", [(r"58\s*kwh|\b170\b", 58), (r"", 77)]),
    ("Kia EV9", r"\bev\s?9\b", [(r"", 100)]),
    ("Hyundai Kona", r"\bkona\b", [(r"\b39\b|\b13[56]\s?(?:ch|cv)?\b", 39), (r"48\s*kwh|\b15[56]\b", 48), (r"\b6[45](?:[.,]\d)?\s*kwh|\b204\s?(?:ch|cv)?\b|\b21[78]\b|\b150\s*kw\b", 64)]),
    ("Hyundai Ioniq 5", r"ioniq\s?5", [(r"58\s*kwh|\b170\b", 58), (r"", 77)]),
    ("Hyundai Ioniq 6", r"ioniq\s?6", [(r"", 77)]),
    ("Hyundai Ioniq", r"\bioniq\b", [(r"", 38)]),
    ("Hyundai Inster", r"inster", []),
    ("Nissan Ariya", r"ariya", [(r"87\s*kwh|\b242\b|\b306\b", 87), (r"", 63)]),
    ("Nissan Leaf", r"\bleaf\b", [(r"e\+|6[02]\s*kwh|\b217\b", 62), (r"40\s*kwh|\b150\b", 40), (r"30\s*kwh", 30), (r"24\s*kwh", 24)]),
    ("BMW i3", r"\bi3\b", []),
    ("BMW i4", r"\bi4\b", [(r"edrive\s?35", 67), (r"", 81)]),
    ("BMW i5", r"\bi5\b", [(r"", 81)]),
    ("BMW i7", r"\bi7\b", []),
    ("BMW iX1", r"\bix1\b", [(r"", 65)]),
    ("BMW iX2", r"\bix2\b", [(r"", 65)]),
    ("BMW iX3", r"\bix3\b", [(r"", 74)]),
    ("BMW iX", r"\bix\b", []),
    ("Mini Countryman E", r"countryman.*electri", [(r"", 65)]),
    ("Mini Cooper SE", r"^(?!.*countryman).*(?:\bcooper se\b|mini.*electri)", [(r"", 33)]),
    ("Mercedes EQA", r"\beqa\b", [(r"", 67)]),
    ("Mercedes EQB", r"\beqb\b", [(r"", 67)]),
    ("Mercedes EQC", r"\beqc\b", [(r"", 80)]),
    ("Mercedes EQE", r"\beqe\b", []),
    ("Mercedes EQS", r"\beqs\b", []),
    ("Mercedes EQV", r"\beqv\b", []),
    ("Volvo EX30", r"\bex\s?30\b", []),
    ("Volvo EX40/XC40", r"\bxc40\b|\bex40\b", [(r"", 69)]),
    ("Volvo C40", r"\bc40\b|\bec40\b", [(r"", 69)]),
    ("Polestar 2", r"polestar\s?2", []),
    ("Ford Mustang Mach-E", r"mach.?e\b", [(r"9[189]\s*kwh|extended|etendue", 91), (r"", 70)]),
    ("Ford Explorer", r"ford.*explorer", [(r"", 77)]),
    ("Mazda MX-30", r"mx-?30", [(r"", 35)]),
    ("Toyota bZ4X", r"bz4x", [(r"", 71)]),
    ("Subaru Solterra", r"solterra", [(r"", 71)]),
    ("Honda e", r"honda e\b", [(r"", 35)]),
    ("Smart #1", r"smart\b.*(?:#|\b)1\b", [(r"", 62)]),
    ("Smart #3", r"smart\b.*(?:#|\b)3\b", [(r"", 62)]),
    ("Smart EQ", r"fortwo|forfour", [(r"", 17)]),
    ("Seres 3", r"seres", [(r"", 52)]),
    ("Leapmotor T03", r"\bt03\b", [(r"", 37)]),
    ("Leapmotor C10", r"leapmotor.*c10", []),
    ("BYD Atto 3", r"atto\s?3", [(r"", 60)]),
    ("BYD Dolphin", r"dolphin", []),
    ("BYD Seal", r"\bseal\b", []),
    ("Xpeng G6", r"\bg6\b", []),
    ("Xpeng G9", r"\bg9\b", []),
    ("Jaguar I-Pace", r"i-?pace", [(r"", 90)]),
    ("Lotus Eletre", r"eletre", []),
]
MODELES = [(nom, re.compile(m), [(re.compile(v), k) for v, k in versions]) for nom, m, versions in MODELES]

PAS_UNE_VOITURE = re.compile(
    r"\bv[e]los?\b|\byadea\b|trottinette|scooter|\bmotos?\b|motocross|motorcycle|\bquads?\b|cyclomoteur|gyropode|hoverboard|draisienne|triporteur"
    r"|\bligier\b|\baixam\b|microcar|chatenet|voiturette|topolino|\bami\b|twizy|silence s0|\bce ?04\b|\bduo\b|\bbolide\b|\bpulse \d|\bz\.?e\.? ?33|tracteur|remorque"
    r"|chariot|\bengin|tondeuse|karting|golfette|sans permis|fourgon|\bfgn\b|camion|utilitaire|\bctte\b|\bvan\b|\bvu\b|\bexpress\b"
    r"|\bexpert\b|jumpy|vivaro|proace|lot de \d")
THERMIQUE = re.compile(
    r"hybrid|\bhyb\b|phev|\bhev\b|plug.?in|rechargeable|mhev|essence|diesel|gazole|\b[cb]?hdi\b|\btdi\b|\bdci\b|\btsi\b|tfsi|\btce\b|puretech|\bgpl\b|bioethanol"
    r"|bluehdi|\bthp\b|\bt[468]\b")
CYLINDREE = re.compile(r"(?<![\d.,])[0-3]\.\d(?!\d)(?!\s*k)")   # « 1.5 » : moteur thermique, sauf si l'annonce dit « électrique »


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[\s|_]+", " ", s).strip()


def identifier(titre):
    """(modèle, kWh) ; (None, None) si ce n'est pas une voiture électrique reconnue."""
    t = norm(titre)
    if PAS_UNE_VOITURE.search(t) or THERMIQUE.search(t) or (CYLINDREE.search(t) and not re.search(r"electri|\b500c? ?e\b|e-?up\b", t)):
        return None, None
    for nom, motif, versions in MODELES:
        if motif.search(t):
            return nom, next((k for v, k in versions if v.search(t)), None)
    return None, None
