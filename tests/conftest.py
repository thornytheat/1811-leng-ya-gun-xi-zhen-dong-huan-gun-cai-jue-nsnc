import pytest
from millbearing.workflow import Session

@pytest.fixture(scope='session')
def session():
    return Session()
