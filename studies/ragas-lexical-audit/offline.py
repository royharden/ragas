"""Run this demonstration in an ephemeral, credential-free Python boundary."""
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile


class OfflineError(OSError):
    pass


def deny(*args, **kwargs):
    raise OfflineError("network disabled by lexical-audit boundary")


def install_guard():
    def audit(event, args):
        if event in {"socket.connect", "socket.bind", "socket.sendto",
                     "socket.getaddrinfo", "socket.gethostbyname",
                     "socket.gethostbyaddr"}:
            deny()
    sys.addaudithook(audit)
    socket.create_connection = deny
    socket.getaddrinfo = deny
    socket.socket.connect = deny
    socket.socket.connect_ex = deny
    socket.socket.sendto = deny


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: python offline.py {test|run INPUT OUTPUT}")
    if sys.argv[1] != "--child":
        with tempfile.TemporaryDirectory(prefix="ragas-lexical-") as temp:
            env = {k: v for k, v in os.environ.items()
                   if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "COMSPEC", "PATHEXT"}}
            for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME",
                        "XDG_DATA_HOME", "XDG_CACHE_HOME", "TEMP", "TMP", "HF_HOME"):
                env[key] = temp
            env.update(RAGAS_DO_NOT_TRACK="true", HF_HUB_OFFLINE="1",
                       HF_DATASETS_OFFLINE="1", LANGCHAIN_TRACING_V2="false",
                       PYTHONNOUSERSITE="1", LEXICAL_AUDIT_TEMP=temp)
            return subprocess.run([sys.executable, "-B", "-s", str(Path(__file__).resolve()),
                                   "--child", *sys.argv[1:]], env=env).returncode
    install_guard()  # Must precede any third-party import.
    # appdirs on Windows uses shell folders, which ignore APPDATA overrides.
    import appdirs
    if os.name == "nt":
        appdirs._get_win_folder = lambda name: os.environ["LEXICAL_AUDIT_TEMP"]
    command, *args = sys.argv[2:]
    if command == "test" and not args:
        sys.argv = ["test_audit.py"]
        runpy.run_path(str(Path(__file__).with_name("test_audit.py")), run_name="__main__")
    elif command == "run":
        sys.argv = ["audit.py", *args]
        runpy.run_path(str(Path(__file__).with_name("audit.py")), run_name="__main__")
    else:
        raise SystemExit("expected test or run INPUT OUTPUT")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
