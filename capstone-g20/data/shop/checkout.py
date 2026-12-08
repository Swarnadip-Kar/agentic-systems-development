from typing import List, Dict, Optional
from decimal import Decimal
from shop.coupon import apply_coupon
from shop.order import calc

def checkout(cart: List[Dict[str, Decimal]], tax_rate: Decimal, code: Optional[str] = None) -> Dict[str, List[str] | Decimal]:
    """
    Process the checkout for a shopping cart, optionally applying a coupon and calculating the total with tax.

    :param cart: A list of dictionaries representing items in the cart, each containing 'sku', 'qty', and 'price'.
    :param tax_rate: The tax rate to apply to the cart total.
    :param code: An optional coupon code to apply to the cart.
    :return: A dictionary containing the receipt lines and the total amount.
    """
    if code:
        cart = apply_coupon(cart, code)
    
    total = calc(cart, tax_rate)
    
    receipt = []
    for item in cart:
        line = f"Item SKU: {item['sku']}, Quantity: {item['qty']}, Price: {item['price']}"
        receipt.append(line)
    
    line = f"Total: {total}"
    receipt.append(line)
    
    return {'receipt': receipt, 'total': total}
