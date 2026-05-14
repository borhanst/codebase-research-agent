# Codebase Research Agent

Slice 1 provides a runnable Django project with a health check endpoint.

```bash
uv sync
uv run python manage.py runserver
curl http://localhost:8000/api/health/
```
