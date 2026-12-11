import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, formatDate, formatPrix, LIBELLES_MOTIF, LIBELLES_TYPE } from '../api'
import { useAuth } from '../auth'
import { DetailScore, StatutBadge } from '../components/Score'

const LIBELLES_ATTRIBUTS = {
  surface_m2: 'Surface (m²)', pieces: 'Pièces', meuble: 'Meublé', duree_min_mois: 'Durée min. (mois)',
  categorie: 'Catégorie', marque: 'Marque', modele: 'Modèle', annee: 'Année', kilometrage: 'Kilométrage',
  carburant: 'Carburant', etat: 'État', article: 'Article', entreprise: 'Entreprise', poste: 'Poste',
  contrat: 'Contrat', teletravail: 'Télétravail', salaire_affiche: 'Salaire affiché',
}

export function Attributs({ attributs }) {
  const lignes = Object.entries(attributs || {})
  if (!lignes.length) return null
  return (
    <table className="attributs">
      <tbody>
        {lignes.map(([k, v]) => (
          <tr key={k}>
            <th>{LIBELLES_ATTRIBUTS[k] ?? k}</th>
            <td>{typeof v === 'boolean' ? (v ? 'Oui' : 'Non') : String(v)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function AnnonceDetail() {
  const { id } = useParams()
  const { utilisateur } = useAuth()
  const [annonce, setAnnonce] = useState(null)
  const [erreur, setErreur] = useState('')
  const [motif, setMotif] = useState('arnaque_paiement')
  const [commentaire, setCommentaire] = useState('')
  const [message, setMessage] = useState('')
  const [formOuvert, setFormOuvert] = useState(false)

  useEffect(() => {
    api(`/annonces/${id}`).then(setAnnonce).catch((e) => setErreur(e.message))
  }, [id])

  const signaler = async (e) => {
    e.preventDefault()
    try {
      const r = await api(`/annonces/${id}/signalements`, { method: 'POST', body: { motif, commentaire: commentaire || undefined } })
      setMessage(`Merci, votre signalement a été transmis aux modérateurs (${r.nb_signalements} signalement(s) au total).`)
      setFormOuvert(false)
    } catch (err) {
      setMessage(err.message)
    }
  }

  if (erreur) return <p className="erreur">{erreur}</p>
  if (!annonce) return <p className="info">Chargement…</p>

  const estProprio = utilisateur && annonce.vendeur._id === utilisateur._id

  return (
    <div className="detail">
      <div className="detail-principal">
        <Link to="/" className="petit">← Retour aux annonces</Link>
        <div className="carte">
          <div className="annonce-ligne">
            <span className="etiquette">{LIBELLES_TYPE[annonce.type]}</span>
            <StatutBadge statut={annonce.statut} />
          </div>
          <h1>{annonce.titre}</h1>
          <p className="annonce-prix grand">{formatPrix(annonce.prix, annonce.type)}</p>
          <p className="muet">{annonce.ville} · publiée le {formatDate(annonce.cree_le)} par {annonce.vendeur.nom}</p>
          <p className="description">{annonce.description}</p>
          <Attributs attributs={annonce.attributs} />
          {annonce.contact?.telephone && (
            <p><strong>Contact :</strong> {annonce.contact.telephone}{annonce.contact.whatsapp_uniquement && ' (WhatsApp uniquement)'}</p>
          )}
        </div>
      </div>

      <aside className="detail-cote">
        {annonce.statut === 'a_verifier' && (
          <div className="alerte">
            <strong>⚠ Prudence.</strong> Cette annonce est en cours de vérification. Ne versez jamais d'argent avant d'avoir vu le bien ou rencontré l'employeur.
          </div>
        )}
        <DetailScore score={annonce.score} />

        <div className="carte">
          <h3>Signaler cette annonce</h3>
          {!utilisateur && <p className="muet"><Link to="/connexion">Connectez-vous</Link> pour signaler une annonce.</p>}
          {estProprio && <p className="muet">C'est votre annonce.</p>}
          {message && <p className="info">{message}</p>}
          {utilisateur && !estProprio && !formOuvert && (
            <button className="btn btn-danger" onClick={() => setFormOuvert(true)}>Signaler</button>
          )}
          {formOuvert && (
            <form onSubmit={signaler} className="formulaire">
              <label>Motif
                <select value={motif} onChange={(e) => setMotif(e.target.value)}>
                  {Object.entries(LIBELLES_MOTIF).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <label>Commentaire (facultatif)
                <textarea rows="3" maxLength="500" value={commentaire} onChange={(e) => setCommentaire(e.target.value)} />
              </label>
              <div className="actions">
                <button className="btn btn-danger">Envoyer le signalement</button>
                <button type="button" className="btn btn-secondaire" onClick={() => setFormOuvert(false)}>Annuler</button>
              </div>
            </form>
          )}
        </div>
      </aside>
    </div>
  )
}
