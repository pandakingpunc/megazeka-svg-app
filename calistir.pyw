import subprocess
import sys
from pathlib import Path


def main():
    baslatici = Path(__file__).resolve()
    if sys.platform == "win32" and sys.prefix == sys.base_prefix:
        pythonw = baslatici.parent / ".venv" / "Scripts" / "pythonw.exe"
        if pythonw.is_file():
            subprocess.Popen(
                [str(pythonw), str(baslatici)], creationflags=subprocess.CREATE_NO_WINDOW
            )
            return 0
    from megazeka_svg_app.arayuz import calistir

    return calistir()


if __name__ == "__main__":
    raise SystemExit(main())
