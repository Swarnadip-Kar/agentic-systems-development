from shop.cart import cart_total
from decimal import Decimal
from typing import List, Dict

class PaymentError(Exception):
    """Exception raised when payment fails."""
    pass

def calc(cart: List[Dict[str, Decimal]], tax_rate: Decimal) -> Decimal:
    """Calculate the total cost of items in the cart including tax.

    :param cart: A list of dictionaries representing items in the cart.
    :param tax_rate: The tax rate to apply to the cart total.
    :return: The total cost of the cart including tax.
    """
    return cart_total(cart, tax_rate)

def place_order(cart: List[Dict[str, Decimal]], tax_rate: Decimal, payment_ok: bool = True) -> Dict[str, Decimal]:
    """Place an order for items in the cart.

    :param cart: A list of dictionaries representing items in the cart.
    :param tax_rate: The tax rate to apply to the cart total.
    :param payment_ok: A flag indicating whether the payment is successful.
    :return: A dictionary with the status of the order and the total cost.
    :raises ValueError: If the cart is empty, an item lacks a SKU, or an item has a negative quantity.
    :raises PaymentError: If the payment fails.
    """
    if not cart:
        raise ValueError("Cart cannot be empty")
    
    for item in cart:
        if 'sku' not in item:
            raise ValueError("Each item in the cart must have a 'sku'")
        if item['qty'] < 0:
            raise ValueError("Quantity must be non-negative")
    
    total = calc(cart, tax_rate)
    
    fee = Decimal('5.00')
    total += fee
    
    if not payment_ok:
        raise PaymentError("Payment failed")
    
    return {'status': 'placed', 'total': total}
