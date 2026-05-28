import os
from datetime import datetime
from returns.result import Result, Success, Failure


def create_dir(path: str) -> Result[None, Exception]:
    if not os.path.exists(path):
        try:
            os.makedirs(path, exist_ok=True)
        except Exception as e:
            return Failure(e)
    return Success(None)

def get_modified_time(path: str) -> datetime | None:
    if not os.path.exists(path):
        return None
    return datetime.fromtimestamp(os.path.getmtime(path))

