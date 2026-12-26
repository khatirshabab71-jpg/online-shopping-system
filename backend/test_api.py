"""
ShopNow - Online Shopping System
Automated Test Suite for API Logic, Security, and Database Rules
"""

import os
import sys
import unittest
import decimal
import datetime
import json
import hashlib
import time

# Ensure backend folder is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import auth
from server import CustomJSONEncoder
import config
import email_service

class ShopNowSecurityAndLogicTests(unittest.TestCase):

    def test_scrypt_password_hashing_and_verification(self):
        """Verify that password hashing uses scrypt, generates unique salts, and verifies correctly."""
        password = "SecurePassword123!"
        hash1 = auth.hash_password(password)
        hash2 = auth.hash_password(password)

        # Output format should be scrypt$<salt_hex>$<hash_hex>
        self.assertTrue(hash1.startswith("scrypt$"), "Hash should start with scrypt$")
        self.assertTrue(hash2.startswith("scrypt$"), "Hash should start with scrypt$")
        self.assertNotEqual(hash1, hash2, "Unique random salt per password must produce distinct hashes")

        # Verification tests
        self.assertTrue(auth.verify_password(password, hash1), "Correct password must verify against hash1")
        self.assertTrue(auth.verify_password(password, hash2), "Correct password must verify against hash2")
        self.assertFalse(auth.verify_password("WrongPassword", hash1), "Incorrect password must fail verification")
        self.assertFalse(auth.verify_password("", hash1), "Empty password must fail verification")

    def test_legacy_password_compatibility(self):
        """Verify that legacy SHA-256 seed passwords can still verify for smooth migration."""
        legacy_salt = "ShopNowUniversityProject2026"
        legacy_sha = hashlib.sha256(("123456" + legacy_salt).encode('utf-8')).hexdigest()

        self.assertTrue(auth.verify_password("123456", legacy_sha), "Legacy salted SHA-256 must verify")
        self.assertFalse(auth.verify_password("wrong", legacy_sha), "Wrong password must fail")

        # Legacy plaintext fallback must be rejected (no plaintext passwords accepted)
        self.assertFalse(auth.verify_password("admin123", "admin123"), "Plaintext password comparison must be rejected")

    def test_password_strength_validator(self):
        """Verify OWASP strong password requirements enforcement."""
        # Short password (< 8 chars)
        ok, msg = auth.validate_password_strength("Pass1!")
        self.assertFalse(ok)
        self.assertIn("at least 8 characters", msg)

        # Missing uppercase
        ok, msg = auth.validate_password_strength("password123!")
        self.assertFalse(ok)
        self.assertIn("uppercase letter", msg)

        # Missing lowercase
        ok, msg = auth.validate_password_strength("PASSWORD123!")
        self.assertFalse(ok)
        self.assertIn("lowercase letter", msg)

        # Missing number
        ok, msg = auth.validate_password_strength("Password!@#")
        self.assertFalse(ok)
        self.assertIn("numeric digit", msg)

        # Missing special character
        ok, msg = auth.validate_password_strength("Password123")
        self.assertFalse(ok)
        self.assertIn("special character", msg)

        # Strong valid password
        ok, msg = auth.validate_password_strength("ShopNow#2026Secure")
        self.assertTrue(ok)
        self.assertEqual(msg, "")

    def test_email_validation(self):
        """Verify RFC-compliant email regex validation."""
        self.assertTrue(auth.validate_email("test@example.com"))
        self.assertTrue(auth.validate_email("student.university@sub.domain.edu"))
        self.assertFalse(auth.validate_email("invalid-email"))
        self.assertFalse(auth.validate_email("@missing-user.com"))
        self.assertFalse(auth.validate_email("user@no-tld"))
        self.assertFalse(auth.validate_email(""))

    def test_login_rate_limiting_defense(self):
        """Verify that repeated failed login attempts trigger the brute-force lockout."""
        test_ip = "192.168.1.99"
        test_user = "brute_target@example.com"

        # Initially, rate limit check should pass
        allowed, msg = auth.check_login_rate_limit(test_user, test_ip)
        self.assertTrue(allowed, "Initial login should be permitted")

        # Record 5 consecutive failed login attempts
        for _ in range(5):
            auth.record_login_attempt(test_user, test_ip, success=False)

        # 6th attempt must be blocked by rate limiter
        allowed, msg = auth.check_login_rate_limit(test_user, test_ip)
        self.assertFalse(allowed, "After 5 failed attempts, login must be locked out")
        self.assertIn("Too many failed login attempts", msg)

    def test_custom_json_encoder(self):
        """Verify CustomJSONEncoder handles Decimal and datetime without raising TypeError."""
        data = {
            'price': decimal.Decimal('699.99'),
            'created_at': datetime.datetime(2026, 9, 1, 10, 30, 0),
            'order_date': datetime.date(2026, 9, 1),
            'name': 'Smartphone'
        }

        serialized = json.dumps(data, cls=CustomJSONEncoder)
        self.assertIn('"price": 699.99', serialized)
        self.assertIn('"created_at": "2026-09-01T10:30:00"', serialized)
        self.assertIn('"order_date": "2026-09-01"', serialized)

    def test_email_service_templates_and_outbox(self):
        """Verify email notification templates and background outbox logging."""
        outbox_file = email_service.OUTBOX_LOG_FILE

        # Test verification email
        email_service.send_verification_email("customer@shopnow.edu", "Alice", "test_verification_token_123")
        time.sleep(0.1) # Allow thread to log

        # Test password reset email
        email_service.send_password_reset_email("customer@shopnow.edu", "Alice", "test_reset_token_456")
        time.sleep(0.1)

        # Test order placed email
        email_service.send_order_placed_email(
            "customer@shopnow.edu", "Alice", 1001, 714.99, "123 University Ave",
            [{'product_name': 'Pro Wireless Smartphone', 'quantity': 1, 'price': 699.99}]
        )
        time.sleep(0.1)

        self.assertTrue(os.path.exists(outbox_file), "Email outbox log file must be created")
        with open(outbox_file, 'r', encoding='utf-8') as f:
            content = f.read()

        self.assertIn("Verify Your ShopNow Customer Account", content)
        self.assertIn("Reset Your ShopNow Password", content)
        self.assertIn("Order Confirmation #ORD-1001", content)
        self.assertIn("customer@shopnow.edu", content)

    def test_input_validation_rules(self):
        """Verify registration input validation catches short passwords and empty fields."""
        res_empty = auth.register_user({'fullName': '', 'email': 'test@test.com', 'password': '123'})
        self.assertFalse(res_empty['success'])
        self.assertIn('required fields', res_empty['message'])

        res_weak = auth.register_user({
            'fullName': 'John',
            'email': 'valid@test.com',
            'phone': '12345678',
            'password': 'short',
            'address': 'Campus'
        })
        self.assertFalse(res_weak['success'])
        self.assertIn('at least 8 characters', res_weak['message'])

    def test_session_tokens_are_hashed_and_role_scoped(self):
        """Verify create_session stores SHA-256 hash and revoke_all_user_sessions filters by role."""
        from unittest.mock import patch
        with patch.object(auth, 'execute_query', return_value=True) as mock_q:
            raw_token = auth.create_session(7, role='customer', ip_address='1.2.3.4', user_agent='UA')
            self.assertIsNotNone(raw_token)
            stored_params = mock_q.call_args.args[1]
            self.assertNotEqual(stored_params[0], raw_token, "Raw token must not be stored in DB")
            self.assertEqual(stored_params[0], hashlib.sha256(raw_token.encode('utf-8')).hexdigest())

            auth.revoke_all_user_sessions(7, role='customer')
            revoke_sql, revoke_params = mock_q.call_args.args[0], mock_q.call_args.args[1]
            self.assertIn('AND role = %s', revoke_sql)
            self.assertEqual(revoke_params, (7, 'customer'))

    def test_password_reset_uses_minutes_and_resend_cooldown(self):
        """Verify password reset uses 30-min expiry and resend verification enforces cooldown."""
        from unittest.mock import patch
        with patch.object(auth, 'execute_query', return_value={'user_id': 1, 'name': 'A', 'email': 'a@b.com'}), \
             patch.object(auth, '_generate_account_token', return_value='tok') as mock_gen, \
             patch.object(auth.email_service, 'send_password_reset_email'):
            res = auth.request_password_reset('a@b.com')
            self.assertTrue(res['success'])
            self.assertEqual(mock_gen.call_args.kwargs.get('minutes_valid'), config.PASSWORD_RESET_MINUTES)

        recent_time = datetime.datetime.now() - datetime.timedelta(seconds=10)
        with patch.object(auth, 'execute_query', side_effect=[
            {'name': 'A', 'email': 'a@b.com', 'is_verified': 0},
            {'created_at': recent_time}
        ]):
            res = auth.resend_verification_email(1)
            self.assertFalse(res['success'])
            self.assertIn('wait', res['message'].lower())

    def test_strict_positive_int_and_safe_image_url(self):
        """Verify cart rejects bool/float/zero/negative quantities and admin rejects unsafe image URLs."""
        import cart
        import admin
        for bad_qty in (0, -3, 1.5, True, False, '2.5', 'abc'):
            self.assertIsNone(cart._parse_positive_int(bad_qty), f"Should reject {bad_qty!r}")
        self.assertEqual(cart._parse_positive_int(3), 3)
        self.assertEqual(cart._parse_positive_int('4'), 4)

        self.assertTrue(admin._is_safe_image_url('images/phone.jpg'))
        self.assertTrue(admin._is_safe_image_url('https://cdn.example.com/item.png'))
        self.assertFalse(admin._is_safe_image_url('javascript:alert(1)'))
        self.assertFalse(admin._is_safe_image_url('data:image/svg+xml,<svg onload=alert(1)>'))
        self.assertFalse(admin._is_safe_image_url('images/../secret.txt'))

    def test_admin_product_bounds_and_order_transitions(self):
        """Verify product validation bounds and strict order status transitions."""
        import admin
        res_bad_discount = admin.add_product({
            'productName': 'Test', 'price': 10, 'stock': 5, 'discount': 150, 'image': 'images/phone.jpg'
        })
        self.assertFalse(res_bad_discount['success'])
        res_bad_img = admin.add_product({
            'productName': 'Test', 'price': 10, 'stock': 5, 'discount': 0, 'image': 'javascript:alert(1)'
        })
        self.assertFalse(res_bad_img['success'])

        self.assertNotIn('Pending', admin.ALLOWED_ORDER_TRANSITIONS['Delivered'])
        self.assertNotIn('Shipped', admin.ALLOWED_ORDER_TRANSITIONS['Cancelled'])
        self.assertIn('Cancelled', admin.ALLOWED_ORDER_TRANSITIONS['Pending'])

    def test_email_html_escaping_prevents_injection(self):
        """Verify user-supplied values in HTML email templates are escaped."""
        from unittest.mock import patch
        with patch.object(email_service, 'send_email_async') as mock_send:
            email_service.send_order_placed_email(
                'x@example.com', '<script>alert(1)</script>', 99, 50.00,
                '<img src=x onerror=alert(2)>',
                [{'product_name': '<b>Item</b>', 'quantity': 1, 'price': 50.00}]
            )
            html_body = mock_send.call_args.args[2]
            self.assertNotIn('<script>', html_body)
            self.assertIn('&lt;script&gt;', html_body)
            self.assertNotIn('<b>Item</b>', html_body)
            self.assertIn('&lt;b&gt;Item&lt;/b&gt;', html_body)

    def test_decimal_money_helper(self):
        """Verify Decimal rounding avoids floating-point drift."""
        import orders
        self.assertEqual(orders._to_money('19.995'), decimal.Decimal('20.00'))
        self.assertEqual(orders._to_money(0.1) + orders._to_money(0.2), decimal.Decimal('0.30'))

    def test_checkout_idempotency_key_and_duplicate_return(self):
        """Verify invalid checkout keys are rejected and duplicate keys return the existing order."""
        import orders
        from unittest.mock import patch, MagicMock
        bad = orders.create_order(1, {'address': '123 Main St', 'idempotencyKey': 'bad'})
        self.assertFalse(bad['success'])
        self.assertIn('key', bad['message'].lower())

        fake_conn = MagicMock()
        fake_cur = fake_conn.cursor.return_value
        fake_cur.fetchone.return_value = {
            'order_id': 77,
            'subtotal': decimal.Decimal('100.00'),
            'shipping_fee': decimal.Decimal('15.00'),
            'total_amount': decimal.Decimal('115.00')
        }
        with patch.object(orders, 'get_db_connection', return_value=fake_conn):
            res = orders.create_order(1, {'address': '123 Main St', 'idempotencyKey': 'valid_key_123456'})
            self.assertTrue(res['success'])
            self.assertTrue(res.get('duplicate'))
            self.assertEqual(res['order_id'], 77)
            self.assertEqual(res['total_amount'], 115.00)

    def test_admin_payment_status_and_category_validation(self):
        """Verify separate payment status validation and category slugification."""
        import admin
        from unittest.mock import patch
        self.assertFalse(admin.update_payment_status(1, 'InvalidStatus')['success'])
        self.assertEqual(admin._slugify('Home & Kitchen!'), 'home-kitchen')
        with patch.object(admin, 'execute_query', return_value=12), \
             patch.object(admin, 'log_admin_action') as mock_log:
            res = admin.add_category({'categoryName': 'Smart Home'}, admin_id=1, admin_username='owner')
            self.assertTrue(res['success'])
            self.assertEqual(res['slug'], 'smart-home')
            mock_log.assert_called_once()

    def test_register_and_reset_rate_limiting(self):
        """Verify generic action rate limiter blocks repeated register/reset requests."""
        test_ip = '10.0.0.77'
        target = 'flood@example.com'
        for _ in range(5):
            auth.record_login_attempt(f"reset:{target}", test_ip, success=True)
        allowed, msg = auth.check_action_rate_limit('reset', target, test_ip, max_attempts=5, window_minutes=15)
        self.assertFalse(allowed)
        self.assertIn('Too many requests', msg)

    def test_email_outbox_duplicate_skip_and_no_false_sent(self):
        """Verify duplicate dedup_key skips resend and failed SMTP never marks sent."""
        from unittest.mock import patch
        with patch.object(email_service, '_record_outbox_row', return_value='duplicate'), \
             patch.object(email_service, '_send_smtp_now') as mock_smtp:
            email_service._send_smtp_worker('a@b.com', 'Subj', '<p>Hi</p>', 'Hi', email_type='welcome', dedup_key='welcome:a@b.com')
            mock_smtp.assert_not_called()

        with patch.object(email_service, '_record_outbox_row', return_value=42), \
             patch.object(email_service, 'SMTP_HOST', 'smtp.example.com'), \
             patch.object(email_service, 'SMTP_USER', 'user'), \
             patch.object(email_service, '_send_smtp_now', return_value=(False, 'SMTPException')), \
             patch.object(email_service, '_update_outbox_result') as mock_upd:
            email_service._send_smtp_worker('a@b.com', 'Subj', '<p>Hi</p>', 'Hi', email_type='order_placed', dedup_key='order_placed:9')
            mock_upd.assert_called_once_with(42, sent=False, error_msg='SMTPException')

if __name__ == '__main__':
    unittest.main()
