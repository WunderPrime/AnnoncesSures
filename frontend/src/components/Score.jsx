import { LIBELLES_STATUT } from '../api'

export function niveau(score) {
  if (score >= 70) return { classe: 'bon', libelle: 'Fiable', icone: '✓' }
  if (score >= 40) return { classe: 'moyen', libelle: 'À vérifier', icone: '!' }
  return { classe: 'mauvais', libelle: 'Suspect', icone: '✕' }
}

// Badge de fiabilité : icône + libellé + nombre (jamais la couleur seule)
export function ScoreBadge({ score }) {
  if (score === undefined || score === null) return null
  const n = niveau(score)
  return (
    <span className={`badge-score ${n.classe}`} title={`Score de fiabilité : ${score}/100`}>
      <span aria-hidden="true">{n.icone}</span> {n.libelle} · {score}
    </span>
  )
}

export function StatutBadge({ statut }) {
  return <span className={`badge-statut statut-${statut}`}>{LIBELLES_STATUT[statut] ?? statut}</span>
}

function Barre({ libelle, valeur }) {
  const n = niveau(valeur)
  return (
    <div className="barre-ligne">
      <span className="barre-libelle">{libelle}</span>
      <div className="barre-fond" role="meter" aria-valuenow={valeur} aria-valuemin={0} aria-valuemax={100}>
        <div className={`barre-rempli ${n.classe}`} style={{ width: `${Math.max(2, valeur)}%` }} />
      </div>
      <span className="barre-valeur">{valeur}</span>
    </div>
  )
}

export function DetailScore({ score }) {
  if (!score) return null
  return (
    <div className="carte detail-score">
      <div className="detail-score-tete">
        <h3>Score de fiabilité</h3>
        <ScoreBadge score={score.global} />
      </div>
      <Barre libelle="Prix" valeur={score.prix} />
      <Barre libelle="Texte" valeur={score.texte} />
      <Barre libelle="Vendeur" valeur={score.vendeur} />
      {score.raisons?.length > 0 ? (
        <ul className="raisons">
          {score.raisons.map((r, i) => <li key={i}>{r}</li>)}
        </ul>
      ) : (
        <p className="muet">Aucun signal suspect détecté.</p>
      )}
      <p className="petit muet">Méthode : {score.version_modele === 'regles+ml' ? 'règles + modèle IA' : 'règles'}</p>
    </div>
  )
}
