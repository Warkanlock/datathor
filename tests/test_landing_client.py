from __future__ import annotations

import json
import socket
from pathlib import Path
from runpy import run_path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from datathor.generate import generate
from datathor.server import build_app
from datathor.spec import loads
from datathor.spec.starter import starter_spec
from tests.server.test_faults import served

if TYPE_CHECKING:
    import pytest


def test_downloaded_client_reads_the_first_three_tasks(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    spec = loads(json.dumps(starter_spec()))
    data = generate(spec, seed=42)
    connect = socket.create_connection
    with served(build_app(spec, data)) as url:
        port = urlsplit(url).port

        def connect_to_demo(address: tuple[str, int], *args, **kwargs) -> socket.socket:
            assert address == ("127.0.0.1", 9999)
            return connect(("127.0.0.1", port), *args, **kwargs)

        monkeypatch.setattr(socket, "create_connection", connect_to_demo)
        run_path(str(Path(__file__).resolve().parents[1] / "site/tasks.py"))
    assert capsys.readouterr().out.splitlines() == [f"{row['taskId']} {row['projectId']} {row['priority']}" for row in data.of("task")[:3]]
