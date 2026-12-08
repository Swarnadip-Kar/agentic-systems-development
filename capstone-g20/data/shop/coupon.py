from decimal import Decimal, ROUND_HALF_EVEN
from typing import List, Dict

COUPONS = {
    'SAVE10': Decimal('0.10'),
    'SAVE20': Decimal('0.20'),
    'SAVE5': Decimal('0.05'),
}

def get_discount_rate(code: str) -> Decimal:
    """Get the discount rate for a given coupon code.

    Args:
        code (str): The coupon code.

    Returns:
        Decimal: The discount rate as a percentage.

    Raises:
        ValueError: If the coupon code is not valid.
    """
    code = code.strip().upper()
    if code not in COUPONS:
        raise ValueError(f"Unknown coupon code: {code}")
    return COUPONS[code]

def apply_discount(price: Decimal, rate: Decimal) -> Decimal:
    """Apply a discount to a price.

    Args:
        price (Decimal): The original price.
        rate (Decimal): The discount rate as a percentage.

    Returns:
        Decimal: The discounted price.
    """
    discount = price * rate
    return price - discount

def apply_coupon(cart: List[Dict[str, Decimal]], code: str) -> List[Dict[str, Decimal]]:
    """
    Apply a coupon code to a shopping cart, reducing the price of each item in the cart by the coupon's discount rate.

    :param cart: A list of dictionaries, where each dictionary represents an item in the cart with keys 'sku', 'price', and 'qty'.
    :param code: A string representing the coupon code to apply.
    :return: A new list of dictionaries representing the cart with discounted prices.
    :raises ValueError: If the coupon code is not valid.
    """
    rate = get_discount_rate(code)
    discounted_cart = []
    
    for item in cart:
        sku = item['sku']
        price = Decimal(item['price'])
        qty = item['qty']
        
        discounted_price = apply_discount(price, rate)
        discounted_item = {
            'sku': sku,
            'price': str(discounted_price.quantize(Decimal('0.00'), rounding=ROUND_HALF_EVEN)),
            'qty': qty
        }
        
        discounted_cart.append(discounted_item)
    
    return discounted_cart
