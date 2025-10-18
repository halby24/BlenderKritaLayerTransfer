import os
from datetime import datetime


def create_dir(path: str):
    if not os.path.exists(path):
        try:
            os.makedirs(path, exist_ok=True)
            return True
        except Exception as e:
            return False

def get_modified_time(path: str) -> datetime | None:
    if not os.path.exists(path):
        return None
    return datetime.fromtimestamp(os.path.getmtime(path))

