# CollabDocs — Collaborative Document Platform API

A Django REST Framework backend for a collaborative document platform. Users can create workspaces, invite collaborators, write and version documents, leave threaded comments, and tag documents.

---

## Project Structure

```
collabdocs/
├── manage.py
├── requirements.txt
├── .env.example                        ← copy this to .env and fill in values
├── .gitignore
├── docker-compose.yml                  ← PostgreSQL container
├── CollabDocs.postman_collection.json  ← all 17 endpoints
├── collabdocs/
│   ├── settings.py    ← database, middleware, DRF config
│   └── urls.py        ← routes everything under /api/
└── api/
    ├── models.py      ← 8 models: User, Workspace, WorkspaceMember,
    │                     Document, DocumentVersion, Comment, Tag, AuditLog
    ├── serializers.py ← ModelSerializers with custom validation
    ├── views.py       ← ModelViewSets + @action decorators (17 endpoints)
    ├── urls.py        ← DefaultRouter
    ├── middleware.py  ← RequestLoggingMiddleware
    ├── signals.py     ← post_save on Document → writes AuditLog
    ├── apps.py        ← AppConfig.ready() wires the signal
    └── migrations/
        └── 0001_initial.py
```

---

## Step-by-Step Setup (for your IDE)

### Prerequisites
- Python 3.11+
- Docker Desktop (for PostgreSQL)
- `uv` package manager — install with: `pip install uv`

### 1 — Clone / unzip the project

```bash
cd ~/Projects          # or wherever you keep your code
unzip collabdocs.zip   # or git clone <repo>
cd collabdocs
```

### 2 — Create and activate a virtual environment

```bash
uv venv
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\activate           # Windows PowerShell
```

### 3 — Install dependencies

```bash
uv pip install -r requirements.txt
```

### 4 — Create your `.env` file

```bash
cp .env.example .env
```

The default values in `.env.example` match the `docker-compose.yml` credentials exactly, so you don't need to change anything for local development.

### 5 — Start the PostgreSQL database

```bash
docker compose up -d
```

Check it's running:

```bash
docker compose ps     # should show "Up" next to the db service
```

### 6 — Apply migrations

```bash
python manage.py migrate
```

### 7 — Start the development server

```bash
python manage.py runserver
```

The API is now live at **http://localhost:8000/api/**

---

## Running Tests with Postman

1. Open Postman → Import → select `CollabDocs.postman_collection.json`
2. The collection uses variables (`{{user_id}}`, `{{workspace_id}}`, etc.) that are **auto-set** by test scripts after each POST
3. **Run requests in order** — each step's IDs feed the next:
   1. Create User → sets `{{user_id}}`
   2. Create Workspace → sets `{{workspace_id}}`
   3. Create Document → sets `{{document_id}}`
   4. Add Comment → sets `{{comment_id}}`
   5. Then run any other endpoint freely

---

## All 17 Endpoints

| # | Method | Endpoint | Description |
|---|--------|----------|-------------|
| 1 | POST | `/api/users/` | Create a user |
| 2 | GET | `/api/users/{id}/` | Get user by ID |
| 3 | POST | `/api/workspaces/` | Create workspace + auto-add owner as admin |
| 4 | GET | `/api/workspaces/{id}/` | Get workspace with member count |
| 5 | POST | `/api/workspaces/{id}/members/` | Add a member with a role |
| 6 | GET | `/api/workspaces/{id}/members/` | List all members |
| 7 | GET | `/api/workspaces/{id}/summary/` | Doc count, member count, comment total |
| 8 | POST | `/api/documents/` | Create document + first version (atomic) |
| 9 | PUT | `/api/documents/{id}/` | Update document + new version (atomic) |
| 10 | GET | `/api/documents/` | List docs; filter by workspace/status/tag/search |
| 11 | GET | `/api/documents/{id}/versions/` | All versions in order |
| 12 | GET | `/api/documents/{id}/stats/` | Version, comment, contributor counts |
| 13 | POST | `/api/documents/{id}/tags/` | Add tags to a document |
| 14 | POST | `/api/comments/` | Add a comment or threaded reply |
| 15 | GET | `/api/comments/?document={id}` | List threaded comments for a document |
| 16 | POST | `/api/tags/` | Create a tag |
| 17 | GET | `/api/audit-logs/` | Audit logs; filter by actor_id, from, to |

### Document list filter examples
```
GET /api/documents/?workspace=<uuid>
GET /api/documents/?status=published
GET /api/documents/?tag=python
GET /api/documents/?search=api            ← OR searches title + content
GET /api/documents/?workspace=<uuid>&status=draft
```

### Audit log filter examples
```
GET /api/audit-logs/?actor_id=<uuid>
GET /api/audit-logs/?from=2024-01-01T00:00:00Z&to=2024-12-31T23:59:59Z
```

---

## Key Technical Decisions

### Atomic Transactions
- **Workspace creation**: `WorkspaceMember` (owner as admin) created in the same `transaction.atomic()` block as the `Workspace`. If either fails, both roll back.
- **Document save/update**: `DocumentVersion` snapshot and `AuditLog` entry are written in the same `transaction.atomic()` block as the `Document` save. If any step fails, everything rolls back.

### Versioning
`version_number` is computed as `Document.versions.count() + 1` *inside* the atomic block, giving a per-document counter (not a global one).

### Signal
A `post_save` signal on `Document` writes an `AuditLog` entry automatically (action = `'created'` or `'updated'`). Connected in `AppConfig.ready()`.

### Middleware
`RequestLoggingMiddleware` is the first item in `MIDDLEWARE` so it wraps every request and logs `[METHOD] /path/ → STATUS (Xms)` to the console.

### Duplicate Member Handling
Adding the same user to a workspace twice triggers Django's `IntegrityError` on the `UniqueConstraint`. The view catches this and returns **409 Conflict**.


## Demo video link:
(https://www.loom.com/share/5f203f8a7b8842e6b2108077d33d667e)
