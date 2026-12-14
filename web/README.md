# ShieldLab web

The public website: a Next.js static site with a live barrier calculator and a 3D room.

The physics is not re-implemented. `scripts/build-engine.mjs` packs the repository's own
`shieldlab` package (analytical path) with `web/engine/shieldlab_web.py`, and the
browser runs it in [Pyodide](https://pyodide.org) inside a Web Worker. No backend.

```bash
cd web
npm ci
npm run dev      # http://localhost:3000
npm run build    # static export to web/out
```

- Translations come from the app: run `python tools/export_web_i18n.py` after changing
  `ui/i18n.py` or `ui/home.py` (a test fails if they drift).
- Web-only strings live in `src/i18n/web.ts`.
- Deployed on Vercel from the repository root (`vercel.json`).
