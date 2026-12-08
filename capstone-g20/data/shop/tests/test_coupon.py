from shop.coupon import apply_coupon
import pytest
import copy

@pytest.fixture
def valid_cart():
    return [{'sku': 'A1', 'price': '10.00', 'qty': 2}]

def test_apply_coupon_save10(valid_cart):
    discounted_cart = apply_coupon(copy.deepcopy(valid_cart), 'SAVE10')
    assert discounted_cart[0]['price'] == '9.00'

def test_apply_coupon_save20(valid_cart):
    discounted_cart = apply_coupon(copy.deepcopy(valid_cart), 'SAVE20')
    assert discounted_cart[0]['price'] == '8.00'

def test_apply_coupon_save5(valid_cart):
    discounted_cart = apply_coupon(copy.deepcopy(valid_cart), 'SAVE5')
    assert discounted_cart[0]['price'] == '9.50'

def test_apply_coupon_lowercase_padded_code(valid_cart):
    discounted_cart = apply_coupon(copy.deepcopy(valid_cart), ' save10 ')
    assert discounted_cart[0]['price'] == '9.00'

def test_apply_coupon_unknown_code(valid_cart):
    with pytest.raises(ValueError) as e:
        apply_coupon(copy.deepcopy(valid_cart), 'UNKNOWN')
    assert str(e.value) == "Unknown coupon code: UNKNOWN"

def test_apply_coupon_original_cart_not_changed(valid_cart):
    original_cart = copy.deepcopy(valid_cart)
    apply_coupon(valid_cart, 'SAVE10')
    assert valid_cart == original_cart

def test_apply_coupon_rounding_boundary(valid_cart):
    cart = [{'sku': 'A1', 'price': '10.45', 'qty': 2}]
    discounted_cart = apply_coupon(cart, 'SAVE10')
    assert discounted_cart[0]['price'] == '9.40'

def test_apply_coupon_half_cent_boundary(valid_cart):
    cart = [{'sku': 'A1', 'price': '10.50', 'qty': 2}]
    discounted_cart = apply_coupon(cart, 'SAVE10')
    assert discounted_cart[0]['price'] == '9.45'
