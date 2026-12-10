# -*- coding: utf-8 -*-
"""Импорт приложения не должен создавать экземпляр и файлы баз данных."""

import os
from pathlib import Path
import subprocess
import sys


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]


def test_import_does_not_create_app_or_databases(tmp_path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(WORKSPACE_ROOT)

    subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import backend.shop.main as main; "
                "assert callable(main.create_app); "
                "assert not hasattr(main, 'app')"
            ),
        ],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    assert list(tmp_path.iterdir()) == []
