#!/usr/bin/env python3
import json
from urllib.request import ProxyHandler, Request, build_opener

api = build_opener(ProxyHandler({}))
login = Request("http://127.0.0.1:9999/oauth/token", method="POST")
with api.open(login, timeout=5) as reply:
    token = json.load(reply)["access_token"]

tasks = Request("http://127.0.0.1:9999/api/v1/tasks?page-size=3")
tasks.add_unredirected_header("Authorization", f"Bearer {token}")
with api.open(tasks, timeout=5) as reply:
    for row in json.load(reply)["items"]:
        print(row["taskId"], row["projectId"], row["priority"])
