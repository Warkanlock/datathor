# Publish the guide

## Preview the public files

Run these commands in a checkout. Install ShellCheck to run the same Bash checks as Pages.

```bash
preview=$(mktemp -d)
uv sync --locked --dev
uv run --locked python tools/qa/publish_docs.py site "$preview/site"
python3 tools/qa/publish_docs.py wiki "$preview/wiki"
uv run --locked pytest -q tests/test_snippets.py tests/test_public_docs.py tests/test_landing_client.py tests/test_wiki_pages.py tests/test_documented_calls.py
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$preview/site"
```

Open `http://127.0.0.1:8080` in your browser. Retry the failed request and fetch the last page.
Open the walkthrough and check each command tab. Run the downloaded `tasks.py` script with the quickstart server running. Stop the preview with Ctrl+C.

## Refresh the playground

The playground uses the same 200 tasks and 25 projects as `datathor serve --seed 42`.
The browser reads three fields per record and up to three records per page from `site/playground-data.js`.
After a change to the starter spec, generator or pagination, refresh the saved pages.

```bash
uv run --locked python tools/qa/publish_docs.py playground site/playground-data.js
uv run --locked pytest -q tests/test_public_docs.py
```

If the first page changes, update the matching `data-collection` table body in `site/walkthrough.html` for visitors with JavaScript disabled.
The tests compare both tables with the first page, check every page and cursor against the API and verify that each task points to a project.

## Refresh the dashboard screenshots

Pages displays and serves the same file, [tasks.py](../site/tasks.py). The script uses the Python standard library.
Start the built-in demo from the checkout with `uv run --locked datathor serve --seed 42`.
Run `python3 site/tasks.py` in another terminal.

Once the server starts, copy the **Dashboard** URL from your terminal and open it in Chrome. Use a 960 by 555 viewport at a device scale factor of 1.
In **Endpoints**, select `/api/v1/tasks/{taskId}`. Enter the first task ID from the script and choose **Send**.
Check that the project ID and priority in **Response** match the script. Capture the viewport as `site/task-0001.png`.
Repeat for `task-0002` and `task-0003`. Use the starter data only.

## Check the interactive examples

With the preview running, open another terminal at the project root. The browser check uses Chrome.
The first check switches collections, compares pages, retries a rate limit and copies JSON. It compares the Python download with the highlighted script and opens each dashboard screenshot. It also checks both collections and task selection without scripts.
The second checks search, JSON editing, lint messages, tree views and downloads on mobile and desktop.

```bash
uv run --locked --with playwright==1.66.1 python tools/qa/check_landing.py http://127.0.0.1:8080/ --preview site/datathor.png
uv run --locked --with playwright==1.66.1 python tools/qa/check_guides.py http://127.0.0.1:8080/guides/
```

Inspect the 1200 by 630 image before committing it. Browser and system font rendering can change individual pixels.
Omit `--preview` to run the checks without writing a file.

## Deploy

Pages checks Bash commands with ShellCheck, runs Ruff on Python examples and rejects invalid JSON or duplicate keys.
It builds the guides from the [sidebar](../wiki/_Sidebar.md) and checks their links.
It takes the request trace from the Python replay and the chart data from the benchmark CSV.
Before publishing, the workflow runs the example from the download. It tests the staged landing page in Chrome on desktop and mobile layouts.
Only the deploy job can publish the guide.

Read the [guides](https://blog.ignaciobrasca.com/datathor/guides/) on Pages or [in a checkout](../wiki/Home.md).

## GitHub Wiki

Edit the Markdown files in [`wiki/`](../wiki/README.md). The [GitHub Wiki](https://github.com/Warkanlock/datathor/wiki) and Pages use the same guides and sidebar.
Direct edits to a published guide on GitHub disappear on the next sync.

The [Wiki workflow](https://github.com/Warkanlock/datathor/actions/workflows/wiki.yml) runs after a push to `main` changes `wiki/`, `tools/qa/publish_docs.py` or the workflow itself.
It checks links, converts them to Wiki paths and commits only when published files change.
When you rename or remove a guide, update the sidebar and links in the same commit.
The workflow removes obsolete pages only if they carry the generator comment. It leaves unrelated Wiki pages in place.

To retry a failed sync, the repository owner can select **Run workflow** on `main`.
A retry reads the latest guides on `main`.
