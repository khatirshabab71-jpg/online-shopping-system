"""
ShopNow - Online Shopping System
Admin Management Backend Module (Pure Python + MySQL)
Includes product management, status updating, review moderation, and email alerts.
"""

import re
from urllib.parse import urlparse
from database import execute_query, get_db_connection
from auth import (
    verify_password, hash_password, create_session,
    check_login_rate_limit, record_login_attempt
)
import email_service

ALLOWED_PAYMENT_STATUSES = {'Unpaid', 'Paid', 'Refunded'}

def _slugify(name: str) -> str:
    slug = re.sub(r'[^a-z0-9]+', '-', (name or '').strip().lower()).strip('-')
    return slug[:120] or 'category'

def log_admin_action(admin_id: int, admin_username: str, action: str, target_type: str, target_id=None, details: str = None):
    """Records administrative actions in admin_audit_log. Never logs secrets or tokens."""
    execute_query(
        """INSERT INTO admin_audit_log (admin_id, admin_username, action, target_type, target_id, details)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (
            admin_id,
            (admin_username or 'admin')[:50],
            (action or '')[:80],
            (target_type or '')[:50],
            str(target_id)[:64] if target_id is not None else None,
            (details or '')[:255] if details else None
        ),
        commit=True
    )

def get_audit_log(limit: int = 50):
    """Retrieves recent admin audit log entries."""
    try:
        lim = max(1, min(200, int(limit)))
    except (ValueError, TypeError):
        lim = 50
    return execute_query(
        """SELECT audit_id, admin_id, admin_username, action, target_type, target_id, details, created_at
           FROM admin_audit_log
           ORDER BY audit_id DESC
           LIMIT %s""",
        (lim,),
        fetchall=True
    )

def add_category(data: dict, admin_id: int = None, admin_username: str = 'admin'):
    """Creates a new product category with a unique slug."""
    name = str(data.get('categoryName') or data.get('category_name') or '').strip()
    if not name or len(name) < 2 or len(name) > 100:
        return {'success': False, 'message': 'Category name must be between 2 and 100 characters.'}
    slug = _slugify(str(data.get('slug') or name))
    cat_id = execute_query(
        "INSERT INTO categories (category_name, slug) VALUES (%s, %s)",
        (name, slug),
        commit=True
    )
    if not cat_id:
        return {'success': False, 'message': 'Could not create category (name or slug may already exist).'}
    log_admin_action(admin_id, admin_username, 'category_create', 'category', cat_id, f"Created category '{name}'")
    return {'success': True, 'message': 'Category created successfully.', 'category_id': cat_id, 'slug': slug}

def update_category(data: dict, admin_id: int = None, admin_username: str = 'admin'):
    """Updates an existing category name and slug."""
    try:
        cat_id = int(data.get('categoryId') or data.get('category_id'))
    except (ValueError, TypeError):
        return {'success': False, 'message': 'Valid category ID is required.'}
    name = str(data.get('categoryName') or data.get('category_name') or '').strip()
    if not name or len(name) < 2 or len(name) > 100:
        return {'success': False, 'message': 'Category name must be between 2 and 100 characters.'}
    slug = _slugify(str(data.get('slug') or name))
    res = execute_query(
        "UPDATE categories SET category_name = %s, slug = %s WHERE category_id = %s",
        (name, slug, cat_id),
        commit=True
    )
    if res is None:
        return {'success': False, 'message': 'Could not update category in database.'}
    log_admin_action(admin_id, admin_username, 'category_update', 'category', cat_id, f"Updated category to '{name}'")
    return {'success': True, 'message': 'Category updated successfully.'}

def restore_product(product_id: int, admin_id: int = None, admin_username: str = 'admin'):
    """Restores a previously archived/deactivated product."""
    try:
        p_id = int(product_id)
    except (ValueError, TypeError):
        return {'success': False, 'message': 'Valid product ID is required.'}
    res = execute_query("UPDATE products SET is_active = 1 WHERE product_id = %s", (p_id,), commit=True)
    if res is None:
        return {'success': False, 'message': 'Failed to restore product in database.'}
    log_admin_action(admin_id, admin_username, 'product_restore', 'product', p_id, 'Restored product to active catalog')
    return {'success': True, 'message': 'Product restored to active catalog.'}

def update_payment_status(order_id: int, payment_status: str, admin_id: int = None, admin_username: str = 'admin'):
    """Updates payment collection status separately from fulfillment/delivery status."""
    if payment_status not in ALLOWED_PAYMENT_STATUSES:
        return {'success': False, 'message': f"Invalid payment status. Must be one of: {', '.join(sorted(ALLOWED_PAYMENT_STATUSES))}"}
    try:
        if isinstance(order_id, bool) or isinstance(order_id, float):
            raise ValueError()
        o_id = int(order_id)
        if o_id <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        return {'success': False, 'message': 'Invalid order ID format.'}
    existing = execute_query("SELECT order_id FROM orders WHERE order_id = %s", (o_id,), fetchone=True)
    if not existing:
        return {'success': False, 'message': 'Order not found.'}
    res = execute_query("UPDATE orders SET payment_status = %s WHERE order_id = %s", (payment_status, o_id), commit=True)
    if res is None:
        return {'success': False, 'message': 'Failed to update payment status in database.'}
    log_admin_action(admin_id, admin_username, 'payment_status_update', 'order', o_id, f"Payment status set to {payment_status}")
    return {'success': True, 'message': f'Order #{o_id} payment status updated to {payment_status}.'}

ALLOWED_ORDER_TRANSITIONS = {
    'Pending': {'Confirmed', 'Processing', 'Shipped', 'Cancelled'},
    'Confirmed': {'Processing', 'Shipped', 'Cancelled'},
    'Processing': {'Shipped', 'Cancelled'},
    'Shipped': {'Delivered'},
    'Delivered': set(),
    'Cancelled': set()
}

def _is_safe_image_url(url: str) -> bool:
    """Allows only local relative image paths or http(s) URLs."""
    if not url:
        return False
    u = url.strip()
    if u.startswith(('images/', '/images/')) and '..' not in u:
        return True
    parsed = urlparse(u)
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc)

def get_admin_username(admin_id: int) -> str:
    """Returns admin username for audit trails."""
    row = execute_query("SELECT username FROM admins WHERE admin_id = %s", (admin_id,), fetchone=True)
    return row['username'] if row and row.get('username') else 'admin'

def admin_login(data: dict, ip_address: str = '127.0.0.1', user_agent: str = ''):
    """
    Authenticates administrator access against the admins table in MySQL with rate limiting.
    Creates a server-managed admin session upon success.
    """
    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return {'success': False, 'message': 'Username and password are required.'}

    identifier = f"admin:{username.lower()}"
    allowed, rate_msg = check_login_rate_limit(identifier, ip_address or '127.0.0.1')
    if not allowed:
        return {'success': False, 'message': rate_msg}

    db_admin = execute_query(
        "SELECT admin_id, username, password FROM admins WHERE username = %s",
        (username,),
        fetchone=True
    )

    if not db_admin:
        record_login_attempt(identifier, ip_address or '127.0.0.1', success=False)
        return {'success': False, 'message': 'Invalid administrator credentials.'}

    stored_hash = db_admin.get('password', '')
    if not verify_password(password, stored_hash):
        record_login_attempt(identifier, ip_address or '127.0.0.1', success=False)
        return {'success': False, 'message': 'Invalid administrator credentials.'}

    record_login_attempt(identifier, ip_address or '127.0.0.1', success=True)

    # Auto-upgrade password to modern scrypt hash if stored in legacy or plaintext format
    if not stored_hash.startswith('scrypt$'):
        new_hash = hash_password(password)
        execute_query("UPDATE admins SET password = %s WHERE admin_id = %s", (new_hash, db_admin['admin_id']), commit=True)

    token = create_session(db_admin['admin_id'], role='admin', ip_address=ip_address, user_agent=user_agent)
    if not token:
        return {'success': False, 'message': 'Database error: Could not create admin session.'}

    return {
        'success': True,
        'message': 'Admin authenticated successfully.',
        'token': token,
        'admin': {
            'username': db_admin['username'],
            'role': 'Administrator'
        }
    }

def get_dashboard_metrics():
    """
    Calculates actual database metrics directly from MySQL tables:
    Total active products, registered users, customer orders, total sales, pending orders, and low-stock alerts.
    """
    res_products = execute_query("SELECT COUNT(*) AS total FROM products WHERE is_active = 1", fetchone=True)
    res_users = execute_query("SELECT COUNT(*) AS total FROM users", fetchone=True)
    res_orders = execute_query("SELECT COUNT(*) AS total FROM orders", fetchone=True)
    res_sales = execute_query("SELECT COALESCE(SUM(total_amount), 0) AS total FROM orders WHERE order_status != 'Cancelled'", fetchone=True)
    res_pending = execute_query("SELECT COUNT(*) AS total FROM orders WHERE order_status = 'Pending'", fetchone=True)
    res_low_stock = execute_query("SELECT COUNT(*) AS total FROM products WHERE stock < 5 AND is_active = 1", fetchone=True)
    res_reviews = execute_query("SELECT COUNT(*) AS total FROM reviews", fetchone=True)

    if res_products is None or res_users is None:
        return None

    return {
        'total_products': res_products['total'] if res_products else 0,
        'total_users': res_users['total'] if res_users else 0,
        'total_orders': res_orders['total'] if res_orders else 0,
        'total_sales': round(float(res_sales['total']), 2) if res_sales else 0.0,
        'pending_orders': res_pending['total'] if res_pending else 0,
        'low_stock': res_low_stock['total'] if res_low_stock else 0,
        'total_reviews': res_reviews['total'] if res_reviews else 0
    }

def get_admin_products(search_query=None):
    """
    Retrieves all inventory products (including deactivated ones) for admin management.
    """
    query = """
        SELECT p.product_id, p.category_id, p.product_name, p.description, 
               p.price, p.discount, p.stock, p.rating, p.image, p.is_active, p.created_at,
               c.category_name 
        FROM products p 
        LEFT JOIN categories c ON p.category_id = c.category_id
    """
    params = []
    if search_query and search_query.strip():
        q = f"%{search_query.strip()}%"
        query += " WHERE p.product_name LIKE %s OR c.category_name LIKE %s"
        params.extend([q, q])

    query += " ORDER BY p.product_id DESC"
    products = execute_query(query, tuple(params), fetchall=True)
    if products is None:
        return None
    for p in products:
        p['id'] = p['product_id']
        p['name'] = p['product_name']
    return products

def add_product(data: dict):
    """
    Adds a new product to store inventory in MySQL.
    """
    name = str(data.get('productName', '')).strip()
    try:
        category_id = int(data.get('categoryId', 1))
        price = float(data.get('price', 0))
        discount = int(data.get('discount', 0))
        stock = int(data.get('stock', 0))
        rating = float(data.get('rating', 4.5))
    except (ValueError, TypeError):
        return {'success': False, 'message': 'Invalid numeric product input values.'}

    image = str(data.get('image', '')).strip() or 'images/phone.jpg'
    description = str(data.get('description', '')).strip()

    if not name or price <= 0 or stock < 0:
        return {'success': False, 'message': 'Product name, valid price (>0), and stock (>=0) are required.'}
    if discount < 0 or discount > 100:
        return {'success': False, 'message': 'Discount must be between 0 and 100.'}
    if rating < 1.0 or rating > 5.0:
        return {'success': False, 'message': 'Rating must be between 1.0 and 5.0.'}
    if not _is_safe_image_url(image):
        return {'success': False, 'message': 'Image must be a local images/... path or http(s) URL.'}

    prod_id = execute_query(
        """INSERT INTO products (category_id, product_name, description, price, discount, stock, rating, image, is_active) 
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)""",
        (category_id, name, description, price, discount, stock, rating, image),
        commit=True
    )

    if not prod_id:
        return {'success': False, 'message': 'Failed to insert product into database.'}

    return {'success': True, 'message': 'Product added successfully!', 'product_id': prod_id}

def update_product(data: dict):
    """
    Updates existing product properties in MySQL.
    """
    try:
        product_id = int(data.get('productId'))
        category_id = int(data.get('categoryId', 1))
        price = float(data.get('price', 0))
        discount = int(data.get('discount', 0))
        stock = int(data.get('stock', 0))
        rating = float(data.get('rating', 4.5))
        is_active = 1 if int(data.get('is_active', 1)) else 0
    except (ValueError, TypeError):
        return {'success': False, 'message': 'Invalid numeric product inputs.'}

    name = str(data.get('productName', '')).strip()
    image = str(data.get('image', '')).strip()
    description = str(data.get('description', '')).strip()

    if not product_id or not name or price <= 0 or stock < 0:
        return {'success': False, 'message': 'Product ID, valid name, price (>0), and stock (>=0) are required.'}
    if discount < 0 or discount > 100:
        return {'success': False, 'message': 'Discount must be between 0 and 100.'}
    if rating < 1.0 or rating > 5.0:
        return {'success': False, 'message': 'Rating must be between 1.0 and 5.0.'}
    if not _is_safe_image_url(image):
        return {'success': False, 'message': 'Image must be a local images/... path or http(s) URL.'}

    res = execute_query(
        """UPDATE products 
           SET category_id = %s, product_name = %s, description = %s, 
               price = %s, discount = %s, stock = %s, rating = %s, image = %s, is_active = %s 
           WHERE product_id = %s""",
        (category_id, name, description, price, discount, stock, rating, image, is_active, product_id),
        commit=True
    )

    if res is None:
        return {'success': False, 'message': 'Failed to update product in database.'}

    return {'success': True, 'message': 'Product updated successfully!'}

def delete_product(product_id: int):
    """
    Deactivates a product (soft delete) to preserve historical order records and receipts.
    """
    try:
        p_id = int(product_id)
    except (ValueError, TypeError):
        return {'success': False, 'message': 'Valid product ID is required.'}

    res = execute_query(
        "UPDATE products SET is_active = 0 WHERE product_id = %s",
        (p_id,),
        commit=True
    )

    if res is None:
        return {'success': False, 'message': 'Failed to deactivate product in database.'}

    return {'success': True, 'message': 'Product deactivated successfully. Historical order items remain intact.'}

def get_admin_users(search_query=None):
    """
    Retrieves registered customer directory from MySQL.
    Never exposes passwords or password hashes.
    """
    query = "SELECT user_id, name, email, phone, address, is_verified, created_at FROM users"
    params = []
    if search_query and search_query.strip():
        q = f"%{search_query.strip()}%"
        query += " WHERE name LIKE %s OR email LIKE %s"
        params.extend([q, q])

    query += " ORDER BY user_id DESC"
    users = execute_query(query, tuple(params), fetchall=True)
    if users is None:
        return None
    for u in users:
        u['is_verified'] = bool(u.get('is_verified', 0))
    return users

def get_admin_orders(status_filter=None, search_query=None):
    """
    Retrieves all customer orders with buyer contact info from MySQL.
    """
    query = """
        SELECT o.order_id, o.user_id, o.subtotal, o.shipping_fee, o.total_amount,
               o.payment_method, o.payment_status, o.shipping_address, o.order_status, o.order_date,
               COALESCE(o.customer_name, u.name) AS customer_name,
               COALESCE(o.customer_email, u.email) AS customer_email,
               COALESCE(o.customer_phone, u.phone) AS customer_phone
        FROM orders o
        JOIN users u ON o.user_id = u.user_id
    """
    where_clauses = []
    params = []

    if status_filter and status_filter != 'all':
        where_clauses.append("o.order_status = %s")
        params.append(status_filter)

    if search_query and search_query.strip():
        q = f"%{search_query.strip()}%"
        where_clauses.append("(o.order_id LIKE %s OR u.name LIKE %s)")
        params.extend([q, q])

    if where_clauses:
        query += " WHERE " + " AND ".join(where_clauses)

    query += " ORDER BY o.order_date DESC"
    orders = execute_query(query, tuple(params), fetchall=True)
    if orders is None:
        return None

    for o in orders:
        items = execute_query(
            """SELECT oi.order_item_id, oi.product_id, oi.quantity, oi.price,
                      COALESCE(oi.product_name, p.product_name) AS product_name,
                      COALESCE(oi.product_sku, p.sku) AS product_sku
               FROM order_items oi
               LEFT JOIN products p ON oi.product_id = p.product_id
               WHERE oi.order_id = %s""",
            (o['order_id'],),
            fetchall=True
        )
        o['items'] = items if items else []

    return orders

def update_order_status(order_id: int, new_status: str, admin_username: str = 'admin', notes: str = None):
    """
    Updates customer order status with transition checks and atomic audit logging.
    Restores stock exactly once when cancelling a pre-shipment order.
    """
    valid_statuses = list(ALLOWED_ORDER_TRANSITIONS.keys())
    if new_status not in valid_statuses:
        return {'success': False, 'message': f'Invalid status. Must be one of: {", ".join(valid_statuses)}'}

    try:
        if isinstance(order_id, bool) or isinstance(order_id, float):
            raise ValueError()
        o_id = int(order_id)
        if o_id <= 0:
            raise ValueError()
    except (ValueError, TypeError):
        return {'success': False, 'message': 'Invalid order ID format.'}

    conn = get_db_connection()
    if not conn:
        return {'success': False, 'message': 'Database connection error.'}

    cursor = None
    try:
        conn.autocommit = False
        cursor = conn.cursor(dictionary=True)

        cursor.execute(
            """SELECT o.order_id, o.order_status, u.name, u.email
               FROM orders o
               JOIN users u ON o.user_id = u.user_id
               WHERE o.order_id = %s
               FOR UPDATE""",
            (o_id,)
        )
        order_info = cursor.fetchone()
        if not order_info:
            conn.rollback()
            cursor.close()
            conn.close()
            return {'success': False, 'message': 'Order not found.'}

        current_status = order_info['order_status']
        if current_status == new_status:
            conn.rollback()
            cursor.close()
            conn.close()
            return {'success': True, 'message': f'Order #{o_id} is already {new_status}.'}

        if new_status not in ALLOWED_ORDER_TRANSITIONS.get(current_status, set()):
            conn.rollback()
            cursor.close()
            conn.close()
            return {
                'success': False,
                'message': f'Invalid status transition: cannot change order from {current_status} to {new_status}.'
            }

        # Restore stock exactly once on cancellation before shipment
        if new_status == 'Cancelled' and current_status in ('Pending', 'Confirmed', 'Processing'):
            cursor.execute(
                "SELECT product_id, quantity FROM order_items WHERE order_id = %s ORDER BY product_id ASC",
                (o_id,)
            )
            for item in cursor.fetchall():
                cursor.execute(
                    "UPDATE products SET stock = stock + %s WHERE product_id = %s",
                    (item['quantity'], item['product_id'])
                )

        # Update order status
        cursor.execute("UPDATE orders SET order_status = %s WHERE order_id = %s", (new_status, o_id))

        # Record in order_status_history audit trail
        safe_notes = str(notes).strip()[:255] if notes else f"Status changed from {current_status} to {new_status}"
        cursor.execute(
            """INSERT INTO order_status_history (order_id, status, changed_by, notes)
               VALUES (%s, %s, %s, %s)""",
            (o_id, new_status, admin_username, safe_notes)
        )

        conn.commit()
        cursor.close()
        conn.close()

        # Notify customer by email after commit succeeds
        email_service.send_order_status_update_email(
            order_info['email'],
            order_info['name'],
            o_id,
            new_status,
            safe_notes
        )

        return {'success': True, 'message': f'Order #{o_id} status updated to {new_status}. Customer notified.'}
    except Exception:
        try:
            conn.rollback()
            if cursor:
                cursor.close()
            conn.close()
        except Exception:
            pass
        return {'success': False, 'message': 'Failed to update order status in database.'}
