import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, LIBELLES_MOTIF, LIBELLES_STATUT, LIBELLES_TYPE } from '../api'

// Une seule couleur de série (identité) ; les couleurs de statut sont réservées aux statuts
const SERIE = '#2a78d6'
const STATUT_COULEUR = { publiee: '#0ca30c', a_verifier: '#fab219', bloquee: '#d03b3b', rejetee: '#8a2424', expiree: '#9a9893' }
const AXE = { fontSize: 12, fill: '#52514e' }
const GRILLE = '#e6e5e0'

function Tuile({ libelle, valeur, detail }) {
  return (
    <div className="carte tuile">
      <div className="tuile-libelle">{libelle}</div>
      <div className="tuile-valeur">{valeur}</div>
      {detail && <div className="petit muet">{detail}</div>}
    </div>
  )
}

function Graphique({ titre, sousTitre, hauteur = 260, children }) {
  return (
    <div className="carte graphique">
      <h3>{titre}</h3>
      {sousTitre && <p className="petit muet">{sousTitre}</p>}
      <ResponsiveContainer width="100%" height={hauteur}>{children}</ResponsiveContainer>
    </div>
  )
}

export default function Dashboard() {
  const [s, setS] = useState(null)
  const [reseaux, setReseaux] = useState(null)
  const [erreur, setErreur] = useState('')

  useEffect(() => {
    api('/stats/resume').then(setS).catch((e) => setErreur(e.message))
    api('/stats/reseaux').then(setReseaux).catch(() => setReseaux({ disponible: false, reseaux: [] }))
  }, [])

  if (erreur) return <p className="erreur">{erreur}</p>
  if (!s) return <p className="info">Chargement…</p>

  const n = (statut) => s.par_statut.find((x) => x._id === statut)?.n ?? 0
  const suspectes = n('a_verifier') + n('bloquee') + n('rejetee')
  const parStatut = s.par_statut.map((x) => ({ statut: x._id, nom: LIBELLES_STATUT[x._id] ?? x._id, n: x.n }))
  const distribution = s.distribution_scores.map((b) => {
    const bornes = { 0: '0–19', 20: '20–39', 40: '40–59', 60: '60–69', 70: '70–79', 80: '80–89', 90: '90–100' }
    return { tranche: bornes[b._id] ?? String(b._id), n: b.n }
  })
  const villes = s.villes_a_risque.map((v) => ({ ville: v._id, taux: Math.round(v.taux_suspectes * 100), n: v.n }))
  const raisons = s.raisons_frequentes.map((r) => ({ raison: r._id, n: r.n }))
  const motifs = s.motifs_signalement.map((m) => ({ motif: LIBELLES_MOTIF[m._id] ?? m._id, n: m.n }))
  const parType = s.par_type.map((t) => ({ type: LIBELLES_TYPE[t._id] ?? t._id, taux: Math.round((t.suspectes / t.n) * 100), n: t.n }))
  const vendeurs = s.utilisateurs.find((u) => u._id === 'vendeur')

  return (
    <>
      <h1>Tableau de bord</h1>
      <p className="muet">Calculé en direct par des agrégations MongoDB ($facet, $group, $bucket, $unwind).</p>

      <div className="tuiles">
        <Tuile libelle="Annonces" valeur={s.total.toLocaleString('fr-FR')} />
        <Tuile libelle="Suspectes" valeur={`${Math.round((suspectes / Math.max(1, s.total)) * 100)} %`} detail={`${suspectes} à vérifier, bloquées ou rejetées`} />
        <Tuile libelle="Bloquées" valeur={n('bloquee')} detail="en attente d'un modérateur" />
        <Tuile libelle="Décisions prises" valeur={s.decisions.reduce((t, d) => t + d.n, 0)} detail={s.decisions.map((d) => `${d.n} ${d._id}`).join(' · ') || '—'} />
        <Tuile libelle="Vendeurs bannis" valeur={vendeurs?.bannis ?? 0} detail={`sur ${vendeurs?.n ?? 0} vendeurs`} />
      </div>

      <div className="graphiques">
        <Graphique titre="Annonces par statut">
          <BarChart data={parStatut} margin={{ top: 20, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke={GRILLE} />
            <XAxis dataKey="nom" tick={AXE} axisLine={false} tickLine={false} />
            <YAxis tick={AXE} axisLine={false} tickLine={false} width={40} />
            <Tooltip cursor={{ fill: '#00000008' }} />
            <Bar isAnimationActive={false} dataKey="n" name="Annonces" radius={[4, 4, 0, 0]} maxBarSize={48}>
              {parStatut.map((x) => <Cell key={x.statut} fill={STATUT_COULEUR[x.statut] ?? SERIE} />)}
              <LabelList dataKey="n" position="top" style={{ fontSize: 12, fill: '#0b0b0b' }} />
            </Bar>
          </BarChart>
        </Graphique>

        <Graphique titre="Distribution des scores de fiabilité" sousTitre="Seuils : < 40 bloquée · 40–69 à vérifier · ≥ 70 publiée">
          <BarChart data={distribution} margin={{ top: 20, right: 8, left: 0, bottom: 0 }} barCategoryGap={2}>
            <CartesianGrid vertical={false} stroke={GRILLE} />
            <XAxis dataKey="tranche" tick={AXE} axisLine={false} tickLine={false} />
            <YAxis tick={AXE} axisLine={false} tickLine={false} width={40} />
            <Tooltip cursor={{ fill: '#00000008' }} />
            <Bar isAnimationActive={false} dataKey="n" name="Annonces" fill={SERIE} radius={[4, 4, 0, 0]} />
          </BarChart>
        </Graphique>

        <Graphique titre="Villes les plus touchées" sousTitre="Part des annonces suspectes (%)" hauteur={300}>
          <BarChart data={villes} layout="vertical" margin={{ top: 0, right: 36, left: 10, bottom: 0 }}>
            <CartesianGrid horizontal={false} stroke={GRILLE} />
            <XAxis type="number" tick={AXE} axisLine={false} tickLine={false} unit=" %" />
            <YAxis type="category" dataKey="ville" tick={AXE} axisLine={false} tickLine={false} width={80} />
            <Tooltip cursor={{ fill: '#00000008' }} formatter={(v) => [`${v} %`, 'Suspectes']} />
            <Bar isAnimationActive={false} dataKey="taux" fill={SERIE} radius={[0, 4, 4, 0]} maxBarSize={22}>
              <LabelList dataKey="taux" position="right" formatter={(v) => `${v} %`} style={{ fontSize: 12, fill: '#0b0b0b' }} />
            </Bar>
          </BarChart>
        </Graphique>

        <Graphique titre="Part d'annonces suspectes par type" hauteur={300}>
          <BarChart data={parType} margin={{ top: 20, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke={GRILLE} />
            <XAxis dataKey="type" tick={AXE} axisLine={false} tickLine={false} />
            <YAxis tick={AXE} axisLine={false} tickLine={false} width={40} unit=" %" />
            <Tooltip cursor={{ fill: '#00000008' }} formatter={(v) => [`${v} %`, 'Suspectes']} />
            <Bar isAnimationActive={false} dataKey="taux" fill={SERIE} radius={[4, 4, 0, 0]} maxBarSize={64}>
              <LabelList dataKey="taux" position="top" formatter={(v) => `${v} %`} style={{ fontSize: 12, fill: '#0b0b0b' }} />
            </Bar>
          </BarChart>
        </Graphique>

        <Graphique titre="Signaux de fraude les plus fréquents" hauteur={Math.max(220, raisons.length * 34)} large>
          <BarChart data={raisons} layout="vertical" margin={{ top: 0, right: 36, left: 10, bottom: 0 }}>
            <CartesianGrid horizontal={false} stroke={GRILLE} />
            <XAxis type="number" tick={AXE} axisLine={false} tickLine={false} />
            <YAxis type="category" dataKey="raison" tick={{ ...AXE, fontSize: 11 }} axisLine={false} tickLine={false} width={260} />
            <Tooltip cursor={{ fill: '#00000008' }} />
            <Bar isAnimationActive={false} dataKey="n" name="Annonces" fill={SERIE} radius={[0, 4, 4, 0]} maxBarSize={20}>
              <LabelList dataKey="n" position="right" style={{ fontSize: 12, fill: '#0b0b0b' }} />
            </Bar>
          </BarChart>
        </Graphique>

        <Graphique titre="Motifs de signalement" hauteur={260}>
          <BarChart data={motifs} layout="vertical" margin={{ top: 0, right: 36, left: 10, bottom: 0 }}>
            <CartesianGrid horizontal={false} stroke={GRILLE} />
            <XAxis type="number" tick={AXE} axisLine={false} tickLine={false} />
            <YAxis type="category" dataKey="motif" tick={AXE} axisLine={false} tickLine={false} width={150} />
            <Tooltip cursor={{ fill: '#00000008' }} />
            <Bar isAnimationActive={false} dataKey="n" name="Signalements" fill={SERIE} radius={[0, 4, 4, 0]} maxBarSize={20}>
              <LabelList dataKey="n" position="right" style={{ fontSize: 12, fill: '#0b0b0b' }} />
            </Bar>
          </BarChart>
        </Graphique>
      </div>

      <div className="carte tableau-conteneur">
        <div style={{ padding: '1.1rem 1.2rem 0.4rem' }}>
          <h3>Réseaux de faux comptes <span className="petit muet">(Neo4j)</span></h3>
          <p className="petit muet">Numéros de téléphone partagés par au moins 3 comptes vendeurs.</p>
        </div>
        {reseaux && !reseaux.disponible && <p className="muet" style={{ padding: '0 1.2rem 1rem' }}>Neo4j n’est pas démarré.</p>}
        {reseaux && reseaux.disponible && (
          <table className="tableau">
            <thead><tr><th>Téléphone</th><th>Comptes</th><th>Bannis</th><th>Exemples de comptes</th></tr></thead>
            <tbody>
              {reseaux.reseaux.map((r) => (
                <tr key={r.telephone}>
                  <td className="nombre">{r.telephone}</td>
                  <td className="nombre">{r.nb_comptes}</td>
                  <td className="nombre">{Math.round(r.nb_bannis)}</td>
                  <td className="petit">{r.comptes.join(', ')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}
