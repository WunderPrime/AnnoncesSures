# Livrable 3 — Scripts NoSQL

| Fichier | Base | Contenu |
|---|---|---|
| `mongodb/donnees_test.js` | MongoDB | Crée les 4 collections (validation `$jsonSchema`), les 12 index et un jeu de test : 10 utilisateurs, 23 annonces, 9 signalements, 2 décisions |
| `mongodb/requetes_metier.js` | MongoDB | 20 besoins métier : consultation, recherche plein texte, `$lookup`, `$median`, `$setWindowFields`, détection de doublons, transaction, `$facet`, `explain`… |
| `neo4j/donnees_test.cypher` | Neo4j | Le même jeu de test sous forme de graphe (mêmes identifiants que MongoDB) + contraintes d'unicité |
| `neo4j/requetes_metier.cypher` | Neo4j | 13 besoins métier sur les liens entre comptes : réseaux, comptes reliés à un banni, descriptions copiées, plus court chemin… |

Les deux bases sont lancées par `docker compose up -d`, à la racine du projet.

## MongoDB

En ligne de commande (depuis ce dossier) :
```bash
mongosh "mongodb://localhost:27017/?directConnection=true" mongodb/donnees_test.js
mongosh "mongodb://localhost:27017/?directConnection=true" mongodb/requetes_metier.js
```
Sans mongosh installé, via le conteneur Docker :
```bash
docker exec -i fausses-annonces-mongo mongosh --quiet < mongodb/donnees_test.js
docker exec -i fausses-annonces-mongo mongosh --quiet < mongodb/requetes_metier.js
```
Ou dans MongoDB Compass → **Open MongoDB shell** : copier-coller le contenu d'un fichier.

`donnees_test.js` **vide et recrée** la base `fausses_annonces`. Pour retrouver le jeu complet de 1 000 annonces de l'application :
`python -m scripts.generate_data` (dans `backend/`).

`requetes_metier.js` fonctionne sur les deux jeux de données et laisse la base dans son état initial (les objets créés pour les besoins 10 à 14 sont supprimés à la fin).

## Neo4j

Neo4j Browser : **http://localhost:7474** (utilisateur `neo4j`, mot de passe `motdepasse123`). Coller le contenu de `donnees_test.cypher`, puis lancer les requêtes de `requetes_metier.cypher` une par une.

En ligne de commande :
```bash
cat neo4j/donnees_test.cypher   | docker exec -i fausses-annonces-neo4j cypher-shell -u neo4j -p motdepasse123
cat neo4j/requetes_metier.cypher | docker exec -i fausses-annonces-neo4j cypher-shell -u neo4j -p motdepasse123
```

Avec l'application, il n'est pas nécessaire de lancer `donnees_test.cypher` : le graphe est rempli automatiquement à partir de MongoDB par `python -m scripts.generate_data`. Le Browser permet alors de visualiser les réseaux, par exemple :
```cypher
MATCH p = (v:Vendeur)-[:UTILISE]->(t:Telephone)<-[:UTILISE]-(:Vendeur)
WHERE v.banni = true
RETURN p LIMIT 50
```

## Répartition des rôles entre les deux bases

| Besoin | MongoDB (documents) | Neo4j (graphe) |
|---|---|---|
| Stocker et rechercher les annonces | ✔ | |
| Score prix (médiane par segment) | ✔ `$median` | |
| Tableau de bord | ✔ `$facet` | |
| Comptes partageant un téléphone | ✔ simple `$group` (1 niveau) | ✔ réseau à plusieurs niveaux |
| Compte relié à un compte banni | | ✔ chemins de longueur variable |
| Comment deux comptes sont reliés | | ✔ `shortestPath` |
