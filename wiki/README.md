# Wiki source

Edit the [guides](Home.md) here. A push to `main` updates [Pages](https://blog.ignaciobrasca.com/datathor/guides/) and the [GitHub Wiki](https://github.com/Warkanlock/datathor/wiki).
The [sidebar](_Sidebar.md) sets the navigation order on both sites.

## Edit a guide

1. Give the page a task name such as `Write-a-Spec.md` or a technical name such as `Pagination.md`.
2. Add the page under a group in [the sidebar](_Sidebar.md). Only listed pages appear on both sites.
3. Link to another guide with its relative Markdown filename, such as `[Pagination](Pagination.md)`.
4. Use a full project URL for files outside this directory. Pages renders the guides under `guides/`.
5. Use `json`, `bash`, `python` or `text` for code blocks. The build checks each JSON example.
6. Run the checks from the project root.

```bash
uv sync --dev --locked
node --test tests/site/*.test.cjs
uv run pytest -q tests/test_public_docs.py tests/test_wiki_pages.py tests/test_documented_calls.py
```

Pages gives complete specs an editor, a tree and a route list. It recognizes specs by `name` and an `entities` array.
Run `datathor validate spec.json --strict` before you publish. The editor checks only JSON syntax and common spec errors.
Other JSON blocks get a read-only tree. The browser keeps edits in the tab until you leave the page.

The [publishing guide](../docs/publishing.md) covers the preview and publication steps.
The staging script converts page links and skips this README.
