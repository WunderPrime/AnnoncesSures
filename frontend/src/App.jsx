import { Link, Navigate, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { useAuth } from './auth'
import Accueil from './pages/Accueil'
import AnnonceDetail from './pages/AnnonceDetail'
import Connexion from './pages/Connexion'
import Inscription from './pages/Inscription'
import MesAnnonces from './pages/MesAnnonces'
import Publier from './pages/Publier'
import Moderation from './pages/Moderation'
import ModerationDetail from './pages/ModerationDetail'
import Dashboard from './pages/Dashboard'

function Protege({ roles, children }) {
  const { utilisateur, pret } = useAuth()
  if (!pret) return <p className="info">Chargement…</p>
  if (!utilisateur) return <Navigate to="/connexion" replace />
  if (roles && !roles.includes(utilisateur.role)) return <Navigate to="/" replace />
  return children
}

export default function App() {
  const { utilisateur, deconnexion } = useAuth()
  const navigate = useNavigate()
  const role = utilisateur?.role

  return (
    <>
      <header className="entete">
        <Link to="/" className="logo">
          <span className="logo-marque">◆</span> AnnoncesSûres
        </Link>
        <nav>
          <NavLink to="/" end>Annonces</NavLink>
          {role === 'vendeur' && (
            <>
              <NavLink to="/mes-annonces">Mes annonces</NavLink>
              <NavLink to="/publier" className="btn btn-petit">+ Publier</NavLink>
            </>
          )}
          {role === 'moderateur' && (
            <>
              <NavLink to="/moderation">Modération</NavLink>
              <NavLink to="/dashboard">Dashboard</NavLink>
            </>
          )}
          {utilisateur ? (
            <span className="session">
              <span className="muet">{utilisateur.nom} · {role}</span>
              <button className="lien" onClick={() => { deconnexion(); navigate('/') }}>Déconnexion</button>
            </span>
          ) : (
            <>
              <NavLink to="/connexion">Connexion</NavLink>
              <NavLink to="/inscription">Inscription</NavLink>
            </>
          )}
        </nav>
      </header>

      <main className="contenu">
        <Routes>
          <Route path="/" element={<Accueil />} />
          <Route path="/annonces/:id" element={<AnnonceDetail />} />
          <Route path="/connexion" element={<Connexion />} />
          <Route path="/inscription" element={<Inscription />} />
          <Route path="/mes-annonces" element={<Protege roles={['vendeur']}><MesAnnonces /></Protege>} />
          <Route path="/publier" element={<Protege roles={['vendeur']}><Publier /></Protege>} />
          <Route path="/modifier/:id" element={<Protege roles={['vendeur']}><Publier /></Protege>} />
          <Route path="/moderation" element={<Protege roles={['moderateur']}><Moderation /></Protege>} />
          <Route path="/moderation/:id" element={<Protege roles={['moderateur']}><ModerationDetail /></Protege>} />
          <Route path="/dashboard" element={<Protege roles={['moderateur']}><Dashboard /></Protege>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  )
}
