"""Reusable skill folders: what an agent may pick from, checked against the shared contract.

A skill is text only. Its description helps an agent choose it and never grants a right:
tools are registered in code, so a skill that claims another tool changes nothing.
"""
import hashlib

from ..paths import ROOT

SKILLS = ROOT / "backend/assets/skills"
SECTIONS = ("Khi dùng", "Đầu vào", "Đầu ra", "Các bước", "Ràng buộc", "Ví dụ", "Final check")


def metadata(text):
    """Front matter as a dict, or None when the block is missing."""
    head, mark, _ = text.removeprefix("---\n").partition("\n---\n")
    if not text.startswith("---\n") or not mark:
        return None
    return {key.strip(): value.strip() for key, _, value in (line.partition(":") for line in head.splitlines() if line.strip())}


def problems(folder, text):
    """Why a skill file breaks the contract. Empty when it can be offered to an agent."""
    meta = metadata(text)
    if meta is None:
        return ["thiếu phần khai báo đầu file"]
    found = []
    if extra := sorted(set(meta) - {"name", "description"}):
        # A key such as "tools" would look like a permission; skills have none to give.
        found.append(f"khai báo thừa {', '.join(extra)}")
    if meta.get("name") != folder or not meta.get("description"):
        found.append("tên không khớp thư mục hoặc thiếu mô tả")
    headings = {line[3:].strip() for line in text.splitlines() if line.startswith("## ")}
    if missing := [name for name in SECTIONS if name not in headings]:
        found.append(f"thiếu mục {', '.join(missing)}")
    return found


def read(name, root=SKILLS):
    """One skill with its identity for the trace, or None when it is not deployed."""
    path = root / name / "SKILL.md"
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return {"name": name, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "text": text}


def catalog(root=SKILLS):
    """Name and description of every skill that meets the contract, in name order."""
    rows = []
    for folder in sorted(path.name for path in root.iterdir() if path.is_dir()) if root.is_dir() else []:
        skill = read(folder, root)
        if skill and not problems(folder, skill["text"]):
            rows.append({"name": folder, "description": metadata(skill["text"])["description"]})
    return rows
