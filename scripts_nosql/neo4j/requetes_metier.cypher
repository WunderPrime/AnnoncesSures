// =====================================================================================
//  Projet NoSQL — Détection de fausses annonces
//  Livrable 3 : requêtes métier (Neo4j / Cypher)
//  Auteurs : Badr Badaoui, Nariman Chebihi — 4IIR9(1), EMSI Rabat
//
//  MongoDB répond aux besoins sur les annonces elles-mêmes (documents, agrégations).
//  Neo4j répond aux besoins sur les LIENS entre les comptes : réseaux de faux comptes
//  qui partagent un téléphone ou copient la même description.
//
//  Exécution : Neo4j Browser (http://localhost:7474), une requête à la fois,
//  ou tout le fichier :
//      cat requetes_metier.cypher | docker exec -i fausses-annonces-neo4j cypher-shell -u neo4j -p motdepasse123
//  Prérequis : donnees_test.cypher, ou le graphe rempli par l'application.
//  Les besoins 1, 2, 6 et 11 visent un vendeur précis : remplacez son nom si besoin.
// =====================================================================================


// -------------------------------------------------------------------------------------
// BESOIN N1 — Comptes qui partagent un numéro de téléphone avec un vendeur donné
// -------------------------------------------------------------------------------------
MATCH (v:Vendeur {nom: "Yassir Elmoudni"})-[:UTILISE]->(t:Telephone)<-[:UTILISE]-(autre:Vendeur)
WHERE autre <> v
RETURN autre.nom AS compte_relie, autre.banni AS banni, t.numero AS telephone_partage
ORDER BY banni DESC, compte_relie;


// -------------------------------------------------------------------------------------
// BESOIN N2 — Réseau étendu d'un vendeur : comptes atteignables en 1 ou 2 téléphones partagés
// (chemin de longueur variable : 2 relations = 1 niveau, 4 relations = 2 niveaux)
// -------------------------------------------------------------------------------------
MATCH (v:Vendeur {nom: "Yassir Elmoudni"})-[:UTILISE*2..4]-(autre:Vendeur)
WHERE autre <> v
RETURN DISTINCT autre.nom AS compte, autre.banni AS banni
ORDER BY banni DESC, compte;


// -------------------------------------------------------------------------------------
// BESOIN N3 — Vendeurs à surveiller : reliés (jusqu'à 2 niveaux) à au moins un compte banni
// C'est ce critère que l'application ajoute au score de fiabilité (−35 points).
// -------------------------------------------------------------------------------------
MATCH (b:Vendeur {banni: true})-[:UTILISE*2..4]-(v:Vendeur)
WHERE v <> b AND v.banni = false
RETURN v.nom AS vendeur, count(DISTINCT b) AS comptes_bannis_relies, collect(DISTINCT b.nom) AS bannis
ORDER BY comptes_bannis_relies DESC, vendeur;


// -------------------------------------------------------------------------------------
// BESOIN N4 — Réseaux de faux comptes : numéros partagés par au moins 2 comptes
// (le tableau de bord de l'application affiche ceux partagés par au moins 3 comptes)
// -------------------------------------------------------------------------------------
MATCH (t:Telephone)<-[:UTILISE]-(v:Vendeur)
WITH t, count(v) AS nb_comptes, sum(CASE WHEN v.banni = true THEN 1 ELSE 0 END) AS nb_bannis,
     collect(v.nom) AS comptes
WHERE nb_comptes >= 2
RETURN t.numero AS telephone, nb_comptes, nb_bannis, comptes
ORDER BY nb_comptes DESC, nb_bannis DESC;


// -------------------------------------------------------------------------------------
// BESOIN N5 — Descriptions copiées : même texte publié par des vendeurs différents
// -------------------------------------------------------------------------------------
MATCH (v1:Vendeur)-[:A_PUBLIE]->(a1:Annonce)-[:A_POUR_DESCRIPTION]->(d:Description)
      <-[:A_POUR_DESCRIPTION]-(a2:Annonce)<-[:A_PUBLIE]-(v2:Vendeur)
WHERE v1.id < v2.id
RETURN v1.nom AS vendeur_1, a1.titre AS annonce_1, a1.prix AS prix_1,
       v2.nom AS vendeur_2, a2.titre AS annonce_2, a2.prix AS prix_2;


// -------------------------------------------------------------------------------------
// BESOIN N6 — Comment deux comptes sont-ils reliés ? (plus court chemin)
// -------------------------------------------------------------------------------------
MATCH (a:Vendeur {nom: "Sara Lahlou"}), (b:Vendeur {nom: "Hamid Rami"})
MATCH p = shortestPath((a)-[:UTILISE|A_PUBLIE|A_POUR_DESCRIPTION*..8]-(b))
RETURN [n IN nodes(p) | coalesce(n.nom, n.numero, n.titre, n.hash)] AS chemin, length(p) AS longueur;


// -------------------------------------------------------------------------------------
// BESOIN N7 — Numéros de téléphone les plus connectés (degré : comptes et annonces)
// -------------------------------------------------------------------------------------
MATCH (t:Telephone)<-[:UTILISE]-(v:Vendeur)
OPTIONAL MATCH (v)-[:A_PUBLIE]->(a:Annonce)
RETURN t.numero AS telephone, count(DISTINCT v) AS comptes, count(DISTINCT a) AS annonces
ORDER BY comptes DESC, annonces DESC
LIMIT 5;


// -------------------------------------------------------------------------------------
// BESOIN N8 — Vendeurs signalés par plusieurs utilisateurs différents
// -------------------------------------------------------------------------------------
MATCH (u:Utilisateur)-[s:A_SIGNALE]->(:Annonce)<-[:A_PUBLIE]-(v:Vendeur)
RETURN v.nom AS vendeur, count(DISTINCT u) AS signaleurs, count(s) AS signalements,
       collect(DISTINCT s.motif) AS motifs
ORDER BY signaleurs DESC, signalements DESC;


// -------------------------------------------------------------------------------------
// BESOIN N9 — Réseau signalé : utilisateurs qui ont signalé plusieurs comptes d'un même réseau
// -------------------------------------------------------------------------------------
MATCH (u:Utilisateur)-[:A_SIGNALE]->(:Annonce)<-[:A_PUBLIE]-(v:Vendeur)-[:UTILISE]->(t:Telephone)
WITH u, t, collect(DISTINCT v.nom) AS comptes_signales
WHERE size(comptes_signales) >= 2
RETURN u.nom AS utilisateur, t.numero AS telephone_du_reseau, comptes_signales
ORDER BY size(comptes_signales) DESC;


// -------------------------------------------------------------------------------------
// BESOIN N10 — Annonces suspectes par ville (statuts portés par les nœuds Annonce)
// -------------------------------------------------------------------------------------
MATCH (a:Annonce)-[:SITUEE_A]->(v:Ville)
WITH v.nom AS ville, count(a) AS total,
     sum(CASE WHEN a.statut IN ["a_verifier", "bloquee", "rejetee"] THEN 1 ELSE 0 END) AS suspectes
RETURN ville, total, suspectes, round(100.0 * suspectes / total) AS taux_pct
ORDER BY taux_pct DESC, total DESC;


// -------------------------------------------------------------------------------------
// BESOIN N11 — Bannir un vendeur et lister les comptes à réévaluer
// (l'application recalcule ensuite le score des annonces de ces comptes dans MongoDB)
// -------------------------------------------------------------------------------------
MATCH (v:Vendeur {nom: "Sara Lahlou"})
SET v.banni = true
WITH v
MATCH (v)-[:UTILISE*2..4]-(autre:Vendeur)
WHERE autre <> v
RETURN v.nom AS vendeur_banni, collect(DISTINCT autre.nom) AS comptes_a_reevaluer;

// annulation du bannissement de démonstration
MATCH (v:Vendeur {nom: "Sara Lahlou"}) SET v.banni = false RETURN v.nom AS vendeur, v.banni AS banni;


// -------------------------------------------------------------------------------------
// BESOIN N12 — Taille du réseau autour de chaque compte banni
// -------------------------------------------------------------------------------------
MATCH (b:Vendeur {banni: true})
OPTIONAL MATCH (b)-[:UTILISE*2..6]-(autre:Vendeur)
WHERE autre <> b
WITH b, collect(DISTINCT autre) AS reseau
OPTIONAL MATCH (x:Vendeur)-[:A_PUBLIE]->(a:Annonce)
WHERE x IN reseau AND a.statut IN ["publiee", "a_verifier"]
RETURN b.nom AS compte_banni, size(reseau) AS comptes_relies, count(a) AS annonces_encore_visibles
ORDER BY comptes_relies DESC;


// -------------------------------------------------------------------------------------
// BESOIN N13 — Statistiques du graphe : nœuds par type et relations par type
// -------------------------------------------------------------------------------------
MATCH (n) RETURN labels(n)[0] AS type, count(*) AS nombre ORDER BY type;
MATCH ()-[r]->() RETURN type(r) AS relation, count(*) AS nombre ORDER BY relation;
