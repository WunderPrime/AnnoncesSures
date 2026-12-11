import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, formatDate, formatPrix, LIBELLES_MOTIF, LIBELLES_TYPE } from '../api'
import { DetailScore, ScoreBadge, StatutBadge } from '../components/Score'
import { Attributs } from './AnnonceDetail'

export default function ModerationDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [a, setA] = useState(null)
  const [erreur, setErreur] = useState('')
  const [justification, setJustification] = useState('')
  const [bannir, setBannir] = useState(false)
  const [envoi, setEnvoi] = useState(false)
  const [reseau, setReseau] = useState(null)

  useEffect(() => {
    api(`/moderation/annonces/${id}`)
      .then((doc) => {
        setA(doc)
        return api(`/moderation/vendeurs/${doc.vendeur._id}/reseau`).then(setReseau).catch(() => setReseau({ disponible: false, liens: [] }))
      })
      .catch((e) => setErreur(e.message))
  }, [id])

  const decider = async (decision) => {
    if (justification.trim().length < 3) {
      setErreur('Indiquez une justification (3 caractères minimum).')
      return
    }
    if (bannir && !window.confirm('Bannir ce vendeur bloquera toutes ses annonces. Continuer ?')) return
    setEnvoi(true)
    try {
      const r = await api(`/moderation/annonces/${id}/decision`, {
        method: 'POST', body: { decision, justification, bannir_vendeur: bannir },
      })
      if (r.annonces_reevaluees_du_reseau) {
        window.alert(`Vendeur banni. ${r.annonces_reevaluees_du_reseau} annonce(s) de comptes reliés ont été réévaluées grâce au graphe Neo4j.`)
      }
      navigate('/moderation')
    } catch (e) {
      setErreur(e.message)
      setEnvoi(false)
    }
  }

  if (!a) return erreur ? <p className="erreur">{erreur}</p> : <p className="info">Chargement…</p>
  const v = a.vendeur_complet || {}
  const p = v.profil_confiance || {}

  return (
    <div className="detail">
      <div className="detail-principal">
        <Link to="/moderation" className="petit">← Retour à la file</Link>
        <div className="carte">
          <div className="annonce-ligne">
            <span className="etiquette">{LIBELLES_TYPE[a.type]}</span>
            <StatutBadge statut={a.statut} />
          </div>
          <h1>{a.titre}</h1>
          <p className="annonce-prix grand">{formatPrix(a.prix, a.type)}</p>
          <p className="muet">{a.ville} · {formatDate(a.cree_le)} · contact {a.contact?.telephone || '—'}{a.contact?.whatsapp_uniquement && ' (WhatsApp uniquement)'}</p>
          <p className="description">{a.description}</p>
          <Attributs attributs={a.attributs} />
        </div>

        <div className="carte">
          <h3>Signalements ({a.signalements.length})</h3>
          {a.signalements.length === 0 ? <p className="muet">Aucun signalement.</p> : (
            <ul className="liste-simple">
              {a.signalements.map((s) => (
                <li key={s._id}>
                  <strong>{LIBELLES_MOTIF[s.motif]}</strong> <span className="muet petit">· {formatDate(s.cree_le)}{s.traite ? ' · traité' : ''}</span>
                  {s.commentaire && <div className="petit">« {s.commentaire} »</div>}
                </li>
              ))}
            </ul>
          )}
        </div>

        {a.historique.length > 0 && (
          <div className="carte">
            <h3>Historique des décisions</h3>
            <ul className="liste-simple">
              {a.historique.map((h) => (
                <li key={h._id}><strong>{h.decision}</strong> · {formatDate(h.cree_le)} · {h.justification}{h.bannir_vendeur && ' · vendeur banni'}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <aside className="detail-cote">
        <div className="carte decision">
          <h3>Décision</h3>
          <label>Justification
            <textarea rows="3" value={justification} onChange={(e) => setJustification(e.target.value)}
              placeholder="ex. Demande d'avance par Western Union, prix 70 % sous le marché" />
          </label>
          <label className="case"><input type="checkbox" checked={bannir} onChange={(e) => setBannir(e.target.checked)} /> Bannir le vendeur</label>
          {erreur && <p className="erreur">{erreur}</p>}
          <div className="actions">
            <button className="btn btn-succes" disabled={envoi} onClick={() => decider('valider')}>✓ Valider</button>
            <button className="btn btn-danger" disabled={envoi} onClick={() => decider('rejeter')}>✕ Rejeter</button>
          </div>
        </div>

        <DetailScore score={a.score} />

        <div className="carte">
          <h3>Réseau du vendeur <span className="petit muet">(Neo4j)</span></h3>
          {!reseau && <p className="muet">Chargement…</p>}
          {reseau && !reseau.disponible && <p className="muet">Neo4j n’est pas démarré : le réseau n’est pas disponible.</p>}
          {reseau && reseau.disponible && reseau.liens.length === 0 && <p className="muet">Aucun compte relié.</p>}
          {reseau && reseau.liens.length > 0 && (
            <>
              <p className="petit">
                {reseau.liens.length} compte(s) relié(s), dont <b>{reseau.liens.filter((l) => l.banni).length} banni(s)</b>.
              </p>
              <ul className="liste-simple">
                {reseau.liens.slice(0, 12).map((l, i) => (
                  <li key={i}>
                    <b>{l.nom}</b> {l.banni && <span className="badge-statut statut-rejetee">Banni</span>}
                    <div className="petit muet">
                      {l.niveau === 1 ? 'Lien direct' : 'Lien indirect'} · {l.via} · {l.via.startsWith('desc') ? `${l.valeur.slice(0, 10)}…` : l.valeur}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>

        <div className="carte">
          <h3>Vendeur : {v.nom}</h3>
          <table className="attributs">
            <tbody>
              <tr><th>Email</th><td>{v.email} {p.email_verifie ? '✓' : '(non vérifié)'}</td></tr>
              <tr><th>Téléphone</th><td>{v.telephone || '—'} {p.telephone_verifie ? '✓' : '(non vérifié)'}</td></tr>
              <tr><th>Inscrit le</th><td>{formatDate(p.date_inscription)}</td></tr>
              <tr><th>Annonces publiées</th><td>{p.nb_annonces_publiees}</td></tr>
              <tr><th>Annonces rejetées</th><td>{p.nb_annonces_rejetees}</td></tr>
              <tr><th>Signalements reçus</th><td>{p.nb_signalements_recus}</td></tr>
              <tr><th>Banni</th><td>{p.banni ? 'Oui' : 'Non'}</td></tr>
            </tbody>
          </table>
          {a.autres_annonces.length > 0 && (
            <>
              <h4>Autres annonces du vendeur</h4>
              <ul className="liste-simple">
                {a.autres_annonces.map((x) => (
                  <li key={x._id}>
                    <Link to={`/moderation/${x._id}`}>{x.titre}</Link> <StatutBadge statut={x.statut} /> <ScoreBadge score={x.score?.global} />
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </aside>
    </div>
  )
}
