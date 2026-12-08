import pytest
from decimal import Decimal

@pytest.fixture
def sample_cart():
    return [{'sku': 'A1', 'price': Decimal('10.00'), 'qty': 2}]

@pytest.fixture
def sample_tax_rate():
    return Decimal('5')
