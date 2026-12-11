import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, formatDate, formatPrix, LIBELLES_TYPE } from '../api'
import { ScoreBadge, StatutBadge } from '../components/Score'

export default function MesAnnonces() {
  const [annonces, setAnnonces] = useState(null)
  const [erreur, setErreur] = useState('')

  const charger = () => api('/annonces/mes-annonces').then(setAnnonces).catch((e) => setErreur(e.message))
  useEffect(() => { charger() }, [])

  const supprimer = async (id) => {
    if (!window.confirm('Supprimer cette annonce ?')) return
    try {
      await api(`/annonces/${id}`, { method: 'DELETE' })
      charger()
    } catch (e) {
      setErreur(e.message)
    }
  }

  return (
    <>
      <div className="titre-ligne">
        <h1>Mes annonces</h1>
        <Link className="btn" to="/publier">+ Publier une annonce</Link>
      </div>
      {erreur && <p className="erreur">{erreur}</p>}
      {annonces && annonces.length === 0 && <p className="info">Vous n'avez pas encore d'annonce.</p>}
      {annonces && annonces.length > 0 && (
        <div className="carte tableau-conteneur">
          <table className="tableau">
            <thead>
              <tr><th>Annonce</th><th>Prix</th><th>Statut</th><th>Fiabilité</th><th>Signalements</th><th>Pourquoi</th><th></th></tr>
            </thead>
            <tbody>
              {annonces.map((a) => (
                <tr key={a._id}>
                  <td>
                    <Link to={`/annonces/${a._id}`}>{a.titre}</Link>
                    <div className="petit muet">{LIBELLES_TYPE[a.type]} · {a.ville} · {formatDate(a.cree_le)}</div>
                  </td>
                  <td className="nombre">{formatPrix(a.prix, a.type)}</td>
                  <td><StatutBadge statut={a.statut} /></td>
                  <td><ScoreBadge score={a.score?.global} /></td>
                  <td className="nombre">{a.nb_signalements}</td>
                  <td className="petit">{a.score?.raisons?.slice(0, 2).join(' · ') || '—'}</td>
                  <td className="actions-cellule">
                    {a.statut !== 'rejetee' && <Link className="btn btn-secondaire btn-petit" to={`/modifier/${a._id}`}>Modifier</Link>}
                    <button className="btn btn-danger btn-petit" onClick={() => supprimer(a._id)}>Supprimer</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
