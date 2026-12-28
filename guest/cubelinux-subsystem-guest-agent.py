#!/usr/bin/python3
"""Small VSOCK control service for Wayland apps in cubelinux Subsystem."""

from __future__ import annotations

import configparser
import json
import os
import re
import shlex
import socket
import subprocess
import uuid
from pathlib import Path


AGENT_PORT = 4050
HOST_CID = 2
MAX_REQUEST_BYTES = 64 * 1024
MAX_FILE_BYTES = 2 * 1024**3
DOWNLOADS = Path.home() / "Downloads" / "Shared from cubelinux"


def _read_line(connection: socket.socket, limit: int = MAX_REQUEST_BYTES) -> bytes:
    result = bytearray()
    while len(result) <= limit:
        part = connection.recv(1)
        if not part:
            break
        if part == b"\n":
            return bytes(result)
        result.extend(part)
    raise ValueError("request line is too large or incomplete")


def _send(connection: socket.socket, response: dict[str, object]) -> None:
    connection.sendall(json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n")


def _desktop_entries() -> dict[str, tuple[str, list[str]]]:
    roots = (
        Path("/usr/share/applications"),
        Path("/usr/local/share/applications"),
        Path("/var/lib/flatpak/exports/share/applications"),
        Path.home() / ".local/share/flatpak/exports/share/applications",
        Path.home() / ".local/share/applications",
    )
    entries: dict[str, tuple[str, list[str]]] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*.desktop")):
            if path.is_symlink() or not path.is_file():
                continue
            desktop_id = path.relative_to(root).as_posix().replace("/", "-")
            parser = configparser.ConfigParser(interpolation=None, strict=False)
            parser.optionxform = str
            try:
                with path.open(encoding="utf-8") as source:
                    parser.read_file(source)
                group = parser["Desktop Entry"]
                if group.get("Type", "Application") != "Application":
                    continue
                if group.getboolean("Hidden", fallback=False) or group.getboolean("NoDisplay", fallback=False):
                    continue
                name = group.get("Name", "").strip()
                command = _expand_exec(group.get("Exec", ""), name, str(path), group.get("Icon", ""))
            except (OSError, KeyError, ValueError, configparser.Error):
                continue
            if name and command:
                entries[desktop_id] = (name, command)
    return entries


def _expand_exec(value: str, name: str, desktop_file: str, icon: str) -> list[str] | None:
    try:
        words = shlex.split(value, posix=True)
    except ValueError:
        return None
    expanded: list[str] = []
    field_codes = re.compile(r"%(?:[fFuUdDnNvm])")
    for word in words:
        if word in {"@@", "@@u", "@@U"}:
            continue
        if word in {"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%v", "%m"}:
            continue
        if word == "%i":
            if icon:
                expanded.extend(("--icon", icon))
            continue
        word = word.replace("%%", "\0").replace("%c", name).replace("%k", desktop_file)
        if field_codes.search(word):
            return None
        expanded.append(word.replace("\0", "%"))
    return expanded or None


def _list_apps() -> list[dict[str, str]]:
    entries = _desktop_entries()
    return [
        {"id": desktop_id, "name": name}
        for desktop_id, (name, _command) in sorted(entries.items(), key=lambda item: item[1][0].casefold())
    ]


def _launch_app(request: dict[str, object]) -> str:
    desktop_id = request.get("app_id")
    waypipe_port = request.get("waypipe_port")
    if not isinstance(desktop_id, str) or len(desktop_id) > 255:
        raise ValueError("invalid desktop application id")
    if not isinstance(waypipe_port, int) or not 1024 <= waypipe_port <= 65535:
        raise ValueError("invalid Waypipe port")
    entry = _desktop_entries().get(desktop_id)
    if entry is None:
        raise ValueError("that application is not installed in the guest")
    _name, command = entry
    waypipe = "/usr/bin/waypipe"
    if not Path(waypipe).is_file():
        raise RuntimeError("Waypipe is not installed in the guest")
    environment = os.environ.copy()
    environment.update(
        {
            "HOME": str(Path.home()),
            "XDG_RUNTIME_DIR": "/run/cubelinux-subsystem",
            "XDG_SESSION_TYPE": "wayland",
            "GDK_BACKEND": "wayland",
            "QT_QPA_PLATFORM": "wayland",
            "MOZ_ENABLE_WAYLAND": "1",
        }
    )
    subprocess.Popen(
        [waypipe, "--vsock", "--socket", f"{HOST_CID}:{waypipe_port}", "server", "--", "dbus-run-session", "--", *command],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env=environment,
    )
    return f"Starting {entry[0]} on the desktop."


def _receive_file(connection: socket.socket, request: dict[str, object]) -> str:
    name = request.get("name")
    size = request.get("size")
    if (
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or Path(name).name != name
        or "/" in name
        or "\\" in name
        or "\0" in name
    ):
        raise ValueError("invalid file name")
    if not isinstance(size, int) or not 0 <= size <= MAX_FILE_BYTES:
        raise ValueError("file exceeds the 2 GiB sharing limit")
    DOWNLOADS.mkdir(parents=True, exist_ok=True, mode=0o700)
    if DOWNLOADS.is_symlink():
        raise ValueError("guest share directory cannot be a symbolic link")
    target = DOWNLOADS / name
    if target.exists():
        target = DOWNLOADS / f"{target.stem} ({uuid.uuid4().hex[:8]}){target.suffix}"
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    remaining = size
    try:
        with os.fdopen(descriptor, "wb") as output:
            while remaining:
                block = connection.recv(min(1024 * 1024, remaining))
                if not block:
                    raise ValueError("file transfer ended before all data arrived")
                output.write(block)
                remaining -= len(block)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return str(target)


def _handle(connection: socket.socket) -> None:
    connection.settimeout(120)
    peer = connection.getpeername()
    if not isinstance(peer, tuple) or not peer or peer[0] != HOST_CID:
        raise PermissionError("only the VM host may use the Subsystem guest agent")
    request = json.loads(_read_line(connection).decode("utf-8"))
    if not isinstance(request, dict):
        raise ValueError("invalid request")
    operation = request.get("command")
    if operation == "list-apps":
        _send(connection, {"ok": True, "apps": _list_apps()})
    elif operation == "launch-app":
        _send(connection, {"ok": True, "message": _launch_app(request)})
    elif operation == "receive-file":
        destination = _receive_file(connection, request)
        _send(connection, {"ok": True, "message": f"Copied to {destination}"})
    else:
        raise ValueError("unsupported operation")


def main() -> int:
    if not hasattr(socket, "AF_VSOCK"):
        raise RuntimeError("the guest kernel does not provide VSOCK")
    server = socket.socket(socket.AF_VSOCK, socket.SOCK_STREAM)
    server.bind((socket.VMADDR_CID_ANY, AGENT_PORT))
    server.listen(8)
    while True:
        connection, _address = server.accept()
        try:
            _handle(connection)
        except (OSError, ValueError, RuntimeError, PermissionError) as error:
            try:
                _send(connection, {"ok": False, "error": str(error)})
            except OSError:
                pass
        finally:
            connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
