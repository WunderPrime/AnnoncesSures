import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { DetailScore, StatutBadge } from '../components/Score'

export const VILLES = ['Agadir', 'Casablanca', 'Fès', 'Kénitra', 'Marrakech', 'Meknès', 'Oujda', 'Rabat', 'Tanger', 'Tétouan']

// Champs spécifiques à chaque type (stockés dans le sous-document `attributs`)
const CHAMPS = {
  location: [
    { nom: 'pieces', libelle: 'Nombre de pièces', type: 'number' },
    { nom: 'surface_m2', libelle: 'Surface (m²)', type: 'number' },
    { nom: 'meuble', libelle: 'Meublé', type: 'checkbox' },
  ],
  vente: [
    { nom: 'categorie', libelle: 'Catégorie', type: 'select',
      options: ['voiture', 'telephone', 'ordinateur', 'meuble', 'electromenager', 'autre'] },
    { nom: 'marque', libelle: 'Marque (voiture, téléphone, ordinateur)', type: 'text' },
    { nom: 'article', libelle: 'Article (meuble, électroménager)', type: 'text' },
    { nom: 'etat', libelle: 'État', type: 'select', options: ['comme neuf', 'très bon état', 'bon état', 'état correct'] },
  ],
  emploi: [
    { nom: 'entreprise', libelle: 'Entreprise', type: 'text' },
    { nom: 'poste', libelle: 'Poste', type: 'text' },
    { nom: 'contrat', libelle: 'Contrat', type: 'select', options: ['CDI', 'CDD', 'Freelance', 'Stage'] },
    { nom: 'teletravail', libelle: 'Télétravail possible', type: 'checkbox' },
  ],
}

const VIDE = { type: 'location', titre: '', description: '', prix: '', ville: 'Rabat', attributs: {}, telephone: '', whatsapp: false }

export default function Publier() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [f, setF] = useState(VIDE)
  const [resultat, setResultat] = useState(null)
  const [erreur, setErreur] = useState('')
  const [envoi, setEnvoi] = useState(false)

  useEffect(() => {
    if (!id) return
    api(`/annonces/${id}`)
      .then((a) => setF({
        type: a.type, titre: a.titre, description: a.description, prix: a.prix, ville: a.ville,
        attributs: a.attributs || {}, telephone: a.contact?.telephone || '', whatsapp: !!a.contact?.whatsapp_uniquement,
      }))
      .catch((e) => setErreur(e.message))
  }, [id])

  const changer = (e) => setF({ ...f, [e.target.name]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const changerAttribut = (champ, e) => {
    let v = champ.type === 'checkbox' ? e.target.checked : e.target.value
    if (champ.type === 'number') v = v === '' ? undefined : Number(v)
    const attributs = { ...f.attributs, [champ.nom]: v }
    if (v === undefined || v === '') delete attributs[champ.nom]
    setF({ ...f, attributs })
  }

  const soumettre = async (e) => {
    e.preventDefault()
    setErreur('')
    setEnvoi(true)
    const corps = {
      titre: f.titre,
      description: f.description,
      prix: Number(f.prix),
      ville: f.ville,
      attributs: f.attributs,
      contact: { telephone: f.telephone || null, whatsapp_uniquement: f.whatsapp },
    }
    try {
      const a = id
        ? await api(`/annonces/${id}`, { method: 'PUT', body: corps })
        : await api('/annonces', { method: 'POST', body: { ...corps, type: f.type } })
      setResultat(a)
    } catch (err) {
      setErreur(err.message)
    } finally {
      setEnvoi(false)
    }
  }

  if (resultat) {
    return (
      <div className="formulaire-centre">
        <div className="carte">
          <h1>{id ? 'Annonce modifiée' : 'Annonce envoyée'}</h1>
          <p>Statut : <StatutBadge statut={resultat.statut} /></p>
          {resultat.statut === 'publiee' && <p>Votre annonce est en ligne.</p>}
          {resultat.statut === 'a_verifier' && <p>Votre annonce est visible avec la mention « à vérifier » et sera relue par un modérateur.</p>}
          {resultat.statut === 'bloquee' && <p>Votre annonce présente trop de signaux suspects : elle reste invisible jusqu'à la décision d'un modérateur.</p>}
        </div>
        <DetailScore score={resultat.score} />
        <div className="actions">
          <Link className="btn" to="/mes-annonces">Mes annonces</Link>
          <button className="btn btn-secondaire" onClick={() => { setResultat(null); setF(VIDE); navigate('/publier') }}>Publier une autre annonce</button>
        </div>
      </div>
    )
  }

  return (
    <div className="carte formulaire-centre large">
      <h1>{id ? "Modifier l'annonce" : 'Publier une annonce'}</h1>
      <form onSubmit={soumettre} className="formulaire">
        <div className="deux-colonnes">
          <label>Type
            <select name="type" value={f.type} disabled={!!id}
              onChange={(e) => setF({ ...f, type: e.target.value, attributs: {} })}>
              <option value="location">Location</option>
              <option value="vente">Vente</option>
              <option value="emploi">Emploi</option>
            </select>
          </label>
          <label>Ville
            <select name="ville" value={f.ville} onChange={changer}>
              {VILLES.map((v) => <option key={v}>{v}</option>)}
            </select>
          </label>
        </div>
        <label>Titre<input name="titre" required minLength="5" maxLength="150" value={f.titre} onChange={changer} /></label>
        <label>Description (20 caractères min.)
          <textarea name="description" required minLength="20" rows="6" value={f.description} onChange={changer} />
        </label>
        <label>{f.type === 'emploi' ? 'Salaire mensuel net (DH)' : f.type === 'location' ? 'Loyer mensuel (DH)' : 'Prix (DH)'}
          <input name="prix" type="number" min="0" required value={f.prix} onChange={changer} />
        </label>

        <fieldset>
          <legend>Détails ({f.type})</legend>
          <div className="deux-colonnes">
            {CHAMPS[f.type].map((c) => (
              <label key={c.nom} className={c.type === 'checkbox' ? 'case' : ''}>
                {c.type === 'checkbox' && (
                  <input type="checkbox" checked={!!f.attributs[c.nom]} onChange={(e) => changerAttribut(c, e)} />
                )}
                {c.libelle}
                {c.type === 'select' && (
                  <select value={f.attributs[c.nom] ?? ''} onChange={(e) => changerAttribut(c, e)}>
                    <option value="">—</option>
                    {c.options.map((o) => <option key={o}>{o}</option>)}
                  </select>
                )}
                {(c.type === 'text' || c.type === 'number') && (
                  <input type={c.type} min="0" value={f.attributs[c.nom] ?? ''} onChange={(e) => changerAttribut(c, e)} />
                )}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="deux-colonnes">
          <label>Téléphone de contact (sinon celui du compte)<input name="telephone" value={f.telephone} onChange={changer} /></label>
          <label className="case"><input type="checkbox" name="whatsapp" checked={f.whatsapp} onChange={changer} /> Contact uniquement par WhatsApp</label>
        </div>

        {erreur && <p className="erreur">{erreur}</p>}
        <button className="btn" disabled={envoi}>{envoi ? 'Analyse en cours…' : id ? 'Enregistrer' : 'Publier'}</button>
      </form>
    </div>
  )
}
