import { Link } from 'react-router-dom'
import { formatDate, formatPrix, LIBELLES_TYPE } from '../api'
import { ScoreBadge } from './Score'

const ICONES = { vente: '🏷️', location: '🏠', emploi: '💼' }

export default function AnnonceCarte({ annonce }) {
  return (
    <Link to={`/annonces/${annonce._id}`} className="carte annonce-carte">
      <div className={`vignette vignette-${annonce.type}`} aria-hidden="true">{ICONES[annonce.type]}</div>
      <div className="annonce-corps">
        <div className="annonce-ligne">
          <span className="etiquette">{LIBELLES_TYPE[annonce.type]}</span>
          <ScoreBadge score={annonce.score?.global} />
        </div>
        <h3 className="annonce-titre">{annonce.titre}</h3>
        <p className="annonce-prix">{formatPrix(annonce.prix, annonce.type)}</p>
        <p className="petit muet">{annonce.ville} · {formatDate(annonce.cree_le)}</p>
      </div>
    </Link>
  )
}
