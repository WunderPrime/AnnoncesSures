"""Génère un jeu de données réaliste (utilisateurs, annonces, signalements) puis calcule les scores.

Usage (depuis backend/) :
    python -m scripts.generate_data                 # 1000 annonces, ~12 % de fausses
    python -m scripts.generate_data --annonces 2000 --taux-fausses 0.15

ATTENTION : vide les collections utilisateurs, annonces, signalements et decisions_moderation.

Chaque annonce porte un champ caché `est_fausse` (vérité terrain) qui sert à évaluer
le moteur de scoring (scripts/evaluate.py) et à entraîner le modèle texte. Il n'est
jamais renvoyé par l'API.

Comptes de démo créés :
    moderateur@demo.ma   / moderateur123
    vendeur@demo.ma      / vendeur123
    utilisateur@demo.ma  / utilisateur123
    Tous les autres comptes générés : motdepasse123
"""
import argparse
import asyncio
import random
from datetime import timedelta

from bson import ObjectId
from faker import Faker

from app import graph
from app.db import get_db
from app.security import hacher_mot_de_passe
from app.services.scoring import champs_derives, rescorer_tout
from app.utils import maintenant
from scripts.init_db import creer_collections, creer_index

VILLES = {  # ville: (facteur de prix, poids de fréquence, quartiers)
    "Casablanca": (1.25, 22, ["Maârif", "Gauthier", "Ain Diab", "Bourgogne", "Sidi Maârouf", "Hay Hassani", "Oulfa"]),
    "Rabat": (1.20, 16, ["Agdal", "Hay Riad", "Hassan", "Souissi", "Océan", "Yacoub El Mansour"]),
    "Marrakech": (1.10, 12, ["Guéliz", "Hivernage", "Majorelle", "Massira", "Targa"]),
    "Tanger": (1.10, 10, ["Malabata", "Iberia", "Marshan", "Branes", "Centre-ville"]),
    "Agadir": (1.00, 8, ["Talborjt", "Founty", "Hay Mohammadi", "Dakhla", "Charaf"]),
    "Fès": (0.85, 8, ["Ville Nouvelle", "Narjiss", "Saiss", "Atlas", "Route d'Imouzzer"]),
    "Meknès": (0.80, 6, ["Hamria", "Marjane", "Plaisance", "Ville Nouvelle"]),
    "Kénitra": (0.85, 6, ["Bir Rami", "Centre", "Mimosas", "Ouled Oujih"]),
    "Tétouan": (0.90, 6, ["Martil", "Mhannech", "Centre", "Wilaya"]),
    "Oujda": (0.75, 6, ["Al Qods", "Hay Salam", "Centre-ville", "Lazaret"]),
}

VOITURES = [  # marque, modèles, prix neuf approximatif
    ("Dacia", ["Logan", "Sandero", "Duster"], 150000),
    ("Renault", ["Clio", "Mégane", "Kangoo"], 190000),
    ("Peugeot", ["208", "301", "3008"], 210000),
    ("Hyundai", ["Accent", "i10", "Tucson"], 200000),
    ("Volkswagen", ["Golf", "Polo", "Passat"], 280000),
    ("Toyota", ["Yaris", "Corolla", "Hilux"], 240000),
    ("Fiat", ["Tipo", "Punto", "500"], 170000),
]
TELEPHONES = [
    ("Apple", ["iPhone 11", "iPhone 12", "iPhone 13", "iPhone 14", "iPhone 15 Pro"], (3500, 13000)),
    ("Samsung", ["Galaxy A54", "Galaxy S22", "Galaxy S23", "Galaxy A34"], (2200, 9000)),
    ("Xiaomi", ["Redmi Note 12", "Redmi Note 13", "Poco X5", "Xiaomi 13T"], (1400, 4500)),
    ("Oppo", ["Reno 8", "A78", "Reno 10"], (1600, 4200)),
]
ORDINATEURS = [
    ("HP", ["ProBook 450", "Pavilion 15", "EliteBook 840"], (3500, 9000)),
    ("Dell", ["Latitude 5420", "Inspiron 15", "XPS 13"], (3500, 14000)),
    ("Lenovo", ["ThinkPad T14", "IdeaPad 5", "Legion 5"], (3500, 13000)),
    ("Apple", ["MacBook Air M1", "MacBook Air M2", "MacBook Pro M1"], (7500, 17000)),
]
MEUBLES = {"canapé": (2000, 7000), "table à manger": (900, 3500), "armoire": (1200, 4500),
           "lit 2 places": (1500, 5000), "bureau": (500, 2000)}
ELECTRO = {"réfrigérateur": (2500, 7000), "machine à laver": (2200, 6000),
           "climatiseur": (3500, 8000), "télévision": (1800, 9000), "four": (900, 3000)}

POSTES = {  # poste: (salaire min, salaire max, niveau d'études)
    "Développeur web full-stack": (8000, 16000, "Bac+5"),
    "Comptable": (5000, 9000, "Bac+3"),
    "Commercial terrain": (4500, 8000, "Bac+2"),
    "Conseiller client (centre d'appels)": (3800, 6000, "Bac"),
    "Assistante de direction": (5000, 8500, "Bac+3"),
    "Technicien de maintenance": (4500, 7500, "Bac+2"),
    "Chauffeur livreur": (3500, 5500, "Permis B"),
    "Infirmier(ère) polyvalent(e)": (6500, 10000, "Bac+3"),
    "Enseignant(e) de mathématiques": (5000, 9000, "Bac+3"),
    "Chef de projet digital": (10000, 18000, "Bac+5"),
}
CONTRATS = ["CDI", "CDI", "CDI", "CDD", "CDD", "Freelance", "Stage"]

PHRASES_ARNAQUE = {
    "location": [
        "Je suis actuellement à l'étranger, les clés vous seront envoyées après paiement.",
        "Merci de verser une avance de deux mois par virement avant la visite.",
        "Paiement par Western Union uniquement.",
        "Contact uniquement par WhatsApp.",
        "Très urgent, premier arrivé premier servi !",
        "Location sans visite possible, envoyez une copie de votre CIN pour réserver.",
    ],
    "vente": [
        "Je suis à l'étranger, livraison par transporteur après paiement.",
        "Paiement d'avance par Western Union ou MoneyGram.",
        "Contactez-moi uniquement sur WhatsApp.",
        "Prix sacrifié car départ urgent !!!",
        "Envoyez une copie de votre CIN pour réserver l'article.",
        "Acompte de 50 % demandé avant l'envoi.",
    ],
    "emploi": [
        "Frais de dossier de 300 DH à régler avant l'entretien.",
        "Revenus garantis jusqu'à 25 000 DH par mois sans expérience.",
        "Travail depuis chez vous, argent facile et rapide.",
        "Envoyez votre CIN et votre RIB par WhatsApp uniquement.",
        "Formation obligatoire : frais de formation de 500 DH à payer à l'avance.",
        "Paiement des salaires en crypto (USDT) possible.",
    ],
}
MOTIFS_PAR_TYPE = {
    "location": ["arnaque_paiement", "prix_irrealiste", "fausses_photos", "annonce_dupliquee"],
    "vente": ["arnaque_paiement", "prix_irrealiste", "fausses_photos", "annonce_dupliquee"],
    "emploi": ["arnaque_paiement", "prix_irrealiste", "contenu_inapproprie", "autre"],
}


class Generateur:
    def __init__(self, seed: int):
        self.r = random.Random(seed)
        self.fake = Faker("fr_FR")
        Faker.seed(seed)
        self.now = maintenant()
        self.tels_utilises: set[str] = set()

    # ------------------------------------------------------------ outils
    def ville(self) -> str:
        noms = list(VILLES)
        return self.r.choices(noms, weights=[VILLES[v][1] for v in noms])[0]

    def telephone(self) -> str:
        while True:
            t = f"+212{self.r.choice('67')}{self.r.randint(10000000, 99999999)}"
            if t not in self.tels_utilises:
                self.tels_utilises.add(t)
                return t

    def il_y_a(self, jours_min: float, jours_max: float):
        return self.now - timedelta(days=self.r.uniform(jours_min, jours_max))

    @staticmethod
    def arrondi(x: float, pas: int) -> int:
        return max(pas, int(round(x / pas) * pas))

    # ------------------------------------------------------------ utilisateurs
    def utilisateur(self, role, mdp_hash, *, arnaqueur=False, telephone=None, email=None, nom=None):
        if arnaqueur:
            inscription = self.il_y_a(0, 4) if self.r.random() < 0.7 else self.il_y_a(15, 60)
            email_ok, tel_ok = self.r.random() < 0.3, self.r.random() < 0.1
            rejetees = self.r.choice([0, 0, 1, 2])
        else:
            inscription = self.il_y_a(30, 900)
            email_ok, tel_ok = self.r.random() < 0.9, self.r.random() < 0.75
            rejetees = 0
        nom = nom or self.fake.name()
        doc = {
            "_id": ObjectId(),
            "nom": nom,
            "email": email or f"{self.fake.user_name()}{self.r.randint(1, 9999)}@{self.r.choice(['gmail.com', 'hotmail.com', 'yahoo.fr', 'outlook.com'])}",
            "mot_de_passe_hash": mdp_hash,
            "telephone": telephone or self.telephone(),
            "role": role,
            "ville": self.ville(),
            "profil_confiance": {
                "email_verifie": email_ok,
                "telephone_verifie": tel_ok,
                "date_inscription": inscription,
                "nb_annonces_publiees": 0,
                "nb_annonces_rejetees": rejetees,
                "nb_signalements_recus": 0,
                "banni": False,
            },
            "cree_le": inscription,
            "_arnaqueur": arnaqueur,  # retiré avant insertion
        }
        return doc

    # ------------------------------------------------------------ annonces légitimes
    def location(self, ville):
        facteur, _, quartiers = VILLES[ville]
        quartier = self.r.choice(quartiers)
        pieces = self.r.choices([1, 2, 3, 4, 5], weights=[15, 30, 30, 18, 7])[0]
        meuble = self.r.random() < 0.4
        surface = int(pieces * self.r.uniform(22, 32) + 15)
        prix = self.arrondi(pieces * 1100 * facteur * self.r.uniform(0.85, 1.2) * (1.2 if meuble else 1), 50)
        titre = (f"Studio {'meublé ' if meuble else ''}à {quartier}" if pieces == 1
                 else f"Appartement {pieces} pièces {'meublé ' if meuble else ''}{quartier}")
        etage = self.r.choice(["au 2e étage avec ascenseur", "au rez-de-chaussée", "au 4e étage",
                               "au 1er étage", "dans une résidence sécurisée"])
        equip = self.r.sample(["cuisine équipée", "balcon", "place de parking", "concierge 24h/24",
                               "double vitrage", "terrasse", "chauffe-eau solaire", "fibre optique"], 3)
        proche = self.r.choice(["proche tramway et commerces", "à 5 minutes de la gare",
                                "proche écoles et mosquée", "quartier calme", "vue dégagée"])
        description = (
            f"Bel appartement de {surface} m² situé {etage} à {quartier}, {ville}. "
            f"Il comprend {pieces} pièce(s), {', '.join(equip)}. {proche.capitalize()}. "
            f"Loyer : {prix} DH/mois{', charges comprises' if self.r.random() < 0.5 else ''}. "
            f"{self.r.choice(['Visite sur rendez-vous.', 'Disponible immédiatement, visite possible le week-end.', 'Caution de un mois demandée à la signature du contrat.'])}"
        )
        attributs = {"surface_m2": surface, "pieces": pieces, "meuble": meuble,
                     "duree_min_mois": self.r.choice([6, 12, 12])}
        return titre, description, prix, attributs

    def vente(self, ville):
        cat = self.r.choices(["voiture", "telephone", "ordinateur", "meuble", "electromenager"],
                             weights=[25, 30, 18, 14, 13])[0]
        etat = self.r.choice(["très bon état", "bon état", "comme neuf", "état correct"])
        if cat == "voiture":
            marque, modeles, neuf = self.r.choice(VOITURES)
            modele = self.r.choice(modeles)
            annee = self.r.randint(2012, 2024)
            age = 2026 - annee
            km = self.arrondi(age * self.r.uniform(12000, 22000) + 5000, 1000)
            prix = self.arrondi(neuf * (0.88 ** age) * self.r.uniform(0.9, 1.1), 1000)
            carbu = self.r.choice(["diesel", "essence", "diesel"])
            titre = f"{marque} {modele} {annee} {carbu}"
            description = (f"Je vends ma {marque} {modele} de {annee}, {carbu}, {km} km, {etat}. "
                           f"{self.r.choice(['Première main', 'Deuxième main', 'Dédouanée'])}, "
                           f"{self.r.choice(['carnet d’entretien à jour', 'vidange récente', 'pneus neufs', 'jamais accidentée'])}. "
                           f"Visible à {ville}, essai possible. Prix légèrement négociable.")
            attributs = {"categorie": "voiture", "marque": marque, "modele": modele, "annee": annee,
                         "kilometrage": km, "carburant": carbu, "etat": etat}
        elif cat in ("telephone", "ordinateur"):
            marque, modeles, (pmin, pmax) = self.r.choice(TELEPHONES if cat == "telephone" else ORDINATEURS)
            modele = self.r.choice(modeles)
            rang = modeles.index(modele) / max(1, len(modeles) - 1)
            prix = self.arrondi((pmin + (pmax - pmin) * rang) * self.r.uniform(0.85, 1.15), 50)
            titre = f"{marque} {modele} {etat}"
            extra = (self.r.choice(["128 Go", "256 Go", "batterie 89 %", "avec boîte et chargeur"])
                     if cat == "telephone" else
                     self.r.choice(["16 Go RAM, SSD 512 Go", "8 Go RAM, SSD 256 Go", "écran 15 pouces", "avec sacoche"]))
            description = (f"{marque} {modele}, {extra}, {etat}. "
                           f"{self.r.choice(['Acheté il y a un an', 'Facture disponible', 'Aucune rayure', 'Vendu car changement de modèle'])}. "
                           f"Remise en main propre à {ville}, possibilité de tester avant achat.")
            attributs = {"categorie": cat, "marque": marque, "modele": modele, "etat": etat}
        else:
            catalogue = MEUBLES if cat == "meuble" else ELECTRO
            article = self.r.choice(list(catalogue))
            pmin, pmax = catalogue[article]
            prix = self.arrondi(self.r.uniform(pmin, pmax), 50)
            titre = f"{article.capitalize()} {etat}"
            description = (f"Vends {article} en {etat}, "
                           f"{self.r.choice(['cause déménagement', 'utilisé deux ans', 'très peu servi', 'marque reconnue'])}. "
                           f"À récupérer sur place à {ville}. Photos supplémentaires sur demande.")
            attributs = {"categorie": cat, "article": article, "etat": etat}
        return titre, description, prix, attributs

    def emploi(self, ville):
        poste = self.r.choice(list(POSTES))
        smin, smax, etudes = POSTES[poste]
        contrat = self.r.choice(CONTRATS)
        if contrat == "Stage":
            smin, smax = 1500, 3500
            titre = f"Stage : {poste}"
        else:
            titre = f"{poste} ({contrat})"
        salaire = self.arrondi(self.r.uniform(smin, smax), 100)
        entreprise = self.fake.company()
        exp = self.r.choice(["débutant accepté", "1 à 2 ans d'expérience", "3 ans d'expérience minimum",
                             "5 ans d'expérience"])
        description = (
            f"{entreprise} recrute un(e) {poste} pour son site de {ville}. "
            f"Missions : {self.r.choice(['participer aux projets de l’équipe', 'assurer le suivi des clients', 'gérer les opérations quotidiennes', 'contribuer au développement de l’activité'])}, "
            f"{self.r.choice(['rédiger les rapports d’activité', 'travailler en lien avec la direction', 'respecter les procédures qualité'])}. "
            f"Profil : {etudes}, {exp}. Salaire : {salaire} DH net/mois selon profil. "
            f"Envoyez votre CV et lettre de motivation via la plateforme."
        )
        attributs = {"entreprise": entreprise, "poste": poste, "contrat": contrat,
                     "teletravail": self.r.random() < 0.2, "salaire_affiche": True}
        return titre, description, salaire, attributs

    # ------------------------------------------------------------ fausses annonces
    def falsifier(self, type_, titre, description, prix, attributs, legitimes_meme_type):
        r = self.r
        whatsapp = False
        discrete = r.random() < 0.15  # ~15 % des fausses n'ont qu'un indice subtil (réalisme)

        if type_ == "emploi":
            prix = self.arrondi(prix * r.uniform(2.5, 5), 500)  # salaire trop beau
        elif not discrete or r.random() < 0.5:
            prix = self.arrondi(prix * r.uniform(0.2, 0.45), 50)  # prix trop beau

        if not discrete:
            if legitimes_meme_type and r.random() < 0.25:
                # Copie mot pour mot la description d'une vraie annonce
                description = r.choice(legitimes_meme_type)
            else:
                phrases = r.sample(PHRASES_ARNAQUE[type_], k=r.randint(1, 3))
                if r.random() < 0.3:  # description courte et bâclée
                    description = f"{titre}. " + " ".join(phrases)
                else:
                    description = description + " " + " ".join(phrases)
            if r.random() < 0.5:
                whatsapp = True
            if r.random() < 0.2:
                titre = r.choice(["AFFAIRE À SAISIR !!! ", "URGENT !!! ", "PRIX CHOC "]) + titre.upper()
        return titre[:150], description, prix, attributs, whatsapp


async def generer(nb_annonces: int, taux_fausses: float, seed: int):
    db = get_db()
    await db.client.admin.command("ping")
    print(f"Connecté à MongoDB, base '{db.name}'")
    for nom in ("utilisateurs", "annonces", "signalements", "decisions_moderation"):
        await db[nom].delete_many({})
    await creer_collections(db)
    await creer_index(db)

    g = Generateur(seed)
    r = g.r
    print("Hachage des mots de passe...")
    mdp_commun = hacher_mot_de_passe("motdepasse123")

    # ---------------- utilisateurs
    moderateur = g.utilisateur("moderateur", hacher_mot_de_passe("moderateur123"),
                               email="moderateur@demo.ma", nom="Modérateur Démo")
    vendeur_demo = g.utilisateur("vendeur", hacher_mot_de_passe("vendeur123"),
                                 email="vendeur@demo.ma", nom="Vendeur Démo")
    vendeur_demo["profil_confiance"].update(email_verifie=True, telephone_verifie=True)
    utilisateur_demo = g.utilisateur("utilisateur", hacher_mot_de_passe("utilisateur123"),
                                     email="utilisateur@demo.ma", nom="Utilisateur Démo")

    vendeurs_honnetes = [vendeur_demo] + [g.utilisateur("vendeur", mdp_commun) for _ in range(160)]
    acheteurs = [utilisateur_demo] + [g.utilisateur("utilisateur", mdp_commun) for _ in range(80)]

    # Arnaqueurs : la plupart partagent un petit nombre de numéros (réseaux de faux comptes)
    numeros_reseau = [g.telephone() for _ in range(6)]
    arnaqueurs = []
    for _ in range(35):
        tel = r.choice(numeros_reseau) if r.random() < 0.6 else None
        arnaqueurs.append(g.utilisateur("vendeur", mdp_commun, arnaqueur=True, telephone=tel))

    # Comptes déjà bannis par le passé (sans annonce active) : ils partagent les numéros des réseaux.
    # Neo4j permet ensuite de repérer les nouveaux comptes reliés à ces comptes bannis.
    bannis = []
    for numero in numeros_reseau:
        b = g.utilisateur("vendeur", mdp_commun, arnaqueur=True, telephone=numero)
        b["profil_confiance"].update(banni=True, nb_annonces_rejetees=r.choice([2, 3, 4]))
        b["cree_le"] = b["profil_confiance"]["date_inscription"] = g.il_y_a(60, 200)
        bannis.append(b)

    tous_users = [moderateur] + vendeurs_honnetes + acheteurs + arnaqueurs + bannis
    # Les emails générés peuvent se répéter : on les rend uniques
    vus = set()
    for u in tous_users:
        while u["email"] in vus:
            u["email"] = f"{r.randint(10, 99)}{u['email']}"
        vus.add(u["email"])

    # ---------------- annonces
    nb_fausses = int(nb_annonces * taux_fausses)
    types = ["location", "vente", "emploi"]
    poids_types = [35, 45, 20]
    annonces = []
    descriptions_legit: dict[str, list[str]] = {t: [] for t in types}

    def construire(type_, vendeur, fausse):
        ville = g.ville()
        titre, description, prix, attributs = getattr(g, type_)(ville)
        whatsapp = r.random() < 0.08 and not fausse  # quelques vrais vendeurs préfèrent WhatsApp
        if fausse:
            titre, description, prix, attributs, whatsapp = g.falsifier(
                type_, titre, description, prix, attributs, descriptions_legit[type_])
        else:
            if r.random() < 0.05:
                description += " Vente urgente pour cause de départ."  # faux positif potentiel
            descriptions_legit[type_].append(description)

        inscription = vendeur["profil_confiance"]["date_inscription"]
        debut = max(inscription, g.now - timedelta(days=25))
        cree_le = debut + (g.now - debut) * r.random()
        tel_contact = vendeur["telephone"]
        if fausse and r.random() < 0.3:
            tel_contact = r.choice(numeros_reseau)

        a = {
            "_id": ObjectId(),
            "type": type_,
            "titre": titre,
            "description": description,
            "prix": prix,
            "devise": "MAD",
            "ville": ville,
            "attributs": attributs,
            "images": [],
            "contact": {"telephone": tel_contact, "whatsapp_uniquement": whatsapp},
            "vendeur": {"_id": vendeur["_id"], "nom": vendeur["nom"]},
            "statut": "a_verifier",
            "nb_signalements": 0,
            "cree_le": cree_le,
            "modifie_le": cree_le,
            "expire_le": cree_le + timedelta(days=30),
            "est_fausse": fausse,
        }
        a.update(champs_derives(a))
        vendeur["profil_confiance"]["nb_annonces_publiees"] += 1
        return a

    for i in range(nb_annonces - nb_fausses):
        vendeur = vendeur_demo if i < 6 else r.choice(vendeurs_honnetes)
        annonces.append(construire(r.choices(types, poids_types)[0], vendeur, False))
    for _ in range(nb_fausses):
        # 20 % des fausses annonces viennent de comptes "honnêtes" (comptes piratés)
        vendeur = r.choice(vendeurs_honnetes[1:]) if r.random() < 0.2 else r.choice(arnaqueurs)
        annonces.append(construire(r.choices(types, poids_types)[0], vendeur, True))
    r.shuffle(annonces)

    # ---------------- signalements
    signalements = []
    vendeurs_par_id = {u["_id"]: u for u in tous_users}
    for a in annonces:
        if a["est_fausse"]:
            n = r.choice([0, 0, 1, 2, 3, 4, 6]) if r.random() < 0.6 else 0
        else:
            n = 1 if r.random() < 0.03 else 0
        for auteur in r.sample(acheteurs, n):
            signalements.append({
                "annonce_id": a["_id"],
                "auteur_id": auteur["_id"],
                "motif": r.choice(MOTIFS_PAR_TYPE[a["type"]]) if a["est_fausse"] else r.choice(["autre", "prix_irrealiste"]),
                "traite": False,
                "cree_le": a["cree_le"] + (g.now - a["cree_le"]) * r.random(),
            })
        a["nb_signalements"] = n
        vendeurs_par_id[a["vendeur"]["_id"]]["profil_confiance"]["nb_signalements_recus"] += n

    # ---------------- insertion
    for u in tous_users:
        u.pop("_arnaqueur", None)
    await db.utilisateurs.insert_many(tous_users)
    await db.annonces.insert_many(annonces)
    if signalements:
        await db.signalements.insert_many(signalements)
    print(f"Inséré : {len(tous_users)} utilisateurs, {len(annonces)} annonces "
          f"({nb_fausses} fausses), {len(signalements)} signalements")

    print("Graphe Neo4j...")
    if await graph.connecter():
        stats = await graph.synchroniser(db)
        print(f"  graphe construit : {stats}")
    else:
        print("  Neo4j indisponible : le score n'utilisera pas les liens avec les comptes bannis")

    print("Calcul des scores...")
    n = await rescorer_tout(db)
    print(f"{n} annonces scorées\n")
    if graph.disponible:
        await graph.synchroniser(db)      # statuts et scores à jour dans le graphe
        await graph.fermer()

    res = await db.annonces.aggregate([
        {"$group": {"_id": {"fausse": "$est_fausse", "statut": "$statut"}, "n": {"$sum": 1}}},
        {"$sort": {"_id.fausse": 1, "_id.statut": 1}}]).to_list(None)
    print(f"{'vraie/fausse':<14}{'statut':<14}{'nombre':>7}")
    for x in res:
        print(f"{'FAUSSE' if x['_id']['fausse'] else 'vraie':<14}{x['_id']['statut']:<14}{x['n']:>7}")
    print("\nComptes de démo : moderateur@demo.ma / moderateur123, vendeur@demo.ma / vendeur123, "
          "utilisateur@demo.ma / utilisateur123")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--annonces", type=int, default=1000)
    p.add_argument("--taux-fausses", type=float, default=0.12)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    asyncio.run(generer(args.annonces, args.taux_fausses, args.seed))


if __name__ == "__main__":
    main()
