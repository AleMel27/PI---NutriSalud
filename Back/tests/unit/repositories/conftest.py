from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session


@pytest.fixture
def db():
    session = MagicMock(spec=Session)
    yield session
    session.commit.assert_not_called()
    session.rollback.assert_not_called()
    session.close.assert_not_called()
