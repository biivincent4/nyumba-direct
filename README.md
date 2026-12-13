# Nyumba Direct: rental marketplace (Django API + React)

Landlords list homes with photos, an AI checks every listing before it goes live,
tenants search in plain language and book free site visits. Nobody in between.

## Run it (two terminals, both started from this project folder)

**API** (Python 3.12):

    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    .venv\Scripts\python manage.py migrate
    .venv\Scripts\python manage.py seed_rentals     # demo users + 6 listings with photos
    .venv\Scripts\python manage.py runserver

**Web app** (Node 20+):

    cd frontend
    npm install
    npm run dev

Open http://localhost:5173. The web app proxies `/api` and `/media` to Django on :8000.

> On Windows, if pip fails with a long-path error, put the project in a short path such as `C:\dev\nyumba`.

Demo accounts (password `DemoPass123!`, local demo only):
`tenant1`, `tenant2` (tenants) · `landlord1`, `landlord2` (landlords) · `operator` (admin/operations).

## Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | dev-only key | **Required in production** (`DJANGO_DEBUG=0`). |
| `DJANGO_DEBUG` | `1` | Set `0` in production. |
| `DJANGO_ALLOWED_HOSTS` | empty | Comma-separated hostnames, e.g. `nyumba.example.com`. |
| `ANTHROPIC_API_KEY` | unset | Turns on Claude for the AI features (rules otherwise). |
| `RENTALS_AI_MODEL`, `RENTALS_AI_AUTO_PUBLISH`, `RENTALS_AI_DISABLED` | see below | AI behaviour. |

## Turning on the AI

The AI runs on Claude (`claude-opus-5-5`). Give the API credentials before starting Django:

    $env:ANTHROPIC_API_KEY = "<your key>"      # PowerShell

Without credentials every AI feature falls back to built-in rules, and the UI marks results "Rules" instead of "AI".

| AI job | Where | What it does |
|---|---|---|
| Listing review | landlord submits a listing | Reads the details **and photos**, scores trust 0–100, flags scams (rent far below the area, contact/payment details to bypass the platform, stock photos). Approves → live; fixable → back to landlord with suggestions; suspicious → human moderation queue. Edits to live listings are re-checked. |
| Smart search | home page search box | "2 bedroom in Kilimani under 60k with parking" → filters; relaxes soft preferences if nothing matches. |
| Listing writer | listing editor | Drafts a title and description from the facts the landlord entered. |
| Business advisor | Operations page | Reads listings, visits and unmet tenant searches and recommends what to do this week. |

Settings (environment variables): `RENTALS_AI_MODEL`, `RENTALS_AI_AUTO_PUBLISH=0` (send AI-approved listings to the queue instead of publishing), `RENTALS_AI_DISABLED=1`.

## How trust is protected
- A listing's exact address, and both sides' phone numbers, are revealed only after the landlord approves a visit.
- Roles come from the RBAC system: `tenant` (request visits), `landlord` (list properties, answer visits), `admin` (moderate, insights).
- Landlords can only see and edit their own listings; tenants only their own visits.

## API overview (all under /api/)
| | |
|---|---|
| `POST auth/register/` | `{username, email, password, account_type: tenant\|landlord, phone}` → tokens |
| `POST auth/token/`, `GET auth/me/` | login, current user + permissions |
| `GET properties/?city=&max_rent=&min_bedrooms=&amenities=parking,wifi&q=` | public search |
| `POST properties/search/` `{query}` | AI search |
| `GET properties/{id}/` | detail (address hidden until a visit is approved) |
| `POST properties/`, `PATCH/DELETE properties/{id}/` | landlord CRUD |
| `POST properties/{id}/images/` (multipart `images`), `DELETE properties/{id}/images/{img}/` | photos (max 12, 5 MB each) |
| `POST properties/{id}/submit/` | AI review → published / changes_requested / pending_review |
| `POST properties/describe/` | AI writes title + description |
| `GET properties/mine/`, `POST properties/{id}/mark_rented/` | landlord dashboard |
| `GET properties/review_queue/`, `POST properties/{id}/moderate/` | operations |
| `GET/POST visits/` (`?as=landlord`), `POST visits/{id}/respond\|cancel\|complete/` | site visits |
| `GET insights/?ai=1` | metrics + AI advice |

RBAC admin APIs (roles, permissions, user-role assignment) are unchanged.

## Postman
Import both files from `postman/` (`Nyumba.postman_collection.json` and `Nyumba-Local.postman_environment.json`) and pick the **Nyumba Local** environment.

- **Rental marketplace** runs top to bottom as one walkthrough (Collection Runner works too): register, browse, AI search, landlord creates a listing + uploads `sample-room.jpg` + submits for AI review, tenant books a visit, landlord approves (contacts revealed), operator checks insights, then the test listing is deleted.
- **RBAC admin** holds the original roles/permissions requests.
- If *Upload photos* can't find `sample-room.jpg`, set Postman's working directory to the `postman` folder (Settings → General) or pick any photo in the request's file field.
- Demo users need `manage.py seed_rentals` and `manage.py create_demo_users`; all use password `DemoPass123!`.

## Tests

    .venv\Scripts\python manage.py test      # 27 API tests
    cd frontend; npm run build               # type-check + production build

## Production: nyumba.af.ke

The live site runs on Hosting.com (Enhance control panel) as a **worker process** in the
`nyumba.af.ke` website's container:

| Piece | Where |
|---|---|
| Code | `~/app` (a git checkout of `main`) |
| Python env | `~/venv` |
| Settings and secrets | `~/nyumba.env` (generated on the server, never committed) |
| Database and uploads | `~/data` (SQLite and `media/`, outside the checkout) |
| Start command | `bash bin/nyumba-web` (gunicorn on port 3000, proxied by LiteSpeed) |
| DNS | Cloudflare `A nyumba → 65.98.108.61` (DNS only), Let's Encrypt via the panel |

Deploy the current `main` (commit first; run from Git Bash):

```bash
bash deploy/deploy.sh
```

It pushes to GitHub, builds the React app, uploads it, then on the server pulls the code,
installs requirements, migrates, collects static files and restarts gunicorn (the panel
restarts the worker automatically).

Run a management command on the server:

```bash
ssh -i ~/.ssh/nyumba_hosting nyumba_a1@65.98.108.61 "~/app/bin/manage <command>"
```

To turn on Claude for the AI features, add `ANTHROPIC_API_KEY=...` to `~/nyumba.env` on the
server and redeploy. To move to PostgreSQL, set `DATABASE_URL=postgres://...` there and add
`psycopg[binary]` to `requirements.txt`.
