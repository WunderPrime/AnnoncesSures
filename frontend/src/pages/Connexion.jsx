import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'

const DEMOS = [
  ['moderateur@demo.ma', 'moderateur123', 'Modérateur'],
  ['vendeur@demo.ma', 'vendeur123', 'Vendeur'],
  ['utilisateur@demo.ma', 'utilisateur123', 'Utilisateur'],
]

export default function Connexion() {
  const { connexion } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [mdp, setMdp] = useState('')
  const [erreur, setErreur] = useState('')

  const soumettre = async (e, emailForce, mdpForce) => {
    e?.preventDefault()
    setErreur('')
    try {
      const u = await connexion(emailForce ?? email, mdpForce ?? mdp)
      navigate(u.role === 'moderateur' ? '/moderation' : u.role === 'vendeur' ? '/mes-annonces' : '/')
    } catch (err) {
      setErreur(err.message)
    }
  }

  return (
    <div className="carte formulaire-centre">
      <h1>Connexion</h1>
      <form onSubmit={soumettre} className="formulaire">
        <label>Email<input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label>Mot de passe<input type="password" required value={mdp} onChange={(e) => setMdp(e.target.value)} /></label>
        {erreur && <p className="erreur">{erreur}</p>}
        <button className="btn">Se connecter</button>
      </form>
      <p className="petit">Pas de compte ? <Link to="/inscription">Inscription</Link></p>
      <hr />
      <p className="petit muet">Comptes de démonstration :</p>
      <div className="actions">
        {DEMOS.map(([em, pw, nom]) => (
          <button key={em} className="btn btn-secondaire btn-petit" onClick={() => soumettre(null, em, pw)}>{nom}</button>
        ))}
      </div>
    </div>
  )
}
