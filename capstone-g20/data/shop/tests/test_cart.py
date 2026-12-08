from decimal import Decimal
from shop.cart import price_including_tax, cart_total
import pytest

def test_price_including_tax_rounding():
    assert price_including_tax(Decimal('10.00'), Decimal('5')) == Decimal('10.50')
    assert price_including_tax(Decimal('10.01'), Decimal('5')) == Decimal('10.51')
    assert price_including_tax(Decimal('10.005'), Decimal('5')) == Decimal('10.51')

def test_cart_total_empty_cart(sample_tax_rate):
    items = []
    assert cart_total(items, sample_tax_rate) == Decimal('0.00')

def test_cart_total_one_item_no_discount(sample_cart, sample_tax_rate):
    assert cart_total(sample_cart, sample_tax_rate) == Decimal('21.00')

def test_cart_total_several_items_no_discount(sample_tax_rate):
    items = [
        {'sku': 'A', 'price': '10.00', 'qty': 1},
        {'sku': 'B', 'price': '20.00', 'qty': 2}
    ]
    assert cart_total(items, sample_tax_rate) == Decimal('52.50')

def test_cart_total_bulk_discount_at_qty_10(sample_tax_rate):
    items = [{'sku': 'A', 'price': '10.00', 'qty': 10}]
    assert cart_total(items, sample_tax_rate) == Decimal('94.50')

def test_cart_total_no_discount_at_qty_9(sample_tax_rate):
    items = [{'sku': 'A', 'price': '10.00', 'qty': 9}]
    assert cart_total(items, sample_tax_rate) == Decimal('94.50')

def test_cart_total_above_bulk_discount_threshold(sample_tax_rate):
    items = [{'sku': 'A', 'price': '10.00', 'qty': 11}]
    assert cart_total(items, sample_tax_rate) == Decimal('103.95')

def test_cart_total_zero_tax_rate(sample_cart):
    tax_rate = Decimal('0')
    assert cart_total(sample_cart, tax_rate) == Decimal('20.00')

def test_cart_total_half_up_midpoint_zero_tax():
    items = [{'sku': 'C', 'price': '19.995', 'qty': 1}]
    tax_rate = Decimal('0')
    assert cart_total(items, tax_rate) == Decimal('20.00')

def test_price_including_tax_zero_tax_preserves_amount():
    assert price_including_tax(Decimal('10.00'), Decimal('0')) == Decimal('10.00')
    assert price_including_tax(Decimal('10.01'), Decimal('0')) == Decimal('10.01')
    assert price_including_tax(Decimal('10.005'), Decimal('0')) == Decimal('10.01')

def test_cart_total_mixed_items_with_bulk_discount(sample_tax_rate):
    items = [
        {'sku': 'A', 'price': '10.00', 'qty': 9},  # No bulk discount
        {'sku': 'A', 'price': '10.00', 'qty': 1}   # Adds up to bulk discount threshold
    ]
    expected_total = Decimal('94.50')  # Expected total after applying bulk discount and tax
    assert cart_total(items, sample_tax_rate) == expected_total

def test_cart_total_bulk_discount_split_across_items(sample_tax_rate):
    items = [
        {'sku': 'A', 'price': '10.00', 'qty': 5},
        {'sku': 'A', 'price': '10.00', 'qty': 5}
    ]
    expected_total = Decimal('94.50')  # Expected total after applying bulk discount and tax
    assert cart_total(items, sample_tax_rate) == expected_total
