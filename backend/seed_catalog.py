"""
ShopNow - Safe Sample Catalog Seeder (Categories + 18 Products)
Populates the 6 store categories and 18 products using existing images in frontend/images/.
Safe to re-run: skips categories/products that already exist; never touches users/admins/orders.

Usage (PowerShell, with DB_* env vars set):
    python backend/seed_catalog.py
"""

import config
from database import get_db_connection

config.DB_CONFIG["connection_timeout"] = 30

CATEGORIES = [
    (1, "Electronics", "electronics"),
    (2, "Laptops & Computing", "laptops-computing"),
    (3, "Fashion & Apparel", "fashion-apparel"),
    (4, "Accessories", "accessories"),
    (5, "Home & Kitchen", "home-kitchen"),
    (6, "Sports & Outdoor", "sports-outdoor"),
]

PRODUCTS = [
    (1, 1, "Pro Wireless Smartphone 128GB", "Experience cutting-edge smartphone technology with high-resolution camera system, long-lasting battery, and superfast processing power.", 699.99, 15, 15, 4.5, "images/phone.jpg", "SN-ELEC-001"),
    (2, 2, "UltraBook Slim 15 Pro Core i7", "Lightweight ultra-performance laptop designed for software development, graphic creation, and multi-tasking productivity.", 1199.00, 0, 8, 4.9, "images/laptop.jpg", "SN-LAPT-002"),
    (3, 4, "Active Noise Cancelling Wireless Headphones", "Immersive sound quality with active noise cancellation, built-in HD microphone, and 30-hour playback battery life.", 149.99, 20, 25, 4.2, "images/headphones.jpg", "SN-ACCS-003"),
    (4, 4, "Smart Fitness Watch Series 5", "Track heart rate, daily steps, sleep patterns, and sports activities with water-resistant sleek OLED touchscreen.", 89.99, 0, 18, 4.6, "images/watch.jpg", "SN-ACCS-004"),
    (5, 3, "Men Classic Slim Fit Denim Jacket", "Stylish premium denim jacket crafted from comfortable breathable cotton blend. Suitable for all casual occasions.", 59.99, 10, 30, 4.4, "images/jacket.jpg", "SN-FASH-005"),
    (6, 5, "Automatic Stainless Steel Coffee Maker", "Programmable drip coffee machine with thermal stainless steel carafe, automatic shut-off, and built-in bean grinder.", 129.50, 5, 12, 4.7, "images/coffeemaker.jpg", "SN-HOME-006"),
    (7, 1, "4K Ultra HD Smart LED TV 55 Inch", "Stunning 4K picture clarity with HDR display, built-in Wi-Fi, streaming apps, and immersive Dolby Atmos surround audio.", 499.00, 12, 10, 4.8, "images/tv.jpg", "SN-ELEC-007"),
    (8, 2, "Gaming Laptop i9 RTX 4080 32GB", "High-end gaming laptop featuring 240Hz display refresh rate, advanced liquid cooling, and customizable RGB keyboard.", 2199.99, 8, 5, 4.9, "images/gaminglaptop.jpg", "SN-LAPT-008"),
    (9, 1, "Portable Bluetooth Waterproof Speaker", "Rugged outdoor wireless speaker delivering deep bass audio, 20-hour battery life, and IPX7 waterproof protection.", 45.00, 0, 40, 4.3, "images/speaker.jpg", "SN-ELEC-009"),
    (10, 3, "Women Ergonomic Running Sneakers", "Ultralight responsive cushion running shoes engineered for maximum comfort, support, and athletic endurance.", 79.99, 15, 22, 4.6, "images/sneakers.jpg", "SN-FASH-010"),
    (11, 4, "Ergonomic Wireless Vertical Mouse", "Prevents wrist strain with natural handshake grip position, silent click buttons, and dual Bluetooth wireless connection.", 29.99, 0, 50, 4.4, "images/mouse.jpg", "SN-ACCS-011"),
    (12, 5, "Digital Air Fryer Oven 5.8 Qt", "Healthy oil-free cooking with 8 one-touch preset functions, nonstick dishwasher safe basket, and rapid air circulation.", 89.95, 10, 14, 4.7, "images/airfryer.jpg", "SN-HOME-012"),
    (13, 6, "Adjustable Cast Iron Dumbbell Set 50lbs", "Heavy-duty steel weight set with knurled chrome handles for home gym strength training and workouts.", 119.00, 5, 9, 4.5, "images/dumbbells.jpg", "SN-SPRT-013"),
    (14, 3, "Water Resistant Laptop Backpack 15.6\"", "Spacious travel backpack with built-in USB charging port, anti-theft hidden pocket, and padded laptop compartment.", 39.99, 0, 35, 4.6, "images/backpack.jpg", "SN-FASH-014"),
    (15, 6, "Pro Non-Slip Yoga Mat 6mm Thick", "High-density eco-friendly TPE foam mat providing joint cushioning and superior grip for yoga and pilates exercises.", 24.99, 0, 28, 4.3, "images/yogamat.jpg", "SN-SPRT-015"),
    (16, 2, "27 Inch Curved Gaming Monitor 165Hz", "Immersive 1500R curved QHD monitor with 1ms response time, AMD FreeSync Premium, and eye-care blue light filter.", 249.99, 15, 7, 4.8, "images/monitor.jpg", "SN-LAPT-016"),
    (17, 5, "Robot Vacuum Cleaner with Mop Combo", "Smart LiDAR mapping navigation with 3000Pa suction power, automatic self-charging, and app remote control.", 299.00, 20, 6, 4.6, "images/robotvacuum.jpg", "SN-HOME-017"),
    (18, 4, "Mechanical Gaming Keyboard RGB", "Tactile mechanical switches with customizable per-key RGB backlighting, detachable Type-C cable, and aluminum frame.", 69.99, 10, 20, 4.7, "images/keyboard.jpg", "SN-ACCS-018"),
]

def main():
    conn = get_db_connection()
    if not conn:
        raise SystemExit("Could not connect to MySQL. Check your DB_* environment variables.")
    try:
        conn.raise_on_warnings = False
        cur = conn.cursor()
        for cid, cname, slug in CATEGORIES:
            cur.execute(
                "INSERT IGNORE INTO categories (category_id, category_name, slug) VALUES (%s, %s, %s)",
                (cid, cname, slug)
            )
        for pid, cid, name, desc, price, discount, stock, rating, image, sku in PRODUCTS:
            cur.execute(
                """INSERT IGNORE INTO products
                   (product_id, category_id, sku, product_name, description, price, discount, stock, rating, image, is_active)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1)""",
                (pid, cid, sku, name, desc, price, discount, stock, rating, image)
            )
        conn.commit()
        cur.execute("SELECT COUNT(*) FROM categories")
        cat_count = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM products WHERE is_active = 1")
        prod_count = cur.fetchone()[0]
        cur.close()
        print(f"SUCCESS: Database now has {cat_count} categories and {prod_count} active products!")
    except Exception as err:
        conn.rollback()
        raise SystemExit(f"Seeding failed ({type(err).__name__}): {err}")
    finally:
        conn.close()

if __name__ == "__main__":
    main()
