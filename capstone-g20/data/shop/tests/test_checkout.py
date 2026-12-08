from decimal import Decimal
import pytest
import copy
from shop.checkout import checkout

def test_checkout_no_coupon(sample_cart, sample_tax_rate):
    cart = copy.deepcopy(sample_cart)
    result = checkout(cart, sample_tax_rate)
    assert result['total'] == Decimal('21.00')
    assert len(result['receipt']) == 2
    assert result['receipt'][0] == "Item SKU: A1, Quantity: 2, Price: 10.00"
    assert result['receipt'][1] == "Total: 21.00"

def test_checkout_with_save10_coupon(sample_cart, sample_tax_rate):
    cart = copy.deepcopy(sample_cart)
    code = 'SAVE10'
    result = checkout(cart, sample_tax_rate, code)
    assert result['total'] == Decimal('18.90')
    assert len(result['receipt']) == 2
    assert result['receipt'][0] == "Item SKU: A1, Quantity: 2, Price: 9.00"
    assert result['receipt'][1] == "Total: 18.90"

def test_checkout_with_bad_coupon(sample_cart, sample_tax_rate):
    cart = copy.deepcopy(sample_cart)
    code = 'BADCODE'
    with pytest.raises(ValueError):
        checkout(cart, sample_tax_rate, code)

def test_checkout_original_cart_unchanged_with_coupon(sample_cart, sample_tax_rate):
    original_cart = copy.deepcopy(sample_cart)
    cart = copy.deepcopy(sample_cart)
    code = 'SAVE10'
    checkout(cart, sample_tax_rate, code)
    assert cart == original_cart

def test_checkout_original_cart_unchanged_without_coupon(sample_cart, sample_tax_rate):
    original_cart = copy.deepcopy(sample_cart)
    cart = copy.deepcopy(sample_cart)
    result = checkout(cart, sample_tax_rate)
    assert cart == original_cart
    assert result['total'] == Decimal('21.00')
    assert len(result['receipt']) == 2
    assert result['receipt'][0] == "Item SKU: A1, Quantity: 2, Price: 10.00"
    assert result['receipt'][1] == "Total: 21.00"
