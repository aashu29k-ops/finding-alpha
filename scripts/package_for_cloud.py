"""
Create a clean, lightweight zip bundle (finding-alpha-cloud-deploy.zip) ready for GitHub upload
and cloud deployment (excludes node_modules, dist, build artifacts, caches, and local SQLite files).
"""
import os
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
OUT_ZIP = os.path.abspath(os.path.join(PROJECT_ROOT, "..", "finding-alpha-cloud-deploy.zip"))

EXCLUDE_DIRS = {
    "node_modules",
    "dist",
    "__pycache__",
    ".gradle",
    "build",
    "buffet_cache",
    "cache",
    ".git",
}

EXCLUDE_EXTS = {".db", ".pyc", ".log", ".zip", ".apk", ".keystore", ".jks"}


def should_skip(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/")
    parts = norm.split("/")
    for p in parts[:-1]:
        if p in EXCLUDE_DIRS:
            return True
    if parts[-1] in EXCLUDE_DIRS or parts[-1] in {".env", "local.properties"}:
        return True
    _, ext = os.path.splitext(parts[-1])
    if ext.lower() in EXCLUDE_EXTS:
        return True
    return False


def main():
    count = 0
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(PROJECT_ROOT):
            rel_root = os.path.relpath(root, PROJECT_ROOT)
            if rel_root == ".":
                rel_root = ""
            # Prune excluded directories
            dirs[:] = [
                d for d in dirs
                if d not in EXCLUDE_DIRS
            ]
            for fname in files:
                rel_file = os.path.join(rel_root, fname) if rel_root else fname
                if should_skip(rel_file):
                    continue
                full_path = os.path.join(root, fname)
                zf.write(full_path, rel_file.replace("\\", "/"))
                count += 1

    size_mb = os.path.getsize(OUT_ZIP) / (1024 * 1024)
    print(f"Created {OUT_ZIP} with {count} files ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
