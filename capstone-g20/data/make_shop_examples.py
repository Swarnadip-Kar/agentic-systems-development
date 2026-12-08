import json
import sys

def make_shop_examples(output_path):
    examples = [
        {
            "cart": [
                {"sku": "A1", "price": 10.00, "qty": 2}
            ],
            "tax_rate": 5.00
        },
        {
            "cart": [
                {"sku": "B2", "price": 20.00, "qty": 1},
                {"sku": "C3", "price": 15.00, "qty": 3}
            ],
            "tax_rate": 10.00
        },
        {
            "cart": [
                {"sku": "D4", "price": 5.00, "qty": 10}
            ],
            "tax_rate": 0.00
        }
    ]

    with open(output_path, 'w') as f:
        json.dump(examples, f, indent=4)

if __name__ == '__main__':
    default_output_path = 'data/shop_examples.json'
    output_path = sys.argv[1] if len(sys.argv) > 1 else default_output_path
    make_shop_examples(output_path)
