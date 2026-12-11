import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, formatPrix, LIBELLES_TYPE, urlWebSocket } from '../api'
import { useAuth } from '../auth'
import { ScoreBadge, StatutBadge } from '../components/Score'

export default function Moderation() {
  const { token } = useAuth()
  const [filtre, setFiltre] = useState('')
  const [file, setFile] = useState(null)
  const [erreur, setErreur] = useState('')
  const [direct, setDirect] = useState({ etat: 'connexion', message: '' })
  const [nouveaux, setNouveaux] = useState(new Set())
  const filtreRef = useRef(filtre)
  filtreRef.current = filtre

  const charger = useCallback(() => {
    const q = filtre ? `?statut=${filtre}&limite=100` : '?limite=100'
    return api(`/moderation/file${q}`).then(setFile).catch((e) => setErreur(e.message))
  }, [filtre])

  useEffect(() => { charger() }, [charger])

  // Temps réel : change stream MongoDB -> WebSocket. Repli : rafraîchissement toutes les 20 s.
  useEffect(() => {
    let ws
    let intervalle
    let ferme = false
    const repli = () => {
      if (!intervalle) intervalle = setInterval(() => charger(), 20000)
    }
    try {
      ws = new WebSocket(urlWebSocket(`/moderation/ws?token=${encodeURIComponent(token())}`))
      ws.onmessage = (ev) => {
        const msg = JSON.parse(ev.data)
        if (msg.type === 'connecte') setDirect({ etat: 'actif', message: '' })
        if (msg.type === 'erreur') {
          setDirect({ etat: 'repli', message: msg.message })
          repli()
        }
        if (msg.type === 'annonce') {
          const a = msg.annonce
          if (filtreRef.current && a.statut !== filtreRef.current) return
          setNouveaux((s) => new Set(s).add(a._id))
          setFile((f) => {
            if (!f) return f
            const deja = f.annonces.some((x) => x._id === a._id)
            const annonces = deja ? f.annonces.map((x) => (x._id === a._id ? { ...x, ...a } : x)) : [a, ...f.annonces]
            return { total: deja ? f.total : f.total + 1, annonces }
          })
        }
      }
      ws.onclose = () => {
        if (ferme) return
        setDirect((d) => (d.etat === 'repli' ? d : { etat: 'repli', message: 'Connexion temps réel perdue : rafraîchissement toutes les 20 s.' }))
        repli()
      }
    } catch {
      repli()
    }
    return () => {
      ferme = true
      ws?.close()
      clearInterval(intervalle)
    }
  }, [charger, token])

  return (
    <>
      <div className="titre-ligne">
        <h1>File de modération</h1>
        <span className={`direct direct-${direct.etat}`}>
          {direct.etat === 'actif' ? '● En direct' : direct.etat === 'connexion' ? '○ Connexion…' : '○ Rafraîchissement auto'}
        </span>
      </div>
      {direct.message && <p className="alerte petit">{direct.message}</p>}

      <div className="onglets">
        {[['', 'Toutes'], ['bloquee', 'Bloquées'], ['a_verifier', 'À vérifier']].map(([v, l]) => (
          <button key={v} className={filtre === v ? 'onglet actif' : 'onglet'} onClick={() => setFiltre(v)}>{l}</button>
        ))}
        <button className="lien" onClick={() => { setNouveaux(new Set()); charger() }}>↻ Actualiser</button>
      </div>

      {erreur && <p className="erreur">{erreur}</p>}
      {file && (
        <>
          <p className="muet">{file.total} annonce(s) à traiter — les plus risquées en premier</p>
          <div className="carte tableau-conteneur">
            <table className="tableau">
              <thead>
                <tr><th>Annonce</th><th>Prix</th><th>Statut</th><th>Score</th><th>Signal.</th><th>Raisons principales</th></tr>
              </thead>
              <tbody>
                {file.annonces.map((a) => (
                  <tr key={a._id} className={nouveaux.has(a._id) ? 'ligne-nouvelle' : ''}>
                    <td>
                      {nouveaux.has(a._id) && <span className="pastille">nouveau</span>}
                      <Link to={`/moderation/${a._id}`}>{a.titre}</Link>
                      <div className="petit muet">{LIBELLES_TYPE[a.type]} · {a.ville} · {a.vendeur?.nom}</div>
                    </td>
                    <td className="nombre">{formatPrix(a.prix, a.type)}</td>
                    <td><StatutBadge statut={a.statut} /></td>
                    <td><ScoreBadge score={a.score?.global} /></td>
                    <td className="nombre">{a.nb_signalements}</td>
                    <td className="petit">{a.score?.raisons?.slice(0, 2).join(' · ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  )
}
