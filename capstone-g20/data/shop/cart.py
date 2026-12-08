from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict

def calculate_tax(price: Decimal, tax_rate: Decimal) -> Decimal:
    """Calculate the tax amount for a given price and tax rate.

    Args:
        price (Decimal): The original price of the item.
        tax_rate (Decimal): The tax rate as a percentage.

    Returns:
        Decimal: The tax amount.
    """
    return price * (tax_rate / Decimal('100'))

def price_including_tax(price: Decimal, tax_rate: Decimal) -> Decimal:
    """Calculate the price including tax.

    Args:
        price (Decimal): The original price of the item.
        tax_rate (Decimal): The tax rate as a percentage.

    Returns:
        Decimal: The price including tax, rounded to two decimal places.
    """
    tax_amount = calculate_tax(price, tax_rate)
    return (price + tax_amount).quantize(Decimal('0.00'), rounding=ROUND_HALF_UP)

def calculate_line_price(price: Decimal, qty: Decimal) -> Decimal:
    """Calculate the total price for a line item.

    Args:
        price (Decimal): The price of a single item.
        qty (Decimal): The quantity of the item.

    Returns:
        Decimal: The total price for the line item.
    """
    return price * qty

def apply_discount(line_price: Decimal, discount_rate: Decimal) -> Decimal:
    """Apply a discount to a line price.

    Args:
        line_price (Decimal): The original line price.
        discount_rate (Decimal): The discount rate as a percentage.

    Returns:
        Decimal: The discounted line price.
    """
    discount = line_price * discount_rate
    return line_price - discount

def cart_total(items: List[Dict[str, Decimal]], tax_rate: Decimal) -> Decimal:
    """Calculate the total price of items in the cart including tax.

    Args:
        items (List[Dict[str, Decimal]]): A list of items, where each item is a dictionary
            containing 'sku', 'price', and 'qty'.
        tax_rate (Decimal): The tax rate as a percentage.

    Returns:
        Decimal: The total price including tax, rounded to two decimal places.
    """
    aggregated_items = {}
    
    for item in items:
        sku = item['sku']
        price = Decimal(item['price'])
        qty = item['qty']
        
        if sku in aggregated_items:
            aggregated_items[sku]['qty'] += qty
        else:
            aggregated_items[sku] = {'price': price, 'qty': qty}
    
    total = Decimal('0')
    
    for sku, item in aggregated_items.items():
        price = item['price']
        qty = item['qty']
        
        line_price = calculate_line_price(price, qty)
        
        if qty >= 10:
            line_price = apply_discount(line_price, Decimal('0.10'))
        
        total += line_price
    
    subtotal = total
    return price_including_tax(subtotal, tax_rate)
