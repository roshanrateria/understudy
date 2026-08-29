import os
from pathlib import Path

from storage.base import UnderstudyStore

# Anchored to the project root, not the process's cwd — a relative default
# here caused a real bug during Day 3 testing: two uvicorn processes started
# from different working directories each wrote to their OWN _local_data
# directory (one ended up at /_local_data), so Bailey's session silently
# never joined Alex's aggregate and the flywheel demo looked broken. Same
# class of bug would bite a real Cloud Run container if its working directory
# ever didn't match assumptions, so fix it here rather than in each caller.
_REPO_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_LOCAL_DATA_DIR = _REPO_ROOT / "_local_data"


def get_store() -> UnderstudyStore:
    backend = os.environ.get("UNDERSTUDY_BACKEND", "local").lower()
    if backend == "gcp":
        from storage.firestore_store import FirestoreStore
        return FirestoreStore()
    from storage.local_dev_store import LocalDevStore
    return LocalDevStore(root=_DEFAULT_LOCAL_DATA_DIR)
