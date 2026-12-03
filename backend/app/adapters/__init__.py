"""Adapters.

- `http/`: **input** adapter (FastAPI): routers, schemas, response envelope.
- `supabase/`: **output** adapter (PostgREST over HTTP).
- `storage/`, `llm/`, `etl/`, `queue/`: interchangeable output adapters.

An adapter implements a domain port. It makes no decisions; it maps data.
"""
