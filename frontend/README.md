# Frontend

Next.js 16 / React / Tailwind UI for the baby name finder. It streams results from the FastAPI backend through
the route handlers in `src/app/api/`. See the [top-level README](../README.md) for what the app does and how to run
the whole stack.

```bash
npm install
npm run dev                      # http://localhost:3000, expects the backend at API_URL
npx tsc --noEmit && npx eslint . # type check and lint
```
