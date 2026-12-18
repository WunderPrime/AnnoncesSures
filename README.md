# AnnoncesSûres — Détection de fausses annonces (projet NoSQL)

Plateforme d'annonces (vente, location, emploi) qui protège ses utilisateurs contre les arnaques :
chaque annonce reçoit un **score de fiabilité** (texte + prix + profil du vendeur + réseau de comptes, avec un modèle d'IA),
les utilisateurs peuvent **signaler** une annonce, et les **modérateurs** traitent en temps réel
les annonces suspectes.

**Stack** : MongoDB 7+ (base principale, documents) · Neo4j 5 (seconde base, graphe) · FastAPI (Motor + driver neo4j, async) · scikit-learn · React + Vite + Recharts

**Livrables du module** : rapport (`livrables/`), présentation, et scripts de requêtes métier dans `scripts_nosql/` (mongosh + Cypher).

---

## 0. Le plus simple : tout dans Docker (Windows ou Mac)

Seul **Docker Desktop** est nécessaire (pas de Python ni de Node.js). Lancez Docker Desktop, puis à la racine du projet :

```bash
docker compose --profile complet up -d --build
```

- Le **premier lancement** prend quelques minutes : installation des bibliothèques, puis génération des données
  (MongoDB + graphe Neo4j) et entraînement du modèle. Suivez la progression avec `docker compose logs -f api`
  (prêt quand « Application startup complete » s'affiche).
- Site : **http://localhost:5173** · API : http://localhost:8000/docs · Neo4j Browser : http://localhost:7474
- Arrêter : `docker compose --profile complet down` (les données sont conservées).
- Tout remettre à zéro : `docker compose --profile complet down -v`.

Scripts des requêtes métier, sans rien installer, depuis le dossier `scripts_nosql` :
```bash
docker cp mongodb fausses-annonces-mongo:/scripts
docker exec fausses-annonces-mongo mongosh --quiet /scripts/donnees_test.js
docker exec fausses-annonces-mongo mongosh --quiet /scripts/requetes_metier.js
```

> Ne mélangez pas les deux méthodes : si l'API ou le site tournent déjà en local (ports 8000 / 5173),
> arrêtez-les avant, ou lancez seulement les bases avec `docker compose up -d` (méthode ci-dessous).

---

## 1. Ce qu'il faut installer (une seule fois)

| Outil | Version | Vérifier | Où le trouver |
|---|---|---|---|
| **Python** | **3.11, 3.12 ou 3.13** (⚠ pas 3.14 : certaines librairies n'ont pas encore de version compatible) | `python3 --version` | python.org ou `brew install python@3.12` |
| **Node.js** | **20 ou 22** (LTS) | `node --version` | nodejs.org ou `brew install node@22` |
| **MongoDB** | **7.0 ou plus** (le scoring utilise `$median`) | — | Docker *ou* Atlas, voir ci-dessous |
| **Neo4j** | **5.x** | — | lancé par Docker avec MongoDB (voir ci-dessous) |
| **mongosh** | 2.x | `mongosh --version` | inclus dans MongoDB Compass, ou `brew install mongosh` |
| Git | n'importe laquelle | `git --version` | |

### MongoDB : choisissez UNE option

**Option A : Docker (recommandé, tout en local)**
Installez Docker Desktop, puis à la racine du projet :
```bash
docker compose up -d
```
MongoDB tourne sur `localhost:27017` en *replica set* (nécessaire pour le temps réel), et **Neo4j** sur `localhost:7687`
(interface web **Neo4j Browser** : http://localhost:7474, utilisateur `neo4j`, mot de passe `motdepasse123`).

> Si vous utilisez Atlas (option B), lancez quand même Neo4j avec `docker compose up -d neo4j`.
> Sans Neo4j, l'application fonctionne, mais sans le critère « réseau de comptes » ni les blocs réseau.

**Option B : MongoDB Atlas (rien à installer, base partagée entre vous deux)**
1. Créez un cluster gratuit **M0** sur mongodb.com/atlas (version 7 ou 8).
2. *Database Access* : créez un utilisateur + mot de passe.
3. *Network Access* : ajoutez votre IP (ou `0.0.0.0/0` pour le projet).
4. *Connect → Drivers* : copiez l'URI `mongodb+srv://...`.

> ⚠ Un MongoDB installé "normalement" (brew, installeur Windows) tourne en mode *standalone* :
> tout marche, sauf le temps réel de la modération (la page se rafraîchit alors toutes les 20 s).

---

## 2. Installation du projet

### Backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate            # Windows : .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env                 # Windows : copy .env.example .env
```
Ouvrez `backend/.env` et choisissez la ligne `MONGODB_URI` de votre option (Docker ou Atlas).

### Frontend
```bash
cd frontend
npm install
```

---

## 3. Lancer le projet

Toujours depuis `backend/` avec l'environnement virtuel activé (`source .venv/bin/activate`).

```bash
# 1. Créer les collections, validateurs et index + générer 1000 annonces (dont 12 % de fausses)
#    + construire le graphe Neo4j (vendeurs, téléphones, descriptions)
python -m scripts.generate_data

# 2. Entraîner le modèle IA (≈ 5 s) et recalculer les scores avec lui
python -m ml.train_text_model

# 3. Mesurer la qualité de la détection
python -m scripts.evaluate

# 4. Lancer l'API  ->  http://localhost:8000/docs
uvicorn app.main:app --reload
```

Dans un **2e terminal** :
```bash
cd frontend
npm run dev                          # ->  http://localhost:5173
```

Dans un **3e terminal** (facultatif), pour vérifier que tout fonctionne :
```bash
cd backend && source .venv/bin/activate
python -m scripts.smoke_test         # doit finir par "Tout fonctionne ✔"
```

### Scripts des requêtes métier (livrable 3)
Voir `scripts_nosql/README.md`. En bref :
```bash
cd scripts_nosql/mongodb
mongosh "mongodb://localhost:27017/fausses_annonces_test" donnees_test.js
mongosh "mongodb://localhost:27017/fausses_annonces_test" requetes_metier.js
```
Pour Neo4j : ouvrir http://localhost:7474, coller `scripts_nosql/neo4j/donnees_test.cypher`, puis les requêtes de `requetes_metier.cypher`
(ou `cypher-shell -u neo4j -p motdepasse123 -f ...`).

### Comptes de démo
| Rôle | Email | Mot de passe |
|---|---|---|
| Modérateur | `moderateur@demo.ma` | `moderateur123` |
| Vendeur | `vendeur@demo.ma` | `vendeur123` |
| Utilisateur | `utilisateur@demo.ma` | `utilisateur123` |

(La page de connexion a des boutons pour se connecter directement avec ces comptes.)

---

## 4. Structure

```
docker-compose.yml        MongoDB (replica set) + Neo4j
scripts_nosql/            livrable 3 : donnees_test + requetes_metier (mongosh et Cypher)
docs/modelisation.md      collections, choix embed/reference, index, score
backend/
  app/
    main.py               application FastAPI, tâche d'expiration des annonces
    config.py             paramètres (.env), poids et seuils du score
    db.py                 connexion MongoDB (Motor)
    graph.py              ★ Neo4j : synchronisation du graphe, réseau d'un vendeur, comptes liés à un banni
    security.py           mots de passe (bcrypt), JWT, rôles
    schemas.py            validation des entrées (Pydantic)
    services/scoring.py   ★ moteur de score : prix, texte, vendeur, raisons
    routers/
      auth.py             inscription, connexion
      annonces.py         CRUD, recherche plein texte, filtres
      signalements.py     signaler une annonce
      moderation.py       file, fiche ($lookup), décisions, WebSocket (change streams)
      stats.py            dashboard ($facet), réseaux de faux comptes (Neo4j)
  scripts/
    init_db.py            collections + $jsonSchema + index
    generate_data.py      données réalistes (Faker), vérité terrain est_fausse
    evaluate.py           précision / rappel du scoring
    smoke_test.py         test de bout en bout
  ml/train_text_model.py  TF-IDF + régression logistique
frontend/src/
  pages/                  Accueil, AnnonceDetail, Publier, MesAnnonces,
                          Moderation, ModerationDetail, Dashboard, Connexion, Inscription
  components/             ScoreBadge, DetailScore, AnnonceCarte
```

---

## 5. Scénario de démo pour la soutenance

1. **Modérateur** (onglet 1) : ouvrir `/moderation` → badge « ● En direct ».
2. **Vendeur** (onglet 2, navigation privée) : publier une location à Rabat, 3 pièces, **900 DH**,
   description « Je suis à l'étranger, merci de verser une avance par Western Union avant la visite ».
   → l'annonce est **bloquée** et les raisons s'affichent.
3. Onglet 1 : l'annonce apparaît **instantanément** dans la file (change stream).
4. Ouvrir la fiche : vendeur, signalements, **réseau du vendeur (Neo4j)** → **Rejeter** + bannir :
   les annonces des comptes reliés sont réévaluées.
5. **Dashboard** : statistiques calculées par une seule agrégation `$facet`.
6. Terminal : `python -m scripts.evaluate` pour montrer précision et rappel.
7. Si on vous le demande : `mongosh requetes_metier.js` et une requête Cypher dans Neo4j Browser.

---

## 6. Problèmes fréquents

| Symptôme | Solution |
|---|---|
| `ServerSelectionTimeoutError` | MongoDB n'est pas joignable : `docker compose ps` (Docker) ou IP non autorisée dans *Network Access* (Atlas). Vérifiez `MONGODB_URI` dans `backend/.env`. |
| `ModuleNotFoundError: No module named 'app'` | Lancez les commandes **depuis `backend/`** et avec `python -m ...` (pas `python scripts/...`). |
| `ModuleNotFoundError` (fastapi, motor…) | L'environnement virtuel n'est pas activé : `source .venv/bin/activate`. |
| `pip install` échoue sur numpy/scipy/pandas | Python trop récent (3.14) : installez Python 3.12 et recréez le `.venv`. |
| `$median` / `Unrecognized expression` | MongoDB < 7 : le code bascule automatiquement sur un calcul Python, mais passez à MongoDB 7+ si possible. |
| La modération affiche « Rafraîchissement auto » | MongoDB n'est pas en replica set (voir option A ou B). Le reste fonctionne. |
| Le front affiche « Impossible de joindre l'API » | `uvicorn` n'est pas lancé, ou pas sur le port 8000. |
| `Document failed validation` | Un champ ne respecte pas le `$jsonSchema` (voir le détail renvoyé par l'API). |
| Log « Neo4j indisponible » | `docker compose ps` doit montrer `fausses-annonces-neo4j` ; attendez ~20 s après le démarrage, puis relancez l'API. |
| Neo4j : `authentication failure` | Le mot de passe de `backend/.env` doit être `motdepasse123`. Si vous l'avez changé : `docker compose down -v` puis `up -d`. |
| Port 27017 déjà utilisé | Un autre MongoDB tourne déjà : arrêtez-le, ou utilisez-le directement. |
| Windows : `source` n'existe pas | `.venv\Scripts\activate` (PowerShell : `.venv\Scripts\Activate.ps1`). |

---

## 7. Répartition proposée

- **Badr BADAOUI** : modélisation, `init_db.py`, `generate_data.py`, API annonces/utilisateurs/signalements, pages publiques et vendeur, dashboard.
- **Nariman CHEBIHI** : `scoring.py`, modèle IA (`train_text_model.py`, `evaluate.py`), modération (API + WebSocket + pages).
