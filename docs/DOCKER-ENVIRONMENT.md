# Local Docker Environment

Risk-app's Docker Compose project is named `risk-app`. Docker Desktop displays it
as the parent group; individual containers use service-specific names. Do not use
the project name as if it were a container name.

## Current application containers

| Purpose | Compose service | Container name | Host address | Profile |
|---|---|---|---|---|
| Backend API | `api` | `risk-app-api` | `http://localhost:8000` | Default |
| Development frontend | `frontend-dev` | `risk-app-frontend-dev` | `http://localhost:5173` | `dev` |
| Production frontend | `frontend-prod` | `risk-app-frontend-prod` | `http://localhost:5173` | `prod` |

The two frontend services use the same host port and cannot run at the same time.
The Supabase CLI containers are a separate stack; restarting the application does
not require restarting Supabase.

## Start or restart the application

Run these commands from the repository root. The frontend command must match the
profile in use:

```powershell
# Backend and production frontend
docker compose --profile prod restart api frontend-prod

# Or, start the development frontend with hot reload
docker compose --profile dev up -d api frontend-dev
```

To see the Compose services, container names, and status:

```powershell
docker compose ps --all
```

To validate the running production stack:

```powershell
curl.exe -sS -o NUL -w "API HTTP %{http_code}\n" http://localhost:8000/health
curl.exe -sS -o NUL -w "Frontend HTTP %{http_code}\n" http://localhost:5173
```

Expected response: HTTP 200 from both endpoints.

## Naming distinction

- **Compose project:** `risk-app` — the group shown in Docker Desktop.
- **Compose services:** `api`, `frontend-dev`, and `frontend-prod` — use these
  with `docker compose` commands.
- **Container names:** `risk-app-api`, `risk-app-frontend-dev`, and
  `risk-app-frontend-prod` — use these with commands such as `docker restart`.

The screenshot supplied on 2026-12-02 showed the project group `risk-app` and
the services `api` and `frontend-dev`; it did not show `frontend-prod`. The local
Compose configuration also defines a production frontend. Check `docker compose
ps --all` before restarting, because the running profile can differ from the
screenshot.
