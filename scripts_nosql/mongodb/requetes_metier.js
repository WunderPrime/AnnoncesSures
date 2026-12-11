// =====================================================================================
//  Projet NoSQL — Détection de fausses annonces
//  Livrable 3 : requêtes métier (MongoDB / mongosh)
//  Auteurs : Badr Badaoui, Nariman Chebihi — 4IIR9(1), EMSI Rabat
//
//  Chaque bloc répond à un besoin métier de la plateforme. Ce sont les mêmes requêtes
//  que celles envoyées par l'application (backend FastAPI, pilote Motor).
//
//  Exécution (sur la base du projet, après donnees_test.js ou generate_data) :
//      mongosh "mongodb://localhost:27017/?directConnection=true" requetes_metier.js
//  ou, dans le shell de MongoDB Compass :  load("requetes_metier.js")
//
//  Les opérations d'écriture (besoins 10 à 14) travaillent sur une annonce et un vendeur
//  créés pour l'occasion, supprimés à la fin : la base est laissée dans son état initial.
//  Prérequis : MongoDB 7 ou plus ($median) ; replica set pour la transaction (besoin 12).
// =====================================================================================

const NOM_BASE = "fausses_annonces";
db = db.getSiblingDB(NOM_BASE);

const VISIBLES = ["publiee", "a_verifier"];
let numero = 0;
function besoin(titre) {
  numero += 1;
  print(`\n${"=".repeat(90)}\n BESOIN ${numero} — ${titre}\n${"=".repeat(90)}`);
}
function afficher(resultat) {
  printjson(resultat);
}
print(`Base : ${db.getName()} — ${db.annonces.countDocuments()} annonces, ${db.utilisateurs.countDocuments()} utilisateurs`);


// ==================================================================== A. CONSULTATION
besoin("Lister les annonces visibles d'un type et d'une ville, les plus récentes d'abord");
// Index utilisé : { type: 1, ville: 1, prix: 1 }
afficher(db.annonces.find(
  { statut: { $in: VISIBLES }, type: "location", ville: "Rabat" },
  { _id: 0, titre: 1, prix: 1, "score.global": 1, statut: 1, cree_le: 1 },
).sort({ cree_le: -1 }).limit(5).toArray());

besoin("Rechercher des annonces par mots-clés (recherche plein texte)");
// Index texte sur titre + description, langue française ; tri par pertinence
afficher(db.annonces.find(
  { $text: { $search: "appartement meublé" }, statut: { $in: VISIBLES } },
  { _id: 0, titre: 1, prix: 1, ville: 1, pertinence: { $meta: "textScore" } },
).sort({ pertinence: { $meta: "textScore" } }).limit(5).toArray());

besoin("Filtrer par fourchette de prix et trier par fiabilité");
afficher(db.annonces.find(
  { statut: { $in: VISIBLES }, type: "vente", prix: { $gte: 5000, $lte: 12000 } },
  { _id: 0, titre: 1, prix: 1, ville: 1, "score.global": 1 },
).sort({ "score.global": -1, prix: 1 }).limit(5).toArray());

besoin("Afficher le détail d'une annonce avec son vendeur, ses signalements et son historique ($lookup)");
const annonceSuspecte = db.annonces.findOne({ statut: "bloquee" }, { _id: 1 });
afficher(db.annonces.aggregate([
  { $match: { _id: annonceSuspecte._id } },
  { $lookup: { from: "utilisateurs", localField: "vendeur._id", foreignField: "_id", as: "vendeur_complet",
               pipeline: [{ $project: { _id: 0, nom: 1, email: 1, telephone: 1, profil_confiance: 1 } }] } },
  { $lookup: { from: "signalements", localField: "_id", foreignField: "annonce_id", as: "signalements",
               pipeline: [{ $project: { _id: 0, motif: 1, commentaire: 1, traite: 1 } }] } },
  { $lookup: { from: "decisions_moderation", localField: "_id", foreignField: "annonce_id", as: "historique" } },
  { $set: { vendeur_complet: { $first: "$vendeur_complet" } } },
  { $project: { _id: 0, titre: 1, prix: 1, statut: 1, "score.global": 1, "score.raisons": 1,
                vendeur_complet: 1, signalements: 1, nb_decisions: { $size: "$historique" } } },
]).toArray());


// ==================================================================== B. DÉTECTION DE FRAUDE
besoin("Calculer la médiane des prix par segment et par ville (référence du score prix)");
afficher(db.annonces.aggregate([
  { $match: { statut: { $nin: ["rejetee", "bloquee"] } } },
  { $group: { _id: { segment: "$segment", ville: "$ville" }, nb: { $sum: 1 },
              mediane: { $median: { input: "$prix_ref", method: "approximate" } } } },
  { $match: { nb: { $gte: 5 } } },
  { $sort: { nb: -1 } },
  { $limit: 8 },
]).toArray());

besoin("Repérer les annonces dont le prix est inférieur à 50 % de la médiane de leur segment");
// $setWindowFields calcule la médiane de chaque groupe sans quitter le pipeline
afficher(db.annonces.aggregate([
  { $match: { statut: { $ne: "rejetee" } } },
  { $setWindowFields: { partitionBy: { segment: "$segment", ville: "$ville" },
                        output: { mediane: { $median: { input: "$prix_ref", method: "approximate" } },
                                  nb: { $count: {} } } } },
  { $match: { nb: { $gte: 5 } } },
  { $set: { ratio: { $round: [{ $divide: ["$prix_ref", "$mediane"] }, 2] } } },
  { $match: { ratio: { $lt: 0.5 } } },
  { $project: { _id: 0, titre: 1, ville: 1, prix: 1, mediane: { $round: ["$mediane", 0] }, ratio: 1, statut: 1 } },
  { $sort: { ratio: 1 } },
  { $limit: 8 },
]).toArray());

besoin("Détecter les descriptions copiées par des vendeurs différents");
afficher(db.annonces.aggregate([
  { $group: { _id: "$description_hash", vendeurs: { $addToSet: "$vendeur.nom" },
              titres: { $addToSet: "$titre" }, nb: { $sum: 1 } } },
  { $match: { "vendeurs.1": { $exists: true } } },          // au moins 2 vendeurs différents
  { $project: { _id: 0, nb_annonces: "$nb", vendeurs: 1, titres: { $slice: ["$titres", 3] } } },
  { $sort: { nb_annonces: -1 } },
  { $limit: 5 },
]).toArray());

besoin("Trouver les numéros de téléphone partagés par plusieurs comptes (réseaux de faux comptes)");
afficher(db.utilisateurs.aggregate([
  { $match: { telephone: { $exists: true } } },
  { $group: { _id: "$telephone", comptes: { $push: "$nom" }, nb: { $sum: 1 },
              bannis: { $sum: { $cond: ["$profil_confiance.banni", 1, 0] } } } },
  { $match: { nb: { $gte: 2 } } },
  { $project: { _id: 0, telephone: "$_id", nb: 1, bannis: 1, comptes: { $slice: ["$comptes", 5] } } },
  { $sort: { nb: -1 } },
  { $limit: 5 },
]).toArray());

besoin("Afficher la file de modération : annonces à vérifier ou bloquées, les plus risquées d'abord");
// Index utilisé : { statut: 1, "score.global": 1 }
afficher(db.annonces.find(
  { statut: { $in: ["a_verifier", "bloquee"] } },
  { _id: 0, titre: 1, statut: 1, "score.global": 1, nb_signalements: 1, "vendeur.nom": 1 },
).sort({ "score.global": 1, nb_signalements: -1 }).limit(5).toArray());


// ==================================================================== C. PUBLICATION, SIGNALEMENT, MODÉRATION
besoin("Publier une annonce (le vendeur et l'annonce de démonstration sont supprimés à la fin)");
const vendeurScript = db.utilisateurs.insertOne({
  nom: "Vendeur Script", email: `script.${Date.now()}@demo.ma`, mot_de_passe_hash: "x", telephone: "+212600000000",
  role: "vendeur", ville: "Rabat", cree_le: new Date(),
  profil_confiance: { email_verifie: false, telephone_verifie: false, date_inscription: new Date(),
                      nb_annonces_publiees: 0, nb_annonces_rejetees: 0, nb_signalements_recus: 0, banni: false },
}).insertedId;
const annonceScript = db.annonces.insertOne({
  type: "location", titre: "Appartement 3 pièces Agdal (script)", prix: 950, ville: "Rabat", devise: "MAD",
  description: "Je suis à l’étranger, merci de verser une avance par Western Union avant la visite.",
  attributs: { pieces: 3 }, images: [], contact: { telephone: "+212600000000", whatsapp_uniquement: true },
  vendeur: { _id: vendeurScript, nom: "Vendeur Script" },
  statut: "bloquee", nb_signalements: NumberInt(0), segment: "location", prix_ref: 950 / 3,
  score: { global: 18, prix: 5, texte: 8, vendeur: 45,
           raisons: ["prix très inférieur à la médiane", "transfert d'argent anonyme demandé", "paiement à l'avance demandé"] },
  cree_le: new Date(), modifie_le: new Date(), expire_le: new Date(Date.now() + 30 * 864e5),
}).insertedId;
db.utilisateurs.updateOne({ _id: vendeurScript }, { $inc: { "profil_confiance.nb_annonces_publiees": 1 } });
afficher(db.annonces.findOne({ _id: annonceScript }, { _id: 0, titre: 1, statut: 1, "score.global": 1, "score.raisons": 1 }));

besoin("Signaler une annonce (un utilisateur ne peut pas la signaler deux fois)");
const signaleur = db.utilisateurs.findOne({ role: "utilisateur" }, { _id: 1, nom: 1 });
db.signalements.insertOne({ annonce_id: annonceScript, auteur_id: signaleur._id, motif: "arnaque_paiement",
                            commentaire: "Demande une avance", traite: false, cree_le: new Date() });
db.annonces.updateOne({ _id: annonceScript }, { $inc: { nb_signalements: NumberInt(1) } });
db.utilisateurs.updateOne({ _id: vendeurScript }, { $inc: { "profil_confiance.nb_signalements_recus": 1 } });
try {
  db.signalements.insertOne({ annonce_id: annonceScript, auteur_id: signaleur._id, motif: "autre",
                              traite: false, cree_le: new Date() });
} catch (e) {
  print(`Second signalement refusé par l'index unique (annonce_id, auteur_id) : code ${e.code}`);
}
afficher(db.annonces.findOne({ _id: annonceScript }, { _id: 0, titre: 1, nb_signalements: 1 }));

besoin("Rejeter une annonce : décision, compteur du vendeur et signalements traités, en une transaction");
const moderateur = db.utilisateurs.findOne({ role: "moderateur" }, { _id: 1 });
const session = db.getMongo().startSession();
try {
  session.startTransaction();
  const s = session.getDatabase(NOM_BASE);
  s.annonces.updateOne({ _id: annonceScript }, { $set: { statut: "rejetee" } });
  s.utilisateurs.updateOne({ _id: vendeurScript }, { $inc: { "profil_confiance.nb_annonces_rejetees": 1 } });
  s.signalements.updateMany({ annonce_id: annonceScript }, { $set: { traite: true } });
  s.decisions_moderation.insertOne({ annonce_id: annonceScript, moderateur_id: moderateur._id, decision: "rejeter",
                                     bannir_vendeur: false, justification: "Demande d'avance par Western Union",
                                     score_au_moment: 18, cree_le: new Date() });
  session.commitTransaction();
  print("Transaction validée : les 4 écritures sont appliquées ensemble.");
} catch (e) {
  session.abortTransaction();
  print(`Transaction annulée (${e.message}). Les transactions exigent un replica set (docker compose).`);
} finally {
  session.endSession();
}
afficher(db.decisions_moderation.find({ annonce_id: annonceScript }, { _id: 0, decision: 1, justification: 1 }).toArray());

besoin("Bannir un vendeur et bloquer toutes ses annonces encore visibles");
db.utilisateurs.updateOne({ _id: vendeurScript }, { $set: { "profil_confiance.banni": true } });
const ban = db.annonces.updateMany(
  { "vendeur._id": vendeurScript, statut: { $in: VISIBLES } },
  { $set: { statut: "bloquee" }, $push: { "score.raisons": "vendeur banni par un modérateur" } },
);
print(`Vendeur banni ; annonces bloquées : ${ban.modifiedCount}`);

besoin("Valider la qualité des données : un document invalide est refusé par $jsonSchema");
try {
  db.annonces.insertOne({ type: "voyage", titre: "Test", description: "trop court", prix: -5, ville: "Rabat",
                          vendeur: { _id: vendeurScript }, statut: "publiee", cree_le: new Date() });
} catch (e) {
  print(`Insertion refusée : ${e.errmsg || e.message}`);
}

// nettoyage des objets de démonstration
db.signalements.deleteMany({ annonce_id: annonceScript });
db.decisions_moderation.deleteMany({ annonce_id: annonceScript });
db.annonces.deleteOne({ _id: annonceScript });
db.utilisateurs.deleteOne({ _id: vendeurScript });
print("\n(objets de démonstration supprimés)");


// ==================================================================== D. TABLEAU DE BORD ET ANALYSE
besoin("Tableau de bord en une seule requête : statuts, distribution des scores, villes à risque ($facet)");
afficher(db.annonces.aggregate([{ $facet: {
  par_statut: [{ $group: { _id: "$statut", n: { $sum: 1 } } }, { $sort: { n: -1 } }],
  distribution_scores: [{ $bucket: { groupBy: "$score.global", boundaries: [0, 20, 40, 60, 70, 80, 90, 101],
                                     default: "autre", output: { n: { $sum: 1 } } } }],
  villes_a_risque: [
    { $group: { _id: "$ville", n: { $sum: 1 },
                suspectes: { $sum: { $cond: [{ $in: ["$statut", ["a_verifier", "bloquee", "rejetee"]] }, 1, 0] } } } },
    { $set: { taux: { $round: [{ $divide: ["$suspectes", "$n"] }, 2] } } },
    { $sort: { taux: -1 } }, { $limit: 5 }],
  total: [{ $count: "n" }],
} }]).toArray());

besoin("Signaux de fraude les plus fréquents dans les raisons du score ($unwind)");
afficher(db.annonces.aggregate([
  { $unwind: "$score.raisons" },
  { $set: { raison: { $trim: { input: { $arrayElemAt: [{ $split: ["$score.raisons", " ("] }, 0] } } } } },
  { $group: { _id: "$raison", n: { $sum: 1 } } },
  { $sort: { n: -1 } },
  { $limit: 8 },
]).toArray());

besoin("Part d'annonces suspectes par type d'annonce");
afficher(db.annonces.aggregate([
  { $group: { _id: "$type", total: { $sum: 1 },
              suspectes: { $sum: { $cond: [{ $in: ["$statut", ["a_verifier", "bloquee", "rejetee"]] }, 1, 0] } },
              score_moyen: { $avg: "$score.global" } } },
  { $project: { _id: 0, type: "$_id", total: 1, suspectes: 1,
                taux: { $round: [{ $multiply: [{ $divide: ["$suspectes", "$total"] }, 100] }, 1] },
                score_moyen: { $round: ["$score_moyen", 1] } } },
  { $sort: { taux: -1 } },
]).toArray());

besoin("Vendeurs les plus signalés (signalements → annonces → vendeurs)");
afficher(db.signalements.aggregate([
  { $lookup: { from: "annonces", localField: "annonce_id", foreignField: "_id", as: "annonce" } },
  { $unwind: "$annonce" },
  { $group: { _id: "$annonce.vendeur._id", vendeur: { $first: "$annonce.vendeur.nom" },
              nb_signalements: { $sum: 1 }, motifs: { $addToSet: "$motif" } } },
  { $lookup: { from: "utilisateurs", localField: "_id", foreignField: "_id", as: "compte" } },
  { $project: { _id: 0, vendeur: 1, nb_signalements: 1, motifs: 1,
                banni: { $first: "$compte.profil_confiance.banni" } } },
  { $sort: { nb_signalements: -1 } },
  { $limit: 5 },
]).toArray());

besoin("Faire expirer les annonces publiées depuis plus de 30 jours");
const expirees = db.annonces.updateMany(
  { expire_le: { $lt: new Date() }, statut: { $in: VISIBLES } },
  { $set: { statut: "expiree" } },
);
print(`Annonces passées au statut « expiree » : ${expirees.modifiedCount}`);

besoin("Vérifier qu'une recherche utilise bien un index (explain)");
const plan = db.annonces.find({ type: "location", ville: "Rabat", prix: { $lte: 5000 } })
  .explain("executionStats");
const etape = (p) => (p.inputStage ? `${p.stage} → ${etape(p.inputStage)}` : p.stage);
print(`Plan d'exécution : ${etape(plan.queryPlanner.winningPlan)}`);
print(`Documents examinés : ${plan.executionStats.totalDocsExamined}, renvoyés : ${plan.executionStats.nReturned}, ` +
      `durée : ${plan.executionStats.executionTimeMillis} ms`);

print(`\n${"=".repeat(90)}\n ${numero} besoins métier exécutés.\n${"=".repeat(90)}\n`);
