"""Windows Explorer helpers used by the log-file sharing workflow."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def reveal_file_in_explorer(file_path: str | Path) -> bool:
    """Open Explorer and select *file_path*."""
    path = Path(file_path).resolve()
    if os.name != "nt" or not path.is_file():
        return False
    try:
        subprocess.Popen(
            ["explorer.exe", f"/select,{path}"],
            close_fds=True,
        )
    except OSError:
        return False
    return True
