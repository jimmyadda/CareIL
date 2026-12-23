"""Business helpers for CareIL's one-time product catalogue and orders."""

import re
import sqlite3

from package.database import DatabaseManager


class StoreError(ValueError):
    pass


def product_offer(row):
    price = round(float(row['price']), 2)
    shipping = round(float(row['shipping']), 2)
    income = [{
        'description': row['name'], 'quantity': 1, 'price': price,
        'currency': row['currency'], 'vatType': 2,
    }]
    if shipping:
        income.append({
            'description': 'משלוח בישראל', 'quantity': 1, 'price': shipping,
            'currency': row['currency'], 'vatType': 2,
        })
    return {
        'product_id': row['product_id'], 'code': row['code'],
        'name': row['name'], 'description': row['description'] or '',
        'kind': row['kind'], 'subtotal': price, 'shipping': shipping,
        'total': round(price + shipping, 2), 'currency': row['currency'],
        'image_url': row['image_url'] or '', 'income': income,
    }


def public_products(conn):
    return [product_offer(row) for row in
            DatabaseManager.list_store_products(conn, public_only=True)]


def admin_products(conn):
    return DatabaseManager.list_store_products(conn, public_only=False)


def pickup_locations(conn, *, active_only=True):
    return DatabaseManager.list_store_pickup_locations(
        conn, active_only=active_only)


def add_pickup_location(conn, form):
    code = str(form.get('code') or '').strip().lower()
    name = str(form.get('name') or '').strip()
    address = str(form.get('address') or '').strip()
    city = str(form.get('city') or '').strip()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,63}', code):
        raise StoreError('קוד נקודת האיסוף יכול לכלול אותיות אנגליות, מספרים ומקפים בלבד.')
    if not name or not address or not city:
        raise StoreError('נא למלא שם, כתובת ועיר לנקודת האיסוף.')
    try:
        return DatabaseManager.create_store_pickup_location(
            conn, code=code, name=name, address=address, city=city)
    except sqlite3.IntegrityError as error:
        raise StoreError('כבר קיימת נקודת איסוף עם הקוד הזה.') from error


def find_product(conn, code, *, include_private=False):
    row = DatabaseManager.get_store_product(
        conn, str(code or '').strip(), include_private=include_private)
    return product_offer(row) if row else None


def add_product(conn, form):
    code = str(form.get('code') or '').strip().lower()
    name = str(form.get('name') or '').strip()
    description = str(form.get('description') or '').strip()
    kind = str(form.get('kind') or '').strip().lower()
    image_url = str(form.get('image_url') or '').strip()
    is_test = form.get('is_test') == '1'
    is_public = form.get('is_public') == '1' and not is_test
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,63}', code):
        raise StoreError('קוד מוצר יכול לכלול אותיות אנגליות קטנות, מספרים ומקפים בלבד.')
    if not name or kind not in {'physical', 'license', 'service', 'test'}:
        raise StoreError('נא למלא שם ולבחור סוג מוצר תקין.')
    try:
        price = round(float(form.get('price', '')), 2)
        shipping = round(float(form.get('shipping', '0')), 2)
    except (TypeError, ValueError) as error:
        raise StoreError('נא להזין מחיר ומשלוח תקינים.') from error
    if price <= 0 or shipping < 0:
        raise StoreError('המחיר חייב להיות גדול מאפס והמשלוח אינו יכול להיות שלילי.')
    try:
        return DatabaseManager.create_store_product(
            conn, code=code, name=name, description=description, kind=kind,
            price=price, shipping=shipping, image_url=image_url,
            is_public=is_public, is_test=is_test)
    except sqlite3.IntegrityError as error:
        raise StoreError('כבר קיים מוצר עם הקוד הזה.') from error


def create_order(conn, *, token_hash, product, customer,
                 fulfillment_method='delivery', pickup_location_id=None):
    pickup_location = None
    if product['kind'] == 'physical':
        if fulfillment_method == 'pickup':
            pickup_location = DatabaseManager.get_store_pickup_location(
                conn, pickup_location_id)
            if not pickup_location:
                raise StoreError('נא לבחור נקודת איסוף תקינה.')
        elif fulfillment_method != 'delivery':
            raise StoreError('נא לבחור משלוח או איסוף עצמי.')
    else:
        fulfillment_method = 'digital'
    order_id = DatabaseManager.create_store_order(
        conn, public_token_hash=token_hash, product=product,
        full_name=customer['full_name'], email=customer['email'],
        phone=customer['phone'], address=customer.get('address', ''),
        city=customer.get('city', ''), postal_code=customer.get('postal_code', ''),
        fulfillment_method=fulfillment_method, pickup_location=pickup_location)
    shipping = product['shipping'] if fulfillment_method == 'delivery' else 0
    income = [dict(product['income'][0])]
    if shipping:
        income.append(dict(product['income'][1]))
    return {
        'order_id': order_id, 'subtotal': product['subtotal'],
        'shipping': shipping, 'total': round(product['subtotal'] + shipping, 2),
        'currency': product['currency'], 'income': income,
        'fulfillment_method': fulfillment_method,
    }


def save_checkout(conn, *, order_id, provider_session_id, checkout_url):
    DatabaseManager.save_store_checkout(
        conn, order_id=order_id, provider_session_id=provider_session_id,
        checkout_url=checkout_url)


def order_by_token_hash(conn, token_hash):
    return DatabaseManager.get_store_order_by_token_hash(conn, token_hash)
