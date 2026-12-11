// Toutes les requêtes passent par /api (proxy Vite -> http://localhost:8000)
const BASE = '/api'

function lireToken() {
  try {
    return localStorage.getItem('token')
  } catch {
    return null
  }
}

export async function api(chemin, { method = 'GET', body } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  const token = lireToken()
  if (token) headers.Authorization = `Bearer ${token}`

  let reponse
  try {
    reponse = await fetch(BASE + chemin, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new Error("Impossible de joindre l'API. Vérifiez que uvicorn tourne sur le port 8000.")
  }

  if (reponse.status === 204) return null
  const texte = await reponse.text()
  let data = null
  try {
    data = texte ? JSON.parse(texte) : null
  } catch {
    data = { detail: texte }
  }
  if (!reponse.ok) {
    let message = data?.detail ?? `Erreur ${reponse.status}`
    // Erreurs de validation Pydantic : liste d'objets
    if (Array.isArray(message)) message = message.map((e) => `${e.loc?.slice(-1)[0]} : ${e.msg}`).join(' · ')
    const err = new Error(message)
    err.status = reponse.status
    throw err
  }
  return data
}

export function urlWebSocket(chemin) {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${window.location.host}${BASE}${chemin}`
}

export const formatPrix = (prix, type) =>
  `${Number(prix).toLocaleString('fr-FR')} DH${type === 'location' ? '/mois' : type === 'emploi' ? ' net/mois' : ''}`

export const formatDate = (iso) =>
  iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) : ''

export const LIBELLES_STATUT = {
  publiee: 'Publiée',
  a_verifier: 'À vérifier',
  bloquee: 'Bloquée',
  rejetee: 'Rejetée',
  expiree: 'Expirée',
}

export const LIBELLES_TYPE = { vente: 'Vente', location: 'Location', emploi: 'Emploi' }

export const LIBELLES_MOTIF = {
  arnaque_paiement: 'Arnaque au paiement',
  prix_irrealiste: 'Prix irréaliste',
  annonce_dupliquee: 'Annonce dupliquée',
  fausses_photos: 'Fausses photos',
  contenu_inapproprie: 'Contenu inapproprié',
  autre: 'Autre',
}
