"""Fixed Python-side file operations run INSIDE the disposable task workspace."""
import base64
import json
import os
from pathlib import PurePosixPath
import stat
import sys


def relative(path):
    if not isinstance(path, str) or not path or len(path) > 400 or "\0" in path:
        raise ValueError("Invalid workspace path.")
    p = PurePosixPath(path)
    if p.is_absolute():
        p = p.relative_to("/app")
    if ".." in p.parts or any(part.startswith(".") for part in p.parts):
        raise ValueError("Expected a visible path below the workspace.")
    return p


def open_at(root, path, flags):
    """Open one component at a time without following symbolic links."""
    fd = os.dup(root)
    try:
        parts = relative(path).parts
        if not parts and not flags & os.O_DIRECTORY:
            raise ValueError("Expected a file.")
        for i, part in enumerate(parts):
            mode = flags if i+1 == len(parts) else os.O_RDONLY | os.O_DIRECTORY
            child = os.open(part, mode | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=fd)
            os.close(fd)
            fd = child
        return os.dup(fd)
    finally:
        os.close(fd)


def read(root, path, limit):
    with os.fdopen(open_at(root, path, os.O_RDONLY), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("Expected a regular file.")
        data = f.read(limit+1)
        if len(data) > limit:
            raise ValueError("Read budget exceeded.")
        return data


def dispatch(root, name, args):
    if name == "list_files":
        folder = open_at(root, args["path"], os.O_DIRECTORY | os.O_RDONLY)
        try:
            entries = {}
            with os.scandir(folder) as files:
                for f in files:
                    if f.name.startswith(".") or f.is_symlink():
                        continue
                    if f.is_dir(follow_symlinks=False):
                        entries[f.name] = None
                    elif f.is_file(follow_symlinks=False):
                        entries[f.name] = f.stat(follow_symlinks=False).st_size
                    if len(entries) > 1024:
                        raise ValueError("Too many entries.")
            return entries
        finally:
            os.close(folder)
    if name == "read_files":
        paths = args["paths"]
        if not isinstance(paths, list) or not 1 <= len(paths) <= 64:
            raise ValueError("Expected 1 to 64 files.")
        remaining, content = 512*1024, {}
        for path in paths:
            data = read(root, path, remaining)
            remaining -= len(data)
            content[path] = data.decode("utf8")
        return content
    if name == "read_image":
        raw = read(root, args["path"], 1024*1024)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Expected a PNG.")
        return base64.b64encode(raw).decode("ascii")
    if name == "create_file":
        data = args["content"].encode("utf8")
        if len(data) > 32768:
            raise ValueError("Output exceeds 32 KiB.")
        fd = open_at(root, args["path"], os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return {"bytes": len(data)}
    raise ValueError("Unknown file operation.")


def execute(request):
    root = os.open(".", os.O_DIRECTORY | os.O_RDONLY)
    try:
        return {"content": dispatch(root, request["name"], request["arguments"])}
    except (OSError, KeyError, ValueError, TypeError) as exc:
        return {"error": str(exc)[:300]}
    finally:
        os.close(root)


if __name__ == "__main__":
    print(json.dumps(execute(json.loads(sys.argv[1])), ensure_ascii=False))
