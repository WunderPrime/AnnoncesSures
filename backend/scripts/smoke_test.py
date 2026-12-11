"""Vérifie que toute la chaîne fonctionne (API lancée + données générées).

Usage (dans un 2e terminal, l'API tournant sur le port 8000) :
    python -m scripts.smoke_test

Teste : santé, connexion des 3 rôles, liste/recherche, publication d'une annonce
honnête puis d'une arnaque, signalement, file de modération, temps réel (WebSocket),
décision du modérateur, dashboard.
"""
import asyncio
import json
import sys
import urllib.error
import urllib.request

import websockets

API = "http://localhost:8000"
OK, KO = "\033[92m✔\033[0m", "\033[91m✘\033[0m"
echecs = 0


def appel(methode, chemin, corps=None, token=None):
    req = urllib.request.Request(API + chemin, method=methode)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = json.dumps(corps).encode() if corps is not None else None
    try:
        with urllib.request.urlopen(req, data, timeout=20) as r:
            texte = r.read().decode()
            return r.status, (json.loads(texte) if texte else None)
    except urllib.error.HTTPError as e:
        texte = e.read().decode()
        try:
            return e.code, json.loads(texte or "null")
        except json.JSONDecodeError:
            return e.code, {"detail": texte[:200]}


def verifier(nom, condition, detail=""):
    global echecs
    print(f"  {OK if condition else KO} {nom}" + (f"  ({detail})" if detail else ""))
    if not condition:
        echecs += 1


async def main():
    print("Santé")
    try:
        code, h = appel("GET", "/health")
    except urllib.error.URLError:
        print(f"  {KO} API injoignable sur {API} : lancez  uvicorn app.main:app --reload")
        sys.exit(1)
    verifier("API + MongoDB", code == 200, h)
    verifier("modèle texte chargé", h.get("modele_texte"), "facultatif : python -m ml.train_text_model")
    verifier("Neo4j connecté", h.get("neo4j"), "docker compose up -d lance aussi Neo4j")

    print("Authentification")
    tokens = {}
    for role, mdp in (("moderateur", "moderateur123"), ("vendeur", "vendeur123"), ("utilisateur", "utilisateur123")):
        code, r = appel("POST", "/auth/connexion", {"email": f"{role}@demo.ma", "mot_de_passe": mdp})
        verifier(f"connexion {role}", code == 200, "" if code == 200 else r)
        tokens[role] = (r or {}).get("token")
    if not all(tokens.values()):
        print("  -> lancez d'abord  python -m scripts.generate_data")
        sys.exit(1)
    # Vendeur jetable pour ne pas modifier l'historique du compte de démo
    import random
    code, r = appel("POST", "/auth/inscription", {
        "nom": "Vendeur Test", "email": f"test{random.randint(1, 10**9)}@test.ma",
        "mot_de_passe": "test1234", "role": "vendeur"})
    verifier("inscription", code == 201, "" if code == 201 else r)
    tokens["vendeur"] = r["token"]

    print("Annonces publiques")
    code, r = appel("GET", "/annonces?limite=5")
    verifier("liste", code == 200 and r["total"] > 0, f"{r.get('total')} annonces visibles")
    verifier("champ caché est_fausse absent", all("est_fausse" not in a for a in r["annonces"]))
    code, r = appel("GET", "/annonces?q=appartement%20meuble&limite=3")
    verifier("recherche plein texte", code == 200 and r["total"] > 0, f"{r.get('total')} résultats")
    code, r = appel("GET", "/annonces?type=vente&ville=Rabat&tri=prix_asc&limite=3")
    verifier("filtres + tri", code == 200)

    print("Publication + temps réel")
    ws_url = API.replace("http", "ws") + f"/moderation/ws?token={tokens['moderateur']}"
    recus = []
    async with websockets.connect(ws_url) as ws:
        premier = json.loads(await asyncio.wait_for(ws.recv(), 10))
        verifier("WebSocket modérateur connecté", premier["type"] == "connecte", premier.get("message", ""))

        honnete = {"type": "location", "titre": "Appartement 3 pièces Agdal test",
                   "description": "Bel appartement de 95 m² au 3e étage avec ascenseur, cuisine équipée, balcon. "
                                  "Proche tramway. Visite sur rendez-vous.",
                   "prix": 4500, "ville": "Rabat", "attributs": {"pieces": 3, "surface_m2": 95, "meuble": False}}
        code, a1 = appel("POST", "/annonces", honnete, tokens["vendeur"])
        verifier("annonce honnête publiée", code == 201 and a1["statut"] == "publiee",
                 f"score {a1.get('score', {}).get('global')} -> {a1.get('statut')}")

        arnaque = {"type": "location", "titre": "Appartement 3 pièces Agdal pas cher",
                   "description": "Je suis actuellement à l'étranger. Merci de verser une avance de deux mois "
                                  "par Western Union avant la visite, les clés vous seront envoyées.",
                   "prix": 900, "ville": "Rabat", "attributs": {"pieces": 3},
                   "contact": {"whatsapp_uniquement": True}}
        code, a2 = appel("POST", "/annonces", arnaque, tokens["vendeur"])
        verifier("arnaque détectée", code == 201 and a2["statut"] in ("a_verifier", "bloquee"),
                 f"score {a2.get('score', {}).get('global')} -> {a2.get('statut')}")
        for raison in a2.get("score", {}).get("raisons", [])[:4]:
            print(f"      · {raison}")

        try:
            while True:
                recus.append(json.loads(await asyncio.wait_for(ws.recv(), 3)))
        except asyncio.TimeoutError:
            pass
    verifier("arnaque reçue en direct par le modérateur",
             any(m.get("annonce", {}).get("_id") == a2.get("_id") for m in recus))

    print("Signalement")
    code, r = appel("POST", f"/annonces/{a1['_id']}/signalements", {"motif": "autre", "commentaire": "test"},
                    tokens["utilisateur"])
    verifier("signalement", code == 201, r)
    code, r = appel("POST", f"/annonces/{a1['_id']}/signalements", {"motif": "autre"}, tokens["utilisateur"])
    verifier("double signalement refusé (index unique)", code == 409)
    code, r = appel("POST", f"/annonces/{a1['_id']}/signalements", {"motif": "autre"}, tokens["vendeur"])
    verifier("auto-signalement refusé", code == 400)

    print("Modération")
    code, r = appel("GET", "/moderation/file?limite=5", token=tokens["moderateur"])
    verifier("file de modération", code == 200 and r["total"] > 0, f"{r.get('total')} annonces à traiter")
    code, r = appel("GET", "/moderation/file", token=tokens["utilisateur"])
    verifier("file interdite à un simple utilisateur", code == 403)
    code, r = appel("GET", f"/moderation/annonces/{a2['_id']}", token=tokens["moderateur"])
    verifier("détail avec $lookup (vendeur, signalements, historique)",
             code == 200 and "vendeur_complet" in r and "mot_de_passe_hash" not in r["vendeur_complet"])
    code, r = appel("GET", f"/moderation/vendeurs/{a2['vendeur']['_id']}/reseau", token=tokens["moderateur"])
    verifier("réseau du vendeur (Neo4j)", code == 200 and r.get("disponible"), f"{len(r.get('liens', []))} lien(s)")
    code, r = appel("GET", "/stats/reseaux", token=tokens["moderateur"])
    verifier("réseaux de fraude (Neo4j)", code == 200 and r.get("disponible") and len(r["reseaux"]) > 0,
             f"{len(r.get('reseaux', []))} réseau(x)")
    code, r = appel("POST", f"/moderation/annonces/{a2['_id']}/decision",
                    {"decision": "rejeter", "justification": "Demande d'avance par Western Union"},
                    tokens["moderateur"])
    verifier("décision rejeter", code == 200, r)
    code, r = appel("GET", f"/annonces/{a2['_id']}")
    verifier("annonce rejetée invisible au public", code == 404)

    print("Dashboard")
    code, r = appel("GET", "/stats/resume", token=tokens["moderateur"])
    verifier("agrégation $facet", code == 200 and r["total"] > 0,
             ", ".join(f"{s['_id']}: {s['n']}" for s in r.get("par_statut", [])))

    print("Nettoyage")
    for a in (a1, a2):
        appel("DELETE", f"/annonces/{a['_id']}", token=tokens["moderateur"])
    print(f"\n{'Tout fonctionne ✔' if echecs == 0 else f'{echecs} vérification(s) en échec'}")
    sys.exit(1 if echecs else 0)


if __name__ == "__main__":
    asyncio.run(main())
