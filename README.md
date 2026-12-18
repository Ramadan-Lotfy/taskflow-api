# TaskFlow API

A production-style task management REST API built with **FastAPI**, designed to show backend fundamentals end to end: async APIs, SQL + NoSQL data modeling, caching, auth, containers and Kubernetes.

![CI](https://github.com/Ramadan-Lotfy/taskflow-api/actions/workflows/ci.yml/badge.svg)

## Stack

| Concern | Choice | Why |
|---|---|---|
| API | FastAPI + Pydantic v2 | Typed validation, automatic OpenAPI docs |
| Relational data | PostgreSQL + SQLAlchemy 2.0 (async) | Users and tasks: relational integrity, composite index on `(owner_id, status)` |
| NoSQL | MongoDB (PyMongo async) | Append-only audit trail: schemaless, write-heavy, indexed by `(user_id, timestamp)` |
| Cache | Redis, cache-aside | Single-task reads, invalidated on update/delete, TTL as a safety net |
| Auth | JWT (PyJWT) + bcrypt | Stateless auth, salted password hashing |
| Packaging | Docker (non-root), docker-compose | Reproducible local environment |
| Orchestration | Kubernetes manifests | Probes, resource limits, rolling updates, HPA |
| Quality | pytest, ruff, GitHub Actions | Lint + tests + image build on every push |

## Architecture

```
Client -> FastAPI -> PostgreSQL   (users, tasks: source of truth)
                  -> Redis        (task read cache, cache-aside)
                  -> MongoDB      (audit events)
```

Design decisions worth discussing:

- **Ownership checks return 404, not 403**, so task ids of other users are never revealed.
- **Cache keys include the user id** (`task:{user_id}:{task_id}`), so a cached task can never leak across users.
- **Cache and audit failures degrade gracefully**: Redis or Mongo outages never turn into 500s; the source of truth is Postgres.
- **Dependency injection** (`Depends`) keeps routes testable: tests swap Postgres/Redis/Mongo for SQLite and in-memory fakes.
- **Liveness vs readiness probes**: `/health/live` is process-only, `/health/ready` checks the database.
- `create_all` runs at startup for simplicity; a real deployment should use Alembic migrations.

## Run locally

```bash
docker compose up --build
```

Open http://localhost:8000/docs for the interactive API docs.

## Run without Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env     # point at your own Postgres, Redis and MongoDB
uvicorn app.main:app --reload
```

## Tests

```bash
pytest -q
ruff check .
```

## API

| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | Create an account |
| POST | `/auth/login` | Get a JWT (OAuth2 password form) |
| GET | `/auth/me` | Current user |
| POST | `/tasks` | Create a task |
| GET | `/tasks?status=&limit=&offset=` | List and paginate your tasks |
| GET | `/tasks/{id}` | Get a task (cached) |
| PATCH | `/tasks/{id}` | Partial update |
| DELETE | `/tasks/{id}` | Delete a task |
| GET | `/audit` | Your audit trail (from MongoDB) |
| GET | `/health/live`, `/health/ready` | Probes |

Example:

```bash
curl -X POST localhost:8000/auth/register -H 'content-type: application/json' \
  -d '{"email":"me@example.com","password":"supersecret123"}'

TOKEN=$(curl -s -X POST localhost:8000/auth/login \
  -d 'username=me@example.com&password=supersecret123' | python -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

curl -X POST localhost:8000/tasks -H "Authorization: Bearer $TOKEN" \
  -H 'content-type: application/json' -d '{"title":"Ship it","priority":1}'
```

## Deploy to Kubernetes

```bash
docker build -t <registry>/taskflow-api:latest . && docker push <registry>/taskflow-api:latest
# update the image in k8s/20-api.yaml, then:
kubectl apply -f k8s/
kubectl -n taskflow get pods
```

The bundled Secret holds demo values; use a real secret manager in any shared cluster.

## Possible next steps

- Alembic migrations
- Rate limiting (Redis token bucket)
- Refresh tokens and role-based access
- Prometheus metrics and structured JSON logs
- Integration tests with Testcontainers
