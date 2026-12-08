import unittest
import tempfile
import json
from make_shop_examples import make_shop_examples

class TestMakeShopExamples(unittest.TestCase):
    def test_deterministic_output(self):
        expected_output = [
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

        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            make_shop_examples(temp_file.name)
            temp_file.seek(0)
            actual_output = json.load(temp_file)

        self.assertEqual(actual_output, expected_output)

    def test_repeated_generation_with_same_seed(self):
        with tempfile.NamedTemporaryFile(delete=False) as temp_file1:
            make_shop_examples(temp_file1.name)
            temp_file1.seek(0)
            output1 = json.load(temp_file1)

        with tempfile.NamedTemporaryFile(delete=False) as temp_file2:
            make_shop_examples(temp_file2.name)
            temp_file2.seek(0)
            output2 = json.load(temp_file2)

        self.assertEqual(output1, output2)

if __name__ == '__main__':
    unittest.main()
