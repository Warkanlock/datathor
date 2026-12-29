# Wiki source

Start with [the guides](Home.md). The [sidebar](_Sidebar.md) sets the navigation order.

## Edit a guide

1. Give the page a task name such as `Write-a-Spec.md` or a technical name such as `Pagination.md`.
2. Add the page to [the sidebar](_Sidebar.md) or [Home](Home.md).
3. Link to another guide with its relative Markdown filename, such as `[Pagination](Pagination.md)`.
4. Use a full project URL for files outside this directory. Pages renders the guides under `guides/`.
5. Run the checks from the project root.

```bash
uv sync --dev --locked
uv run pytest -q tests/test_public_docs.py tests/test_wiki_pages.py tests/test_documented_calls.py
```

The [publishing guide](../docs/publishing.md) covers the preview and publication steps.
The staging script converts page links and skips this README.
