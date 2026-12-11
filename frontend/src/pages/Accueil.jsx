import { useEffect, useState } from 'react'
import { api } from '../api'
import AnnonceCarte from '../components/AnnonceCarte'

const FILTRES_VIDES = { type: '', ville: '', prix_min: '', prix_max: '', q: '', tri: 'recent' }
const LIMITE = 24

export default function Accueil() {
  const [filtres, setFiltres] = useState(FILTRES_VIDES)
  const [appliques, setAppliques] = useState(FILTRES_VIDES)
  const [page, setPage] = useState(1)
  const [villes, setVilles] = useState([])
  const [resultat, setResultat] = useState(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    api('/annonces/villes').then(setVilles).catch(() => {})
  }, [])

  useEffect(() => {
    const params = new URLSearchParams({ page, limite: LIMITE })
    Object.entries(appliques).forEach(([k, v]) => v !== '' && params.set(k, v))
    setErreur('')
    api(`/annonces?${params}`).then(setResultat).catch((e) => setErreur(e.message))
  }, [appliques, page])

  const changer = (e) => setFiltres({ ...filtres, [e.target.name]: e.target.value })
  const rechercher = (e) => {
    e.preventDefault()
    setPage(1)
    setAppliques(filtres)
  }
  const pages = resultat ? Math.max(1, Math.ceil(resultat.total / LIMITE)) : 1

  return (
    <>
      <section className="hero">
        <h1>Des annonces vérifiées, des arnaques écartées</h1>
        <p className="muet">Chaque annonce reçoit un score de fiabilité calculé à partir de son texte, de son prix et du profil du vendeur.</p>
      </section>

      <form className="filtres carte" onSubmit={rechercher}>
        <input name="q" placeholder="Rechercher (ex. appartement meublé, iPhone…)" value={filtres.q} onChange={changer} className="champ-large" />
        <select name="type" value={filtres.type} onChange={changer}>
          <option value="">Tous les types</option>
          <option value="vente">Vente</option>
          <option value="location">Location</option>
          <option value="emploi">Emploi</option>
        </select>
        <select name="ville" value={filtres.ville} onChange={changer}>
          <option value="">Toutes les villes</option>
          {villes.map((v) => <option key={v}>{v}</option>)}
        </select>
        <input name="prix_min" type="number" min="0" placeholder="Prix min" value={filtres.prix_min} onChange={changer} />
        <input name="prix_max" type="number" min="0" placeholder="Prix max" value={filtres.prix_max} onChange={changer} />
        <select name="tri" value={filtres.tri} onChange={changer} disabled={!!filtres.q}>
          <option value="recent">Plus récentes</option>
          <option value="prix_asc">Prix croissant</option>
          <option value="prix_desc">Prix décroissant</option>
          <option value="fiabilite">Plus fiables</option>
        </select>
        <button className="btn">Rechercher</button>
        <button type="button" className="btn btn-secondaire" onClick={() => { setFiltres(FILTRES_VIDES); setAppliques(FILTRES_VIDES); setPage(1) }}>
          Réinitialiser
        </button>
      </form>

      {erreur && <p className="erreur">{erreur}</p>}
      {resultat && (
        <>
          <p className="muet">{resultat.total} annonce(s)</p>
          <div className="grille">
            {resultat.annonces.map((a) => <AnnonceCarte key={a._id} annonce={a} />)}
          </div>
          {resultat.total === 0 && <p className="info">Aucune annonce ne correspond à ces critères.</p>}
          {pages > 1 && (
            <div className="pagination">
              <button className="btn btn-secondaire" disabled={page <= 1} onClick={() => setPage(page - 1)}>← Précédent</button>
              <span>Page {page} / {pages}</span>
              <button className="btn btn-secondaire" disabled={page >= pages} onClick={() => setPage(page + 1)}>Suivant →</button>
            </div>
          )}
        </>
      )}
    </>
  )
}
