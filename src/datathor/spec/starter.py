import re
from copy import deepcopy

STARTER_SPEC: dict = {
    "datathor": "1",
    "name": "demo",
    "base_path": "/api/v1",
    "auth": {"kind": "client_credentials", "token_path": "/oauth/token", "expires_in": 1800},
    "entities": [
        {
            "name": "project",
            "id_field": "id",
            "id_format": "slug:project",
            "count": 25,
            "fields": {
                "id": "string",
                "area": {"enum": ["Search", "Mobile", "Docs", "Storage", "Networking", "Design", "Accessibility"], "unconfirmed": True},
                "ownerEmail": "email",
                "region": "country_code",
                "status": {"enum": ["ACTIVE", "ARCHIVED"], "unconfirmed": True},
            },
        },
        {
            "name": "task",
            "id_field": "taskId",
            "id_format": "slug:task",
            "count": 200,
            "fields": {
                "taskId": "string",
                "projectId": {"ref": "project.id"},
                "title": {
                    "enum": ["Update the setup guide", "Fix the search filter", "Review test results", "Add keyboard shortcuts", "Check the mobile layout", "Archive old logs"],
                    "unconfirmed": True,
                },
                "priority": {"integer": True, "min": 1, "max": 5},
                "status": {"enum": ["OPEN", "IN_PROGRESS", "DONE"], "unconfirmed": True},
                "createdAt": "iso_datetime",
            },
        },
    ],
    "endpoints": [
        {
            "path": "/projects",
            "entity": "project",
            "envelope": {"items": "items", "cursor": "pageInfo.nextPageCursor", "total": "totalCount"},
            "pagination": {"style": "cursor", "param": "page-cursor", "size_param": "page-size", "default_size": 100},
        },
        {
            "path": "/tasks",
            "entity": "task",
            "envelope": {"items": "items", "cursor": "pageInfo.nextPageCursor"},
            "pagination": {"style": "cursor", "param": "page-cursor", "size_param": "page-size"},
        },
        {"path": "/tasks/{taskId}", "entity": "task", "single": True},
    ],
}


def starter_spec(name: str = "demo", collection: str | None = None) -> dict:
    """Build an editable JSON spec for one collection or the linked demo."""
    if collection is None:
        spec = deepcopy(STARTER_SPEC)
        spec["name"] = name
        return spec
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", collection):
        raise ValueError("Start with a letter or digit. Use only ASCII letters, digits, underscores and hyphens.")
    return {
        "datathor": "1",
        "name": name,
        "base_path": "/api/v1",
        "entities": [
            {
                "name": collection,
                "count": 100,
                "fields": {"id": "string", "active": "boolean", "updatedAt": "iso_datetime"},
            },
        ],
        "endpoints": [
            {
                "path": f"/{collection}",
                "entity": collection,
                "envelope": {"items": "items", "cursor": "pageInfo.nextPageCursor"},
                "pagination": {"style": "cursor", "param": "page-cursor", "size_param": "page-size", "default_size": 10},
            },
            {"path": f"/{collection}/{{id}}", "entity": collection, "single": True},
        ],
    }
