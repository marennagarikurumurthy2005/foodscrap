# Recipe Extractor & Meal Planner

This project contains:

- `backend/recipe`: Django API for scraping recipe blog URLs, structuring recipe data, saving history, and generating meal plans.
- `frontend/recipe`: React + Vite UI with two tabs:
  - `Extract Recipe`
  - `Saved Recipes`

## Features

- Accepts a recipe blog URL and scrapes HTML with BeautifulSoup
- Uses LangChain prompt templates for:
  - recipe extraction
  - nutrition estimation
  - substitution/shopping-list generation
  - meal planning
- Falls back to schema.org JSON-LD extraction and deterministic heuristics when no LLM key is configured
- Stores results in Django models and supports PostgreSQL via `DATABASE_URL`
- Shows saved recipe history and a reusable details modal
- Lets users select 3 to 5 saved recipes and generate a combined shopping list

## Architecture

- Django serves the API and the production React build from the same process.
- PostgreSQL is supported through `DATABASE_URL`.
- WhiteNoise serves compiled frontend assets in production.
- The app exposes `GET /api/health/` for deployment health checks.

## Backend Setup

```powershell
cd backend\recipe
..\venv\Scripts\python.exe -m pip install -r requirements.txt
copy ..\..\..\.env.example .env
..\venv\Scripts\python.exe manage.py migrate
..\venv\Scripts\python.exe manage.py runserver
```

The backend defaults to SQLite for local development. To use PostgreSQL, set `DATABASE_URL` in `.env`.

Important env vars:

- `SECRET_KEY`: required in production and must be a long, unique value
- `DEBUG`: set to `0` in production
- `ALLOWED_HOSTS`: comma-separated hostnames for Django
- `CSRF_TRUSTED_ORIGINS`: comma-separated HTTPS origins for deployed domains
- `GOOGLE_API_KEY`: enables Gemini through LangChain
- `GEMINI_MODEL`: optional, defaults to `gemini-1.5-flash`
- `DATABASE_URL`: PostgreSQL connection string
- `PORT`: optional runtime port for Gunicorn, defaults to `8000`

## Frontend Setup

```powershell
cd frontend\recipe
npm install
npm run dev
```

The Vite dev server proxies `/api/*` to `http://127.0.0.1:8000`.

For local frontend-only overrides, you can set `VITE_API_BASE_URL` in `frontend/recipe/.env.local`. Leave it empty when serving the built app from Django.

## API Endpoints

- `GET /api/health/`
- `POST /api/recipes/extract/`
- `GET /api/recipes/history/`
- `GET /api/recipes/<id>/`
- `POST /api/recipes/meal-plan/`

Example request:

```json
{
  "url": "https://www.recipetineats.com/spaghetti-bolognese/"
}
```

## Testing

Backend tests:

```powershell
cd backend\recipe
..\venv\Scripts\python.exe manage.py test recipes
```

Frontend build:

```powershell
cd frontend\recipe
npm run build
```

Production checks:

```powershell
cd backend\recipe
$env:DEBUG="0"
$env:SECRET_KEY="replace-this-with-a-long-random-secret-key"
$env:ALLOWED_HOSTS="example.com"
..\venv\Scripts\python.exe manage.py check --deploy
```

## Deployment

### Docker

The repository includes a production `Dockerfile` and startup script. The container:

- builds the React frontend
- installs the Django backend
- runs migrations
- collects static files
- starts Gunicorn

Build and run:

```powershell
docker build -t deepklarity .
docker run --rm -p 8000:8000 --env-file .env deepklarity
```

Recommended production env additions:

- `DEBUG=0`
- `DATABASE_URL=postgresql://...`
- `ALLOWED_HOSTS=your-domain.com`
- `CSRF_TRUSTED_ORIGINS=https://your-domain.com`
- `SECRET_KEY=<long-random-secret>`

Then point your platform health check to `/api/health/`.

## Submission Artifacts

- Prompt templates: [`prompts/`](./prompts)
- Tested URLs: [`sample_data/tested_urls.txt`](./sample_data/tested_urls.txt)
- Sample JSON outputs: `sample_data/outputs/`
- Screenshots: `screenshots/`

## Notes

- Some recipe sites block direct scraping. The app returns a clear error message when a page rejects automated requests.
- When Gemini is not configured, the app still produces structured output using schema data plus conservative heuristics.
- `backend/recipe/db.sqlite3` is only for local development and is ignored for production deployments.
