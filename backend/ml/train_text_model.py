"""Entraîne le modèle texte (TF-IDF + régression logistique) qui estime la probabilité
qu'une annonce soit frauduleuse à partir de son titre et de sa description.

Usage (depuis backend/) :
    python -m ml.train_text_model
    python -m ml.train_text_model --kaggle data/fake_job_postings.csv   # + dataset Kaggle (optionnel)
    python -m ml.train_text_model --sans-rescore                         # ne recalcule pas les scores

Données :
  1. Les annonces de MongoDB (champ caché `est_fausse`, créé par scripts/generate_data.py)
  2. Optionnel : le dataset Kaggle "Real or Fake Job Postings" (EMSCAD, ~18 000 offres en anglais),
     à télécharger sur kaggle.com et à placer dans backend/data/fake_job_postings.csv

Sorties :
  models/text_model.joblib   le pipeline scikit-learn (chargé automatiquement par l'API)
  models/test_ids.json       les annonces MongoDB du jeu de test (pour une évaluation honnête)
  models/rapport.txt         métriques (précision, rappel, F1, matrice de confusion)
"""
import argparse
import asyncio
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.config import settings
from app import graph
from app.db import get_db
from app.services.scoring import rescorer_tout, texte_pour_modele

STOPWORDS_FR = (
    "a au aux avec ce ces dans de des du elle en et eux il ils je la le les leur lui ma mais me meme mes moi "
    "mon ne nos notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes toi ton tu un une vos votre "
    "vous c d j l m n s t y est sont ete etre avoir ai as avons avez ont the and of to in for is on with you your"
).split()


def construire_pipeline() -> Pipeline:
    return Pipeline([
        ("tfidf", TfidfVectorizer(
            strip_accents="unicode", lowercase=True, stop_words=STOPWORDS_FR,
            ngram_range=(1, 2), min_df=2, max_df=0.9, sublinear_tf=True, max_features=40000)),
        ("clf", LogisticRegression(max_iter=3000, C=4.0, class_weight="balanced")),
    ])


async def charger_mongo() -> pd.DataFrame:
    docs = await get_db().annonces.find(
        {"est_fausse": {"$exists": True}}, {"titre": 1, "description": 1, "est_fausse": 1}
    ).to_list(None)
    return pd.DataFrame({
        "id": [str(d["_id"]) for d in docs],
        "texte": [texte_pour_modele(d) for d in docs],
        "label": [int(d["est_fausse"]) for d in docs],
        "source": "mongo",
    })


def charger_kaggle(chemin: str) -> pd.DataFrame:
    df = pd.read_csv(chemin)
    colonnes = [c for c in ("title", "company_profile", "description", "requirements") if c in df.columns]
    texte = df[colonnes].fillna("").agg(" . ".join, axis=1)
    return pd.DataFrame({"id": None, "texte": texte, "label": df["fraudulent"].astype(int), "source": "kaggle"})


async def main(kaggle: str | None, rescore: bool):
    df = await charger_mongo()
    if df.empty:
        print("Aucune annonce avec 'est_fausse' : lancez d'abord  python -m scripts.generate_data")
        return
    print(f"MongoDB : {len(df)} annonces ({df.label.sum()} fausses)")
    if kaggle:
        dk = charger_kaggle(kaggle)
        print(f"Kaggle  : {len(dk)} offres ({dk.label.sum()} fausses)")
        df = pd.concat([df, dk], ignore_index=True)

    train, test = train_test_split(df, test_size=0.25, stratify=df.label, random_state=42)
    modele = construire_pipeline().fit(train.texte, train.label)

    proba = modele.predict_proba(test.texte)[:, 1]
    pred = (proba >= 0.5).astype(int)
    cm = confusion_matrix(test.label, pred)
    rapport = (
        f"Jeu d'entraînement : {len(train)}  |  jeu de test : {len(test)}\n\n"
        + classification_report(test.label, pred, target_names=["vraie", "fausse"], digits=3)
        + f"\nROC AUC : {roc_auc_score(test.label, proba):.3f}\n"
        + "\nMatrice de confusion (lignes = réalité, colonnes = prédiction)\n"
        + f"               prédit vraie  prédit fausse\n"
        + f"réel vraie     {cm[0, 0]:>12}  {cm[0, 1]:>13}\n"
        + f"réel fausse    {cm[1, 0]:>12}  {cm[1, 1]:>13}\n"
    )

    # Mots les plus associés à la fraude (utile pour le rapport / la soutenance)
    vocab = np.array(modele.named_steps["tfidf"].get_feature_names_out())
    coefs = modele.named_steps["clf"].coef_[0]
    top = vocab[np.argsort(coefs)[-20:][::-1]]
    rapport += "\nTermes les plus associés aux fausses annonces :\n  " + ", ".join(top) + "\n"
    print("\n" + rapport)

    dossier = Path(settings.model_path).parent
    dossier.mkdir(parents=True, exist_ok=True)
    joblib.dump(modele, settings.model_path)
    (dossier / "rapport.txt").write_text(rapport, encoding="utf-8")
    ids_test = [i for i in test[test.source == "mongo"].id]
    (dossier / "test_ids.json").write_text(json.dumps(ids_test))
    print(f"Modèle enregistré : {settings.model_path}")

    if rescore:
        print("Recalcul des scores avec le modèle...")
        await graph.connecter()
        n = await rescorer_tout(get_db())
        if graph.disponible:
            await graph.synchroniser(get_db())
            await graph.fermer()
        print(f"{n} annonces rescorées. Lancez  python -m scripts.evaluate  pour mesurer le résultat.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kaggle", help="chemin du CSV Kaggle fake_job_postings.csv (optionnel)")
    p.add_argument("--sans-rescore", action="store_true")
    args = p.parse_args()
    asyncio.run(main(args.kaggle, not args.sans_rescore))
