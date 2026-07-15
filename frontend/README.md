# Social Media Intelligence Dashboard

React dashboard for the FastAPI backend.

## Run

Start FastAPI first:

```powershell
python -m uvicorn backend.main:app --reload
```

Then start the frontend:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open:

```text
http://127.0.0.1:5173
```

The Vite dev server proxies `/api/*` and `/health` to `http://127.0.0.1:8000`.
