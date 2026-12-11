import { createContext, useContext, useEffect, useState } from 'react'
import { api } from './api'

const AuthContext = createContext(null)

function stocker(cle, valeur) {
  try {
    if (valeur === null) localStorage.removeItem(cle)
    else localStorage.setItem(cle, valeur)
  } catch {
    /* stockage indisponible : la session ne survivra pas au rechargement */
  }
}

export function AuthProvider({ children }) {
  const [utilisateur, setUtilisateur] = useState(null)
  const [pret, setPret] = useState(false)

  useEffect(() => {
    let token = null
    try {
      token = localStorage.getItem('token')
    } catch {
      /* ignore */
    }
    if (!token) {
      setPret(true)
      return
    }
    api('/auth/moi')
      .then(setUtilisateur)
      .catch(() => stocker('token', null))
      .finally(() => setPret(true))
  }, [])

  const appliquer = ({ token, utilisateur }) => {
    stocker('token', token)
    setUtilisateur(utilisateur)
    return utilisateur
  }

  const connexion = async (email, mot_de_passe) =>
    appliquer(await api('/auth/connexion', { method: 'POST', body: { email, mot_de_passe } }))

  const inscription = async (donnees) => appliquer(await api('/auth/inscription', { method: 'POST', body: donnees }))

  const deconnexion = () => {
    stocker('token', null)
    setUtilisateur(null)
  }

  const token = () => {
    try {
      return localStorage.getItem('token')
    } catch {
      return null
    }
  }

  return (
    <AuthContext.Provider value={{ utilisateur, pret, connexion, inscription, deconnexion, token }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)
