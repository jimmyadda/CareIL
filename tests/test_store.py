import sqlite3
import unittest

from package.database import DatabaseManager
from package.store import (
    StoreError, add_pickup_location, add_product, create_order, find_product,
    pickup_locations, public_products,
)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(':memory:')
        self.conn.row_factory = sqlite3.Row
        DatabaseManager.ensure_store_schema(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_defaults_are_seeded_once(self):
        DatabaseManager.ensure_store_schema(self.conn)
        self.assertEqual(len(public_products(self.conn)), 3)
        self.assertEqual(find_product(self.conn, 'breathing-kit')['total'], 194)

    def test_admin_can_add_hidden_test_product(self):
        add_product(self.conn, {
            'code': 'test-payment', 'name': 'בדיקת סליקה CareIL',
            'description': '', 'kind': 'test', 'price': '1', 'shipping': '0',
            'is_test': '1', 'is_public': '1',
        })
        self.assertIsNone(find_product(self.conn, 'test-payment'))
        product = find_product(self.conn, 'test-payment', include_private=True)
        self.assertEqual(product['total'], 1)

    def test_duplicate_code_is_rejected(self):
        with self.assertRaises(StoreError):
            add_product(self.conn, {
                'code': 'breathing-kit', 'name': 'Duplicate', 'kind': 'test',
                'price': '1', 'shipping': '0', 'is_test': '1',
            })

    def test_pickup_is_seeded_and_removes_shipping(self):
        locations = pickup_locations(self.conn)
        self.assertEqual(locations[0]['address'], 'שחף 22')
        product = find_product(self.conn, 'breathing-kit')
        order = create_order(
            self.conn, token_hash='pickup-token', product=product,
            customer={'full_name': 'Test User', 'email': 'test@example.com',
                      'phone': '0500000000'},
            fulfillment_method='pickup',
            pickup_location_id=locations[0]['pickup_location_id'])
        self.assertEqual(order['shipping'], 0)
        self.assertEqual(order['total'], 159)

    def test_admin_can_add_another_pickup_location(self):
        add_pickup_location(self.conn, {
            'code': 'haifa-office', 'name': 'איסוף מחיפה',
            'address': 'רחוב לדוגמה 1', 'city': 'חיפה',
        })
        self.assertEqual(len(pickup_locations(self.conn)), 2)


if __name__ == '__main__':
    unittest.main()
