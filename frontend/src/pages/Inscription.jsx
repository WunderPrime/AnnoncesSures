import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { VILLES } from './Publier'

export default function Inscription() {
  const { inscription } = useAuth()
  const navigate = useNavigate()
  const [f, setF] = useState({ nom: '', email: '', mot_de_passe: '', telephone: '', ville: '', role: 'utilisateur' })
  const [erreur, setErreur] = useState('')
  const changer = (e) => setF({ ...f, [e.target.name]: e.target.value })

  const soumettre = async (e) => {
    e.preventDefault()
    setErreur('')
    const donnees = { ...f }
    if (!donnees.telephone) delete donnees.telephone
    if (!donnees.ville) delete donnees.ville
    try {
      const u = await inscription(donnees)
      navigate(u.role === 'vendeur' ? '/publier' : '/')
    } catch (err) {
      setErreur(err.message)
    }
  }

  return (
    <div className="carte formulaire-centre">
      <h1>Inscription</h1>
      <form onSubmit={soumettre} className="formulaire">
        <label>Nom complet<input name="nom" required minLength="2" value={f.nom} onChange={changer} /></label>
        <label>Email<input name="email" type="email" required value={f.email} onChange={changer} /></label>
        <label>Mot de passe (6 caractères min.)<input name="mot_de_passe" type="password" required minLength="6" value={f.mot_de_passe} onChange={changer} /></label>
        <label>Téléphone (facultatif)<input name="telephone" placeholder="+2126…" value={f.telephone} onChange={changer} /></label>
        <label>Ville (facultatif)
          <select name="ville" value={f.ville} onChange={changer}>
            <option value="">—</option>
            {VILLES.map((v) => <option key={v}>{v}</option>)}
          </select>
        </label>
        <label>Je veux
          <select name="role" value={f.role} onChange={changer}>
            <option value="utilisateur">consulter et signaler des annonces</option>
            <option value="vendeur">publier des annonces</option>
          </select>
        </label>
        {erreur && <p className="erreur">{erreur}</p>}
        <button className="btn">Créer mon compte</button>
      </form>
    </div>
  )
}
