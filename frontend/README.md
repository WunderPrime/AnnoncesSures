# Frontend — React + Vite

```bash
npm install
npm run dev        # http://localhost:5173
```

L'API doit tourner sur http://localhost:8000 (les appels `/api/...` sont redirigés par le proxy Vite,
voir `vite.config.js`). Pour une autre adresse : `API_URL=http://autre-hote:8000 npm run dev`.

Pages : annonces publiques (`/`), détail + signalement, connexion/inscription, espace vendeur
(`/mes-annonces`, `/publier`), file de modération temps réel (`/moderation`), dashboard (`/dashboard`).
