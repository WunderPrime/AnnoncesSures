// =====================================================================================
//  Projet NoSQL — Détection de fausses annonces
//  Livrable 3 : script de données de test (MongoDB / mongosh)
//  Auteurs : Badr Badaoui, Nariman Chebihi — 4IIR9(1), EMSI Rabat
//
//  Crée la base « fausses_annonces » : 4 collections avec validateur $jsonSchema,
//  tous les index, puis un jeu de données de test cohérent (utilisateurs, annonces,
//  signalements, décisions de modération).
//
//  Exécution :
//      mongosh "mongodb://localhost:27017/?directConnection=true" donnees_test.js
//  ou, dans le shell de MongoDB Compass :  load("donnees_test.js")
//
//  ATTENTION : la base est vidée puis recréée. Pour revenir au jeu complet de
//  1 000 annonces de l'application : python -m scripts.generate_data
// =====================================================================================

const NOM_BASE = "fausses_annonces";
db = db.getSiblingDB(NOM_BASE);
print(`\n>>> Base utilisée : ${db.getName()}`);

// ------------------------------------------------------------------ outils
const crypto = require("crypto");
const JOUR = 24 * 3600 * 1000;
const ilYa = (jours) => new Date(Date.now() - jours * JOUR);
const dansJours = (jours) => new Date(Date.now() + jours * JOUR);

// Même empreinte que l'application : texte en minuscules, sans accents, espaces normalisés
function hashDescription(texte) {
  const norm = texte.normalize("NFD").replace(/[̀-ͯ]/g, "")
    .replace(/’/g, "'").toLowerCase().replace(/\s+/g, " ").trim();
  return crypto.createHash("sha1").update(norm).digest("hex");
}

// Champs dérivés utilisés par le moteur de score
function segmentEtPrixRef(a) {
  let segment = "location";
  if (a.type === "vente") {
    segment = `vente/${a.attributs.categorie}`;
    const precision = a.attributs.marque || a.attributs.article;
    if (precision) segment += `/${precision}`;
  } else if (a.type === "emploi") {
    segment = `emploi/${a.attributs.contrat}`;
  }
  const prix_ref = a.type === "location" && a.attributs.pieces > 0 ? a.prix / a.attributs.pieces : a.prix;
  return { segment, prix_ref };
}

// ------------------------------------------------------------------ 1. collections + validation
print("\n>>> 1. Création des collections avec validation $jsonSchema");
["utilisateurs", "annonces", "signalements", "decisions_moderation"].forEach((c) => db.getCollection(c).drop());

const STATUTS = ["publiee", "a_verifier", "bloquee", "rejetee", "expiree"];

db.createCollection("utilisateurs", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["nom", "email", "mot_de_passe_hash", "role", "cree_le"],
    properties: {
      nom: { bsonType: "string" },
      email: { bsonType: "string", pattern: "^.+@.+$" },
      mot_de_passe_hash: { bsonType: "string" },
      telephone: { bsonType: "string" },
      role: { enum: ["utilisateur", "vendeur", "moderateur"] },
      ville: { bsonType: "string" },
      profil_confiance: { bsonType: "object" },
      cree_le: { bsonType: "date" },
    },
  } },
});

db.createCollection("annonces", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["type", "titre", "description", "prix", "ville", "vendeur", "statut", "cree_le"],
    properties: {
      type: { enum: ["vente", "location", "emploi"] },
      titre: { bsonType: "string", minLength: 5, maxLength: 150 },
      description: { bsonType: "string", minLength: 20 },
      prix: { bsonType: ["int", "long", "double", "decimal"], minimum: 0 },
      ville: { bsonType: "string" },
      attributs: { bsonType: "object" },
      vendeur: { bsonType: "object", required: ["_id"],
                 properties: { _id: { bsonType: "objectId" }, nom: { bsonType: "string" } } },
      statut: { enum: STATUTS },
      score: { bsonType: "object", properties: {
        global: { bsonType: ["int", "double"], minimum: 0, maximum: 100 },
        prix: { bsonType: ["int", "double"], minimum: 0, maximum: 100 },
        texte: { bsonType: ["int", "double"], minimum: 0, maximum: 100 },
        vendeur: { bsonType: ["int", "double"], minimum: 0, maximum: 100 },
        raisons: { bsonType: "array", items: { bsonType: "string" } },
      } },
      nb_signalements: { bsonType: "int", minimum: 0 },
      cree_le: { bsonType: "date" },
      expire_le: { bsonType: "date" },
    },
  } },
});

db.createCollection("signalements", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["annonce_id", "auteur_id", "motif", "traite", "cree_le"],
    properties: {
      annonce_id: { bsonType: "objectId" },
      auteur_id: { bsonType: "objectId" },
      motif: { enum: ["arnaque_paiement", "prix_irrealiste", "annonce_dupliquee", "fausses_photos", "contenu_inapproprie", "autre"] },
      commentaire: { bsonType: "string" },
      traite: { bsonType: "bool" },
      cree_le: { bsonType: "date" },
    },
  } },
});

db.createCollection("decisions_moderation", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["annonce_id", "moderateur_id", "decision", "cree_le"],
    properties: {
      annonce_id: { bsonType: "objectId" },
      moderateur_id: { bsonType: "objectId" },
      decision: { enum: ["valider", "rejeter"] },
      bannir_vendeur: { bsonType: "bool" },
      justification: { bsonType: "string" },
      score_au_moment: { bsonType: ["int", "double"] },
      cree_le: { bsonType: "date" },
    },
  } },
});

// ------------------------------------------------------------------ 2. index
print(">>> 2. Création des index");
db.annonces.createIndex({ type: 1, ville: 1, prix: 1 });
db.annonces.createIndex({ statut: 1, "score.global": 1 });
db.annonces.createIndex({ titre: "text", description: "text" }, { default_language: "french" });
db.annonces.createIndex({ "vendeur._id": 1 });
db.annonces.createIndex({ expire_le: 1 });
db.annonces.createIndex({ segment: 1, ville: 1, statut: 1 });
db.annonces.createIndex({ description_hash: 1 });
db.annonces.createIndex({ "contact.telephone": 1 });
db.utilisateurs.createIndex({ email: 1 }, { unique: true });
db.utilisateurs.createIndex({ telephone: 1 });
db.signalements.createIndex({ annonce_id: 1, auteur_id: 1 }, { unique: true });
db.decisions_moderation.createIndex({ annonce_id: 1, cree_le: -1 });

// ------------------------------------------------------------------ 3. utilisateurs
print(">>> 3. Insertion des utilisateurs");
const ID = (n) => ObjectId(n.toString(16).padStart(24, "0"));   // identifiants lisibles

const HASH = {   // bcrypt des mots de passe (comptes utilisables dans l'application)
  moderateur: "$2b$10$EXNG.aRrp1lYOlfhu8eQrOaL/RnPaP8hXFS10aFns5oBwdSZJBn6W",   // moderateur123
  vendeur: "$2b$10$hOnopKkHPyAVGweAuXUXl.aeObp2M60XZ/w9WbJBZYUsQwhB6EE6S",      // vendeur123
  utilisateur: "$2b$10$NgTXTOOIRaSSu/yU13vIye/XSkr6DlF0OnQurdPbZJ8RNeXJ6EDFi",  // utilisateur123
  commun: "$2b$10$zhXMVHueR.SVrk/OqSnhFuq/9YBHOhGrQgJxFvec0O7hNC53QEUQi",       // motdepasse123
};
function profil(opts) {
  return Object.assign({ email_verifie: true, telephone_verifie: true, date_inscription: ilYa(400),
    nb_annonces_publiees: 0, nb_annonces_rejetees: 0, nb_signalements_recus: 0, banni: false }, opts);
}
const U = {
  MOD: ID(1), VD: ID(2), V2: ID(3), V3: ID(4), F1: ID(5), F2: ID(6), B1: ID(7), U1: ID(8), U2: ID(9), U3: ID(10),
};
const TEL_RESEAU = "+212700999999";   // numéro partagé par un réseau de faux comptes

db.utilisateurs.insertMany([
  { _id: U.MOD, nom: "Modérateur Démo", email: "moderateur@demo.ma", mot_de_passe_hash: HASH.moderateur,
    telephone: "+212661000099", role: "moderateur", ville: "Rabat", profil_confiance: profil({}), cree_le: ilYa(500) },
  { _id: U.VD, nom: "Vendeur Démo", email: "vendeur@demo.ma", mot_de_passe_hash: HASH.vendeur,
    telephone: "+212661000001", role: "vendeur", ville: "Rabat", profil_confiance: profil({ date_inscription: ilYa(700) }), cree_le: ilYa(700) },
  { _id: U.V2, nom: "Karim Benali", email: "karim.benali@gmail.com", mot_de_passe_hash: HASH.commun,
    telephone: "+212661000002", role: "vendeur", ville: "Casablanca", profil_confiance: profil({ date_inscription: ilYa(320) }), cree_le: ilYa(320) },
  { _id: U.V3, nom: "Salma Idrissi", email: "salma.idrissi@outlook.com", mot_de_passe_hash: HASH.commun,
    telephone: "+212661000003", role: "vendeur", ville: "Rabat",
    profil_confiance: profil({ telephone_verifie: false, date_inscription: ilYa(150) }), cree_le: ilYa(150) },
  // Réseau de fraude : deux comptes récents et un compte déjà banni partagent le même numéro
  { _id: U.F1, nom: "Yassir Elmoudni", email: "yassir.immo@gmail.com", mot_de_passe_hash: HASH.commun,
    telephone: TEL_RESEAU, role: "vendeur", ville: "Rabat",
    profil_confiance: profil({ email_verifie: false, telephone_verifie: false, date_inscription: ilYa(1) }), cree_le: ilYa(1) },
  { _id: U.F2, nom: "Sara Lahlou", email: "sara.bonplan@hotmail.com", mot_de_passe_hash: HASH.commun,
    telephone: TEL_RESEAU, role: "vendeur", ville: "Casablanca",
    profil_confiance: profil({ email_verifie: false, telephone_verifie: false, date_inscription: ilYa(3) }), cree_le: ilYa(3) },
  { _id: U.B1, nom: "Hamid Rami", email: "hamid.affaires@yahoo.fr", mot_de_passe_hash: HASH.commun,
    telephone: TEL_RESEAU, role: "vendeur", ville: "Fès",
    profil_confiance: profil({ telephone_verifie: false, date_inscription: ilYa(90), nb_annonces_rejetees: 3, banni: true }), cree_le: ilYa(90) },
  { _id: U.U1, nom: "Utilisateur Démo", email: "utilisateur@demo.ma", mot_de_passe_hash: HASH.utilisateur,
    telephone: "+212661000010", role: "utilisateur", ville: "Rabat", profil_confiance: profil({}), cree_le: ilYa(200) },
  { _id: U.U2, nom: "Nadia Fassi", email: "nadia.fassi@gmail.com", mot_de_passe_hash: HASH.commun,
    role: "utilisateur", ville: "Casablanca", profil_confiance: profil({}), cree_le: ilYa(260) },
  { _id: U.U3, nom: "Omar Tazi", email: "omar.tazi@gmail.com", mot_de_passe_hash: HASH.commun,
    role: "utilisateur", ville: "Marrakech", profil_confiance: profil({}), cree_le: ilYa(90) },
]);

// ------------------------------------------------------------------ 4. annonces
print(">>> 4. Insertion des annonces");
const NOMS = { [U.VD]: "Vendeur Démo", [U.V2]: "Karim Benali", [U.V3]: "Salma Idrissi",
               [U.F1]: "Yassir Elmoudni", [U.F2]: "Sara Lahlou", [U.B1]: "Hamid Rami" };
const TELS = { [U.VD]: "+212661000001", [U.V2]: "+212661000002", [U.V3]: "+212661000003",
               [U.F1]: TEL_RESEAU, [U.F2]: TEL_RESEAU, [U.B1]: TEL_RESEAU };
let n = 100;
function annonce(vendeur, a, score, statut, joursDepuis, opts = {}) {
  const doc = Object.assign({
    _id: ID(++n), images: [], devise: "MAD",
    contact: { telephone: TELS[vendeur], whatsapp_uniquement: false },
    vendeur: { _id: vendeur, nom: NOMS[vendeur] },
    statut, nb_signalements: NumberInt(0),
    score: Object.assign({ raisons: [], version_modele: "regles+ml", calcule_le: ilYa(joursDepuis) }, score),
    cree_le: ilYa(joursDepuis), modifie_le: ilYa(joursDepuis), expire_le: new Date(ilYa(joursDepuis).getTime() + 30 * JOUR),
  }, a, opts);
  Object.assign(doc, segmentEtPrixRef(doc));
  doc.description_hash = hashDescription(doc.description);
  return doc;
}
const ok = (g) => ({ global: g, prix: 100, texte: 95, vendeur: 90 });

const DESC_AGDAL = "Bel appartement de 95 m² situé au 3e étage avec ascenseur à Agdal, Rabat. Cuisine équipée, balcon, place de parking. Proche tramway et commerces. Visite sur rendez-vous.";

const annonces = [
  // ---- locations à Rabat (référence de prix pour le segment « location »)
  annonce(U.VD, { type: "location", titre: "Appartement 3 pièces Agdal", description: DESC_AGDAL, prix: 4800, ville: "Rabat",
    attributs: { pieces: 3, surface_m2: 95, meuble: false, duree_min_mois: 12 } }, ok(96), "publiee", 10),
  annonce(U.V3, { type: "location", titre: "Studio meublé Hassan", description: "Studio meublé de 35 m² au centre de Rabat, quartier Hassan. Wifi, cuisine équipée, idéal étudiant. Caution d’un mois.",
    prix: 2600, ville: "Rabat", attributs: { pieces: 1, surface_m2: 35, meuble: true, duree_min_mois: 6 } }, ok(88), "publiee", 8),
  annonce(U.VD, { type: "location", titre: "Appartement 2 pièces Hay Riad", description: "Appartement de 70 m² à Hay Riad, résidence sécurisée avec piscine, deux chambres, salon, cuisine équipée.",
    prix: 3900, ville: "Rabat", attributs: { pieces: 2, surface_m2: 70, meuble: false, duree_min_mois: 12 } }, ok(95), "publiee", 6),
  annonce(U.V3, { type: "location", titre: "Appartement 4 pièces Souissi", description: "Grand appartement familial de 130 m² à Souissi, terrasse, deux salles de bain, garage. Disponible immédiatement.",
    prix: 7600, ville: "Rabat", attributs: { pieces: 4, surface_m2: 130, meuble: false, duree_min_mois: 12 } }, ok(90), "publiee", 12),
  annonce(U.V2, { type: "location", titre: "Appartement 3 pièces Océan", description: "Appartement lumineux de 90 m² au quartier Océan, vue sur mer, proche plage et commerces. Visite le week-end.",
    prix: 5100, ville: "Rabat", attributs: { pieces: 3, surface_m2: 90, meuble: true, duree_min_mois: 12 } }, ok(93), "publiee", 4),
  annonce(U.V2, { type: "location", titre: "Appartement 2 pièces Agdal", description: "Appartement meublé de 65 m² à Agdal, proche de la gare, cuisine équipée, double vitrage, concierge 24h/24.",
    prix: 4200, ville: "Rabat", attributs: { pieces: 2, surface_m2: 65, meuble: true, duree_min_mois: 6 } }, ok(94), "publiee", 2),

  // ---- fausses locations (réseau)
  annonce(U.F1, { type: "location", titre: "Appartement 3 pièces Agdal pas cher",
    description: "Je suis actuellement à l’étranger. Merci de verser une avance de deux mois par Western Union avant la visite, les clés vous seront envoyées.",
    prix: 900, ville: "Rabat", attributs: { pieces: 3, meuble: true },
    contact: { telephone: TEL_RESEAU, whatsapp_uniquement: true } },
    { global: 16, prix: 5, texte: 2, vendeur: 0, raisons: ["prix 79 % sous la médiane (location, Rabat)",
      "transfert d'argent anonyme demandé (Western Union / MoneyGram)", "paiement à l'avance demandé",
      "vendeur déclaré à l'étranger", "compte créé il y a moins de 2 jours",
      "relié à 1 compte(s) banni(s) dans le réseau (Neo4j)", "signaux de fraude forts"] }, "bloquee", 1),
  annonce(U.F2, { type: "location", titre: "Appartement 3 pièces Agdal", description: DESC_AGDAL, prix: 1500, ville: "Rabat",
    attributs: { pieces: 3, surface_m2: 95 } },
    { global: 41, prix: 25, texte: 55, vendeur: 15, raisons: ["prix 69 % sous la médiane (location, Rabat)",
      "description identique à une annonce d'un autre vendeur", "compte récent (3 jours)",
      "numéro de téléphone partagé avec 2 autre(s) compte(s)"] }, "a_verifier", 2),

  // ---- ventes de téléphones
  annonce(U.V2, { type: "vente", titre: "Apple iPhone 14 très bon état", description: "iPhone 14 128 Go, batterie 89 %, très bon état, facture disponible. Remise en main propre à Casablanca.",
    prix: 7800, ville: "Casablanca", attributs: { categorie: "telephone", marque: "Apple", modele: "iPhone 14", etat: "très bon état" } }, ok(92), "publiee", 5),
  annonce(U.VD, { type: "vente", titre: "Apple iPhone 13 bon état", description: "iPhone 13 256 Go en bon état, aucune rayure, vendu avec boîte et chargeur. Possibilité de tester avant achat.",
    prix: 6200, ville: "Rabat", attributs: { categorie: "telephone", marque: "Apple", modele: "iPhone 13", etat: "bon état" } }, ok(95), "publiee", 9),
  annonce(U.V3, { type: "vente", titre: "Apple iPhone 15 Pro comme neuf", description: "iPhone 15 Pro 256 Go comme neuf, acheté il y a six mois, sous garantie. Remise en main propre à Rabat.",
    prix: 11500, ville: "Rabat", attributs: { categorie: "telephone", marque: "Apple", modele: "iPhone 15 Pro", etat: "comme neuf" } }, ok(91), "publiee", 3),
  annonce(U.V2, { type: "vente", titre: "Apple iPhone 12 état correct", description: "iPhone 12 64 Go en état correct, petite rayure sur l’écran, batterie changée récemment.",
    prix: 4300, ville: "Casablanca", attributs: { categorie: "telephone", marque: "Apple", modele: "iPhone 12", etat: "état correct" } }, ok(90), "publiee", 14),
  annonce(U.VD, { type: "vente", titre: "Apple iPhone 14 Pro très bon état", description: "iPhone 14 Pro 128 Go, très bon état, toujours sous coque. Vendu car changement de modèle.",
    prix: 9200, ville: "Rabat", attributs: { categorie: "telephone", marque: "Apple", modele: "iPhone 14 Pro", etat: "très bon état" } }, ok(94), "publiee", 7),
  annonce(U.F2, { type: "vente", titre: "PRIX CHOC IPHONE 15 PRO NEUF",
    description: "iPhone 15 Pro neuf sous blister. Je suis à l’étranger, livraison par transporteur après paiement. Contactez-moi uniquement sur WhatsApp.",
    prix: 2500, ville: "Casablanca", attributs: { categorie: "telephone", marque: "Apple", modele: "iPhone 15 Pro", etat: "comme neuf" },
    contact: { telephone: TEL_RESEAU, whatsapp_uniquement: true } },
    { global: 24, prix: 5, texte: 14, vendeur: 15, raisons: ["prix 70 % sous la médiane (vente/telephone/Apple, Casablanca)",
      "vendeur déclaré à l'étranger", "contact uniquement par WhatsApp", "abus de majuscules",
      "relié à 1 compte(s) banni(s) dans le réseau (Neo4j)"] }, "bloquee", 1),

  // ---- voitures
  annonce(U.V2, { type: "vente", titre: "Dacia Logan 2019 diesel", description: "Dacia Logan 2019 diesel, 98 000 km, première main, carnet d’entretien à jour. Visible à Casablanca.",
    prix: 82000, ville: "Casablanca", attributs: { categorie: "voiture", marque: "Dacia", modele: "Logan", annee: 2019, kilometrage: 98000, carburant: "diesel" } }, ok(97), "publiee", 11),
  annonce(U.VD, { type: "vente", titre: "Dacia Sandero 2021 essence", description: "Dacia Sandero 2021 essence, 45 000 km, très bon état, jamais accidentée. Prix légèrement négociable.",
    prix: 98000, ville: "Rabat", attributs: { categorie: "voiture", marque: "Dacia", modele: "Sandero", annee: 2021, kilometrage: 45000, carburant: "essence" } }, ok(96), "publiee", 15),

  // ---- emplois CDI
  annonce(U.V2, { type: "emploi", titre: "Développeur web full-stack (CDI)", description: "Entreprise de services numériques recrute un développeur full-stack à Casablanca. Profil Bac+5, 2 ans d’expérience. Salaire selon profil.",
    prix: 12000, ville: "Casablanca", attributs: { entreprise: "TechAtlas", poste: "Développeur web", contrat: "CDI", teletravail: true } }, ok(95), "publiee", 6),
  annonce(U.V3, { type: "emploi", titre: "Comptable (CDI)", description: "Cabinet comptable à Rabat recrute un(e) comptable, Bac+3, 3 ans d’expérience. Envoyez votre CV via la plateforme.",
    prix: 7000, ville: "Rabat", attributs: { entreprise: "Cabinet Amal", poste: "Comptable", contrat: "CDI", teletravail: false } }, ok(96), "publiee", 9),
  annonce(U.VD, { type: "emploi", titre: "Commercial terrain (CDI)", description: "Société de distribution recrute des commerciaux terrain à Rabat. Permis B exigé, débutants acceptés. Fixe et commissions.",
    prix: 6000, ville: "Rabat", attributs: { entreprise: "DistriNord", poste: "Commercial", contrat: "CDI", teletravail: false } }, ok(93), "publiee", 4),
  annonce(U.V2, { type: "emploi", titre: "Assistante de direction (CDI)", description: "PME de Casablanca recherche une assistante de direction bilingue, Bac+3, maîtrise des outils bureautiques.",
    prix: 6500, ville: "Casablanca", attributs: { entreprise: "Groupe Sefrou", poste: "Assistante", contrat: "CDI", teletravail: false } }, ok(94), "publiee", 13),
  annonce(U.V3, { type: "emploi", titre: "Technicien de maintenance (CDI)", description: "Usine agroalimentaire recrute un technicien de maintenance à Rabat, Bac+2 en électromécanique.",
    prix: 6800, ville: "Rabat", attributs: { entreprise: "AgroMaroc", poste: "Technicien", contrat: "CDI", teletravail: false } }, ok(92), "publiee", 5),
  annonce(U.F1, { type: "emploi", titre: "Conseiller client (CDI) — revenus garantis",
    description: "Revenus garantis jusqu’à 25 000 DH par mois sans expérience. Frais de dossier de 300 DH à régler avant l’entretien. Envoyez votre CIN et votre RIB par WhatsApp.",
    prix: 25000, ville: "Rabat", attributs: { entreprise: "Global Services", poste: "Conseiller client", contrat: "CDI", teletravail: true },
    contact: { telephone: TEL_RESEAU, whatsapp_uniquement: true } },
    { global: 12, prix: 20, texte: 0, vendeur: 0, raisons: ["salaire 3.8× supérieur à la médiane (emploi/CDI, Rabat)",
      "frais demandés au client / candidat", "promesse de gains faciles", "demande de documents personnels",
      "relié à 1 compte(s) banni(s) dans le réseau (Neo4j)", "signaux de fraude forts"] }, "bloquee", 1),

  // ---- ancienne annonce du compte banni (rejetée par un modérateur)
  annonce(U.B1, { type: "location", titre: "Villa à louer Fès pas cher", description: "Villa de 5 pièces à Fès, loyer exceptionnel. Paiement par Western Union uniquement, je suis à l’étranger.",
    prix: 1200, ville: "Fès", attributs: { pieces: 5 } },
    { global: 9, prix: 5, texte: 10, vendeur: 15, raisons: ["transfert d'argent anonyme demandé (Western Union / MoneyGram)", "vendeur déclaré à l'étranger"] },
    "rejetee", 60),
];
db.annonces.insertMany(annonces);

// compteurs du profil de confiance
annonces.forEach((a) => db.utilisateurs.updateOne({ _id: a.vendeur._id }, { $inc: { "profil_confiance.nb_annonces_publiees": 1 } }));

// ------------------------------------------------------------------ 5. signalements
print(">>> 5. Insertion des signalements");
const A = (titre) => db.annonces.findOne({ titre }, { _id: 1, vendeur: 1 });
const signaler = (titre, auteur, motif, commentaire, jours) => {
  const a = A(titre);
  db.signalements.insertOne({ annonce_id: a._id, auteur_id: auteur, motif, commentaire, traite: false, cree_le: ilYa(jours) });
  db.annonces.updateOne({ _id: a._id }, { $inc: { nb_signalements: NumberInt(1) } });
  db.utilisateurs.updateOne({ _id: a.vendeur._id }, { $inc: { "profil_confiance.nb_signalements_recus": 1 } });
};
signaler("Appartement 3 pièces Agdal pas cher", U.U1, "arnaque_paiement", "Demande une avance par Western Union", 0.5);
signaler("Appartement 3 pièces Agdal pas cher", U.U2, "prix_irrealiste", "900 DH à Agdal, impossible", 0.4);
signaler("Appartement 3 pièces Agdal", U.U1, "annonce_dupliquee", "Même texte qu’une autre annonce", 1);
signaler("PRIX CHOC IPHONE 15 PRO NEUF", U.U2, "prix_irrealiste", "iPhone 15 Pro à 2 500 DH", 0.6);
signaler("PRIX CHOC IPHONE 15 PRO NEUF", U.U3, "arnaque_paiement", "Paiement avant livraison", 0.3);
signaler("Conseiller client (CDI) — revenus garantis", U.U3, "arnaque_paiement", "Frais de dossier demandés", 0.2);
signaler("Conseiller client (CDI) — revenus garantis", U.U1, "contenu_inapproprie", "Demande la CIN et le RIB", 0.2);
signaler("Dacia Logan 2019 diesel", U.U2, "autre", "Annonce déjà vendue ?", 3);
// le dernier signalement de l'annonce rejetée est déjà traité
const villa = A("Villa à louer Fès pas cher");
db.signalements.insertOne({ annonce_id: villa._id, auteur_id: U.U3, motif: "arnaque_paiement", traite: true, cree_le: ilYa(59) });
db.annonces.updateOne({ _id: villa._id }, { $inc: { nb_signalements: NumberInt(1) } });

// ------------------------------------------------------------------ 6. décisions de modération
print(">>> 6. Insertion des décisions de modération");
db.decisions_moderation.insertMany([
  { annonce_id: villa._id, moderateur_id: U.MOD, decision: "rejeter", bannir_vendeur: true,
    justification: "Paiement par Western Union, vendeur à l’étranger : arnaque typique", score_au_moment: 9, cree_le: ilYa(58) },
  { annonce_id: A("Dacia Logan 2019 diesel")._id, moderateur_id: U.MOD, decision: "valider", bannir_vendeur: false,
    justification: "Signalement non fondé, vendeur fiable", score_au_moment: 97, cree_le: ilYa(2) },
]);

// ------------------------------------------------------------------ bilan
print("\n>>> Données de test créées :");
["utilisateurs", "annonces", "signalements", "decisions_moderation"].forEach((c) =>
  print(`    ${c.padEnd(22)} ${db.getCollection(c).countDocuments()} document(s)`));
print("    index sur annonces     " + db.annonces.getIndexes().length);
print("\nComptes : moderateur@demo.ma / moderateur123, vendeur@demo.ma / vendeur123, utilisateur@demo.ma / utilisateur123\n");
