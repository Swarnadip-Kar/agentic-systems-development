from shop.order import calc, place_order, PaymentError
from decimal import Decimal
import pytest

def test_calc_one_item_two_qty(sample_cart, sample_tax_rate):
    assert calc(sample_cart, sample_tax_rate) == Decimal('21.00')

def test_calc_one_item_one_qty(sample_tax_rate):
    cart = [{'sku': 'A1', 'price': Decimal('10.00'), 'qty': 1}]
    assert calc(cart, sample_tax_rate) == Decimal('10.50')

def test_calc_multiple_items(sample_cart, sample_tax_rate):
    cart = [
        {'sku': 'A1', 'price': Decimal('10.00'), 'qty': 2},
        {'sku': 'B2', 'price': Decimal('5.00'), 'qty': 1}
    ]
    # Subtotal: (10.00 * 2) + (5.00 * 1) = 25.00
    # Tax: 25.00 * 0.05 = 1.25
    # Total: 25.00 + 1.25 = 26.25
    assert calc(cart, sample_tax_rate) == Decimal('26.25')

def test_place_order(sample_cart, sample_tax_rate):
    result = place_order(sample_cart, sample_tax_rate)
    assert result == {'status': 'placed', 'total': Decimal('26.00')}

def test_place_order_one_item_one_qty(sample_tax_rate):
    cart = [{'sku': 'A1', 'price': Decimal('10.00'), 'qty': 1}]
    result = place_order(cart, sample_tax_rate)
    assert result == {'status': 'placed', 'total': Decimal('15.50')}

def test_place_order_empty_cart(sample_tax_rate):
    cart = []
    with pytest.raises(ValueError):
        place_order(cart, sample_tax_rate)

def test_place_order_negative_qty(sample_tax_rate):
    cart = [{'sku': 'A1', 'price': Decimal('10.00'), 'qty': -1}]
    with pytest.raises(ValueError, match="Quantity must be non-negative"):
        place_order(cart, sample_tax_rate)

def test_place_order_payment_error(sample_cart, sample_tax_rate):
    with pytest.raises(PaymentError):
        place_order(sample_cart, sample_tax_rate, payment_ok=False)

def test_place_order_missing_sku(sample_tax_rate):
    cart = [{'price': Decimal('10.00'), 'qty': 2}]
    with pytest.raises(ValueError, match="Each item in the cart must have a 'sku'"):
        place_order(cart, sample_tax_rate)

def test_calc_single_item_with_zero_qty(sample_tax_rate):
    cart = [{'sku': 'A1', 'price': Decimal('10.00'), 'qty': 0}]
    assert calc(cart, sample_tax_rate) == Decimal('0.00')
