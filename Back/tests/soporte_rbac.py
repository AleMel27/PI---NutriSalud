import importlib
import sys

import pytest

from app.core import config


@pytest.fixture(scope="module")
def manejadores_rbac():
    previo = sys.modules.get("app.main")
    if previo is None:
        settings = config.Settings(_env_file=None, DB_USER="ficticio")
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(config, "get_settings", lambda: settings)
            main = importlib.import_module("app.main")
    else:
        main = previo
    try:
        yield main
    finally:
        if previo is None:
            main.logger.removeFilter(main.sin_trazas)
            sys.modules.pop("app.main", None)
