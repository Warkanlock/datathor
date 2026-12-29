# Publish the guide

## Preview the public files

Run these commands in a checkout.

```bash
preview=$(mktemp -d)
uv sync --locked --dev
uv run --locked python tools/qa/publish_docs.py site "$preview/site"
python3 tools/qa/publish_docs.py wiki "$preview/wiki"
uv run --locked pytest -q tests/test_public_docs.py tests/test_wiki_pages.py tests/test_documented_calls.py
python3 -m http.server 8080 --bind 127.0.0.1 --directory "$preview/site"
```

Open [the preview](http://127.0.0.1:8080). Retry the failed request and fetch the last page.
Check each command tab and run the downloaded replay in a new directory. Stop the preview with Ctrl+C.

## Deploy

The Pages workflow builds a static guide for each page in the [sidebar](../wiki/_Sidebar.md). It checks the links and packages the examples. It runs the Python example to get the response trace and reads the benchmark CSV.
It runs the archived example before deployment. Only the deploy job can publish the guide.

Read the [guides](https://blog.ignaciobrasca.com/datathor/guides/) on Pages or [in a checkout](../wiki/Home.md).

## Optional GitHub wiki

Create the Home page on GitHub before you use the manual Wiki workflow.
Staging converts relative Markdown links to wiki paths. Review any edits on the live wiki before a manual update.
