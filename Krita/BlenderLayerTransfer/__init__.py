# __init__.py
import importlib.util

def _is_krita():
    return importlib.util.find_spec("krita") is not None

if _is_krita():
    # Krita環境でのみロード (テストのときは読み込みたくない)
    from .krita_adapter import main
    main()
