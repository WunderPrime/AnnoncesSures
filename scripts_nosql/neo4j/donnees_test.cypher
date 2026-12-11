// =====================================================================================
//  Projet NoSQL — Détection de fausses annonces
//  Livrable 3 : script de données de test (Neo4j / Cypher)
//  Auteurs : Badr Badaoui, Nariman Chebihi — 4IIR9(1), EMSI Rabat
//
//  Même jeu de données que donnees_test.js (mêmes identifiants que dans MongoDB),
//  sous forme de graphe :
//    (:Vendeur)-[:UTILISE]->(:Telephone)
//    (:Vendeur)-[:A_PUBLIE]->(:Annonce)-[:A_POUR_DESCRIPTION]->(:Description)
//    (:Annonce)-[:SITUEE_A]->(:Ville)
//    (:Utilisateur)-[:A_SIGNALE {motif}]->(:Annonce)
//
//  Exécution :
//    - Neo4j Browser (http://localhost:7474) : coller le contenu du fichier et lancer ;
//    - ou en ligne de commande :
//        cat donnees_test.cypher | docker exec -i fausses-annonces-neo4j cypher-shell -u neo4j -p motdepasse123
//
//  ATTENTION : le graphe est vidé puis recréé. Avec l'application, le graphe est rempli
//  automatiquement à partir de MongoDB (python -m scripts.generate_data).
// =====================================================================================

// ---------------------------------------------------------------- 1. remise à zéro
MATCH (n) DETACH DELETE n;

// ---------------------------------------------------------------- 2. contraintes d'unicité (créent aussi les index)
CREATE CONSTRAINT vendeur_id IF NOT EXISTS FOR (v:Vendeur) REQUIRE v.id IS UNIQUE;
CREATE CONSTRAINT utilisateur_id IF NOT EXISTS FOR (u:Utilisateur) REQUIRE u.id IS UNIQUE;
CREATE CONSTRAINT annonce_id IF NOT EXISTS FOR (a:Annonce) REQUIRE a.id IS UNIQUE;
CREATE CONSTRAINT telephone_numero IF NOT EXISTS FOR (t:Telephone) REQUIRE t.numero IS UNIQUE;
CREATE CONSTRAINT description_hash IF NOT EXISTS FOR (d:Description) REQUIRE d.hash IS UNIQUE;
CREATE CONSTRAINT ville_nom IF NOT EXISTS FOR (v:Ville) REQUIRE v.nom IS UNIQUE;

// ---------------------------------------------------------------- 3. vendeurs et téléphones
MERGE (v:Vendeur {id: "000000000000000000000002"}) SET v.nom = "Vendeur Démo", v.banni = false, v.telephone_verifie = true
MERGE (t:Telephone {numero: "+212661000001"})
MERGE (v)-[:UTILISE]->(t);
MERGE (v:Vendeur {id: "000000000000000000000003"}) SET v.nom = "Karim Benali", v.banni = false, v.telephone_verifie = true
MERGE (t:Telephone {numero: "+212661000002"})
MERGE (v)-[:UTILISE]->(t);
MERGE (v:Vendeur {id: "000000000000000000000004"}) SET v.nom = "Salma Idrissi", v.banni = false, v.telephone_verifie = false
MERGE (t:Telephone {numero: "+212661000003"})
MERGE (v)-[:UTILISE]->(t);
MERGE (v:Vendeur {id: "000000000000000000000005"}) SET v.nom = "Yassir Elmoudni", v.banni = false, v.telephone_verifie = false
MERGE (t:Telephone {numero: "+212700999999"})
MERGE (v)-[:UTILISE]->(t);
MERGE (v:Vendeur {id: "000000000000000000000006"}) SET v.nom = "Sara Lahlou", v.banni = false, v.telephone_verifie = false
MERGE (t:Telephone {numero: "+212700999999"})
MERGE (v)-[:UTILISE]->(t);
MERGE (v:Vendeur {id: "000000000000000000000007"}) SET v.nom = "Hamid Rami", v.banni = true, v.telephone_verifie = false
MERGE (t:Telephone {numero: "+212700999999"})
MERGE (v)-[:UTILISE]->(t);

// ---------------------------------------------------------------- 4. utilisateurs (auteurs de signalements)
MERGE (u:Utilisateur {id: "000000000000000000000008"}) SET u.nom = "Utilisateur Démo";
MERGE (u:Utilisateur {id: "000000000000000000000009"}) SET u.nom = "Nadia Fassi";
MERGE (u:Utilisateur {id: "00000000000000000000000a"}) SET u.nom = "Omar Tazi";

// ---------------------------------------------------------------- 5. annonces, villes et descriptions
MATCH (v:Vendeur {id: "000000000000000000000002"})
MERGE (a:Annonce {id: "000000000000000000000065"}) SET a.titre = "Appartement 3 pièces Agdal", a.type = "location", a.prix = 4800, a.statut = "publiee", a.score = 96
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "c66dbe24b86772cbeaa62d35c4d05de4f049df0b"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000001"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000004"})
MERGE (a:Annonce {id: "000000000000000000000066"}) SET a.titre = "Studio meublé Hassan", a.type = "location", a.prix = 2600, a.statut = "publiee", a.score = 88
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "3e0683c3aaec186b6e52262fcd4707c20a6e00a0"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000003"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000002"})
MERGE (a:Annonce {id: "000000000000000000000067"}) SET a.titre = "Appartement 2 pièces Hay Riad", a.type = "location", a.prix = 3900, a.statut = "publiee", a.score = 95
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "60c8d25477a3a81ecfe6af792515995903f551d2"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000001"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000004"})
MERGE (a:Annonce {id: "000000000000000000000068"}) SET a.titre = "Appartement 4 pièces Souissi", a.type = "location", a.prix = 7600, a.statut = "publiee", a.score = 90
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "c9c8e0f28e4287d427ae92e69521704388de5822"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000003"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000003"})
MERGE (a:Annonce {id: "000000000000000000000069"}) SET a.titre = "Appartement 3 pièces Océan", a.type = "location", a.prix = 5100, a.statut = "publiee", a.score = 93
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "d9eb59bf868f8e874ccacb5c46ddbc3e29745e9b"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000002"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000003"})
MERGE (a:Annonce {id: "00000000000000000000006a"}) SET a.titre = "Appartement 2 pièces Agdal", a.type = "location", a.prix = 4200, a.statut = "publiee", a.score = 94
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "13e35a17adcd652a0ab2bf17cbfb525c2d235aaa"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000002"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000005"})
MERGE (a:Annonce {id: "00000000000000000000006b"}) SET a.titre = "Appartement 3 pièces Agdal pas cher", a.type = "location", a.prix = 900, a.statut = "bloquee", a.score = 16
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "00073e1d351f4909f29e323099c2035610e336ff"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212700999999"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000006"})
MERGE (a:Annonce {id: "00000000000000000000006c"}) SET a.titre = "Appartement 3 pièces Agdal", a.type = "location", a.prix = 1500, a.statut = "a_verifier", a.score = 41
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "c66dbe24b86772cbeaa62d35c4d05de4f049df0b"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212700999999"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000003"})
MERGE (a:Annonce {id: "00000000000000000000006d"}) SET a.titre = "Apple iPhone 14 très bon état", a.type = "vente", a.prix = 7800, a.statut = "publiee", a.score = 92
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Casablanca"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "cc1d873b7bea834df2e6e8d472ac4bd806c3c96a"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000002"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000002"})
MERGE (a:Annonce {id: "00000000000000000000006e"}) SET a.titre = "Apple iPhone 13 bon état", a.type = "vente", a.prix = 6200, a.statut = "publiee", a.score = 95
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "a55fd5403ef3a342c15bda18b0d11982e74f93f1"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000001"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000004"})
MERGE (a:Annonce {id: "00000000000000000000006f"}) SET a.titre = "Apple iPhone 15 Pro comme neuf", a.type = "vente", a.prix = 11500, a.statut = "publiee", a.score = 91
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "2769c9db94f9c08e94fa21e8d816e8f2082e640c"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000003"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000003"})
MERGE (a:Annonce {id: "000000000000000000000070"}) SET a.titre = "Apple iPhone 12 état correct", a.type = "vente", a.prix = 4300, a.statut = "publiee", a.score = 90
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Casablanca"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "089464fc96ff60f1400706db77d6634fe0afb364"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000002"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000002"})
MERGE (a:Annonce {id: "000000000000000000000071"}) SET a.titre = "Apple iPhone 14 Pro très bon état", a.type = "vente", a.prix = 9200, a.statut = "publiee", a.score = 94
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "6b6966790b4affe7b8ac3c93263a9d2ba89a69b1"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000001"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000006"})
MERGE (a:Annonce {id: "000000000000000000000072"}) SET a.titre = "PRIX CHOC IPHONE 15 PRO NEUF", a.type = "vente", a.prix = 2500, a.statut = "bloquee", a.score = 24
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Casablanca"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "04f0d2c37e6ab73b6245f2f7a092409430ed736d"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212700999999"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000003"})
MERGE (a:Annonce {id: "000000000000000000000073"}) SET a.titre = "Dacia Logan 2019 diesel", a.type = "vente", a.prix = 82000, a.statut = "publiee", a.score = 97
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Casablanca"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "029417e5827612a33a22b6056139e1586cd5b75b"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000002"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000002"})
MERGE (a:Annonce {id: "000000000000000000000074"}) SET a.titre = "Dacia Sandero 2021 essence", a.type = "vente", a.prix = 98000, a.statut = "publiee", a.score = 96
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "40819f7ffc8f20964231f8dc9f53504c9b00d6cd"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000001"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000003"})
MERGE (a:Annonce {id: "000000000000000000000075"}) SET a.titre = "Développeur web full-stack (CDI)", a.type = "emploi", a.prix = 12000, a.statut = "publiee", a.score = 95
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Casablanca"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "f94ace2805800a692ec6a4cbdb8c669e5bd8bf42"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000002"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000004"})
MERGE (a:Annonce {id: "000000000000000000000076"}) SET a.titre = "Comptable (CDI)", a.type = "emploi", a.prix = 7000, a.statut = "publiee", a.score = 96
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "89cf85b6c240481b12ef9d775e727f77bf16bea3"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000003"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000002"})
MERGE (a:Annonce {id: "000000000000000000000077"}) SET a.titre = "Commercial terrain (CDI)", a.type = "emploi", a.prix = 6000, a.statut = "publiee", a.score = 93
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "448dee8a1000003f1f686e267b4d0e855033940e"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000001"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000003"})
MERGE (a:Annonce {id: "000000000000000000000078"}) SET a.titre = "Assistante de direction (CDI)", a.type = "emploi", a.prix = 6500, a.statut = "publiee", a.score = 94
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Casablanca"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "04619ee258d65fe01f7192339dfbe921e5a6d078"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000002"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000004"})
MERGE (a:Annonce {id: "000000000000000000000079"}) SET a.titre = "Technicien de maintenance (CDI)", a.type = "emploi", a.prix = 6800, a.statut = "publiee", a.score = 92
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "c595544eef8715e11de7abb4432f6a0493af82c0"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212661000003"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000005"})
MERGE (a:Annonce {id: "00000000000000000000007a"}) SET a.titre = "Conseiller client (CDI) — revenus garantis", a.type = "emploi", a.prix = 25000, a.statut = "bloquee", a.score = 12
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Rabat"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "f593c0ac7cb899fb02c407e328419af9cde5aa0b"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212700999999"}) MERGE (v)-[:UTILISE]->(t);
MATCH (v:Vendeur {id: "000000000000000000000007"})
MERGE (a:Annonce {id: "00000000000000000000007b"}) SET a.titre = "Villa à louer Fès pas cher", a.type = "location", a.prix = 1200, a.statut = "rejetee", a.score = 9
MERGE (v)-[:A_PUBLIE]->(a)
MERGE (vi:Ville {nom: "Fès"}) MERGE (a)-[:SITUEE_A]->(vi)
MERGE (d:Description {hash: "46bfc3caf48d75e0359ebec579068da4dccc4923"}) MERGE (a)-[:A_POUR_DESCRIPTION]->(d)
MERGE (t:Telephone {numero: "+212700999999"}) MERGE (v)-[:UTILISE]->(t);

// ---------------------------------------------------------------- 6. signalements
MATCH (u:Utilisateur {id: "000000000000000000000008"}), (a:Annonce {id: "00000000000000000000006b"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "arnaque_paiement";
MATCH (u:Utilisateur {id: "000000000000000000000009"}), (a:Annonce {id: "00000000000000000000006b"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "prix_irrealiste";
MATCH (u:Utilisateur {id: "000000000000000000000008"}), (a:Annonce {id: "000000000000000000000065"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "annonce_dupliquee";
MATCH (u:Utilisateur {id: "000000000000000000000009"}), (a:Annonce {id: "000000000000000000000072"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "prix_irrealiste";
MATCH (u:Utilisateur {id: "00000000000000000000000a"}), (a:Annonce {id: "000000000000000000000072"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "arnaque_paiement";
MATCH (u:Utilisateur {id: "00000000000000000000000a"}), (a:Annonce {id: "00000000000000000000007a"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "arnaque_paiement";
MATCH (u:Utilisateur {id: "000000000000000000000008"}), (a:Annonce {id: "00000000000000000000007a"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "contenu_inapproprie";
MATCH (u:Utilisateur {id: "000000000000000000000009"}), (a:Annonce {id: "000000000000000000000073"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "autre";
MATCH (u:Utilisateur {id: "00000000000000000000000a"}), (a:Annonce {id: "00000000000000000000007b"})
MERGE (u)-[r:A_SIGNALE]->(a) SET r.motif = "arnaque_paiement";

// ---------------------------------------------------------------- 7. bilan
MATCH (n) RETURN labels(n)[0] AS type_de_noeud, count(*) AS nombre ORDER BY type_de_noeud;
