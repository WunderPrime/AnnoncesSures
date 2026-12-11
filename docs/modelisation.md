# Modélisation MongoDB — Détection de fausses annonces

## 1. Périmètre

- **Types d'annonces** : `vente`, `location`, `emploi`
- **Rôles** : `utilisateur` (consulte, signale), `vendeur` (publie), `moderateur` (traite les annonces suspectes)
- **Statuts d'une annonce** :

| Statut | Signification |
|---|---|
| `publiee` | score ≥ 70, visible normalement |
| `a_verifier` | 40 ≤ score < 70, visible avec badge, dans la file de modération |
| `bloquee` | score < 40 ou trop de signalements, invisible jusqu'à décision |
| `rejetee` | un modérateur l'a refusée |
| `expiree` | date d'expiration dépassée (index TTL ou tâche planifiée) |

## 2. Collections

### 2.1 `utilisateurs`

```json
{
  "_id": ObjectId("..."),
  "nom": "Yassine El Amrani",
  "email": "yassine@example.com",
  "mot_de_passe_hash": "$2b$12$...",
  "telephone": "+212600000000",
  "role": "vendeur",
  "ville": "Rabat",
  "profil_confiance": {
    "email_verifie": true,
    "telephone_verifie": false,
    "date_inscription": ISODate("2026-10-01T10:00:00Z"),
    "nb_annonces_publiees": 12,
    "nb_annonces_rejetees": 1,
    "nb_signalements_recus": 3,
    "banni": false
  },
  "cree_le": ISODate("2026-10-01T10:00:00Z")
}
```

### 2.2 `annonces`

```json
{
  "_id": ObjectId("..."),
  "type": "location",
  "titre": "Appartement 3 pièces Agdal",
  "description": "Bel appartement meublé, proche tramway...",
  "prix": 2500,
  "devise": "MAD",
  "ville": "Rabat",
  "attributs": { "surface_m2": 90, "pieces": 3, "meuble": true },
  "images": ["https://.../img1.jpg"],
  "contact": { "telephone": "+212600000000", "whatsapp_uniquement": false },
  "vendeur": {
    "_id": ObjectId("..."),
    "nom": "Yassine El Amrani"
  },
  "statut": "a_verifier",
  "score": {
    "global": 52,
    "texte": 40,
    "prix": 45,
    "vendeur": 75,
    "raisons": [
      "prix 55% sous la médiane (location, Rabat)",
      "mot-clé à risque : 'avance par virement'"
    ],
    "version_modele": "v1",
    "calcule_le": ISODate("2026-11-14T14:00:00Z")
  },
  "nb_signalements": 2,
  "segment": "location",
  "prix_ref": 833.33,
  "description_hash": "3f2a9c...",
  "valide_manuellement": false,
  "cree_le": ISODate("2026-11-14T13:59:00Z"),
  "modifie_le": ISODate("2026-11-14T13:59:00Z"),
  "expire_le": ISODate("2026-12-14T13:59:00Z")
}
```

Champs dérivés (calculés par le moteur de scoring, dénormalisés pour la performance) :

| Champ | Rôle |
|---|---|
| `segment` | groupe de comparaison des prix : `location`, `vente/voiture/Dacia`, `vente/electromenager/four`, `emploi/CDI`… (une Dacia ne se compare pas à une Golf) |
| `prix_ref` | prix comparable : le loyer **par pièce** pour une location, le prix sinon |
| `description_hash` | empreinte SHA-1 du texte normalisé → détection des descriptions copiées d'un autre vendeur en une requête indexée |
| `valide_manuellement`, `signalements_a_validation` | une annonce validée par un modérateur reste publiée, sauf nouvelle vague de signalements |
| `est_fausse` | **uniquement dans les données générées** : vérité terrain pour évaluer le scoring et entraîner le modèle. Jamais renvoyé par l'API. |

Les `attributs` changent selon le type :

| Type | Exemples d'attributs |
|---|---|
| `vente` | `categorie` (auto, téléphone…), `etat` (neuf/occasion), `marque` |
| `location` | `surface_m2`, `pieces`, `meuble`, `duree_min_mois` |
| `emploi` | `entreprise`, `contrat` (CDI/CDD/stage), `teletravail`, `salaire_affiche` |

### 2.3 `signalements`

```json
{
  "_id": ObjectId("..."),
  "annonce_id": ObjectId("..."),
  "auteur_id": ObjectId("..."),
  "motif": "arnaque_paiement",
  "commentaire": "Demande une avance avant visite",
  "traite": false,
  "cree_le": ISODate("2026-11-14T14:10:00Z")
}
```

Motifs possibles : `arnaque_paiement`, `prix_irrealiste`, `annonce_dupliquee`, `fausses_photos`, `contenu_inapproprie`, `autre`.

### 2.4 `decisions_moderation` (journal d'audit)

```json
{
  "_id": ObjectId("..."),
  "annonce_id": ObjectId("..."),
  "moderateur_id": ObjectId("..."),
  "decision": "rejeter",
  "bannir_vendeur": false,
  "justification": "Demande d'avance confirmée par 3 signalements",
  "score_au_moment": 52,
  "cree_le": ISODate("2026-11-14T15:00:00Z")
}
```

Décisions possibles : `valider`, `rejeter` (+ option `bannir_vendeur`, qui bloque toutes ses annonces).

## 3. Choix embed / reference

| Relation | Choix | Justification |
|---|---|---|
| Annonce → score | **Embed** | Toujours lu avec l'annonce, 1-1, petite taille. Évite une jointure à chaque affichage. |
| Annonce → attributs spécifiques | **Embed** (sous-document flexible) | C'est l'intérêt du schéma flexible : chaque type a ses champs sans tables séparées. |
| Utilisateur → profil de confiance | **Embed** | 1-1, lu à chaque calcul du score vendeur. |
| Annonce → vendeur | **Reference + dénormalisation partielle** (`_id` + `nom`) | Le vendeur a beaucoup d'annonces (1-N non borné). On copie seulement le nom pour l'affichage, le reste est lu à la demande. |
| Annonce → signalements | **Reference** (collection séparée) + compteur `nb_signalements` dans l'annonce | Le nombre de signalements peut croître sans limite (risque de dépasser 16 Mo et documents qui grossissent). Le compteur évite un `count` à chaque affichage. |
| Annonce → décisions de modération | **Reference** | Historique d'audit, consulté rarement, doit rester immuable. |

## 4. Index prévus

| Collection | Index | Utilité |
|---|---|---|
| `annonces` | `{ type: 1, ville: 1, prix: 1 }` | recherche filtrée + calcul des médianes de prix |
| `annonces` | `{ statut: 1, "score.global": 1 }` | file de modération triée par risque |
| `annonces` | texte sur `titre` + `description` | recherche plein texte |
| `annonces` | `{ "vendeur._id": 1 }` | annonces d'un vendeur |
| `annonces` | `{ expire_le: 1 }` | expiration des annonces (tâche horaire de l'API) |
| `annonces` | `{ segment: 1, ville: 1, statut: 1 }` | calcul des médianes de prix pour le scoring |
| `annonces` | `{ description_hash: 1 }` | détection des descriptions dupliquées |
| `annonces` | `{ "contact.telephone": 1 }` | repérer un même numéro utilisé par plusieurs comptes |
| `utilisateurs` | `{ email: 1 }` unique | connexion |
| `utilisateurs` | `{ telephone: 1 }` | repérer plusieurs comptes avec le même numéro |
| `signalements` | `{ annonce_id: 1, auteur_id: 1 }` unique | un utilisateur ne signale qu'une fois la même annonce |
| `decisions_moderation` | `{ annonce_id: 1, cree_le: -1 }` | historique d'une annonce |

## 5. Fonctionnalités MongoDB mises en avant

- **Validation `$jsonSchema`** sur chaque collection (voir `backend/scripts/init_db.py`)
- **Pipelines d'agrégation** : médiane des prix par segment/ville (`$group` + `$median`, MongoDB ≥ 7), dashboard entier en une requête (`$facet`, `$bucket`, `$unwind`, `$switch`, `$regexMatch`)
- **`$lookup`** : la fiche modérateur réunit annonce + vendeur + signalements + historique + autres annonces en une agrégation
- **Index unique** `(annonce_id, auteur_id)` : un utilisateur ne peut signaler deux fois la même annonce (erreur `DuplicateKeyError` → HTTP 409)
- **`bulk_write`** : recalcul des 1 000 scores en un lot
- **Index texte** et **index composés**
- **Change streams** : la file du modérateur se met à jour en temps réel (nécessite un replica set → Atlas)
- **Dénormalisation contrôlée** (nom du vendeur, compteur de signalements)

## 6. Calcul du score (rappel)

```
score_global = 0.35 * score_prix + 0.35 * score_texte + 0.30 * score_vendeur
```

- ≥ 70 → `publiee`
- 40 à 69 → `a_verifier`
- < 40 → `bloquee`
- Règles complémentaires :
  - texte ≤ 20 (arnaque caractérisée) ou prix aberrant + texte douteux → `bloquee`
  - un sous-score < 20 empêche la publication directe → `a_verifier`
  - 2 signalements → `a_verifier`, 5 signalements → `bloquee`

Le **score texte** combine des règles (mots-clés d'arnaque, WhatsApp uniquement, majuscules, description copiée…)
et, s'il a été entraîné, un **modèle TF-IDF + régression logistique** (50/50). Chaque pénalité ajoute une
**raison lisible** dans `score.raisons`.
