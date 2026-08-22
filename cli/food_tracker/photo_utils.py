import shutil
from pathlib import Path


def ingest_photo(images_root: str, source: str, category: str, record_id: int) -> str:
    """
    Copy source image into the images directory.
    Returns the relative path stored in the DB, e.g. 'meals/42.jpg'.
    """
    dest_dir = Path(images_root) / category
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{record_id}.jpg"
    shutil.copy2(source, dest)
    return f"{category}/{record_id}.jpg"
