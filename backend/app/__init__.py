"""Risk-app: private document analysis API.

Hexagonal architecture (ADR-04):

- `domain/`: entities, value objects, ports, and pure rules. No frameworks.
- `application/`: use cases, DTOs, and audit. No HTTP knowledge.
- `adapters/`: input (HTTP) and output (Supabase, storage, LLM, ETL).
- `worker/`: queue consumer. Planned for version 2.

The dependency boundary is verified automatically with `import-linter`.
"""
