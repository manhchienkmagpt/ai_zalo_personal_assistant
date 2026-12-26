import os
import re
from pathlib import Path

from app.ingestion.parsers import MAX, TEXT
from app.memory.pii_guard import clean


class LocalFiles:
    def __init__(self, allowed):
        self.roots = []
        for item in allowed.split(";"):
            if not item.strip():
                continue
            root = Path(item.strip())
            if not root.is_absolute() or not root.is_dir() or root == Path(root.anchor):
                raise ValueError("ALLOWED_LOCAL_DIRS phải là thư mục con tuyệt đối.")
            self.roots.append(root.resolve(strict=True))

    def resolve(self, name="", base=None):
        if not self.roots or name.startswith(("\\\\", "//")) or "\x00" in name:
            raise PermissionError
        path = Path(name)
        if ".." in path.parts or any(
            ":" in s
            or s.startswith(".")
            or s.rstrip(" .") != s
            or (hasattr(os.path, "isreserved") and os.path.isreserved(s))
            for s in path.parts
            if s != path.anchor
        ):
            raise PermissionError
        full = (base or self.roots[0]) / path
        if not any(full.is_relative_to(root) for root in self.roots):
            raise PermissionError
        resolved = full.resolve()
        if not any(resolved.is_relative_to(root) for root in self.roots):
            raise PermissionError
        if resolved.exists() and resolved.is_file() and resolved.stat().st_nlink > 1:
            raise PermissionError
        return resolved

    def listing(self, name="", find=False):
        if not self.roots:
            raise PermissionError
        result = []
        dirs = list(self.roots) if find or not name else [self.resolve(name)]
        visited = set()
        while dirs and len(result) < 60 and len(visited) < 500:
            folder = dirs.pop()
            if folder in visited:
                continue
            visited.add(folder)
            for p in folder.iterdir():
                try:
                    p = self.resolve(str(p))
                    if p.is_dir() and find:
                        dirs.append(p)
                    if (not find or name.casefold() in p.name.casefold()) and (
                        p.is_dir() or p.suffix.lower() in TEXT
                    ):
                        result.append(str(p))
                        if len(result) >= 60:
                            break
                except PermissionError, OSError, RuntimeError:
                    continue
        return "\n".join(result) or "Không có tài liệu."

    def read(self, name):
        p = self.resolve(name)
        if p.suffix.lower() not in TEXT or not p.is_file() or p.stat().st_size > MAX:
            raise PermissionError
        return p.name, p.read_bytes()

    def save(self, arg):
        name, _, body = arg.partition("|")
        name = name.strip()
        if not re.fullmatch(r"[\w -][\w .-]{0,95}", name) or not body.strip():
            raise ValueError("Dùng /save_note tên | nội dung")
        if not name.lower().endswith(".md"):
            name += ".md"
        p = self.resolve(name)
        if p.suffix.lower() != ".md" or p.name != name:
            raise PermissionError
        with p.open("a", encoding="utf-8") as f:
            f.write("\n" + clean(body) + "\n")
        return "Đã lưu " + name
