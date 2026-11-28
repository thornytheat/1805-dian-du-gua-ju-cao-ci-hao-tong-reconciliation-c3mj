import pytest
from platecell.workflow import Session

@pytest.fixture(scope='session')
def session():
    return Session()
