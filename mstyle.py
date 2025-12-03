import mysql.connector
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask import Flask, render_template, send_from_directory, jsonify
import os
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from flask_mail import Mail, Message
from random import randint
from flask_wtf.csrf import CSRFProtect
import matplotlib.pyplot as plt
from io import BytesIO
import base64
from datetime import datetime, timedelta
import string
import random
import requests
import json
import signal
import sys
import atexit

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'  # Change this to a secure secret key
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=1)

# Add min and max functions to Jinja2 environment
app.jinja_env.globals.update(min=min, max=max)

# Get the absolute path of the project directory (FFastique - no images/ECommerce)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Set upload folder path relative to the project directory
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'images', 'uploads')

# Create upload directory if it doesn't exist
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Create upload directories if they don't exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(os.path.join(UPLOAD_FOLDER, 'ids'), exist_ok=True)
os.makedirs(os.path.join(UPLOAD_FOLDER, 'seller_docs'), exist_ok=True)
os.makedirs(os.path.join(UPLOAD_FOLDER, 'rider_docs'), exist_ok=True)

def save_uploaded_file(file, folder):
    if file and file.filename:
        filename = secure_filename(file.filename)
        upload_folder = os.path.join('static', 'uploads', folder)
        os.makedirs(upload_folder, exist_ok=True)
        file_path = os.path.join(upload_folder, filename)
        file.save(file_path)
        return file_path
    return None

# Print the path for debugging
print(f"Upload folder path: {UPLOAD_FOLDER}")

# Configure Flask to use this upload folder
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

app.config["MAIL_SERVER"] = 'smtp.gmail.com'
app.config["MAIL_PORT"] = 587
app.config["MAIL_USERNAME"] = 'stylemens2025@gmail.com'  # Your Gmail
app.config['MAIL_PASSWORD'] = 'qkne phbi pwbj ljdt'  # Replace with your new 16-character app password
app.config['MAIL_USE_TLS'] = True  # Important for Gmail on port 587
app.config['MAIL_USE_SSL'] = False
app.config['MAIL_DEFAULT_SENDER'] = ('M\'STYLE', 'stylemens2025@gmail.com')

# Initialize Flask-Mail
from flask_mail import Mail
mail = Mail(app)



# MySQL connection settings
def get_db_connection():
    try:
        # Use simple connection without pooling to avoid pool issues
        connection = mysql.connector.connect(
            host="localhost",  
            user="root",  
            password="", 
            database="mstyle",
            autocommit=False,  # Changed to False for better control
            connection_timeout=10,
            buffered=True,
            use_pure=True  # Use pure Python implementation to avoid C extension issues
        )
        return connection
    except mysql.connector.Error as err:
        print(f"Database connection error: {err}")
        raise

# Add proper cleanup on app shutdown
@app.teardown_appcontext
def close_db_connection(error):
    """Close database connections on app context teardown"""
    pass  # Connections are closed explicitly in each route

# Cleanup handler for graceful shutdown
def cleanup_on_exit():
    """Cleanup resources on application exit"""
    try:
        # Close matplotlib to prevent threading issues
        plt.close('all')
        print("Application cleanup completed")
    except Exception as e:
        print(f"Error during cleanup: {e}")

# Register cleanup handler
atexit.register(cleanup_on_exit)

# Signal handler for graceful shutdown
def signal_handler(sig, frame):
    """Handle shutdown signals gracefully"""
    print("\nShutting down gracefully...")
    cleanup_on_exit()
    sys.exit(0)

# Register signal handlers
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

def add_cancellation_columns():
    """Add cancellation-related columns to orders table if they don't exist"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Check if cancellation_reason column exists
        cursor.execute("""
            SELECT COUNT(*) 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = 'mstyle' 
            AND TABLE_NAME = 'orders' 
            AND COLUMN_NAME = 'cancellation_reason'
        """)
        
        result = cursor.fetchone()
        if result and result[0] == 0:
            # Add cancellation_reason column
            cursor.execute("""
                ALTER TABLE orders 
                ADD COLUMN cancellation_reason TEXT NULL AFTER status
            """)
            print("✅ Added cancellation_reason column to orders table")
        
        # Check if cancelled_at column exists
        cursor.execute("""
            SELECT COUNT(*) 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = 'mstyle' 
            AND TABLE_NAME = 'orders' 
            AND COLUMN_NAME = 'cancelled_at'
        """)
        
        result = cursor.fetchone()
        if result and result[0] == 0:
            # Add cancelled_at column
            cursor.execute("""
                ALTER TABLE orders 
                ADD COLUMN cancelled_at TIMESTAMP NULL AFTER cancellation_reason
            """)
            print("✅ Added cancelled_at column to orders table")
        
        connection.commit()
        
    except Exception as e:
        print(f"❌ Error adding cancellation columns: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()

def initialize_database_tables():
    """Initialize required database tables if they don't exist"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create reviews table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INT AUTO_INCREMENT PRIMARY KEY,
                order_id INT NOT NULL,
                product_id INT NOT NULL,
                customer_email VARCHAR(255) NOT NULL,
                seller_email VARCHAR(255) NOT NULL,
                rating INT NOT NULL CHECK (rating >= 1 AND rating <= 5),
                review_text TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_order_customer (order_id, customer_email),
                INDEX idx_product_id (product_id),
                INDEX idx_seller_email (seller_email),
                INDEX idx_rating (rating),
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
            )
        """)
        
        # Create notifications table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                seller_email VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                type VARCHAR(50) DEFAULT 'order',
                is_read BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_seller_email (seller_email),
                INDEX idx_is_read (is_read),
                INDEX idx_type (type)
            )
        """)
        
        # Add type column to existing notifications table if it doesn't exist
        try:
            cursor.execute("""
                SELECT COUNT(*) 
                FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_SCHEMA = 'mstyle' 
                AND TABLE_NAME = 'notifications' 
                AND COLUMN_NAME = 'type'
            """)
            result = cursor.fetchone()
            if result and result[0] == 0:
                cursor.execute("""
                    ALTER TABLE notifications 
                    ADD COLUMN type VARCHAR(50) DEFAULT 'order' AFTER message,
                    ADD INDEX idx_type (type)
                """)
                print("✅ Added type column to notifications table")
        except Exception as e:
            print(f"Note: Could not add type column to notifications: {e}")
        
        # Create buyer_notifications table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS buyer_notifications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                buyer_email VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                type VARCHAR(50) DEFAULT 'status_update',
                is_read BOOLEAN DEFAULT FALSE,
                order_id INT DEFAULT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_buyer_email (buyer_email),
                INDEX idx_is_read (is_read),
                INDEX idx_order_id (order_id),
                INDEX idx_type (type)
            )
        """)
        
        # Add missing columns to existing buyer_notifications table if they don't exist
        try:
            cursor.execute("""
                SELECT COUNT(*) 
                FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_SCHEMA = 'mstyle' 
                AND TABLE_NAME = 'buyer_notifications' 
                AND COLUMN_NAME = 'type'
            """)
            result = cursor.fetchone()
            if result and result[0] == 0:
                cursor.execute("""
                    ALTER TABLE buyer_notifications 
                    ADD COLUMN type VARCHAR(50) DEFAULT 'status_update' AFTER message,
                    ADD INDEX idx_type (type)
                """)
                print("✅ Added type column to buyer_notifications table")
        except Exception as e:
            print(f"Note: Could not add type column: {e}")
        
        try:
            cursor.execute("""
                SELECT COUNT(*) 
                FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_SCHEMA = 'mstyle' 
                AND TABLE_NAME = 'buyer_notifications' 
                AND COLUMN_NAME = 'order_id'
            """)
            result = cursor.fetchone()
            if result and result[0] == 0:
                cursor.execute("""
                    ALTER TABLE buyer_notifications 
                    ADD COLUMN order_id INT DEFAULT NULL AFTER is_read,
                    ADD INDEX idx_order_id (order_id)
                """)
                print("✅ Added order_id column to buyer_notifications table")
        except Exception as e:
            print(f"Note: Could not add order_id column: {e}")
        
        # Create rider_notifications table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rider_notifications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                rider_email VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                order_id INT DEFAULT NULL,
                is_read BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_rider_email (rider_email),
                INDEX idx_is_read (is_read),
                INDEX idx_order_id (order_id)
            )
        """)
        
        connection.commit()
        print("✅ Database tables initialized successfully")
        
    except Exception as e:
        print(f"❌ Error initializing database tables: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()

def ensure_promotion_tables_exist():
    """Ensure promotion-related tables exist in the database"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create promotions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS promotions (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                code VARCHAR(50) NOT NULL,
                seller_email VARCHAR(255) NOT NULL,
                type ENUM('percentage', 'fixed', 'buy_one_get_one', 'free_shipping') NOT NULL,
                discount_value DECIMAL(10,2) DEFAULT NULL,
                max_discount DECIMAL(10,2) DEFAULT NULL,
                min_purchase DECIMAL(10,2) DEFAULT 0.00,
                min_quantity INT DEFAULT 1,
                usage_limit_per_customer INT DEFAULT NULL,
                total_usage_limit INT DEFAULT NULL,
                current_usage_count INT DEFAULT 0,
                start_date DATE NOT NULL,
                start_time TIME DEFAULT '00:00:00',
                end_date DATE NOT NULL,
                end_time TIME DEFAULT '23:59:59',
                product_scope ENUM('all', 'specific', 'category') DEFAULT 'all',
                is_active BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                
                INDEX idx_seller_email (seller_email),
                INDEX idx_code (code),
                INDEX idx_active_dates (is_active, start_date, end_date),
                INDEX idx_type (type),
                INDEX idx_product_scope (product_scope),
                UNIQUE KEY unique_seller_code (seller_email, code)
            )
        """)
        
        # Create promotion_products table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS promotion_products (
                id INT AUTO_INCREMENT PRIMARY KEY,
                promotion_id INT NOT NULL,
                product_id INT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                
                INDEX idx_promotion_id (promotion_id),
                INDEX idx_product_id (product_id),
                UNIQUE KEY unique_promotion_product (promotion_id, product_id)
            )
        """)
        
        # Create promotion_categories table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS promotion_categories (
                id INT AUTO_INCREMENT PRIMARY KEY,
                promotion_id INT NOT NULL,
                category VARCHAR(100) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                
                INDEX idx_promotion_id (promotion_id),
                INDEX idx_category (category),
                UNIQUE KEY unique_promotion_category (promotion_id, category)
            )
        """)
        
        # Create promotion_usage table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS promotion_usage (
                id INT AUTO_INCREMENT PRIMARY KEY,
                promotion_id INT NOT NULL,
                order_id INT NOT NULL,
                customer_email VARCHAR(255) NOT NULL,
                product_id VARCHAR(50),
                discount_applied DECIMAL(10,2) NOT NULL,
                used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                
                INDEX idx_promotion_id (promotion_id),
                INDEX idx_order_id (order_id),
                INDEX idx_customer_email (customer_email),
                INDEX idx_product_id (product_id),
                INDEX idx_used_at (used_at)
            )
        """)
        
        # Add product_id column to existing promotion_usage table if it doesn't exist
        try:
            cursor.execute("""
                ALTER TABLE promotion_usage 
                ADD COLUMN product_id VARCHAR(50) AFTER customer_email,
                ADD INDEX idx_product_id (product_id)
            """)
            print("✅ Added product_id column to promotion_usage table")
        except Exception as alter_error:
            # Column might already exist, which is fine
            if "Duplicate column name" not in str(alter_error):
                print(f"Note: Could not add product_id column: {alter_error}")
        
        # Sync current_usage_count with actual usage data for existing promotions
        try:
            cursor.execute("""
                UPDATE promotions p 
                SET current_usage_count = (
                    SELECT COUNT(*) 
                    FROM promotion_usage pu 
                    WHERE pu.promotion_id = p.id
                )
                WHERE current_usage_count = 0 OR current_usage_count IS NULL
            """)
            print("✅ Synced current_usage_count with actual usage data")
        except Exception as sync_error:
            print(f"Note: Could not sync usage counts: {sync_error}")
        
        connection.commit()
        print("✅ Promotion tables ensured to exist")
        
        # Backfill promotion usage for existing orders
        backfill_promotion_usage(cursor)
        
    except Exception as e:
        print(f"❌ Error ensuring promotion tables exist: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()

def backfill_promotion_usage(cursor):
    """Backfill promotion usage data for existing orders that used promotions"""
    try:
        print("🔄 Starting promotion usage backfill...")
        
        # Get all orders that might have used promotions (where original price > total price)
        cursor.execute("""
            SELECT o.id, o.product_id, o.seller_email, o.email, o.total_price, o.quantity, o.date,
                   p.price as original_price
            FROM orders o
            LEFT JOIN products p ON o.product_id = p.id
            WHERE o.product_id IS NOT NULL 
            AND o.product_id != ''
            AND p.price IS NOT NULL
            AND CAST(p.price AS DECIMAL(10,2)) > CAST(o.total_price AS DECIMAL(10,2))
            AND NOT EXISTS (
                SELECT 1 FROM promotion_usage pu WHERE pu.order_id = o.id
            )
            ORDER BY o.date DESC
        """)
        
        orders_with_discounts = cursor.fetchall()
        backfilled_count = 0
        
        for order in orders_with_discounts:
            try:
                # Check if there was a promotion active for this product and seller
                # We'll check all promotions (not just currently active ones)
                cursor.execute("""
                    SELECT pr.id, pr.type, pr.discount_value, pr.start_date, pr.end_date
                    FROM promotions pr
                    LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                    LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                    LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                    WHERE pr.seller_email = %s
                    AND (
                        pr.product_scope = 'all' 
                        OR (pr.product_scope = 'specific' AND p.id = %s)
                        OR (pr.product_scope = 'category' AND p.id = %s)
                    )
                    AND pr.start_date <= %s 
                    AND pr.end_date >= %s
                    ORDER BY pr.created_at DESC
                    LIMIT 1
                """, (
                    order['seller_email'], 
                    order['product_id'], 
                    order['product_id'],
                    order['date'],
                    order['date']
                ))
                
                promotion = cursor.fetchone()
                
                if promotion:
                    # Calculate the discount that was applied
                    original_price = float(order['original_price'])
                    total_price = float(order['total_price'])
                    quantity = int(order['quantity'])
                    
                    # Calculate discount per item and total discount
                    discount_per_item = original_price - (total_price / quantity)
                    total_discount_applied = discount_per_item * quantity
                    
                    if total_discount_applied > 0:
                        # Insert promotion usage record
                        cursor.execute("""
                            INSERT INTO promotion_usage (
                                promotion_id,
                                customer_email,
                                order_id,
                                product_id,
                                discount_applied,
                                used_at
                            ) VALUES (%s, %s, %s, %s, %s, %s)
                        """, (
                            promotion['id'],
                            order['email'],
                            order['id'],
                            order['product_id'],
                            total_discount_applied,
                            order['date']
                        ))
                        
                        backfilled_count += 1
                        print(f"✅ Backfilled promotion usage for order {order['id']}: ₱{total_discount_applied:.2f} discount")
                
            except Exception as order_error:
                print(f"⚠️ Error processing order {order['id']}: {order_error}")
                continue
        
        print(f"✅ Backfilled {backfilled_count} promotion usage records")
        
    except Exception as e:
        print(f"❌ Error in promotion usage backfill: {str(e)}")
        import traceback
        traceback.print_exc()

def convert_promotion_for_json(promotion):
    """Convert promotion data to JSON-serializable format"""
    # Create a new dict to avoid modifying the original
    converted = {}
    
    try:
        for key, value in promotion.items():
            if value is None:
                converted[key] = None
            elif key in ['start_date', 'end_date'] and hasattr(value, 'strftime'):
                converted[key] = value.strftime('%Y-%m-%d')
            elif key in ['start_time', 'end_time'] and hasattr(value, 'total_seconds'):
                # It's a timedelta object
                total_seconds = int(value.total_seconds())
                hours = total_seconds // 3600
                minutes = (total_seconds % 3600) // 60
                converted[key] = f"{hours:02d}:{minutes:02d}"
            elif key in ['created_at', 'updated_at'] and hasattr(value, 'strftime'):
                converted[key] = value.strftime('%Y-%m-%d %H:%M:%S')
            elif key in ['discount_value', 'max_discount', 'min_purchase'] and value is not None:
                converted[key] = float(value)
            elif key == 'is_active':
                converted[key] = bool(value)
            elif isinstance(value, (int, float, str, bool)):
                converted[key] = value
            else:
                # Convert any other type to string as fallback
                converted[key] = str(value)
        
        return converted
        
    except Exception as conversion_error:
        print(f"Error converting promotion fields: {conversion_error}")
        
        # Return a minimal safe version
        return {
            'id': promotion.get('id', 0),
            'name': str(promotion.get('name', '')),
            'code': str(promotion.get('code', '')),
            'type': str(promotion.get('type', '')),
            'start_date': '2024-01-01',
            'end_date': '2024-12-31',
            'start_time': '00:00',
            'end_time': '23:59',
            'is_active': True
        }

def get_featured_products(limit=6):
    """Helper function to get featured products from different categories"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Define category groups that match the homepage sections
        category_groups = [
            ['SUITS', 'BLAZERS'],           # Suits & Blazers
            ['SHIRTS', 'PANTS'],            # Casual Shirts & Pants  
            ['OUTERWEAR', 'JACKETS'],       # Outerwear & Jackets
            ['ACTIVEWEAR', 'FITNESS'],      # Activewear & Fitness
            ['SHOES', 'ACCESSORIES'],       # Shoes & Accessories
            ['GROOMING']                    # Grooming Products
        ]
        
        featured_products = []
        
        # Get one product from each category group with real-time ratings
        for categories in category_groups:
            if len(categories) == 1:
                # Single category
                cursor.execute("""
                    SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                           p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                           COALESCE(AVG(r.rating), 0) as calculated_rating,
                           COUNT(r.rating) as review_count
                    FROM products p
                    LEFT JOIN reviews r ON p.id = r.product_id
                    WHERE p.quantity > 0 AND p.is_active = 1 AND p.category = %s
                    GROUP BY p.id, p.name, p.category, p.description, p.price, 
                             p.image, p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
                    ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC, p.id DESC 
                    LIMIT 1
                """, (categories[0],))
            else:
                # Multiple categories in group
                placeholders = ','.join(['%s'] * len(categories))
                cursor.execute(f"""
                    SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                           p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                           COALESCE(AVG(r.rating), 0) as calculated_rating,
                           COUNT(r.rating) as review_count
                    FROM products p
                    LEFT JOIN reviews r ON p.id = r.product_id
                    WHERE p.quantity > 0 AND p.is_active = 1 AND p.category IN ({placeholders})
                    GROUP BY p.id, p.name, p.category, p.description, p.price, 
                             p.image, p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
                    ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC, p.id DESC 
                    LIMIT 1
                """, categories)
            
            result = cursor.fetchone()
            if result:
                # Update rating with calculated rating
                if result['calculated_rating'] and float(result['calculated_rating']) > 0:
                    result['rating'] = round(float(result['calculated_rating']), 1)
                else:
                    result['rating'] = None
                featured_products.append(result)
        
        # If we don't have enough products from categories, fill with any available products
        if len(featured_products) < limit:
            remaining_limit = limit - len(featured_products)
            # Get product IDs we already have to exclude them
            existing_ids = [str(p['id']) for p in featured_products]
            
            if existing_ids:
                placeholders = ','.join(['%s'] * len(existing_ids))
                cursor.execute(f"""
                    SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                           p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                           COALESCE(AVG(r.rating), 0) as calculated_rating,
                           COUNT(r.rating) as review_count
                    FROM products p
                    LEFT JOIN reviews r ON p.id = r.product_id
                    WHERE p.quantity > 0 AND p.is_active = 1 AND p.id NOT IN ({placeholders})
                    GROUP BY p.id, p.name, p.category, p.description, p.price, 
                             p.image, p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
                    ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC, p.id DESC 
                    LIMIT %s
                """, existing_ids + [remaining_limit])
            else:
                cursor.execute("""
                    SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                           p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                           COALESCE(AVG(r.rating), 0) as calculated_rating,
                           COUNT(r.rating) as review_count
                    FROM products p
                    LEFT JOIN reviews r ON p.id = r.product_id
                    WHERE p.quantity > 0 AND p.is_active = 1
                    GROUP BY p.id, p.name, p.category, p.description, p.price, 
                             p.image, p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
                    ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC, p.id DESC 
                    LIMIT %s
                """, (remaining_limit,))
            
            additional_products = cursor.fetchall()
            # Update ratings for additional products
            for product in additional_products:
                if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                    product['rating'] = round(float(product['calculated_rating']), 1)
                else:
                    product['rating'] = None
            featured_products.extend(additional_products)
        
        cursor.close()
        connection.close()
        
        return featured_products[:limit]  # Ensure we don't exceed the limit
            
    except mysql.connector.Error as err:
        print(f"Database error in get_featured_products: {err}")
        return []  # Empty list on error

def get_promotional_products(limit=4, category_filter=None):
    """Helper function to get products with active promotions for hero section"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Build the base query
        base_query = """
            SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                   p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                   pr.type as promotion_type, pr.discount_value as promotion_discount, 
                   pr.code as promotion_code, pr.name as promotion_name
            FROM products p
            INNER JOIN promotions pr ON (
                (pr.product_scope = 'all') OR 
                (pr.product_scope = 'specific' AND EXISTS (
                    SELECT 1 FROM promotion_products pp WHERE pp.promotion_id = pr.id AND pp.product_id = p.id
                )) OR
                (pr.product_scope = 'category' AND EXISTS (
                    SELECT 1 FROM promotion_categories pc WHERE pc.promotion_id = pr.id AND pc.category = p.category
                ))
            )
            WHERE p.quantity > 0 
            AND p.is_active = 1
            AND pr.is_active = 1 
            AND pr.start_date <= CURDATE() 
            AND pr.end_date >= CURDATE()
            AND TIME(NOW()) BETWEEN pr.start_time AND pr.end_time
        """
        
        # Add category filter if specified
        if category_filter:
            if isinstance(category_filter, list):
                # Multiple categories
                placeholders = ','.join(['%s'] * len(category_filter))
                base_query += f" AND p.category IN ({placeholders})"
                query_params = category_filter + [limit]
            else:
                # Single category
                base_query += " AND p.category = %s"
                query_params = [category_filter, limit]
        else:
            query_params = [limit]
        
        base_query += " ORDER BY pr.created_at DESC, p.sold DESC LIMIT %s"
        
        # Execute the query
        cursor.execute(base_query, query_params)
        
        promotional_products = cursor.fetchall()
        
        # Convert data types to ensure proper calculations
        for product in promotional_products:
            try:
                # Convert price to float (handle string values)
                if product['price']:
                    if isinstance(product['price'], str):
                        product['price'] = float(product['price'])
                    else:
                        product['price'] = float(product['price'])
                else:
                    product['price'] = 0.0
                
                # Convert promotion discount to float (handle Decimal objects)
                # For free_shipping and buy_one_get_one promotions, discount_value might be NULL
                if product['promotion_discount'] is not None:
                    try:
                        if hasattr(product['promotion_discount'], '__float__'):
                            # Handle Decimal objects
                            product['promotion_discount'] = float(product['promotion_discount'])
                        else:
                            product['promotion_discount'] = float(product['promotion_discount'])
                    except (ValueError, TypeError):
                        # If conversion fails, set to 0.0
                        product['promotion_discount'] = 0.0
                else:
                    product['promotion_discount'] = 0.0
                    
                # Ensure other numeric fields are properly typed
                if product['quantity']:
                    product['quantity'] = int(product['quantity']) if isinstance(product['quantity'], str) else int(product['quantity'])
                else:
                    product['quantity'] = 0
                    
                if product['sold']:
                    product['sold'] = int(product['sold']) if isinstance(product['sold'], str) else int(product['sold'])
                else:
                    product['sold'] = 0
                
                # Handle rating
                if product['rating']:
                    product['rating'] = float(product['rating'])
                else:
                    product['rating'] = 0.0
                
            except (ValueError, TypeError) as e:
                print(f"Error converting product data types for product {product.get('name', 'Unknown')}: {e}")
                # Set safe defaults
                product['price'] = 0.0
                product['promotion_discount'] = 0.0
                product['quantity'] = 0
                product['sold'] = 0
                product['rating'] = 0.0
        
        cursor.close()
        connection.close()
        
        return promotional_products
        
    except mysql.connector.Error as err:
        print(f"Database error in get_promotional_products: {err}")
        return []  # Empty list on error

def get_active_promotions_for_product(product_id, seller_email, category):
    """Get active promotions that apply to a specific product"""
    try:
        # Validate input parameters
        if not product_id or not seller_email:
            return None
            
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Query to find active promotions that apply to this product
        cursor.execute("""
            SELECT pr.id, pr.name, pr.code, pr.type, pr.discount_value, pr.max_discount,
                   pr.min_purchase, pr.min_quantity, pr.start_date, pr.end_date,
                   pr.start_time, pr.end_time, pr.product_scope
            FROM promotions pr
            WHERE pr.seller_email = %s
            AND pr.is_active = 1 
            AND pr.start_date <= CURDATE() 
            AND pr.end_date >= CURDATE()
            AND TIME(NOW()) BETWEEN pr.start_time AND pr.end_time
            AND (
                (pr.product_scope = 'all') OR 
                (pr.product_scope = 'specific' AND EXISTS (
                    SELECT 1 FROM promotion_products pp WHERE pp.promotion_id = pr.id AND pp.product_id = %s
                )) OR
                (pr.product_scope = 'category' AND EXISTS (
                    SELECT 1 FROM promotion_categories pc WHERE pc.promotion_id = pr.id AND pc.category = %s
                ))
            )
            ORDER BY pr.discount_value DESC
            LIMIT 1
        """, (seller_email, product_id, category))
        
        promotion = cursor.fetchone()
        
        if promotion:
            # Convert discount_value to float if it's a Decimal with error handling
            if promotion['discount_value']:
                try:
                    if hasattr(promotion['discount_value'], '__float__'):
                        promotion['discount_value'] = float(promotion['discount_value'])
                    else:
                        promotion['discount_value'] = float(promotion['discount_value'])
                except (ValueError, TypeError):
                    promotion['discount_value'] = 0.0
            
            # Convert max_discount to float if it's a Decimal with error handling
            if promotion['max_discount']:
                try:
                    if hasattr(promotion['max_discount'], '__float__'):
                        promotion['max_discount'] = float(promotion['max_discount'])
                    else:
                        promotion['max_discount'] = float(promotion['max_discount'])
                except (ValueError, TypeError):
                    promotion['max_discount'] = None
            
            # Convert min_purchase to float if it's a Decimal with error handling
            if promotion['min_purchase']:
                try:
                    if hasattr(promotion['min_purchase'], '__float__'):
                        promotion['min_purchase'] = float(promotion['min_purchase'])
                    else:
                        promotion['min_purchase'] = float(promotion['min_purchase'])
                except (ValueError, TypeError):
                    promotion['min_purchase'] = 0.0
        
        cursor.close()
        connection.close()
        
        return promotion
        
    except mysql.connector.Error as err:
        print(f"Database error in get_active_promotions_for_product: {err}")
        return None

def calculate_promotional_price(original_price, promotion):
    """Calculate the promotional price based on promotion type and discount value"""
    if not promotion:
        return original_price, 0
    
    try:
        # More robust original_price conversion
        if isinstance(original_price, str):
            original_price = original_price.strip()
            if original_price == '' or original_price.lower() == 'none':
                original_price = 0.0
            else:
                original_price = float(original_price)
        else:
            original_price = float(original_price) if original_price is not None else 0.0
            
        promotion_type = promotion['type']
        
        # For free_shipping and buy_one_get_one promotions, no price change on product display
        if promotion_type in ['free_shipping', 'buy_one_get_one']:
            return original_price, 0.0
        
        # For percentage and fixed promotions, we need a valid discount_value
        if not promotion.get('discount_value'):
            return original_price, 0.0
            
        try:
            discount_val = promotion['discount_value']
            if isinstance(discount_val, str):
                discount_val = discount_val.strip()
                if discount_val == '' or discount_val.lower() == 'none':
                    return original_price, 0.0
                else:
                    discount_value = float(discount_val)
            else:
                discount_value = float(discount_val) if discount_val is not None else 0.0
        except (ValueError, TypeError):
            # If discount_value can't be converted to float, return original price
            return original_price, 0.0
        
        if promotion_type == 'percentage':
            # Percentage discount
            discount_amount = original_price * (discount_value / 100)
            
            # Apply max discount limit if specified
            if promotion.get('max_discount'):
                try:
                    max_discount = float(promotion['max_discount'])
                    if discount_amount > max_discount:
                        discount_amount = max_discount
                except (ValueError, TypeError):
                    # If max_discount can't be converted, ignore the limit
                    pass
            
            promotional_price = original_price - discount_amount
            
        elif promotion_type == 'fixed':
            # Fixed amount discount
            discount_amount = min(discount_value, original_price)  # Don't discount more than the price
            promotional_price = original_price - discount_amount
            
        else:
            # For any other unknown promotion types, no price change
            return original_price, 0.0
        
        # Ensure promotional price is not negative
        promotional_price = max(promotional_price, 0.0)
        
        return promotional_price, discount_amount
        
    except (ValueError, TypeError) as e:
        print(f"Error calculating promotional price: {e}")
        return float(original_price), 0.0

otp_storage = {}  # In-memory storage for OTPs (in production, use a database like Redis)

def generate_otp():
    """Generate a 6-digit OTP"""
    return ''.join(random.choices(string.digits, k=6))

def send_otp_email(email, otp):
    """Send OTP to user's email"""
    try:
        msg = Message(
            'Your MStyle Verification Code',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[email]
        )
        msg.body = f"""Hello,

Your MStyle verification code is: {otp}

This code will expire in 10 minutes.

If you didn't request this, please ignore this email.

Best regards,
Mstyle Team
"""
        mail.send(msg)
        print(f"Email sent to {email} with OTP: {otp}")  # Debug line
        return True
    except Exception as e:
        print(f"Error sending email: {str(e)}")  # Debug line
        return False

def send_approval_email(email, first_name):
    """Send approval notification email to user"""
    try:
        msg = Message(
            'Account Approved - Welcome to MStyle!',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[email]
        )
        msg.body = f"""Hello {first_name}!

Great news! Your MStyle account has been approved by our admin team.

You can now log in to your account and start exploring our premium men's fashion collection.

Login here: http://localhost:5000/login

Thank you for choosing MStyle!

Best regards,
MStyle Team
"""
        mail.send(msg)
        print(f"Approval email sent to {email}")
        return True
    except Exception as e:
        print(f"Error sending approval email: {str(e)}")
        return False

def send_rejection_email(email, first_name, rejection_reason):
    """Send rejection notification email to user"""
    try:
        msg = Message(
            'Account Registration Rejected - MStyle',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[email]
        )
        msg.body = f"""Hello {first_name},

We regret to inform you that your MStyle account registration has been declined.

Reason: {rejection_reason}

If you believe this was an error or would like to reapply, please contact our support team or submit a new registration with the required information.

Thank you for your interest in MStyle

Best regards,
MStyle Team
"""
        mail.send(msg)
        print(f"Rejection email sent to {email}")
        return True
    except Exception as e:
        print(f"Error sending rejection email: {str(e)}")
        return False

def send_seller_approval_email(email, first_name, business_name):
    """Send approval notification email to seller"""
    try:
        msg = Message(
            'Congratulations! Your Seller Account Has Been Approved - MStyle',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[email]
        )
        msg.body = f"""Hello {first_name},

🎉 Congratulations! Your seller application for "{business_name}" has been approved!

You can now:
- Access your seller dashboard
- Start listing your products
- Manage your inventory
- Track your sales and analytics
- Communicate with customers

To get started, simply log in to your account and navigate to your seller dashboard.

If you have any questions or need assistance, please don't hesitate to contact our support team.

Welcome to the MStyle seller community!

Best regards,
MStyle Team
"""
        mail.send(msg)
        print(f"Seller approval email sent to {email}")
        return True
    except Exception as e:
        print(f"Error sending seller approval email: {str(e)}")
        return False

def send_seller_rejection_email(email, first_name, business_name, rejection_reason):
    """Send rejection notification email to seller"""
    try:
        msg = Message(
            'Seller Application Rejected - MStyle',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[email]
        )
        msg.body = f"""Hello {first_name},

We regret to inform you that your seller application for "{business_name}" has been declined.

Reason: {rejection_reason}

We encourage you to:
- Review the requirements and ensure all documents are clear and valid
- Reapply with updated information
- Contact our support team if you have any questions

Thank you for your interest in becoming a MStyle seller. We look forward to reviewing your future applications.

Best regards,
MStyle Team
"""
        mail.send(msg)
        print(f"Seller rejection email sent to {email}")
        return True
    except Exception as e:
        print(f"Error sending seller rejection email: {str(e)}")
        return False

def send_order_notification_email(seller_email, order_details):
    """Send order notification email to seller when a new order is placed"""
    try:
        msg = Message(
            'New Order Received - MStyle',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[seller_email]
        )
        
        # Format order details for email
        order_items = ""
        total_amount = 0
        
        for item in order_details:
            item_total = float(item['total_price'])
            total_amount += item_total
            
            order_items += f"""
Product: {item['name']}
Quantity: {item['quantity']}
"""
            if item.get('variations'):
                order_items += f"Color: {item['variations']}\n"
            if item.get('size'):
                order_items += f"Size: {item['size']}\n"
            
            order_items += f"Price: ₱{item_total:.2f}\n"
            order_items += "-" * 30 + "\n"
        
        customer_email = order_details[0]['email'] if order_details else 'N/A'
        customer_address = order_details[0]['address'] if order_details else 'N/A'
        payment_method = order_details[0]['payment_method'] if order_details else 'N/A'
        
        msg.body = f"""Hello!

🎉 Great news! You have received a new order on MStyle!

ORDER DETAILS:
{order_items}
TOTAL AMOUNT: ₱{total_amount:.2f}

CUSTOMER INFORMATION:
Email: {customer_email}
Delivery Address: {customer_address}
Payment Method: {payment_method}

NEXT STEPS:
1. Log in to your seller dashboard to view full order details
2. Prepare the items for shipping
3. Update the order status once shipped

Thank you for being a valued MStyle seller!

Best regards,
MStyle Team
"""
        mail.send(msg)
        print(f"Order notification email sent to seller: {seller_email}")
        return True
    except Exception as e:
        print(f"Error sending order notification email to {seller_email}: {str(e)}")
        return False

def send_low_stock_notification_email(seller_email, product_name, current_stock, threshold, variant_info=None):
    """Send low stock alert email to seller"""
    try:
        variant_text = ""
        if variant_info:
            variant_text = f" ({variant_info['color']} - {variant_info['size']})"
        
        msg = Message(
            f'⚠️ Low Stock Alert - {product_name}',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[seller_email]
        )
        
        msg.body = f"""Hello!

⚠️ LOW STOCK ALERT

Your product is running low on stock and needs attention:

PRODUCT: {product_name}{variant_text}
CURRENT STOCK: {current_stock} units
THRESHOLD: {threshold} units

ACTION REQUIRED:
Please restock this product as soon as possible to avoid running out of stock and missing potential sales.

WHAT TO DO:
1. Log in to your seller dashboard
2. Go to Product Management or Variant Inventory
3. Update the stock quantity for this product

Don't let your customers down - restock now!

Best regards,
MStyle Team
"""
        mail.send(msg)
        print(f"✅ Low stock email sent to {seller_email} for {product_name}{variant_text}")
        return True
    except Exception as e:
        print(f"❌ Error sending low stock email to {seller_email}: {str(e)}")
        return False

def send_out_of_stock_notification_email(seller_email, product_name, variant_info=None):
    """Send out of stock alert email to seller"""
    try:
        variant_text = ""
        if variant_info:
            variant_text = f" ({variant_info['color']} - {variant_info['size']})"
        
        msg = Message(
            f'🚨 Out of Stock Alert - {product_name}',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[seller_email]
        )
        
        msg.body = f"""Hello!

🚨 OUT OF STOCK ALERT

Your product is now completely out of stock:

PRODUCT: {product_name}{variant_text}
CURRENT STOCK: 0 units

URGENT ACTION REQUIRED:
This product is no longer available for purchase. Restock immediately to resume sales!

WHAT TO DO:
1. Log in to your seller dashboard
2. Go to Product Management or Variant Inventory
3. Update the stock quantity for this product

Your customers are waiting - restock now!

Best regards,
MStyle Team
"""
        mail.send(msg)
        print(f"✅ Out of stock email sent to {seller_email} for {product_name}{variant_text}")
        return True
    except Exception as e:
        print(f"❌ Error sending out of stock email to {seller_email}: {str(e)}")
        return False

def create_low_stock_notification(seller_email, product_name, current_stock, threshold, product_id, variant_info=None):
    """Create in-app notification for low stock"""
    connection = None
    cursor = None
    try:
        variant_text = ""
        if variant_info:
            variant_text = f" ({variant_info['color']} - {variant_info['size']})"
        
        message = f"⚠️ Low Stock Alert: {product_name}{variant_text} - Only {current_stock} units left (threshold: {threshold})"
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type, is_read, created_at)
            VALUES (%s, %s, %s, FALSE, NOW())
        """, (seller_email, message, 'low_stock'))
        
        connection.commit()
        print(f"✅ Low stock notification created for {seller_email}: {product_name}{variant_text}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating low stock notification: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return False
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

def create_out_of_stock_notification(seller_email, product_name, product_id, variant_info=None):
    """Create in-app notification for out of stock"""
    connection = None
    cursor = None
    try:
        variant_text = ""
        if variant_info:
            variant_text = f" ({variant_info['color']} - {variant_info['size']})"
        
        message = f"🚨 Out of Stock: {product_name}{variant_text} - Product is now unavailable for purchase"
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type, is_read, created_at)
            VALUES (%s, %s, %s, FALSE, NOW())
        """, (seller_email, message, 'out_of_stock'))
        
        connection.commit()
        print(f"✅ Out of stock notification created for {seller_email}: {product_name}{variant_text}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating out of stock notification: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return False
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

def check_and_notify_stock_levels(product_id, seller_email, new_quantity, threshold, product_name, variant_info=None):
    """Check stock levels and send notifications if needed"""
    try:
        # Check if out of stock
        if new_quantity <= 0:
            # Send out of stock notifications
            send_out_of_stock_notification_email(seller_email, product_name, variant_info)
            create_out_of_stock_notification(seller_email, product_name, product_id, variant_info)
            print(f"📢 Out of stock notifications sent for {product_name}")
        
        # Check if low stock (but not out of stock)
        elif new_quantity <= threshold:
            # Send low stock notifications
            send_low_stock_notification_email(seller_email, product_name, new_quantity, threshold, variant_info)
            create_low_stock_notification(seller_email, product_name, new_quantity, threshold, product_id, variant_info)
            print(f"📢 Low stock notifications sent for {product_name}")
        
        return True
    except Exception as e:
        print(f"❌ Error in check_and_notify_stock_levels: {str(e)}")
        return False

def get_user_by_email(email):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
    user = cursor.fetchone()
    conn.close()
    return user
def update_password_in_db(email, new_password):
    conn = get_db_connection()
    cursor = conn.cursor()
    # Hash the password before storing it
    hashed_password = generate_password_hash(new_password)
    cursor.execute("UPDATE users SET password = %s WHERE email = %s", (hashed_password, email))
    conn.commit()
    conn.close()

@app.route('/')
def home():
    # Get pagination parameters
    page = request.args.get('page', 1, type=int)
    per_page = 12  # 12 products per page
    offset = (page - 1) * per_page
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get total count of products (including out of stock)
        cursor.execute("SELECT COUNT(*) as total FROM products WHERE is_active = 1")
        total_count = cursor.fetchone()['total']
        
        # Calculate total pages
        total_pages = (total_count + per_page - 1) // per_page
        
        # Get paginated products for homepage with real-time ratings (including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                   p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, 
                     p.image, p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC, p.id DESC 
            LIMIT %s OFFSET %s
        """, (per_page, offset))
        all_products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in all_products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Also get featured products for the featured section
        featured_products = get_featured_products(6)
        
        # Get promotional products for hero section
        promotional_products = get_promotional_products()
        
        cursor.close()
        connection.close()
        
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        all_products = []
        featured_products = []
        total_pages = 0
        total_count = 0
    
    return render_template('index.html', 
                         featured_products=featured_products,
                         all_products=all_products,
                         promotional_products=promotional_products,
                         current_page=page,
                         total_pages=total_pages,
                         total_products=total_count)

@app.route('/backtologin', methods=['GET', 'POST'])
def backtologin():
    featured_products = get_featured_products()
    promotional_products = get_promotional_products()
    return render_template('index.html', 
                         featured_products=featured_products,
                         promotional_products=promotional_products)

@app.route('/test-db')
def test_db():
    """Test route to check database connectivity"""
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("SELECT 1")
        result = cursor.fetchone()
        cursor.close()
        db.close()
        return f"Database connection successful! Result: {result}"
    except Exception as e:
        return f"Database connection failed: {str(e)}"

#----------------------------------------------------------------------
                         #LOGIN RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')

        # Admin login check
        if email == 'stylemens2025@gmail.com' and password == 'admin':
            session['user_id'] = 0
            session['user_type'] = 'Admin'
            session['email'] = email
            return redirect(url_for('admin_dashboard'))

        try:
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)
            
            # Check in pending_users first
            cursor.execute('SELECT * FROM pending_users WHERE email = %s', (email,))
            pending_user = cursor.fetchone()
            
            if pending_user:
                if pending_user['status'] == 'pending':
                    flash('Your account is still pending approval. Please wait for admin approval.', 'info')
                    return redirect(url_for('login'))
                elif pending_user['status'] == 'rejected':
                    flash(f'Your registration was rejected. Reason: {pending_user.get("rejection_reason", "No reason provided")}', 'error')
                    return redirect(url_for('login'))
            
            # Check in users table
            cursor.execute('SELECT * FROM users WHERE email = %s', (email,))
            user = cursor.fetchone()
            
            if user:
                # Check if user is banned or has inactive status
                user_status = user.get('status', 'active')
                is_banned = user.get('is_banned', False)
                
                if user_status == 'banned' or (is_banned and user_status != 'suspended'):
                    ban_reason = user.get('ban_reason', 'No reason provided')
                    flash(f'Your account has been permanently banned. Reason: {ban_reason}', 'error')
                    return redirect(url_for('login'))
                elif user_status == 'suspended':
                    suspend_reason = user.get('ban_reason', 'No reason provided')
                    ban_end_date = user.get('ban_end_date')
                    
                    if ban_end_date:
                        # Format the end date nicely
                        end_date_str = ban_end_date.strftime('%B %d, %Y at %I:%M %p')
                        flash(f'Your account is temporarily suspended until {end_date_str}. Reason: {suspend_reason}', 'error')
                    else:
                        flash(f'Your account is currently suspended. Reason: {suspend_reason}. Please contact support.', 'error')
                    return redirect(url_for('login'))
                elif user_status == 'inactive':
                    flash('Your account is inactive. Please contact support to reactivate.', 'info')
                    return redirect(url_for('login'))
                
                # Check password - handle both hashed and plain text passwords
                password_valid = False
                
                # First try hashed password comparison
                try:
                    if check_password_hash(user['password'], password):
                        password_valid = True
                except:
                    # If hashed comparison fails, try plain text comparison
                    if user['password'] == password:
                        password_valid = True
                
                if password_valid:
                    # Set up user session
                    session['user_id'] = user['id']
                    session['email'] = user['email']
                    session['user_type'] = user['user_type']
                    session['first_name'] = user['first_name']
                    session['address'] = user.get('address', '')
                    
                    print(f"DEBUG: User {user['email']} logged in successfully")
                    
                    
                    if user['user_type'].lower() == 'buyer':
                        return redirect(url_for('homepage'))
                    elif user['user_type'].lower() == 'seller':
                        return redirect(url_for('seller_dashboard'))
                    elif user['user_type'].lower() == 'rider':
                        return redirect(url_for('rider_dashboard'))
                    else:
                        return redirect(url_for('login'))  # Default fallback
                else:
                    print(f"DEBUG: Invalid password for user {email}")
                    flash('Invalid email or password', 'error')
            else:
                print(f"DEBUG: No user found with email {email}")
                flash('Invalid email or password', 'error')
                
        except mysql.connector.Error as e:
            print(f"Login error: {str(e)}")
            flash('An error occurred during login. Please try again.', 'error')
        finally:
            if 'db' in locals():
                cursor.close()
                db.close()
        return redirect(url_for('login'))
    
    # GET request - show login form
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('home'))

#----------------------------------------------------------------------
                         #OTP RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/api/send-otp', methods=['POST'])
def send_otp():
    data = request.get_json()
    email = data.get('email')
    
    if not email:
        return jsonify({'success': False, 'message': 'Email is required'}), 400
    
    # Check if email already exists
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT email FROM users WHERE email = %s', (email,))
    if cursor.fetchone():
        cursor.close()
        conn.close()
        return jsonify({'success': False, 'message': 'Email already registered'}), 400
    cursor.close()
    conn.close()
    
    # Generate and store OTP
    otp = generate_otp()
    otp_expiry = datetime.now() + timedelta(minutes=10)
    otp_storage[email] = {
        'otp': otp,
        'expiry': otp_expiry,
        'verified': False
    }
    
    # Try to send email
    try:
        msg = Message(
            'Your MStyle Verification Code',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[email]
        )
        msg.body = f"Your verification code is: {otp}"
        
        mail.send(msg)
        print(f"OTP email sent to {email}")  # Debug line
        
        return jsonify({
            'success': True,
            'message': 'OTP sent successfully'
        })
    except Exception as e:
        print(f"Error sending email: {str(e)}")  # Debug line
        return jsonify({
            'success': False,
            'message': 'Failed to send OTP. Please try again later.'
        }), 500

@app.route('/api/verify-otp', methods=['POST'])
def verify_otp():
    """Verify OTP entered by user"""
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': 'No data provided'}), 400

        email = data.get('email')
        otp_entered = data.get('otp')
        
        if not email or not otp_entered:
            return jsonify({'success': False, 'message': 'Email and OTP are required'}), 400
        
        # Get stored OTP data
        stored_otp_data = otp_storage.get(email)
        
        # Check if OTP exists for this email
        if not stored_otp_data:
            return jsonify({
                'success': False, 
                'message': 'No OTP found for this email. Please request a new one.'
            }), 400
        
        # Check if OTP is expired
        if datetime.now() > stored_otp_data['expiry']:
            # Remove expired OTP
            del otp_storage[email]
            return jsonify({
                'success': False, 
                'message': 'OTP has expired. Please request a new one.'
            }), 400
        
        # Convert both to string for comparison to avoid type issues
        if str(stored_otp_data['otp']) != str(otp_entered):
            return jsonify({
                'success': False, 
                'message': 'Invalid OTP. Please try again.'
            }), 400
        
        # Mark OTP as verified
        stored_otp_data['verified'] = True
        
        return jsonify({
            'success': True, 
            'message': 'OTP verified successfully'
        })
        
    except Exception as e:
        print(f"Error in verify_otp: {str(e)}")
        return jsonify({
            'success': False,
            'message': 'An error occurred while verifying OTP. Please try again.'
        }), 500
        
#----------------------------------------------------------------------
                         #REGISTER RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/register', methods=['POST'])
def register():
    # Check if OTP is verified
    email = request.form.get('email')
    otp_entered = request.form.get('otp')
    
    if not email or not otp_entered:
        flash('Email verification is required', 'error')
        return redirect(url_for('register'))
    
    stored_otp_data = otp_storage.get(email)
    
    # Check if OTP exists, is not expired, and is verified
    if not stored_otp_data or datetime.now() > stored_otp_data['expiry'] or not stored_otp_data['verified']:
        flash('Email verification required or session expired', 'error')
        return redirect(url_for('register'))
    
    # Initialize db and cursor variables
    db = None
    cursor = None
    
    try:
        # Get form data
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        phone_number = request.form.get('phone_number')
        house_no_street = request.form.get('house_no_street')
        region = request.form.get('region')
        province = request.form.get('province')
        municipality = request.form.get('municipality')
        barangay = request.form.get('barangay')
        zip_code = request.form.get('zip_code')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        user_type = request.form.get('user_type')
        
        print(f"DEBUG: Form data received - First: {first_name}, Last: {last_name}, Email: {email}, User Type: {user_type}")
        print(f"DEBUG: Address components - {house_no_street}, {barangay}, {municipality}, {province}, {region}, {zip_code}")
        
        # Validate required fields
        required_fields = {
            'first_name': first_name,
            'last_name': last_name,
            'phone_number': phone_number,
            'house_no_street': house_no_street,
            'region': region,
            'province': province,
            'municipality': municipality,
            'barangay': barangay,
            'zip_code': zip_code,
            'password': password,
            'user_type': user_type
        }
        
        for field_name, field_value in required_fields.items():
            if not field_value or field_value.strip() == '':
                return render_template('register.html', error=f"{field_name.replace('_', ' ').title()} is required.")
        
        # Combine address components into a single string
        address = f"{house_no_street}, {barangay}, {municipality}, {province}, {region}, {zip_code}"
        print(f"DEBUG: Final address: {address}")
        
        # Validate phone number: It must be 10 digits long
        if not phone_number.isdigit() or len(phone_number) != 10:
            return render_template('register.html', error="Phone number must be exactly 10 digits.")

        # Validate password length (6-8 characters for security)
        if len(password) < 6 or len(password) > 8:
            return render_template('register.html', error="Password must be between 6-8 characters for security.")

        # Check if passwords match
        if password != confirm_password:
            return render_template('register.html', error="Passwords do not match.")
            
        # Check if user exists in either users or pending_users
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Check in users table
        cursor.execute('SELECT * FROM users WHERE email = %s', (email,))
        if cursor.fetchone():
            cursor.close()
            db.close()
            flash('Email already registered. Please log in instead.', 'error')
            return redirect(url_for('login'))
            
        # Check in pending_users table
        cursor.execute('SELECT * FROM pending_users WHERE email = %s', (email,))
        pending_user = cursor.fetchone()
        
        if pending_user:
            if pending_user['status'] == 'pending':
                cursor.close()
                db.close()
                flash('Your registration is pending approval. Please wait for admin approval.', 'info')
                return redirect(url_for('login'))
            elif pending_user['status'] == 'approved':
                cursor.close()
                db.close()
                flash('Your account has been approved. Please log in.', 'success')
                return redirect(url_for('login'))
            elif pending_user['status'] == 'rejected':
                # User was rejected, allow them to re-register by updating their record
                print(f"DEBUG: User {email} was previously rejected, allowing re-registration")
                # We'll update their record instead of inserting a new one
                update_existing_user = True
            else:
                # Handle any other status or null status
                update_existing_user = True
        else:
            update_existing_user = False
        
        # Handle file uploads
        def save_uploaded_file(file, folder):
            if file and file.filename:
                try:
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    filename = f"{timestamp}_{secure_filename(file.filename)}"
                    upload_folder = os.path.join(app.config['UPLOAD_FOLDER'], folder)
                    os.makedirs(upload_folder, exist_ok=True)
                    file_path = os.path.join(upload_folder, filename)
                    file.save(file_path)
                    print(f"DEBUG: File saved successfully to {file_path}")
                    return file_path
                except Exception as file_error:
                    print(f"DEBUG: Error saving file: {str(file_error)}")
                    return None
            return None
        
        # Save uploaded files
        valid_id_file = request.files.get('valid_id')
        valid_id_path = None
        
        # Only require valid ID for buyers and riders
        if user_type.lower() in ['buyer', 'rider']:
            if not valid_id_file or not valid_id_file.filename:
                return render_template('register.html', error="Valid ID is required for buyers and riders.")
            valid_id_path = save_uploaded_file(valid_id_file, 'ids')
            if not valid_id_path:
                return render_template('register.html', error="Failed to upload valid ID. Please try again.")
        elif valid_id_file and valid_id_file.filename:
            # Optional upload for other user types
            valid_id_path = save_uploaded_file(valid_id_file, 'ids')
        
        # Handle rider-specific data
        vehicle_type = None
        vehicle_model = None
        vehicle_plate_number = None
        vehicle_year_model = None
        or_cr_path = None
        nbi_clearance_path = None
        
        if user_type.lower() == 'rider':
            # Get vehicle information
            vehicle_type = request.form.get('vehicle_type')
            vehicle_model = request.form.get('vehicle_model')
            vehicle_plate_number = request.form.get('plate_number')
            vehicle_year_model = request.form.get('year_model')
            
            print(f"DEBUG: Rider vehicle info - Type: {vehicle_type}, Model: {vehicle_model}, Plate: {vehicle_plate_number}, Year: {vehicle_year_model}")
            
            # Validate vehicle information
            if not all([vehicle_type, vehicle_model, vehicle_plate_number, vehicle_year_model]):
                return render_template('register.html', error="All vehicle information is required for riders.")
            
            # Handle rider document uploads
            or_cr_file = request.files.get('or_cr')
            nbi_clearance_file = request.files.get('nbi_clearance')
            
            if not or_cr_file or not or_cr_file.filename:
                return render_template('register.html', error="OR/CR document is required for riders.")
            if not nbi_clearance_file or not nbi_clearance_file.filename:
                return render_template('register.html', error="NBI Clearance is required for riders.")
            
            # Save rider documents
            or_cr_path = save_uploaded_file(or_cr_file, 'rider_docs')
            nbi_clearance_path = save_uploaded_file(nbi_clearance_file, 'rider_docs')
            
            if not or_cr_path:
                return render_template('register.html', error="Failed to upload OR/CR document. Please try again.")
            if not nbi_clearance_path:
                return render_template('register.html', error="Failed to upload NBI Clearance. Please try again.")
            
            print(f"DEBUG: Rider documents saved - OR/CR: {or_cr_path}, NBI: {nbi_clearance_path}")
        
        # Hash password
        hashed_password = generate_password_hash(password)
        
        # Insert or update pending_users based on whether user exists
        if update_existing_user:
            # Update existing rejected user's record
            cursor.execute('''
                UPDATE pending_users 
                SET password = %s, first_name = %s, last_name = %s, phone_number = %s, 
                    address = %s, user_type = %s, valid_id_path = %s, 
                    vehicle_type = %s, vehicle_model = %s, vehicle_plate_number = %s, vehicle_year_model = %s,
                    or_cr_path = %s, nbi_clearance_path = %s,
                    status = 'pending', created_at = CURRENT_TIMESTAMP, rejection_reason = NULL
                WHERE email = %s
            ''', (hashed_password, first_name, last_name, phone_number, address,
                  user_type.lower(), valid_id_path, vehicle_type, vehicle_model, 
                  vehicle_plate_number, vehicle_year_model, or_cr_path, nbi_clearance_path, email))
            print(f"DEBUG: Updated existing user record for {email}")
        else:
            # Insert new user
            cursor.execute('''
                INSERT INTO pending_users 
                (email, password, first_name, last_name, phone_number, address,
                 user_type, valid_id_path, vehicle_type, vehicle_model, vehicle_plate_number, 
                 vehicle_year_model, or_cr_path, nbi_clearance_path, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ''', (email, hashed_password, first_name, last_name, phone_number, address,
                  user_type.lower(), valid_id_path, vehicle_type, vehicle_model, 
                  vehicle_plate_number, vehicle_year_model, or_cr_path, nbi_clearance_path, 'pending'))
            print(f"DEBUG: Inserted new user record for {email}")
        
        db.commit()
        
        # Remove OTP after successful registration
        if email in otp_storage:
            del otp_storage[email]
        
        # Send approval email (implement this function)
        # send_approval_notification(email, first_name, user_type)
        
        flash('Your registration is pending approval. Please wait for admin approval.', 'info')
        return redirect(url_for('login'))
        
    except mysql.connector.Error as db_error:
        if db:
            db.rollback()
        print(f"Database error during registration: {str(db_error)}")
        flash(f'Database error during registration: {str(db_error)}', 'error')
        return render_template('register.html', error=f'Database error: {str(db_error)}')
    except Exception as e:
        if db:
            db.rollback()
        print(f"Error during registration: {str(e)}")
        import traceback
        traceback.print_exc()
        flash(f'An error occurred during registration: {str(e)}', 'error')
        return render_template('register.html', error=f'Registration error: {str(e)}')
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

@app.route('/otp_verification', methods=['GET', 'POST'])
def otp_verification():
    if request.method == 'POST':
        user_otp = request.get_json().get('otp')  # Get the OTP entered by the user from JSON

        # Check if the OTP exists in the session and if it matches
        if 'otp' in session and int(user_otp) == session['otp']:
            # Finalize registration by saving user data
            registration_data = session.get('registration_data')
            if registration_data:
                try:
                    db = get_db_connection()  # Ensure this function returns a valid DB connection
                    cursor = db.cursor()
                    
                    # Insert into users table
                    cursor.execute('''INSERT INTO users (first_name, last_name, email, phone_number, address, password, user_type)
                                          VALUES (%s, %s, %s, %s, %s, %s, %s)''',
                                       (registration_data['first_name'], registration_data['last_name'], session['email'], 
                                        registration_data['phone_number'], registration_data['address'], 
                                        registration_data['password'], registration_data['user_type']))
                    db.commit()
                    response_data = {'success': True, 'message': 'Registration successful.'}
                    
                    cursor.close()
                    db.close()

                    # Clear the registration data from the session
                    session.pop('registration_data', None)

                except mysql.connector.Error as err:
                    response_data = {'success': False, 'error': f"Error: {err}"}
                    return jsonify(response_data)  # Return error in JSON format

            return jsonify(response_data)  # Return response data as JSON
        else:
            return jsonify(success=False, error="Invalid OTP")  # Return JSON response for invalid OTP

    return render_template('otp_verification.html')

@app.route('/register')
def register_page():
    return render_template('register.html')

@app.route('/terms_conditions')
def terms_conditions():
    """Route for Terms and Conditions page"""
    return render_template('terms_conditions.html')

@app.route('/privacy_policy')
def privacy_policy():
    """Route for Privacy Policy page"""
    return render_template('privacy_policy.html')

@app.route('/seller_register', methods=['GET', 'POST'])
def seller_register():
    if request.method == 'POST':
        try:
            # Get form data
            first_name = request.form.get('first_name')
            last_name = request.form.get('last_name')
            business_name = request.form.get('business_name')
            phone_number = request.form.get('phone_number')
            house_no_street = request.form.get('house_no_street')
            region = request.form.get('region')
            province = request.form.get('province')
            municipality = request.form.get('municipality')
            barangay = request.form.get('barangay')
            zip_code = request.form.get('zip_code')
            business_type = request.form.get('business_type')
            email = request.form.get('email')
            otp = request.form.get('otp')
            password = request.form.get('password')
            confirm_password = request.form.get('confirm_password')
            
            # Validate passwords
            if not password or not confirm_password:
                flash('Password and confirm password are required.', 'error')
                return render_template('seller_register.html', error='Password and confirm password are required.')
            
            if password != confirm_password:
                flash('Passwords do not match.', 'error')
                return render_template('seller_register.html', error='Passwords do not match.')
            
            if len(password) < 6 or len(password) > 8:
                flash('Password must be between 6-8 characters for security.', 'error')
                return render_template('seller_register.html', error='Password must be between 6-8 characters for security.')
            
            # Hash password
            hashed_password = generate_password_hash(password)
            
            # Construct full address
            address = f"{house_no_street}, {barangay}, {municipality}, {province}, {region} {zip_code}"
            
            # Handle file uploads based on business type
            def save_uploaded_file(file, folder):
                if file and file.filename:
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    filename = f"{timestamp}_{secure_filename(file.filename)}"
                    upload_folder = os.path.join(app.config['UPLOAD_FOLDER'], folder)
                    os.makedirs(upload_folder, exist_ok=True)
                    file_path = os.path.join(upload_folder, filename)
                    file.save(file_path)
                    return file_path
                return None
            
            # Initialize document paths
            valid_id_path = None
            dti_path = None
            bir_path = None
            business_permit_path = None
            
            if business_type == 'individual':
                # Individual seller - only valid ID required
                valid_id_file = request.files.get('valid_id')
                if valid_id_file and valid_id_file.filename:
                    valid_id_path = save_uploaded_file(valid_id_file, 'seller_docs')
                else:
                    flash('Valid ID is required for individual sellers.', 'error')
                    return render_template('seller_register.html', error='Valid ID is required for individual sellers.')
                    
            elif business_type == 'business':
                # Business seller - all documents required
                valid_id_file = request.files.get('valid_id_business')
                dti_file = request.files.get('dti')
                bir_file = request.files.get('bir')
                business_permit_file = request.files.get('business_permit')
                
                if valid_id_file and valid_id_file.filename:
                    valid_id_path = save_uploaded_file(valid_id_file, 'seller_docs')
                else:
                    flash('Valid ID is required for business sellers.', 'error')
                    return render_template('seller_register.html', error='Valid ID is required for business sellers.')
                    
                if dti_file and dti_file.filename:
                    dti_path = save_uploaded_file(dti_file, 'seller_docs')
                else:
                    flash('DTI Certificate is required for business sellers.', 'error')
                    return render_template('seller_register.html', error='DTI Certificate is required for business sellers.')
                    
                if bir_file and bir_file.filename:
                    bir_path = save_uploaded_file(bir_file, 'seller_docs')
                else:
                    flash('BIR Certificate is required for business sellers.', 'error')
                    return render_template('seller_register.html', error='BIR Certificate is required for business sellers.')
                    
                if business_permit_file and business_permit_file.filename:
                    business_permit_path = save_uploaded_file(business_permit_file, 'seller_docs')
                else:
                    flash('Business Permit is required for business sellers.', 'error')
                    return render_template('seller_register.html', error='Business Permit is required for business sellers.')
            
            # Connect to database
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)
            
            # Check if email already exists in pending_sellers
            cursor.execute('SELECT * FROM pending_sellers WHERE email = %s', (email,))
            pending_seller_dict = cursor.fetchone()
            
            update_existing_seller = False
            if pending_seller_dict:
                
                if pending_seller_dict['status'] == 'pending':
                    cursor.close()
                    db.close()
                    flash('You already have a pending seller application. Please wait for admin approval.', 'info')
                    return render_template('login.html')
                elif pending_seller_dict['status'] == 'approved':
                    cursor.close()
                    db.close()
                    flash('Your seller account has already been approved. Please log in.', 'success')
                    return redirect(url_for('login'))
                elif pending_seller_dict['status'] == 'rejected':
                    # User was rejected, allow them to re-register by updating their record
                    print(f"DEBUG: Seller {email} was previously rejected, allowing re-registration")
                    update_existing_seller = True
                else:
                    # Handle any other status
                    update_existing_seller = True
            
            # Check if email already exists in users table
            cursor.execute('SELECT * FROM users WHERE email = %s', (email,))
            if cursor.fetchone():
                cursor.close()
                db.close()
                flash('This email is already registered as a user.', 'error')
                return render_template('seller_register.html')
            
            # Insert or update pending_sellers based on whether seller exists
            if update_existing_seller:
                # Update existing rejected seller's record
                cursor.execute('''
                    UPDATE pending_sellers 
                    SET first_name = %s, last_name = %s, business_name = %s, phone_number = %s, 
                        address = %s, business_type = %s, password = %s, valid_id_path = %s, 
                        dti_path = %s, bir_path = %s, business_permit_path = %s, 
                        status = 'pending', created_at = %s, rejection_reason = NULL
                    WHERE email = %s
                ''', (first_name, last_name, business_name, phone_number, address,
                      business_type, hashed_password, valid_id_path, dti_path, bir_path, business_permit_path,
                      datetime.now(), email))
                print(f"DEBUG: Updated existing seller record for {email}")
            else:
                # Insert new seller
                cursor.execute('''
                    INSERT INTO pending_sellers 
                    (first_name, last_name, business_name, phone_number, address, 
                     business_type, email, password, valid_id_path, dti_path, bir_path, business_permit_path, 
                     status, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ''', (first_name, last_name, business_name, phone_number, address,
                      business_type, email, hashed_password, valid_id_path, dti_path, bir_path, business_permit_path,
                      'pending', datetime.now()))
                print(f"DEBUG: Inserted new seller record for {email}")
            
            db.commit()
            cursor.close()
            db.close()
            
            flash('Your seller application has been submitted successfully! We will review your application and contact you within 2-3 business days.', 'success')
            return redirect(url_for('login'))
            
        except Exception as e:
            flash(f'An error occurred while submitting your application: {str(e)}', 'error')
            return render_template('seller_register.html', error=f'An error occurred: {str(e)}')
    
    # GET request - show the seller registration form
    return render_template('seller_register.html')
    
#----------------------------------------------------------------------
                         #FORGOT PASSWORD RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        if 'email' in request.form:
            email = request.form['email']
            user = get_user_by_email(email)

            if user:
                # Generate a password reset code
                reset_code = randint(100000, 999999)

                # Send the reset email
                msg = Message(
                    subject="Password Reset Request",
                    sender=app.config["MAIL_DEFAULT_SENDER"],
                    recipients=[email]
                )
                msg.body = f"Hello, {user['first_name']}!\n\nTo reset your password, please use the following code:\n\n{reset_code}\n\nIf you didn't request this, please ignore this email."
                mail.send(msg)

                # Store the reset code and email in the session
                session['reset_code'] = reset_code
                session['user_email'] = email

                flash("A password reset email has been sent to your email address.", "success")
                return render_template('forgot_password.html', email_sent=True, step='code')

            else:
                flash("Email not found. Please check and try again.", "error")
                return redirect(url_for('forgot_password'))

    return render_template('forgot_password.html')

@app.route('/verify_reset_code', methods=['POST'])
def verify_reset_code():
    if 'reset_code' in request.form:
        entered_code = request.form['reset_code']
        
        # Verify the reset code
        if entered_code == str(session.get('reset_code')):
            # Code is correct, show password reset form
            return render_template('forgot_password.html', email_sent=True, step='password', code_verified=True)
        else:
            flash("Invalid reset code. Please try again.", "error")
            return render_template('forgot_password.html', email_sent=True, step='code')
    
    return redirect(url_for('forgot_password'))

@app.route('/reset_password', methods=['POST'])
def reset_password():
    if 'new_password' in request.form and 'confirm_password' in request.form:
        new_password = request.form['new_password']
        confirm_password = request.form['confirm_password']
        
        # Check if code was verified
        if not session.get('reset_code'):
            flash("Please verify your reset code first.", "error")
            return redirect(url_for('forgot_password'))
            
        if new_password == confirm_password:
            # Update password in database
            update_password_in_db(session['user_email'], new_password)
            
            # Clear session data
            session.pop('reset_code', None)
            session.pop('user_email', None)
            
            flash("Your password has been reset successfully!", "success")
            return redirect(url_for('login'))
        else:
            flash("Passwords do not match. Please try again.", "error")
            return render_template('forgot_password.html', email_sent=True, step='password', code_verified=True)
    
    return redirect(url_for('forgot_password'))

@app.route('/change-password', methods=['POST'])
def change_password():
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'You need to log in to change your password.'}), 401

    try:
        # Get form data
        data = request.get_json() if request.is_json else request.form
        old_password = data.get('old_password')
        new_password = data.get('new_password')
        confirm_password = data.get('confirm_password')

        # Validate inputs
        if not all([old_password, new_password, confirm_password]):
            return jsonify({'success': False, 'message': 'All fields are required.'}), 400

        if new_password != confirm_password:
            return jsonify({'success': False, 'message': 'New password and confirm password do not match.'}), 400

        # Get database connection
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get user data
        cursor.execute("SELECT * FROM users WHERE id = %s", (session['user_id'],))
        user = cursor.fetchone()

        if not user:
            return jsonify({'success': False, 'message': 'User not found.'}), 404

        # Verify old password - handle both hashed and plain text passwords
        password_valid = False
        
        # First try hashed password comparison
        try:
            if check_password_hash(user['password'], old_password):
                password_valid = True
        except:
            # If hashed comparison fails, try plain text comparison
            if user['password'] == old_password:
                password_valid = True
        
        if not password_valid:
            return jsonify({'success': False, 'message': 'Incorrect current password.'}), 400

        # Update password - try hashed first, fallback to plain text if database constraint fails
        try:
            # Hash the new password
            hashed_new_password = generate_password_hash(new_password)
            
            # Try to update with hashed password
            cursor.execute(
                "UPDATE users SET password = %s WHERE id = %s",
                (hashed_new_password, session['user_id'])
            )
            connection.commit()
            
        except Exception as db_error:
            # If hashed password fails (likely due to field length), try plain text
            print(f"Hashed password update failed: {db_error}")
            print("Falling back to plain text password storage")
            
            try:
                cursor.execute(
                    "UPDATE users SET password = %s WHERE id = %s",
                    (new_password, session['user_id'])
                )
                connection.commit()
            except Exception as fallback_error:
                raise Exception(f"Both hashed and plain text password updates failed: {fallback_error}")

        return jsonify({
            'success': True,
            'message': 'Password updated successfully!'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'An error occurred: {str(e)}'
        }), 500
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()

@app.route('/check-old-password', methods=['POST'])
def check_old_password():
    user_id = session.get('user_id')
    if user_id is None:
        return jsonify(valid=False), 401  # User not logged in

    data = request.get_json()
    old_password = data.get("old_password")

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Fetch the stored password for comparison
        cursor.execute("SELECT password FROM users WHERE id = %s", (user_id,))
        user_data = cursor.fetchone()
        
        if user_data:
            # Check password - handle both hashed and plain text passwords
            password_valid = False
            
            # First try hashed password comparison
            try:
                if check_password_hash(user_data['password'], old_password):
                    password_valid = True
            except:
                # If hashed comparison fails, try plain text comparison
                if user_data['password'] == old_password:
                    password_valid = True
            
            return jsonify(valid=password_valid)
        else:
            return jsonify(valid=False)  # User not found

    except mysql.connector.Error as err:
        print("Database error:", err)
        return jsonify(valid=False), 500

    finally:
        cursor.close()
        connection.close()


#----------------------------------------------------------------------
                         #HOMEPAGE RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/homepage')
def homepage():
    # Ensure the user is logged in
    if 'user_id' not in session:
        return redirect(url_for('home'))  # Redirect to login if not logged in
    
    # Get pagination parameters
    page = request.args.get('page', 1, type=int)
    per_page = 12  # 12 products per page
    offset = (page - 1) * per_page
    
    # Get user data from database
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        user_id = session['user_id']
        
        # Get user data
        cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
        user_data = cursor.fetchone()
        
        # Get total count of products (only active products for buyers, including out of stock)
        cursor.execute("SELECT COUNT(*) as total FROM products WHERE is_active = 1")
        total_count = cursor.fetchone()['total']
        
        # Calculate total pages
        total_pages = (total_count + per_page - 1) // per_page
        
        # Get paginated products with real-time ratings (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                   p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, 
                     p.image, p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC, p.id DESC 
            LIMIT %s OFFSET %s
        """, (per_page, offset))
        all_products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in all_products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get promotional products for hero section
        promotional_products = get_promotional_products()
        
        cursor.close()
        connection.close()
        
        if user_data:
            user_name = f"{user_data['first_name']} {user_data['last_name']}"
        else:
            user_name = "User"  # Fallback if user data not found
            
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        user_name = "User"  # Fallback on database error
        all_products = []
        total_pages = 0
        total_count = 0
    
    return render_template('homepage.html', 
                         user_name=user_name,
                         user_email=session.get('email', 'User'),
                         all_products=all_products,
                         promotional_products=promotional_products,
                         current_page=page,
                         total_pages=total_pages,
                         total_products=total_count)
@app.route('/search')
def search():
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            connection.close()
        except:
            pass
    
    query = request.args.get('query', '').strip()
    category = request.args.get('category', '').strip()
    sort_by = request.args.get('sort', 'relevance')
    page = request.args.get('page', 1, type=int)
    per_page = 12
    
    if not query:
        return redirect(url_for('home'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Build the search query with improved search logic and real-time ratings
        base_query = """
            SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
                   p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count,
                   CASE 
                       WHEN p.name LIKE %s THEN 3
                       WHEN p.name LIKE %s THEN 2
                       WHEN p.description LIKE %s THEN 1
                       ELSE 0
                   END as relevance_score
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.is_active = 1 AND (
                p.name LIKE %s OR 
                p.description LIKE %s OR 
                p.category LIKE %s OR
                p.variations LIKE %s
            )
        """
        
        # Parameters for relevance scoring and search
        exact_match = f"{query}"
        starts_with = f"{query}%"
        contains = f"%{query}%"
        
        params = [exact_match, starts_with, contains, contains, contains, contains, contains]
        
        # Add category filter if specified
        if category:
            base_query += " AND p.category = %s"
            params.append(category)
        
        # Add GROUP BY clause for the JOIN
        base_query += """
            GROUP BY p.id, p.name, p.category, p.description, p.price, 
                     p.image, p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
        """
        
        # Add sorting
        if sort_by == 'price_low':
            base_query += " ORDER BY p.price ASC, relevance_score DESC"
        elif sort_by == 'price_high':
            base_query += " ORDER BY p.price DESC, relevance_score DESC"
        elif sort_by == 'rating':
            base_query += " ORDER BY COALESCE(AVG(r.rating), 0) DESC, relevance_score DESC"
        elif sort_by == 'newest':
            base_query += " ORDER BY p.id DESC, relevance_score DESC"
        elif sort_by == 'popular':
            base_query += " ORDER BY p.sold DESC, relevance_score DESC"
        else:  # relevance (default)
            base_query += " ORDER BY relevance_score DESC, p.sold DESC, COALESCE(AVG(r.rating), 0) DESC"
        
        # Get total count for pagination (only active products for buyers, including out of stock)
        count_query = """
            SELECT COUNT(*) as total FROM products 
            WHERE is_active = 1 AND (
                name LIKE %s OR 
                description LIKE %s OR 
                category LIKE %s OR
                variations LIKE %s
            )
        """
        count_params = [contains, contains, contains, contains]
        if category:
            count_query += " AND category = %s"
            count_params.append(category)
            
        cursor.execute(count_query, count_params)
        total_count = cursor.fetchone()['total']
        
        # Calculate pagination
        total_pages = (total_count + per_page - 1) // per_page
        offset = (page - 1) * per_page
        
        # Add pagination to main query
        base_query += " LIMIT %s OFFSET %s"
        params.extend([per_page, offset])
        
        # Execute main search query
        cursor.execute(base_query, params)
        products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get available categories for filter (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT DISTINCT category FROM products 
            WHERE is_active = 1 AND (
                name LIKE %s OR 
                description LIKE %s OR 
                category LIKE %s OR
                variations LIKE %s
            )
            ORDER BY category
        """, [contains, contains, contains, contains])
        categories = [row['category'] for row in cursor.fetchall()]
        
    except mysql.connector.Error as err:
        print("Database error:", err)
        products = []
        categories = []
        total_count = 0
        total_pages = 0
        user_name = "User"  # Fallback on database error
    finally:
        cursor.close()
        connection.close()

    return render_template('search_results.html', 
                         products=products, 
                         query=query,
                         user_email=session.get('email', 'User'),
                         category=category,
                         sort_by=sort_by,
                         categories=categories,
                         current_page=page,
                         total_pages=total_pages,
                         total_count=total_count,
                         per_page=per_page,
                         user_name=user_name)

@app.route('/api/search-suggestions')
def search_suggestions():
    query = request.args.get('query', '').strip()
    
    if not query or len(query) < 2:
        return jsonify({'success': False, 'suggestions': []})
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get product suggestions based on name and category (only active products for buyers)
        cursor.execute("""
            SELECT DISTINCT name, category FROM products 
            WHERE quantity > 0 AND is_active = 1 AND (name LIKE %s OR category LIKE %s)
            ORDER BY 
                CASE 
                    WHEN name LIKE %s THEN 1
                    WHEN name LIKE %s THEN 2
                    ELSE 3
                END,
                sold DESC
            LIMIT 8
        """, (f"%{query}%", f"%{query}%", f"{query}%", f"%{query}%"))
        
        suggestions = cursor.fetchall()
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'suggestions': suggestions
        })
        
    except mysql.connector.Error as err:
        print(f"Database error in search suggestions: {err}")
        return jsonify({'success': False, 'suggestions': []})


@app.route('/suits')
def Suit_page():
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            connection.close()
        except:
            pass
    
    try:
        # Get suits and blazers products with real-time ratings
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get suits and blazers products with real-time ratings (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.variations, p.quantity, 
                   p.image, p.sold, p.sizes, p.rating, p.seller_email,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.category IN ('SUITS', 'BLAZERS') AND p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, p.variations, 
                     p.quantity, p.image, p.sold, p.sizes, p.rating, p.seller_email
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC
        """)
        products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get promotional products for suits category
        promotional_products = get_promotional_products(limit=4, category_filter=['SUITS', 'BLAZERS'])
        
        cursor.close()
        connection.close()
        
        return render_template('suits.html', products=products, user_name=user_name, user_email=session.get('email', 'User'), promotional_products=promotional_products)
        
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        return render_template('suits.html', products=[], user_name="User", user_email="User", promotional_products=[])

@app.route('/casual')
def casual_page():
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            connection.close()
        except:
            pass
    
    try:
        # Get casual products with real-time ratings
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get shirts and pants products for casual category with real-time ratings (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.variations, p.quantity, 
                   p.image, p.sold, p.sizes, p.rating, p.seller_email,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.category IN ('SHIRTS', 'PANTS') AND p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, p.variations, 
                     p.quantity, p.image, p.sold, p.sizes, p.rating, p.seller_email
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC
        """)
        products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get promotional products for casual category
        promotional_products = get_promotional_products(limit=4, category_filter=['SHIRTS', 'PANTS'])
        
        cursor.close()
        connection.close()
        
        return render_template('casual.html', products=products, user_name=user_name, user_email=session.get('email', 'User'), promotional_products=promotional_products)
        
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        return render_template('casual.html', products=[], user_name="User", user_email="User", promotional_products=[])

@app.route('/outerwear')
def outerwear_page():
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            connection.close()
        except:
            pass
    
    try:
        # Get outerwear products with real-time ratings
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get outerwear and jackets products with real-time ratings (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.variations, p.quantity, 
                   p.image, p.sold, p.sizes, p.rating, p.seller_email,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.category IN ('OUTERWEAR', 'JACKETS') AND p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, p.variations, 
                     p.quantity, p.image, p.sold, p.sizes, p.rating, p.seller_email
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC
        """)
        products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get promotional products for outerwear category
        promotional_products = get_promotional_products(limit=4, category_filter=['OUTERWEAR', 'JACKETS'])
        
        cursor.close()
        connection.close()
        
        return render_template('outerwear.html', products=products, user_name=user_name, user_email=session.get('email', 'User'), promotional_products=promotional_products)
        
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        return render_template('outerwear.html', products=[], user_name="User", user_email="User", promotional_products=[])

@app.route('/activewear')
def activewear_page():
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            connection.close()
        except:
            pass
    
    try:
        # Get activewear products with real-time ratings
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get activewear and fitness products with real-time ratings (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.variations, p.quantity, 
                   p.image, p.sold, p.sizes, p.rating, p.seller_email,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.category IN ('ACTIVEWEAR', 'FITNESS') AND p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, p.variations, 
                     p.quantity, p.image, p.sold, p.sizes, p.rating, p.seller_email
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC
        """)
        products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get promotional products for activewear category
        promotional_products = get_promotional_products(limit=4, category_filter=['ACTIVEWEAR', 'FITNESS'])
        
        cursor.close()
        connection.close()
        
        return render_template('activewear.html', products=products, user_name=user_name, user_email=session.get('email', 'User'), promotional_products=promotional_products)
        
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        return render_template('activewear.html', products=[], user_name="User", user_email="User", promotional_products=[])

@app.route('/shoes')
def shoes_page():
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            connection.close()
        except:
            pass
    
    try:
        # Get shoes products with real-time ratings
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get shoes and accessories products with real-time ratings (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.variations, p.quantity, 
                   p.image, p.sold, p.sizes, p.rating, p.seller_email,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.category IN ('SHOES', 'ACCESSORIES') AND p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, p.variations, 
                     p.quantity, p.image, p.sold, p.sizes, p.rating, p.seller_email
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC
        """)
        products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get promotional products for shoes category
        promotional_products = get_promotional_products(limit=4, category_filter=['SHOES', 'ACCESSORIES'])
        
        cursor.close()
        connection.close()
        
        return render_template('shoes.html', products=products, user_name=user_name, user_email=session.get('email', 'User'), promotional_products=promotional_products)
        
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        return render_template('shoes.html', products=[], user_name="User", user_email="User", promotional_products=[])

@app.route('/grooming')
def grooming_page():
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            connection.close()
        except:
            pass
    
    try:
        # Get grooming products with real-time ratings
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get grooming products with real-time ratings (only active products for buyers, including out of stock)
        cursor.execute("""
            SELECT p.id, p.name, p.category, p.description, p.price, p.variations, p.quantity, 
                   p.image, p.sold, p.sizes, p.rating, p.seller_email,
                   COALESCE(AVG(r.rating), 0) as calculated_rating,
                   COUNT(r.rating) as review_count
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            WHERE p.category = 'GROOMING' AND p.is_active = 1
            GROUP BY p.id, p.name, p.category, p.description, p.price, p.variations, 
                     p.quantity, p.image, p.sold, p.sizes, p.rating, p.seller_email
            ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC
        """)
        products = cursor.fetchall()
        
        # Update ratings with calculated ratings
        for product in products:
            if product['calculated_rating'] and float(product['calculated_rating']) > 0:
                product['rating'] = round(float(product['calculated_rating']), 1)
            else:
                product['rating'] = None
        
        # Get promotional products for grooming category
        promotional_products = get_promotional_products(limit=4, category_filter='GROOMING')
        
        cursor.close()
        connection.close()
        
        return render_template('grooming.html', products=products, user_name=user_name, user_email=session.get('email', 'User'), promotional_products=promotional_products)
        
    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        return render_template('grooming.html', products=[], user_name="User", user_email="User", promotional_products=[])

@app.route('/view_product/<int:product_id>')
def view_product(product_id):
    # Allow viewing without login, but get user data if logged in
    user_name = None
    if 'user_id' in session:
        try:
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)
            user_id = session['user_id']
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
            cursor.close()
            db.close()
        except:
            pass
    
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    
    # Get product and seller information (only active products for buyers)
    cursor.execute("""
        SELECT p.*, 
               CONCAT(u.first_name, ' ', u.last_name) as seller_name,
               COALESCE(u.business_name, CONCAT(u.first_name, ' ', u.last_name)) as business_name,
               u.profile_picture as seller_profile_picture
        FROM products p 
        JOIN users u ON p.seller_email = u.email 
        WHERE p.id = %s AND p.is_active = 1
    """, (product_id,))
    product = cursor.fetchone()
    
    # Get active promotions for this product
    active_promotion = None
    promotional_price = None
    discount_amount = 0
    
    if product:
        active_promotion = get_active_promotions_for_product(
            product['id'], 
            product['seller_email'], 
            product['category']
        )
        
        if active_promotion:
            promotional_price, discount_amount = calculate_promotional_price(
                product['price'], 
                active_promotion
            )
            
            # Add calculated values to product data
            product['has_promotion'] = True
            try:
                product['promotional_price'] = float(promotional_price) if promotional_price is not None else 0.0
                product['discount_amount'] = float(discount_amount) if discount_amount is not None else 0.0
                product_price_float = float(product['price']) if product['price'] is not None else 0.0
                product['discount_percentage'] = round((product['discount_amount'] / product_price_float) * 100, 1) if product_price_float > 0 else 0
            except (ValueError, TypeError):
                # If conversion fails, set safe defaults
                product['promotional_price'] = float(product['price']) if product['price'] else 0.0
                product['discount_amount'] = 0.0
                product['discount_percentage'] = 0
        else:
            product['has_promotion'] = False
            try:
                product['promotional_price'] = float(product['price']) if product['price'] is not None else 0.0
            except (ValueError, TypeError):
                product['promotional_price'] = 0.0
            product['discount_amount'] = 0.0
            product['discount_percentage'] = 0
    
    # Get reviews for this product
    reviews = []
    review_stats = {'total_reviews': 0, 'average_rating': 0, 'rating_distribution': {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}}
    
    if product:
        cursor.execute("""
            SELECT r.*, 
                   CONCAT(u.first_name, ' ', u.last_name) as customer_name,
                   u.profile_picture,
                   r.seller_response,
                   r.response_date
            FROM reviews r 
            JOIN users u ON r.customer_email = u.email 
            WHERE r.product_id = %s 
            ORDER BY r.created_at DESC
        """, (product_id,))
        reviews = cursor.fetchall()
        
        # Calculate review statistics
        if reviews:
            total_rating = sum(review['rating'] for review in reviews)
            review_stats['total_reviews'] = len(reviews)
            review_stats['average_rating'] = round(total_rating / len(reviews), 1)
            
            # Count ratings distribution
            for review in reviews:
                review_stats['rating_distribution'][review['rating']] += 1
    
    cursor.close()
    db.close()

    if product:
        return render_template('view_product.html', 
                            product=product,
                            seller_name=product['seller_name'],
                            business_name=product['business_name'],
                            user_name=user_name,
                            user_email=session.get('email', 'User'),
                            reviews=reviews,
                            review_stats=review_stats)
    else:
        flash('Product not found!', 'error')
        return redirect(url_for('homepage'))

@app.route('/homepage')
def home_page():
    return render_template('homepage.html')

#----------------------------------------------------------------------
                         #PROFILE MANAGEMENT RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    # Check if user is logged in
    user_id = session.get('user_id')
    user_email = session.get('email', 'User')
    
    if user_id is None:
        flash('You need to log in to access your profile.', 'error')
        return redirect(url_for('home'))  # Redirect to home if not logged in

    if request.method == 'POST':
        try:
            # Get form data
            first_name = request.form.get('first_name')
            last_name = request.form.get('last_name')
            email = request.form.get('email')
            phone_number = request.form.get('phone_number')
            business_name = request.form.get('business_name')
            address = request.form.get('address')
            vehicle_type = request.form.get('vehicle_type')
            vehicle_model = request.form.get('vehicle_model')
            vehicle_plate_number = request.form.get('vehicle_plate_number')
            vehicle_year_model = request.form.get('vehicle_year_model')

            # Handle profile picture upload
            profile_picture_filename = None
            if 'profile_picture' in request.files:
                file = request.files['profile_picture']
                if file and file.filename != '':
                    # Check if file is an image
                    if file.filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
                        # Generate unique filename
                        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                        random_string = ''.join(random.choices(string.ascii_letters + string.digits, k=6))
                        file_extension = file.filename.rsplit('.', 1)[1].lower()
                        profile_picture_filename = f"{timestamp}_{random_string}_profile.{file_extension}"
                        
                        # Save file
                        file_path = os.path.join(app.config['UPLOAD_FOLDER'], profile_picture_filename)
                        file.save(file_path)
                    else:
                        return jsonify({'success': False, 'message': 'Please upload a valid image file (PNG, JPG, JPEG, GIF)'}), 400

            # Update user in database
            connection = get_db_connection()
            cursor = connection.cursor()
            
            # Check if rider fields columns exist and handle accordingly
            user_type = session.get('user_type', '').lower()
            
            if profile_picture_filename:
                if user_type == 'rider':
                    # Try to update with rider fields, fall back if columns don't exist
                    try:
                        cursor.execute(
                            """
                            UPDATE users 
                            SET first_name = %s, last_name = %s, email = %s, 
                                phone_number = %s, address = %s, business_name = %s, 
                                vehicle_type = %s, vehicle_model = %s, vehicle_plate_number = %s, 
                                vehicle_year_model = %s, profile_picture = %s
                            WHERE id = %s
                            """,
                            (first_name, last_name, email, phone_number, address, business_name, 
                             vehicle_type, vehicle_model, vehicle_plate_number, vehicle_year_model, 
                             profile_picture_filename, user_id)
                        )
                    except:
                        # Fallback if rider columns don't exist
                        cursor.execute(
                            """
                            UPDATE users 
                            SET first_name = %s, last_name = %s, email = %s, 
                                phone_number = %s, address = %s, business_name = %s, profile_picture = %s
                            WHERE id = %s
                            """,
                            (first_name, last_name, email, phone_number, address, business_name, profile_picture_filename, user_id)
                        )
                else:
                    cursor.execute(
                        """
                        UPDATE users 
                        SET first_name = %s, last_name = %s, email = %s, 
                            phone_number = %s, address = %s, business_name = %s, profile_picture = %s
                        WHERE id = %s
                        """,
                        (first_name, last_name, email, phone_number, address, business_name, profile_picture_filename, user_id)
                    )
            else:
                if user_type == 'rider':
                    # Try to update with rider fields, fall back if columns don't exist
                    try:
                        cursor.execute(
                            """
                            UPDATE users 
                            SET first_name = %s, last_name = %s, email = %s, 
                                phone_number = %s, address = %s, business_name = %s,
                                vehicle_type = %s, vehicle_model = %s, vehicle_plate_number = %s, 
                                vehicle_year_model = %s
                            WHERE id = %s
                            """,
                            (first_name, last_name, email, phone_number, address, business_name, 
                             vehicle_type, vehicle_model, vehicle_plate_number, vehicle_year_model, user_id)
                        )
                    except:
                        # Fallback if rider columns don't exist
                        cursor.execute(
                            """
                            UPDATE users 
                            SET first_name = %s, last_name = %s, email = %s, 
                                phone_number = %s, address = %s, business_name = %s
                            WHERE id = %s
                            """,
                            (first_name, last_name, email, phone_number, address, business_name, user_id)
                        )
                else:
                    cursor.execute(
                        """
                        UPDATE users 
                        SET first_name = %s, last_name = %s, email = %s, 
                            phone_number = %s, address = %s, business_name = %s
                        WHERE id = %s
                        """,
                        (first_name, last_name, email, phone_number, address, business_name, user_id)
                    )
            
            connection.commit()
            
            # Update session email if it was changed
            if email and email != user_email:
                session['email'] = email
            
            return jsonify({'success': True, 'message': 'Profile updated successfully'})
            
        except Exception as e:
            connection.rollback()
            return jsonify({'success': False, 'message': str(e)}), 400
            
        finally:
            cursor.close()
            connection.close()

    # GET request - fetch user data
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        # Try to select with rider fields, fall back if columns don't exist
        try:
            cursor.execute(
                """
                SELECT id, first_name, last_name, email, phone_number, address, business_name, 
                       user_type, profile_picture, vehicle_type, vehicle_model, 
                       vehicle_plate_number, vehicle_year_model
                FROM users 
                WHERE id = %s
                """,
                (user_id,)
            )
        except:
            # Fallback if rider columns don't exist
            cursor.execute(
                """
                SELECT id, first_name, last_name, email, phone_number, address, business_name, user_type, profile_picture
                FROM users 
                WHERE id = %s
                """,
                (user_id,)
            )
        user_data = cursor.fetchone()
        
        if not user_data:
            flash('User not found', 'error')
            return redirect(url_for('home'))
            
        # Get user name for header
        user_name = f"{user_data['first_name']} {user_data['last_name']}" if user_data else "User"
        
        return render_template('profile.html', 
                             user_data=user_data, 
                             user_name=user_name, 
                             user_email=user_email)
        
    except Exception as e:
        flash(f'Error fetching profile: {str(e)}', 'error')
        return redirect(url_for('home'))
        
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()

@app.route('/upload-profile-picture', methods=['POST'])
def upload_profile_picture():
    user_id = session.get('user_id')
    if user_id is None:
        return jsonify({'success': False, 'message': 'You need to log in'}), 401

    if 'profile_picture' not in request.files:
        return jsonify({'success': False, 'message': 'No file selected'}), 400

    file = request.files['profile_picture']
    if file.filename == '':
        return jsonify({'success': False, 'message': 'No file selected'}), 400

    if file and file.filename.lower().endswith(('.png', '.jpg', '.jpeg', '.gif')):
        try:
            # Generate unique filename
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            random_string = ''.join(random.choices(string.ascii_letters + string.digits, k=6))
            file_extension = file.filename.rsplit('.', 1)[1].lower()
            filename = f"{timestamp}_{random_string}_profile.{file_extension}"
            
            # Save file
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            # Update database
            connection = get_db_connection()
            cursor = connection.cursor()
            cursor.execute(
                "UPDATE users SET profile_picture = %s WHERE id = %s",
                (filename, user_id)
            )
            connection.commit()
            
            return jsonify({
                'success': True, 
                'message': 'Profile picture updated successfully',
                'filename': filename
            })
            
        except Exception as e:
            return jsonify({'success': False, 'message': str(e)}), 500
            
        finally:
            if 'cursor' in locals():
                cursor.close()
            if 'connection' in locals():
                connection.close()
    else:
        return jsonify({'success': False, 'message': 'Please upload a valid image file (PNG, JPG, JPEG, GIF)'}), 400

#----------------------------------------------------------------------
                         #SELLER RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/seller')
def seller_page():
    # Ensure the user is logged in
    if 'user_id' not in session:
        return redirect(url_for('home'))  # Redirect to login if not logged in
    return render_template('seller_dashboard.html')  # Render the seller's page

@app.route('/seller_dashboard')
def seller_dashboard():
    if 'email' not in session:
        return redirect(url_for('home'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    seller_data = cursor.fetchone()
    seller_name = "Seller"  # Default fallback
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"

    # Get date range from query parameters or use default (last 7 days)
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    start_date = request.args.get('start_date', (datetime.strptime(end_date, '%Y-%m-%d') - timedelta(days=7)).strftime('%Y-%m-%d'))

    # Fetch sales and earnings data for charts (last 30 days, only completed/delivered orders)
    cursor.execute("""
        SELECT 
            DATE(o.date) as sale_date,
            SUM(o.total_price) as daily_sales,
            o.id as order_id,
            o.product_id,
            o.total_price,
            o.date as order_date,
            o.seller_email
        FROM orders o
        WHERE o.seller_email = %s 
        AND DATE(o.date) >= DATE_SUB(CURDATE(), INTERVAL 12 MONTH)
        AND o.status IN ('Completed', 'Delivered')
        GROUP BY DATE(o.date), o.id, o.product_id, o.total_price, o.date, o.seller_email
        ORDER BY sale_date
    """, (session['email'],))
    
    orders_data = cursor.fetchall()
    
    # Calculate monthly sales and earnings
    monthly_data = {}
    
    for order in orders_data:
        month_key = order['sale_date'].strftime('%Y-%m')
        order_value = float(order['total_price'])
        
        if month_key not in monthly_data:
            monthly_data[month_key] = {'sales': 0, 'earnings': 0}
        
        monthly_data[month_key]['sales'] += order_value
        
        # Calculate earnings for this order
        # Get discount applied
        cursor.execute("""
            SELECT COALESCE(discount_applied, 0) as discount
            FROM promotion_usage
            WHERE order_id = %s
        """, (order['order_id'],))
        discount_result = cursor.fetchone()
        discount_applied = float(discount_result['discount']) if discount_result else 0.0
        
        net_sales = order_value - discount_applied
        
        # Check for free shipping
        has_free_shipping = False
        if order['product_id']:
            cursor.execute("""
                SELECT pr.id
                FROM promotions pr
                LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                WHERE pr.seller_email = %s
                AND pr.type = 'free_shipping'
                AND pr.is_active = 1
                AND pr.start_date <= %s
                AND pr.end_date >= %s
                AND (
                    pr.product_scope = 'all' 
                    OR (pr.product_scope = 'specific' AND p.id = %s)
                    OR (pr.product_scope = 'category' AND p.id = %s)
                )
                LIMIT 1
            """, (order['seller_email'], order['order_date'].date(), order['order_date'].date(), order['product_id'], order['product_id']))
            
            free_shipping_promo = cursor.fetchone()
            has_free_shipping = free_shipping_promo is not None
        
        shipping_fee_deduction = 50 if has_free_shipping else 0
        platform_commission = net_sales * 0.05
        order_earnings = net_sales - shipping_fee_deduction - platform_commission
        
        monthly_data[month_key]['earnings'] += order_earnings
    
    # Prepare data for charts (last 12 months)
    chart_dates = []
    chart_sales = []
    chart_earnings = []
    
    current_date = datetime.strptime(end_date, '%Y-%m-%d')
    for i in range(11, -1, -1):
        month_date = current_date - timedelta(days=i*30)
        month_key = month_date.strftime('%Y-%m')
        chart_dates.append(month_key)
        chart_sales.append(monthly_data.get(month_key, {}).get('sales', 0))
        chart_earnings.append(monthly_data.get(month_key, {}).get('earnings', 0))

    # Get dashboard stats (only count completed and delivered orders)
    cursor.execute("""
        SELECT 
            COALESCE(SUM(total_price), 0) as total_sales,
            COUNT(*) as total_items,
            COALESCE(AVG(total_price), 0) as avg_order_value
        FROM orders 
        WHERE seller_email = %s
        AND status IN ('Completed', 'Delivered')
    """, (session['email'],))
    
    stats = cursor.fetchone()

    # Get total earnings (from completed/delivered orders only)
    # For orders with free shipping, subtract the shipping fee from the total
    cursor.execute("""
        SELECT o.id, o.product_id, o.total_price, o.date, o.seller_email
        FROM orders o
        WHERE o.seller_email = %s 
        AND o.status IN ('Delivered', 'Completed')
    """, (session['email'],))
    
    completed_orders = cursor.fetchall()
    
    # Calculate earnings, subtracting shipping fee for free shipping orders, discounts, and platform commission (5%)
    total_earnings = 0.0
    for order in completed_orders:
        has_free_shipping = False
        order_value = float(order['total_price'])
        
        # Get discount applied for this order
        cursor.execute("""
            SELECT COALESCE(discount_applied, 0) as discount
            FROM promotion_usage
            WHERE order_id = %s
        """, (order['id'],))
        discount_result = cursor.fetchone()
        discount_applied = float(discount_result['discount']) if discount_result else 0.0
        
        # Calculate net sales after discount
        net_sales = order_value - discount_applied
        
        # Check if this order has free shipping promotion
        if order['product_id']:
            cursor.execute("""
                SELECT pr.id
                FROM promotions pr
                LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                WHERE pr.seller_email = %s
                AND pr.type = 'free_shipping'
                AND pr.is_active = 1
                AND pr.start_date <= %s
                AND pr.end_date >= %s
                AND (
                    pr.product_scope = 'all' 
                    OR (pr.product_scope = 'specific' AND p.id = %s)
                    OR (pr.product_scope = 'category' AND p.id = %s)
                )
                LIMIT 1
            """, (order['seller_email'], order['date'].date(), order['date'].date(), order['product_id'], order['product_id']))
            
            free_shipping_promo = cursor.fetchone()
            has_free_shipping = free_shipping_promo is not None
        
        # Calculate shipping fee deduction
        shipping_fee_deduction = 0.0
        if has_free_shipping:
            # If free shipping, seller absorbs the shipping cost
            shipping_fee_deduction = 50  # Standard shipping fee
        
        # Calculate platform commission (5% of net sales)
        platform_commission = net_sales * 0.05
        
        # Calculate final earnings: net_sales - shipping_fee_deduction - platform_commission
        order_earnings = net_sales - shipping_fee_deduction - platform_commission
        total_earnings += order_earnings
    
    total_sales = float(stats['total_sales'])

    # Get pending orders count
    cursor.execute("""
        SELECT COUNT(*) as pending_count
        FROM orders 
        WHERE seller_email = %s AND status = 'Pending'
    """, (session['email'],))
    
    pending = cursor.fetchone()

    # Get cancelled orders count
    cursor.execute("""
        SELECT COUNT(*) as cancelled_count
        FROM orders 
        WHERE seller_email = %s AND status = 'Cancelled'
    """, (session['email'],))
    
    cancelled = cursor.fetchone()

    # Get total products count
    cursor.execute("""
        SELECT COUNT(*) as product_count
        FROM products 
        WHERE seller_email = %s
    """, (session['email'],))
    
    products = cursor.fetchone()

    # Get order status breakdown for pie chart
    cursor.execute("""
        SELECT 
            status,
            COUNT(*) as count
        FROM orders
        WHERE seller_email = %s
        GROUP BY status
    """, (session['email'],))
    
    order_status_data = cursor.fetchall()
    
    # Initialize status counts
    status_counts = {
        'Pending': 0,
        'Confirmed': 0,
        'Preparing': 0,
        'Ready for Pickup': 0,
        'Out for Delivery': 0,
        'Delivered': 0,
        'Completed': 0,
        'Cancelled': 0
    }
    
    # Map database status to display status
    status_mapping = {
        'pending': 'Pending',
        'confirmed': 'Confirmed',
        'preparing': 'Preparing',
        'ready_for_pickup': 'Ready for Pickup',
        'out_for_delivery': 'Out for Delivery',
        'delivered': 'Delivered',
        'completed': 'Completed',
        'cancelled': 'Cancelled'
    }
    
    for row in order_status_data:
        status_key = status_mapping.get(row['status'].lower(), row['status'])
        if status_key in status_counts:
            status_counts[status_key] = row['count']

    cursor.close()
    connection.close()

    return render_template('seller_dashboard.html',
                         total_sales="{:.2f}".format(total_sales),
                         total_earnings="{:.2f}".format(total_earnings),
                         total_items=stats['total_items'],
                         pending_orders=pending['pending_count'],
                         cancelled_orders=cancelled['cancelled_count'],
                         avg_order_value="{:.2f}".format(float(stats['avg_order_value'])),
                         total_products=products['product_count'],
                         start_date=start_date,
                         end_date=end_date,
                         user_name=seller_name,
                         user_email=session.get('email', 'Seller'),
                         order_status_counts=status_counts,
                         chart_dates=chart_dates,
                         chart_sales=chart_sales,
                         chart_earnings=chart_earnings)

@app.route('/reports_analytics')
def reports_analytics():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'seller':
        flash('Access denied. Seller privileges required.', 'error')
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    seller_data = cursor.fetchone()
    seller_name = "Seller"  # Default fallback
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"

    # Get basic analytics data (only from Delivered and Completed orders)
    cursor.execute("""
        SELECT 
            COALESCE(SUM(total_price), 0) as total_revenue,
            COUNT(*) as total_orders,
            AVG(total_price) as avg_order_value
        FROM orders 
        WHERE seller_email = %s
        AND status IN ('Delivered', 'Completed')
    """, (session['email'],))
    
    analytics = cursor.fetchone()

    # Get total earnings (from completed/delivered orders only)
    # For orders with free shipping, subtract the shipping fee from the total
    cursor.execute("""
        SELECT o.id, o.product_id, o.total_price, o.date, o.seller_email
        FROM orders o
        WHERE o.seller_email = %s 
        AND o.status IN ('Delivered', 'Completed')
    """, (session['email'],))
    
    completed_orders = cursor.fetchall()
    
    # Calculate earnings, subtracting shipping fee for free shipping orders, discounts, and platform commission (5%)
    total_earnings = 0.0
    for order in completed_orders:
        has_free_shipping = False
        order_value = float(order['total_price'])
        
        # Get discount applied for this order
        cursor.execute("""
            SELECT COALESCE(discount_applied, 0) as discount
            FROM promotion_usage
            WHERE order_id = %s
        """, (order['id'],))
        discount_result = cursor.fetchone()
        discount_applied = float(discount_result['discount']) if discount_result else 0.0
        
        # Calculate net sales after discount
        net_sales = order_value - discount_applied
        
        # Check if this order has free shipping promotion
        if order['product_id']:
            cursor.execute("""
                SELECT pr.id
                FROM promotions pr
                LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                WHERE pr.seller_email = %s
                AND pr.type = 'free_shipping'
                AND pr.is_active = 1
                AND pr.start_date <= %s
                AND pr.end_date >= %s
                AND (
                    pr.product_scope = 'all' 
                    OR (pr.product_scope = 'specific' AND p.id = %s)
                    OR (pr.product_scope = 'category' AND p.id = %s)
                )
                LIMIT 1
            """, (order['seller_email'], order['date'].date(), order['date'].date(), order['product_id'], order['product_id']))
            
            free_shipping_promo = cursor.fetchone()
            has_free_shipping = free_shipping_promo is not None
        
        # Calculate shipping fee deduction
        shipping_fee_deduction = 0.0
        if has_free_shipping:
            # If free shipping, seller absorbs the shipping cost
            shipping_fee_deduction = 50  # Standard shipping fee
        
        # Calculate platform commission (5% of net sales)
        platform_commission = net_sales * 0.05
        
        # Calculate final earnings: net_sales - shipping_fee_deduction - platform_commission
        order_earnings = net_sales - shipping_fee_deduction - platform_commission
        total_earnings += order_earnings
    
    earnings_data = {'total_earnings': total_earnings}

    # Get top selling products with stock and rating (only from Delivered and Completed orders)
    cursor.execute("""
        SELECT 
            o.name, 
            o.product_id,
            SUM(o.quantity) as total_sold, 
            SUM(o.total_price) as revenue,
            p.quantity as stock_left,
            COALESCE(AVG(r.rating), 0) as avg_rating,
            COUNT(DISTINCT r.id) as review_count
        FROM orders o
        LEFT JOIN products p ON o.product_id = p.id
        LEFT JOIN reviews r ON p.id = r.product_id
        WHERE o.seller_email = %s
        AND o.status IN ('Delivered', 'Completed')
        GROUP BY o.name, o.product_id, p.quantity
        ORDER BY total_sold DESC
        LIMIT 5
    """, (session['email'],))
    
    top_products = cursor.fetchall()
    
    # Safely convert top_products values
    for product in top_products:
        try:
            product['revenue'] = float(product['revenue']) if product['revenue'] is not None else 0.0
            product['total_sold'] = int(product['total_sold']) if product['total_sold'] is not None else 0
            product['stock_left'] = int(product['stock_left']) if product['stock_left'] is not None else 0
            product['avg_rating'] = round(float(product['avg_rating']), 1) if product['avg_rating'] and float(product['avg_rating']) > 0 else 0.0
            product['review_count'] = int(product['review_count']) if product['review_count'] is not None else 0
        except (ValueError, TypeError):
            product['revenue'] = 0.0
            product['total_sold'] = 0
            product['stock_left'] = 0
            product['avg_rating'] = 0.0
            product['review_count'] = 0

    # Get order status breakdown
    try:
        cursor.execute("""
            SELECT 
                status,
                COUNT(*) as count,
                COALESCE(SUM(total_price), 0) as total_value
            FROM orders
            WHERE seller_email = %s
            GROUP BY status
            ORDER BY count DESC
        """, (session['email'],))
        
        order_status_breakdown = cursor.fetchall()
    except Exception as e:
        print(f"Error fetching order status breakdown: {e}")
        order_status_breakdown = []

    # Get detailed order information for the table
    try:
        cursor.execute("""
            SELECT 
                o.name as product_name,
                o.quantity,
                o.status,
                o.date as order_date,
                CASE 
                    WHEN o.status IN ('Completed', 'Delivered') THEN COALESCE(o.received_at, o.delivered_at)
                    ELSE NULL
                END as completion_date,
                o.total_price as total_amount,
                CONCAT(COALESCE(u.first_name, ''), ' ', COALESCE(u.last_name, '')) as buyer_name
            FROM orders o
            LEFT JOIN users u ON o.email = u.email
            WHERE o.seller_email = %s
            ORDER BY o.date DESC
            LIMIT 100
        """, (session['email'],))
        
        order_details = cursor.fetchall()
        print(f"DEBUG: Found {len(order_details)} orders for seller {session['email']}")
        
        # Convert values safely
        for order in order_details:
            try:
                order['quantity'] = int(order['quantity']) if order['quantity'] is not None else 0
                order['total_amount'] = float(order['total_amount']) if order['total_amount'] is not None else 0.0
                # Normalize status to lowercase for consistent display
                if order['status']:
                    order['status'] = order['status'].lower()
                # Clean up buyer name
                if order['buyer_name']:
                    order['buyer_name'] = order['buyer_name'].strip()
                    if order['buyer_name'] == ' ' or order['buyer_name'] == '':
                        order['buyer_name'] = 'N/A'
                else:
                    order['buyer_name'] = 'N/A'
            except (ValueError, TypeError) as e:
                print(f"DEBUG: Error converting order values: {e}")
                order['quantity'] = 0
                order['total_amount'] = 0.0
                order['buyer_name'] = 'N/A'
    except Exception as e:
        print(f"Error fetching order details: {e}")
        import traceback
        traceback.print_exc()
        order_details = []

    # Get promotion performance data
    try:
        cursor.execute("""
            SELECT 
                p.name,
                p.type,
                p.discount_value,
                p.start_date,
                p.end_date,
                COUNT(DISTINCT CASE 
                    WHEN o.status IN ('Completed', 'Delivered') AND pu.id IS NOT NULL
                    THEN pu.id 
                    ELSE NULL 
                END) as usage_count,
                COALESCE(SUM(CASE 
                    WHEN o.status IN ('Completed', 'Delivered') AND pu.id IS NOT NULL 
                    THEN o.total_price 
                    ELSE 0 
                END), 0) as revenue_generated,
                CASE 
                    WHEN p.is_active = 0 THEN 'ended'
                    WHEN p.end_date < CURDATE() THEN 'expired'
                    WHEN p.start_date <= CURDATE() AND p.end_date >= CURDATE() THEN 'active'
                    ELSE 'inactive'
                END as status
            FROM promotions p
            LEFT JOIN promotion_usage pu ON p.id = pu.promotion_id
            LEFT JOIN orders o ON pu.order_id = o.id
            WHERE p.seller_email = %s
            GROUP BY p.id, p.name, p.type, p.discount_value, p.start_date, p.end_date, p.is_active
            ORDER BY p.start_date DESC
        """, (session['email'],))
        
        promotion_performance = cursor.fetchall()
        
        # Convert values safely
        for promo in promotion_performance:
            try:
                promo['discount_value'] = float(promo['discount_value']) if promo['discount_value'] is not None else 0.0
                promo['usage_count'] = int(promo['usage_count']) if promo['usage_count'] is not None else 0
                promo['revenue_generated'] = float(promo['revenue_generated']) if promo['revenue_generated'] is not None else 0.0
            except (ValueError, TypeError):
                promo['discount_value'] = 0.0
                promo['usage_count'] = 0
                promo['revenue_generated'] = 0.0
    except Exception as e:
        print(f"Error fetching promotion performance: {e}")
        promotion_performance = []
    
    # Get financial summary data
    try:
        cursor.execute("""
            SELECT 
                o.id as order_id,
                CASE 
                    WHEN o.status IN ('Completed', 'Delivered') THEN COALESCE(o.received_at, o.delivered_at)
                    ELSE NULL
                END as date_completed,
                o.name as product_name,
                o.quantity as quantity,
                COALESCE(prod.price, 0) as unit_price,
                COALESCE(prod.price * o.quantity, o.total_price) as product_sales,
                CASE 
                    WHEN p.type = 'free_shipping' THEN 0
                    WHEN pu.discount_applied IS NOT NULL AND pu.discount_applied > 0 AND p.type != 'free_shipping' THEN pu.discount_applied
                    WHEN prod.price IS NOT NULL AND (prod.price * o.quantity) > o.total_price 
                        THEN (prod.price * o.quantity) - o.total_price
                    ELSE 0
                END as discounts,
                o.total_price as net_sales,
                CASE 
                    WHEN p.type = 'free_shipping' THEN -50
                    ELSE 50
                END as shipping_fee_collected,
                (o.total_price * 0.05) as platform_commission,
                (o.total_price - CASE 
                    WHEN p.type = 'free_shipping' THEN 50
                    ELSE 0
                END - (o.total_price * 0.05)) as net_earnings,
                p.type as promotion_type
            FROM orders o
            LEFT JOIN promotion_usage pu ON o.id = pu.order_id
            LEFT JOIN promotions p ON pu.promotion_id = p.id
            LEFT JOIN products prod ON o.product_id = prod.id
            WHERE o.seller_email = %s 
            AND o.status IN ('Completed', 'Delivered')
            ORDER BY date_completed DESC
            LIMIT 100
        """, (session['email'],))
        
        financial_summary = cursor.fetchall()
        
        # Convert values safely
        for item in financial_summary:
            try:
                item['product_sales'] = float(item['product_sales']) if item['product_sales'] is not None else 0.0
                item['discounts'] = float(item['discounts']) if item['discounts'] is not None else 0.0
                item['net_sales'] = float(item['net_sales']) if item['net_sales'] is not None else 0.0
                item['shipping_fee_collected'] = float(item['shipping_fee_collected']) if item['shipping_fee_collected'] is not None else 0.0
                # Calculate platform commission if not present (5% of net sales)
                if 'platform_commission' in item:
                    item['platform_commission'] = float(item['platform_commission']) if item['platform_commission'] is not None else 0.0
                else:
                    item['platform_commission'] = item['net_sales'] * 0.05
                item['net_earnings'] = float(item['net_earnings']) if item['net_earnings'] is not None else 0.0
            except (ValueError, TypeError) as e:
                print(f"Error converting financial summary values: {e}")
                item['product_sales'] = 0.0
                item['discounts'] = 0.0
                item['net_sales'] = 0.0
                item['shipping_fee_collected'] = 0.0
                item['platform_commission'] = 0.0
                item['net_earnings'] = 0.0
    except Exception as e:
        print(f"Error fetching financial summary: {e}")
        import traceback
        traceback.print_exc()
        financial_summary = []
    
    # Convert to dictionary for easier access
    status_stats = {
        'pending': {'count': 0, 'value': 0.0},
        'confirmed': {'count': 0, 'value': 0.0},
        'preparing': {'count': 0, 'value': 0.0},
        'ready_for_pickup': {'count': 0, 'value': 0.0},
        'out_for_delivery': {'count': 0, 'value': 0.0},
        'delivered': {'count': 0, 'value': 0.0},
        'completed': {'count': 0, 'value': 0.0},
        'cancelled': {'count': 0, 'value': 0.0}
    }
    
    for status_data in order_status_breakdown:
        try:
            status_key = status_data['status'].lower().replace(' ', '_')
            if status_key in status_stats:
                status_stats[status_key]['count'] = int(status_data['count'])
                status_stats[status_key]['value'] = float(status_data['total_value'])
        except Exception as e:
            print(f"Error processing status data: {e}")
            continue
    
    cursor.close()
    connection.close()

    # Safely convert values to avoid TypeError
    try:
        total_revenue = float(analytics['total_revenue']) if analytics['total_revenue'] is not None else 0.0
        avg_order_value = float(analytics['avg_order_value']) if analytics['avg_order_value'] is not None else 0.0
        total_orders = int(analytics['total_orders']) if analytics['total_orders'] is not None else 0
        total_earnings = float(earnings_data['total_earnings']) if earnings_data['total_earnings'] is not None else 0.0
    except (ValueError, TypeError):
        total_revenue = 0.0
        avg_order_value = 0.0
        total_orders = 0
        total_earnings = 0.0

    return render_template('reports_analytics.html',
                         total_revenue="{:.2f}".format(total_revenue),
                         total_orders=total_orders,
                         avg_order_value="{:.2f}".format(avg_order_value),
                         total_earnings="{:.2f}".format(total_earnings),
                         top_products=top_products,
                         status_stats=status_stats,
                         order_details=order_details,
                         promotion_performance=promotion_performance,
                         financial_summary=financial_summary,
                         user_name=seller_name,
                         user_email=session.get('email', 'Seller'))

@app.route('/promotions')
def promotions():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'seller':
        flash('Access denied. Seller privileges required.', 'error')
        return redirect(url_for('login'))

    # Ensure promotion tables exist
    ensure_promotion_tables_exist()

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    seller_data = cursor.fetchone()
    seller_name = "Seller"  # Default fallback
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"

    # Get seller's products for promotion management
    cursor.execute("""
        SELECT id, name, price, image, quantity, category
        FROM products 
        WHERE seller_email = %s AND quantity > 0
        ORDER BY name ASC
    """, (session['email'],))
    
    products = cursor.fetchall()
    
    # Safely convert product prices to avoid TypeError
    for product in products:
        try:
            product['price'] = float(product['price']) if product['price'] is not None else 0.0
            product['quantity'] = int(product['quantity']) if product['quantity'] is not None else 0
        except (ValueError, TypeError):
            product['price'] = 0.0
            product['quantity'] = 0

    # Get active promotions for this seller
    try:
        cursor.execute("""
            SELECT p.*, 
                   p.current_usage_count as total_uses,
                   COALESCE(SUM(pu.discount_applied), 0) as total_discount_given
            FROM promotions p
            LEFT JOIN promotion_usage pu ON p.id = pu.promotion_id
            WHERE p.seller_email = %s AND p.is_active = 1
            AND p.start_date <= CURDATE() AND p.end_date >= CURDATE()
            GROUP BY p.id
            ORDER BY p.created_at DESC
            LIMIT 10
        """, (session['email'],))
        
        active_promotions = cursor.fetchall()
        
        # Debug: Print promotion usage counts
        for promotion in active_promotions:
            print(f"DEBUG - Promotion '{promotion['name']}' (ID: {promotion['id']}): {promotion['total_uses']} uses, ₱{promotion['total_discount_given']:.2f} total discount")
            
    except Exception as e:
        print(f"Error fetching promotions: {str(e)}")
        active_promotions = []  # Empty list if table doesn't exist yet
    
    # Format promotions for display
    for promotion in active_promotions:
        promotion['start_date'] = promotion['start_date'].strftime('%b %d, %Y')
        promotion['end_date'] = promotion['end_date'].strftime('%b %d, %Y')

    cursor.close()
    connection.close()

    return render_template('promotions.html',
                         products=products,
                         active_promotions=active_promotions,
                         user_name=seller_name,
                         user_email=session.get('email', 'Seller'))

@app.route('/seller_reviews')
def seller_reviews():
    """Seller Reviews & Ratings page - view and respond to buyer reviews"""
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'seller':
        flash('Access denied. Seller privileges required.', 'error')
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    seller_data = cursor.fetchone()
    seller_name = "Seller"
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"

    # Ensure seller_response column exists
    try:
        cursor.execute("""
            SELECT COUNT(*) 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = 'mstyle' 
            AND TABLE_NAME = 'reviews' 
            AND COLUMN_NAME = 'seller_response'
        """)
        result = cursor.fetchone()
        if result and result['COUNT(*)'] == 0:
            try:
                cursor.execute("""
                    ALTER TABLE reviews 
                    ADD COLUMN seller_response TEXT NULL AFTER review_text
                """)
                cursor.execute("""
                    ALTER TABLE reviews 
                    ADD COLUMN response_date TIMESTAMP NULL AFTER seller_response
                """)
                connection.commit()
                print("✅ Added seller_response columns to reviews table")
            except Exception as alter_error:
                print(f"Note: Could not add seller_response columns: {alter_error}")
                connection.rollback()
    except Exception as e:
        print(f"Note: Could not check seller_response columns: {e}")

    # Get all reviews for seller's products with product and customer details
    cursor.execute("""
        SELECT 
            r.id,
            r.order_id,
            r.product_id,
            r.customer_email,
            r.rating,
            r.review_text,
            r.seller_response,
            r.response_date,
            r.created_at,
            p.name as product_name,
            p.image as product_image,
            p.price as product_price,
            u.first_name as customer_first_name,
            u.last_name as customer_last_name
        FROM reviews r
        JOIN products p ON r.product_id = p.id
        LEFT JOIN users u ON r.customer_email = u.email
        WHERE r.seller_email = %s
        ORDER BY r.created_at DESC
    """, (session['email'],))
    
    reviews = cursor.fetchall()

    # Calculate review statistics
    cursor.execute("""
        SELECT 
            COUNT(*) as total_reviews,
            AVG(rating) as average_rating,
            SUM(CASE WHEN rating = 5 THEN 1 ELSE 0 END) as five_star,
            SUM(CASE WHEN rating = 4 THEN 1 ELSE 0 END) as four_star,
            SUM(CASE WHEN rating = 3 THEN 1 ELSE 0 END) as three_star,
            SUM(CASE WHEN rating = 2 THEN 1 ELSE 0 END) as two_star,
            SUM(CASE WHEN rating = 1 THEN 1 ELSE 0 END) as one_star
        FROM reviews
        WHERE seller_email = %s
    """, (session['email'],))
    
    stats = cursor.fetchone()
    
    # Format reviews for display
    for review in reviews:
        review['customer_name'] = f"{review['customer_first_name']} {review['customer_last_name']}" if review['customer_first_name'] else "Anonymous"
        review['time_ago'] = format_time_ago(review['created_at'])
        review['rating_stars'] = '★' * review['rating'] + '☆' * (5 - review['rating'])
        # Format response date if exists
        if review.get('response_date'):
            review['response_time_ago'] = format_time_ago(review['response_date'])
        else:
            review['response_time_ago'] = None

    cursor.close()
    connection.close()

    return render_template('seller_reviews.html',
                         reviews=reviews,
                         stats=stats,
                         user_name=seller_name,
                         user_email=session.get('email', 'Seller'))

def format_time_ago(timestamp):
    """Format timestamp as 'time ago' string"""
    now = datetime.now()
    diff = now - timestamp
    
    seconds = diff.total_seconds()
    
    if seconds < 60:
        return "Just now"
    elif seconds < 3600:
        minutes = int(seconds / 60)
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    elif seconds < 86400:
        hours = int(seconds / 3600)
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    elif seconds < 604800:
        days = int(seconds / 86400)
        return f"{days} day{'s' if days != 1 else ''} ago"
    elif seconds < 2592000:
        weeks = int(seconds / 604800)
        return f"{weeks} week{'s' if weeks != 1 else ''} ago"
    elif seconds < 31536000:
        months = int(seconds / 2592000)
        return f"{months} month{'s' if months != 1 else ''} ago"
    else:
        years = int(seconds / 31536000)
        return f"{years} year{'s' if years != 1 else ''} ago"

@app.route('/api/seller/review/respond', methods=['POST'])
def seller_respond_to_review():
    """API endpoint for seller to respond to a review"""
    if 'email' not in session or session.get('user_type', '').lower() != 'seller':
        return jsonify({'success': False, 'error': 'Unauthorized. Please log in as a seller.'}), 401
    
    connection = None
    cursor = None
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'error': 'No data received'}), 400
        
        review_id = data.get('review_id')
        response_text = data.get('response_text', '').strip()
        
        print(f"DEBUG: Received review_id={review_id}, response_text length={len(response_text)}")
        
        if not review_id:
            return jsonify({'success': False, 'error': 'Review ID is required'}), 400
            
        if not response_text:
            return jsonify({'success': False, 'error': 'Response text cannot be empty'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Verify the review belongs to this seller
        cursor.execute("""
            SELECT id, seller_email 
            FROM reviews 
            WHERE id = %s
        """, (review_id,))
        
        review = cursor.fetchone()
        
        print(f"DEBUG: Review found: {review}")
        
        if not review:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Review not found'}), 404
        
        if review['seller_email'] != session['email']:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'You are not authorized to respond to this review'}), 403
        
        # Update the review with seller response
        cursor.execute("""
            UPDATE reviews 
            SET seller_response = %s, response_date = NOW()
            WHERE id = %s
        """, (response_text, review_id))
        
        affected_rows = cursor.rowcount
        connection.commit()
        
        print(f"DEBUG: Updated {affected_rows} rows")
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'message': 'Response posted successfully',
            'response_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })
        
    except Exception as e:
        print(f"❌ Error posting seller response: {str(e)}")
        import traceback
        traceback.print_exc()
        
        if cursor:
            cursor.close()
        if connection:
            connection.close()
            
        return jsonify({'success': False, 'error': f'Server error: {str(e)}'}), 500

@app.route('/admin/backfill-promotion-usage')
def admin_backfill_promotion_usage():
    """Admin route to manually trigger promotion usage backfill"""
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        backfill_promotion_usage(cursor)
        connection.commit()
        
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'message': 'Promotion usage backfill completed'})
    except Exception as e:
        return jsonify({'success': False, 'message': f'Error: {str(e)}'}), 500

@app.route('/api/create_promotion', methods=['POST'])
def create_promotion():
    """Create a new promotion"""
    print(f"DEBUG: Session data: {dict(session)}")
    print(f"DEBUG: Request method: {request.method}")
    print(f"DEBUG: Request headers: {dict(request.headers)}")
    
    if 'email' not in session or session.get('user_type', '').lower() != 'seller':
        print(f"DEBUG: Unauthorized - email in session: {'email' in session}, user_type: {session.get('user_type')}")
        return jsonify({'success': False, 'message': 'Unauthorized access'}), 401
    
    try:
        data = request.get_json()
        print(f"DEBUG: Received promotion data: {data}")  # Debug logging
        
        if not data:
            return jsonify({'success': False, 'message': 'No data received'}), 400
        
        # Ensure promotion tables exist
        ensure_promotion_tables_exist()
        
        # Validate required fields
        required_fields = ['name', 'code', 'type', 'startDate', 'endDate', 'productScope']
        for field in required_fields:
            if not data.get(field) or str(data.get(field)).strip() == '':
                print(f"DEBUG: Missing or empty field: {field}")  # Debug logging
                return jsonify({'success': False, 'message': f'{field} is required'}), 400
        
        # Initialize discount_value
        discount_value = None
        
        # Validate discount value for percentage and fixed types
        if data['type'] in ['percentage', 'fixed']:
            if not data.get('discountValue') or str(data.get('discountValue')).strip() == '':
                return jsonify({'success': False, 'message': 'Discount value is required for this promotion type'}), 400
            
            try:
                discount_value = float(data['discountValue'])
                if data['type'] == 'percentage' and (discount_value < 1 or discount_value > 100):
                    return jsonify({'success': False, 'message': 'Percentage must be between 1 and 100'}), 400
                elif data['type'] == 'fixed' and discount_value < 1:
                    return jsonify({'success': False, 'message': 'Fixed discount must be at least 1'}), 400
            except (ValueError, TypeError):
                return jsonify({'success': False, 'message': 'Invalid discount value format'}), 400
        else:
            # For BOGO and free shipping, set discount_value to 0
            discount_value = 0.00
        
        try:
            connection = get_db_connection()
            cursor = connection.cursor()
            print(f"DEBUG: Database connection established")
        except Exception as conn_error:
            print(f"DEBUG: Database connection failed: {conn_error}")
            return jsonify({'success': False, 'message': 'Database connection failed'}), 500
        
        # Check if promotion code already exists for this seller
        try:
            cursor.execute("SELECT id FROM promotions WHERE code = %s AND seller_email = %s", 
                          (data['code'], session['email']))
            if cursor.fetchone():
                cursor.close()
                connection.close()
                return jsonify({'success': False, 'message': 'Promotion code already exists'}), 400
        except Exception as check_error:
            print(f"DEBUG: Error checking existing promotion: {check_error}")
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Error checking existing promotions'}), 500
        
        # Prepare values for insertion
        try:
            max_discount_val = float(data.get('maxDiscount')) if data.get('maxDiscount') and str(data.get('maxDiscount')).strip() != '' else None
            min_purchase_val = float(data.get('minPurchase')) if data.get('minPurchase') and str(data.get('minPurchase')).strip() != '' else 0
            min_quantity_val = int(data.get('minQuantity')) if data.get('minQuantity') and str(data.get('minQuantity')).strip() != '' else 1
            usage_limit_val = int(data.get('usageLimit')) if data.get('usageLimit') and str(data.get('usageLimit')).strip() != '' else None
        except (ValueError, TypeError) as e:
            print(f"DEBUG: Error converting values: {e}")
            return jsonify({'success': False, 'message': 'Invalid numeric values provided'}), 400

        print(f"DEBUG: Inserting promotion with values: name={data['name']}, code={data['code']}, type={data['type']}")
        
        # Insert promotion
        try:
            print(f"DEBUG: About to insert promotion with discount_value: {discount_value}")
            print(f"DEBUG: All values: name={data['name']}, code={data['code']}, type={data['type']}")
            print(f"DEBUG: Dates: start={data['startDate']}, end={data['endDate']}")
            
            cursor.execute("""
                INSERT INTO promotions (
                    name, code, seller_email, type, discount_value, max_discount,
                    min_purchase, min_quantity, usage_limit_per_customer, 
                    start_date, start_time, end_date, end_time, product_scope, is_active
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                data['name'], 
                data['code'], 
                session['email'], 
                data['type'], 
                discount_value,
                max_discount_val,
                min_purchase_val,
                min_quantity_val,
                usage_limit_val,
                data['startDate'], 
                data.get('startTime', '00:00:00'),
                data['endDate'], 
                data.get('endTime', '23:59:59'),
                data['productScope'], 
                data.get('isActive', True)
            ))
            
            promotion_id = cursor.lastrowid
            print(f"DEBUG: Promotion inserted with ID: {promotion_id}")
            
        except Exception as insert_error:
            print(f"DEBUG: Error inserting promotion: {insert_error}")
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': f'Error creating promotion: {str(insert_error)}'}), 500
        
        # Handle product/category associations with error handling
        try:
            if data['productScope'] == 'specific' and data.get('selectedProducts'):
                print(f"DEBUG: Adding specific products: {data['selectedProducts']}")
                for product_id in data['selectedProducts']:
                    cursor.execute("""
                        INSERT INTO promotion_products (promotion_id, product_id)
                        VALUES (%s, %s)
                    """, (promotion_id, int(product_id)))
            
            elif data['productScope'] == 'category' and data.get('selectedCategories'):
                print(f"DEBUG: Adding categories: {data['selectedCategories']}")
                for category in data['selectedCategories']:
                    cursor.execute("""
                        INSERT INTO promotion_categories (promotion_id, category)
                        VALUES (%s, %s)
                    """, (promotion_id, category))
            
            connection.commit()
            print(f"DEBUG: Promotion created successfully with ID: {promotion_id}")
            
        except Exception as assoc_error:
            print(f"DEBUG: Error adding product/category associations: {assoc_error}")
            # Rollback the transaction
            connection.rollback()
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': f'Error adding product associations: {str(assoc_error)}'}), 500
        
        cursor.close()
        connection.close()
        
        print(f"DEBUG: About to return success response")
        response_data = {'success': True, 'message': 'Promotion created successfully', 'promotion_id': promotion_id}
        print(f"DEBUG: Response data: {response_data}")
        return jsonify(response_data)
        
    except mysql.connector.Error as db_error:
        print(f"Database error creating promotion: {str(db_error)}")
        import traceback
        traceback.print_exc()
        if 'connection' in locals():
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'message': f'Database error: {str(db_error)}'}), 500
    except Exception as e:
        print(f"Error creating promotion: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': f'Server error: {str(e)}'}), 500
    finally:
        try:
            if 'cursor' in locals() and cursor:
                cursor.close()
                print(f"DEBUG: Cursor closed")
        except Exception as cursor_error:
            print(f"DEBUG: Error closing cursor: {cursor_error}")
        
        try:
            if 'connection' in locals() and connection:
                connection.close()
                print(f"DEBUG: Connection closed")
        except Exception as conn_error:
            print(f"DEBUG: Error closing connection: {conn_error}")



@app.route('/api/get_promotion/<int:promotion_id>')
def get_promotion(promotion_id):
    """Get a specific promotion for editing"""
    print(f"DEBUG: Getting promotion {promotion_id} for user {session.get('email')}")
    print(f"DEBUG: Session data: {dict(session)}")
    
    if 'email' not in session or session.get('user_type', '').lower() != 'seller':
        print("DEBUG: Unauthorized access - no session or not seller")
        print(f"DEBUG: Email in session: {'email' in session}")
        print(f"DEBUG: User type: {session.get('user_type', 'None')}")
        return jsonify({'success': False, 'message': 'Unauthorized access'}), 401
    
    try:
        print(f"DEBUG: Connecting to database...")
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if promotions table exists
        cursor.execute("SHOW TABLES LIKE 'promotions'")
        if not cursor.fetchone():
            print("DEBUG: Promotions table does not exist")
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Promotions table not found. Please contact administrator.'}), 500
        
        # Get promotion details
        print(f"DEBUG: Fetching promotion {promotion_id} for seller {session['email']}")
        cursor.execute("""
            SELECT * FROM promotions 
            WHERE id = %s AND seller_email = %s
        """, (promotion_id, session['email']))
        
        promotion = cursor.fetchone()
        print(f"DEBUG: Promotion query result: {promotion}")
        
        if not promotion:
            cursor.close()
            connection.close()
            print(f"DEBUG: Promotion {promotion_id} not found for seller {session['email']}")
            return jsonify({'success': False, 'message': 'Promotion not found'}), 404
        
        # Get associated products if any
        print(f"DEBUG: Fetching associated products for promotion {promotion_id}")
        cursor.execute("""
            SELECT product_id FROM promotion_products 
            WHERE promotion_id = %s
        """, (promotion_id,))
        selected_products = [row['product_id'] for row in cursor.fetchall()]
        print(f"DEBUG: Selected products: {selected_products}")
        
        # Get associated categories if any
        print(f"DEBUG: Fetching associated categories for promotion {promotion_id}")
        cursor.execute("""
            SELECT category FROM promotion_categories 
            WHERE promotion_id = %s
        """, (promotion_id,))
        selected_categories = [row['category'] for row in cursor.fetchall()]
        print(f"DEBUG: Selected categories: {selected_categories}")
        
        # Convert all fields to JSON-serializable formats
        promotion = convert_promotion_for_json(promotion)
        
        # Add selected items to response
        promotion['selectedProducts'] = selected_products
        promotion['selectedCategories'] = selected_categories
        
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'promotion': promotion})
        
    except mysql.connector.Error as db_error:
        print(f"DEBUG: Database error getting promotion: {str(db_error)}")
        return jsonify({'success': False, 'message': f'Database error: {str(db_error)}'}), 500
    except Exception as e:
        print(f"DEBUG: General error getting promotion: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': f'Server error: {str(e)}'}), 500
    finally:
        try:
            if 'cursor' in locals() and cursor:
                cursor.close()
        except Exception as cursor_error:
            print(f"DEBUG: Error closing cursor in get_promotion: {cursor_error}")
        
        try:
            if 'connection' in locals() and connection:
                connection.close()
        except Exception as conn_error:
            print(f"DEBUG: Error closing connection in get_promotion: {conn_error}")

@app.route('/api/update_promotion/<int:promotion_id>', methods=['PUT'])
def update_promotion(promotion_id):
    """Update an existing promotion"""
    if 'email' not in session or session.get('user_type', '').lower() != 'seller':
        return jsonify({'success': False, 'message': 'Unauthorized access'}), 401
    
    try:
        data = request.get_json()
        print(f"DEBUG: Updating promotion {promotion_id} with data: {data}")
        
        if not data:
            return jsonify({'success': False, 'message': 'No data received'}), 400
        
        # Validate required fields
        required_fields = ['name', 'code', 'type', 'startDate', 'endDate', 'productScope']
        for field in required_fields:
            if not data.get(field) or str(data.get(field)).strip() == '':
                return jsonify({'success': False, 'message': f'{field} is required'}), 400
        
        # Initialize discount_value
        discount_value = None
        
        # Validate discount value for percentage and fixed types
        if data['type'] in ['percentage', 'fixed']:
            if not data.get('discountValue') or str(data.get('discountValue')).strip() == '':
                return jsonify({'success': False, 'message': 'Discount value is required for this promotion type'}), 400
            
            try:
                discount_value = float(data['discountValue'])
                if data['type'] == 'percentage' and (discount_value < 1 or discount_value > 100):
                    return jsonify({'success': False, 'message': 'Percentage must be between 1 and 100'}), 400
                elif data['type'] == 'fixed' and discount_value < 1:
                    return jsonify({'success': False, 'message': 'Fixed discount must be at least 1'}), 400
            except (ValueError, TypeError):
                return jsonify({'success': False, 'message': 'Invalid discount value format'}), 400
        else:
            # For BOGO and free shipping, set discount_value to 0
            discount_value = 0.00
        
        try:
            connection = get_db_connection()
            cursor = connection.cursor()
        except Exception as conn_error:
            return jsonify({'success': False, 'message': 'Database connection failed'}), 500
        
        # Check if promotion exists and belongs to seller
        cursor.execute("SELECT id FROM promotions WHERE id = %s AND seller_email = %s", 
                      (promotion_id, session['email']))
        if not cursor.fetchone():
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Promotion not found'}), 404
        
        # Check if promotion code already exists for another promotion
        cursor.execute("SELECT id FROM promotions WHERE code = %s AND seller_email = %s AND id != %s", 
                      (data['code'], session['email'], promotion_id))
        if cursor.fetchone():
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Promotion code already exists'}), 400
        
        # Prepare values for update
        try:
            max_discount_val = float(data.get('maxDiscount')) if data.get('maxDiscount') and str(data.get('maxDiscount')).strip() != '' else None
            min_purchase_val = float(data.get('minPurchase')) if data.get('minPurchase') and str(data.get('minPurchase')).strip() != '' else 0
            min_quantity_val = int(data.get('minQuantity')) if data.get('minQuantity') and str(data.get('minQuantity')).strip() != '' else 1
            usage_limit_val = int(data.get('usageLimit')) if data.get('usageLimit') and str(data.get('usageLimit')).strip() != '' else None
        except (ValueError, TypeError) as e:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Invalid numeric values provided'}), 400
        
        # Update promotion
        try:
            cursor.execute("""
                UPDATE promotions SET
                    name = %s, code = %s, type = %s, discount_value = %s, max_discount = %s,
                    min_purchase = %s, min_quantity = %s, usage_limit_per_customer = %s,
                    start_date = %s, start_time = %s, end_date = %s, end_time = %s,
                    product_scope = %s, is_active = %s, updated_at = CURRENT_TIMESTAMP
                WHERE id = %s AND seller_email = %s
            """, (
                data['name'], data['code'], data['type'], discount_value, max_discount_val,
                min_purchase_val, min_quantity_val, usage_limit_val,
                data['startDate'], data.get('startTime', '00:00:00'),
                data['endDate'], data.get('endTime', '23:59:59'),
                data['productScope'], data.get('isActive', True),
                promotion_id, session['email']
            ))
            
            # Delete existing product/category associations
            cursor.execute("DELETE FROM promotion_products WHERE promotion_id = %s", (promotion_id,))
            cursor.execute("DELETE FROM promotion_categories WHERE promotion_id = %s", (promotion_id,))
            
            # Add new product/category associations
            if data['productScope'] == 'specific' and data.get('selectedProducts'):
                for product_id in data['selectedProducts']:
                    cursor.execute("""
                        INSERT INTO promotion_products (promotion_id, product_id)
                        VALUES (%s, %s)
                    """, (promotion_id, int(product_id)))
            
            elif data['productScope'] == 'category' and data.get('selectedCategories'):
                for category in data['selectedCategories']:
                    cursor.execute("""
                        INSERT INTO promotion_categories (promotion_id, category)
                        VALUES (%s, %s)
                    """, (promotion_id, category))
            
            connection.commit()
            cursor.close()
            connection.close()
            
            return jsonify({'success': True, 'message': 'Promotion updated successfully'})
            
        except Exception as update_error:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': f'Error updating promotion: {str(update_error)}'}), 500
        
    except Exception as e:
        print(f"Error updating promotion: {str(e)}")
        return jsonify({'success': False, 'message': f'Server error: {str(e)}'}), 500

@app.route('/api/get_promotions')
def get_promotions():
    """Get all promotions for the logged-in seller"""
    print(f"DEBUG: get_promotions called for user {session.get('email')}")
    
    if 'email' not in session or session.get('user_type', '').lower() != 'seller':
        print("DEBUG: Unauthorized access to get_promotions")
        return jsonify({'success': False, 'message': 'Unauthorized access'}), 401
    
    connection = None
    cursor = None
    
    try:
        print("DEBUG: Connecting to database...")
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if promotions table exists, create if not
        print("DEBUG: Checking if promotions table exists...")
        cursor.execute("SHOW TABLES LIKE 'promotions'")
        if not cursor.fetchone():
            print("DEBUG: Promotions table does not exist, creating it...")
            try:
                # Create promotions table
                cursor.execute("""
                    CREATE TABLE `promotions` (
                      `id` INT AUTO_INCREMENT PRIMARY KEY,
                      `name` VARCHAR(255) NOT NULL,
                      `code` VARCHAR(50) NOT NULL UNIQUE,
                      `seller_email` VARCHAR(255) NOT NULL,
                      `type` ENUM('percentage', 'fixed', 'buy_one_get_one', 'free_shipping') NOT NULL,
                      `discount_value` DECIMAL(10,2) DEFAULT NULL,
                      `max_discount` DECIMAL(10,2) DEFAULT NULL,
                      `min_purchase` DECIMAL(10,2) DEFAULT 0.00,
                      `min_quantity` INT DEFAULT 1,
                      `usage_limit_per_customer` INT DEFAULT NULL,
                      `total_usage_limit` INT DEFAULT NULL,
                      `current_usage_count` INT DEFAULT 0,
                      `start_date` DATE NOT NULL,
                      `start_time` TIME DEFAULT '00:00:00',
                      `end_date` DATE NOT NULL,
                      `end_time` TIME DEFAULT '23:59:59',
                      `product_scope` ENUM('all', 'specific', 'category') DEFAULT 'all',
                      `is_active` BOOLEAN DEFAULT TRUE,
                      `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                      `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                      
                      INDEX `idx_seller_email` (`seller_email`),
                      INDEX `idx_code` (`code`),
                      INDEX `idx_active_dates` (`is_active`, `start_date`, `end_date`),
                      INDEX `idx_type` (`type`),
                      INDEX `idx_product_scope` (`product_scope`)
                    )
                """)
                
                # Create promotion_products table
                cursor.execute("""
                    CREATE TABLE `promotion_products` (
                      `id` INT AUTO_INCREMENT PRIMARY KEY,
                      `promotion_id` INT NOT NULL,
                      `product_id` INT NOT NULL,
                      `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                      
                      FOREIGN KEY (`promotion_id`) REFERENCES `promotions`(`id`) ON DELETE CASCADE,
                      FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE,
                      UNIQUE KEY `unique_promotion_product` (`promotion_id`, `product_id`),
                      INDEX `idx_promotion_id` (`promotion_id`),
                      INDEX `idx_product_id` (`product_id`)
                    )
                """)
                
                # Create promotion_categories table
                cursor.execute("""
                    CREATE TABLE `promotion_categories` (
                      `id` INT AUTO_INCREMENT PRIMARY KEY,
                      `promotion_id` INT NOT NULL,
                      `category` VARCHAR(100) NOT NULL,
                      `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                      
                      FOREIGN KEY (`promotion_id`) REFERENCES `promotions`(`id`) ON DELETE CASCADE,
                      UNIQUE KEY `unique_promotion_category` (`promotion_id`, `category`),
                      INDEX `idx_promotion_id` (`promotion_id`),
                      INDEX `idx_category` (`category`)
                    )
                """)
                
                # Create promotion_usage table
                cursor.execute("""
                    CREATE TABLE `promotion_usage` (
                      `id` INT AUTO_INCREMENT PRIMARY KEY,
                      `promotion_id` INT NOT NULL,
                      `order_id` INT NOT NULL,
                      `customer_email` VARCHAR(255) NOT NULL,
                      `product_id` VARCHAR(50),
                      `discount_applied` DECIMAL(10,2) NOT NULL,
                      `used_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                      
                      FOREIGN KEY (`promotion_id`) REFERENCES `promotions`(`id`) ON DELETE CASCADE,
                      FOREIGN KEY (`order_id`) REFERENCES `orders`(`id`) ON DELETE CASCADE,
                      INDEX `idx_promotion_id` (`promotion_id`),
                      INDEX `idx_order_id` (`order_id`),
                      INDEX `idx_customer_email` (`customer_email`),
                      INDEX `idx_product_id` (`product_id`),
                      INDEX `idx_used_at` (`used_at`)
                    )
                """)
                
                connection.commit()
                print("DEBUG: Successfully created promotions tables")
                
            except Exception as create_error:
                print(f"DEBUG: Error creating promotions tables: {create_error}")
                return jsonify({'success': False, 'message': f'Failed to create promotions tables: {str(create_error)}'}), 500
        
        print("DEBUG: Promotions table exists, fetching data...")
        
        # Get promotions with usage statistics
        cursor.execute("""
            SELECT p.*, 
                   p.current_usage_count as total_uses,
                   COALESCE(SUM(pu.discount_applied), 0) as total_discount_given
            FROM promotions p
            LEFT JOIN promotion_usage pu ON p.id = pu.promotion_id
            WHERE p.seller_email = %s
            GROUP BY p.id
            ORDER BY p.created_at DESC
        """, (session['email'],))
        
        promotions = cursor.fetchall()
        print(f"DEBUG: Found {len(promotions)} promotions")
        
        # Get current date for status determination
        from datetime import date
        current_date = date.today()
        
        for promotion in promotions:
            try:
                # Determine status
                if not promotion['is_active']:
                    promotion['status'] = 'inactive'
                elif promotion['start_date'] > current_date:
                    promotion['status'] = 'scheduled'
                elif promotion['end_date'] < current_date:
                    promotion['status'] = 'expired'
                else:
                    promotion['status'] = 'active'
                
                # Format dates for display
                if promotion['start_date']:
                    promotion['start_date'] = promotion['start_date'].strftime('%Y-%m-%d')
                if promotion['end_date']:
                    promotion['end_date'] = promotion['end_date'].strftime('%Y-%m-%d')
            except Exception as date_error:
                print(f"DEBUG: Error processing promotion {promotion.get('id', 'unknown')}: {date_error}")
                # Set default values if there's an error
                promotion['status'] = 'unknown'
                promotion['start_date'] = str(promotion.get('start_date', ''))
                promotion['end_date'] = str(promotion.get('end_date', ''))
        
        print("DEBUG: Successfully processed promotions")
        return jsonify({'success': True, 'promotions': promotions})
        
    except mysql.connector.Error as db_error:
        print(f"DEBUG: Database error in get_promotions: {str(db_error)}")
        return jsonify({'success': False, 'message': f'Database error: {str(db_error)}'}), 500
    except Exception as e:
        print(f"DEBUG: General error in get_promotions: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': f'Server error: {str(e)}'}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()
        print("DEBUG: Database connection closed")

@app.route('/api/toggle_promotion/<int:promotion_id>', methods=['POST'])
def toggle_promotion(promotion_id):
    """Toggle promotion active status"""
    if 'email' not in session or session.get('user_type', '').lower() != 'seller':
        return jsonify({'success': False, 'message': 'Unauthorized access'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify promotion belongs to seller
        cursor.execute("SELECT is_active FROM promotions WHERE id = %s AND seller_email = %s", 
                      (promotion_id, session['email']))
        result = cursor.fetchone()
        
        if not result:
            return jsonify({'success': False, 'message': 'Promotion not found'}), 404
        
        # Toggle status
        new_status = not result[0]
        cursor.execute("UPDATE promotions SET is_active = %s WHERE id = %s", 
                      (new_status, promotion_id))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'is_active': new_status})
        
    except Exception as e:
        print(f"Error toggling promotion: {str(e)}")
        return jsonify({'success': False, 'message': 'Failed to toggle promotion'}), 500

@app.route('/api/delete_promotion/<int:promotion_id>', methods=['DELETE'])
def delete_promotion(promotion_id):
    """Delete a promotion"""
    if 'email' not in session or session.get('user_type', '').lower() != 'seller':
        return jsonify({'success': False, 'message': 'Unauthorized access'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify promotion belongs to seller
        cursor.execute("SELECT id FROM promotions WHERE id = %s AND seller_email = %s", 
                      (promotion_id, session['email']))
        if not cursor.fetchone():
            return jsonify({'success': False, 'message': 'Promotion not found'}), 404
        
        # Delete promotion (cascade will handle related records)
        cursor.execute("DELETE FROM promotions WHERE id = %s", (promotion_id,))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'message': 'Promotion deleted successfully'})
        
    except Exception as e:
        print(f"Error deleting promotion: {str(e)}")
        return jsonify({'success': False, 'message': 'Failed to delete promotion'}), 500

@app.route('/api/apply_promotion', methods=['POST'])
def apply_promotion():
    """Apply a promotion code to cart items"""
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Please log in to apply promotions'}), 401
    
    try:
        data = request.get_json()
        promotion_code = data.get('code')
        cart_items = data.get('cart_items', [])
        
        if not promotion_code:
            return jsonify({'success': False, 'message': 'Promotion code is required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Find active promotion
        cursor.execute("""
            SELECT * FROM promotions 
            WHERE code = %s AND is_active = 1 
            AND start_date <= CURDATE() AND end_date >= CURDATE()
        """, (promotion_code,))
        
        promotion = cursor.fetchone()
        if not promotion:
            return jsonify({'success': False, 'message': 'Invalid or expired promotion code'}), 400
        
        # Check usage limits
        if promotion['usage_limit_per_customer']:
            cursor.execute("""
                SELECT COUNT(*) as usage_count 
                FROM promotion_usage 
                WHERE promotion_id = %s AND customer_email = %s
            """, (promotion['id'], session['email']))
            
            usage_count = cursor.fetchone()['usage_count']
            if usage_count >= promotion['usage_limit_per_customer']:
                return jsonify({'success': False, 'message': 'You have reached the usage limit for this promotion'}), 400
        
        # Calculate discount
        total_discount = 0
        applicable_items = []
        
        for item in cart_items:
            item_applicable = False
            
            # Check if item is applicable based on product scope
            if promotion['product_scope'] == 'all':
                item_applicable = True
            elif promotion['product_scope'] == 'specific':
                cursor.execute("""
                    SELECT 1 FROM promotion_products 
                    WHERE promotion_id = %s AND product_id = %s
                """, (promotion['id'], item['product_id']))
                item_applicable = cursor.fetchone() is not None
            elif promotion['product_scope'] == 'category':
                cursor.execute("""
                    SELECT 1 FROM promotion_categories pc
                    JOIN products p ON pc.category = p.category
                    WHERE pc.promotion_id = %s AND p.id = %s
                """, (promotion['id'], item['product_id']))
                item_applicable = cursor.fetchone() is not None
            
            if item_applicable:
                item_price = float(item['price'])
                item_quantity = int(item['quantity'])
                item_total = item_price * item_quantity
                
                if promotion['type'] == 'percentage':
                    item_discount = item_total * (float(promotion['discount_value']) / 100)
                    if promotion['max_discount']:
                        item_discount = min(item_discount, float(promotion['max_discount']))
                elif promotion['type'] == 'fixed':
                    item_discount = min(float(promotion['discount_value']), item_total)
                elif promotion['type'] == 'buy_one_get_one':
                    # Simple BOGO: for every 2 items, discount the price of 1
                    free_items = item_quantity // 2
                    item_discount = free_items * item_price
                elif promotion['type'] == 'free_shipping':
                    # Free shipping discount (you can customize this based on your shipping logic)
                    item_discount = 50.0  # Assuming ₱50 shipping fee
                else:
                    item_discount = 0
                
                total_discount += item_discount
                applicable_items.append({
                    'product_id': item['product_id'],
                    'name': item['name'],
                    'discount': item_discount
                })
        
        # Check minimum purchase requirement
        cart_total = sum(float(item['price']) * int(item['quantity']) for item in cart_items)
        if promotion['min_purchase'] and cart_total < float(promotion['min_purchase']):
            return jsonify({
                'success': False, 
                'message': f'Minimum purchase of ₱{promotion["min_purchase"]} required'
            }), 400
        
        # Check minimum quantity requirement
        total_quantity = sum(int(item['quantity']) for item in cart_items)
        if promotion['min_quantity'] and total_quantity < promotion['min_quantity']:
            return jsonify({
                'success': False, 
                'message': f'Minimum {promotion["min_quantity"]} items required'
            }), 400
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'promotion': {
                'id': promotion['id'],
                'name': promotion['name'],
                'code': promotion['code'],
                'type': promotion['type'],
                'discount_value': promotion['discount_value']
            },
            'total_discount': round(total_discount, 2),
            'applicable_items': applicable_items
        })
        
    except Exception as e:
        print(f"Error applying promotion: {str(e)}")
        return jsonify({'success': False, 'message': 'Failed to apply promotion'}), 500

@app.route('/rider_dashboard')
def rider_dashboard():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'rider':
        flash('Access denied. Rider privileges required.', 'error')
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get rider name from users table
    cursor.execute("SELECT first_name, last_name FROM users WHERE email = %s", (session['email'],))
    rider_data = cursor.fetchone()
    rider_name = "Rider"  # Default fallback
    if rider_data:
        rider_name = f"{rider_data['first_name']} {rider_data['last_name']}"

    # Get date range from query parameters or use default (last 7 days)
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    start_date = request.args.get('start_date', (datetime.strptime(end_date, '%Y-%m-%d') - timedelta(days=7)).strftime('%Y-%m-%d'))

    # Get rider statistics
    available_deliveries = 0
    active_deliveries = 0
    total_earnings = 0.0
    
    try:
        # Get available deliveries (Confirmed orders without rider assigned)
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM orders
            WHERE status = 'Confirmed'
            AND (rider_email IS NULL OR rider_email = '')
        """)
        result = cursor.fetchone()
        available_deliveries = result['count'] if result else 0
        
        # Get active deliveries (orders assigned to this rider that are in progress)
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM orders
            WHERE rider_email = %s
            AND status IN ('For Pickup', 'Heading to Seller', 'Shipped')
        """, (session['email'],))
        result = cursor.fetchone()
        active_deliveries = result['count'] if result else 0
        
        # Get total earnings from completed deliveries
        # Match the earnings page calculation: only count Delivered and Completed orders
        # Rider earns ₱50.00 per delivery minus 5% platform commission
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM orders o
            WHERE o.rider_email = %s
            AND o.status IN ('Delivered', 'Completed')
            AND (o.delivered_at IS NOT NULL OR o.received_at IS NOT NULL)
        """, (session['email'],))
        
        result = cursor.fetchone()
        completed_count = result['count'] if result else 0
        
        # Rider earns ₱50.00 per completed delivery minus 5% platform commission (₱2.50)
        # Net earnings per delivery: ₱47.50
        delivery_fee = 50.00
        platform_commission = delivery_fee * 0.05  # 5% commission = ₱2.50
        net_earnings_per_delivery = delivery_fee - platform_commission  # ₱47.50
        total_earnings = completed_count * net_earnings_per_delivery
                
    except Exception as e:
        print(f"Error getting rider stats: {e}")
    finally:
        # Ensure cursor and connection are always closed
        if cursor:
            cursor.close()
        if connection:
            connection.close()

    return render_template('rider_dashboard.html',
                         available_deliveries=available_deliveries,
                         active_deliveries=active_deliveries,
                         total_earnings="{:.2f}".format(total_earnings),
                         start_date=start_date,
                         end_date=end_date,
                         user_name=rider_name,
                         user_email=session.get('email', 'Rider'))

@app.route('/available_deliveries')
def available_deliveries():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'rider':
        flash('Access denied. Rider privileges required.', 'error')
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get rider name from users table
    cursor.execute("SELECT first_name, last_name FROM users WHERE email = %s", (session['email'],))
    rider_data = cursor.fetchone()
    rider_name = "Rider"  # Default fallback
    if rider_data:
        rider_name = f"{rider_data['first_name']} {rider_data['last_name']}"

    # Fetch confirmed orders from the database that need delivery
    # Only orders with status 'Confirmed' and no assigned rider are available
    cursor.execute("""
        SELECT o.id, o.name as product_name, o.quantity, o.date, o.total_price, 
               o.payment_method, o.status, o.email, o.address, o.seller_email, 
               o.product_id, o.image, o.variations, o.size,
               u.first_name, u.last_name, u.address as customer_address,
               s.first_name as seller_first_name, s.last_name as seller_last_name, 
               s.address as seller_address, s.business_name
        FROM orders o
        JOIN users u ON o.email = u.email
        JOIN users s ON o.seller_email = s.email
        WHERE o.status = 'Confirmed' AND (o.rider_email IS NULL OR o.rider_email = '')
        ORDER BY o.date DESC
    """)
    
    orders_data = cursor.fetchall()
    
    # Transform the data to match the template format
    available_orders = []
    for order in orders_data:
        # Check if order has free shipping promotion
        has_free_shipping = False
        if order['product_id']:
            cursor.execute("""
                SELECT pr.id, pr.type
                FROM promotions pr
                LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                WHERE pr.seller_email = %s
                AND pr.type = 'free_shipping'
                AND pr.is_active = 1
                AND pr.start_date <= %s
                AND pr.end_date >= %s
                AND (
                    pr.product_scope = 'all' 
                    OR (pr.product_scope = 'specific' AND p.id = %s)
                    OR (pr.product_scope = 'category' AND p.id = %s)
                )
                LIMIT 1
            """, (order['seller_email'], order['date'].date(), order['date'].date(), order['product_id'], order['product_id']))
            free_shipping_promo = cursor.fetchone()
            has_free_shipping = free_shipping_promo is not None
        
        # Calculate delivery fee based on order value (example: 5% of order value, min 50, max 200)
        order_value = float(order['total_price'])
        delivery_fee = 0 if has_free_shipping else max(50, min(200, order_value * 0.05))
        
        # Determine priority based on order age
        order_age = datetime.now() - order['date']
        priority = 'urgent' if order_age.total_seconds() > 7200 else 'normal'  # 2+ hours = urgent
        
        # Format time ago
        hours_ago = int(order_age.total_seconds() // 3600)
        if hours_ago < 1:
            minutes_ago = int(order_age.total_seconds() // 60)
            created_at = f"{minutes_ago} mins ago" if minutes_ago > 0 else "Just now"
        else:
            created_at = f"{hours_ago} hours ago"
        
        # Use customer address from order or user table
        delivery_address = order['address'] if order['address'] else order['customer_address']
        
        # Use seller business name or full name
        seller_name = order['business_name'] if order['business_name'] else f"{order['seller_first_name']} {order['seller_last_name']}"
        
        # Use seller address
        pickup_address = order['seller_address'] or f"{seller_name} (Address not provided)"
        
        # Estimate distance and time (simplified calculation)
        # In a real app, you'd use a mapping service API
        estimated_distance = round(5 + (order['id'] % 10), 1)  # Random distance between 5-15km
        estimated_time = int(estimated_distance * 3 + 10)  # Rough time calculation
        
        available_orders.append({
            'id': order['id'],
            'customer_name': f"{order['first_name']} {order['last_name']}",
            'pickup_address': pickup_address,
            'delivery_address': delivery_address or 'Address not provided',
            'delivery_fee': delivery_fee,
            'has_free_shipping': has_free_shipping,
            'distance': f"{estimated_distance} km",
            'estimated_time': f"{estimated_time} mins",
            'order_value': order_value,
            'items_count': int(order['quantity']),
            'priority': priority,
            'created_at': created_at,
            'product_name': order['product_name'],
            'variations': order['variations'],
            'size': order['size'],
            'payment_method': order['payment_method'],
            'status': order['status']
        })

    cursor.close()
    connection.close()

    return render_template('available_deliveries.html',
                         available_orders=available_orders,
                         user_name=rider_name,
                         user_email=session.get('email', 'Rider'))

@app.route('/api/accept-delivery', methods=['POST'])
def accept_delivery():
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    if session.get('user_type', '').lower() != 'rider':
        return jsonify({'success': False, 'message': 'Rider privileges required'}), 403
    
    try:
        data = request.get_json()
        order_id = data.get('orderId')
        
        if not order_id:
            return jsonify({'success': False, 'message': 'Order ID is required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if order exists and is available for delivery (only unassigned confirmed orders)
        cursor.execute("""
            SELECT o.id, o.status, o.email, o.seller_email, o.rider_email, o.name as product_name,
                   u.first_name as rider_first_name, u.last_name as rider_last_name
            FROM orders o
            JOIN users u ON u.email = %s
            WHERE o.id = %s AND o.status = 'Confirmed' AND (o.rider_email IS NULL OR o.rider_email = '')
        """, (session['email'], order_id))
        
        order = cursor.fetchone()
        
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Order not found or not available for delivery'}), 404
        
        seller_email = order['seller_email']
        rider_name = f"{order['rider_first_name']} {order['rider_last_name']}"
        product_name = order['product_name']
        
        # Update order status and assign rider to the order
        # Status becomes "For Pickup" and rider_email is set to track assignment
        cursor.execute("""
            UPDATE orders 
            SET status = 'For Pickup', rider_email = %s 
            WHERE id = %s
        """, (session['email'], order_id))
        
        # Create in-app notification for seller
        notification_message = f"🚚 Rider {rider_name} has accepted delivery for Order #{order_id} ({product_name}). The rider is now heading to pick up the item."
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type, is_read, created_at)
            VALUES (%s, %s, %s, FALSE, NOW())
        """, (seller_email, notification_message, 'rider_assigned'))
        
        connection.commit()
        
        # Send email notification to seller
        try:
            msg = Message(
                subject=f"Rider Assigned - Order #{order_id}",
                recipients=[seller_email]
            )
            msg.html = f"""
            <html>
            <head>
                <style>
                    body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; line-height: 1.6; color: #333; }}
                    .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                    .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
                    .header h1 {{ margin: 0; font-size: 28px; }}
                    .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
                    .order-box {{ background: white; padding: 20px; border-radius: 8px; margin: 20px 0; border-left: 4px solid #667eea; }}
                    .info-row {{ display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #eee; }}
                    .info-label {{ font-weight: 600; color: #666; }}
                    .info-value {{ color: #333; }}
                    .status-badge {{ display: inline-block; padding: 8px 16px; background: #10b981; color: white; border-radius: 20px; font-weight: 600; margin: 10px 0; }}
                    .footer {{ text-align: center; margin-top: 20px; color: #666; font-size: 14px; }}
                    .icon {{ font-size: 48px; margin-bottom: 10px; }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <div class="icon">🚚</div>
                        <h1>Rider Assigned to Your Order</h1>
                    </div>
                    <div class="content">
                        <p>Good news! A rider has been assigned to deliver your order.</p>
                        
                        <div class="order-box">
                            <h3 style="margin-top: 0; color: #667eea;">Order Details</h3>
                            <div class="info-row">
                                <span class="info-label">Order Number:</span>
                                <span class="info-value">#{order_id}</span>
                            </div>
                            <div class="info-row">
                                <span class="info-label">Product:</span>
                                <span class="info-value">{product_name}</span>
                            </div>
                            <div class="info-row">
                                <span class="info-label">Rider Name:</span>
                                <span class="info-value">{rider_name}</span>
                            </div>
                            <div class="info-row" style="border-bottom: none;">
                                <span class="info-label">Status:</span>
                                <span class="status-badge">For Pickup</span>
                            </div>
                        </div>
                        
                        <p><strong>Next Steps:</strong></p>
                        <ul>
                            <li>The rider is now heading to your location to pick up the item</li>
                            <li>Please prepare the order for pickup</li>
                            <li>You can track the delivery status in your seller dashboard</li>
                        </ul>
                        
                        <div style="text-align: center; margin-top: 30px;">
                            <a href="http://localhost:5000/order_lists" style="display: inline-block; padding: 12px 30px; background: #667eea; color: white; text-decoration: none; border-radius: 5px; font-weight: 600;">View Order Details</a>
                        </div>
                        
                        <div class="footer">
                            <p>Thank you for using M'Style!</p>
                            <p style="font-size: 12px; color: #999;">This is an automated message, please do not reply to this email.</p>
                        </div>
                    </div>
                </div>
            </body>
            </html>
            """
            mail.send(msg)
            print(f"✅ Email notification sent to seller: {seller_email}")
        except Exception as email_error:
            print(f"⚠️ Failed to send email notification: {email_error}")
            # Don't fail the request if email fails
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True, 
            'message': f'Order #{order_id} accepted successfully!'
        })
        
    except Exception as e:
        print(f"❌ Error accepting delivery: {str(e)}")
        return jsonify({
            'success': False, 
            'message': f'Error accepting delivery: {str(e)}'
        }), 500

@app.route('/api/order-details/<int:order_id>')
def get_order_details(order_id):
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    if session.get('user_type', '').lower() != 'rider':
        return jsonify({'success': False, 'message': 'Rider privileges required'}), 403
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get detailed order information
        # Include orders that are either unassigned OR assigned to the current rider
        cursor.execute("""
            SELECT o.id, o.name as product_name, o.quantity, o.date, o.total_price, 
                   o.payment_method, o.status, o.email, o.address, o.seller_email, 
                   o.product_id, o.image, o.variations, o.size,
                   u.first_name, u.last_name, u.phone_number as customer_phone,
                   u.address as customer_address,
                   s.first_name as seller_first_name, s.last_name as seller_last_name, 
                   s.address as seller_address, s.business_name, s.phone_number as seller_phone
            FROM orders o
            JOIN users u ON o.email = u.email
            JOIN users s ON o.seller_email = s.email
            WHERE o.id = %s AND (
                (o.status = 'Confirmed' AND (o.rider_email IS NULL OR o.rider_email = ''))
                OR (o.status IN ('For Pickup', 'Heading to Seller', 'Shipped') AND o.rider_email = %s)
            )
        """, (order_id, session['email']))
        
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'success': False, 'message': 'Order not found'}), 404
        
        # Check if order has free shipping promotion
        has_free_shipping = False
        if order['product_id']:
            cursor.execute("""
                SELECT pr.id, pr.type
                FROM promotions pr
                LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                WHERE pr.seller_email = %s
                AND pr.type = 'free_shipping'
                AND pr.is_active = 1
                AND pr.start_date <= %s
                AND pr.end_date >= %s
                AND (
                    pr.product_scope = 'all' 
                    OR (pr.product_scope = 'specific' AND p.id = %s)
                    OR (pr.product_scope = 'category' AND p.id = %s)
                )
                LIMIT 1
            """, (order['seller_email'], order['date'].date(), order['date'].date(), order['product_id'], order['product_id']))
            free_shipping_promo = cursor.fetchone()
            has_free_shipping = free_shipping_promo is not None
        
        # Calculate shipping fee
        order_value = float(order['total_price'])
        shipping_fee = 0 if has_free_shipping else max(50, min(200, order_value * 0.05))
        
        # Format the response
        order_details = {
            'id': order['id'],
            'product_name': order['product_name'],
            'quantity': order['quantity'],
            'total_price': float(order['total_price']),
            'shipping_fee': shipping_fee,
            'has_free_shipping': has_free_shipping,
            'payment_method': order['payment_method'],
            'status': order['status'],
            'variations': order['variations'],
            'size': order['size'],
            'customer': {
                'name': f"{order['first_name']} {order['last_name']}",
                'email': order['email'],
                'phone': order['customer_phone'],
                'address': order['address'] or order['customer_address']
            },
            'buyer': {
                'name': f"{order['first_name']} {order['last_name']}",
                'email': order['email'],
                'phone': order['customer_phone'],
                'address': order['address'] or order['customer_address']
            },
            'seller': {
                'name': order['business_name'] if order['business_name'] else f"{order['seller_first_name']} {order['seller_last_name']}",
                'email': order['seller_email'],
                'phone': order['seller_phone'],
                'address': order['seller_address']
            },
            'order_date': order['date'].strftime('%Y-%m-%d %H:%M:%S') if order['date'] else None
        }
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'order': order_details
        })
        
    except Exception as e:
        return jsonify({
            'success': False, 
            'message': f'Error fetching order details: {str(e)}'
        }), 500

@app.route('/api/start-pickup', methods=['POST'])
def start_pickup():
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    if session.get('user_type', '').lower() != 'rider':
        return jsonify({'success': False, 'message': 'Rider privileges required'}), 403
    
    try:
        data = request.get_json()
        order_id = data.get('orderId')
        
        if not order_id:
            return jsonify({'success': False, 'message': 'Order ID is required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if order exists and is assigned to this rider for pickup
        cursor.execute("""
            SELECT id, status, rider_email FROM orders 
            WHERE id = %s AND status = 'For Pickup' AND rider_email = %s
        """, (order_id, session['email']))
        
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'success': False, 'message': 'Order not found or not ready for pickup'}), 404
        
        # Update order status to Heading to Seller
        cursor.execute("""
            UPDATE orders 
            SET status = 'Heading to Seller' 
            WHERE id = %s
        """, (order_id,))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True, 
            'message': f'Heading to seller for Order #{order_id}!'
        })
        
    except Exception as e:
        return jsonify({
            'success': False, 
            'message': f'Error starting pickup: {str(e)}'
        }), 500

@app.route('/api/confirm-pickup', methods=['POST'])
def confirm_pickup():
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    if session.get('user_type', '').lower() != 'rider':
        return jsonify({'success': False, 'message': 'Rider privileges required'}), 403
    
    try:
        data = request.get_json()
        order_id = data.get('orderId')
        
        if not order_id:
            return jsonify({'success': False, 'message': 'Order ID is required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if order exists and is assigned to this rider heading to seller
        cursor.execute("""
            SELECT o.id, o.status, o.rider_email, o.email as customer_email, 
                   o.name as product_name, o.quantity, o.total_price, o.date, 
                   o.variations, o.size, o.address
            FROM orders o
            WHERE o.id = %s AND o.status = 'Heading to Seller' AND o.rider_email = %s
        """, (order_id, session['email']))
        
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'success': False, 'message': 'Order not found or not ready for pickup confirmation'}), 404
        
        # Update order status to Shipped (picked up by rider)
        cursor.execute("""
            UPDATE orders 
            SET status = 'Shipped' 
            WHERE id = %s
        """, (order_id,))
        
        connection.commit()
        
        # Debug: Verify the update
        cursor.execute("SELECT id, status FROM orders WHERE id = %s", (order_id,))
        updated_order = cursor.fetchone()
        print(f"DEBUG: Order {order_id} status after pickup confirmation: {updated_order['status'] if updated_order else 'NOT FOUND'}")
        
        # Prepare order details for notifications
        order_details = {
            'name': order['product_name'],
            'quantity': order['quantity'],
            'total_price': order['total_price'],
            'date': order['date'],
            'variations': order.get('variations'),
            'size': order.get('size'),
            'address': order.get('address')
        }
        
        customer_email = order['customer_email']
        
        # Send in-app notification to buyer
        print(f"🔔 Sending in-app notification to buyer: {customer_email}")
        create_buyer_notification(customer_email, order_details, 'Shipped', order_id)
        
        # Send email notification to buyer
        print(f"📧 Sending email notification to buyer: {customer_email}")
        send_order_status_update_email(customer_email, order_details, 'Shipped')
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True, 
            'message': f'Order #{order_id} picked up successfully! Buyer has been notified.'
        })
        
    except Exception as e:
        return jsonify({
            'success': False, 
            'message': f'Error confirming pickup: {str(e)}'
        }), 500

@app.route('/api/mark-delivered', methods=['POST'])
def mark_delivered():
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    if session.get('user_type', '').lower() != 'rider':
        return jsonify({'success': False, 'message': 'Rider privileges required'}), 403
    
    try:
        data = request.get_json()
        order_id = data.get('orderId')
        
        if not order_id:
            return jsonify({'success': False, 'message': 'Order ID is required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Debug: Check current order status
        cursor.execute("SELECT id, status FROM orders WHERE id = %s", (order_id,))
        current_order = cursor.fetchone()
        print(f"DEBUG: Order {order_id} current status: {current_order['status'] if current_order else 'NOT FOUND'}")
        
        # Check if order exists and is assigned to this rider for delivery
        cursor.execute("""
            SELECT o.id, o.status, o.rider_email, o.email as customer_email,
                   o.name as product_name, o.quantity, o.total_price, o.date,
                   o.variations, o.size, o.address
            FROM orders o
            WHERE o.id = %s AND o.status = 'Shipped' AND o.rider_email = %s
        """, (order_id, session['email']))
        
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'success': False, 'message': f'Order not found or not shipped yet. Current status: {current_order["status"] if current_order else "NOT FOUND"}'}), 404
        
        # Update order status to Delivered
        cursor.execute("""
            UPDATE orders 
            SET status = 'Delivered', delivered_at = %s
            WHERE id = %s
        """, (datetime.now(), order_id))
        
        connection.commit()
        
        # Prepare order details for notifications
        order_details = {
            'name': order['product_name'],
            'quantity': order['quantity'],
            'total_price': order['total_price'],
            'date': order['date'],
            'variations': order.get('variations'),
            'size': order.get('size'),
            'address': order.get('address')
        }
        
        customer_email = order['customer_email']
        
        # Send in-app notification to buyer
        print(f"🔔 Sending in-app notification to buyer: {customer_email}")
        create_buyer_notification(customer_email, order_details, 'Delivered', order_id)
        
        # Send email notification to buyer
        print(f"📧 Sending email notification to buyer: {customer_email}")
        send_order_status_update_email(customer_email, order_details, 'Delivered')
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True, 
            'message': f'Order #{order_id} marked as delivered! Buyer has been notified.'
        })
        
    except Exception as e:
        return jsonify({
            'success': False, 
            'message': f'Error marking as delivered: {str(e)}'
        }), 500

@app.route('/active_deliveries')
def active_deliveries():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'rider':
        flash('Access denied. Rider privileges required.', 'error')
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get rider name from users table
    cursor.execute("SELECT first_name, last_name FROM users WHERE email = %s", (session['email'],))
    rider_data = cursor.fetchone()
    rider_name = "Rider"  # Default fallback
    if rider_data:
        rider_name = f"{rider_data['first_name']} {rider_data['last_name']}"

    # Fetch active deliveries - orders that have been accepted by THIS rider
    # Only show orders assigned to the current rider's email
    cursor.execute("""
        SELECT o.id, o.name as product_name, o.quantity, o.date, o.total_price, 
               o.payment_method, o.status, o.email, o.address, o.seller_email, 
               o.product_id, o.image, o.variations, o.size,
               u.first_name, u.last_name, u.phone_number as customer_phone,
               u.address as customer_address,
               s.first_name as seller_first_name, s.last_name as seller_last_name, 
               s.address as seller_address, s.business_name, s.phone_number as seller_phone
        FROM orders o
        JOIN users u ON o.email = u.email
        JOIN users s ON o.seller_email = s.email
        WHERE o.status IN ('For Pickup', 'Heading to Seller', 'Shipped') 
        AND o.rider_email = %s
        ORDER BY o.date DESC
    """, (session['email'],))
    
    orders_data = cursor.fetchall()
    
    # Debug: Print all orders and their statuses
    print(f"DEBUG: Found {len(orders_data)} active orders:")
    for order in orders_data:
        print(f"  Order {order['id']}: status = '{order['status']}'")
    
    # Transform the data to match the template format
    active_deliveries = []
    pickup_pending_count = 0
    in_transit_count = 0
    out_for_delivery_count = 0
    
    for order in orders_data:
        # Check if order has free shipping promotion
        has_free_shipping = False
        if order['product_id']:
            cursor.execute("""
                SELECT pr.id, pr.type
                FROM promotions pr
                LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                WHERE pr.seller_email = %s
                AND pr.type = 'free_shipping'
                AND pr.is_active = 1
                AND pr.start_date <= %s
                AND pr.end_date >= %s
                AND (
                    pr.product_scope = 'all' 
                    OR (pr.product_scope = 'specific' AND p.id = %s)
                    OR (pr.product_scope = 'category' AND p.id = %s)
                )
                LIMIT 1
            """, (order['seller_email'], order['date'].date(), order['date'].date(), order['product_id'], order['product_id']))
            free_shipping_promo = cursor.fetchone()
            has_free_shipping = free_shipping_promo is not None
        
        # Calculate delivery fee based on order value (same logic as available deliveries)
        order_value = float(order['total_price'])
        delivery_fee = 0 if has_free_shipping else max(50, min(200, order_value * 0.05))
        
        # Determine priority based on order age
        order_age = datetime.now() - order['date']
        priority = 'urgent' if order_age.total_seconds() > 7200 else 'normal'  # 2+ hours = urgent
        
        # Format time ago
        hours_ago = int(order_age.total_seconds() // 3600)
        if hours_ago < 1:
            minutes_ago = int(order_age.total_seconds() // 60)
            time_ago = f"{minutes_ago} mins ago" if minutes_ago > 0 else "Just now"
        else:
            time_ago = f"{hours_ago} hours ago"
        
        # Use customer address from order or user table
        delivery_address = order['address'] if order['address'] else order['customer_address']
        
        # Use seller business name or full name
        seller_name = order['business_name'] if order['business_name'] else f"{order['seller_first_name']} {order['seller_last_name']}"
        
        # Use seller address
        pickup_address = order['seller_address'] or f"{seller_name} (Address not provided)"
        
        # Estimate distance and time (simplified calculation)
        estimated_distance = round(5 + (order['id'] % 10), 1)  # Random distance between 5-15km
        
        # Map database status to display status
        if order['status'] == 'For Pickup':
            display_status = 'pickup_pending'
            pickup_pending_count += 1
            status_text = 'Pickup Pending'
            status_time = f"Assigned {time_ago}"
        elif order['status'] == 'Heading to Seller':
            display_status = 'heading_to_seller'
            in_transit_count += 1
            status_text = 'Heading to Seller'
            status_time = f"Started {time_ago}"
        elif order['status'] == 'Shipped':
            display_status = 'out_for_delivery'
            out_for_delivery_count += 1
            status_text = 'Out for Delivery'
            status_time = f"En route for {time_ago}"
        else:
            display_status = 'in_transit'
            in_transit_count += 1
            status_text = 'In Transit'
            status_time = f"Started {time_ago}"
        
        print(f"DEBUG: Order {order['id']} - DB status: '{order['status']}' -> Display status: '{display_status}'")
        
        active_deliveries.append({
            'id': order['id'],
            'customer_name': f"{order['first_name']} {order['last_name']}",
            'customer_email': order['email'],  # Add customer email
            'customer_phone': order['customer_phone'],
            'pickup_address': pickup_address,
            'delivery_address': delivery_address or 'Address not provided',
            'delivery_fee': delivery_fee,
            'has_free_shipping': has_free_shipping,
            'distance': f"{estimated_distance} km",
            'order_value': order_value,
            'items_count': int(order['quantity']),
            'priority': priority,
            'status': display_status,
            'status_text': status_text,
            'status_time': status_time,
            'product_name': order['product_name'],
            'variations': order['variations'],
            'size': order['size'],
            'payment_method': order['payment_method'],
            'seller_email': order['seller_email'],  # Add seller email
            'seller_phone': order['seller_phone'],
            'seller_address': order['seller_address']
        })

    active_count = len(active_deliveries)
    
    cursor.close()
    connection.close()

    return render_template('active_deliveries.html',
                         active_deliveries=active_deliveries,
                         active_count=active_count,
                         in_transit_count=in_transit_count,
                         pickup_pending_count=pickup_pending_count,
                         out_for_delivery_count=out_for_delivery_count,
                         user_name=rider_name,
                         user_email=session.get('email', 'Rider'))

@app.route('/delivery_history')
def delivery_history():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'rider':
        flash('Access denied. Rider privileges required.', 'error')
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get rider name from users table
    cursor.execute("SELECT first_name, last_name FROM users WHERE email = %s", (session['email'],))
    rider_data = cursor.fetchone()
    rider_name = "Rider"  # Default fallback
    if rider_data:
        rider_name = f"{rider_data['first_name']} {rider_data['last_name']}"

    # Fetch completed deliveries - orders delivered by THIS rider only
    cursor.execute("""
        SELECT o.id, o.name as product_name, o.quantity, o.date, o.total_price, 
               o.payment_method, o.status, o.email, o.address, o.seller_email, 
               o.product_id, o.image, o.variations, o.size, o.delivered_at,
               u.first_name, u.last_name, u.phone_number as customer_phone,
               u.address as customer_address,
               s.first_name as seller_first_name, s.last_name as seller_last_name, 
               s.address as seller_address, s.business_name, s.phone_number as seller_phone
        FROM orders o
        JOIN users u ON o.email = u.email
        JOIN users s ON o.seller_email = s.email
        WHERE o.status IN ('Delivered', 'Completed') 
        AND o.rider_email = %s
        ORDER BY o.delivered_at DESC, o.date DESC
    """, (session['email'],))
    
    orders_data = cursor.fetchall()
    
    # Transform the data for the delivery history
    completed_deliveries = []
    total_earned = 0
    total_completed = len(orders_data)
    
    for order in orders_data:
        # Calculate delivery fee based on order value (same logic as other pages)
        order_value = float(order['total_price'])
        delivery_fee = max(50, min(200, order_value * 0.05))
        total_earned += delivery_fee
        
        # Use customer address from order or user table
        delivery_address = order['address'] if order['address'] else order['customer_address']
        
        # Use seller business name or full name
        seller_name = order['business_name'] if order['business_name'] else f"{order['seller_first_name']} {order['seller_last_name']}"
        
        # Estimate distance and duration (simplified calculation)
        estimated_distance = round(5 + (order['id'] % 10), 1)  # Random distance between 5-15km
        estimated_duration = int(estimated_distance * 3 + 15)  # Rough duration calculation
        
        # Format delivery date
        delivery_date = order['delivered_at'] if order['delivered_at'] else order['date']
        
        # Generate a random rating for completed orders (4.0-5.0)
        import random
        rating = round(random.uniform(4.0, 5.0), 1)
        
        # Sample customer feedback for some orders
        feedback_options = [
            "Fast and professional delivery. Thank you!",
            "Quick delivery, very satisfied!",
            "Excellent service, highly recommended!",
            "On time delivery, great job!",
            "Professional and courteous rider.",
            ""  # Some orders have no feedback
        ]
        customer_feedback = random.choice(feedback_options)
        
        completed_deliveries.append({
            'id': order['id'],
            'customer_name': f"{order['first_name']} {order['last_name']}",
            'customer_phone': order['customer_phone'],
            'pickup_address': order['seller_address'] or f"MStyle Store - {seller_name}",
            'delivery_address': delivery_address or 'Address not provided',
            'delivery_fee': delivery_fee,
            'distance': f"{estimated_distance} km",
            'duration': f"{estimated_duration} mins",
            'order_value': order_value,
            'items_count': int(order['quantity']),
            'status': order['status'].lower(),
            'product_name': order['product_name'],
            'variations': order['variations'],
            'size': order['size'],
            'payment_method': order['payment_method'],
            'delivery_date': delivery_date,
            'rating': rating,
            'customer_feedback': customer_feedback,
            'seller_address': order['seller_address']
        })

    # Calculate average rating
    if completed_deliveries:
        avg_rating = round(sum(d['rating'] for d in completed_deliveries) / len(completed_deliveries), 1)
    else:
        avg_rating = 0.0

    cursor.close()
    connection.close()

    return render_template('delivery_history.html',
                         completed_deliveries=completed_deliveries,
                         total_completed=total_completed,
                         total_earned=f"{total_earned:.2f}",
                         avg_rating=avg_rating,
                         user_name=rider_name,
                         user_email=session.get('email', 'Rider'))

@app.route('/earnings')
def earnings():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    if session.get('user_type', '').lower() != 'rider':
        flash('Access denied. Rider privileges required.', 'error')
        return redirect(url_for('login'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get rider name from users table
    cursor.execute("SELECT first_name, last_name FROM users WHERE email = %s", (session['email'],))
    rider_data = cursor.fetchone()
    rider_name = "Rider"  # Default fallback
    if rider_data:
        rider_name = f"{rider_data['first_name']} {rider_data['last_name']}"

    rider_email = session['email']
    
    # Fetch earnings data from orders table
    query = """
        SELECT 
            o.id as order_id,
            o.product_id,
            o.seller_email,
            o.date,
            DATE_FORMAT(COALESCE(o.received_at, o.delivered_at, o.date), '%Y-%m-%d') as delivery_date,
            CONCAT(buyer.first_name, ' ', buyer.last_name) as buyer_name,
            COALESCE(seller.business_name, CONCAT(seller.first_name, ' ', seller.last_name)) as seller_name,
            o.status,
            CAST(o.total_price AS DECIMAL(10,2)) as order_total
        FROM orders o
        LEFT JOIN users buyer ON o.email = buyer.email
        LEFT JOIN users seller ON o.seller_email = seller.email
        WHERE o.rider_email = %s 
        AND o.status IN ('Delivered', 'Completed')
        ORDER BY COALESCE(o.received_at, o.delivered_at, o.date) DESC
    """
    
    cursor.execute(query, (rider_email,))
    raw_earnings_data = cursor.fetchall()
    
    # Process each order to check for free shipping and calculate COD collected
    earnings_data = []
    for order in raw_earnings_data:
        has_free_shipping = False
        
        # Check if order has free shipping promotion
        if order['product_id']:
            cursor.execute("""
                SELECT p.id 
                FROM promotions p
                LEFT JOIN promotion_products pp ON p.id = pp.promotion_id
                LEFT JOIN promotion_categories pc ON p.id = pc.promotion_id
                WHERE p.seller_email = %s
                AND p.is_active = TRUE
                AND p.type = 'free_shipping'
                AND DATE(%s) BETWEEN p.start_date AND p.end_date
                AND (
                    p.product_scope = 'all'
                    OR (p.product_scope = 'specific' AND pp.product_id = %s)
                    OR (p.product_scope = 'category' AND pc.category = (SELECT category FROM products WHERE id = %s))
                )
                LIMIT 1
            """, (order['seller_email'], order['date'].date(), order['product_id'], order['product_id']))
            free_shipping_promo = cursor.fetchone()
            has_free_shipping = free_shipping_promo is not None
        
        # Rider always earns ₱50.00 per delivery (seller shoulders free shipping cost)
        delivery_fee = 50.00
        
        # Calculate platform commission (5% of delivery fee)
        platform_commission = delivery_fee * 0.05
        
        # Net earnings after commission deduction
        net_earnings = delivery_fee - platform_commission
        
        # COD collected: if free shipping, buyer only pays product price; otherwise adds shipping
        buyer_shipping_fee = 0.0 if has_free_shipping else 50.00
        cod_collected = float(order['order_total']) + buyer_shipping_fee
        
        earnings_data.append({
            'order_id': order['order_id'],
            'delivery_date': order['delivery_date'],
            'buyer_name': order['buyer_name'],
            'seller_name': order['seller_name'],
            'status': order['status'],
            'delivery_fee': delivery_fee,
            'cod_collected': cod_collected,
            'net_earnings': net_earnings,
            'has_free_shipping': has_free_shipping
        })
    
    # Calculate statistics (total earnings after 5% commission)
    total_earnings = sum(float(e['net_earnings']) for e in earnings_data) if earnings_data else 0
    
    # Total completed/delivered orders count
    total_completed = len(earnings_data)
    
    # Average per delivery
    avg_per_delivery = total_earnings / total_completed if total_completed > 0 else 0

    cursor.close()
    connection.close()

    return render_template('earnings.html',
                         total_earnings=f"{total_earnings:,.2f}",
                         total_completed=total_completed,
                         avg_per_delivery=f"{avg_per_delivery:.2f}",
                         user_name=rider_name,
                         user_email=session.get('email', 'Rider'),
                         earnings_data=earnings_data)



@app.route('/add_new_product', methods=['GET', 'POST'])
def add_new_product():
    if request.method == 'POST':
        product_name = request.form['product_name']
        description = request.form['description']
        category = request.form['category']
        variations = request.form['Variations']  # This now contains the color names from images
        stock_quantity = request.form['stock_quantity']
        regular_price = request.form['regular_price']
        low_stock_threshold = request.form.get('low_stock_threshold', 5)  # Default to 5 if not provided

        product_sizes = request.form.get('product_sizes', '')  # Get selected sizes
        seller_email = session.get('email')

        # Handle multiple image file uploads
        if 'product_images' not in request.files:
            flash('No file part', 'error')
            return redirect(request.url)

        files = request.files.getlist('product_images')
        if not files or all(file.filename == '' for file in files):
            flash('No selected files', 'error')
            return redirect(request.url)

        # Get color names for each image
        image_colors = request.form.getlist('image_colors[]')
        
        if len(files) != len(image_colors):
            flash('Each image must have a color name specified', 'error')
            return redirect(request.url)

        saved_filenames = []
        image_color_mapping = []
        color_variations = []
        
        for i, file in enumerate(files):
            if file and file.filename and allowed_file(file.filename):
                # Generate a unique filename with timestamp and random string
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                random_string = ''.join(random.choices(string.ascii_letters + string.digits, k=6))
                original_filename = secure_filename(file.filename)
                filename = f"{timestamp}_{random_string}_{original_filename}"
        
                # Save the file using the correct path
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                try:
                    file.save(file_path)
                    saved_filenames.append(filename)
                    # Map image to its color
                    color_name = image_colors[i].strip() if i < len(image_colors) else 'Default'
                    image_color_mapping.append(f"{filename}:{color_name}")
                    # Collect unique color names for variations
                    if color_name not in color_variations:
                        color_variations.append(color_name)
                    print(f"File saved successfully at: {file_path} with color: {color_name}")
                except Exception as e:
                    print(f"Error saving file: {str(e)}")
                    flash(f'Error saving file {file.filename}: {str(e)}', 'error')
                    # Clean up already saved files
                    for saved_file in saved_filenames:
                        try:
                            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], saved_file))
                        except:
                            pass
                    return redirect(request.url)
            else:
                flash(f'Invalid file format for {file.filename}. Only jpg, jpeg, png, and gif allowed.', 'error')
                # Clean up already saved files
                for saved_file in saved_filenames:
                    try:
                        os.remove(os.path.join(app.config['UPLOAD_FOLDER'], saved_file))
                    except:
                        pass
                return redirect(request.url)

        if saved_filenames:
            # Store multiple filenames as comma-separated string
            images_string = ','.join(saved_filenames)
            # Store image-color mapping for future use
            image_color_string = ','.join(image_color_mapping)
            # Use color names as variations (comma-separated unique colors)
            variations_string = ', '.join(color_variations)
            
            try:
                db = get_db_connection()
                cursor = db.cursor()
                cursor.execute('''INSERT INTO products 
                        (name, category, description, variations, 
                        price, image, quantity, low_stock_threshold, seller_email, image_colors, sizes)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)''', 
                    (product_name, category, description, variations_string,
                     regular_price, images_string, stock_quantity, low_stock_threshold, seller_email, image_color_string, product_sizes))
                
                # Get the newly inserted product ID
                product_id = cursor.lastrowid
                
                # Create variant_inventory records for each color and size combination
                # Parse variations (colors) and sizes
                variations_list = [v.strip() for v in variations_string.split(',') if v.strip()]
                sizes_list = [s.strip() for s in product_sizes.split(',') if s.strip()]
                
                # Calculate stock per variant (distribute evenly)
                total_variants = len(variations_list) * len(sizes_list)
                stock_per_variant = int(stock_quantity) // total_variants if total_variants > 0 else int(stock_quantity)
                
                # Create variant inventory records
                for color in variations_list:
                    for size in sizes_list:
                        cursor.execute('''INSERT INTO variant_inventory 
                                (product_id, color, size, stock_quantity, low_stock_threshold)
                                VALUES (%s, %s, %s, %s, %s)''',
                            (product_id, color, size, stock_per_variant, low_stock_threshold))
                
                db.commit()
                cursor.close()
                db.close()
                flash(f'Product added successfully with {len(saved_filenames)} images and {total_variants} variants!', 'success')
                return redirect(url_for('products'))

            except mysql.connector.Error as err:
                # If image_colors column doesn't exist, try without it
                if "Unknown column 'image_colors'" in str(err):
                    try:
                        db = get_db_connection()
                        cursor = db.cursor()
                        cursor.execute('''INSERT INTO products 
                                (name, category, description, variations, 
                                price, image, quantity, low_stock_threshold, seller_email, sizes)
                                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)''', 
                            (product_name, category, description, variations_string,
                             regular_price, images_string, stock_quantity, low_stock_threshold, seller_email, product_sizes))
                        
                        # Get the newly inserted product ID
                        product_id = cursor.lastrowid
                        
                        # Create variant_inventory records for each color and size combination
                        # Parse variations (colors) and sizes
                        variations_list = [v.strip() for v in variations_string.split(',') if v.strip()]
                        sizes_list = [s.strip() for s in product_sizes.split(',') if s.strip()]
                        
                        # Calculate stock per variant (distribute evenly)
                        total_variants = len(variations_list) * len(sizes_list)
                        stock_per_variant = int(stock_quantity) // total_variants if total_variants > 0 else int(stock_quantity)
                        
                        # Create variant inventory records
                        for color in variations_list:
                            for size in sizes_list:
                                cursor.execute('''INSERT INTO variant_inventory 
                                        (product_id, color, size, stock_quantity, low_stock_threshold)
                                        VALUES (%s, %s, %s, %s, %s)''',
                                    (product_id, color, size, stock_per_variant, low_stock_threshold))
                        
                        db.commit()
                        cursor.close()
                        db.close()
                        flash(f'Product added successfully with {len(saved_filenames)} images and {total_variants} variants!', 'success')
                        return redirect(url_for('products'))
                    except mysql.connector.Error as err2:
                        flash(f"Error: {err2}", 'error')
                else:
                    flash(f"Error: {err}", 'error')
                
                # Clean up saved files on database error
                for saved_file in saved_filenames:
                    try:
                        os.remove(os.path.join(app.config['UPLOAD_FOLDER'], saved_file))
                    except:
                        pass
                return redirect(request.url)

        flash('No valid images were uploaded.', 'error')
        return redirect(request.url)
    
    # GET request - get seller name for header
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    
    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session.get('email'),))
    seller_data = cursor.fetchone()
    seller_name = "Seller"  # Default fallback
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"
    
    cursor.close()
    connection.close()
    
    return render_template('add_new_product.html', user_name=seller_name, user_email=session.get('email', 'Seller'))

@app.route('/editproduct/<int:product_id>', methods=['GET', 'POST'])
def edit_product(product_id):
    if 'email' not in session:
        return redirect(url_for('home'))

    connection = None
    cursor = None
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        if not connection or not cursor:
            flash('Database connection error', 'error')
            return redirect(url_for('products'))

        if request.method == 'POST':
            try:
                    # Validate required form fields
                    required_fields = ['name', 'category', 'description', 'price', 'quantity']
                    for field in required_fields:
                        if field not in request.form or not request.form[field].strip():
                            flash(f'Missing required field: {field}', 'error')
                            return redirect(url_for('products'))
                
                    name = request.form['name']
                    category = request.form['category']
                    description = request.form['description']
                    price = request.form['price']
                    quantity = request.form['quantity']
                    low_stock_threshold = request.form.get('low_stock_threshold', 5)  # Default to 5 if not provided
                
                    # Get variations and sizes with multiple fallbacks
                    variations = request.form.get('updated_variations') or request.form.get('variations') or ''
                    updated_sizes = request.form.get('updated_sizes') or request.form.get('sizes') or ''
                
                    # Get color option type
                    color_option_type = request.form.get('edit_color_option_type', '')
                
                    print(f"🔍 Form data extraction:")
                    print(f"  - updated_variations from form: '{request.form.get('updated_variations')}'")
                    print(f"  - variations from form: '{request.form.get('variations')}'")
                    print(f"  - final variations: '{variations}'")
                    print(f"  - updated_sizes from form: '{request.form.get('updated_sizes')}'")
                    print(f"  - sizes from form: '{request.form.get('sizes')}'")
                    print(f"  - final updated_sizes: '{updated_sizes}'")
                
                    # Get current image color updates
                    current_image_color_updates = request.form.get('current_image_color_updates', '')
                
                    print(f"🔍 Edit product form data:")
                    print(f"  - name: {name}")
                    print(f"  - category: {category}")
                    print(f"  - variations: {variations}")
                    print(f"  - updated_sizes: '{updated_sizes}' (type: {type(updated_sizes)})")
                    print(f"  - current_image_color_updates: {current_image_color_updates}")
            
                    # Debug: Print all form data related to sizes and variations
                    print(f"🔍 All form data keys: {list(request.form.keys())}")
                    print(f"🔍 Size-related form data:")
                    for key in request.form.keys():
                        if 'size' in key.lower():
                            print(f"  - {key}: '{request.form.get(key)}'")
            
                    print(f"🔍 Variation-related form data:")
                    for key in request.form.keys():
                        if 'variation' in key.lower():
                            print(f"  - {key}: '{request.form.get(key)}'")
            
                    # Show critical form values
                    print(f"🔍 CRITICAL FORM VALUES:")
                    print(f"  - updated_sizes: '{request.form.get('updated_sizes')}'")
                    print(f"  - updated_variations: '{request.form.get('updated_variations')}'")
                    print(f"  - edit_color_option_type: '{request.form.get('edit_color_option_type')}'")
                    print(f"  - current_image_color_updates: '{request.form.get('current_image_color_updates')}'")
                    print(f"  - images_to_remove: '{request.form.get('images_to_remove')}'")
                
                    # Get current product data from database including sizes AND variations
                    cursor.execute("SELECT image, image_colors, sizes, variations FROM products WHERE id = %s", (product_id,))
                    current_product = cursor.fetchone()
                    current_images_string = current_product['image'] if current_product else ''
                    current_image_colors_string = current_product['image_colors'] if current_product else ''
                    current_sizes_in_db = current_product['sizes'] if current_product else ''
                    current_variations_in_db = current_product['variations'] if current_product else ''
                    current_images = [img.strip() for img in current_images_string.split(',') if img.strip()] if current_images_string else []
                
                    print(f"🔍 Current sizes in database: '{current_sizes_in_db}' (type: {type(current_sizes_in_db)})")
                    print(f"🔍 New sizes from form: '{updated_sizes}' (type: {type(updated_sizes)})")
                    print(f"🔍 Current variations in database: '{current_variations_in_db}' (type: {type(current_variations_in_db)})")
                    print(f"🔍 New variations from form: '{variations}' (type: {type(variations)})")
                
                    # CRITICAL FIX: Preserve existing values if new values are empty
                    if not updated_sizes or updated_sizes.strip() == '':
                        updated_sizes = current_sizes_in_db or 'One Size'
                        print(f"🔒 PRESERVING existing sizes: '{updated_sizes}'")
                    else:
                        print(f"✅ Using new sizes from form: '{updated_sizes}'")
                    
                    if not variations or variations.strip() == '':
                        variations = current_variations_in_db or 'Standard'
                        print(f"🔒 PRESERVING existing variations: '{variations}'")
                    else:
                        print(f"✅ Using new variations from form: '{variations}'")
                
                    # Check if sizes column exists and its type
                    cursor.execute("DESCRIBE products")
                    table_structure = cursor.fetchall()
                    sizes_column_info = None
                    for column in table_structure:
                        if column['Field'] == 'sizes':
                            sizes_column_info = column
                            break
                    
                    if sizes_column_info:
                        print(f"🔍 Sizes column info: {sizes_column_info}")
                    else:
                        print(f"❌ ERROR - 'sizes' column not found in products table!")
                        print(f"🔍 Available columns: {[col['Field'] for col in table_structure]}")
                    
                    # Get images to remove from form
                    images_to_remove = request.form.get('images_to_remove', '')
                    images_to_remove_list = [img.strip() for img in images_to_remove.split(',') if img.strip()] if images_to_remove else []
                    
                    # Start with base update query - we'll build this dynamically
                    base_columns = ['name', 'category', 'description', 'variations', 'price', 'quantity', 'low_stock_threshold', 'sizes']
                    base_values = [name, category, description, variations, price, quantity, low_stock_threshold, updated_sizes]
                    
                    print(f"🔍 Base update values:")
                    for i, (col, val) in enumerate(zip(base_columns, base_values)):
                        print(f"  {i}: {col} = '{val}'")

                    # Handle image management
                    final_images = []
                    final_image_colors = []
            
                    # Parse current image color updates
                    current_color_updates = {}
                    if current_image_color_updates:
                        for mapping in current_image_color_updates.split(','):
                            if ':' in mapping:
                                img_name, color_name = mapping.split(':', 1)
                                current_color_updates[img_name.strip()] = color_name.strip()
            
                    # Keep existing images that are not marked for removal
                    for img in current_images:
                        if img not in images_to_remove_list:
                            final_images.append(img)
                            # Use updated color if available, otherwise try to preserve existing color
                            if img in current_color_updates:
                                final_image_colors.append(f"{img}:{current_color_updates[img]}")
                            else:
                                # Try to find existing color mapping
                                existing_color = 'Unknown Color'
                                if current_image_colors_string:
                                    for color_mapping in current_image_colors_string.split(','):
                                        if ':' in color_mapping:
                                            existing_img, existing_color_name = color_mapping.split(':', 1)
                                            if existing_img.strip() == img:
                                                existing_color = existing_color_name.strip()
                                                break
                                final_image_colors.append(f"{img}:{existing_color}")
            
                    # Delete images marked for removal from filesystem
                    for img_to_remove in images_to_remove_list:
                        if img_to_remove in current_images:
                            img_path = os.path.join(app.config['UPLOAD_FOLDER'], img_to_remove)
                            if os.path.exists(img_path):
                                try:
                                    os.remove(img_path)
                                    print(f"Deleted image: {img_path}")
                                except Exception as e:
                                    print(f"Error deleting image {img_path}: {str(e)}")

                    # Handle new image uploads if provided
                    if 'image' in request.files:
                        files = request.files.getlist('image')
                    # Filter out empty files
                    files = [f for f in files if f.filename != '']
                
                    if files:
                        # Get color names for new images
                        new_image_colors = request.form.getlist('edit_image_colors[]')
                    
                        if len(files) != len(new_image_colors):
                            flash('Each new image must have a color name specified', 'error')
                            return redirect(url_for('edit_product', product_id=product_id))
                    
                        saved_filenames = []
                    
                        for i, file in enumerate(files):
                            if file and allowed_file(file.filename):
                                # Generate unique filename
                                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                                random_string = ''.join(random.choices(string.ascii_letters + string.digits, k=6))
                                original_filename = secure_filename(file.filename)
                                filename = f"{timestamp}_{random_string}_{original_filename}"
                            
                                # Save new image
                                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                                try:
                                    file.save(file_path)
                                    saved_filenames.append(filename)
                                
                                    # Add color mapping for new image
                                    color_name = new_image_colors[i].strip() if i < len(new_image_colors) else 'Default'
                                    final_image_colors.append(f"{filename}:{color_name}")
                                
                                    print(f"Saved new image: {filename} with color: {color_name}")
                                except Exception as e:
                                    flash(f'Error saving file {file.filename}: {str(e)}', 'error')
                                    # Clean up already saved files
                                    for saved_file in saved_filenames:
                                        try:
                                            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], saved_file))
                                        except:
                                            pass
                                    return redirect(url_for('edit_product', product_id=product_id))
                            else:
                                flash(f'Invalid file type for {file.filename}. Please upload image files only.', 'error')
                                # Clean up already saved files
                                for saved_file in saved_filenames:
                                    try:
                                        os.remove(os.path.join(app.config['UPLOAD_FOLDER'], saved_file))
                                    except:
                                        pass
                                return redirect(url_for('edit_product', product_id=product_id))
                    
                        # Add new images to final list
                        final_images.extend(saved_filenames)

                    # CRITICAL: Auto-sync variations with image_colors based on color option
                    print(f"🔍 Color option type: '{color_option_type}'")
            
                    if color_option_type == 'no_colors':
                        # No color variations - all should be "Standard"
                        variations = 'Standard'
                        print(f"🔄 AUTO-SYNC: No colors option - set variations to: '{variations}'")
                    elif final_image_colors:
                        # Has color variations - extract unique color names from image_colors
                        auto_variations = []
                        for color_mapping in final_image_colors:
                            if ':' in color_mapping:
                                _, color_name = color_mapping.split(':', 1)
                                color_name = color_name.strip()
                                if color_name and color_name not in auto_variations:
                                    auto_variations.append(color_name)
                
                    # Update variations to match image colors
                    if auto_variations:
                        variations = ', '.join(auto_variations)
                        print(f"🔄 AUTO-SYNC: Updated variations to match image colors: '{variations}'")
                    else:
                        # If no valid colors found, use Standard
                        variations = 'Standard'
                        print(f"🔄 AUTO-SYNC: No valid colors found, set variations to: '{variations}'")
                    
                    if not final_images:
                        # If no images at all, set to Standard
                        variations = 'Standard'
                        print(f"🔄 AUTO-SYNC: No images, set variations to: '{variations}'")

                    # Build the complete update query and parameters
                    all_columns = base_columns.copy()
                    all_values = base_values.copy()
            
                    # Update variations in the base values (index 3)
                    all_values[3] = variations
            
                    # Add image columns if there are image changes
                    if final_images or images_to_remove_list or current_image_color_updates:
                        images_string = ','.join(final_images) if final_images else ''
                        image_colors_string = ','.join(final_image_colors) if final_image_colors else ''
                        all_columns.extend(['image', 'image_colors'])
                        all_values.extend([images_string, image_colors_string])
                        print(f"Final images string: {images_string}")
                        print(f"Final image colors string: {image_colors_string}")
                    print(f"🔄 SYNC: Variations automatically updated to: '{variations}'")
            
                    # Build the SET clause
                    set_clause = ', '.join([f"{col}=%s" for col in all_columns])
                    update_query = f"UPDATE products SET {set_clause}"
                    params = all_values

                    # Complete the update query
                    update_query += " WHERE id = %s AND seller_email = %s"
                    params.extend([product_id, session['email']])

                    # CRITICAL SAFETY CHECK: Find correct indices for variations and sizes
                    variations_index = all_columns.index('variations')
                    sizes_index = all_columns.index('sizes')
            
                    print(f"🔍 Column indices: variations={variations_index}, sizes={sizes_index}")
            
                    # Ensure variations and sizes are never empty
                    if not params[variations_index] or params[variations_index].strip() == '':
                        print(f"🚨 CRITICAL: Variations parameter is empty! Using current DB value: '{current_variations_in_db}'")
                        params[variations_index] = current_variations_in_db or 'Standard'
            
                    if not params[sizes_index] or params[sizes_index].strip() == '':
                        print(f"🚨 CRITICAL: Sizes parameter is empty! Using current DB value: '{current_sizes_in_db}'")
                        params[sizes_index] = current_sizes_in_db or 'One Size'

                    # Debug: Print final query and parameters
                    print(f"🔍 Final update query: {update_query}")
                    print(f"🔍 All columns: {all_columns}")
                    print(f"🔍 Parameters: {params}")
                    print(f"🔍 Variations parameter (index {variations_index}): '{params[variations_index]}' (type: {type(params[variations_index])})")
                    print(f"🔍 Sizes parameter (index {sizes_index}): '{params[sizes_index]}' (type: {type(params[sizes_index])})")
            
                    # Additional verification for sizes
                    if params[sizes_index] != updated_sizes and updated_sizes:
                        print(f"⚠️ WARNING: Sizes parameter was modified!")
                        print(f"  Original updated_sizes: '{updated_sizes}'")
                        print(f"  Final params[{sizes_index}]: '{params[sizes_index]}'")
                    else:
                        print(f"✅ Sizes parameter correct: '{params[sizes_index]}'")

                    # CRITICAL DEBUG: Log the exact SQL being executed
                    print(f"🔍 EXECUTING SQL UPDATE:")
                    print(f"  Query: {update_query}")
                    print(f"  Params: {params}")
                    print(f"  Sizes value being saved: '{params[sizes_index]}'")
                    print(f"  Variations value being saved: '{params[variations_index]}'")

                    # Execute update
                    cursor.execute(update_query, params)
                    
                    # Check if any rows were affected
                    rows_affected = cursor.rowcount
                    print(f"🔍 Rows affected by update: {rows_affected}")
                    
                    if rows_affected == 0:
                        print(f"⚠️ WARNING: No rows were updated! Check WHERE clause conditions.")
                        print(f"  Product ID: {product_id}")
                        print(f"  Seller email: {session['email']}")
                    
                    connection.commit()
            
                    print(f"✅ Database update completed successfully for product {product_id}")
                    
                    # Check and notify for stock levels after product update
                    try:
                        new_quantity = int(quantity)
                        threshold = int(low_stock_threshold) if low_stock_threshold else 5
                        
                        # Send notifications if stock is low or out
                        check_and_notify_stock_levels(
                            product_id=product_id,
                            seller_email=session['email'],
                            new_quantity=new_quantity,
                            threshold=threshold,
                            product_name=name,
                            variant_info=None
                        )
                    except Exception as notify_error:
                        print(f"⚠️ Error sending stock notifications: {notify_error}")
                        # Don't fail the update if notification fails
            
                    # Verify the update by reading back sizes AND variations from database
                    cursor.execute("SELECT sizes, variations FROM products WHERE id = %s", (product_id,))
                    verification_result = cursor.fetchone()
                    if verification_result:
                        saved_sizes = verification_result['sizes']
                        saved_variations = verification_result['variations']
                
                        print(f"🔍 VERIFICATION - Sizes saved to database: '{saved_sizes}' (type: {type(saved_sizes)})")
                        print(f"🔍 VERIFICATION - Variations saved to database: '{saved_variations}' (type: {type(saved_variations)})")
                
                        # Check sizes using correct index
                        expected_sizes = params[sizes_index]
                        if saved_sizes != expected_sizes:
                            print(f"⚠️ WARNING - Sizes mismatch!")
                            print(f"  Expected: '{expected_sizes}'")
                            print(f"  Actual: '{saved_sizes}'")
                        else:
                            print(f"✅ VERIFICATION - Sizes saved correctly!")
                
                        # Check variations using correct index
                        expected_variations = params[variations_index]
                        if saved_variations != expected_variations:
                            print(f"⚠️ WARNING - Variations mismatch!")
                            print(f"  Expected: '{expected_variations}'")
                            print(f"  Actual: '{saved_variations}'")
                        else:
                            print(f"✅ VERIFICATION - Variations saved correctly!")
                    else:
                        print(f"❌ VERIFICATION - Could not retrieve product after update")

                    # Additional check - let's see what all columns were updated
                    cursor.execute("SELECT name, category, variations, sizes, price, quantity, image_colors FROM products WHERE id = %s", (product_id,))
                    final_product = cursor.fetchone()
                    if final_product:
                        print(f"🔍 FINAL PRODUCT STATE:")
                        for key, value in final_product.items():
                            print(f"  - {key}: '{value}'")
                
                        # Show the sync between image_colors and variations
                        if final_product['image_colors'] and final_product['variations']:
                            print(f"🔄 SYNC CHECK:")
                            print(f"  - image_colors: '{final_product['image_colors']}'")
                            print(f"  - variations: '{final_product['variations']}'")
                        
                            # Extract colors from image_colors
                            image_color_names = []
                            if final_product['image_colors']:
                                for mapping in final_product['image_colors'].split(','):
                                    if ':' in mapping:
                                        _, color_name = mapping.split(':', 1)
                                        color_name = color_name.strip()
                                        if color_name and color_name not in image_color_names:
                                            image_color_names.append(color_name)
                        
                            variation_names = [v.strip() for v in final_product['variations'].split(',') if v.strip()]
                        
                            if set(image_color_names) == set(variation_names):
                                print(f"  ✅ SYNC SUCCESS: image_colors and variations match!")
                            else:
                                print(f"  ⚠️ SYNC MISMATCH:")
                                print(f"    Colors from images: {image_color_names}")
                                print(f"    Variations: {variation_names}")

                    # Update variant_inventory table to reflect stock quantity changes
                    try:
                        print(f"🔄 Updating variant_inventory for product {product_id}...")
                        
                        # Parse variations and sizes
                        variations_list = [v.strip() for v in variations.split(',') if v.strip()]
                        sizes_list = [s.strip() for s in updated_sizes.split(',') if s.strip()]
                        
                        # Calculate stock per variant (distribute evenly)
                        total_variants = len(variations_list) * len(sizes_list)
                        stock_per_variant = int(quantity) // total_variants if total_variants > 0 else int(quantity)
                        
                        print(f"  - Total variants: {total_variants}")
                        print(f"  - Stock per variant: {stock_per_variant}")
                        print(f"  - Variations: {variations_list}")
                        print(f"  - Sizes: {sizes_list}")
                        
                        # Update or create variant inventory records
                        for color in variations_list:
                            for size in sizes_list:
                                # Check if variant exists
                                cursor.execute("""
                                    SELECT id FROM variant_inventory
                                    WHERE product_id = %s AND color = %s AND size = %s
                                """, (product_id, color, size))
                                
                                existing = cursor.fetchone()
                                
                                if existing:
                                    # Update existing variant
                                    cursor.execute("""
                                        UPDATE variant_inventory
                                        SET stock_quantity = %s, updated_at = NOW()
                                        WHERE product_id = %s AND color = %s AND size = %s
                                    """, (stock_per_variant, product_id, color, size))
                                    print(f"  ✅ Updated variant: {color} - {size} = {stock_per_variant}")
                                else:
                                    # Create new variant
                                    cursor.execute("""
                                        INSERT INTO variant_inventory 
                                        (product_id, color, size, stock_quantity, low_stock_threshold)
                                        VALUES (%s, %s, %s, %s, %s)
                                    """, (product_id, color, size, stock_per_variant, low_stock_threshold))
                                    print(f"  ✅ Created variant: {color} - {size} = {stock_per_variant}")
                        
                        connection.commit()
                        print(f"✅ Variant inventory updated successfully for product {product_id}")
                        
                    except Exception as variant_error:
                        print(f"⚠️ Error updating variant inventory: {variant_error}")
                        # Don't fail the product update if variant update fails
                        import traceback
                        traceback.print_exc()

                    flash('Product updated successfully!', 'success')
                    return redirect(url_for('products'))

            except Exception as e:
                if connection:
                    connection.rollback()
                flash(f'Error updating product: {str(e)}', 'error')
                print(f"Error in edit_product: {str(e)}")
                return redirect(url_for('products'))

    except Exception as e:
        flash(f'Database connection error: {str(e)}', 'error')
        return redirect(url_for('products'))

    # GET request - redirect to products page (editing is done via modal)
    try:
        cursor.execute("""
            SELECT * FROM products 
            WHERE id = %s AND seller_email = %s
        """, (product_id, session['email']))
        product = cursor.fetchone()

        if product:
            # Redirect to products page where the edit modal can be opened
            flash(f'Edit product "{product["name"]}" using the edit button on the products page.', 'info')
            return redirect(url_for('products'))
        else:
            flash('Product not found or you do not have permission to edit it.', 'error')
            return redirect(url_for('products'))

    except Exception as e:
        flash(f'Error loading product: {str(e)}', 'error')
        return redirect(url_for('products'))

    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/debug_form_data/<int:product_id>', methods=['POST'])
def debug_form_data(product_id):
    """Debug endpoint to see what form data is being received"""
    if 'email' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    # Log all form data received
    print(f"🔍 DEBUG FORM DATA for product {product_id}:")
    print(f"  - All form keys: {list(request.form.keys())}")
    
    form_data = {}
    for key in request.form.keys():
        value = request.form.get(key)
        form_data[key] = value
        print(f"  - {key}: '{value}'")
    
    # Check specifically for sizes and variations
    updated_sizes = request.form.get('updated_sizes')
    updated_variations = request.form.get('updated_variations')
    
    print(f"🔍 CRITICAL FIELDS:")
    print(f"  - updated_sizes: '{updated_sizes}' (type: {type(updated_sizes)})")
    print(f"  - updated_variations: '{updated_variations}' (type: {type(updated_variations)})")
    
    return jsonify({
        'success': True,
        'product_id': product_id,
        'form_data': form_data,
        'updated_sizes': updated_sizes,
        'updated_variations': updated_variations,
        'sizes_received': bool(updated_sizes),
        'variations_received': bool(updated_variations)
    })

@app.route('/test_sizes_update/<int:product_id>', methods=['POST'])
def test_sizes_update(product_id):
    """Test endpoint to debug sizes update"""
    if 'email' not in session:
        return jsonify({'error': 'Not logged in'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get current values first
        cursor.execute("SELECT sizes, variations FROM products WHERE id = %s AND seller_email = %s", (product_id, session['email']))
        current_product = cursor.fetchone()
        
        if not current_product:
            return jsonify({'error': 'Product not found or access denied'}), 404
        
        # Get the test data from request
        test_sizes = request.form.get('test_sizes', 'Test Size 1, Test Size 2')
        test_variations = request.form.get('test_variations', 'Red, Blue, Green')
        
        print(f"🧪 TEST SIZES & VARIATIONS UPDATE:")
        print(f"  - Product ID: {product_id}")
        print(f"  - Current sizes: '{current_product['sizes']}'")
        print(f"  - Current variations: '{current_product['variations']}'")
        print(f"  - Test sizes: '{test_sizes}'")
        print(f"  - Test variations: '{test_variations}'")
        print(f"  - Seller email: {session['email']}")
        
        # Update both sizes and variations
        update_query = "UPDATE products SET sizes = %s, variations = %s WHERE id = %s AND seller_email = %s"
        params = [test_sizes, test_variations, product_id, session['email']]
        
        print(f"  - Query: {update_query}")
        print(f"  - Params: {params}")
        
        cursor.execute(update_query, params)
        affected_rows = cursor.rowcount
        connection.commit()
        
        print(f"  - Affected rows: {affected_rows}")
        
        # Verify the update
        cursor.execute("SELECT sizes, variations FROM products WHERE id = %s", (product_id,))
        result = cursor.fetchone()
        
        if result:
            saved_sizes = result['sizes']
            saved_variations = result['variations']
            print(f"  - Saved sizes: '{saved_sizes}'")
            print(f"  - Saved variations: '{saved_variations}'")
            
            cursor.close()
            connection.close()
            
            return jsonify({
                'success': True,
                'affected_rows': affected_rows,
                'before': {
                    'sizes': current_product['sizes'],
                    'variations': current_product['variations']
                },
                'test_values': {
                    'sizes': test_sizes,
                    'variations': test_variations
                },
                'after': {
                    'sizes': saved_sizes,
                    'variations': saved_variations
                },
                'sizes_match': saved_sizes == test_sizes,
                'variations_match': saved_variations == test_variations
            })
        else:
            cursor.close()
            connection.close()
            return jsonify({'error': 'Could not verify update'}), 500
            
    except Exception as e:
        print(f"❌ Test update error: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/products', methods=['GET'])
def products():
    if 'email' not in session:
        return redirect(url_for('home'))
        
    user_email = session['email']
    search_query = request.args.get('search', '').strip()
    selected_category = request.args.get('category', '').strip()
    selected_status = request.args.get('status', '').strip()
    sort_by = request.args.get('sort_by', 'newest').strip()
    page = request.args.get('page', 1, type=int)
    per_page = 12  # 12 products per page
    offset = (page - 1) * per_page

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    seller_data = cursor.fetchone()
    seller_name = "Seller"  # Default fallback
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"
    
    print(f"DEBUG - Products page: email={session['email']}, seller_data={seller_data}, seller_name={seller_name}")

    # Get all distinct categories for the dropdown
    cursor.execute("SELECT DISTINCT category FROM products")
    categories = [row['category'] for row in cursor.fetchall()]

    # Build the base WHERE clause with table aliases
    base_where = "WHERE p.seller_email = %s"
    params = [user_email]
    
    # Add search and category filters
    if search_query and selected_category:
        base_where += " AND (p.name LIKE %s OR p.category LIKE %s) AND p.category = %s"
        params.extend([f"%{search_query}%", f"%{search_query}%", selected_category])
    elif search_query:
        base_where += " AND (p.name LIKE %s OR p.category LIKE %s)"
        params.extend([f"%{search_query}%", f"%{search_query}%"])
    elif selected_category:
        base_where += " AND p.category = %s"
        params.append(selected_category)
    
    # Add status filter
    if selected_status:
        if selected_status == 'active':
            base_where += " AND p.is_active = 1 AND p.flagged_at IS NULL"
        elif selected_status == 'inactive':
            base_where += " AND p.is_active = 0"
        elif selected_status == 'flagged':
            base_where += " AND p.flagged_at IS NOT NULL"
        elif selected_status == 'out_of_stock':
            base_where += " AND CAST(p.quantity AS UNSIGNED) = 0"
        elif selected_status == 'low_stock':
            base_where += " AND CAST(p.quantity AS UNSIGNED) > 0 AND CAST(p.quantity AS UNSIGNED) <= COALESCE(p.low_stock_threshold, 5)"

    # Get total count for pagination
    count_query = f"SELECT COUNT(*) as total FROM products p {base_where}"
    cursor.execute(count_query, params)
    total_products = cursor.fetchone()['total']
    
    # Calculate total pages
    total_pages = (total_products + per_page - 1) // per_page

    # Determine ORDER BY clause based on sort_by parameter
    order_by_clause = "ORDER BY p.id DESC"  # Default: newest first
    
    if sort_by == 'oldest':
        order_by_clause = "ORDER BY p.id ASC"
    elif sort_by == 'price_low':
        order_by_clause = "ORDER BY CAST(p.price AS DECIMAL(10,2)) ASC"
    elif sort_by == 'price_high':
        order_by_clause = "ORDER BY CAST(p.price AS DECIMAL(10,2)) DESC"
    elif sort_by == 'name_asc':
        order_by_clause = "ORDER BY p.name ASC"
    elif sort_by == 'name_desc':
        order_by_clause = "ORDER BY p.name DESC"
    elif sort_by == 'stock_high':
        order_by_clause = "ORDER BY CAST(p.quantity AS UNSIGNED) DESC"
    elif sort_by == 'stock_low':
        order_by_clause = "ORDER BY CAST(p.quantity AS UNSIGNED) ASC"
    elif sort_by == 'sold_high':
        order_by_clause = "ORDER BY p.sold DESC"
    elif sort_by == 'rating_high':
        order_by_clause = "ORDER BY calculated_rating DESC, review_count DESC"
    
    print(f"🔍 Sort Debug: sort_by='{sort_by}', order_by_clause='{order_by_clause}'")
    
    # Get paginated products with real-time ratings from reviews
    products_query = f"""
        SELECT p.id, p.name, p.category, p.description, p.variations, p.price, p.image, 
               p.quantity, p.low_stock_threshold, p.seller_email, p.sold, p.rating, p.image_colors, p.sizes,
               p.flagged_at, p.flag_reason, p.flagged_by, p.is_active,
               COALESCE(AVG(r.rating), 0) as calculated_rating,
               COUNT(r.rating) as review_count
        FROM products p
        LEFT JOIN reviews r ON p.id = r.product_id
        {base_where}
        GROUP BY p.id, p.name, p.category, p.description, p.variations, 
                 p.price, p.image, p.quantity, p.low_stock_threshold, p.seller_email, p.sold, p.rating, 
                 p.image_colors, p.sizes, p.flagged_at, p.flag_reason, p.flagged_by, p.is_active
        {order_by_clause}
        LIMIT %s OFFSET %s
    """
    # Debug: Check if reviews table has data
    cursor.execute("SELECT COUNT(*) as review_count FROM reviews")
    total_reviews = cursor.fetchone()['review_count']
    print(f"🔍 Total reviews in database: {total_reviews}")
    
    # Note: prod_id column has been removed from products table
    # Reviews now use product_id to reference products.id directly
    
    if total_reviews > 0:
        cursor.execute("SELECT product_id, rating, customer_email FROM reviews LIMIT 5")
        sample_reviews = cursor.fetchall()
        print("📝 Sample reviews:")
        for review in sample_reviews:
            print(f"   - product_id: '{review['product_id']}' (type: {type(review['product_id'])}), rating: {review['rating']}, customer: {review['customer_email']}")
    
    # Debug: Check sample products
    cursor.execute(f"SELECT id, name FROM products p {base_where} LIMIT 3", params)
    sample_products = cursor.fetchall()
    print("📦 Sample products:")
    for product in sample_products:
        print(f"   - id: '{product['id']}' (type: {type(product['id'])}), name: {product['name']}")
    
    # Debug: Test JOIN manually
    if total_reviews > 0 and sample_products:
        test_product_id = sample_products[0]['id']
        cursor.execute("""
            SELECT p.name, p.id as p_id, r.product_id as r_product_id, r.rating
            FROM products p 
            LEFT JOIN reviews r ON p.id = r.product_id 
            WHERE p.id = %s
        """, (test_product_id,))
        join_test = cursor.fetchall()
        print(f"🔗 JOIN test for product_id '{test_product_id}':")
        for result in join_test:
            print(f"   - Product: {result['name']}, p.id: '{result['p_id']}', r.product_id: '{result['r_product_id']}', rating: {result['rating']}")
    
    # Debug: Simple aggregation test
    if total_reviews > 0:
        cursor.execute("""
            SELECT p.id, p.name, AVG(r.rating) as avg_rating, COUNT(r.rating) as count_rating
            FROM products p 
            LEFT JOIN reviews r ON p.id = r.product_id 
            WHERE p.seller_email = %s
            GROUP BY p.id, p.name
            HAVING COUNT(r.rating) > 0
            LIMIT 3
        """, (user_email,))
        agg_test = cursor.fetchall()
        print(f"📊 Aggregation test (products with reviews):")
        for result in agg_test:
            print(f"   - Product: {result['name']}, id: '{result['id']}', avg_rating: {result['avg_rating']}, count: {result['count_rating']}")
    
    # Debug: Check product_id matching
    cursor.execute("SELECT DISTINCT product_id FROM reviews LIMIT 5")
    review_product_ids = [row['product_id'] for row in cursor.fetchall()]
    
    cursor.execute(f"SELECT DISTINCT id FROM products p {base_where} LIMIT 5", params)
    product_ids = [row['id'] for row in cursor.fetchall()]
    
    print(f"🔍 product_id comparison:")
    print(f"   Reviews product_ids: {review_product_ids}")
    print(f"   Products ids: {product_ids}")
    print(f"   Matching ids: {set(review_product_ids) & set(product_ids)}")
    
    cursor.execute(products_query, params + [per_page, offset])
    products = cursor.fetchall()
    
    # Debug: Check the raw query results
    print(f"📊 Products query executed. Found {len(products)} products")
    
    # Debug: Show first 3 products to verify sorting
    if products and len(products) > 0:
        print(f"🔍 First 3 products (verifying sort by '{sort_by}'):")
        for i, p in enumerate(products[:3]):
            print(f"   {i+1}. {p['name']} - Price: ₱{p['price']}, Stock: {p['quantity']}, Sold: {p['sold']}, Rating: {p.get('calculated_rating', 0)}")
    
    # Update the rating field with calculated rating for display
    for product in products:
        print(f"🔍 Product Debug: {product['name']}")
        print(f"   - Product ID: {product['id']}")
        print(f"   - Calculated Rating: {product['calculated_rating']}")
        print(f"   - Review Count: {product['review_count']}")
        print(f"   - Original Rating: {product['rating']}")
        
        if product['calculated_rating'] and float(product['calculated_rating']) > 0:
            product['rating'] = round(float(product['calculated_rating']), 1)
            print(f"   ✅ Updated rating to: {product['rating']}")
        else:
            product['rating'] = None
            print(f"   ❌ No reviews found, rating set to None")
        print("   ---")
    
    # Debug print to check image paths
    for product in products:
        print(f"Product: {product['name']}, Image: {product['image']}")
    
    cursor.close()
    connection.close()

    return render_template('products.html', 
                         products=products, 
                         categories=categories, 
                         selected_category=selected_category,
                         selected_status=selected_status,
                         sort_by=sort_by,
                         page=page,
                         total_pages=total_pages,
                         total_products=total_products,
                         per_page=per_page,
                         user_name=seller_name,
                         user_email=session.get('email', 'Seller'))

# Variant Inventory Routes
@app.route('/variant_inventory')
def variant_inventory():
    """Variant inventory management page for sellers"""
    if 'email' not in session or session.get('user_type') != 'Seller':
        flash('Please log in as a seller to access this page', 'error')
        return redirect(url_for('login'))
    
    user_name = f"{session.get('first_name', '')} {session.get('last_name', '')}".strip()
    return render_template('variant_inventory.html', user_name=user_name, user_email=session.get('email', 'Seller'))


@app.route('/api/product/<int:product_id>/variant-stock')
def get_product_variant_stock(product_id):
    """Get variant stock for a specific product (public endpoint for buyers)"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get variant stock for this product
        cursor.execute("""
            SELECT color, size, stock_quantity
            FROM variant_inventory
            WHERE product_id = %s
        """, (product_id,))
        
        variants = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'variants': variants})
        
    except Exception as e:
        print(f"❌ Error fetching variant stock: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/seller/products-with-variants')
def get_products_with_variants():
    """Get all products with their variants for the logged-in seller"""
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    if not seller_email or user_type != 'Seller':
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get all products for this seller
        cursor.execute("""
            SELECT id, name, category, image, variations, sizes, quantity, low_stock_threshold
            FROM products 
            WHERE seller_email = %s AND is_active = 1
            ORDER BY id DESC
        """, (seller_email,))
        
        products = cursor.fetchall()
        
        # Process each product
        result_products = []
        for product in products:
            # Parse images
            images = product['image'].split(',') if product['image'] else []
            
            # Parse colors from variations
            colors = [c.strip() for c in product['variations'].split(',')] if product['variations'] else []
            
            # Parse sizes
            sizes = [s.strip() for s in product['sizes'].split(',')] if product['sizes'] else []
            
            # Get existing variants from database
            cursor.execute("""
                SELECT color, size, stock_quantity, low_stock_threshold
                FROM variant_inventory
                WHERE product_id = %s
            """, (product['id'],))
            
            variants = cursor.fetchall()
            
            # Calculate total quantity from variants
            total_quantity = sum(v['stock_quantity'] for v in variants) if variants else product['quantity']
            
            # Get low stock threshold (default to 5 if not set)
            low_stock_threshold = product.get('low_stock_threshold') or 5
            
            result_products.append({
                'id': product['id'],
                'name': product['name'],
                'category': product['category'],
                'images': images,
                'colors': colors,
                'sizes': sizes,
                'total_quantity': total_quantity,
                'low_stock_threshold': low_stock_threshold,
                'variants': variants
            })
        
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'products': result_products})
        
    except Exception as e:
        print(f"❌ Error fetching products with variants: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/seller/update-variants', methods=['POST'])
def update_variants():
    """Update variant stock quantities"""
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    if not seller_email or user_type != 'Seller':
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    try:
        data = request.get_json()
        product_id = data.get('product_id')
        variants = data.get('variants', [])
        
        if not product_id or not variants:
            return jsonify({'success': False, 'error': 'Missing required data'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Verify product belongs to this seller
        cursor.execute("""
            SELECT id FROM products 
            WHERE id = %s AND seller_email = %s
        """, (product_id, seller_email))
        
        if not cursor.fetchone():
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Product not found or unauthorized'}), 404
        
        # Get product name for notifications
        cursor.execute("SELECT name FROM products WHERE id = %s", (product_id,))
        product_result = cursor.fetchone()
        product_name = product_result['name'] if product_result else 'Unknown Product'
        
        # Update or insert variants
        total_stock = 0
        for variant in variants:
            color = variant.get('color')
            size = variant.get('size')
            stock_quantity = variant.get('stock_quantity', 0)
            
            total_stock += stock_quantity
            
            # Check if variant exists
            cursor.execute("""
                SELECT id, low_stock_threshold FROM variant_inventory
                WHERE product_id = %s AND color = %s AND size = %s
            """, (product_id, color, size))
            
            existing = cursor.fetchone()
            variant_threshold = int(existing['low_stock_threshold']) if existing and existing.get('low_stock_threshold') else 5
            
            if existing:
                # Update existing variant
                cursor.execute("""
                    UPDATE variant_inventory
                    SET stock_quantity = %s, updated_at = NOW()
                    WHERE product_id = %s AND color = %s AND size = %s
                """, (stock_quantity, product_id, color, size))
            else:
                # Insert new variant
                cursor.execute("""
                    INSERT INTO variant_inventory 
                    (product_id, color, size, stock_quantity, low_stock_threshold)
                    VALUES (%s, %s, %s, %s, 5)
                """, (product_id, color, size, stock_quantity))
            
            # Check and notify for variant stock levels
            try:
                check_and_notify_stock_levels(
                    product_id=product_id,
                    seller_email=seller_email,
                    new_quantity=stock_quantity,
                    threshold=variant_threshold,
                    product_name=product_name,
                    variant_info={'color': color, 'size': size}
                )
            except Exception as notify_error:
                print(f"⚠️ Error sending variant stock notifications: {notify_error}")
                # Don't fail the update if notification fails
        
        # Update total product quantity
        cursor.execute("""
            UPDATE products
            SET quantity = %s
            WHERE id = %s
        """, (total_stock, product_id))
        
        # Check and notify for total product stock levels
        try:
            cursor.execute("SELECT low_stock_threshold FROM products WHERE id = %s", (product_id,))
            threshold_result = cursor.fetchone()
            product_threshold = int(threshold_result['low_stock_threshold']) if threshold_result and threshold_result.get('low_stock_threshold') else 5
            
            check_and_notify_stock_levels(
                product_id=product_id,
                seller_email=seller_email,
                new_quantity=total_stock,
                threshold=product_threshold,
                product_name=product_name,
                variant_info=None
            )
        except Exception as notify_error:
            print(f"⚠️ Error sending product stock notifications: {notify_error}")
            # Don't fail the update if notification fails
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'message': 'Variants updated successfully'})
        
    except Exception as e:
        print(f"❌ Error updating variants: {str(e)}")
        if connection:
            connection.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500



@app.route('/view_shop/<seller_email>')
def view_shop(seller_email):
    if 'email' not in session:
        return redirect(url_for('home'))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    
    # Get seller information
    cursor.execute("SELECT * FROM users WHERE email = %s", (seller_email,))
    seller = cursor.fetchone()
    
    if not seller:
        cursor.close()
        connection.close()
        flash('Seller not found', 'error')
        return redirect(url_for('homepage'))

    # Get seller's products with real-time ratings from reviews (including out of stock)
    cursor.execute("""
        SELECT p.id, p.name, p.category, p.description, p.price, p.image, 
               p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes,
               COUNT(DISTINCT o.id) as total_orders,
               COALESCE(AVG(r.rating), 0) as calculated_rating,
               COUNT(r.rating) as review_count
        FROM products p 
        LEFT JOIN orders o ON p.id = o.product_id 
        LEFT JOIN reviews r ON p.id = r.product_id
        WHERE p.seller_email = %s
        GROUP BY p.id, p.name, p.category, p.description, p.price, p.image, 
                 p.quantity, p.sold, p.rating, p.seller_email, p.variations, p.sizes
        ORDER BY p.sold DESC, COALESCE(AVG(r.rating), 0) DESC, p.id DESC
    """, (seller_email,))
    products = cursor.fetchall()
    
    # Update the rating field with calculated rating and check for promotions
    for product in products:
        if product['calculated_rating'] and float(product['calculated_rating']) > 0:
            product['rating'] = round(float(product['calculated_rating']), 1)
        else:
            product['rating'] = None
        
        # Check for active promotions for this product
        active_promotion = get_active_promotions_for_product(
            product['id'], 
            product['seller_email'], 
            product['category']
        )
        
        if active_promotion:
            # Calculate promotional price
            original_price = float(product['price'])
            promotional_price, discount_amount = calculate_promotional_price(original_price, active_promotion)
            
            product['has_promotion'] = True
            product['promotional_price'] = promotional_price
            product['discount_amount'] = discount_amount
            product['promotion_type'] = active_promotion.get('type', 'percentage')
            product['promotion_code'] = active_promotion.get('code', '')
            
            # Get the discount value from promotion
            discount_value = active_promotion.get('discount_value', 0)
            if discount_value:
                product['promotion_discount'] = float(discount_value)
            else:
                product['promotion_discount'] = 0
            
            # Calculate discount percentage for display
            if original_price > 0:
                product['discount_percentage'] = round((discount_amount / original_price) * 100, 0)
            else:
                product['discount_percentage'] = 0
        else:
            product['has_promotion'] = False
            product['discount_percentage'] = 0
            product['promotional_price'] = product['price']
            product['discount_amount'] = 0
            product['promotion_type'] = None
            product['promotion_discount'] = 0
    
    # Debug: Print first product to verify image field is present
    if products:
        print(f"DEBUG: First product image field: {products[0].get('image', 'MISSING')}")
        print(f"DEBUG: First product keys: {list(products[0].keys())}")

    # Calculate total sales (both amount and quantity)
    cursor.execute("""
        SELECT 
            COUNT(DISTINCT o.id) as total_orders,
            COALESCE(SUM(o.total_price), 0) as total_sales_amount,
            COALESCE(SUM(o.quantity), 0) as total_items_sold
        FROM orders o
        WHERE o.seller_email = %s AND o.status = 'Completed'
    """, (seller_email,))
    sales_data = cursor.fetchone()

    # Calculate seller rating from reviews (more accurate)
    cursor.execute("""
        SELECT AVG(r.rating) as avg_rating, COUNT(r.rating) as total_ratings
        FROM reviews r
        WHERE r.seller_email = %s
    """, (seller_email,))
    rating_data = cursor.fetchone()

    # Get current user's name for header
    connection_user = get_db_connection()
    cursor_user = connection_user.cursor(dictionary=True)
    cursor_user.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    user_data = cursor_user.fetchone()
    cursor_user.close()
    connection_user.close()
    
    # Determine user name to display
    user_name = "User"  # Default fallback
    if user_data:
        if user_data.get('business_name'):
            user_name = user_data['business_name']
        else:
            user_name = f"{user_data['first_name']} {user_data['last_name']}"
    
    cursor.close()
    connection.close()

    # Format rating to one decimal place if exists
    rating = None
    if rating_data and rating_data['avg_rating']:
        rating = f"{rating_data['avg_rating']:.1f}"

    return render_template('view_shop.html',
                         seller_name=seller['business_name'] if seller['business_name'] else f"{seller['first_name']} {seller['last_name']}",
                         seller_email=seller_email,
                         seller_phone_number=seller['phone_number'],
                         seller_avatar_url=url_for('static', filename='uploads/' + seller['profile_picture']) if seller.get('profile_picture') else None,
                         products=products,
                         total_products=len(products),
                         total_sales=sales_data['total_items_sold'],
                         total_sales_amount=sales_data['total_sales_amount'],
                         rating=rating,
                         total_ratings=rating_data['total_ratings'] if rating_data else 0,
                         user_name=user_name,
                         user_email=session.get('email', 'User'))

@app.route('/orders_list')
def orders_list():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    
    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    seller_data = cursor.fetchone()
    seller_name = "Seller"  # Default fallback
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"
    
    # Updated query to include customer information, address, product sizes, promotion data, seller information, and rider information
    # Exclude Completed and Cancelled orders (they appear in order history instead)
    cursor.execute("""
        SELECT o.id, o.name, o.quantity, o.date, o.total_price, o.payment_method, 
               o.status, o.email, o.address, o.seller_email, o.product_id, o.image, 
               o.variations, o.size, u.first_name, u.last_name, u.phone_number as phone,
               p.sizes as product_sizes, p.price as product_original_price,
               s.business_name as seller_business_name, s.address as seller_address, 
               s.phone_number as seller_phone,
               o.rider_email, r.first_name as rider_first_name, r.last_name as rider_last_name
        FROM orders o
        JOIN users u ON o.email = u.email
        LEFT JOIN products p ON o.product_id = p.id
        LEFT JOIN users s ON o.seller_email = s.email
        LEFT JOIN users r ON o.rider_email = r.email
        WHERE o.seller_email = %s 
        AND o.status NOT IN ('Completed', 'Cancelled')
        ORDER BY o.date DESC
    """, (session['email'],))
    
    orders = cursor.fetchall()
    
    # Process orders to add rider name and promotion information
    for order in orders:
        # Combine rider first and last name
        if order.get('rider_first_name') and order.get('rider_last_name'):
            order['rider_name'] = f"{order['rider_first_name']} {order['rider_last_name']}"
        else:
            order['rider_name'] = None
        try:
            # Set original price from product data with proper conversion
            original_price_val = order.get('product_original_price', order['total_price'])
            if isinstance(original_price_val, str):
                original_price_val = original_price_val.strip()
                if original_price_val == '' or original_price_val.lower() == 'none':
                    original_price_val = order['total_price']
            
            order['original_price'] = original_price_val
            
            # Calculate if there was a promotion applied with proper error handling
            try:
                original_price = float(original_price_val) if original_price_val is not None else 0.0
            except (ValueError, TypeError):
                original_price = 0.0
                
            try:
                total_price = float(order['total_price']) if order['total_price'] is not None else 0.0
            except (ValueError, TypeError):
                total_price = 0.0
            
            # Check for active promotions for this product at the time of order
            if order.get('product_id'):
                try:
                    active_promotion = get_active_promotions_for_product(
                        order['product_id'], 
                        order['seller_email'], 
                        ''  # We don't have category info in orders, so pass empty string
                    )
                    
                    if active_promotion:
                        order['promotion_type'] = active_promotion.get('type', '') or ''
                        order['promotion_name'] = active_promotion.get('name', '') or ''
                        
                        # Calculate discount values based on price difference
                        if original_price > 0 and total_price < original_price:
                            discount_amount = original_price - total_price
                            discount_percentage = round((discount_amount / original_price) * 100, 1)
                            
                            order['discount_amount'] = discount_amount
                            order['discount_percentage'] = discount_percentage
                        else:
                            order['discount_amount'] = 0
                            order['discount_percentage'] = 0
                        
                        # For price-affecting promotions, check if there's a discount
                        if active_promotion.get('type') in ['percentage', 'fixed']:
                            if total_price < original_price:
                                # There was a discount applied
                                pass  # Keep the promotion info
                            else:
                                # No discount was actually applied, might be expired
                                order['promotion_type'] = ''
                                order['promotion_name'] = ''
                                order['discount_amount'] = 0
                                order['discount_percentage'] = 0
                        # For non-price-affecting promotions (free_shipping, buy_one_get_one)
                        # Keep the promotion info regardless of price difference
                    else:
                        order['promotion_type'] = ''
                        order['promotion_name'] = ''
                        order['discount_amount'] = 0
                        order['discount_percentage'] = 0
                except Exception as promo_error:
                    print(f"Error getting promotion for order {order.get('id', 'unknown')}: {promo_error}")
                    order['promotion_type'] = ''
                    order['promotion_name'] = ''
                    order['discount_amount'] = 0
                    order['discount_percentage'] = 0
            else:
                order['promotion_type'] = ''
                order['promotion_name'] = ''
                order['discount_amount'] = 0
                order['discount_percentage'] = 0
                
        except Exception as order_error:
            print(f"Error processing order {order.get('id', 'unknown')}: {order_error}")
            # Set safe defaults
            order['original_price'] = order.get('total_price', 0)
            order['promotion_type'] = ''
            order['promotion_name'] = ''
            order['discount_amount'] = 0
            order['discount_percentage'] = 0
    
    # Ensure all orders have required fields with safe defaults
    for order in orders:
        # Ensure original_price is set
        if not order.get('original_price'):
            order['original_price'] = order.get('total_price', 0)
        
        # Ensure promotion fields are set
        if not order.get('promotion_type'):
            order['promotion_type'] = ''
        if not order.get('promotion_name'):
            order['promotion_name'] = ''
        if not order.get('discount_amount'):
            order['discount_amount'] = 0
        if not order.get('discount_percentage'):
            order['discount_percentage'] = 0
    
    # Debug: Check order data including address, promotion info, and rider info
    for order in orders:
        print(f"Order ID {order.get('id')}: address = '{order.get('address')}', size = '{order.get('size')}', variations = '{order.get('variations')}'")
        print(f"  -> Original Price: ₱{order.get('original_price', 0)}, Total Price: ₱{order.get('total_price', 0)}")
        print(f"  -> Promotion: {order.get('promotion_type', 'None')} - {order.get('promotion_name', 'N/A')}")
        print(f"  -> Rider: {order.get('rider_name', 'No rider')} ({order.get('rider_email', 'N/A')}), Status: {order.get('status')}")
        if not order.get('address'):
            print(f"  -> Order {order.get('id')} has no address data")
        if not order.get('size') or not order.get('size').strip():
            print(f"  -> Order {order.get('id')} has no size data")
    
    cursor.close()
    connection.close()
    
    return render_template('order_lists.html', orders=orders, user_name=seller_name, user_email=session.get('email', 'Seller'))


@app.route('/seller_order_history')
def seller_order_history():
    if 'email' not in session:
        return redirect(url_for('home'))
    
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    
    # Get seller name from users table
    cursor.execute("SELECT first_name, last_name, business_name FROM users WHERE email = %s", (session['email'],))
    seller_data = cursor.fetchone()
    seller_name = "Seller"
    if seller_data:
        if seller_data['business_name']:
            seller_name = seller_data['business_name']
        else:
            seller_name = f"{seller_data['first_name']} {seller_data['last_name']}"
    
    # Get completed and cancelled orders with customer information
    cursor.execute("""
        SELECT o.id, o.name, o.quantity, o.date, o.total_price, o.payment_method, 
               o.status, o.email, o.address, o.seller_email, o.product_id, o.image, 
               o.variations, o.size, u.first_name, u.last_name, p.sizes as product_sizes,
               p.price as product_original_price
        FROM orders o
        JOIN users u ON o.email = u.email
        LEFT JOIN products p ON o.product_id = p.id
        WHERE o.seller_email = %s 
        AND o.status IN ('Completed', 'Cancelled')
        ORDER BY o.date DESC
    """, (session['email'],))
    
    orders = cursor.fetchall()
    
    # Calculate statistics
    completed_count = 0
    cancelled_count = 0
    total_revenue = 0.0
    
    # Process orders to add promotion information and calculate stats
    for order in orders:
        try:
            # Ensure total_price is always a float
            try:
                total_price_val = order.get('total_price', 0)
                if isinstance(total_price_val, str):
                    total_price_val = total_price_val.strip()
                    total_price_val = float(total_price_val) if total_price_val and total_price_val.lower() != 'none' else 0.0
                else:
                    total_price_val = float(total_price_val) if total_price_val is not None else 0.0
                order['total_price'] = total_price_val
            except (ValueError, TypeError):
                order['total_price'] = 0.0
            
            # Set original price from product data
            original_price_val = order.get('product_original_price', order.get('total_price', 0))
            if isinstance(original_price_val, str):
                original_price_val = original_price_val.strip()
                if original_price_val == '' or original_price_val.lower() == 'none':
                    original_price_val = order.get('total_price', 0)
            
            # Ensure original_price is always a float
            try:
                order['original_price'] = float(original_price_val) if original_price_val else 0.0
            except (ValueError, TypeError):
                order['original_price'] = 0.0
            
            # Calculate statistics
            if order.get('status') == 'Completed':
                completed_count += 1
                try:
                    price_val = order.get('total_price', 0)
                    if isinstance(price_val, str):
                        price_val = price_val.strip()
                        if price_val and price_val.lower() != 'none':
                            total_revenue += float(price_val)
                    elif price_val is not None:
                        total_revenue += float(price_val)
                except (ValueError, TypeError) as e:
                    print(f"Error converting price for order {order.get('id')}: {e}")
                    pass
            elif order.get('status') == 'Cancelled':
                cancelled_count += 1
            
            # Calculate if there was a promotion applied
            try:
                if isinstance(original_price_val, str):
                    original_price_val = original_price_val.strip()
                    original_price = float(original_price_val) if original_price_val and original_price_val.lower() != 'none' else 0.0
                else:
                    original_price = float(original_price_val) if original_price_val is not None else 0.0
            except (ValueError, TypeError):
                original_price = 0.0
                
            try:
                total_price_val = order.get('total_price', 0)
                if isinstance(total_price_val, str):
                    total_price_val = total_price_val.strip()
                    total_price = float(total_price_val) if total_price_val and total_price_val.lower() != 'none' else 0.0
                else:
                    total_price = float(total_price_val) if total_price_val is not None else 0.0
            except (ValueError, TypeError):
                total_price = 0.0
            
            # Check for active promotions for this product
            if order.get('product_id'):
                try:
                    active_promotion = get_active_promotions_for_product(
                        order.get('product_id'), 
                        order.get('seller_email', ''), 
                        ''
                    )
                    
                    if active_promotion:
                        order['promotion_type'] = active_promotion.get('type', '') or ''
                        order['promotion_name'] = active_promotion.get('name', '') or ''
                        
                        try:
                            # Ensure both values are floats before comparison
                            original_price_float = float(original_price) if original_price else 0.0
                            total_price_float = float(total_price) if total_price else 0.0
                            
                            if original_price_float > 0 and total_price_float < original_price_float:
                                discount_amount = original_price_float - total_price_float
                                discount_percentage = round((discount_amount / original_price_float) * 100, 1)
                                
                                order['discount_amount'] = discount_amount
                                order['discount_percentage'] = discount_percentage
                            else:
                                order['discount_amount'] = 0
                                order['discount_percentage'] = 0
                        except (ValueError, TypeError, ZeroDivisionError) as calc_error:
                            print(f"Error calculating discount for order {order.get('id')}: {calc_error}")
                            order['discount_amount'] = 0
                            order['discount_percentage'] = 0
                    else:
                        order['promotion_type'] = ''
                        order['promotion_name'] = ''
                        order['discount_amount'] = 0
                        order['discount_percentage'] = 0
                except Exception as promo_error:
                    print(f"Error getting promotion for order {order.get('id', 'unknown')}: {promo_error}")
                    order['promotion_type'] = ''
                    order['promotion_name'] = ''
                    order['discount_amount'] = 0
                    order['discount_percentage'] = 0
            else:
                order['promotion_type'] = ''
                order['promotion_name'] = ''
                order['discount_amount'] = 0
                order['discount_percentage'] = 0
                
        except Exception as order_error:
            print(f"Error processing order {order.get('id', 'unknown')}: {order_error}")
            order['original_price'] = order.get('total_price', 0)
            order['promotion_type'] = ''
            order['promotion_name'] = ''
            order['discount_amount'] = 0
            order['discount_percentage'] = 0
    
    # Ensure all orders have required fields
    for order in orders:
        if not order.get('original_price'):
            order['original_price'] = order.get('total_price', 0)
        if not order.get('promotion_type'):
            order['promotion_type'] = ''
        if not order.get('promotion_name'):
            order['promotion_name'] = ''
        if not order.get('discount_amount'):
            order['discount_amount'] = 0
        if not order.get('discount_percentage'):
            order['discount_percentage'] = 0
    
    cursor.close()
    connection.close()
    
    return render_template('seller_order_history.html', 
                         orders=orders, 
                         user_name=seller_name,
                         user_email=session.get('email', 'Seller'),
                         completed_count=completed_count,
                         cancelled_count=cancelled_count,
                         total_revenue=f"{total_revenue:.2f}",
                         total_orders=len(orders))

@app.route('/api/rider-notifications')
def get_rider_notifications():
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    rider_email = session.get('email')
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get unread notifications count
        cursor.execute("""
            SELECT COUNT(*) as unread_count
            FROM rider_notifications
            WHERE rider_email = %s AND is_read = FALSE
        """, (rider_email,))
        
        count_result = cursor.fetchone()
        unread_count = count_result['unread_count'] if count_result else 0
        
        # Get recent notifications (last 20)
        cursor.execute("""
            SELECT id, message, order_id, is_read, created_at
            FROM rider_notifications
            WHERE rider_email = %s
            ORDER BY created_at DESC
            LIMIT 20
        """, (rider_email,))
        
        notifications = cursor.fetchall()
        
        # Format notifications
        formatted_notifications = []
        for notif in notifications:
            formatted_notifications.append({
                'id': notif['id'],
                'message': notif['message'],
                'order_id': notif['order_id'],
                'is_read': bool(notif['is_read']),
                'created_at': notif['created_at'].strftime('%Y-%m-%d %H:%M:%S') if notif['created_at'] else None
            })
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'unread_count': unread_count,
            'notifications': formatted_notifications
        })
        
    except Exception as e:
        print(f"Error fetching rider notifications: {str(e)}")
        return jsonify({
            'success': False,
            'message': f'Error fetching notifications: {str(e)}'
        }), 500

@app.route('/api/rider-notifications/mark-read/<int:notification_id>', methods=['POST'])
def mark_rider_notification_read(notification_id):
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    rider_email = session.get('email')
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            UPDATE rider_notifications
            SET is_read = TRUE
            WHERE id = %s AND rider_email = %s
        """, (notification_id, rider_email))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        print(f"Error marking notification as read: {str(e)}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/rider-notifications/mark-all-read', methods=['POST'])
def mark_all_rider_notifications_read():
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    rider_email = session.get('email')
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            UPDATE rider_notifications
            SET is_read = TRUE
            WHERE rider_email = %s AND is_read = FALSE
        """, (rider_email,))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        print(f"Error marking all notifications as read: {str(e)}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/rider-notifications/delete-all', methods=['DELETE'])
def delete_all_rider_notifications():
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    rider_email = session.get('email')
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            DELETE FROM rider_notifications
            WHERE rider_email = %s
        """, (rider_email,))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        print(f"Error deleting all notifications: {str(e)}")
        return jsonify({'success': False, 'message': str(e)}), 500

@app.route('/api/rider/messages', methods=['GET'])
def get_rider_messages():
    """Get all conversations for rider (messages from buyers and sellers)"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    rider_email = session.get('email')
    user_type = session.get('user_type')
    
    if user_type and user_type.lower() != 'rider':
        return jsonify({
            'success': False, 
            'error': f'Only riders can access this. Your user_type is: {user_type}'
        }), 403
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get rider name
        cursor.execute("""
            SELECT CONCAT(first_name, ' ', last_name) as rider_name
            FROM users
            WHERE email = %s
        """, (rider_email,))
        rider_data = cursor.fetchone()
        rider_name = rider_data[0] if rider_data else 'Rider'
        
        # Get buyer-rider conversations
        cursor.execute("""
            SELECT DISTINCT 
                m.order_id,
                o.email as buyer_email,
                MAX(m.created_at) as last_message_at,
                CONCAT(u.first_name, ' ', u.last_name) as contact_name,
                u.profile_picture as contact_profile_picture,
                (SELECT COUNT(*) FROM buyer_rider_messages 
                 WHERE order_id = m.order_id 
                 AND receiver_email = %s AND is_read = FALSE) as unread_count,
                (SELECT message FROM buyer_rider_messages 
                 WHERE order_id = m.order_id 
                 ORDER BY created_at DESC LIMIT 1) as last_message,
                'buyer' as conversation_type
            FROM buyer_rider_messages m
            INNER JOIN orders o ON m.order_id = o.id
            LEFT JOIN users u ON o.email = u.email
            WHERE o.rider_email = %s
            GROUP BY m.order_id, o.email, u.first_name, u.last_name, u.profile_picture
        """, (rider_email, rider_email))
        
        buyer_conversations = cursor.fetchall()
        
        # Get seller-rider conversations
        cursor.execute("""
            SELECT DISTINCT 
                m.order_id,
                o.seller_email,
                MAX(m.created_at) as last_message_at,
                COALESCE(u.business_name, CONCAT(u.first_name, ' ', u.last_name)) as contact_name,
                u.profile_picture as contact_profile_picture,
                (SELECT COUNT(*) FROM seller_rider_messages 
                 WHERE order_id = m.order_id 
                 AND receiver_email = %s AND is_read = FALSE) as unread_count,
                (SELECT message FROM seller_rider_messages 
                 WHERE order_id = m.order_id 
                 ORDER BY created_at DESC LIMIT 1) as last_message,
                'seller' as conversation_type
            FROM seller_rider_messages m
            INNER JOIN orders o ON m.order_id = o.id
            LEFT JOIN users u ON o.seller_email = u.email
            WHERE o.rider_email = %s
            GROUP BY m.order_id, o.seller_email, u.business_name, u.first_name, u.last_name, u.profile_picture
        """, (rider_email, rider_email))
        
        seller_conversations = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        # Format and combine conversations
        formatted_conversations = []
        
        # Add buyer conversations
        for conv in buyer_conversations:
            formatted_conversations.append({
                'conversation_id': f"buyer_order_{conv[0]}",
                'order_id': conv[0],
                'contact_email': conv[1],
                'last_message_at': conv[2].isoformat() if conv[2] else None,
                'contact_name': conv[3] or 'Buyer',
                'contact_profile_picture': conv[4],
                'unread_count': conv[5],
                'last_message': conv[6],
                'conversation_type': 'buyer',
                'rider_name': rider_name
            })
        
        # Add seller conversations
        for conv in seller_conversations:
            formatted_conversations.append({
                'conversation_id': f"seller_order_{conv[0]}",
                'order_id': conv[0],
                'contact_email': conv[1],
                'last_message_at': conv[2].isoformat() if conv[2] else None,
                'contact_name': conv[3] or 'Seller',
                'contact_profile_picture': conv[4],
                'unread_count': conv[5],
                'last_message': conv[6],
                'conversation_type': 'seller',
                'rider_name': rider_name
            })
        
        # Sort by last message time
        formatted_conversations.sort(key=lambda x: x['last_message_at'] or '', reverse=True)
        
        # Limit to 20 most recent
        formatted_conversations = formatted_conversations[:20]
        
        return jsonify({
            'success': True,
            'conversations': formatted_conversations
        })
        
    except Exception as e:
        print(f"Error getting rider messages: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/conversation-messages', methods=['GET'])
def get_rider_conversation_messages():
    """Get messages for a specific order conversation for rider"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    rider_email = session.get('email')
    user_type = session.get('user_type')
    
    if user_type and user_type.lower() != 'rider':
        return jsonify({
            'success': False, 
            'error': f'Only riders can access this. Your user_type is: {user_type}'
        }), 403
    
    order_id = request.args.get('order_id')
    
    if not order_id:
        return jsonify({'success': False, 'error': 'Missing order_id'}), 400
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get order details and buyer info
        cursor.execute("""
            SELECT o.id, o.email as buyer_email,
                   CONCAT(u.first_name, ' ', u.last_name) as buyer_name,
                   u.profile_picture as buyer_profile_picture
            FROM orders o
            LEFT JOIN users u ON o.email = u.email
            WHERE o.id = %s AND o.rider_email = %s
        """, (order_id, rider_email))
        
        order_data = cursor.fetchone()
        
        if not order_data:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or not assigned to you'}), 404
        
        buyer_email = order_data[1]
        buyer_name = order_data[2]
        buyer_profile_picture = order_data[3]
        
        # Get rider info
        cursor.execute("""
            SELECT CONCAT(first_name, ' ', last_name) as rider_name,
                   profile_picture as rider_profile_picture
            FROM users
            WHERE email = %s
        """, (rider_email,))
        
        rider_data = cursor.fetchone()
        rider_name = rider_data[0] if rider_data else 'Rider'
        rider_profile_picture = rider_data[1] if rider_data else None
        
        # Get messages for this order
        cursor.execute("""
            SELECT sender_email, receiver_email, message, created_at
            FROM buyer_rider_messages
            WHERE order_id = %s
            ORDER BY created_at ASC
        """, (order_id,))
        
        messages = cursor.fetchall()
        cursor.close()
        connection.close()
        
        # Format messages
        formatted_messages = []
        for msg in messages:
            formatted_messages.append({
                'sender_email': msg[0],
                'receiver_email': msg[1],
                'message': msg[2],
                'created_at': msg[3].isoformat() if msg[3] else None
            })
        
        return jsonify({
            'success': True,
            'messages': formatted_messages,
            'buyer_name': buyer_name,
            'buyer_email': buyer_email,
            'buyer_profile_picture': buyer_profile_picture,
            'rider_name': rider_name,
            'rider_email': rider_email,
            'rider_profile_picture': rider_profile_picture,
            'order_id': order_id
        })
        
    except Exception as e:
        print(f"Error getting rider conversation messages: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/conversations/delete', methods=['POST'])
def delete_rider_conversation():
    """Delete a conversation for rider"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    rider_email = session.get('email')
    data = request.get_json()
    conversation_id = data.get('conversation_id')
    
    if not conversation_id:
        return jsonify({'success': False, 'error': 'Conversation ID required'}), 400
    
    try:
        # Extract order_id from conversation_id (format: "order_123")
        order_id = int(conversation_id.replace('order_', ''))
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Delete all messages for this order where rider is involved
        cursor.execute("""
            DELETE FROM buyer_rider_messages
            WHERE order_id = %s 
            AND (sender_email = %s OR receiver_email = %s)
        """, (order_id, rider_email, rider_email))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        print(f"Error deleting rider conversation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/conversations/delete-all', methods=['POST'])
def delete_all_rider_conversations():
    """Delete all conversations for rider"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    rider_email = session.get('email')
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Delete all messages where rider is involved
        cursor.execute("""
            DELETE FROM buyer_rider_messages
            WHERE sender_email = %s OR receiver_email = %s
        """, (rider_email, rider_email))
        
        deleted_count = cursor.rowcount
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'deleted_count': deleted_count
        })
        
    except Exception as e:
        print(f"Error deleting all rider conversations: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/send-message', methods=['POST'])
def send_rider_message():
    """Send a message from rider to buyer"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    rider_email = session.get('email')
    user_type = session.get('user_type')
    
    if user_type and user_type.lower() != 'rider':
        return jsonify({
            'success': False, 
            'error': f'Only riders can send messages. Your user_type is: {user_type}'
        }), 403
    
    data = request.get_json()
    order_id = data.get('order_id')
    message = data.get('message')
    
    if not order_id or not message:
        return jsonify({'success': False, 'error': 'Missing order_id or message'}), 400
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get buyer email from order
        cursor.execute("""
            SELECT email as buyer_email
            FROM orders
            WHERE id = %s AND rider_email = %s
        """, (order_id, rider_email))
        
        order_data = cursor.fetchone()
        
        if not order_data:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or not assigned to you'}), 404
        
        buyer_email = order_data[0]
        
        # Insert message
        cursor.execute("""
            INSERT INTO buyer_rider_messages 
            (order_id, sender_email, receiver_email, message, created_at)
            VALUES (%s, %s, %s, %s, NOW())
        """, (order_id, rider_email, buyer_email, message))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        print(f"Error sending rider message: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/messages/mark-read', methods=['POST'])
def mark_rider_messages_read():
    """Mark messages as read for a specific order for rider"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    rider_email = session.get('email')
    data = request.get_json()
    order_id = data.get('order_id')
    
    if not order_id:
        return jsonify({'success': False, 'error': 'Missing order_id'}), 400
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Mark all buyer-rider messages as read where rider is the receiver
        cursor.execute("""
            UPDATE buyer_rider_messages
            SET is_read = TRUE
            WHERE order_id = %s AND receiver_email = %s AND is_read = FALSE
        """, (order_id, rider_email))
        
        buyer_affected_rows = cursor.rowcount
        
        # Mark all seller-rider messages as read where rider is the receiver
        cursor.execute("""
            UPDATE seller_rider_messages
            SET is_read = TRUE
            WHERE order_id = %s AND receiver_email = %s AND is_read = FALSE
        """, (order_id, rider_email))
        
        seller_affected_rows = cursor.rowcount
        total_affected_rows = buyer_affected_rows + seller_affected_rows
        
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Marked {buyer_affected_rows} buyer-rider messages and {seller_affected_rows} seller-rider messages as read for order {order_id}")
        
        return jsonify({
            'success': True,
            'affected_rows': total_affected_rows,
            'buyer_messages': buyer_affected_rows,
            'seller_messages': seller_affected_rows
        })
        
    except Exception as e:
        print(f"Error marking rider messages as read: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/buyer-messages', methods=['GET'])
def get_rider_buyer_messages():
    """Get chat messages between rider and buyer for a specific order (rider's perspective)"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        rider_email = session.get('email')
        order_id = request.args.get('order_id')
        
        if not order_id:
            return jsonify({'success': False, 'error': 'Missing order_id'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get order and buyer info
        cursor.execute("""
            SELECT o.email as buyer_email, 
                   CONCAT(u.first_name, ' ', u.last_name) as buyer_name,
                   u.profile_picture as buyer_profile_picture
            FROM orders o
            LEFT JOIN users u ON o.email = u.email
            WHERE o.id = %s AND o.rider_email = %s
        """, (order_id, rider_email))
        
        order_data = cursor.fetchone()
        
        if not order_data:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or not assigned to you'}), 404
        
        buyer_email = order_data['buyer_email']
        buyer_name = order_data['buyer_name'] or 'Buyer'
        buyer_profile_pic = order_data['buyer_profile_picture']
        
        # Get rider info
        cursor.execute("""
            SELECT CONCAT(first_name, ' ', last_name) as rider_name,
                   profile_picture as rider_profile_picture
            FROM users
            WHERE email = %s
        """, (rider_email,))
        
        rider_data = cursor.fetchone()
        rider_name = rider_data['rider_name'] if rider_data else 'Rider'
        rider_profile_picture = rider_data['rider_profile_picture'] if rider_data else None
        
        # Get messages for this order
        cursor.execute("""
            SELECT sender_email, receiver_email, message, created_at
            FROM buyer_rider_messages
            WHERE order_id = %s
            ORDER BY created_at ASC
        """, (order_id,))
        
        messages = cursor.fetchall()
        
        # Format messages
        formatted_messages = []
        for msg in messages:
            formatted_messages.append({
                'sender_email': msg['sender_email'],
                'receiver_email': msg['receiver_email'],
                'message': msg['message'],
                'created_at': msg['created_at'].isoformat() if msg['created_at'] else None
            })
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'messages': formatted_messages,
            'buyer_name': buyer_name,
            'buyer_email': buyer_email,
            'buyer_profile_picture': buyer_profile_pic,
            'rider_name': rider_name,
            'rider_email': rider_email,
            'rider_profile_picture': rider_profile_picture,
            'order_id': order_id
        })
        
    except Exception as e:
        print(f"Error getting buyer messages: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/buyer-messages/send', methods=['POST'])
def send_rider_buyer_message():
    """Send a message from rider to buyer"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        rider_email = session.get('email')
        data = request.get_json()
        order_id = data.get('order_id')
        message = data.get('message')
        receiver_email = data.get('receiver_email')
        
        if not order_id or not message:
            return jsonify({'success': False, 'error': 'Missing required fields (order_id and message)'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get buyer email from the order if not provided
        if not receiver_email:
            cursor.execute("""
                SELECT email as buyer_email
                FROM orders
                WHERE id = %s AND rider_email = %s
            """, (order_id, rider_email))
            
            order = cursor.fetchone()
            if not order:
                cursor.close()
                connection.close()
                return jsonify({'success': False, 'error': 'Order not found or not assigned to you'}), 404
            
            receiver_email = order['buyer_email']
        
        # Insert message
        cursor.execute("""
            INSERT INTO buyer_rider_messages 
            (order_id, sender_email, receiver_email, message, created_at)
            VALUES (%s, %s, %s, %s, NOW())
        """, (order_id, rider_email, receiver_email, message))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'message': 'Message sent successfully'
        })
        
    except Exception as e:
        print(f"Error sending buyer message: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/rider/buyer-messages/mark-read', methods=['POST'])
def mark_rider_buyer_messages_read():
    """Mark buyer-rider messages as read for a specific order (rider side)"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    rider_email = session.get('email')
    data = request.get_json()
    order_id = data.get('order_id')
    
    if not order_id:
        return jsonify({'success': False, 'error': 'Missing order_id'}), 400
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify the order is assigned to this rider
        cursor.execute("""
            SELECT id FROM orders
            WHERE id = %s AND rider_email = %s
        """, (order_id, rider_email))
        
        order = cursor.fetchone()
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or not assigned to you'}), 404
        
        # Mark all messages as read where rider is the receiver
        cursor.execute("""
            UPDATE buyer_rider_messages
            SET is_read = TRUE
            WHERE order_id = %s AND receiver_email = %s AND is_read = FALSE
        """, (order_id, rider_email))
        
        affected_rows = cursor.rowcount
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Marked {affected_rows} buyer-rider messages as read for order {order_id}")
        
        return jsonify({
            'success': True,
            'affected_rows': affected_rows
        })
        
    except Exception as e:
        print(f"Error marking buyer-rider messages as read: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/delete-order-history/<int:order_id>', methods=['DELETE'])
def delete_order_history(order_id):
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    seller_email = session.get('email')
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if order exists and belongs to seller
        cursor.execute("""
            SELECT id, status FROM orders 
            WHERE id = %s AND seller_email = %s
        """, (order_id, seller_email))
        
        order = cursor.fetchone()
        
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Order not found or unauthorized'}), 404
        
        # Only allow deletion of Completed or Cancelled orders
        if order['status'] not in ['Completed', 'Cancelled']:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Only completed or cancelled orders can be deleted'}), 400
        
        # Delete the order
        cursor.execute("DELETE FROM orders WHERE id = %s", (order_id,))
        connection.commit()
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'message': 'Order deleted successfully'
        })
        
    except Exception as e:
        print(f"Error deleting order: {str(e)}")
        return jsonify({
            'success': False, 
            'message': f'Error deleting order: {str(e)}'
        }), 500

@app.route('/api/seller-order-details/<int:order_id>')
def get_seller_order_details(order_id):
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Authentication required'}), 401
    
    seller_email = session.get('email')
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get detailed order information for seller
        cursor.execute("""
            SELECT o.id, o.name, o.quantity, o.date, o.total_price, 
                   o.payment_method, o.status, o.email, o.address, o.seller_email, 
                   o.product_id, o.image, o.variations, o.size,
                   u.first_name, u.last_name, u.phone_number as customer_phone,
                   u.address as customer_address,
                   p.price as product_original_price
            FROM orders o
            JOIN users u ON o.email = u.email
            LEFT JOIN products p ON o.product_id = p.id
            WHERE o.id = %s AND o.seller_email = %s
        """, (order_id, seller_email))
        
        order = cursor.fetchone()
        
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Order not found'}), 404
        
        # Get promotion information
        promotion_type = ''
        promotion_name = ''
        if order.get('product_id'):
            try:
                active_promotion = get_active_promotions_for_product(
                    order.get('product_id'), 
                    order.get('seller_email', ''), 
                    ''
                )
                if active_promotion:
                    promotion_type = active_promotion.get('type', '') or ''
                    promotion_name = active_promotion.get('name', '') or ''
            except Exception:
                pass
        
        # Format the response
        order_details = {
            'id': order['id'],
            'name': order['name'],
            'quantity': order['quantity'],
            'total_price': float(order.get('total_price', 0)),
            'payment_method': order.get('payment_method', ''),
            'status': order.get('status', ''),
            'variations': order.get('variations', ''),
            'size': order.get('size', ''),
            'image': order.get('image', ''),
            'first_name': order.get('first_name', ''),
            'last_name': order.get('last_name', ''),
            'email': order.get('email', ''),
            'address': order.get('address') or order.get('customer_address', ''),
            'date': order['date'].strftime('%Y-%m-%d %H:%M:%S') if order.get('date') else None,
            'promotion_type': promotion_type
        }
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'order': order_details
        })
        
    except Exception as e:
        print(f"Error fetching seller order details: {str(e)}")
        return jsonify({
            'success': False, 
            'message': f'Error fetching order details: {str(e)}'
        }), 500


@app.route('/update_order_status/<int:order_id>', methods=['POST'])
def update_order_status(order_id):
    new_status = request.form['stat']
    seller_email = session.get('email')
    
    print(f"📦 Updating order {order_id} status to: {new_status}")
    print(f"👤 Seller: {seller_email}")
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # First, get the current order details before updating
        cursor.execute("""
            SELECT id, name, quantity, total_price, email, address, date, 
                   variations, size, status as current_status
            FROM orders 
            WHERE id = %s AND seller_email = %s
        """, (order_id, seller_email))
        
        order = cursor.fetchone()
        
        if not order:
            print(f"❌ Order {order_id} not found or unauthorized access by {seller_email}")
            flash('Order not found or you are not authorized to update this order.', 'error')
            return redirect(url_for('orders_list'))
        
        current_status = order['current_status']
        customer_email = order['email']
        
        print(f"📋 Order details: {order['name']} for {customer_email}")
        print(f"🔄 Status change: {current_status} → {new_status}")
        
        # Prepare update query based on new status
        if new_status == 'Delivered':
            # When marking as delivered, set delivered_at and auto_complete_at (7 days from now)
            from datetime import datetime, timedelta
            delivered_at = datetime.now()
            auto_complete_at = delivered_at + timedelta(days=7)
            
            cursor.execute("""
                UPDATE orders 
                SET status = %s, delivered_at = %s, auto_complete_at = %s 
                WHERE id = %s
            """, (new_status, delivered_at, auto_complete_at, order_id))
        else:
            # For other status updates, just update the status
            cursor.execute("UPDATE orders SET status = %s WHERE id = %s", (new_status, order_id))
        
        # Check if the update was successful
        if cursor.rowcount == 0:
            print(f"❌ Failed to update order {order_id}")
            flash('Failed to update order status.', 'error')
        else:
            print(f"✅ Order {order_id} status updated successfully")
            
            # Send email notification and create buyer notification if status actually changed
            if current_status != new_status:
                email_sent = False
                notification_created = False
                riders_notified = False
                
                # Send email notification to customer
                try:
                    send_order_status_update_email(customer_email, order, new_status)
                    email_sent = True
                    print(f"✅ Status update email sent to customer: {customer_email}")
                except Exception as email_error:
                    print(f"❌ Failed to send email to customer {customer_email}: {str(email_error)}")
                
                # Create buyer notification
                try:
                    create_buyer_notification(customer_email, order, new_status, order_id)
                    notification_created = True
                    print(f"✅ Buyer notification created for customer: {customer_email}")
                except Exception as notification_error:
                    print(f"❌ Failed to create buyer notification for {customer_email}: {str(notification_error)}")
                
                # If order is confirmed, notify all available riders
                if new_status == 'Confirmed':
                    try:
                        notify_riders_of_new_order(order_id, order, seller_email)
                        riders_notified = True
                        print(f"✅ Riders notified about confirmed order {order_id}")
                    except Exception as rider_error:
                        print(f"❌ Failed to notify riders: {str(rider_error)}")
                
                # Provide appropriate feedback
                if new_status == 'Confirmed':
                    if email_sent and notification_created and riders_notified:
                        flash(f'Order confirmed! Customer and riders have been notified.', 'success')
                    elif email_sent and notification_created:
                        flash(f'Order confirmed! Customer notified, but failed to notify riders.', 'warning')
                    else:
                        flash(f'Order confirmed, but some notifications failed to send.', 'warning')
                else:
                    if email_sent and notification_created:
                        flash(f'Order status updated to {new_status}. Customer notified via email and in-app notification.', 'success')
                    elif email_sent:
                        flash(f'Order status updated to {new_status}. Customer notified via email.', 'success')
                    elif notification_created:
                        flash(f'Order status updated to {new_status}. Customer notified via in-app notification.', 'success')
                    else:
                        flash(f'Order status updated to {new_status}, but failed to send notifications.', 'warning')
            else:
                flash(f'Order status remains {new_status}.', 'info')
        
        connection.commit()
        
    except Exception as e:
        print(f"❌ Error updating order status: {str(e)}")
        connection.rollback()
        flash('An error occurred while updating the order status.', 'error')
        import traceback
        traceback.print_exc()
    finally:
        cursor.close()
        connection.close()
    
    return redirect(url_for('orders_list'))

@app.route('/update_order_received_status', methods=['POST'])
def update_order_received_status():
    data = request.json
    order_id = data.get('order_id')  # Get the order ID
    status = data.get('status')  # Get the status (should be 'Received')
    product_id = data.get('product_id')  # Get the product_id for reference
    quantity_received = data.get('quantity')  # Get the quantity of the received item
    user_email = session.get('email')  # Get the email from session (if needed)

    if status != 'Received':
        return jsonify({'success': False, 'error': 'Invalid status'}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # Step 1: Update the order status to 'Received'
        cursor.execute("""
            UPDATE orders
            SET status = %s
            WHERE id = %s AND email = %s
        """, (status, order_id, user_email))

        # Step 2: Get the current quantity of the product from the products table using product_id
        cursor.execute("""
            SELECT quantity FROM products WHERE id = %s
        """, (product_id,))
        product = cursor.fetchone()

        if not product:
            return jsonify({'success': False, 'error': 'Product not found'}), 404

        current_quantity = int(product['quantity'])

        # Step 3: Subtract the received quantity from the product quantity
        new_quantity = current_quantity - int(quantity_received)

        # Step 4: Update the product's quantity in the products table
        cursor.execute("""
            UPDATE products
            SET quantity = %s
            WHERE id = %s
        """, (new_quantity, product_id))

        conn.commit()

        return jsonify({'success': True}), 200
    except Exception as e:
        conn.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        cursor.close()
        conn.close()


@app.route('/submit_order_issue', methods=['POST'])
def submit_order_issue():
    """Submit an issue report for an order (from buyer, seller, or rider)"""
    if 'email' not in session:
        return jsonify({'success': False, 'message': 'Please log in to submit a report'}), 401
    
    try:
        data = request.json
        order_id = data.get('order_id')
        reporter_role = data.get('reporter_role')  # 'buyer', 'seller', 'rider', 'admin'
        reporter_email = data.get('reporter_email')
        reported_against_role = data.get('reported_against_role')  # 'buyer', 'seller', 'rider', 'platform', 'other'
        reported_against_email = data.get('reported_against_email', '')
        issue_type = data.get('issue_type')
        issue_description = data.get('issue_description')
        
        # Validate required fields
        if not all([order_id, reporter_role, reporter_email, reported_against_role, issue_type, issue_description]):
            return jsonify({'success': False, 'message': 'All fields are required'}), 400
        
        # Verify the reporter is the logged-in user
        if reporter_email != session.get('email'):
            return jsonify({'success': False, 'message': 'Unauthorized action'}), 403
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Verify the order exists and the reporter has access to it
        cursor.execute("""
            SELECT id, email as buyer_email, seller_email, rider_email 
            FROM orders 
            WHERE id = %s
        """, (order_id,))
        order = cursor.fetchone()
        
        if not order:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'message': 'Order not found'}), 404
        
        # Verify reporter has access to this order
        has_access = False
        if reporter_role == 'buyer' and order['buyer_email'] == reporter_email:
            has_access = True
        elif reporter_role == 'seller' and order['seller_email'] == reporter_email:
            has_access = True
        elif reporter_role == 'rider' and order['rider_email'] == reporter_email:
            has_access = True
        elif reporter_role == 'admin':
            # Check if user is admin
            cursor.execute("SELECT user_type FROM users WHERE email = %s", (reporter_email,))
            user = cursor.fetchone()
            if user and user['user_type'] == 'Admin':
                has_access = True
        
        if not has_access:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'message': 'You do not have access to report on this order'}), 403
        
        # Insert the issue report
        cursor.execute("""
            INSERT INTO order_issues 
            (order_id, reporter_role, reporter_email, reported_against_role, 
             reported_against_email, issue_type, issue_description, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending')
        """, (order_id, reporter_role, reporter_email, reported_against_role, 
              reported_against_email, issue_type, issue_description))
        
        issue_id = cursor.lastrowid
        conn.commit()
        
        # Send notification to admin (you can implement this later)
        # send_issue_notification_to_admin(issue_id, order_id, reporter_role, issue_type)
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True, 
            'message': 'Issue report submitted successfully. Admin will review your report.',
            'issue_id': issue_id
        }), 200
        
    except Exception as e:
        print(f"Error submitting issue report: {e}")
        return jsonify({'success': False, 'message': 'An error occurred while submitting the report'}), 500


# ===========================================
# ADMIN ROUTES
# ===========================================

@app.route('/pending_users')
def pending_users():
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute('SELECT * FROM pending_users ORDER BY created_at DESC')
    pending_users = cursor.fetchall()
    conn.close()
    
    return render_template('pending_users.html', pending_users=pending_users)

@app.route('/approve_user/<int:user_id>')
def approve_user(user_id):
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        if request.headers.get('Content-Type') == 'application/json' or request.is_json:
            return jsonify({'success': False, 'error': 'Access denied. Admin privileges required.'})
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('login'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        print(f"DEBUG: Attempting to approve user with ID: {user_id}")
        
        # Get user from pending_users
        cursor.execute('SELECT * FROM pending_users WHERE id = %s', (user_id,))
        pending_user = cursor.fetchone()
        
        if not pending_user:
            print(f"DEBUG: No pending user found with ID: {user_id}")
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return jsonify({'success': False, 'error': 'User not found in pending list'})
            flash('User not found in pending list', 'error')
            return redirect(url_for('pending_users'))
        
        print(f"DEBUG: Found pending user: {pending_user['email']}")
        
        # Insert into users table
        # Note: If password is too long for users table, truncate or handle appropriately
        password_to_insert = pending_user['password']
        if len(password_to_insert) > 50:
            # If it's a hashed password but users table only supports 50 chars,
            # we'll need to store it as is and handle in login
            print(f"WARNING: Password length ({len(password_to_insert)}) exceeds users table limit")
        
        # Check address length
        address_to_insert = pending_user['address']
        print(f"DEBUG: Original address length: {len(address_to_insert)}")
        print(f"DEBUG: Original address: {address_to_insert}")
        
        cursor.execute('''
            INSERT INTO users 
            (email, password, first_name, last_name, phone_number, address, user_type, 
             valid_id_path, bir_path, dti_path, business_permit_path,
             vehicle_type, vehicle_model, vehicle_plate_number, vehicle_year_model,
             or_cr_path, nbi_clearance_path)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ''', (
            pending_user['email'], 
            password_to_insert,
            pending_user['first_name'],
            pending_user['last_name'],
            pending_user['phone_number'],
            address_to_insert,
            pending_user['user_type'],
            pending_user.get('valid_id_path'),
            pending_user.get('bir_path'),
            pending_user.get('dti_path'),
            pending_user.get('business_permit_path'),
            pending_user.get('vehicle_type'),
            pending_user.get('vehicle_model'),
            pending_user.get('vehicle_plate_number'),
            pending_user.get('vehicle_year_model'),
            pending_user.get('or_cr_path'),
            pending_user.get('nbi_clearance_path')
        ))
        
        print(f"DEBUG: User inserted into users table")
        
        # Delete from pending_users since user is now approved and moved to users table
        cursor.execute('DELETE FROM pending_users WHERE id = %s', (user_id,))
        
        print(f"DEBUG: Status updated to approved")
        
        conn.commit()
        print(f"DEBUG: Database changes committed")
        
        # Send approval email
        email_sent = send_approval_email(pending_user['email'], pending_user['first_name'])
        if email_sent:
            print(f"DEBUG: Approval email sent successfully to {pending_user['email']}")
        else:
            print(f"DEBUG: Failed to send approval email to {pending_user['email']}")
        
        # Return JSON for AJAX requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({
                'success': True, 
                'message': f'User {pending_user["first_name"]} {pending_user["last_name"]} approved successfully!',
                'user_name': f'{pending_user["first_name"]} {pending_user["last_name"]}'
            })
        
        flash(f'User {pending_user["first_name"]} {pending_user["last_name"]} approved successfully!', 'success')
        
    except Exception as e:
        if 'conn' in locals():
            conn.rollback()
        print(f"ERROR approving user: {str(e)}")
        import traceback
        traceback.print_exc()
        
        # Return JSON error for AJAX requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({'success': False, 'error': f'An error occurred while approving the user: {str(e)}'})
        
        flash(f'An error occurred while approving the user: {str(e)}', 'error')
    finally:
        if 'conn' in locals():
            conn.close()
    
    return redirect(url_for('pending_users'))

@app.route('/check-db-schema')
def check_db_schema():
    """Check database schema for users and pending_users tables"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check users table schema
        cursor.execute("DESCRIBE users")
        users_schema = cursor.fetchall()
        
        # Check pending_users table schema
        cursor.execute("DESCRIBE pending_users")
        pending_users_schema = cursor.fetchall()
        
        result = "<h2>Users Table Schema:</h2><pre>"
        for column in users_schema:
            result += f"{column}\n"
        
        result += "</pre><h2>Pending Users Table Schema:</h2><pre>"
        for column in pending_users_schema:
            result += f"{column}\n"
        result += "</pre>"
        
        cursor.close()
        conn.close()
        
        return result
        
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/fix-address-column')
def fix_address_column():
    """Fix the address column size in users table"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Alter the users table to increase address column size
        cursor.execute("ALTER TABLE users MODIFY COLUMN address TEXT")
        conn.commit()
        
        cursor.close()
        conn.close()
        
        return "Address column in users table has been modified to TEXT type to support longer addresses."
        
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/test-db-connection')
def test_db_connection():
    """Test route to check database connection and table structures"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Test pending_users table
        cursor.execute('SELECT COUNT(*) as count FROM pending_users WHERE status = "pending"')
        pending_count = cursor.fetchone()
        
        # Test users table
        cursor.execute('SELECT COUNT(*) as count FROM users')
        users_count = cursor.fetchone()
        
        # Get sample pending user
        cursor.execute('SELECT * FROM pending_users WHERE status = "pending" LIMIT 1')
        sample_pending = cursor.fetchone()
        
        conn.close()
        
        result = f"""
        <h2>Database Test Results</h2>
        <p><strong>Pending Users:</strong> {pending_count['count']}</p>
        <p><strong>Total Users:</strong> {users_count['count']}</p>
        <p><strong>Sample Pending User:</strong> {sample_pending}</p>
        <p><strong>Email Config:</strong> {app.config['MAIL_USERNAME']}</p>
        <a href="/pending-users">Back to Pending Users</a>
        """
        
        return result
        
    except Exception as e:
        return f"Database Error: {str(e)}"

@app.route('/debug-pending-sellers')
def debug_pending_sellers():
    """Debug route to check pending_sellers table structure and data"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Get table structure
        cursor.execute('DESCRIBE pending_sellers')
        table_structure = cursor.fetchall()
        
        # Get sample data
        cursor.execute('SELECT * FROM pending_sellers LIMIT 1')
        sample_data = cursor.fetchone()
        
        # Get count
        cursor.execute('SELECT COUNT(*) as count FROM pending_sellers WHERE status = "pending"')
        count = cursor.fetchone()
        
        conn.close()
        
        result = f"""
        <h2>Pending Sellers Debug</h2>
        <h3>Table Structure:</h3>
        <pre>{table_structure}</pre>
        <h3>Sample Data:</h3>
        <pre>{sample_data}</pre>
        <h3>Count: {count['count']}</h3>
        <a href="/pending_sellers">Back to Pending Sellers</a>
        """
        
        return result
        
    except Exception as e:
        return f"Database Error: {str(e)}"

# Removed duplicate debug_session route - using the more comprehensive one below

@app.route('/test-login')
def test_login():
    """Test route to check login-related data"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Get sample users
        cursor.execute('SELECT id, email, password, user_type FROM users LIMIT 3')
        sample_users = cursor.fetchall()
        
        # Get sample pending users
        cursor.execute('SELECT id, email, password, status FROM pending_users LIMIT 3')
        sample_pending = cursor.fetchall()
        
        conn.close()
        
        result = f"""
        <h2>Login Test Data</h2>
        <h3>Sample Users in users table:</h3>
        <pre>{sample_users}</pre>
        
        <h3>Sample Pending Users:</h3>
        <pre>{sample_pending}</pre>
        
        <h3>Password Field Lengths:</h3>
        """
        
        for user in sample_users:
            result += f"<p>User {user['email']}: password length = {len(user['password'])}</p>"
        
        result += """
        <p><strong>Note:</strong> If password length > 50, you need to run the SQL update script.</p>
        <p><a href="/debug-session">Back to Session Debug</a></p>
        """
        
        return result
        
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/reject-user/<int:user_id>', methods=['POST'])
def reject_user(user_id):
    # Check if this is an AJAX request (look for X-Requested-With header or Accept header)
    is_ajax = (request.headers.get('X-Requested-With') == 'XMLHttpRequest' or 
               'application/json' in request.headers.get('Accept', '') or
               request.is_json)
    
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        if is_ajax:
            return jsonify({'success': False, 'error': 'Access denied. Admin privileges required.'})
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('login'))
    
    rejection_reason = request.form.get('rejection_reason', '').strip()
    print(f"DEBUG: Received rejection reason: '{rejection_reason}'")
    print(f"DEBUG: Is AJAX request: {is_ajax}")
    print(f"DEBUG: Request headers: {dict(request.headers)}")
    
    if not rejection_reason:
        if is_ajax:
            return jsonify({'success': False, 'error': 'Please provide a reason for rejection.'})
        flash('Please provide a reason for rejection.', 'error')
        return redirect(url_for('pending_users'))
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        print(f"DEBUG: Attempting to reject user with ID: {user_id}")
        print(f"DEBUG: Rejection reason: {rejection_reason}")
        
        # Get user details before updating
        cursor.execute('SELECT email, first_name FROM pending_users WHERE id = %s', (user_id,))
        user_data = cursor.fetchone()
        
        if not user_data:
            print(f"DEBUG: No user found with ID: {user_id}")
            if is_ajax:
                return jsonify({'success': False, 'error': 'User not found'})
            flash('User not found', 'error')
            return redirect(url_for('pending_users'))
        
        print(f"DEBUG: Found user: {user_data['email']}")
        
        # Update status in pending_users
        cursor.execute('''
            UPDATE pending_users 
            SET status = 'rejected', 
                rejection_reason = %s 
            WHERE id = %s
        ''', (rejection_reason, user_id))
        
        conn.commit()
        print(f"DEBUG: User status updated to rejected")
        
        # Send rejection email
        email_sent = send_rejection_email(user_data['email'], user_data['first_name'], rejection_reason)
        if email_sent:
            print(f"DEBUG: Rejection email sent successfully to {user_data['email']}")
        else:
            print(f"DEBUG: Failed to send rejection email to {user_data['email']}")
        
        # Always return JSON response since we're using AJAX
        return jsonify({
            'success': True, 
            'message': f'User {user_data["first_name"]} has been rejected successfully',
            'user_name': user_data["first_name"]
        })
        
    except Exception as e:
        conn.rollback()
        print(f"Error rejecting user: {str(e)}")
        if is_ajax:
            return jsonify({'success': False, 'error': f'An error occurred while rejecting the user: {str(e)}'})
        flash('An error occurred while rejecting the user.', 'error')
        return redirect(url_for('pending_users'))
    finally:
        if 'conn' in locals():
            conn.close()
   
#----------------------------------------------------------------------
                         #ADMIN RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/admin_users')
def admin_users():
    search_query = request.args.get('search', '').strip()  # Get the search query from the form
    sort_by = request.args.get('sort')  # Get the sort value (seller, buyer, rider)
    
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Check if status column exists, if not add it
    try:
        cursor.execute("SHOW COLUMNS FROM users LIKE 'status'")
        if not cursor.fetchone():
            print("Adding status column to users table...")
            cursor.execute("""
                ALTER TABLE users 
                ADD COLUMN status ENUM('active', 'banned', 'suspended', 'inactive') 
                DEFAULT 'active' 
                AFTER user_type
            """)
            cursor.execute("ALTER TABLE users ADD INDEX idx_status (status)")
            
            # Update existing records based on is_banned column if it exists
            cursor.execute("SHOW COLUMNS FROM users LIKE 'is_banned'")
            if cursor.fetchone():
                cursor.execute("""
                    UPDATE users 
                    SET status = CASE 
                        WHEN is_banned = TRUE THEN 'banned'
                        ELSE 'active'
                    END
                """)
            else:
                cursor.execute("UPDATE users SET status = 'active'")
            
            conn.commit()
            print("Status column added successfully!")
    except Exception as e:
        print(f"Error adding status column: {e}")
    
    # Also ensure ban columns exist for backward compatibility
    try:
        cursor.execute("SHOW COLUMNS FROM users LIKE 'is_banned'")
        if not cursor.fetchone():
            cursor.execute("ALTER TABLE users ADD COLUMN is_banned BOOLEAN DEFAULT FALSE")
            cursor.execute("ALTER TABLE users ADD COLUMN ban_reason TEXT")
            cursor.execute("ALTER TABLE users ADD COLUMN ban_date DATETIME")
            cursor.execute("ALTER TABLE users ADD COLUMN ban_duration VARCHAR(20) DEFAULT 'permanent'")
            cursor.execute("ALTER TABLE users ADD COLUMN ban_end_date DATETIME")
            conn.commit()
    except Exception as e:
        print(f"Error adding ban columns: {e}")
    
    # Build the base query - include both status and is_banned for compatibility
    base_query = """
        SELECT *, 
               COALESCE(status, 'active') as status,
               COALESCE(is_banned, FALSE) as is_banned 
        FROM users
    """
    conditions = []
    params = []
    
    # Add search condition if search query is provided
    if search_query:
        search_condition = """(
            first_name LIKE %s OR 
            last_name LIKE %s OR 
            email LIKE %s OR 
            phone_number LIKE %s OR 
            address LIKE %s OR
            CONCAT(first_name, ' ', last_name) LIKE %s
        )"""
        conditions.append(search_condition)
        search_param = f'%{search_query}%'
        params.extend([search_param] * 6)  # Add the search parameter 6 times for each field
    
    # Add user type filter if specified
    if sort_by and sort_by in ['seller', 'buyer', 'rider']:
        conditions.append("user_type = %s")
        params.append(sort_by.capitalize())
    
    # Add status filter if specified
    status_filter = request.args.get('status', '').strip()
    if status_filter and status_filter in ['active', 'suspended', 'banned']:
        conditions.append("status = %s")
        params.append(status_filter)
    
    # Combine conditions
    if conditions:
        base_query += " WHERE " + " AND ".join(conditions)
    
    # Add ordering
    base_query += " ORDER BY created_at DESC"
    
    # Execute the query
    cursor.execute(base_query, params)
    users = cursor.fetchall()
    
    # Process users to handle ban status and check for expired bans/suspensions
    for user in users:
        # Check if suspension/ban has expired
        if user.get('is_banned') and user.get('ban_end_date'):
            if datetime.now() > user['ban_end_date']:
                # Automatically unban/unsuspend expired users
                cursor.execute('''UPDATE users 
                                 SET is_banned = FALSE, 
                                     status = 'active',
                                     ban_reason = NULL, 
                                     ban_date = NULL, 
                                     ban_duration = NULL, 
                                     ban_end_date = NULL
                                 WHERE id = %s''', (user['id'],))
                conn.commit()
                user['is_banned'] = False
                user['status'] = 'active'
        
        # Sync status with is_banned for backward compatibility (only if status is not already set correctly)
        # Don't overwrite 'suspended' or 'banned' status
        if user.get('is_banned') and user.get('status') not in ['banned', 'suspended']:
            # If is_banned is TRUE but status is not banned/suspended, set to banned as default
            cursor.execute("UPDATE users SET status = 'banned' WHERE id = %s", (user['id'],))
            user['status'] = 'banned'
        elif not user.get('is_banned') and user.get('status') in ['banned', 'suspended']:
            # If is_banned is FALSE but status is still banned/suspended, set to active
            cursor.execute("UPDATE users SET status = 'active' WHERE id = %s", (user['id'],))
            user['status'] = 'active'
        
        # Debug: Print address lengths to check for truncation
        if user.get('address'):
            print(f"DEBUG: User {user['email']} address length: {len(user['address'])}")
    
    conn.commit()
    
    # Calculate user statistics
    cursor.execute("SELECT COUNT(*) as total FROM users")
    total_users = cursor.fetchone()['total']
    
    cursor.execute("SELECT COUNT(*) as count FROM users WHERE user_type = 'Buyer'")
    buyer_count = cursor.fetchone()['count']
    
    cursor.execute("SELECT COUNT(*) as count FROM users WHERE user_type = 'Seller'")
    seller_count = cursor.fetchone()['count']
    
    cursor.execute("SELECT COUNT(*) as count FROM users WHERE user_type = 'Rider'")
    rider_count = cursor.fetchone()['count']
    
    cursor.close()
    conn.close()
    
    return render_template('admin_users.html', 
                         users=users,
                         total_users=total_users,
                         buyer_count=buyer_count,
                         seller_count=seller_count,
                         rider_count=rider_count)

@app.route('/product_management')
def product_management():
    """Admin route to manage all products from all sellers"""
    print(f"DEBUG product_management: session = {dict(session)}")
    
    # Check if user is logged in and is admin
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        print(f"DEBUG: Access denied - user_id: {session.get('user_id')}, user_type: {session.get('user_type')}")
        flash('Access denied. Admin privileges required.', 'danger')
        return redirect(url_for('login'))
    
    print("DEBUG: Admin access granted, loading products...")
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    try:
        # Check if created_at and updated_at columns exist, if not add them
        try:
            cursor.execute("SHOW COLUMNS FROM products LIKE 'created_at'")
            if not cursor.fetchone():
                print("Adding created_at column to products table...")
                cursor.execute("""
                    ALTER TABLE products 
                    ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                """)
                conn.commit()
                print("created_at column added successfully!")
        except Exception as e:
            print(f"Error checking/adding created_at column: {e}")
        
        try:
            cursor.execute("SHOW COLUMNS FROM products LIKE 'updated_at'")
            if not cursor.fetchone():
                print("Adding updated_at column to products table...")
                cursor.execute("""
                    ALTER TABLE products 
                    ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                """)
                conn.commit()
                print("updated_at column added successfully!")
        except Exception as e:
            print(f"Error checking/adding updated_at column: {e}")
        
        # Check if is_active column exists, if not add it
        try:
            cursor.execute("SHOW COLUMNS FROM products LIKE 'is_active'")
            if not cursor.fetchone():
                print("Adding is_active column to products table...")
                cursor.execute("""
                    ALTER TABLE products 
                    ADD COLUMN is_active BOOLEAN DEFAULT TRUE
                """)
                conn.commit()
                print("is_active column added successfully!")
        except Exception as e:
            print(f"Error checking/adding is_active column: {e}")
        
        # Get search and filter parameters
        search_query = request.args.get('search', '').strip()
        category_filter = request.args.get('category', '').strip()
        seller_filter = request.args.get('seller', '').strip()
        status_filter = request.args.get('status', '').strip()
        
        # Get pagination parameters
        page = request.args.get('page', 1, type=int)
        per_page = 20  # 20 products per page
        offset = (page - 1) * per_page
        
        # Build query to get all products with seller information
        base_query = """
            SELECT p.*, 
                   u.first_name, u.last_name, u.business_name,
                   COALESCE(u.business_name, CONCAT(u.first_name, ' ', u.last_name)) as seller_name
            FROM products p
            LEFT JOIN users u ON p.seller_email = u.email
            WHERE 1=1
        """
        
        params = []
        
        # Add search filter
        if search_query:
            base_query += " AND (p.name LIKE %s OR p.category LIKE %s OR p.description LIKE %s)"
            search_param = f'%{search_query}%'
            params.extend([search_param, search_param, search_param])
        
        # Add category filter
        if category_filter:
            base_query += " AND p.category = %s"
            params.append(category_filter)
        
        # Add seller filter
        if seller_filter:
            base_query += " AND p.seller_email = %s"
            params.append(seller_filter)
        
        # Add status filter
        if status_filter:
            if status_filter == 'active':
                base_query += " AND p.is_active = TRUE AND (p.flagged_at IS NULL OR p.flagged_at = '')"
            elif status_filter == 'inactive':
                base_query += " AND p.is_active = FALSE"
            elif status_filter == 'flagged':
                base_query += " AND p.flagged_at IS NOT NULL AND p.flagged_at != ''"
            elif status_filter == 'out_of_stock':
                base_query += " AND CAST(p.quantity AS SIGNED) <= 0"
            elif status_filter == 'low_stock':
                base_query += " AND CAST(p.quantity AS SIGNED) > 0 AND CAST(p.quantity AS SIGNED) <= COALESCE(p.low_stock_threshold, 5)"
        
        # Get total count for pagination
        count_query = f"SELECT COUNT(*) as total FROM ({base_query}) as filtered_products"
        cursor.execute(count_query, params)
        total_products = cursor.fetchone()['total']
        total_pages = (total_products + per_page - 1) // per_page
        
        # Order by created_at if it exists, otherwise by id
        base_query += " ORDER BY p.id DESC"
        
        # Add pagination
        base_query += " LIMIT %s OFFSET %s"
        params.extend([per_page, offset])
        
        # Execute query
        cursor.execute(base_query, params)
        products = cursor.fetchall()
        
        # Convert price to float and quantity to int for proper formatting
        for product in products:
            if product.get('price'):
                try:
                    product['price'] = float(product['price'])
                except (ValueError, TypeError):
                    product['price'] = 0.0
            
            # Convert quantity/stock to integer
            if product.get('quantity') is not None:
                try:
                    product['quantity'] = int(product['quantity'])
                except (ValueError, TypeError):
                    product['quantity'] = 0
            
            if product.get('stock_quantity') is not None:
                try:
                    product['stock_quantity'] = int(product['stock_quantity'])
                except (ValueError, TypeError):
                    product['stock_quantity'] = 0
        
        # Get all categories for filter dropdown
        cursor.execute("SELECT DISTINCT category FROM products WHERE category IS NOT NULL ORDER BY category")
        categories = [row['category'] for row in cursor.fetchall() if row['category']]
        
        # Get all sellers for filter dropdown
        cursor.execute("""
            SELECT DISTINCT u.email, 
                   COALESCE(u.business_name, CONCAT(u.first_name, ' ', u.last_name)) as seller_name
            FROM users u
            INNER JOIN products p ON u.email = p.seller_email
            WHERE u.user_type = 'Seller'
            ORDER BY seller_name
        """)
        sellers = cursor.fetchall()
        
        # Calculate low stock and out of stock counts
        # Get all products to calculate stock status
        cursor.execute("""
            SELECT quantity, low_stock_threshold
            FROM products
        """)
        all_products = cursor.fetchall()
        
        low_stock_count = 0
        out_of_stock_count = 0
        
        for product in all_products:
            quantity = int(product['quantity']) if product.get('quantity') is not None else 0
            threshold = int(product['low_stock_threshold']) if product.get('low_stock_threshold') else 5
            
            if quantity <= 0:
                out_of_stock_count += 1
            elif quantity <= threshold:
                low_stock_count += 1
        
        cursor.close()
        conn.close()
        
        return render_template('product_management.html', 
                             products=products, 
                             categories=categories,
                             sellers=sellers,
                             page=page,
                             total_pages=total_pages,
                             total_products=total_products,
                             low_stock_count=low_stock_count,
                             out_of_stock_count=out_of_stock_count)
    
    except Exception as e:
        print(f"Error in product_management: {e}")
        flash(f'An error occurred while loading products: {str(e)}', 'danger')
        cursor.close()
        conn.close()
        return redirect(url_for('admin_dashboard'))

@app.route('/admin_dashboard')
def admin_dashboard():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    
    # Test database connection and users table
    try:
        cursor.execute("SELECT COUNT(*) as total FROM users")
        total_check = cursor.fetchone()
        print(f"DEBUG: Total users in database: {total_check['total'] if total_check else 0}")
    except Exception as e:
        print(f"DEBUG: Error accessing users table: {e}")
    
    # Get user counts with error handling and case-insensitive matching
    try:
        # First, let's see what user types exist in the database
        cursor.execute("SELECT DISTINCT user_type FROM users")
        existing_types = cursor.fetchall()
        print(f"DEBUG: Existing user types in database: {existing_types}")
        
        # Get counts for each user type (case-insensitive)
        cursor.execute("SELECT UPPER(user_type) as user_type_upper, COUNT(*) as count FROM users GROUP BY UPPER(user_type)")
        user_counts = cursor.fetchall()
        print(f"DEBUG: User counts by type: {user_counts}")

        total_buyers = 0
        total_sellers = 0
        total_riders = 0

        for user_count in user_counts:
            user_type_upper = user_count['user_type_upper'].upper() if user_count['user_type_upper'] else ''
            if user_type_upper == 'BUYER':
                total_buyers = user_count['count']
            elif user_type_upper == 'SELLER':
                total_sellers = user_count['count']
            elif user_type_upper == 'RIDER':
                total_riders = user_count['count']
                
        # Also get individual counts as backup
        cursor.execute("SELECT COUNT(*) as count FROM users WHERE UPPER(user_type) = 'BUYER'")
        buyer_result = cursor.fetchone()
        backup_buyers = buyer_result['count'] if buyer_result else 0
        
        cursor.execute("SELECT COUNT(*) as count FROM users WHERE UPPER(user_type) = 'SELLER'")
        seller_result = cursor.fetchone()
        backup_sellers = seller_result['count'] if seller_result else 0
        
        cursor.execute("SELECT COUNT(*) as count FROM users WHERE UPPER(user_type) = 'RIDER'")
        rider_result = cursor.fetchone()
        backup_riders = rider_result['count'] if rider_result else 0
        
        # Use backup counts if main counts are 0
        if total_buyers == 0 and backup_buyers > 0:
            total_buyers = backup_buyers
        if total_sellers == 0 and backup_sellers > 0:
            total_sellers = backup_sellers
        if total_riders == 0 and backup_riders > 0:
            total_riders = backup_riders
            
        print(f"DEBUG: Final counts - Buyers: {total_buyers}, Sellers: {total_sellers}, Riders: {total_riders}")
        
    except Exception as e:
        print(f"Error fetching user counts: {e}")
        total_buyers = total_sellers = total_riders = 0

    # Calculate total sales (from orders marked as 'Received')
    try:
        cursor.execute("""
            SELECT SUM(total_price) AS total_sales
            FROM orders
            WHERE status = 'Received'
        """)
        sales_result = cursor.fetchone()
        total_sales = sales_result['total_sales'] if sales_result and sales_result['total_sales'] else 0
    except Exception as e:
        print(f"Error fetching sales data: {e}")
        total_sales = 0

    # Calculate 5% platform sales fee
    platform_sales = total_sales * 0.05 if total_sales else 0

    # Get pending approvals count (both pending users and pending sellers)
    try:
        cursor.execute("SELECT COUNT(*) as count FROM pending_users")
        pending_users_result = cursor.fetchone()
        pending_users_count = pending_users_result['count'] if pending_users_result else 0
        
        cursor.execute("SELECT COUNT(*) as count FROM pending_sellers WHERE status = 'pending'")
        pending_sellers_result = cursor.fetchone()
        pending_sellers_count = pending_sellers_result['count'] if pending_sellers_result else 0
        
        pending_approvals = pending_users_count + pending_sellers_count
    except Exception as e:
        print(f"Error fetching pending approvals: {e}")
        pending_approvals = 0

    # Debug information
    print(f"DEBUG Dashboard Stats:")
    print(f"  Total Buyers: {total_buyers}")
    print(f"  Total Sellers: {total_sellers}")
    print(f"  Total Riders: {total_riders}")
    print(f"  Total Users: {total_buyers + total_sellers + total_riders}")
    print(f"  Pending Users: {pending_users_count if 'pending_users_count' in locals() else 0}")
    print(f"  Pending Sellers: {pending_sellers_count if 'pending_sellers_count' in locals() else 0}")
    print(f"  Total Pending Approvals: {pending_approvals}")
    print(f"  Platform Sales: {platform_sales}")

    # Get total orders
    try:
        cursor.execute("SELECT COUNT(*) as count FROM orders")
        orders_result = cursor.fetchone()
        total_orders = orders_result['count'] if orders_result else 0
    except Exception as e:
        print(f"Error fetching total orders: {e}")
        total_orders = 0
    
    # Get total products
    try:
        cursor.execute("SELECT COUNT(*) as count FROM products")
        products_result = cursor.fetchone()
        total_products = products_result['count'] if products_result else 0
    except Exception as e:
        print(f"Error fetching total products: {e}")
        total_products = 0
    
    # Get total revenue (sum of all completed orders)
    try:
        cursor.execute("""
            SELECT SUM(total_price) AS total_revenue
            FROM orders
            WHERE status IN ('Received', 'Delivered', 'Completed')
        """)
        revenue_result = cursor.fetchone()
        total_revenue = revenue_result['total_revenue'] if revenue_result and revenue_result['total_revenue'] else 0
    except Exception as e:
        print(f"Error fetching total revenue: {e}")
        total_revenue = 0
    
    # Calculate platform commission (5% from sellers + 5% from riders on completed orders)
    # This matches the calculation in admin_reports_analytics
    try:
        cursor.execute("""
            SELECT 
                SUM(CAST(total_price AS DECIMAL(10,2)) * 0.05) as seller_commission,
                SUM(50.00 * 0.05) as rider_commission
            FROM orders
            WHERE status IN ('Delivered', 'Completed', 'Received', 'delivered', 'completed', 'received')
        """)
        commission_result = cursor.fetchone()
        seller_commission = float(commission_result['seller_commission']) if commission_result and commission_result['seller_commission'] else 0.0
        rider_commission = float(commission_result['rider_commission']) if commission_result and commission_result['rider_commission'] else 0.0
        total_platform_commission = seller_commission + rider_commission
    except Exception as e:
        print(f"Error fetching platform commission: {e}")
        total_platform_commission = 0.0
    
    # Get total issues
    try:
        cursor.execute("SELECT COUNT(*) as count FROM order_issues")
        issues_result = cursor.fetchone()
        total_issues = issues_result['count'] if issues_result else 0
    except Exception as e:
        print(f"Error fetching total issues: {e}")
        total_issues = 0

    cursor.close()
    connection.close()

    return render_template('admin_dashboard.html',
                           total_users=total_buyers + total_sellers + total_riders,
                           total_orders=total_orders,
                           total_platform_commission=total_platform_commission,
                           total_revenue=total_revenue,
                           total_products=total_products,
                           total_issues=total_issues,
                           pending_approvals=pending_approvals,
                           platform_sales=platform_sales)

@app.route('/debug_user_counts')
def debug_user_counts():
    """Debug route to check user counts"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    
    try:
        # Get all users with their types
        cursor.execute("SELECT id, first_name, last_name, email, user_type FROM users ORDER BY user_type")
        all_users = cursor.fetchall()
        
        # Get counts by type
        cursor.execute("SELECT user_type, COUNT(*) as count FROM users GROUP BY user_type")
        type_counts = cursor.fetchall()
        
        # Get total count
        cursor.execute("SELECT COUNT(*) as total FROM users")
        total_result = cursor.fetchone()
        
        cursor.close()
        connection.close()
        
        html = f"""
        <h2>User Counts Debug</h2>
        <h3>Total Users: {total_result['total'] if total_result else 0}</h3>
        
        <h3>Counts by Type:</h3>
        <ul>
        """
        
        for type_count in type_counts:
            html += f"<li>{type_count['user_type']}: {type_count['count']}</li>"
        
        html += """
        </ul>
        
        <h3>All Users:</h3>
        <table border="1" style="border-collapse: collapse;">
        <tr><th>ID</th><th>Name</th><th>Email</th><th>Type</th></tr>
        """
        
        for user in all_users:
            html += f"""
            <tr>
                <td>{user['id']}</td>
                <td>{user['first_name']} {user['last_name']}</td>
                <td>{user['email']}</td>
                <td>{user['user_type']}</td>
            </tr>
            """
        
        html += """
        </table>
        <br>
        <a href="/admin_dashboard">Back to Dashboard</a>
        """
        
        return html
        
    except Exception as e:
        cursor.close()
        connection.close()
        return f"Error: {e}"

@app.route('/api/seller_contributions')
def seller_contributions():
    sort_order = request.args.get('sort', 'desc')  # Default to descending order
    search_query = request.args.get('search', '').lower()  # Get search query
    order_clause = "DESC" if sort_order == 'desc' else "ASC"

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Calculate seller contributions (5% of their total sales)
    query = f"""
        SELECT seller_email, SUM(total_price) * 0.05 AS total_contribution
        FROM orders
        WHERE status = 'Received'
        GROUP BY seller_email
    """

    # Filter by email if search query is provided
    if search_query:
        query += f" HAVING LOWER(seller_email) LIKE '%{search_query}%'"
    
    query += f" ORDER BY total_contribution {order_clause}"

    cursor.execute(query)
    sellers = cursor.fetchall()

    cursor.close()
    connection.close()

    return jsonify(sellers)

@app.route('/api/user_counts')
def user_counts():
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("SELECT user_type, COUNT(*) as count FROM users GROUP BY user_type")
    data = cursor.fetchall()

    cursor.close()
    connection.close()

    return jsonify(data)

@app.route('/pending_sellers', methods=['GET'])
def pending_sellers_dashboard():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Retrieve the search query and status filter
    search_email = request.args.get('search_email', '')
    status_filter = request.args.get('status', 'all')  # all, pending, approved, rejected

    # Build the query based on filters
    base_query = 'SELECT * FROM pending_sellers'
    conditions = []
    params = []

    # Add email search condition
    if search_email:
        conditions.append('email LIKE %s')
        params.append(f"%{search_email}%")

    # Add status filter condition
    if status_filter and status_filter != 'all':
        conditions.append('status = %s')
        params.append(status_filter)

    # Combine conditions
    if conditions:
        query = base_query + ' WHERE ' + ' AND '.join(conditions)
    else:
        query = base_query

    # Add ordering
    query += ' ORDER BY created_at DESC'

    cursor.execute(query, params)
    sellers = cursor.fetchall()
    
    # Add flash message if no results found
    if not sellers and (search_email or status_filter != 'all'):
        if search_email and status_filter != 'all':
            flash(f'🔍 No sellers found matching email: "{search_email}" with status: "{status_filter}"', 'info')
        elif search_email:
            flash(f'🔍 No sellers found matching email: "{search_email}"', 'info')
        elif status_filter != 'all':
            flash(f'🔍 No sellers found with status: "{status_filter}"', 'info')

    cursor.close()
    conn.close()
    return render_template('pending_sellers.html', sellers=sellers, current_status=status_filter)

@app.route('/reject_seller/<int:seller_id>', methods=['POST'])
def reject_seller(seller_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get seller details before updating status
        cursor.execute('SELECT first_name, last_name, email, business_name FROM pending_sellers WHERE id = %s', (seller_id,))
        seller = cursor.fetchone()
        
        if seller:
            # Get rejection reason from request
            rejection_reason = request.json.get('rejection_reason', 'Application does not meet our requirements') if request.is_json else 'Application does not meet our requirements'
            
            # Send rejection email notification
            email_sent = send_seller_rejection_email(
                seller['email'], 
                seller['first_name'], 
                seller['business_name'],
                rejection_reason
            )
            
            if email_sent:
                print(f"Rejection email sent successfully to {seller['email']}")
            else:
                print(f"Failed to send rejection email to {seller['email']}")
            
            # Update the seller status to 'rejected' instead of deleting
            cursor.execute('''
                UPDATE pending_sellers 
                SET status = 'rejected', rejection_reason = %s, updated_at = CURRENT_TIMESTAMP 
                WHERE id = %s
            ''', (rejection_reason, seller_id))
            db.commit()
            
            # No flash message needed - frontend will handle notifications
            
            cursor.close()
            db.close()
            return jsonify({'success': True, 'message': 'Seller rejected and notified via email'})
        else:
            cursor.close()
            db.close()
            return jsonify({'success': False, 'error': 'Seller not found'})
        
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'error': str(err)})

@app.route('/api/seller_documents/<int:seller_id>')
def get_seller_documents(seller_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get seller info and documents
        cursor.execute('''
            SELECT first_name, last_name, business_name, business_type,
                   valid_id_path, dti_path, bir_path, business_permit_path
            FROM pending_sellers WHERE id = %s
        ''', (seller_id,))
        
        result = cursor.fetchone()
        cursor.close()
        db.close()
        
        if result:
            return jsonify({
                'success': True,
                'seller_info': {
                    'first_name': result['first_name'],
                    'last_name': result['last_name'],
                    'business_name': result['business_name'],
                    'business_type': result['business_type']
                },
                'documents': {
                    'valid_id_path': result['valid_id_path'],
                    'dti_path': result['dti_path'],
                    'bir_path': result['bir_path'],
                    'business_permit_path': result['business_permit_path']
                }
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Seller not found'
            })
            
    except mysql.connector.Error as err:
        return jsonify({
            'success': False,
            'error': f'Database error: {str(err)}'
        })

@app.route('/api/user_documents/<int:user_id>')
def get_user_documents(user_id):
    """API endpoint to get user documents"""
    try:
        print(f"Getting documents for user ID: {user_id}")  # Debug log
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get user info and documents
        cursor.execute('''
            SELECT first_name, last_name, email, phone_number, address, user_type, valid_id_path,
                   vehicle_type, vehicle_model, vehicle_plate_number, vehicle_year_model,
                   or_cr_path, nbi_clearance_path
            FROM pending_users WHERE id = %s
        ''', (user_id,))
        
        result = cursor.fetchone()
        print(f"Query result: {result}")  # Debug log
        cursor.close()
        db.close()
        
        if result:
            valid_id_path = result['valid_id_path']
            
            # If no valid_id_path exists, use test image for development
            if not valid_id_path:
                valid_id_path = 'test-id.jpg'
            
            # Generate multiple path variations for frontend to try
            path_variations = []
            if valid_id_path:
                base_filename = os.path.basename(valid_id_path)
                path_variations = [
                    f"/static/uploads/ids/{base_filename}",
                    f"/uploads/ids/{base_filename}",
                    f"/static/uploads/{base_filename}",
                    f"/uploads/{base_filename}",
                    f"/{valid_id_path}" if not valid_id_path.startswith('/') else valid_id_path
                ]
            
            # Generate path variations for rider documents
            or_cr_variations = []
            nbi_variations = []
            
            if result.get('or_cr_path'):
                or_cr_filename = os.path.basename(result['or_cr_path'])
                or_cr_variations = [
                    f"/static/uploads/rider_docs/{or_cr_filename}",
                    f"/uploads/rider_docs/{or_cr_filename}",
                    f"/static/uploads/{or_cr_filename}",
                    f"/{result['or_cr_path']}" if not result['or_cr_path'].startswith('/') else result['or_cr_path']
                ]
            
            if result.get('nbi_clearance_path'):
                nbi_filename = os.path.basename(result['nbi_clearance_path'])
                nbi_variations = [
                    f"/static/uploads/rider_docs/{nbi_filename}",
                    f"/uploads/rider_docs/{nbi_filename}",
                    f"/static/uploads/{nbi_filename}",
                    f"/{result['nbi_clearance_path']}" if not result['nbi_clearance_path'].startswith('/') else result['nbi_clearance_path']
                ]
            
            return jsonify({
                'success': True,
                'user': {
                    'first_name': result['first_name'],
                    'last_name': result['last_name'],
                    'email': result['email'],
                    'phone_number': result.get('phone_number'),
                    'address': result.get('address'),
                    'user_type': result['user_type'],
                    'vehicle_type': result.get('vehicle_type'),
                    'vehicle_model': result.get('vehicle_model'),
                    'vehicle_plate_number': result.get('vehicle_plate_number'),
                    'vehicle_year_model': result.get('vehicle_year_model')
                },
                'documents': {
                    'valid_id_path': valid_id_path,
                    'path_variations': path_variations,
                    'or_cr_path': result.get('or_cr_path'),
                    'or_cr_variations': or_cr_variations,
                    'nbi_clearance_path': result.get('nbi_clearance_path'),
                    'nbi_variations': nbi_variations
                }
            })
        else:
            return jsonify({
                'success': False,
                'error': 'User not found'
            })
            
    except Exception as err:
        print(f"Error in get_user_documents: {err}")  # Debug log
        return jsonify({
            'success': False,
            'error': f'Error: {str(err)}'
        })

@app.route('/api/approved_user_documents/<int:user_id>')
def get_approved_user_documents(user_id):
    """API endpoint to get documents for approved users"""
    try:
        print(f"Getting documents for approved user ID: {user_id}")
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get user info and documents from main users table
        cursor.execute('''
            SELECT first_name, last_name, email, phone_number, address, user_type, business_name, business_type,
                   valid_id_path, dti_path, bir_path, business_permit_path,
                   vehicle_type, vehicle_model, vehicle_plate_number, vehicle_year_model,
                   or_cr_path, nbi_clearance_path
            FROM users WHERE id = %s
        ''', (user_id,))
        
        result = cursor.fetchone()
        print(f"Query result: {result}")
        cursor.close()
        db.close()
        
        if result:
            # Generate path variations for each document type
            def generate_path_variations(file_path, doc_type):
                if not file_path:
                    return []
                
                base_filename = os.path.basename(file_path)
                return [
                    f"/static/uploads/{doc_type}s/{base_filename}",
                    f"/uploads/{doc_type}s/{base_filename}",
                    f"/static/uploads/{base_filename}",
                    f"/uploads/{base_filename}",
                    f"/{file_path}" if not file_path.startswith('/') else file_path
                ]
            
            documents = {
                'valid_id_path': result['valid_id_path'],
                'dti_path': result['dti_path'],
                'bir_path': result['bir_path'],
                'business_permit_path': result['business_permit_path'],
                'or_cr_path': result['or_cr_path'],
                'nbi_clearance_path': result['nbi_clearance_path'],
                'valid_id_variations': generate_path_variations(result['valid_id_path'], 'id'),
                'dti_variations': generate_path_variations(result['dti_path'], 'dti'),
                'bir_variations': generate_path_variations(result['bir_path'], 'bir'),
                'business_permit_variations': generate_path_variations(result['business_permit_path'], 'permit'),
                'or_cr_variations': generate_path_variations(result['or_cr_path'], 'rider_doc'),
                'nbi_variations': generate_path_variations(result['nbi_clearance_path'], 'rider_doc')
            }
            
            return jsonify({
                'success': True,
                'user': {
                    'first_name': result['first_name'],
                    'last_name': result['last_name'],
                    'email': result['email'],
                    'phone_number': result.get('phone_number'),
                    'address': result.get('address'),
                    'user_type': result['user_type'],
                    'business_name': result['business_name'],
                    'business_type': result['business_type'],
                    'vehicle_type': result.get('vehicle_type'),
                    'vehicle_model': result.get('vehicle_model'),
                    'vehicle_plate_number': result.get('vehicle_plate_number'),
                    'vehicle_year_model': result.get('vehicle_year_model')
                },
                'documents': documents
            })
        else:
            return jsonify({
                'success': False,
                'error': 'User not found'
            })
            
    except Exception as err:
        print(f"Error in get_approved_user_documents: {err}")
        return jsonify({
            'success': False,
            'error': f'Error: {str(err)}'
        })

@app.route('/api/user_details/<int:user_id>')
def get_user_details_api(user_id):
    """API endpoint to get user details for viewing/editing"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if user:
            return jsonify({
                'success': True,
                'user': user
            })
        else:
            return jsonify({
                'success': False,
                'error': 'User not found'
            })
            
    except Exception as err:
        return jsonify({
            'success': False,
            'error': f'Database error: {str(err)}'
        })

@app.route('/api/update_user', methods=['POST'])
def update_user_api():
    """API endpoint to update user details"""
    try:
        user_id = request.form.get('user_id')
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        email = request.form.get('email')
        phone_number = request.form.get('phone_number')
        address = request.form.get('address')
        user_type = request.form.get('user_type')
        
        if not user_id:
            return jsonify({
                'success': False,
                'error': 'User ID is required'
            })
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Update the user in the database
        cursor.execute('''UPDATE users 
                         SET first_name=%s, last_name=%s, email=%s, phone_number=%s, 
                             address=%s, user_type=%s 
                         WHERE id=%s''', 
                      (first_name, last_name, email, phone_number, address, user_type, user_id))
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'User updated successfully'
        })
        
    except Exception as err:
        return jsonify({
            'success': False,
            'error': f'Database error: {str(err)}'
        })

@app.route('/api/get_user_name')
def get_user_name():
    """API endpoint to get user's full name by email"""
    try:
        email = request.args.get('email')
        
        if not email:
            return jsonify({
                'success': False,
                'error': 'Email is required'
            })
        
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Get user's name from database
        cursor.execute('''SELECT first_name, last_name, business_name, user_type 
                         FROM users 
                         WHERE email = %s''', (email,))
        
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if user:
            # For sellers, prefer business name if available
            if user['user_type'] == 'Seller' and user.get('business_name'):
                name = user['business_name']
            else:
                name = f"{user['first_name']} {user['last_name']}"
            
            return jsonify({
                'success': True,
                'name': name,
                'user_type': user['user_type']
            })
        else:
            return jsonify({
                'success': False,
                'error': 'User not found'
            })
        
    except Exception as err:
        return jsonify({
            'success': False,
            'error': f'Database error: {str(err)}'
        })

# Routes to serve uploaded files
@app.route('/static/uploads/<path:filename>')
def serve_uploaded_file(filename):
    """Serve uploaded files from the uploads directory"""
    return serve_file_from_uploads(filename)

@app.route('/uploads/<path:filename>')
def serve_uploads_file(filename):
    """Alternative route for uploaded files"""
    return serve_file_from_uploads(filename)

def serve_file_from_uploads(filename):
    """Helper function to serve files from various upload directories"""
    try:
        print(f"Attempting to serve file: {filename}")
        
        # Try different upload directories
        upload_dirs = [
            os.path.join(BASE_DIR, 'static', 'uploads'),
            os.path.join(BASE_DIR, 'static', 'images', 'uploads'),
            'static/uploads',
            'static/images/uploads'
        ]
        
        for upload_dir in upload_dirs:
            # Handle nested paths (like ids/filename.jpg)
            full_path = os.path.join(upload_dir, filename)
            abs_path = os.path.abspath(full_path)
            
            print(f"Checking path: {abs_path}")
            
            if os.path.exists(abs_path) and os.path.isfile(abs_path):
                print(f"✅ Serving file from: {abs_path}")
                # Get the directory and filename for send_from_directory
                directory = os.path.dirname(abs_path)
                file_name = os.path.basename(abs_path)
                return send_from_directory(directory, file_name)
        
        # If file not found in any directory, return 404
        print(f"❌ File not found: {filename}")
        print(f"Searched in directories: {upload_dirs}")
        return "File not found", 404
        
    except Exception as e:
        print(f"Error serving file {filename}: {e}")
        return f"Error serving file: {str(e)}", 500

@app.route('/view_documents/<int:seller_id>')
def view_documents(seller_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        cursor.execute('SELECT bir_path, dti_path, business_permit_path, valid_id_path FROM pending_sellers WHERE id = %s', (seller_id,))
        documents = cursor.fetchone()
        
        cursor.close()
        db.close()
        
        if documents:
            # Verify that the files exist
            for doc_type in ['bir_path', 'dti_path', 'business_permit_path', 'valid_id_path']:
                if documents[doc_type]:
                    file_path = os.path.join(app.config['UPLOAD_FOLDER'], documents[doc_type])
                    if not os.path.exists(file_path):
                        flash(f'{doc_type.replace("_path", "").upper()} document file not found!', 'error')
                        return redirect(url_for('pending_sellers_dashboard'))
            
            return render_template('view_documents.html', documents=documents)
        else:
            flash('Documents not found!', 'error')
            return redirect(url_for('pending_sellers_dashboard'))
            
    except mysql.connector.Error as err:
        flash(f"Database error: {err}", 'error')
        return redirect(url_for('pending_sellers_dashboard'))

@app.route('/approve/<int:seller_id>', methods=['POST'])
def approve_seller(seller_id):
    print(f"DEBUG: Starting approval process for seller ID: {seller_id}")
    
    # Check if user is admin
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        print("DEBUG: Access denied - not admin")
        flash('❌ Access denied. Admin privileges required.', 'error')
        return redirect(url_for('pending_sellers_dashboard'))
    
    db = None
    cursor = None
    
    try:
        print("DEBUG: Connecting to database")
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        print("DEBUG: Database connected successfully")

        # Fetch seller details from pending_sellers
        print(f"DEBUG: Fetching seller with ID: {seller_id}")
        cursor.execute('SELECT * FROM pending_sellers WHERE id = %s', (seller_id,))
        seller = cursor.fetchone()

        if not seller:
            print("DEBUG: Seller not found")
            return jsonify({'success': False, 'error': 'Seller not found in the pending list'})

        print(f"DEBUG: Found seller: {seller['first_name']} {seller['last_name']} ({seller['email']})")
        seller_name = f"{seller['first_name']} {seller['last_name']}"
        
        # Check if seller already exists in users table
        print("DEBUG: Checking if seller already exists in users table")
        cursor.execute('SELECT id FROM users WHERE email = %s', (seller['email'],))
        existing_user = cursor.fetchone()
        
        if existing_user:
            print("DEBUG: Seller already exists in users table")
            # Remove from pending_sellers
            cursor.execute('DELETE FROM pending_sellers WHERE id = %s', (seller_id,))
            db.commit()
            return jsonify({'success': False, 'error': f'{seller_name} is already registered as a user'})
        
        # Insert the seller into users table with document paths
        print("DEBUG: Inserting seller into users table")
        cursor.execute('''INSERT INTO users (first_name, last_name, email, phone_number, address, password, user_type,
                          business_name, business_type, valid_id_path, dti_path, bir_path, business_permit_path)
                          VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)''',
                       (seller['first_name'], seller['last_name'], seller['email'],
                        seller['phone_number'], seller['address'], seller['password'],
                        'Seller', seller.get('business_name'), seller.get('business_type'),
                        seller.get('valid_id_path'), seller.get('dti_path'), 
                        seller.get('bir_path'), seller.get('business_permit_path')))
        print("DEBUG: Seller inserted into users table successfully")
        
        # Delete from pending_sellers
        print("DEBUG: Removing seller from pending_sellers")
        cursor.execute('DELETE FROM pending_sellers WHERE id = %s', (seller_id,))
        
        # Commit all changes
        print("DEBUG: Committing changes")
        db.commit()
        print("DEBUG: Changes committed successfully")
        
        # Send email notification (optional)
        try:
            business_name = seller.get('business_name', f"{seller['first_name']} {seller['last_name']}'s Business")
            send_seller_approval_email(seller['email'], seller['first_name'], business_name)
            print("DEBUG: Approval email sent")
        except Exception as email_err:
            print(f"DEBUG: Email sending failed (non-critical): {email_err}")
        
        # Success - return JSON response
        print(f"DEBUG: Approval successful for {seller_name}")
        return jsonify({'success': True, 'message': f'{seller_name} successfully approved'})
        
    except mysql.connector.Error as db_err:
        print(f"DEBUG: Database error: {db_err}")
        print(f"DEBUG: Error code: {db_err.errno}")
        print(f"DEBUG: SQL state: {db_err.sqlstate}")
        if db:
            db.rollback()
        return jsonify({'success': False, 'error': f'Database Error: {str(db_err)}'})
        
    except Exception as e:
        print(f"DEBUG: General error: {e}")
        import traceback
        traceback.print_exc()
        if db:
            db.rollback()
        return jsonify({'success': False, 'error': f'Error approving seller: {str(e)}'})
        
    finally:
        # Clean up database connections
        if cursor:
            cursor.close()
            print("DEBUG: Cursor closed")
        if db:
            db.close()
            print("DEBUG: Database connection closed")

@app.route('/test-flash')
def test_flash():
    """Test route to check if flash messages work"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    flash('✅ Test success message!', 'success')
    flash('❌ Test error message!', 'error')
    flash('⚠️ Test warning message!', 'warning')
    return redirect(url_for('pending_sellers_dashboard'))

@app.route('/test-approve-simple')
def test_approve_simple():
    """Test route that just sets a success message"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    flash('✅ Test Seller successfully approved!', 'success')
    print("DEBUG: Test success message set")
    return redirect(url_for('pending_sellers_dashboard'))

@app.route('/simple-approve/<int:seller_id>')
def simple_approve(seller_id):
    """Simple approval test without database operations"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get seller name
        cursor.execute('SELECT first_name, last_name FROM pending_sellers WHERE id = %s', (seller_id,))
        seller = cursor.fetchone()
        
        if seller:
            seller_name = f"{seller['first_name']} {seller['last_name']}"
            flash(f'✅ {seller_name} successfully approved!', 'success')
            print(f"DEBUG: Simple approval success message set for {seller_name}")
        else:
            flash('❌ Seller not found!', 'error')
        
        cursor.close()
        db.close()
        
    except Exception as e:
        flash(f'❌ Error: {str(e)}', 'error')
        print(f"DEBUG: Simple approval error: {e}")
    
    return redirect(url_for('pending_sellers_dashboard'))

@app.route('/test-approve/<int:seller_id>')
def test_approve(seller_id):
    """Test route to check seller data before approval"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Test database connection
        cursor.execute('SELECT 1 as test')
        test_result = cursor.fetchone()
        
        # Check users table structure
        cursor.execute('DESCRIBE users')
        users_columns = cursor.fetchall()
        
        # Fetch seller details from pending_sellers
        cursor.execute('SELECT * FROM pending_sellers WHERE id = %s', (seller_id,))
        seller = cursor.fetchone()
        
        cursor.close()
        db.close()
        
        result = f"""
        <h2>Database Test Results for Seller ID {seller_id}</h2>
        <h3>Database Connection:</h3>
        <p>✅ Connected successfully: {test_result}</p>
        
        <h3>Users Table Structure:</h3>
        <table border="1">
        <tr><th>Field</th><th>Type</th><th>Null</th><th>Key</th><th>Default</th><th>Extra</th></tr>
        """
        
        for col in users_columns:
            result += f"<tr><td>{col['Field']}</td><td>{col['Type']}</td><td>{col['Null']}</td><td>{col['Key']}</td><td>{col['Default']}</td><td>{col['Extra']}</td></tr>"
        
        result += "</table>"
        
        if seller:
            result += f"""
            <h3>Seller Data:</h3>
            <pre>{seller}</pre>
            """
        else:
            result += f"<h3>❌ No seller found with ID {seller_id}</h3>"
            
        result += f'<p><a href="/pending_sellers">Back to Pending Sellers</a></p>'
        return result
            
    except Exception as e:
        import traceback
        return f"<h2>Error: {str(e)}</h2><pre>{traceback.format_exc()}</pre>"

@app.route('/debug-approve/<int:seller_id>')
def debug_approve(seller_id):
    """Debug route to test approve function without database changes"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return "Access denied"
    
    try:
        print(f"DEBUG: Testing approval process for seller ID: {seller_id}")
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Fetch seller details from pending_sellers
        cursor.execute('SELECT * FROM pending_sellers WHERE id = %s', (seller_id,))
        seller = cursor.fetchone()

        if seller:
            print(f"DEBUG: Found seller: {seller['first_name']} {seller['last_name']} ({seller['email']})")
            
            # Test if seller already exists in users table
            cursor.execute('SELECT id FROM users WHERE email = %s', (seller['email'],))
            existing_user = cursor.fetchone()
            
            result = f"""
            <h2>Debug Approval Test for Seller ID {seller_id}</h2>
            <h3>Seller Data:</h3>
            <pre>{seller}</pre>
            
            <h3>Existing User Check:</h3>
            <p>Email: {seller['email']}</p>
            <p>Already exists in users table: {'Yes' if existing_user else 'No'}</p>
            {f'<p>Existing user ID: {existing_user["id"]}</p>' if existing_user else ''}
            
            <h3>Test Insert Query:</h3>
            <p>Would insert: {seller['first_name']}, {seller['last_name']}, {seller['email']}, {seller['phone_number']}, {seller['address']}, [password], Seller</p>
            """
            
            if existing_user:
                result += "<p style='color: orange;'>⚠️ This seller already exists in the users table!</p>"
            else:
                result += "<p style='color: green;'>✅ This seller can be inserted into users table.</p>"
                
        else:
            result = f"<h2>❌ No seller found with ID {seller_id}</h2>"
        
        cursor.close()
        db.close()
        result += f'<p><a href="/pending_sellers">Back to Pending Sellers</a></p>'
        return result
        
    except Exception as e:
        import traceback
        return f"<h2>Error: {str(e)}</h2><pre>{traceback.format_exc()}</pre>"

@app.route('/update/<int:user_id>', methods=['GET', 'POST'])
def update_user(user_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        # Fetch the form data
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        email = request.form.get('email')
        phone_number = request.form.get('phone_number')
        address = request.form.get('address')
        user_type = request.form.get('user_type')

        # Update the user in the database
        cursor.execute('''UPDATE users 
                         SET first_name=%s, last_name=%s, email=%s, phone_number=%s, 
                             address=%s, user_type=%s 
                         WHERE id=%s''', 
                      (first_name, last_name, email, phone_number, address, user_type, user_id))
        conn.commit()
        flash('User updated successfully!', 'success')
        return redirect(url_for('admin_users'))

    # If GET request, fetch user information
    cursor.execute('SELECT * FROM users WHERE id=%s', (user_id,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    return render_template('edit_user.html', user=user)

@app.route('/delete/<int:user_id>', methods=['POST'])
def delete_user(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Delete from archive table instead of users table
    cursor.execute('DELETE FROM archive WHERE id = %s', (user_id,))
    conn.commit()
    
    cursor.close()
    conn.close()
    return jsonify({'success': True})

@app.route('/archive_accounts', methods=['GET'])
def archive_accounts():
    # Connect to the database
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Get the search query from the URL parameter
    search_email = request.args.get('search_email', '')

    # If there's a search query, filter the archived accounts by email
    if search_email:
        cursor.execute("SELECT * FROM archive WHERE email LIKE %s", (f"%{search_email}%",))
    else:
        cursor.execute("SELECT * FROM archive")  # Retrieve all archived accounts if no search

    archived_users = cursor.fetchall()

    conn.close()
    return render_template('archive.html', users=archived_users)


@app.route('/archive/<int:user_id>', methods=['POST'])
def archive_account(user_id):
    # Connect to the database
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Retrieve the user to be archived
    cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
    user = cursor.fetchone()

    if user:
        # Insert the user into the archive table
        cursor.execute("""
            INSERT INTO archive (id, first_name, last_name, password, email, phone_number, address, user_type, bir, dti, tin)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (user['id'], user['first_name'], user['last_name'], user['password'], user['email'],
              user['phone_number'], user['address'], user['user_type'], user['bir'], user['dti'], user['tin']))

        # Delete the user from the users table
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        conn.commit()

    else:
        flash("User not found.", "error")

    conn.close()
    return redirect(url_for('admin_dashboard'))

@app.route('/restore/<int:user_id>', methods=['POST'])
def restore_account(user_id):
    # Connect to the database
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # Retrieve the archived user to be restored
    cursor.execute("SELECT * FROM archive WHERE id = %s", (user_id,))
    archived_user = cursor.fetchone()

    if archived_user:
        # Insert the user back into the users table
        cursor.execute("""
            INSERT INTO users (id, first_name, last_name, password, email, phone_number, address, user_type, bir, dti, tin)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (archived_user['id'], archived_user['first_name'], archived_user['last_name'],
              archived_user['password'], archived_user['email'], archived_user['phone_number'],
              archived_user['address'], archived_user['user_type'], archived_user['bir'],
              archived_user['dti'], archived_user['tin']))

        # Delete the user from the archive table
        cursor.execute("DELETE FROM archive WHERE id = %s", (user_id,))
        conn.commit()

    else:
        flash("Archived user not found.", "error")

    conn.close()
    return redirect(url_for('archive_accounts'))

#----------------------------------------------------------------------
                         #ADMIN REPORTS & ANALYTICS
#----------------------------------------------------------------------

@app.route('/admin_reports_analytics')
def admin_reports_analytics():
    """Render the admin reports and analytics page"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        flash('Access denied. Admin privileges required.', 'danger')
        return redirect(url_for('login'))
    
    return render_template('admin_reports_analytics.html')

@app.route('/print_layout')
def print_layout():
    """Render the print layout page"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        flash('Access denied. Admin privileges required.', 'danger')
        return redirect(url_for('login'))
    
    return render_template('print_layout.html')

@app.route('/api/admin/dashboard_charts')
def admin_dashboard_charts():
    """API endpoint to provide chart data for admin dashboard"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return jsonify({'error': 'Unauthorized'}), 401
    
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)
    
    try:
        # Get last 12 months data
        from datetime import datetime, timedelta
        from calendar import monthrange
        
        # Calculate date range for last 12 months
        end_date = datetime.now()
        
        # Helper function to add months
        def add_months(date, months):
            month = date.month - 1 + months
            year = date.year + month // 12
            month = month % 12 + 1
            day = min(date.day, monthrange(year, month)[1])
            return date.replace(year=year, month=month, day=day)
        
        start_date = add_months(end_date, -11)
        
        # Initialize data structures
        months = []
        revenue_data = []
        commission_data = []
        
        # Generate month labels
        current_month = start_date
        for i in range(12):
            month_label = current_month.strftime('%b %Y')
            months.append(month_label)
            
            # Get revenue for this month
            cursor.execute("""
                SELECT 
                    COALESCE(SUM(CAST(total_price AS DECIMAL(10,2))), 0) as monthly_revenue
                FROM orders
                WHERE status IN ('Delivered', 'Completed', 'Received', 'delivered', 'completed', 'received')
                AND YEAR(date) = %s AND MONTH(date) = %s
            """, (current_month.year, current_month.month))
            
            revenue_result = cursor.fetchone()
            monthly_revenue = float(revenue_result['monthly_revenue']) if revenue_result and revenue_result['monthly_revenue'] else 0.0
            revenue_data.append(monthly_revenue)
            
            # Get commission for this month (5% from sellers + 5% from riders)
            cursor.execute("""
                SELECT 
                    COALESCE(SUM(CAST(total_price AS DECIMAL(10,2)) * 0.05), 0) as seller_commission,
                    COALESCE(SUM(50.00 * 0.05), 0) as rider_commission
                FROM orders
                WHERE status IN ('Delivered', 'Completed', 'Received', 'delivered', 'completed', 'received')
                AND YEAR(date) = %s AND MONTH(date) = %s
            """, (current_month.year, current_month.month))
            
            commission_result = cursor.fetchone()
            seller_comm = float(commission_result['seller_commission']) if commission_result and commission_result['seller_commission'] else 0.0
            rider_comm = float(commission_result['rider_commission']) if commission_result and commission_result['rider_commission'] else 0.0
            monthly_commission = seller_comm + rider_comm
            commission_data.append(monthly_commission)
            
            # Move to next month
            current_month = add_months(current_month, 1)
        
        # Get top selling categories
        cursor.execute("""
            SELECT 
                p.category,
                SUM(CAST(o.quantity AS UNSIGNED)) as total_sold
            FROM orders o
            JOIN products p ON o.product_id = p.id
            WHERE o.status IN ('Delivered', 'Completed', 'Received', 'delivered', 'completed', 'received')
            AND p.category IS NOT NULL
            GROUP BY p.category
            ORDER BY total_sold DESC
            LIMIT 8
        """)
        
        categories_result = cursor.fetchall()
        category_labels = []
        category_values = []
        
        for cat in categories_result:
            category_labels.append(cat['category'] if cat['category'] else 'Uncategorized')
            category_values.append(int(cat['total_sold']) if cat['total_sold'] else 0)
        
        # Get order status distribution
        cursor.execute("""
            SELECT 
                status,
                COUNT(*) as count
            FROM orders
            GROUP BY status
            ORDER BY count DESC
        """)
        
        status_result = cursor.fetchall()
        status_labels = []
        status_values = []
        
        # Map status names to more readable labels
        status_map = {
            'Pending': 'Pending',
            'pending': 'Pending',
            'Processing': 'Processing',
            'processing': 'Processing',
            'Shipped': 'Shipped',
            'shipped': 'Shipped',
            'Out for Delivery': 'Out for Delivery',
            'out for delivery': 'Out for Delivery',
            'Delivered': 'Delivered',
            'delivered': 'Delivered',
            'Completed': 'Completed',
            'completed': 'Completed',
            'Received': 'Received',
            'received': 'Received',
            'Cancelled': 'Cancelled',
            'cancelled': 'Cancelled'
        }
        
        for status in status_result:
            status_name = status['status'] if status['status'] else 'Unknown'
            mapped_status = status_map.get(status_name, status_name)
            status_labels.append(mapped_status)
            status_values.append(int(status['count']) if status['count'] else 0)
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'revenue': {
                'labels': months,
                'values': revenue_data
            },
            'commission': {
                'labels': months,
                'values': commission_data
            },
            'categories': {
                'labels': category_labels,
                'values': category_values
            },
            'orderStatus': {
                'labels': status_labels,
                'values': status_values
            }
        })
        
    except Exception as e:
        print(f"Error fetching dashboard chart data: {e}")
        import traceback
        traceback.print_exc()
        
        try:
            cursor.close()
            connection.close()
        except:
            pass
        
        # Return empty data instead of error to prevent chart breaking
        return jsonify({
            'revenue': {
                'labels': [],
                'values': []
            },
            'commission': {
                'labels': [],
                'values': []
            },
            'categories': {
                'labels': [],
                'values': []
            },
            'orderStatus': {
                'labels': [],
                'values': []
            },
            'error': str(e)
        }), 200

@app.route('/api/admin/analytics')
def admin_analytics_api():
    """API endpoint to provide analytics data"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return jsonify({'error': 'Unauthorized'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get date range from query parameters (optional)
        from_date = request.args.get('from_date')
        to_date = request.args.get('to_date')
        
        # Build date filter
        date_filter = ""
        date_params = []
        if from_date and to_date:
            date_filter = " AND DATE(o.date) BETWEEN %s AND %s"
            date_params = [from_date, to_date]
        
        # 1. Get key metrics
        # Total orders
        cursor.execute(f"SELECT COUNT(*) as total FROM orders o WHERE 1=1{date_filter}", date_params)
        total_orders = cursor.fetchone()['total']
        
        # Total revenue (only completed orders)
        cursor.execute(f"""
            SELECT COALESCE(SUM(total_price), 0) as total 
            FROM orders o 
            WHERE status = 'Received'{date_filter}
        """, date_params)
        total_revenue = float(cursor.fetchone()['total'])
        
        # Total users
        cursor.execute("SELECT COUNT(*) as total FROM users")
        total_users = cursor.fetchone()['total']
        
        # Total products
        cursor.execute("SELECT COUNT(*) as total FROM products")
        total_products = cursor.fetchone()['total']
        
        # 2. Sales data for chart (last 30 days or date range)
        if from_date and to_date:
            cursor.execute("""
                SELECT DATE(date) as order_date, COALESCE(SUM(total_price), 0) as daily_sales
                FROM orders
                WHERE status = 'Received' AND DATE(date) BETWEEN %s AND %s
                GROUP BY DATE(date)
                ORDER BY order_date
            """, [from_date, to_date])
        else:
            cursor.execute("""
                SELECT DATE(date) as order_date, COALESCE(SUM(total_price), 0) as daily_sales
                FROM orders
                WHERE status = 'Received' AND date >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
                GROUP BY DATE(date)
                ORDER BY order_date
            """)
        
        sales_data = cursor.fetchall()
        sales_labels = [row['order_date'].strftime('%Y-%m-%d') for row in sales_data]
        sales_values = [float(row['daily_sales']) for row in sales_data]
        
        # 3. Order status distribution (matching seller order statuses)
        cursor.execute(f"""
            SELECT 
                CASE 
                    WHEN LOWER(status) = 'pending' THEN 'Pending'
                    WHEN LOWER(status) = 'confirmed' THEN 'Confirmed'
                    WHEN LOWER(status) IN ('for pickup', 'ready for pickup') THEN 'For Pickup'
                    WHEN LOWER(status) IN ('shipped', 'heading to seller') THEN 'Shipped'
                    WHEN LOWER(status) = 'delivered' THEN 'Delivered'
                    WHEN LOWER(status) IN ('completed', 'received') THEN 'Completed'
                    WHEN LOWER(status) = 'cancelled' THEN 'Cancelled'
                    WHEN LOWER(status) = 'rejected' THEN 'Rejected'
                    ELSE status
                END as normalized_status,
                COUNT(*) as count
            FROM orders o
            WHERE 1=1{date_filter}
            GROUP BY normalized_status
        """, date_params)
        
        status_data = cursor.fetchall()
        status_map = {
            'Pending': 0,
            'Confirmed': 0,
            'For Pickup': 0,
            'Shipped': 0,
            'Delivered': 0,
            'Completed': 0,
            'Cancelled': 0,
            'Rejected': 0
        }
        
        for row in status_data:
            normalized_status = row['normalized_status']
            if normalized_status in status_map:
                status_map[normalized_status] = row['count']
        
        order_status = [
            status_map['Pending'],
            status_map['Confirmed'],
            status_map['For Pickup'],
            status_map['Shipped'],
            status_map['Delivered'],
            status_map['Completed'],
            status_map['Cancelled'],
            status_map['Rejected']
        ]
        
        # 4. Top products
        cursor.execute(f"""
            SELECT p.name, COUNT(o.id) as sales, COALESCE(SUM(o.total_price), 0) as revenue
            FROM orders o
            JOIN products p ON o.product_id = p.id
            WHERE o.status = 'Received'{date_filter}
            GROUP BY p.id, p.name
            ORDER BY revenue DESC
            LIMIT 5
        """, date_params)
        
        top_products = []
        for row in cursor.fetchall():
            top_products.append({
                'name': row['name'],
                'sales': row['sales'],
                'revenue': float(row['revenue'])
            })
        
        # 5. Top sellers
        cursor.execute(f"""
            SELECT o.seller_email, COUNT(o.id) as orders, COALESCE(SUM(o.total_price), 0) as revenue
            FROM orders o
            WHERE o.status = 'Received'{date_filter}
            GROUP BY o.seller_email
            ORDER BY revenue DESC
            LIMIT 5
        """, date_params)
        
        top_sellers = []
        for row in cursor.fetchall():
            top_sellers.append({
                'name': row['seller_email'],
                'orders': row['orders'],
                'revenue': float(row['revenue'])
            })
        
        # 6. Inventory and Products Analytics
        # First ensure is_active column exists
        try:
            cursor.execute("ALTER TABLE products ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE")
            connection.commit()
        except:
            pass
        
        cursor.execute("""
            SELECT 
                p.id,
                p.name as product_name,
                p.seller_email,
                p.category,
                CASE 
                    WHEN COALESCE(p.is_active, 1) = 1 THEN 'Active'
                    ELSE 'Inactive'
                END as status,
                COALESCE(p.sold, 0) as units_sold,
                p.quantity as stock,
                COALESCE(AVG(r.rating), 0) as avg_rating,
                p.is_active,
                p.flagged_at,
                p.flag_reason
            FROM products p
            LEFT JOIN reviews r ON p.id = r.product_id
            GROUP BY p.id, p.name, p.seller_email, p.category, p.sold, p.quantity, p.is_active, p.flagged_at, p.flag_reason
            ORDER BY units_sold DESC
        """)
        
        inventory_products = []
        for idx, row in enumerate(cursor.fetchall(), 1):
            inventory_products.append({
                'no': idx,
                'product_name': row['product_name'],
                'seller_name': row['seller_email'],
                'category': row['category'],
                'status': row['status'],
                'units_sold': int(row['units_sold']),
                'stock': int(row['stock']) if row['stock'] else 0,
                'rating': round(float(row['avg_rating']), 1),
                'is_active': bool(row['is_active']) if row['is_active'] is not None else True,
                'is_flagged': bool(row['flagged_at']),
                'flagged_at': row['flagged_at'].strftime('%b %d, %Y at %I:%M %p') if row['flagged_at'] else None
            })
        
        # 7. Seller Performance Reports
        # First, ensure the columns exist
        try:
            cursor.execute("ALTER TABLE products ADD COLUMN IF NOT EXISTS is_flagged BOOLEAN DEFAULT FALSE")
            cursor.execute("ALTER TABLE products ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE")
            connection.commit()
        except:
            pass  # Columns might already exist
        
        cursor.execute("""
            SELECT 
                u.email,
                COALESCE(u.business_name, CONCAT(u.first_name, ' ', u.last_name)) as seller_name,
                COALESCE(prod_stats.total_products, 0) as total_products,
                COALESCE(order_stats.total_orders, 0) as total_orders,
                COALESCE(order_stats.completed_orders, 0) as completed_orders,
                COALESCE(order_stats.cancelled_orders, 0) as cancelled_orders,
                COALESCE(order_stats.total_revenue, 0) as total_revenue,
                COALESCE(prod_stats.flagged_products, 0) as flagged_products,
                COALESCE(prod_stats.deactivated_products, 0) as deactivated_products
            FROM users u
            LEFT JOIN (
                SELECT 
                    seller_email,
                    COUNT(*) as total_products,
                    SUM(CASE 
                        WHEN (COALESCE(is_flagged, 0) = 1 OR flag_reason IS NOT NULL) 
                        THEN 1 
                        ELSE 0 
                    END) as flagged_products,
                    SUM(CASE WHEN COALESCE(is_active, 1) = 0 THEN 1 ELSE 0 END) as deactivated_products
                FROM products
                GROUP BY seller_email
            ) prod_stats ON u.email = prod_stats.seller_email
            LEFT JOIN (
                SELECT 
                    seller_email,
                    COUNT(*) as total_orders,
                    SUM(CASE WHEN status IN ('Received', 'Completed', 'Delivered') THEN 1 ELSE 0 END) as completed_orders,
                    SUM(CASE WHEN status = 'Cancelled' THEN 1 ELSE 0 END) as cancelled_orders,
                    SUM(CASE WHEN status IN ('Received', 'Completed', 'Delivered') THEN CAST(total_price AS DECIMAL(10,2)) ELSE 0 END) as total_revenue
                FROM orders
                GROUP BY seller_email
            ) order_stats ON u.email = order_stats.seller_email
            WHERE u.user_type = 'Seller'
            ORDER BY total_revenue DESC
        """)
        
        seller_performance = []
        for idx, row in enumerate(cursor.fetchall(), 1):
            seller_performance.append({
                'no': idx,
                'seller_name': row['seller_name'],
                'email': row['email'],
                'total_products': int(row['total_products']) if row['total_products'] else 0,
                'total_orders': int(row['total_orders']) if row['total_orders'] else 0,
                'completed_orders': int(row['completed_orders']) if row['completed_orders'] else 0,
                'cancelled_orders': int(row['cancelled_orders']) if row['cancelled_orders'] else 0,
                'total_revenue': float(row['total_revenue']),
                'flagged_products': int(row['flagged_products']) if row['flagged_products'] else 0,
                'deactivated_products': int(row['deactivated_products']) if row['deactivated_products'] else 0
            })
        
        # 8. Rider/Delivery Analytics
        try:
            cursor.execute("""
                SELECT 
                    u.email,
                    CONCAT(u.first_name, ' ', u.last_name) as rider_name,
                    u.vehicle_type,
                    u.vehicle_plate_number,
                    COALESCE(delivery_stats.total_deliveries, 0) as total_deliveries,
                    COALESCE(delivery_stats.successful_deliveries, 0) as successful_deliveries,
                    COALESCE(delivery_stats.failed_deliveries, 0) as failed_deliveries,
                    COALESCE(delivery_stats.total_earnings, 0) as total_earnings
                FROM users u
                LEFT JOIN (
                    SELECT 
                        rider_email,
                        COUNT(*) as total_deliveries,
                        SUM(CASE WHEN status IN ('Delivered', 'Completed', 'Received') THEN 1 ELSE 0 END) as successful_deliveries,
                        SUM(CASE WHEN status = 'Cancelled' THEN 1 ELSE 0 END) as failed_deliveries,
                        SUM(CASE 
                            WHEN status IN ('Delivered', 'Completed', 'Received') 
                            THEN (50.00 - (50.00 * 0.05))
                            ELSE 0 
                        END) as total_earnings
                    FROM orders
                    WHERE rider_email IS NOT NULL AND rider_email != ''
                    GROUP BY rider_email
                ) delivery_stats ON u.email = delivery_stats.rider_email
                WHERE u.user_type = 'Rider'
                ORDER BY total_deliveries DESC
            """)
            
            rider_analytics = []
            for idx, row in enumerate(cursor.fetchall(), 1):
                rider_analytics.append({
                    'no': idx,
                    'rider_name': row['rider_name'],
                    'email': row['email'],
                    'vehicle_type': row['vehicle_type'] if row['vehicle_type'] else 'N/A',
                    'plate_number': row['vehicle_plate_number'] if row['vehicle_plate_number'] else 'N/A',
                    'total_deliveries': int(row['total_deliveries']) if row['total_deliveries'] else 0,
                    'successful_deliveries': int(row['successful_deliveries']) if row['successful_deliveries'] else 0,
                    'failed_deliveries': int(row['failed_deliveries']) if row['failed_deliveries'] else 0,
                    'total_earnings': float(row['total_earnings'])
                })
        except Exception as rider_error:
            print(f"Error fetching rider analytics: {rider_error}")
            rider_analytics = []
        
        # 9. Buyer Activity & Behavior Insights
        try:
            print("Fetching buyer insights...")
            cursor.execute("""
                SELECT 
                    u.email,
                    CONCAT(u.first_name, ' ', u.last_name) as buyer_name,
                    COALESCE(order_stats.total_orders, 0) as total_orders,
                    COALESCE(order_stats.total_spend, 0) as total_spend,
                    COALESCE(order_stats.avg_order_value, 0) as avg_order_value,
                    order_stats.last_order_date,
                    COALESCE(cart_stats.cart_items, 0) as browsing_activity,
                    CASE 
                        WHEN COALESCE(cart_stats.cart_items, 0) > 0 AND COALESCE(order_stats.total_orders, 0) > 0
                        THEN ((COALESCE(cart_stats.cart_items, 0) - COALESCE(order_stats.total_orders, 0)) / COALESCE(cart_stats.cart_items, 0) * 100)
                        WHEN COALESCE(cart_stats.cart_items, 0) > 0 AND COALESCE(order_stats.total_orders, 0) = 0
                        THEN 100
                        ELSE 0
                    END as cart_abandon_rate,
                    COALESCE(wishlist_stats.wishlist_items, 0) as wishlist_items
                FROM users u
                LEFT JOIN (
                    SELECT 
                        email,
                        COUNT(*) as total_orders,
                        SUM(CAST(total_price AS DECIMAL(10,2))) as total_spend,
                        AVG(CAST(total_price AS DECIMAL(10,2))) as avg_order_value,
                        MAX(date) as last_order_date
                    FROM orders
                    WHERE status IN ('Delivered', 'Completed', 'Received')
                    GROUP BY email
                ) order_stats ON u.email = order_stats.email
                LEFT JOIN (
                    SELECT 
                        email,
                        COUNT(*) as cart_items
                    FROM cart
                    GROUP BY email
                ) cart_stats ON u.email = cart_stats.email
                LEFT JOIN (
                    SELECT 
                        user_id,
                        COUNT(*) as wishlist_items
                    FROM wishlist
                    GROUP BY user_id
                ) wishlist_stats ON u.id = wishlist_stats.user_id
                WHERE u.user_type = 'Buyer'
                ORDER BY COALESCE(order_stats.total_spend, 0) DESC
                LIMIT 50
            """)
            
            buyer_results = cursor.fetchall()
            print(f"Found {len(buyer_results)} buyers")
            
            buyer_insights = []
            for idx, row in enumerate(buyer_results, 1):
                try:
                    buyer_insights.append({
                        'no': idx,
                        'buyer_name': row['buyer_name'],
                        'email': row['email'],
                        'total_orders': int(row['total_orders']) if row['total_orders'] else 0,
                        'total_spend': float(row['total_spend']) if row['total_spend'] else 0.0,
                        'avg_order_value': float(row['avg_order_value']) if row['avg_order_value'] else 0.0,
                        'last_order_date': row['last_order_date'].strftime('%Y-%m-%d') if row['last_order_date'] else None,
                        'cart_items': int(row['browsing_activity']) if row['browsing_activity'] else 0,
                        'wishlist_items': int(row['wishlist_items']) if row['wishlist_items'] else 0
                    })
                except Exception as row_error:
                    print(f"Error processing buyer row {idx}: {row_error}")
                    print(f"Row data: {row}")
                    
            print(f"Successfully processed {len(buyer_insights)} buyer insights")
        except Exception as buyer_error:
            print(f"Error fetching buyer insights: {buyer_error}")
            import traceback
            traceback.print_exc()
            buyer_insights = []
        
        # 10. Promo Code Usage Analytics
        try:
            print("Fetching promo code analytics...")
            
            # Check if promotions table exists
            cursor.execute("SHOW TABLES LIKE 'promotions'")
            if not cursor.fetchone():
                print("WARNING: promotions table does not exist!")
                promo_code_analytics = []
            else:
                # Check if there are any promotions
                cursor.execute("SELECT COUNT(*) as total FROM promotions")
                promo_count = cursor.fetchone()['total']
                print(f"Total promotions in database: {promo_count}")
                
                cursor.execute("""
                    SELECT 
                        p.id,
                        p.code as promo_code,
                        p.type as discount_type,
                        p.discount_value,
                        p.start_date,
                        p.end_date,
                        COALESCE(usage_stats.total_uses, 0) as total_uses,
                        COALESCE(usage_stats.total_discount_given, 0) as total_discount_given
                    FROM promotions p
                    LEFT JOIN (
                        SELECT 
                            promotion_id,
                            COUNT(*) as total_uses,
                            SUM(discount_applied) as total_discount_given
                        FROM promotion_usage
                        GROUP BY promotion_id
                    ) usage_stats ON p.id = usage_stats.promotion_id
                    ORDER BY total_uses DESC, p.created_at DESC
                """)
                
                promo_results = cursor.fetchall()
                print(f"Found {len(promo_results)} promo codes")
                
                promo_code_analytics = []
                for idx, row in enumerate(promo_results, 1):
                    try:
                        promo_code_analytics.append({
                            'no': idx,
                            'promo_code': row['promo_code'],
                            'discount_type': row['discount_type'],
                            'discount_value': float(row['discount_value']) if row['discount_value'] else 0.0,
                            'start_date': row['start_date'].strftime('%Y-%m-%d') if row['start_date'] else None,
                            'end_date': row['end_date'].strftime('%Y-%m-%d') if row['end_date'] else None,
                            'total_uses': int(row['total_uses']) if row['total_uses'] else 0,
                            'total_discount_given': float(row['total_discount_given']) if row['total_discount_given'] else 0.0
                        })
                    except Exception as row_error:
                        print(f"Error processing promo code row {idx}: {row_error}")
                        print(f"Row data: {row}")
                        
                print(f"Successfully processed {len(promo_code_analytics)} promo code analytics")
        except Exception as promo_error:
            print(f"Error fetching promo code analytics: {promo_error}")
            import traceback
            traceback.print_exc()
            promo_code_analytics = []
        
        # 11. Platform Commission Summary Report
        try:
            print("Fetching platform commission data...")
            
            # First check if there are ANY orders at all
            cursor.execute("SELECT COUNT(*) as total FROM orders")
            total_orders_check = cursor.fetchone()['total']
            print(f"Total orders in database: {total_orders_check}")
            
            # Check orders by status
            cursor.execute("""
                SELECT status, COUNT(*) as count 
                FROM orders 
                GROUP BY status
            """)
            status_counts = cursor.fetchall()
            print(f"Orders by status: {status_counts}")
            
            cursor.execute("""
                SELECT 
                    o.id as order_id,
                    o.seller_email,
                    o.rider_email,
                    o.status,
                    CAST(o.total_price AS DECIMAL(10,2)) as order_total,
                    50.00 as delivery_fee,
                    CAST(o.total_price AS DECIMAL(10,2)) * 0.05 as seller_commission,
                    50.00 * 0.05 as rider_commission,
                    (CAST(o.total_price AS DECIMAL(10,2)) * 0.05) + (50.00 * 0.05) as total_platform_earnings,
                    DATE(o.date) as order_date,
                    DATE(COALESCE(o.received_at, o.delivered_at, o.date)) as date_completed
                FROM orders o
                WHERE o.status IN ('Delivered', 'Completed', 'Received', 'delivered', 'completed', 'received')
                ORDER BY o.date DESC
                LIMIT 100
            """)
            
            commission_results = cursor.fetchall()
            print(f"Found {len(commission_results)} commission records")
            
            if len(commission_results) == 0:
                print("WARNING: No completed orders found for platform commission report")
                print("This could mean:")
                print("1. No orders exist in the database")
                print("2. No orders have status 'Delivered', 'Completed', or 'Received'")
                print("3. Check your order statuses in the database")
            
            platform_commission = []
            for idx, row in enumerate(commission_results, 1):
                try:
                    platform_commission.append({
                        'no': idx,
                        'order_id': row['order_id'],
                        'seller_email': row['seller_email'],
                        'rider_email': row['rider_email'] if row['rider_email'] else 'N/A',
                        'order_total': float(row['order_total']) if row['order_total'] else 0.0,
                        'delivery_fee': float(row['delivery_fee']),
                        'seller_commission': float(row['seller_commission']) if row['seller_commission'] else 0.0,
                        'rider_commission': float(row['rider_commission']),
                        'total_platform_earnings': float(row['total_platform_earnings']) if row['total_platform_earnings'] else 0.0,
                        'order_date': row['order_date'].strftime('%Y-%m-%d') if row['order_date'] else None,
                        'date_completed': row['date_completed'].strftime('%Y-%m-%d') if row['date_completed'] else None
                    })
                except Exception as row_error:
                    print(f"Error processing commission row {idx}: {row_error}")
                    print(f"Row data: {row}")
                    
            print(f"Successfully processed {len(platform_commission)} platform commission records")
        except Exception as commission_error:
            print(f"Error fetching platform commission data: {commission_error}")
            import traceback
            traceback.print_exc()
            platform_commission = []
        
        # 12. Complaints & Issues Report
        try:
            print("Fetching complaints & issues data...")
            
            # Check if order_issues table exists
            cursor.execute("SHOW TABLES LIKE 'order_issues'")
            if not cursor.fetchone():
                print("WARNING: order_issues table does not exist!")
                complaints_issues = []
            else:
                # Check if there are any issues
                cursor.execute("SELECT COUNT(*) as total FROM order_issues")
                issues_count = cursor.fetchone()['total']
                print(f"Total issues in database: {issues_count}")
                
                cursor.execute("""
                    SELECT 
                        oi.id,
                        oi.order_id,
                        oi.reporter_email,
                        oi.reporter_role,
                        oi.reported_against_email,
                        oi.reported_against_role,
                        oi.issue_type,
                        oi.issue_description,
                        oi.status,
                        oi.created_at,
                        reporter.email as reporter_email_verified,
                        CONCAT(reporter.first_name, ' ', reporter.last_name) as reporter_name,
                        reporter.business_name as reporter_business_name,
                        against.email as against_email_verified,
                        CONCAT(against.first_name, ' ', against.last_name) as against_name,
                        against.business_name as against_business_name
                    FROM order_issues oi
                    LEFT JOIN users reporter ON oi.reporter_email = reporter.email
                    LEFT JOIN users against ON oi.reported_against_email = against.email
                    ORDER BY oi.created_at DESC
                    LIMIT 100
                """)
                
                issues_results = cursor.fetchall()
                print(f"Found {len(issues_results)} issues")
                
                complaints_issues = []
                for idx, row in enumerate(issues_results, 1):
                    try:
                        # Determine reported by display name (prefer business name for sellers)
                        if row['reporter_role'] == 'seller' and row['reporter_business_name']:
                            reported_by_display = row['reporter_business_name']
                        elif row['reporter_name']:
                            reported_by_display = row['reporter_name']
                        else:
                            reported_by_display = row['reporter_email']
                        
                        # Determine reported against display name
                        if row['reported_against_role'] == 'platform':
                            reported_against_display = 'Platform/System'
                            reported_against_email = 'N/A'
                        elif row['reported_against_role'] == 'seller' and row['against_business_name']:
                            reported_against_display = row['against_business_name']
                            reported_against_email = row['reported_against_email']
                        elif row['against_name']:
                            reported_against_display = row['against_name']
                            reported_against_email = row['reported_against_email']
                        elif row['reported_against_email']:
                            reported_against_display = row['reported_against_email']
                            reported_against_email = row['reported_against_email']
                        else:
                            reported_against_display = row['reported_against_role'].capitalize()
                            reported_against_email = 'N/A'
                        
                        complaints_issues.append({
                            'no': idx,
                            'order_id': row['order_id'] if row['order_id'] else None,
                            'reported_by': reported_by_display,
                            'reported_by_email': row['reporter_email'],
                            'reporter_role': row['reporter_role'].capitalize() if row['reporter_role'] else 'Unknown',
                            'reported_against': reported_against_display,
                            'reported_against_email': reported_against_email,
                            'reported_against_role': row['reported_against_role'].capitalize() if row['reported_against_role'] else 'Unknown',
                            'issue_type': row['issue_type'].replace('_', ' ').title() if row['issue_type'] else 'Other',
                            'description': row['issue_description'] if row['issue_description'] else 'No description provided',
                            'status': row['status'].replace('_', ' ').title() if row['status'] else 'Pending',
                            'date_submitted': row['created_at'].strftime('%Y-%m-%d %I:%M %p') if row['created_at'] else None
                        })
                    except Exception as row_error:
                        print(f"Error processing issue row {idx}: {row_error}")
                        print(f"Row data: {row}")
                        
                print(f"Successfully processed {len(complaints_issues)} complaints & issues")
        except Exception as issues_error:
            print(f"Error fetching complaints & issues data: {issues_error}")
            import traceback
            traceback.print_exc()
            complaints_issues = []
        
        cursor.close()
        connection.close()
        
        # Debug: Print data counts
        print(f"Analytics Data Summary:")
        print(f"  - Inventory Products: {len(inventory_products)}")
        print(f"  - Seller Performance: {len(seller_performance)}")
        print(f"  - Rider Analytics: {len(rider_analytics)}")
        print(f"  - Buyer Insights: {len(buyer_insights)}")
        print(f"  - Promo Code Analytics: {len(promo_code_analytics)}")
        print(f"  - Platform Commission: {len(platform_commission)}")
        print(f"  - Complaints & Issues: {len(complaints_issues)}")
        
        # Return all analytics data
        return jsonify({
            'totalOrders': total_orders,
            'totalRevenue': total_revenue,
            'totalUsers': total_users,
            'totalProducts': total_products,
            'salesData': {
                'labels': sales_labels,
                'values': sales_values
            },
            'orderStatus': order_status,
            'topProducts': top_products,
            'topSellers': top_sellers,
            'inventoryProducts': inventory_products,
            'sellerPerformance': seller_performance,
            'riderAnalytics': rider_analytics,
            'buyerInsights': buyer_insights,
            'promoCodeAnalytics': promo_code_analytics,
            'platformCommission': platform_commission,
            'complaintsIssues': complaints_issues
        })
        
    except Exception as e:
        print(f"Error in admin analytics API: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/admin_issue_reports')
def admin_issue_reports():
    """Admin page to view and manage customer issue reports"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        flash('Access denied. Admin privileges required.', 'danger')
        return redirect(url_for('login'))
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if order_issues table exists, create if not
        try:
            cursor.execute("SHOW TABLES LIKE 'order_issues'")
            if not cursor.fetchone():
                print("Creating order_issues table...")
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS order_issues (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        order_id INT NOT NULL,
                        reporter_role ENUM('buyer', 'seller', 'rider', 'admin') NOT NULL,
                        reporter_email VARCHAR(255) NOT NULL,
                        reported_against_role ENUM('buyer', 'seller', 'rider', 'platform', 'other') NOT NULL DEFAULT 'seller',
                        reported_against_email VARCHAR(255) NULL,
                        issue_type VARCHAR(100) NOT NULL,
                        issue_description TEXT NOT NULL,
                        status ENUM('pending', 'in_progress', 'resolved', 'closed') DEFAULT 'pending',
                        admin_response TEXT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        resolved_at TIMESTAMP NULL,
                        FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
                        INDEX idx_order_id (order_id),
                        INDEX idx_reporter_role (reporter_role),
                        INDEX idx_reporter_email (reporter_email),
                        INDEX idx_reported_against_role (reported_against_role),
                        INDEX idx_status (status),
                        INDEX idx_created_at (created_at)
                    )
                """)
                connection.commit()
                print("order_issues table created successfully")
        except Exception as table_error:
            print(f"Error checking/creating table: {table_error}")
        
        # Get filter parameters
        status_filter = request.args.get('status', '')
        report_against_filter = request.args.get('report_against', '')
        reporter_role_filter = request.args.get('reporter_role', '')
        search_query = request.args.get('search', '').strip()
        page = request.args.get('page', 1, type=int)
        per_page = 20
        
        # Build WHERE clause
        where_conditions = []
        params = []
        
        if status_filter:
            where_conditions.append("oi.status = %s")
            params.append(status_filter)
        
        if report_against_filter:
            where_conditions.append("oi.reported_against_role = %s")
            params.append(report_against_filter)
        
        if reporter_role_filter:
            where_conditions.append("oi.reporter_role = %s")
            params.append(reporter_role_filter)
        
        if search_query:
            where_conditions.append("""
                (oi.issue_description LIKE %s OR 
                 oi.reporter_email LIKE %s OR 
                 oi.reported_against_email LIKE %s OR 
                 o.name LIKE %s OR
                 oi.issue_type LIKE %s)
            """)
            search_param = f"%{search_query}%"
            params.extend([search_param] * 5)
        
        where_clause = " AND ".join(where_conditions) if where_conditions else "1=1"
        
        # Get total count for pagination
        cursor.execute(f"""
            SELECT COUNT(*) as total
            FROM order_issues oi
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE {where_clause}
        """, params)
        
        total_issues = cursor.fetchone()['total']
        total_pages = (total_issues + per_page - 1) // per_page
        
        # Get issue reports with pagination
        offset = (page - 1) * per_page
        cursor.execute(f"""
            SELECT 
                oi.*,
                o.name as product_name,
                o.total_price as order_total,
                o.date as order_date,
                o.status as order_status
            FROM order_issues oi
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE {where_clause}
            ORDER BY oi.created_at DESC
            LIMIT %s OFFSET %s
        """, params + [per_page, offset])
        
        issues = cursor.fetchall()
        
        # Get summary statistics
        cursor.execute("""
            SELECT 
                COUNT(*) as total_issues,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending_issues,
                SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) as in_progress_issues,
                SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) as resolved_issues,
                SUM(CASE WHEN reported_against_role = 'seller' THEN 1 ELSE 0 END) as seller_issues,
                SUM(CASE WHEN reported_against_role = 'rider' THEN 1 ELSE 0 END) as delivery_issues,
                SUM(CASE WHEN reported_against_role = 'buyer' THEN 1 ELSE 0 END) as buyer_issues,
                SUM(CASE WHEN reported_against_role = 'platform' THEN 1 ELSE 0 END) as platform_issues
            FROM order_issues
        """)
        
        stats = cursor.fetchone()
        
        cursor.close()
        connection.close()
        
        return render_template('admin_issue_reports.html', 
                             issues=issues,
                             stats=stats,
                             current_page=page,
                             total_pages=total_pages,
                             total_issues=total_issues,
                             status_filter=status_filter,
                             report_against_filter=report_against_filter,
                             reporter_role_filter=reporter_role_filter,
                             search_query=search_query)
        
    except Exception as e:
        print(f"Error in admin issue reports: {e}")
        flash('An error occurred while loading issue reports.', 'danger')
        return redirect(url_for('admin_dashboard'))

@app.route('/admin/issue/<int:issue_id>/details')
def admin_get_issue_details(issue_id):
    """Get detailed information about a specific issue"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get issue details with related order and customer information
        cursor.execute("""
            SELECT 
                oi.*,
                o.name as product_name,
                o.total_price as order_total,
                o.date as order_date,
                o.status as order_status,
                o.quantity,
                o.size,
                o.variations,
                o.email as buyer_email,
                o.seller_email,
                o.rider_email,
                reporter.first_name as reporter_first_name,
                reporter.last_name as reporter_last_name,
                reporter.phone_number as reporter_phone,
                buyer.first_name as buyer_first_name,
                buyer.last_name as buyer_last_name,
                buyer.phone_number as buyer_phone,
                seller.first_name as seller_first_name,
                seller.last_name as seller_last_name,
                seller.business_name as seller_business_name,
                seller.phone_number as seller_phone,
                rider.first_name as rider_first_name,
                rider.last_name as rider_last_name,
                rider.phone_number as rider_phone
            FROM order_issues oi
            LEFT JOIN orders o ON oi.order_id = o.id
            LEFT JOIN users reporter ON oi.reporter_email = reporter.email
            LEFT JOIN users buyer ON o.email = buyer.email
            LEFT JOIN users seller ON o.seller_email = seller.email
            LEFT JOIN users rider ON o.rider_email = rider.email
            WHERE oi.id = %s
        """, (issue_id,))
        
        issue = cursor.fetchone()
        
        if not issue:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Issue not found'}), 404
        
        # Safely format the response with proper null handling
        try:
            reporter_name = f"{issue.get('reporter_first_name', '') or ''} {issue.get('reporter_last_name', '') or ''}".strip()
        except:
            reporter_name = 'N/A'
        
        try:
            buyer_name = f"{issue.get('buyer_first_name', '') or ''} {issue.get('buyer_last_name', '') or ''}".strip()
        except:
            buyer_name = 'N/A'
        
        try:
            created_at_str = issue['created_at'].strftime('%B %d, %Y at %I:%M %p') if issue.get('created_at') else 'N/A'
        except:
            created_at_str = 'N/A'
        
        try:
            updated_at_str = issue['updated_at'].strftime('%B %d, %Y at %I:%M %p') if issue.get('updated_at') else 'N/A'
        except:
            updated_at_str = 'N/A'
        
        try:
            resolved_at_str = issue['resolved_at'].strftime('%B %d, %Y at %I:%M %p') if issue.get('resolved_at') else None
        except:
            resolved_at_str = None
        
        try:
            order_date_str = issue['order_date'].strftime('%B %d, %Y') if issue.get('order_date') else 'N/A'
        except:
            order_date_str = 'N/A'
        
        try:
            order_total_val = float(issue.get('order_total', 0)) if issue.get('order_total') else 0
        except:
            order_total_val = 0
        
        # Format seller name
        try:
            seller_name = issue.get('seller_business_name') or f"{issue.get('seller_first_name', '') or ''} {issue.get('seller_last_name', '') or ''}".strip()
        except:
            seller_name = 'N/A'
        
        # Format rider name
        try:
            rider_name = f"{issue.get('rider_first_name', '') or ''} {issue.get('rider_last_name', '') or ''}".strip()
        except:
            rider_name = 'N/A'
        
        # Format the response
        issue_data = {
            'id': issue.get('id', 0),
            'order_id': issue.get('order_id', 0),
            'reporter_role': issue.get('reporter_role', 'N/A'),
            'reporter_email': issue.get('reporter_email', 'N/A'),
            'reporter_name': reporter_name or 'N/A',
            'reporter_phone': issue.get('reporter_phone') or 'N/A',
            'reported_against_role': issue.get('reported_against_role', 'N/A'),
            'reported_against_email': issue.get('reported_against_email') or 'N/A',
            'customer_email': issue.get('buyer_email', 'N/A'),
            'customer_name': buyer_name or 'N/A',
            'customer_phone': issue.get('buyer_phone') or 'N/A',
            'seller_email': issue.get('seller_email', 'N/A'),
            'seller_name': seller_name or 'N/A',
            'seller_phone': issue.get('seller_phone') or 'N/A',
            'rider_email': issue.get('rider_email') or 'N/A',
            'rider_name': rider_name or 'Not Assigned',
            'rider_phone': issue.get('rider_phone') or 'N/A',
            'report_against': issue.get('reported_against_role', 'N/A'),  # For backward compatibility
            'issue_type': issue.get('issue_type', 'N/A'),
            'issue_description': issue.get('issue_description', 'N/A'),
            'status': issue.get('status', 'pending'),
            'admin_response': issue.get('admin_response') or '',
            'created_at': created_at_str,
            'updated_at': updated_at_str,
            'resolved_at': resolved_at_str,
            'product_name': issue.get('product_name') or 'N/A',
            'order_total': order_total_val,
            'order_date': order_date_str,
            'order_status': issue.get('order_status') or 'N/A',
            'quantity': issue.get('quantity') or 'N/A',
            'size': issue.get('size') or 'N/A',
            'variations': issue.get('variations') or 'N/A'
        }
        
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'issue': issue_data})
        
    except Exception as e:
        print(f"Error fetching issue details: {e}")
        import traceback
        traceback.print_exc()
        
        # Try to close connections if they exist
        try:
            if 'cursor' in locals():
                cursor.close()
            if 'connection' in locals():
                connection.close()
        except:
            pass
        
        return jsonify({'success': False, 'message': f'Internal server error: {str(e)}'}), 500

@app.route('/admin/issue/<int:issue_id>/update-status', methods=['POST'])
def admin_update_issue_status(issue_id):
    """Update the status of an issue report"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    try:
        new_status = request.json.get('status')
        admin_response = request.json.get('admin_response', '')
        
        if new_status not in ['pending', 'in_progress', 'resolved', 'closed']:
            return jsonify({'success': False, 'message': 'Invalid status'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get issue details before updating (for notifications)
        cursor.execute("""
            SELECT oi.*, o.name as product_name, o.id as order_id,
                   reporter.first_name as reporter_first_name, 
                   reporter.last_name as reporter_last_name
            FROM order_issues oi
            LEFT JOIN orders o ON oi.order_id = o.id
            LEFT JOIN users reporter ON oi.reporter_email = reporter.email
            WHERE oi.id = %s
        """, (issue_id,))
        
        issue = cursor.fetchone()
        
        if not issue:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Issue not found'}), 404
        
        # Update issue status
        update_fields = ['status = %s', 'updated_at = NOW()']
        params = [new_status]
        
        if admin_response:
            update_fields.append('admin_response = %s')
            params.append(admin_response)
        
        if new_status == 'resolved':
            update_fields.append('resolved_at = NOW()')
        
        params.append(issue_id)
        
        cursor.execute(f"""
            UPDATE order_issues 
            SET {', '.join(update_fields)}
            WHERE id = %s
        """, params)
        
        connection.commit()
        cursor.close()
        connection.close()
        
        # Send notifications to reporter (buyer/seller/rider who reported the issue)
        reporter_email = issue.get('reporter_email')
        reporter_name = f"{issue.get('reporter_first_name', '')} {issue.get('reporter_last_name', '')}".strip() or 'User'
        reporter_role = issue.get('reporter_role', 'user')
        
        print(f"📧 Reporter Email: {reporter_email}")
        print(f"👤 Reporter Role: {reporter_role}")
        print(f"📝 Reporter Name: {reporter_name}")
        
        if reporter_email:
            try:
                # Send email notification
                send_issue_status_update_email(
                    customer_email=reporter_email,
                    customer_name=reporter_name,
                    issue_id=issue_id,
                    issue_type=issue.get('issue_type', 'Issue'),
                    product_name=issue.get('product_name', 'Product'),
                    new_status=new_status,
                    admin_response=admin_response
                )
            except Exception as email_error:
                print(f"❌ Error sending email notification: {email_error}")
            
            try:
                print(f"🔔 Calling create_issue_status_notification for: {reporter_email}")
                # Create in-app notification
                create_issue_status_notification(
                    customer_email=reporter_email,
                    issue_id=issue_id,
                    issue_type=issue.get('issue_type', 'Issue'),
                    product_name=issue.get('product_name', 'Product'),
                    new_status=new_status,
                    admin_response=admin_response,
                    order_id=issue.get('order_id')
                )
            except Exception as notif_error:
                print(f"Error creating in-app notification: {notif_error}")
        
        return jsonify({'success': True, 'message': 'Issue status updated successfully'})
        
    except Exception as e:
        print(f"Error updating issue status: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': 'Internal server error'}), 500

@app.route('/admin/issue/<int:issue_id>/delete', methods=['POST'])
def admin_delete_issue(issue_id):
    """Delete an issue report"""
    if 'user_id' not in session or session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if issue exists
        cursor.execute("SELECT id FROM order_issues WHERE id = %s", (issue_id,))
        issue = cursor.fetchone()
        
        if not issue:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'message': 'Issue not found'}), 404
        
        # Delete the issue
        cursor.execute("DELETE FROM order_issues WHERE id = %s", (issue_id,))
        connection.commit()
        
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'message': 'Issue report deleted successfully'})
        
    except Exception as e:
        print(f"Error deleting issue: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': 'Internal server error'}), 500

#----------------------------------------------------------------------
                         #UPLOAD RELATED ROUTES
#----------------------------------------------------------------------

# Define where to save uploaded files
UPLOAD_FOLDER = 'static/images/uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/upload_image', methods=['POST'])
def upload_image():
    # Check if the POST request has the file part
    if 'product_image' not in request.files:
        flash('No file part', 'error')
        return redirect(request.url)

    file = request.files['product_image']

    # If user does not select a file, browser submits an empty file without a filename
    if file.filename == '':
        flash('No selected file', 'error')
        return redirect(request.url)

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        return redirect(url_for('add_new_product'))

    flash('Invalid file format. Only jpg, jpeg, and png allowed.', 'error')
    return redirect(request.url)
    
#----------------------------------------------------------------------
                         #BUYER RELATED ROUTES
#----------------------------------------------------------------------

@app.route('/cart')
def cart():
    if 'email' not in session:
        return redirect(url_for('login'))
    
    email = session['email']
    user_id = session.get('user_id')
    
    cart_items = []
    user_name = "User"
    db = None
    cursor = None
    
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get cart items with product images for color matching
        cursor.execute('''
            SELECT c.*, p.image as all_product_images 
            FROM cart c 
            LEFT JOIN products p ON c.product_id = p.id 
            WHERE c.email = %s
        ''', (email,))
        cart_items = cursor.fetchall()
        
        # Convert price and quantity to appropriate numeric types and process images
        for item in cart_items:
            item['price'] = float(item['price'])
            item['quantity'] = int(item['quantity'])
            
            # Get all product images for color matching
            all_images = item.get('all_product_images', '') or item.get('image', '')
            item['all_images'] = all_images
            
            # Set the display image - use the stored cart image (which should be color-specific)
            if item.get('image'):
                item['first_image'] = item['image'].strip()
            else:
                # Fallback to first product image
                images = [img.strip() for img in str(all_images).split(',') if img.strip()]
                item['first_image'] = images[0] if images else ''
        
        # Get user name for header
        if user_id:
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            if user_data:
                user_name = f"{user_data['first_name']} {user_data['last_name']}"
        
        # Add debug print
        print("Cart items:", cart_items)  # Check the structure of your cart items
        for item in cart_items:
            print(f"Item {item['id']}: image='{item.get('image')}', first_image='{item.get('first_image')}', variations='{item.get('variations')}'")
            
    except mysql.connector.Error as db_err:
        print(f"Database error in cart route: {db_err}")
        flash('Unable to load cart. Please try again later.', 'error')
        cart_items = []
    except Exception as e:
        print(f"General error in cart route: {str(e)}")
        flash('An error occurred while loading your cart.', 'error')
        cart_items = []
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()
    
    return render_template('cart.html', cart_items=cart_items, user_name=user_name, user_email=session.get('email', 'User'))

@app.route('/cart/delete_selected', methods=['POST'])
def delete_selected_items():
    selected_ids = request.json.get('ids')
    user_email = session.get('email')  # Get the email from session

    if not selected_ids:
        return jsonify({'success': False, 'error': 'No IDs provided for deletion'}), 400

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        # Delete items from cart for the current user only
        format_strings = ','.join(['%s'] * len(selected_ids))
        cursor.execute(f'DELETE FROM cart WHERE id IN ({format_strings}) AND email = %s', 
                      tuple(selected_ids + [user_email]))
        connection.commit()
        return jsonify({'success': True})
    except mysql.connector.Error as err:
        return jsonify({'success': False, 'error': str(err)}), 500
    finally:
        cursor.close()
        connection.close()

@app.route('/add-to-cart', methods=['POST'])
@app.route('/add_to_cart', methods=['POST'])
def add_to_cart():
    if 'email' not in session:
        return jsonify({'error': 'Please login first'}), 401

    user_email = session.get('email')

    try:
        # Try to get data from JSON first
        if request.is_json:
            data = request.get_json()
            product_id = data.get('product_id')
            product_name = data.get('product_name', '')
            product_price = data.get('product_price', '0')
            product_image = data.get('product_image', '')
            product_variation = data.get('product_variation', '')
            size = data.get('size', '')
            quantity = data.get('quantity', '1')
        else:
            # If not JSON, get from form data
            product_id = request.form.get('product_id')
            product_name = request.form.get('product_name', '')
            product_price = request.form.get('product_price', '0')
            product_image = request.form.get('product_image', '')
            product_variation = request.form.get('product_variation', '')
            size = request.form.get('size', '')
            quantity = request.form.get('quantity', '1')

        if not product_id:
            return jsonify({'error': 'Product ID is required'}), 400

        # Connect to the database
        db = get_db_connection()
        cursor = db.cursor()

        # Check current cart quantity
        cursor.execute('SELECT SUM(quantity) FROM cart WHERE email = %s', (user_email,))
        current_cart_quantity = cursor.fetchone()[0] or 0

        # Check cart limit
        if current_cart_quantity + int(quantity) > 20:
            cursor.close()
            db.close()
            return jsonify({'cartFull': True, 'error': 'Cart is full! Maximum 20 items allowed.'})

        # Get product details
        cursor.execute('SELECT seller_email, image FROM products WHERE id = %s', (product_id,))
        product_data = cursor.fetchone()

        if not product_data:
            cursor.close()
            db.close()
            return jsonify({'error': 'Product not found'}), 404

        seller_email, all_product_images = product_data
        # Use the product_id directly
        product_id_to_use = product_id
        
        # Use the specific image sent from frontend, or fall back to first image
        cart_image = product_image if product_image else (all_product_images.split(',')[0].strip() if all_product_images else '')

        # Debug: Print cart data being inserted
        print(f"DEBUG ADD_TO_CART - Product: {product_name}")
        print(f"DEBUG ADD_TO_CART - Size: '{size}'")
        print(f"DEBUG ADD_TO_CART - Variations: '{product_variation}'")
        
        # Add to cart
        cursor.execute(
            'INSERT INTO cart (email, name, price, quantity, variations, image, size, seller_email, product_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
            (user_email, product_name, product_price, quantity, product_variation, cart_image, size, seller_email, product_id_to_use)
        )
        db.commit()
        cursor.close()
        db.close()

        return jsonify({
            'success': True,
            'message': f"{product_name} has been added to your cart"
        })

    except Exception as e:
        print(f"Error adding to cart: {str(e)}")
        return jsonify({'error': 'Failed to add item to cart. Please try again.'}), 500

@app.route('/checkout_route', methods=['POST'])
def checkout_route():
    if 'email' not in session:
        return jsonify(success=False, error="Please login first"), 401

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        data = request.get_json()
        if not data or 'selected_ids' not in data:
            return jsonify(success=False, error="No items selected for checkout"), 400
            
        selected_ids = data['selected_ids']
        if not selected_ids:
            return jsonify(success=False, error="No items selected for checkout"), 400
            
        user_email = session['email']
        
        # Get cart items
        format_strings = ', '.join(['%s'] * len(selected_ids))
        cursor.execute(
            f"SELECT * FROM cart WHERE id IN ({format_strings}) AND email = %s",
            tuple(selected_ids + [user_email])
        )
        cart_items = cursor.fetchall()
        
        if not cart_items:
            return jsonify(success=False, error="No items found in cart"), 404

        # Clear existing checkout items for this user
        cursor.execute("DELETE FROM checkout WHERE email = %s", (user_email,))

        # Insert items into checkout
        for item in cart_items:
            try:
                # Debug: Print cart item data being transferred to checkout
                print(f"DEBUG CHECKOUT - Cart item: {item['name']}")
                print(f"DEBUG CHECKOUT - Cart size: '{item.get('size', '')}'")
                print(f"DEBUG CHECKOUT - Cart variations: '{item.get('variations', '')}'")
                
                # Check if product has free shipping promotion
                shipping_fee = 50  # Default shipping fee
                if item.get('product_id') and item.get('seller_email'):
                    cursor.execute("""
                        SELECT pr.type 
                        FROM promotions pr
                        LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
                        LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
                        LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
                        WHERE pr.seller_email = %s
                        AND pr.type = 'free_shipping'
                        AND pr.is_active = 1
                        AND CURDATE() BETWEEN pr.start_date AND pr.end_date
                        AND (pp.product_id = %s OR pc.category = (SELECT category FROM products WHERE id = %s))
                        LIMIT 1
                    """, (item['seller_email'], item['product_id'], item['product_id']))
                    free_shipping_promo = cursor.fetchone()
                    if free_shipping_promo:
                        shipping_fee = 0
                        print(f"DEBUG CHECKOUT - Free shipping applied for item: {item['name']}")
                
                cursor.execute(
                    """
                    INSERT INTO checkout (id, name, price, quantity, variations, image, size, email, address, seller_email, product_id, shipping_fee)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (item['id'], item['name'], item['price'], item['quantity'],
                     item['variations'], item['image'], item['size'], user_email, session.get('address', ''), item['seller_email'], item['product_id'], shipping_fee)
                )
            except mysql.connector.Error as err:
                connection.rollback()
                return jsonify(success=False, error=f"Error processing item {item['name']}: {str(err)}"), 500

        # Delete selected items from the cart
        cursor.execute(
            f"DELETE FROM cart WHERE id IN ({format_strings}) AND email = %s",
            tuple(selected_ids + [user_email])
        )

        connection.commit()
        
        # Set session flag to indicate this came from cart
        session['checkout_source'] = 'cart'
        
        return jsonify(success=True)

    except mysql.connector.Error as err:
        connection.rollback()
        return jsonify(success=False, error=f"Database error: {str(err)}"), 500
    except Exception as e:
        connection.rollback()
        return jsonify(success=False, error=f"Unexpected error: {str(e)}"), 500
    finally:
        if 'connection' in locals():
            cursor.close()
            connection.close()

@app.route('/checkout')
def checkout():
    user_email = session.get('email')
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Fetch checkout items with product images and promotional information
    cursor.execute('''
        SELECT c.*, p.image as all_product_images, p.price as original_price,
               p.category, p.seller_email as product_seller_email
        FROM checkout c 
        LEFT JOIN products p ON c.product_id = p.id 
        WHERE c.email = %s
    ''', (user_email,))
    checkout_items = cursor.fetchall()

    # Process items to ensure correct image selection and promotional pricing
    for item in checkout_items:
        try:
            # More robust price conversion
            price_val = item['price']
            if isinstance(price_val, str):
                price_val = price_val.strip()
                if price_val == '' or price_val.lower() == 'none':
                    item['price'] = 0.0
                else:
                    item['price'] = float(price_val)
            else:
                item['price'] = float(price_val) if price_val is not None else 0.0
            
            # More robust quantity conversion
            quantity_val = item['quantity']
            if isinstance(quantity_val, str):
                quantity_val = quantity_val.strip()
                if quantity_val == '' or quantity_val.lower() == 'none':
                    item['quantity'] = 0
                else:
                    item['quantity'] = int(quantity_val)
            else:
                item['quantity'] = int(quantity_val) if quantity_val is not None else 0
                
        except (ValueError, TypeError) as e:
            print(f"Error converting item data for item {item.get('id', 'unknown')}: {e}")
            # Set safe defaults if conversion fails
            item['price'] = 0.0
            item['quantity'] = 0
        
        # Check for active promotions for this product
        if item.get('product_id') and item.get('original_price'):
            try:
                # More robust conversion with string handling
                original_price_val = item['original_price']
                if isinstance(original_price_val, str):
                    original_price_val = original_price_val.strip()
                    if original_price_val == '' or original_price_val.lower() == 'none':
                        original_price = 0.0
                    else:
                        original_price = float(original_price_val)
                else:
                    original_price = float(original_price_val) if original_price_val is not None else 0.0
                
                current_price_val = item['price']
                if isinstance(current_price_val, str):
                    current_price_val = current_price_val.strip()
                    if current_price_val == '' or current_price_val.lower() == 'none':
                        current_price = 0.0
                    else:
                        current_price = float(current_price_val)
                else:
                    current_price = float(current_price_val) if current_price_val is not None else 0.0
                    
            except (ValueError, TypeError) as e:
                print(f"Error converting prices for item {item.get('id', 'unknown')}: {e}")
                # If conversion fails, set defaults
                original_price = 0.0
                current_price = 0.0
            
            # Get active promotions for this product
            active_promotion = get_active_promotions_for_product(
                item['product_id'], 
                item.get('product_seller_email', item.get('seller_email', '')), 
                item.get('category', '')
            )
            
            if active_promotion:
                promotion_type = active_promotion.get('type', '')
                
                # For price-affecting promotions (percentage, fixed)
                if promotion_type in ['percentage', 'fixed'] and current_price < original_price:
                    item['has_promotion'] = True
                    item['promotional_price'] = max(0.0, current_price)  # Ensure non-negative
                    item['discount_amount'] = max(0.0, original_price - current_price)  # Ensure non-negative
                    item['discount_percentage'] = round((item['discount_amount'] / original_price) * 100, 1) if original_price > 0 else 0
                    item['promotion_name'] = active_promotion.get('name', '') or ''
                    item['promotion_type'] = promotion_type
                # For non-price-affecting promotions (free_shipping, buy_one_get_one)
                elif promotion_type in ['free_shipping', 'buy_one_get_one']:
                    item['has_promotion'] = True
                    item['promotional_price'] = max(0.0, current_price)  # Same as original price
                    item['discount_amount'] = 0.0  # No price discount
                    item['discount_percentage'] = 0  # No percentage discount
                    item['promotion_name'] = active_promotion.get('name', '') or ''
                    item['promotion_type'] = promotion_type
                else:
                    # No valid promotion
                    item['has_promotion'] = False
                    item['promotional_price'] = max(0.0, current_price)  # Ensure non-negative
                    item['discount_amount'] = 0.0
                    item['discount_percentage'] = 0
                    item['promotion_name'] = ''
                    item['promotion_type'] = ''
            else:
                # No promotion
                item['has_promotion'] = False
                item['promotional_price'] = max(0.0, current_price)  # Ensure non-negative
                item['discount_amount'] = 0.0
                item['discount_percentage'] = 0
                item['promotion_name'] = ''
                item['promotion_type'] = ''
        else:
            # No promotional data available
            item['has_promotion'] = False
            item['promotional_price'] = item['price']
            item['discount_amount'] = 0
            item['discount_percentage'] = 0
            item['promotion_name'] = ''
            item['promotion_type'] = ''
        
        # Ensure original_price is always set for template formatting
        if not item.get('original_price'):
            item['original_price'] = item['price']
        
        # Final validation - ensure all numeric fields are actually numbers
        try:
            item['price'] = float(item['price']) if item['price'] is not None else 0.0
            item['quantity'] = int(item['quantity']) if item['quantity'] is not None else 0
            item['promotional_price'] = float(item.get('promotional_price', item['price'])) if item.get('promotional_price') is not None else float(item['price'])
            item['original_price'] = float(item.get('original_price', item['price'])) if item.get('original_price') is not None else float(item['price'])
            item['discount_amount'] = float(item.get('discount_amount', 0)) if item.get('discount_amount') is not None else 0.0
            item['discount_percentage'] = float(item.get('discount_percentage', 0)) if item.get('discount_percentage') is not None else 0.0
        except (ValueError, TypeError) as e:
            print(f"Final validation error for item {item.get('id', 'unknown')}: {e}")
            # Set absolute safe defaults
            item['price'] = 0.0
            item['quantity'] = 0
            item['promotional_price'] = 0.0
            item['original_price'] = 0.0
            item['discount_amount'] = 0.0
            item['discount_percentage'] = 0.0
        
        # Get all product images for color matching
        all_images = item.get('all_product_images', '') or item.get('image', '')
        
        # Determine the best image based on selected color (same logic as cart)
        selected_color = item.get('variations', '').split(',')[0].strip() if item.get('variations') else ''
        
        if all_images and selected_color:
            images = [img.strip() for img in str(all_images).split(',') if img.strip()]
            color_lower = selected_color.lower().strip()
            
            # Find image that matches the selected color
            best_image = images[0] if images else ''  # Default to first image
            
            for img in images:
                img_lower = img.lower().strip()
                # Check if color name is in image filename
                if (color_lower in img_lower or 
                    color_lower.replace(' ', '_') in img_lower or 
                    color_lower.replace(' ', '-') in img_lower or 
                    color_lower.replace(' ', '') in img_lower):
                    best_image = img
                    break
            
            # Update the image field to use the color-matched image
            item['image'] = best_image
            print(f"Checkout item {item['id']}: Selected color '{selected_color}' -> Image '{best_image}'")
        
        # Ensure image field is properly set
        if not item.get('image') and all_images:
            images = [img.strip() for img in str(all_images).split(',') if img.strip()]
            item['image'] = images[0] if images else ''

    # Calculate the total price using promotional pricing when available
    total_price = 0
    for item in checkout_items:
        try:
            # Use promotional price if available, otherwise use regular price
            price_to_use = item.get('promotional_price', item['price'])
            item_price = float(price_to_use) if price_to_use is not None else 0.0
            item_quantity = int(item['quantity']) if item['quantity'] is not None else 0
            total_price += item_price * item_quantity
        except (ValueError, TypeError):
            # Skip items with invalid pricing
            continue

    # Set default checkout source if not already set
    if 'checkout_source' not in session:
        session['checkout_source'] = 'cart'

    # Get user name for header display
    cursor.execute("SELECT first_name, last_name FROM users WHERE email = %s", (user_email,))
    user_data = cursor.fetchone()
    user_name = "User"  # Default fallback
    if user_data:
        user_name = f"{user_data['first_name']} {user_data['last_name']}"

    cursor.close()
    connection.close()

    # Calculate shipping fees
    shipping_fee = 0.0
    has_free_shipping = False
    
    # Check if any item has free shipping promotion
    for item in checkout_items:
        if item.get('promotion_type') == 'free_shipping':
            has_free_shipping = True
            print(f"DEBUG - Free shipping detected for item: {item.get('name', 'Unknown')}")
            break
    
    if not has_free_shipping:
        # Calculate shipping fee based on total order value
        # Standard shipping: ₱50 base fee + ₱10 per ₱500 of order value (max ₱200)
        base_shipping = 50.0
        if total_price > 0:
            additional_shipping = min(150.0, (total_price // 500) * 10)  # Max additional ₱150
            shipping_fee = base_shipping + additional_shipping
        else:
            shipping_fee = base_shipping
    
    # Calculate final total with shipping
    final_total = total_price + shipping_fee

    # Debug: Print checkout items data
    print("DEBUG - Checkout items being passed to template:")
    for i, item in enumerate(checkout_items):
        print(f"  Item {i+1}: {item.get('name', 'Unknown')}")
        print(f"    Price: {item.get('price')} (type: {type(item.get('price'))})")
        print(f"    Promotional Price: {item.get('promotional_price')} (type: {type(item.get('promotional_price'))})")
        print(f"    Original Price: {item.get('original_price')} (type: {type(item.get('original_price'))})")
        print(f"    Has Promotion: {item.get('has_promotion')}")
        print(f"    Promotion Type: {item.get('promotion_type')}")
        print(f"    Discount Amount: {item.get('discount_amount')} (type: {type(item.get('discount_amount'))})")
    
    print(f"DEBUG - Shipping calculation:")
    print(f"  Subtotal: ₱{total_price:.2f}")
    print(f"  Has Free Shipping: {has_free_shipping}")
    print(f"  Shipping Fee: ₱{shipping_fee:.2f}")
    print(f"  Final Total: ₱{final_total:.2f}")
    
    # Debug promotion types
    free_shipping_items = [item for item in checkout_items if item.get('promotion_type') == 'free_shipping']
    if free_shipping_items:
        print(f"  Free shipping items found: {len(free_shipping_items)}")
        for item in free_shipping_items:
            print(f"    - {item.get('name', 'Unknown')} (type: {item.get('promotion_type')})")

    return render_template('checkout.html', 
                         checkout_items=checkout_items, 
                         total_price=total_price,
                         shipping_fee=shipping_fee,
                         has_free_shipping=has_free_shipping,
                         final_total=final_total,
                         user_name=user_name,
                         user_email=session.get('email', 'User'))

@app.route('/return_to_cart', methods=['POST'])
def return_to_cart():
    selected_ids = request.json.get('ids')
    user_email = session.get('email')  # Get the email from the session

    if not selected_ids:
        return jsonify(success=False, error="No items selected to return to the cart"), 400

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # First, check if items exist in checkout
        format_strings = ', '.join(['%s'] * len(selected_ids))
        cursor.execute(
            f"SELECT * FROM checkout WHERE id IN ({format_strings}) AND email = %s",
            tuple(selected_ids + [user_email])
        )
        checkout_items = cursor.fetchall()

        if not checkout_items:
            return jsonify(success=False, error="No items found to return to the cart"), 400

        # For each item, check if it exists in cart and handle accordingly
        for item in checkout_items:
            # Check if item already exists in cart
            cursor.execute(
                "SELECT id FROM cart WHERE id = %s AND email = %s",
                (item['id'], user_email)
            )
            existing_item = cursor.fetchone()

            if not existing_item:
                # If item doesn't exist in cart, insert it
                cursor.execute(
                    """
                    INSERT INTO cart 
                    (name, price, quantity, variations, image, size, email, seller_email, product_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (item['name'], item['price'], item['quantity'],
                     item['variations'], item['image'], item['size'],
                     user_email, item['seller_email'], item['product_id'])
                )

        # Remove items from checkout
        cursor.execute(
            f"DELETE FROM checkout WHERE id IN ({format_strings}) AND email = %s",
            tuple(selected_ids + [user_email])
        )

        connection.commit()
        return jsonify(success=True)

    except mysql.connector.Error as err:
        connection.rollback()
        print(f"Database error: {err}")  # For debugging
        return jsonify(success=False, error=f"Error occurred while returning items: {err}"), 500
    finally:
        cursor.close()
        connection.close()

@app.route('/checkout/delete/<int:item_id>', methods=['POST'])
def delete_checkout_item(item_id):
    user_email = session.get('email')  # Kunin ang email mula sa session
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        # Delete item from the checkout table for the current user only
        cursor.execute("DELETE FROM checkout WHERE id = %s AND email = %s", (item_id, user_email))
        connection.commit()

        return jsonify({"success": True})
    except mysql.connector.Error as err:
        connection.rollback()
        return jsonify({"success": False, "error": str(err)})
    finally:
        cursor.close()
        connection.close()

@app.route('/confirm_order', methods=['POST'])
def confirm_order():
    try:
        data = request.json
        frontend_items = data.get('items', [])
        payment_method = data.get('payment_method')
        user_email = session.get('email')
        
        # Get shipping information from frontend
        subtotal = data.get('subtotal', 0)
        shipping_fee = data.get('shipping_fee', 0)
        final_total = data.get('final_total', 0)
        has_free_shipping = data.get('has_free_shipping', False)

        if not frontend_items or not payment_method or not user_email:
            return jsonify({"success": False, "error": "Missing required data"})

        # Debug shipping information
        print(f"DEBUG - Order confirmation with shipping:")
        print(f"  Subtotal: ₱{subtotal:.2f}")
        print(f"  Shipping Fee: ₱{shipping_fee:.2f}")
        print(f"  Final Total: ₱{final_total:.2f}")
        print(f"  Has Free Shipping: {has_free_shipping}")
        print(f"  Payment Method: {payment_method}")

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        try:
            # Start transaction
            connection.start_transaction()

            # Get the actual checkout items from database to ensure data integrity
            checkout_item_ids = [item['id'] for item in frontend_items]
            format_strings = ', '.join(['%s'] * len(checkout_item_ids))
            cursor.execute(
                f"SELECT * FROM checkout WHERE id IN ({format_strings}) AND email = %s",
                tuple(checkout_item_ids + [user_email])
            )
            checkout_items = cursor.fetchall()

            if len(checkout_items) != len(frontend_items):
                raise Exception("Mismatch between frontend items and database checkout items")

            # Create a mapping of frontend items for additional data like itemTotal
            frontend_item_map = {item['id']: item for item in frontend_items}

            for checkout_item in checkout_items:
                frontend_item = frontend_item_map.get(str(checkout_item['id']))
                if not frontend_item:
                    raise Exception(f"Frontend item not found for checkout item {checkout_item['id']}")

                # Debug: Print checkout item data (this is the source of truth)
                print(f"DEBUG - Processing checkout item: {checkout_item}")
                print(f"DEBUG - checkout product_id: '{checkout_item.get('product_id', '')}'")
                print(f"DEBUG - checkout size: '{checkout_item.get('size', '')}'")
                print(f"DEBUG - checkout variations: '{checkout_item.get('variations', '')}'")
                
                # Get current product quantity using id field
                cursor.execute("SELECT quantity FROM products WHERE id = %s", (checkout_item.get('product_id', ''),))
                product = cursor.fetchone()
                
                if not product:
                    # Try to find product by name as fallback
                    cursor.execute("SELECT id, quantity FROM products WHERE name = %s", (checkout_item['name'],))
                    product = cursor.fetchone()
                    if product:
                        print(f"DEBUG - Found product by name: {product}")
                        # Update the product_id for this item
                        checkout_item['product_id'] = str(product['id'])
                    else:
                        raise Exception(f"Product not found: {checkout_item['name']} (product_id: {checkout_item.get('product_id', 'empty')})")
                
                current_quantity = int(product['quantity'])
                new_quantity = current_quantity - int(checkout_item['quantity'])
                
                if new_quantity < 0:
                    raise Exception(f"Insufficient quantity for product: {checkout_item['name']}")
                
                # Update product quantity and increment sold count using id field
                product_id_to_use = checkout_item.get('product_id', '')
                print(f"DEBUG - Updating product with ID: {product_id_to_use}")
                cursor.execute("UPDATE products SET quantity = %s, sold = COALESCE(sold, 0) + %s WHERE id = %s", 
                             (new_quantity, int(checkout_item['quantity']), product_id_to_use))
                
                # Get product threshold for notification check
                cursor.execute("SELECT low_stock_threshold FROM products WHERE id = %s", (product_id_to_use,))
                threshold_result = cursor.fetchone()
                product_threshold = int(threshold_result['low_stock_threshold']) if threshold_result and threshold_result['low_stock_threshold'] else 5
                
                # Check and notify for main product stock levels
                check_and_notify_stock_levels(
                    product_id=product_id_to_use,
                    seller_email=checkout_item['seller_email'],
                    new_quantity=new_quantity,
                    threshold=product_threshold,
                    product_name=checkout_item['name'],
                    variant_info=None
                )
                
                # Update variant inventory if color and size are specified
                order_color = checkout_item.get('variations', '').strip()
                order_size = checkout_item.get('size', '').strip()
                
                if order_color and order_size:
                    print(f"DEBUG - Updating variant inventory: Color={order_color}, Size={order_size}")
                    
                    # Check if variant exists
                    cursor.execute("""
                        SELECT stock_quantity, low_stock_threshold FROM variant_inventory
                        WHERE product_id = %s AND color = %s AND size = %s
                    """, (product_id_to_use, order_color, order_size))
                    
                    variant = cursor.fetchone()
                    
                    if variant:
                        variant_stock = int(variant['stock_quantity'])
                        new_variant_stock = variant_stock - int(checkout_item['quantity'])
                        variant_threshold = int(variant['low_stock_threshold']) if variant.get('low_stock_threshold') else 5
                        
                        if new_variant_stock < 0:
                            raise Exception(f"Insufficient stock for {checkout_item['name']} - {order_color}/{order_size}")
                        
                        # Update variant stock
                        cursor.execute("""
                            UPDATE variant_inventory
                            SET stock_quantity = %s, updated_at = NOW()
                            WHERE product_id = %s AND color = %s AND size = %s
                        """, (new_variant_stock, product_id_to_use, order_color, order_size))
                        
                        print(f"DEBUG - Variant stock updated: {variant_stock} -> {new_variant_stock}")
                        
                        # Check and notify for variant stock levels
                        check_and_notify_stock_levels(
                            product_id=product_id_to_use,
                            seller_email=checkout_item['seller_email'],
                            new_quantity=new_variant_stock,
                            threshold=variant_threshold,
                            product_name=checkout_item['name'],
                            variant_info={'color': order_color, 'size': order_size}
                        )
                    else:
                        print(f"WARNING - Variant not found in inventory: {order_color}/{order_size}")
                else:
                    print(f"DEBUG - No variant info (Color: '{order_color}', Size: '{order_size}')")

                # Calculate item's share of shipping fee (proportional to item total)
                item_shipping_share = 0
                if shipping_fee > 0 and subtotal > 0:
                    item_shipping_share = (frontend_item['itemTotal'] / subtotal) * shipping_fee
                
                # Store only the product price (without shipping) in total_price
                item_product_price = frontend_item['itemTotal']
                
                # Get shipping fee from checkout item (0 for free shipping, 50 for regular)
                item_shipping_fee = float(checkout_item.get('shipping_fee', 50))
                
                # Insert into orders table using checkout data (source of truth)
                cursor.execute("""
                    INSERT INTO orders (
                        name,
                        quantity,
                        total_price,
                        payment_method,
                        status,
                        email,
                        address,
                        seller_email,
                        image,
                        variations,
                        size,
                        date,
                        product_id,
                        shipping_fee
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s, %s)
                """, (
                    checkout_item['name'],
                    checkout_item['quantity'],
                    item_product_price,  # Store only product price (without shipping)
                    payment_method,
                    'Pending',
                    user_email,
                    session.get('address', ''),  # Add address from session
                    checkout_item['seller_email'],
                    checkout_item['image'],
                    checkout_item.get('variations', ''),  # Use checkout data
                    checkout_item.get('size', ''),        # Use checkout data
                    checkout_item.get('product_id', ''),
                    item_shipping_fee  # Add shipping fee from checkout
                ))
                
                print(f"DEBUG - Order item: {checkout_item['name']}")
                print(f"  Product Price (stored): ₱{item_product_price:.2f}")
                print(f"  Shipping Fee (stored): ₱{item_shipping_fee:.2f}")
                print(f"  Shipping Share: ₱{item_shipping_share:.2f}")
                print(f"  Total with Shipping: ₱{item_product_price + item_shipping_share:.2f}")

                # Record promotion usage if applicable
                # Check if this item has an active promotion
                product_id = checkout_item.get('product_id', '')
                seller_email = checkout_item.get('seller_email', '')
                
                if product_id and seller_email:
                    try:
                        # Get the product's original price from the products table
                        cursor.execute("SELECT price FROM products WHERE id = %s", (product_id,))
                        product_data = cursor.fetchone()
                        product_original_price = float(product_data['price']) if product_data else 0.0
                        
                        # Get active promotion for this product
                        active_promotion = get_active_promotions_for_product(product_id, seller_email, '')
                        
                        if active_promotion:
                            # Calculate discount applied for this item
                            # Use product's original price from database
                            original_price = product_original_price
                            # Current price is what's stored in checkout (after discount)
                            current_price = float(checkout_item.get('price', 0))
                            quantity = int(checkout_item['quantity'])
                            
                            # Calculate discount per item and total discount
                            discount_per_item = max(0, original_price - current_price)
                            total_discount_applied = discount_per_item * quantity
                            
                            print(f"DEBUG - Discount Calculation:")
                            print(f"  Original Price: ₱{original_price:.2f}")
                            print(f"  Current Price: ₱{current_price:.2f}")
                            print(f"  Quantity: {quantity}")
                            print(f"  Discount Per Item: ₱{discount_per_item:.2f}")
                            print(f"  Total Discount: ₱{total_discount_applied:.2f}")
                            
                            # For free shipping and BOGO, record usage even if no monetary discount
                            should_record_usage = False
                            
                            if active_promotion['type'] in ['free_shipping', 'buy_one_get_one']:
                                # Always record usage for these promotion types
                                should_record_usage = True
                                # For free shipping, set a nominal discount value for tracking
                                if active_promotion['type'] == 'free_shipping' and total_discount_applied == 0:
                                    total_discount_applied = 50.0  # Nominal shipping fee saved
                            elif total_discount_applied > 0:
                                # For percentage and fixed discounts, only record if there's actual discount
                                should_record_usage = True
                            
                            # Record usage if applicable
                            if should_record_usage:
                                # Record promotion usage
                                cursor.execute("""
                                    INSERT INTO promotion_usage (
                                        promotion_id,
                                        customer_email,
                                        order_id,
                                        product_id,
                                        discount_applied,
                                        used_at
                                    ) VALUES (%s, %s, LAST_INSERT_ID(), %s, %s, NOW())
                                """, (
                                    active_promotion['id'],
                                    user_email,
                                    product_id,
                                    total_discount_applied
                                ))
                                
                                # Increment the current_usage_count in promotions table
                                cursor.execute("""
                                    UPDATE promotions 
                                    SET current_usage_count = current_usage_count + 1 
                                    WHERE id = %s
                                """, (active_promotion['id'],))
                                
                                print(f"DEBUG - Recorded promotion usage:")
                                print(f"  Promotion ID: {active_promotion['id']}")
                                print(f"  Promotion Type: {active_promotion['type']}")
                                print(f"  Customer: {user_email}")
                                print(f"  Product ID: {product_id}")
                                print(f"  Discount Applied: ₱{total_discount_applied:.2f}")
                                print(f"  Updated current_usage_count in promotions table")
                        
                    except Exception as promo_error:
                        print(f"Warning: Failed to record promotion usage: {promo_error}")
                        # Don't fail the entire order if promotion tracking fails

                # Remove from checkout
                cursor.execute("DELETE FROM checkout WHERE id = %s AND email = %s", 
                             (checkout_item['id'], user_email))

            # Commit transaction
            connection.commit()
            
            # Send email notifications to sellers
            # Group orders by seller email
            seller_orders = {}
            for checkout_item in checkout_items:
                frontend_item = frontend_item_map.get(str(checkout_item['id']))
                seller_email = checkout_item['seller_email']
                
                if seller_email not in seller_orders:
                    seller_orders[seller_email] = []
                
                # Create order detail for email
                order_detail = {
                    'name': checkout_item['name'],
                    'quantity': checkout_item['quantity'],
                    'total_price': frontend_item['itemTotal'],
                    'variations': checkout_item.get('variations', ''),
                    'size': checkout_item.get('size', ''),
                    'email': user_email,
                    'address': session.get('address', ''),
                    'payment_method': payment_method
                }
                seller_orders[seller_email].append(order_detail)
            
            # Send email and create notifications for each seller
            for seller_email, orders in seller_orders.items():
                try:
                    # Send email notification
                    send_order_notification_email(seller_email, orders)
                    print(f"✅ Order notification email sent to seller: {seller_email}")
                except Exception as email_error:
                    print(f"❌ Failed to send email to seller {seller_email}: {str(email_error)}")
                    # Don't fail the entire order if email fails
                
                try:
                    # Create database notification
                    create_order_notification(seller_email, orders)
                    print(f"✅ Database notification created for seller: {seller_email}")
                except Exception as db_error:
                    print(f"❌ Failed to create database notification for seller {seller_email}: {str(db_error)}")
                    # Don't fail the entire order if notification creation fails
            
            # Clear the checkout source session flag
            session.pop('checkout_source', None)
            
            return jsonify({"success": True})

        except Exception as e:
            connection.rollback()
            raise e

    except Exception as e:
        print(f"Error in confirm_order: {str(e)}")
        return jsonify({"success": False, "error": str(e)})
    finally:
        cursor.close()
        connection.close()

@app.route('/orders')
def orders():
    user_email = session.get('email')  # Get the email from the session
    user_id = session.get('user_id')
    
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Fetch orders for the current user with product information and rider info
        cursor.execute("""
            SELECT o.*, p.price as product_original_price, u.id as rider_id
            FROM orders o
            LEFT JOIN products p ON o.product_id = p.id
            LEFT JOIN users u ON o.rider_email = u.email AND u.user_type = 'rider'
            WHERE o.email = %s
            ORDER BY o.date DESC
        """, (user_email,))
        orders = cursor.fetchall()

        # Process orders to add promotion information (similar to orders_list)
        for order in orders:
            try:
                # Ensure total_price is always a float
                try:
                    total_price_val = order.get('total_price', 0)
                    if isinstance(total_price_val, str):
                        total_price_val = total_price_val.strip()
                        total_price_val = float(total_price_val) if total_price_val and total_price_val.lower() != 'none' else 0.0
                    else:
                        total_price_val = float(total_price_val) if total_price_val is not None else 0.0
                    order['total_price'] = total_price_val
                except (ValueError, TypeError):
                    order['total_price'] = 0.0
                
                # Set original price from product data with proper conversion
                original_price_val = order.get('product_original_price', order.get('total_price', 0))
                if isinstance(original_price_val, str):
                    original_price_val = original_price_val.strip()
                    if original_price_val == '' or original_price_val.lower() == 'none':
                        original_price_val = order.get('total_price', 0)
                
                # Ensure original_price is always a float
                try:
                    order['original_price'] = float(original_price_val) if original_price_val else 0.0
                except (ValueError, TypeError):
                    order['original_price'] = 0.0
                
                # Check for active promotions for this product
                if order.get('product_id'):
                    try:
                        active_promotion = get_active_promotions_for_product(
                            order.get('product_id'), 
                            order.get('seller_email', ''), 
                            ''  # We don't have category info in orders, so pass empty string
                        )
                        
                        if active_promotion:
                            order['promotion_type'] = active_promotion.get('type', '') or ''
                            order['promotion_name'] = active_promotion.get('name', '') or ''
                        else:
                            order['promotion_type'] = ''
                            order['promotion_name'] = ''
                    except Exception as promo_error:
                        print(f"Error getting promotion for order {order.get('id', 'unknown')}: {promo_error}")
                        order['promotion_type'] = ''
                        order['promotion_name'] = ''
                else:
                    order['promotion_type'] = ''
                    order['promotion_name'] = ''
                    
            except Exception as order_error:
                print(f"Error processing order {order.get('id', 'unknown')}: {order_error}")
                # Set safe defaults
                order['original_price'] = order.get('total_price', 0)
                order['promotion_type'] = ''
                order['promotion_name'] = ''

        # Get user name for header
        user_name = "User"  # Default fallback
        if user_id:
            cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
            user_data = cursor.fetchone()
            if user_data:
                user_name = f"{user_data.get('first_name', '')} {user_data.get('last_name', '')}".strip() or "User"
        
        # Debug: Check promotion data
        for order in orders:
            print(f"Order ID {order.get('id')}: promotion_type = '{order.get('promotion_type')}', size = '{order.get('size')}', variations = '{order.get('variations')}'")
            if not order.get('size'):
                print(f"  -> Order {order.get('id')} has no size data")
        
    except Exception as e:
        print(f"Error in orders route: {str(e)}")
        orders = []
        user_name = "User"
    finally:
        cursor.close()
        connection.close()
    
    return render_template('orders.html', orders=orders, user_name=user_name, user_email=session.get('email', 'User'))

@app.route('/mark_as_received/<int:order_id>', methods=['POST'])
def mark_as_received(order_id):
    user_email = session.get('email')
    connection = get_db_connection()

    try:
        cursor = connection.cursor(dictionary=True)
        
        # First, verify the order is in "Delivered" status and belongs to the user
        cursor.execute("""
            SELECT id, product_id, quantity, status, seller_email, name
            FROM orders 
            WHERE id = %s AND email = %s AND status = 'Delivered'
        """, (order_id, user_email))
        
        order = cursor.fetchone()
        
        if not order:
            flash("Order not found or not eligible for confirmation.", "error")
            return redirect(url_for('orders'))
        
        # Update order status to "Completed" and set received_at timestamp
        from datetime import datetime
        received_at = datetime.now()
        
        cursor.execute("""
            UPDATE orders 
            SET status = 'Completed', received_at = %s 
            WHERE id = %s
        """, (received_at, order_id))
        
        # Decrease the product quantity in the products table
        product_id = order['product_id']
        quantity = int(order['quantity'])
        
        cursor.execute("""
            UPDATE products 
            SET quantity = quantity - %s 
            WHERE id = %s
        """, (quantity, product_id))
        
        connection.commit()
        
        # Send notification to seller about order completion
        try:
            send_order_completion_notification(order['seller_email'], order, user_email)
            print(f"✅ Order completion notification sent to seller: {order['seller_email']}")
        except Exception as email_error:
            print(f"❌ Failed to send completion notification: {str(email_error)}")
        
        flash("Order confirmed as received! Thank you for your purchase.", "success")
        
    except Exception as e:
        connection.rollback()
        flash(f"An error occurred: {str(e)}", "error")
        print(f"❌ Error in mark_as_received: {str(e)}")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for('orders'))

@app.route('/submit_review/<int:order_id>', methods=['POST'])
def submit_review(order_id):
    user_email = session.get('email')
    rating = request.form.get('rating')
    review_text = request.form.get('review_text')
    
    if not rating or not review_text:
        flash('Please provide both a rating and review text.', 'error')
        return redirect(url_for('orders'))
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # First, verify the order belongs to the user and is completed
        # Join with products to get the correct product_id
        cursor.execute("""
            SELECT o.product_id as order_product_id, o.name, o.seller_email, o.status,
                   p.id as actual_product_id
            FROM orders o
            LEFT JOIN products p ON o.product_id = p.id
            WHERE o.id = %s AND o.email = %s AND o.status = 'Completed'
        """, (order_id, user_email))
        
        order = cursor.fetchone()
        
        # Debug: Check what we found
        print(f"🔍 Review eligibility check for order {order_id}, user {user_email}")
        if order:
            print(f"✅ Order found: status={order['status']}, name={order['name']}")
        else:
            # Let's check what status this order actually has
            cursor.execute("""
                SELECT id, status, email FROM orders WHERE id = %s
            """, (order_id,))
            debug_order = cursor.fetchone()
            if debug_order:
                print(f"❌ Order {order_id} exists but has status '{debug_order['status']}' for email '{debug_order['email']}'")
                print(f"   Expected: status='Completed' for email '{user_email}'")
            else:
                print(f"❌ Order {order_id} not found in database")
        
        if not order:
            flash('Order not found or not completed yet. You can only review completed orders.', 'error')
            return redirect(url_for('orders'))
        
        # Use the actual product_id from products table
        actual_product_id = order['actual_product_id'] or order['order_product_id']
        print(f"🔍 Review Debug: order_product_id={order['order_product_id']}, actual_product_id={order['actual_product_id']}")
        
        # Check if review already exists
        cursor.execute("""
            SELECT id FROM reviews 
            WHERE order_id = %s AND customer_email = %s
        """, (order_id, user_email))
        
        existing_review = cursor.fetchone()
        
        if existing_review:
            flash('You have already reviewed this product.', 'info')
            return redirect(url_for('orders'))
        
        # Insert the review using the actual product_id
        print(f"📝 Inserting review: Order {order_id}, Product {actual_product_id}, Rating {rating}")
        cursor.execute("""
            INSERT INTO reviews (order_id, product_id, customer_email, seller_email, rating, review_text)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (order_id, actual_product_id, user_email, order['seller_email'], rating, review_text))
        
        print(f"✅ Review inserted successfully")
        
        # Update product rating (calculate average)
        cursor.execute("""
            SELECT AVG(rating) as avg_rating, COUNT(*) as review_count
            FROM reviews 
            WHERE product_id = %s
        """, (actual_product_id,))
        
        rating_data = cursor.fetchone()
        new_avg_rating = round(rating_data['avg_rating'], 1) if rating_data['avg_rating'] else float(rating)
        
        print(f"📊 Calculated new average rating: {new_avg_rating} from {rating_data['review_count']} reviews")
        
        # Update the product's rating
        cursor.execute("""
            UPDATE products 
            SET rating = %s 
            WHERE id = %s
        """, (new_avg_rating, actual_product_id))
        
        connection.commit()
        print(f"✅ Product rating updated to {new_avg_rating}")
        
        # Send email notification to seller about new review
        try:
            send_review_notification_email(order['seller_email'], order, rating, review_text, user_email)
            print(f"✅ Review notification email sent to seller: {order['seller_email']}")
        except Exception as email_error:
            print(f"❌ Failed to send review notification email: {str(email_error)}")
        
        # Create seller notification about new review
        try:
            create_review_notification(order['seller_email'], order, rating, review_text, user_email, order_id)
            print(f"✅ Review notification created for seller: {order['seller_email']}")
        except Exception as notif_error:
            print(f"❌ Failed to create review notification: {str(notif_error)}")
        
        flash(f'Thank you for your review! Your {rating}-star rating has been submitted.', 'success')
        
    except Exception as e:
        connection.rollback()
        flash(f'An error occurred while submitting your review: {str(e)}', 'error')
        print(f"Review submission error: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        cursor.close()
        connection.close()
    
    return redirect(url_for('orders'))

@app.route('/report_issue/<int:order_id>', methods=['POST'])
def report_issue(order_id):
    user_email = session.get('email')
    report_against = request.form.get('report_against')
    issue_type = request.form.get('issue_type')
    issue_description = request.form.get('issue_description')
    
    if not report_against or not issue_type or not issue_description:
        flash('Please provide all required fields: report against, issue type, and description.', 'error')
        return redirect(url_for('orders'))
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # First, verify the order belongs to the user and is delivered or completed
        cursor.execute("""
            SELECT o.*, p.name as product_name
            FROM orders o
            LEFT JOIN products p ON o.product_id = p.id
            WHERE o.id = %s AND o.email = %s AND o.status IN ('Delivered', 'Completed')
        """, (order_id, user_email))
        
        order = cursor.fetchone()
        
        if not order:
            flash('Order not found or not eligible for issue reporting.', 'error')
            return redirect(url_for('orders'))
        
        # Map old report_against values to new reported_against_role values
        reported_against_role_map = {
            'seller': 'seller',
            'delivery': 'rider',
            'product': 'seller',  # Product issues are reported against seller
            'platform': 'platform',
            'other': 'other'
        }
        
        reported_against_role = reported_against_role_map.get(report_against, 'other')
        
        # Get the email of the reported party
        reported_against_email = None
        if reported_against_role == 'seller':
            reported_against_email = order['seller_email']
        elif reported_against_role == 'rider' and order.get('rider_email'):
            reported_against_email = order['rider_email']
        
        # Insert the issue report with new schema
        cursor.execute("""
            INSERT INTO order_issues 
            (order_id, reporter_role, reporter_email, reported_against_role, reported_against_email, 
             issue_type, issue_description, status, created_at)
            VALUES (%s, 'buyer', %s, %s, %s, %s, %s, 'pending', NOW())
        """, (order_id, user_email, reported_against_role, reported_against_email, issue_type, issue_description))
        
        issue_id = cursor.lastrowid
        
        connection.commit()
        
        # Send email notification to admin/customer service
        try:
            send_issue_report_email(order, report_against, issue_type, issue_description, user_email, issue_id)
        except Exception as email_error:
            print(f"Failed to send issue report email: {str(email_error)}")
        
        # Create notification for seller (only if report is against seller)
        try:
            if report_against == 'seller':
                create_issue_notification(order['seller_email'], order, report_against, issue_type, issue_description, user_email, issue_id)
        except Exception as notif_error:
            print(f"Failed to create issue notification: {str(notif_error)}")
        
        flash('Your issue has been reported successfully. Our customer service team will contact you soon.', 'success')
        
    except Exception as e:
        connection.rollback()
        flash(f'An error occurred while reporting the issue: {str(e)}', 'error')
        print(f"Issue report error: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        cursor.close()
        connection.close()
    
    return redirect(url_for('orders'))

def send_cancellation_email(seller_email, order_name, reason, customer_email):
    msg = Message(
        'Order Cancellation Notification',
        sender=app.config["MAIL_DEFAULT_SENDER"],
        recipients=[seller_email]
    )
    msg.body = f"""
    The order '{order_name}' has been canceled.

    Cancellation Reason: {reason}

    Customer Email: {customer_email}
    """
    try:
        mail.send(msg)
    except Exception as e:
        print(f"Error sending email: {e}")

@app.route('/delete_order/<int:order_id>', methods=['POST'])
def delete_order(order_id):
    user_email = session.get('email')  # Get the email from the session
    reason = request.form['reason']  # Get the cancellation reason from the form
    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Get order details, including product_id, quantity, seller's email and customer email
        cursor.execute("SELECT seller_email, name, email, status, product_id, quantity FROM orders WHERE id = %s AND email = %s", (order_id, user_email))
        order = cursor.fetchone()

        if order:
            seller_email = order['seller_email']
            order_name = order['name']
            customer_email = order['email']
            current_status = order['status']
            product_id = order.get('product_id')
            order_quantity = int(order['quantity'])

            # Check if order can be cancelled (only Pending orders can be cancelled)
            if current_status.lower() not in ['pending', 'confirmed']:
                flash('This order cannot be cancelled as it is already being processed or delivered.', 'warning')
                return redirect(url_for('orders'))

            # Restore stock and decrease sold count for the product
            if product_id:
                try:
                    # Get current product stock and sold count
                    cursor.execute("SELECT quantity, sold FROM products WHERE id = %s", (product_id,))
                    product = cursor.fetchone()
                    
                    if product:
                        current_stock = int(product['quantity'])
                        current_sold = int(product.get('sold', 0))
                        
                        # Restore stock (add back the cancelled quantity)
                        new_stock = current_stock + order_quantity
                        
                        # Decrease sold count (subtract the cancelled quantity, but don't go below 0)
                        new_sold = max(0, current_sold - order_quantity)
                        
                        # Update product stock and sold count
                        cursor.execute("""
                            UPDATE products 
                            SET quantity = %s, sold = %s 
                            WHERE id = %s
                        """, (new_stock, new_sold, product_id))
                        
                        print(f"✅ Product {product_id} stock restored: {current_stock} → {new_stock}")
                        print(f"✅ Product {product_id} sold count decreased: {current_sold} → {new_sold}")
                    else:
                        print(f"⚠️ Product {product_id} not found, skipping stock restoration")
                except Exception as stock_error:
                    print(f"❌ Error restoring stock for product {product_id}: {str(stock_error)}")
                    # Continue with cancellation even if stock restoration fails
            else:
                print(f"⚠️ Order {order_id} has no product_id, skipping stock restoration")

            # Check if cancellation columns exist
            cursor.execute("""
                SELECT COUNT(*) as column_count
                FROM INFORMATION_SCHEMA.COLUMNS 
                WHERE TABLE_SCHEMA = 'mstyle' 
                AND TABLE_NAME = 'orders' 
                AND COLUMN_NAME = 'cancellation_reason'
            """)
            result = cursor.fetchone()
            has_cancellation_columns = result and int(result.get('column_count', 0)) > 0
            
            # Update order status to Cancelled instead of deleting
            if has_cancellation_columns:
                cursor.execute("""
                    UPDATE orders 
                    SET status = 'Cancelled', 
                        cancellation_reason = %s,
                        cancelled_at = NOW()
                    WHERE id = %s AND email = %s
                """, (reason, order_id, user_email))
            else:
                cursor.execute("""
                    UPDATE orders 
                    SET status = 'Cancelled'
                    WHERE id = %s AND email = %s
                """, (order_id, user_email))
            
            connection.commit()

            print(f"✅ Order {order_id} status updated to Cancelled")

            # Send an email to the seller with the cancellation reason and customer email
            try:
                send_cancellation_email(seller_email, order_name, reason, customer_email)
                print(f"✅ Cancellation email sent to seller: {seller_email}")
            except Exception as email_error:
                print(f"❌ Failed to send cancellation email to seller {seller_email}: {str(email_error)}")
                # Don't fail the entire cancellation if email fails

            # Create cancellation notification in database
            try:
                create_cancellation_notification(seller_email, order_name, reason, customer_email, order_id)
                print(f"✅ Cancellation notification created for seller: {seller_email}")
            except Exception as notification_error:
                print(f"❌ Failed to create cancellation notification for seller {seller_email}: {str(notification_error)}")
                # Don't fail the entire cancellation if notification creation fails

            flash('Order cancelled successfully. The seller has been notified.', 'success')
        else:
            flash('Order not found or you are not authorized to cancel this order.', 'danger')

    except mysql.connector.Error as err:
        connection.rollback()
        flash(f"Error cancelling order: {err}", 'error')
        print(f"❌ Database error cancelling order: {err}")
    finally:
        cursor.close()
        connection.close()

    return redirect(url_for('orders'))

@app.route('/edit_user/<int:user_id>', methods=['GET', 'POST'])
def edit_user(user_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        # Fetch the form data
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        email = request.form.get('email')
        phone_number = request.form.get('phone_number')
        address = request.form.get('address')
        user_type = request.form.get('user_type')

        # Update the user in the database
        cursor.execute('''UPDATE users 
                         SET first_name=%s, last_name=%s, email=%s, phone_number=%s, 
                             address=%s, user_type=%s 
                         WHERE id=%s''', 
                      (first_name, last_name, email, phone_number, address, user_type, user_id))
        conn.commit()
        flash('User updated successfully!', 'success')
        return redirect(url_for('admin_users'))

    # If GET request, fetch user information
    cursor.execute('SELECT * FROM users WHERE id=%s', (user_id,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()

    return render_template('edit_user.html', user=user)

@app.route('/api/ban_user/<int:user_id>', methods=['POST'])
def ban_user(user_id):
    try:
        data = request.get_json()
        ban_reason = data.get('ban_reason', '').strip()
        ban_duration = data.get('ban_duration', 'permanent')
        send_email = data.get('send_email', True)
        
        if not ban_reason:
            return jsonify({'success': False, 'error': 'Ban reason is required'}), 400
            
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First get the user details
        cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()

        if not user:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'error': 'User not found!'})

        # Check if banned columns exist, if not add them
        try:
            cursor.execute("SHOW COLUMNS FROM users LIKE 'is_banned'")
            if not cursor.fetchone():
                cursor.execute("ALTER TABLE users ADD COLUMN is_banned BOOLEAN DEFAULT FALSE")
                cursor.execute("ALTER TABLE users ADD COLUMN ban_reason TEXT")
                cursor.execute("ALTER TABLE users ADD COLUMN ban_date DATETIME")
                cursor.execute("ALTER TABLE users ADD COLUMN ban_duration VARCHAR(20) DEFAULT 'permanent'")
                conn.commit()
        except Exception as e:
            print(f"Error adding ban columns: {e}")

        # Calculate ban end date if not permanent
        ban_end_date = None
        if ban_duration != 'permanent' and ban_duration.isdigit():
            ban_end_date = datetime.now() + timedelta(days=int(ban_duration))

        # Update user with ban information and status
        cursor.execute('''UPDATE users 
                         SET is_banned = TRUE, 
                             status = 'banned',
                             ban_reason = %s, 
                             ban_date = %s, 
                             ban_duration = %s, 
                             ban_end_date = %s
                         WHERE id = %s''',
                      (ban_reason, datetime.now(), ban_duration, ban_end_date, user_id))
        
        conn.commit()
        
        # Send email notification if requested
        email_sent = False
        if send_email:
            try:
                duration_text = f"{ban_duration} days" if ban_duration != 'permanent' else "permanently"
                
                msg = Message(
                    subject='Account Banned - MStyle',
                    recipients=[user['email']],
                    html=f'''
                    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                        <div style="background: linear-gradient(135deg, #2c3e50 0%, #34495e 100%); color: white; padding: 30px; text-align: center;">
                            <h1 style="margin: 0; font-size: 28px;">Account Banned</h1>
                        </div>
                        
                        <div style="padding: 30px; background: #f8f9fa;">
                            <p style="font-size: 16px; color: #2c3e50; margin-bottom: 20px;">
                                Dear {user['first_name']} {user['last_name']},
                            </p>
                            
                            <div style="background: #fff3cd; border: 1px solid #ffeaa7; border-radius: 8px; padding: 20px; margin: 20px 0;">
                                <h3 style="color: #856404; margin-top: 0;">Your account has been banned {duration_text}</h3>
                                <p style="color: #856404; margin-bottom: 0;"><strong>Reason:</strong> {ban_reason}</p>
                            </div>
                            
                            <p style="color: #6c757d; line-height: 1.6;">
                                If you believe this action was taken in error, please contact our support team for assistance.
                            </p>
                            
                            <div style="text-align: center; margin-top: 30px;">
                                <p style="color: #6c757d; font-size: 14px;">
                                    MStyle Team<br>
                                    <a href="mailto:stylemens2025@gmail.com" style="color: #d4af37;">stylemens2025@gmail.com</a>
                                </p>
                            </div>
                        </div>
                    </div>
                    '''
                )
                mail.send(msg)
                email_sent = True
            except Exception as e:
                print(f"Error sending ban email: {e}")
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True, 
            'message': 'User banned successfully!',
            'email_sent': email_sent
        })

    except Exception as e:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': f'Database error: {str(e)}'})

@app.route('/api/suspend_user/<int:user_id>', methods=['POST'])
def suspend_user(user_id):
    try:
        data = request.get_json()
        suspend_reason = data.get('suspend_reason', '').strip()
        suspend_duration = data.get('suspend_duration', '')
        send_email = data.get('send_email', True)
        
        if not suspend_reason:
            return jsonify({'success': False, 'error': 'Suspension reason is required'}), 400
        
        if not suspend_duration or not suspend_duration.isdigit():
            return jsonify({'success': False, 'error': 'Valid suspension duration is required'}), 400
            
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First get the user details
        cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()

        if not user:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'error': 'User not found!'})

        # Check if suspended columns exist, if not add them
        try:
            cursor.execute("SHOW COLUMNS FROM users LIKE 'is_banned'")
            if not cursor.fetchone():
                cursor.execute("ALTER TABLE users ADD COLUMN is_banned BOOLEAN DEFAULT FALSE")
                cursor.execute("ALTER TABLE users ADD COLUMN ban_reason TEXT")
                cursor.execute("ALTER TABLE users ADD COLUMN ban_date DATETIME")
                cursor.execute("ALTER TABLE users ADD COLUMN ban_duration VARCHAR(20) DEFAULT 'permanent'")
                cursor.execute("ALTER TABLE users ADD COLUMN ban_end_date DATETIME")
                conn.commit()
        except Exception as e:
            print(f"Error adding suspension columns: {e}")

        # Calculate suspension end date
        suspend_end_date = datetime.now() + timedelta(days=int(suspend_duration))

        # Update user with suspension information
        cursor.execute('''UPDATE users 
                         SET is_banned = TRUE, 
                             status = 'suspended',
                             ban_reason = %s, 
                             ban_date = %s, 
                             ban_duration = %s, 
                             ban_end_date = %s
                         WHERE id = %s''',
                      (suspend_reason, datetime.now(), suspend_duration, suspend_end_date, user_id))
        
        conn.commit()
        
        # Send email notification if requested
        email_sent = False
        if send_email:
            try:
                duration_text = f"{suspend_duration} day{'s' if int(suspend_duration) > 1 else ''}"
                end_date_formatted = suspend_end_date.strftime('%B %d, %Y at %I:%M %p')
                
                msg = Message(
                    subject='Account Temporarily Suspended - MStyle',
                    recipients=[user['email']],
                    html=f'''
                    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                        <div style="background: linear-gradient(135deg, #ff9800 0%, #f57c00 100%); color: white; padding: 30px; text-align: center;">
                            <h1 style="margin: 0; font-size: 28px;">⏰ Account Temporarily Suspended</h1>
                        </div>
                        
                        <div style="padding: 30px; background: #f8f9fa;">
                            <p style="font-size: 16px; color: #2c3e50; margin-bottom: 20px;">
                                Dear {user['first_name']} {user['last_name']},
                            </p>
                            
                            <div style="background: #fff3cd; border: 1px solid #ffeaa7; border-radius: 8px; padding: 20px; margin: 20px 0;">
                                <h3 style="color: #856404; margin-top: 0;">Your account has been temporarily suspended</h3>
                                <p style="color: #856404; margin-bottom: 10px;"><strong>Duration:</strong> {duration_text}</p>
                                <p style="color: #856404; margin-bottom: 10px;"><strong>Suspension ends:</strong> {end_date_formatted}</p>
                                <p style="color: #856404; margin-bottom: 0;"><strong>Reason:</strong> {suspend_reason}</p>
                            </div>
                            
                            <p style="color: #6c757d; line-height: 1.6;">
                                During this suspension period, you will not be able to access your account. Your account will be automatically reinstated after the suspension period ends.
                            </p>
                            
                            <p style="color: #6c757d; line-height: 1.6;">
                                If you believe this action was taken in error, please contact our support team for assistance.
                            </p>
                            
                            <div style="text-align: center; margin-top: 30px;">
                                <p style="color: #6c757d; font-size: 14px;">
                                    MStyle Team<br>
                                    <a href="mailto:stylemens2025@gmail.com" style="color: #d4af37;">stylemens2025@gmail.com</a>
                                </p>
                            </div>
                        </div>
                    </div>
                    '''
                )
                mail.send(msg)
                email_sent = True
            except Exception as e:
                print(f"Error sending suspension email: {e}")
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True, 
            'message': 'User suspended successfully!',
            'email_sent': email_sent
        })

    except Exception as e:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': f'Database error: {str(e)}'})

@app.route('/api/unban_user/<int:user_id>', methods=['POST'])
def unban_user(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First get the user details
        cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()

        if not user:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'error': 'User not found!'})

        # Update user to remove ban and set status to active
        cursor.execute('''UPDATE users 
                         SET is_banned = FALSE, 
                             status = 'active',
                             ban_reason = NULL, 
                             ban_date = NULL, 
                             ban_duration = NULL, 
                             ban_end_date = NULL
                         WHERE id = %s''', (user_id,))
        
        conn.commit()
        
        # Send email notification
        try:
            msg = Message(
                subject='Account Reinstated - MStyle',
                recipients=[user['email']],
                html=f'''
                <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                    <div style="background: linear-gradient(135deg, #28a745 0%, #20c997 100%); color: white; padding: 30px; text-align: center;">
                        <h1 style="margin: 0; font-size: 28px;">Account Reinstated</h1>
                    </div>
                    
                    <div style="padding: 30px; background: #f8f9fa;">
                        <p style="font-size: 16px; color: #2c3e50; margin-bottom: 20px;">
                            Dear {user['first_name']} {user['last_name']},
                        </p>
                        
                        <div style="background: #d4edda; border: 1px solid #c3e6cb; border-radius: 8px; padding: 20px; margin: 20px 0;">
                            <h3 style="color: #155724; margin-top: 0;">Good news! Your account has been reinstated.</h3>
                            <p style="color: #155724; margin-bottom: 0;">You can now access your MStyle account normally.</p>
                        </div>
                        
                        <p style="color: #6c757d; line-height: 1.6;">
                            Thank you for your patience. Please ensure you follow our community guidelines to avoid future issues.
                        </p>
                        
                        <div style="text-align: center; margin-top: 30px;">
                            <a href="{request.url_root}login" style="background: #d4af37; color: white; padding: 12px 24px; text-decoration: none; border-radius: 6px; font-weight: bold;">Login to Your Account</a>
                        </div>
                        
                        <div style="text-align: center; margin-top: 30px;">
                            <p style="color: #6c757d; font-size: 14px;">
                                MStyle Team<br>
                                <a href="mailto:stylemens2025@gmail.com" style="color: #d4af37;">stylemens2025@gmail.com</a>
                            </p>
                        </div>
                    </div>
                </div>
                '''
            )
            mail.send(msg)
        except Exception as e:
            print(f"Error sending unban email: {e}")
        
        cursor.close()
        conn.close()
        
        return jsonify({'success': True, 'message': 'User unbanned successfully!'})

    except Exception as e:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': f'Database error: {str(e)}'})

@app.route('/archive_user/<int:user_id>', methods=['POST'])
def archive_user(user_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # First get the user details
        cursor.execute('SELECT * FROM users WHERE id = %s', (user_id,))
        user = cursor.fetchone()

        if user:
            # Insert into archive table with correct column names matching the schema
            cursor.execute('''INSERT INTO archive 
                            (id, first_name, last_name, password, email, phone_number, address, user_type, 
                             valid_id_path, dti_path, bir_path, business_permit_path)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)''',
                         (user['id'], user['first_name'], user['last_name'], user['password'], user['email'],
                          user['phone_number'], user['address'], user['user_type'], 
                          user.get('valid_id_path'), user.get('dti_path'), user.get('bir_path'), user.get('business_permit_path')))

            # Delete from users
            cursor.execute('DELETE FROM users WHERE id = %s', (user_id,))
            conn.commit()
            
            cursor.close()
            conn.close()
            return jsonify({'success': True, 'message': 'User archived successfully!'})
        else:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'error': 'User not found!'})

    except Exception as e:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': f'Database error: {str(e)}'})

    except mysql.connector.Error as err:
        return jsonify({'success': False, 'error': str(err)})

@app.route('/update_cart_quantity/<int:item_id>', methods=['POST'])
def update_cart_quantity(item_id):
    try:
        data = request.json
        new_quantity = data.get('quantity')
        user_email = session.get('email')

        if not new_quantity:
            return jsonify({'error': 'No quantity provided'}), 400

        conn = get_db_connection()
        cursor = conn.cursor()

        # Update the quantity for the specific item and user
        cursor.execute("""
            UPDATE cart 
            SET quantity = %s 
            WHERE id = %s AND email = %s
        """, (new_quantity, item_id, user_email))

        conn.commit()
        cursor.close()
        conn.close()

        return jsonify({'success': True})

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/cart/update_specification', methods=['POST'])
def update_cart_specification():
    if 'email' not in session:
        return jsonify({'error': 'Please login first'}), 401
    
    try:
        data = request.get_json()
        item_id = data.get('item_id')
        spec_type = data.get('type')  # 'color' or 'size'
        new_value = data.get('value')
        user_email = session['email']
        
        if not all([item_id, spec_type, new_value]):
            return jsonify({'error': 'Missing required data'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Verify the item belongs to the user
        cursor.execute('SELECT id FROM cart WHERE id = %s AND email = %s', (item_id, user_email))
        if not cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({'error': 'Item not found or access denied'}), 404
        
        # Update the specification
        if spec_type == 'color':
            cursor.execute('UPDATE cart SET variations = %s WHERE id = %s AND email = %s', 
                         (new_value, item_id, user_email))
        elif spec_type == 'size':
            cursor.execute('UPDATE cart SET size = %s WHERE id = %s AND email = %s', 
                         (new_value, item_id, user_email))
        else:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Invalid specification type'}), 400
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return jsonify({'success': True, 'message': f'{spec_type.title()} updated successfully'})
        
    except Exception as e:
        print(f"Error updating cart specification: {str(e)}")
        return jsonify({'error': 'Failed to update specification'}), 500

@app.route('/cart/get_product_variations/<int:item_id>', methods=['GET'])
def get_product_variations(item_id):
    if 'email' not in session:
        return jsonify({'error': 'Please login first'}), 401
    
    try:
        user_email = session['email']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # First get the cart item to find the associated product
        cursor.execute('SELECT product_id FROM cart WHERE id = %s AND email = %s', (item_id, user_email))
        cart_item = cursor.fetchone()
        
        if not cart_item:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Cart item not found'}), 404
        
        product_id = cart_item['product_id']
        print(f"Debug: Looking for product with id: {product_id}")
        
        # Now get the product variations using the product_id
        cursor.execute('SELECT variations FROM products WHERE id = %s', (product_id,))
        product = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not product:
            return jsonify({'error': 'Product not found'}), 404
        
        result = product
        
        # Parse variations (comma-separated string)
        variations_str = result['variations'] or ''
        variations = [v.strip() for v in variations_str.split(',') if v.strip()]
        
        return jsonify({'success': True, 'variations': variations})
        
    except Exception as e:
        print(f"Error getting product variations: {str(e)}")
        return jsonify({'error': 'Failed to get product variations'}), 500

@app.route('/cart/get_product_images/<int:item_id>', methods=['GET'])
def get_product_images(item_id):
    if 'email' not in session:
        return jsonify({'error': 'Please login first'}), 401
    
    try:
        user_email = session['email']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # First get the cart item to find the associated product
        cursor.execute('SELECT product_id FROM cart WHERE id = %s AND email = %s', (item_id, user_email))
        cart_item = cursor.fetchone()
        
        if not cart_item:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Cart item not found'}), 404
        
        product_id = cart_item['product_id']
        
        # Get the product images and variations
        cursor.execute('SELECT image, variations FROM products WHERE id = %s', (product_id,))
        product = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not product:
            return jsonify({'error': 'Product not found'}), 404
        
        # Parse images (comma-separated string)
        images_str = product['image'] or ''
        images = [img.strip() for img in images_str.split(',') if img.strip()]
        
        # Parse variations (comma-separated string)
        variations_str = product['variations'] or ''
        variations = [v.strip() for v in variations_str.split(',') if v.strip()]
        
        return jsonify({
            'success': True, 
            'images': images,
            'variations': variations
        })
        
    except Exception as e:
        print(f"Error getting product images: {str(e)}")
        return jsonify({'error': 'Failed to get product images'}), 500

@app.route('/cart/get_product_sizes/<int:item_id>', methods=['GET'])
def get_product_sizes(item_id):
    if 'email' not in session:
        return jsonify({'error': 'Please login first'}), 401
    
    try:
        user_email = session['email']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # First get the cart item to find the associated product
        cursor.execute('SELECT product_id FROM cart WHERE id = %s AND email = %s', (item_id, user_email))
        cart_item = cursor.fetchone()
        
        if not cart_item:
            cursor.close()
            conn.close()
            return jsonify({'error': 'Cart item not found'}), 404
        
        product_id = cart_item['product_id']
        
        # Get the product sizes
        cursor.execute('SELECT sizes FROM products WHERE id = %s', (product_id,))
        product = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not product:
            return jsonify({'error': 'Product not found'}), 404
        
        # Get sizes (comma-separated string)
        sizes_str = product['sizes'] or ''
        
        return jsonify({
            'success': True, 
            'sizes': sizes_str
        })
        
    except Exception as e:
        print(f"Error getting product sizes: {str(e)}")
        return jsonify({'error': 'Failed to get product sizes'}), 500

@app.route('/api/cart-count', methods=['GET'])
def get_cart_count():
    if 'email' not in session:
        return jsonify({'success': False, 'count': 0})
    
    try:
        user_email = session['email']
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get total quantity of items in cart for the user
        cursor.execute('SELECT SUM(CAST(quantity AS UNSIGNED)) FROM cart WHERE email = %s', (user_email,))
        result = cursor.fetchone()
        total_count = result[0] if result[0] is not None else 0
        
        cursor.close()
        conn.close()
        
        return jsonify({'success': True, 'count': total_count})
        
    except Exception as e:
        print(f"Error getting cart count: {str(e)}")
        return jsonify({'success': False, 'count': 0})

@app.route('/api/cart-items', methods=['GET'])
def get_cart_items():
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Not logged in', 'items': [], 'total': 0})
    
    try:
        user_email = session['email']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        # Get cart items with product details
        cursor.execute('''
            SELECT c.id, c.name, c.price, c.quantity, c.variations, c.size, c.image, c.product_id,
                   p.image as product_images
            FROM cart c 
            LEFT JOIN products p ON c.product_id = p.id 
            WHERE c.email = %s
            ORDER BY c.id DESC
        ''', (user_email,))
        
        cart_items = cursor.fetchall()
        
        # Process cart items
        total_amount = 0
        processed_items = []
        
        for item in cart_items:
            # Convert price and quantity to appropriate types
            price = float(item['price']) if item['price'] else 0
            quantity = int(item['quantity']) if item['quantity'] else 1
            item_total = price * quantity
            total_amount += item_total
            
            # Process images similar to existing cart route
            all_images = item.get('product_images', '') or item.get('image', '')
            
            # Set the display image - use the stored cart image (which should be color-specific)
            if item.get('image'):
                cart_image = item['image'].strip()
            else:
                # Fallback to first product image
                images = [img.strip() for img in str(all_images).split(',') if img.strip()]
                cart_image = images[0] if images else ''
            
            # Construct proper image URL for frontend
            if cart_image:
                # Remove any leading/trailing whitespace and slashes
                cart_image = cart_image.strip().lstrip('/')
                # The frontend expects the path to be used with url_for, so we return just the filename
                image_url = cart_image
            else:
                image_url = None
            
            processed_item = {
                'id': item['id'],
                'name': item['name'],
                'price': price,
                'quantity': quantity,
                'total_price': item_total,
                'color': item['variations'],
                'size': item['size'],
                'image_url': image_url,
                'product_id': item['product_id']
            }
            processed_items.append(processed_item)
            
            # Debug print for image handling
            print(f"DEBUG CART API - Item {item['id']}: cart_image='{item.get('image')}', product_images='{item.get('product_images')}', final_image_url='{image_url}'")
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True,
            'items': processed_items,
            'total': total_amount,
            'count': len(processed_items)
        })
        
    except Exception as e:
        print(f"Error getting cart items: {str(e)}")
        return jsonify({'success': False, 'error': str(e), 'items': [], 'total': 0})

@app.route('/remove_from_cart', methods=['POST'])
def remove_from_cart():
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    try:
        data = request.get_json()
        item_id = data.get('item_id')
        user_email = session['email']
        
        if not item_id:
            return jsonify({'success': False, 'error': 'Item ID is required'})
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Remove item from cart (only if it belongs to the current user)
        cursor.execute('DELETE FROM cart WHERE id = %s AND email = %s', (item_id, user_email))
        
        if cursor.rowcount > 0:
            conn.commit()
            cursor.close()
            conn.close()
            return jsonify({'success': True, 'message': 'Item removed from cart'})
        else:
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'error': 'Item not found or not authorized'})
        
    except Exception as e:
        print(f"Error removing from cart: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route('/clear_cart', methods=['POST'])
def clear_cart():
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'})
    
    try:
        user_email = session['email']
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get count of items before deletion
        cursor.execute('SELECT COUNT(*) FROM cart WHERE email = %s', (user_email,))
        deleted_count = cursor.fetchone()[0]
        
        # Clear all cart items for the current user
        cursor.execute('DELETE FROM cart WHERE email = %s', (user_email,))
        conn.commit()
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True, 
            'message': 'Cart cleared successfully',
            'deleted_count': deleted_count
        })
        
    except Exception as e:
        print(f"Error clearing cart: {str(e)}")
        return jsonify({'success': False, 'error': str(e)})

@app.route('/clear_checkout', methods=['POST'])
def clear_checkout():
    user_email = session.get('email')
    
    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("DELETE FROM checkout WHERE email = %s", (user_email,))
        connection.commit()
        
        # Clear the checkout source session flag
        session.pop('checkout_source', None)
        
        return jsonify(success=True)
    except mysql.connector.Error as err:
        connection.rollback()
        return jsonify(success=False, error=str(err)), 500
    finally:
        cursor.close()
        connection.close()

@app.route('/update_address', methods=['POST'])
def update_address():
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please log in to update address'}), 401
    
    try:
        data = request.get_json()
        new_address = data.get('address', '').strip()
        
        if not new_address:
            return jsonify({'success': False, 'error': 'Address cannot be empty'}), 400
        
        user_email = session.get('email')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Update the address in the users table
        cursor.execute("UPDATE users SET address = %s WHERE email = %s", (new_address, user_email))
        
        # Update the address in the checkout table for current user's items
        cursor.execute("UPDATE checkout SET address = %s WHERE email = %s", (new_address, user_email))
        
        connection.commit()
        
        # Update the session
        session['address'] = new_address
        
        return jsonify({'success': True, 'message': 'Address updated successfully'})
        
    except mysql.connector.Error as err:
        connection.rollback()
        return jsonify({'success': False, 'error': f'Database error: {str(err)}'}), 500
    except Exception as e:
        return jsonify({'success': False, 'error': f'An error occurred: {str(e)}'}), 500
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'connection' in locals():
            connection.close()

@app.route('/api/product/<int:product_id>')
def get_product_details(product_id):
    """API endpoint to get product details for modal view"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get product details with seller information - use * to get all columns
        cursor.execute("""
            SELECT p.*, 
                   u.first_name, u.last_name, u.business_name, u.email as seller_email,
                   COALESCE(u.business_name, CONCAT(u.first_name, ' ', u.last_name)) as seller_name
            FROM products p
            LEFT JOIN users u ON p.seller_email = u.email
            WHERE p.id = %s
        """, (product_id,))
        
        product = cursor.fetchone()
        cursor.close()
        connection.close()
        
        if product:
            # Convert types for JSON serialization
            try:
                if product.get('price'):
                    product['price'] = float(product['price'])
            except (ValueError, TypeError) as e:
                print(f"Error converting price: {e}")
                product['price'] = 0.0
            
            try:
                if product.get('quantity') is not None:
                    product['quantity'] = int(product['quantity'])
            except (ValueError, TypeError) as e:
                print(f"Error converting quantity: {e}")
                product['quantity'] = 0
            
            try:
                if product.get('stock_quantity') is not None:
                    product['stock_quantity'] = int(product['stock_quantity'])
            except (ValueError, TypeError) as e:
                print(f"Error converting stock_quantity: {e}")
                product['stock_quantity'] = 0
            
            # Convert datetime objects to strings
            try:
                if product.get('created_at'):
                    product['created_at'] = product['created_at'].isoformat()
            except Exception as e:
                print(f"Error converting created_at: {e}")
                product['created_at'] = None
            
            try:
                if product.get('updated_at'):
                    product['updated_at'] = product['updated_at'].isoformat()
            except Exception as e:
                print(f"Error converting updated_at: {e}")
                product['updated_at'] = None
            
            return jsonify({'success': True, 'product': product})
        else:
            return jsonify({'success': False, 'error': 'Product not found'}), 404
            
    except Exception as e:
        print(f"Error fetching product details: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/delete_product/<int:product_id>', methods=['POST'])
def delete_product(product_id):
    if 'email' not in session:
        if request.is_json or request.headers.get('Content-Type') == 'application/json':
            return jsonify({'success': False, 'error': 'Not logged in'}), 401
        return redirect(url_for('home'))
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if user is admin
        cursor.execute("SELECT user_type FROM users WHERE email = %s", (session['email'],))
        user = cursor.fetchone()
        is_admin = user and user['user_type'].lower() == 'admin'
        
        # Get the product details
        if is_admin:
            # Admin can delete any product
            cursor.execute("SELECT image FROM products WHERE id = %s", (product_id,))
        else:
            # Seller can only delete their own products
            cursor.execute("SELECT image FROM products WHERE id = %s AND seller_email = %s", 
                          (product_id, session['email']))
        
        product = cursor.fetchone()
        
        if product:
            # Delete the product from database
            if is_admin:
                cursor.execute("DELETE FROM products WHERE id = %s", (product_id,))
            else:
                cursor.execute("DELETE FROM products WHERE id = %s AND seller_email = %s", 
                             (product_id, session['email']))
            connection.commit()
            
            # Delete the image files if they exist (handle multiple images)
            if product.get('image'):
                # Split comma-separated image filenames
                image_filenames = [img.strip() for img in product['image'].split(',') if img.strip()]
                
                for image_filename in image_filenames:
                    image_path = os.path.join(app.config['UPLOAD_FOLDER'], image_filename)
                    if os.path.exists(image_path):
                        try:
                            os.remove(image_path)
                            print(f"Deleted image file: {image_filename}")
                        except Exception as e:
                            print(f"Error deleting image file {image_filename}: {e}")
            
            # Return JSON for AJAX requests
            if request.is_json or request.headers.get('Content-Type') == 'application/json':
                return jsonify({'success': True, 'message': 'Product deleted successfully'})
            
            flash('Product deleted successfully!', 'success')
        else:
            if request.is_json or request.headers.get('Content-Type') == 'application/json':
                return jsonify({'success': False, 'error': 'Product not found or permission denied'}), 404
            flash('Product not found or you do not have permission to delete it.', 'error')
            
    except Exception as e:
        print(f"Error deleting product: {str(e)}")
        if request.is_json or request.headers.get('Content-Type') == 'application/json':
            return jsonify({'success': False, 'error': str(e)}), 500
        flash(f'Error deleting product: {str(e)}', 'error')
    finally:
        cursor.close()
        connection.close()
    
    # Redirect for non-AJAX requests
    return redirect(url_for('products'))

@app.route('/flag_product/<int:product_id>', methods=['POST'])
def flag_product(product_id):
    """Admin route to flag a product for violation"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    # Check if user is admin
    if session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'error': 'Unauthorized. Admin access required.'}), 403
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get request data
        data = request.get_json()
        reason = data.get('reason', '').strip()
        send_email = data.get('send_email', True)
        
        if not reason:
            return jsonify({'success': False, 'error': 'Reason is required'}), 400
        
        # Get product and seller details
        cursor.execute("""
            SELECT p.id, p.name, p.seller_email, 
                   u.first_name, u.last_name, u.email as seller_email_confirm
            FROM products p
            JOIN users u ON p.seller_email = u.email
            WHERE p.id = %s
        """, (product_id,))
        
        product = cursor.fetchone()
        
        if not product:
            return jsonify({'success': False, 'error': 'Product not found'}), 404
        
        # Add flag_reason and flagged_at columns to products table if they don't exist
        # This is a safe operation that will only add columns if they don't exist
        try:
            cursor.execute("""
                ALTER TABLE products 
                ADD COLUMN IF NOT EXISTS flag_reason TEXT,
                ADD COLUMN IF NOT EXISTS flagged_at TIMESTAMP NULL,
                ADD COLUMN IF NOT EXISTS flagged_by VARCHAR(255),
                ADD COLUMN IF NOT EXISTS is_flagged BOOLEAN DEFAULT FALSE
            """)
        except:
            # If the above syntax doesn't work (older MySQL), try individual statements
            try:
                cursor.execute("ALTER TABLE products ADD COLUMN flag_reason TEXT")
            except:
                pass
            try:
                cursor.execute("ALTER TABLE products ADD COLUMN flagged_at TIMESTAMP NULL")
            except:
                pass
            try:
                cursor.execute("ALTER TABLE products ADD COLUMN flagged_by VARCHAR(255)")
            except:
                pass
            try:
                cursor.execute("ALTER TABLE products ADD COLUMN is_flagged BOOLEAN DEFAULT FALSE")
            except:
                pass
        
        # Update product with flag information
        cursor.execute("""
            UPDATE products 
            SET flag_reason = %s, 
                flagged_at = NOW(),
                flagged_by = %s,
                is_flagged = TRUE
            WHERE id = %s
        """, (reason, session['email'], product_id))
        
        connection.commit()
        
        # Create in-app notification for seller
        try:
            seller_email = product['seller_email']
            product_name = product['name']
            
            notification_message = f"⚠️ Your product '{product_name}' has been flagged for policy violation. Reason: {reason}. Please review and take appropriate action."
            
            cursor.execute("""
                INSERT INTO notifications (seller_email, message, type, is_read, created_at)
                VALUES (%s, %s, %s, FALSE, NOW())
            """, (seller_email, notification_message, 'product_flagged'))
            
            connection.commit()
            print(f"✅ In-app notification created for seller: {seller_email}")
            
        except Exception as notif_error:
            print(f"Error creating in-app notification: {notif_error}")
            # Don't fail the request if notification fails
        
        # Send email notification to seller if requested
        if send_email:
            try:
                seller_name = f"{product['first_name']} {product['last_name']}"
                product_name = product['name']
                seller_email = product['seller_email']
                
                # Create and send email
                msg = Message(
                    subject=f"⚠️ Product Flagged for Policy Violation - {product_name}",
                    sender=app.config["MAIL_DEFAULT_SENDER"],
                    recipients=[seller_email]
                )
                
                msg.html = f"""
                <!DOCTYPE html>
                <html>
                <head>
                    <style>
                        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                        .header {{ background: linear-gradient(135deg, #ffc107 0%, #ff9800 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
                        .header h1 {{ margin: 0; font-size: 24px; }}
                        .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
                        .warning-box {{ background: #fff3cd; border-left: 4px solid #ffc107; padding: 15px; margin: 20px 0; border-radius: 5px; }}
                        .reason-box {{ background: white; border: 1px solid #ddd; padding: 15px; margin: 20px 0; border-radius: 5px; }}
                        .footer {{ text-align: center; margin-top: 30px; color: #666; font-size: 12px; }}
                        .button {{ display: inline-block; padding: 12px 30px; background: #2c3e50; color: white; text-decoration: none; border-radius: 5px; margin: 20px 0; }}
                    </style>
                </head>
                <body>
                    <div class="container">
                        <div class="header">
                            <h1>⚠️ Product Flagged for Policy Violation</h1>
                        </div>
                        <div class="content">
                            <p>Dear {seller_name},</p>
                            
                            <div class="warning-box">
                                <strong>⚠️ Important Notice</strong><br>
                                Your product has been flagged by our admin team for policy violation.
                            </div>
                            
                            <p><strong>Product Name:</strong> {product_name}</p>
                            
                            <div class="reason-box">
                                <strong>Reason for Flagging:</strong><br>
                                {reason}
                            </div>
                            
                            <p><strong>What This Means:</strong></p>
                            <ul>
                                <li>Your product is currently under review</li>
                                <li>It may be hidden from buyers until the issue is resolved</li>
                                <li>Repeated violations may result in account suspension</li>
                            </ul>
                            
                            <p><strong>Next Steps:</strong></p>
                            <ol>
                                <li>Review our platform policies and terms of service</li>
                                <li>Take appropriate action to address the violation</li>
                                <li>Contact our support team if you believe this is a mistake</li>
                            </ol>
                            
                            <p>If you have any questions or concerns, please don't hesitate to reach out to our support team.</p>
                            
                            <p>Best regards,<br>
                            <strong>MStyle E-Commerce Team</strong></p>
                        </div>
                        <div class="footer">
                            <p>This is an automated message from MStyle E-Commerce Platform</p>
                        </div>
                    </div>
                </body>
                </html>
                """
                
                mail.send(msg)
                print(f"✅ Email notification sent to seller: {seller_email}")
                
            except Exception as email_error:
                print(f"❌ Error sending email: {email_error}")
                import traceback
                traceback.print_exc()
                # Don't fail the request if email fails
        
        return jsonify({
            'success': True, 
            'message': 'Product has been flagged successfully. Seller has been notified via email and in-app notification.',
            'product_id': product_id
        })
        
    except Exception as e:
        print(f"Error flagging product: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/clear_product_flag/<int:product_id>', methods=['POST'])
def clear_product_flag(product_id):
    """Admin route to clear a product flag and mark it as safe"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    # Check if user is admin
    if session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'error': 'Unauthorized. Admin access required.'}), 403
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Check if product exists and is flagged
        cursor.execute("""
            SELECT id, name, flagged_at, flag_reason
            FROM products
            WHERE id = %s
        """, (product_id,))
        
        product = cursor.fetchone()
        
        if not product:
            return jsonify({'success': False, 'error': 'Product not found'}), 404
        
        if not product.get('flagged_at'):
            return jsonify({'success': False, 'error': 'Product is not flagged'}), 400
        
        # Clear the flag by setting flag fields to NULL
        cursor.execute("""
            UPDATE products 
            SET flag_reason = NULL, 
                flagged_at = NULL,
                flagged_by = NULL,
                is_flagged = FALSE
            WHERE id = %s
        """, (product_id,))
        
        connection.commit()
        
        return jsonify({
            'success': True, 
            'message': 'Product flag has been cleared successfully',
            'product_id': product_id
        })
        
    except Exception as e:
        print(f"Error clearing product flag: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/toggle_product_status/<int:product_id>', methods=['POST'])
def toggle_product_status(product_id):
    """Admin route to activate or deactivate a product"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Not logged in'}), 401
    
    # Check if user is admin
    if session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'error': 'Unauthorized. Admin access required.'}), 403
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get request data
        data = request.get_json()
        is_active = data.get('is_active', True)
        reason = data.get('reason', '').strip()
        
        # Check if product exists and get seller info
        cursor.execute("""
            SELECT p.id, p.name, p.seller_email,
                   u.first_name, u.last_name
            FROM products p
            JOIN users u ON p.seller_email = u.email
            WHERE p.id = %s
        """, (product_id,))
        product = cursor.fetchone()
        
        if not product:
            return jsonify({'success': False, 'error': 'Product not found'}), 404
        
        # Add is_active column to products table if it doesn't exist
        try:
            cursor.execute("SHOW COLUMNS FROM products LIKE 'is_active'")
            if not cursor.fetchone():
                cursor.execute("""
                    ALTER TABLE products 
                    ADD COLUMN is_active BOOLEAN DEFAULT TRUE
                """)
                connection.commit()
        except Exception as e:
            print(f"Error checking/adding is_active column: {e}")
        
        # Update product status
        cursor.execute("""
            UPDATE products 
            SET is_active = %s
            WHERE id = %s
        """, (is_active, product_id))
        
        connection.commit()
        
        status_text = 'activated' if is_active else 'deactivated'
        
        # Send notification to seller
        try:
            seller_email = product['seller_email']
            product_name = product['name']
            seller_name = f"{product['first_name']} {product['last_name']}"
            
            if is_active:
                notification_message = f"✅ Your product '{product_name}' has been activated by admin and is now visible to buyers."
                notification_type = "product_activated"
                email_subject = f"✅ Product Activated - {product_name}"
                email_title = "Product Activated"
                email_icon = "✅"
                email_color = "#28a745"
                reason_text = ""
            else:
                notification_message = f"⚠️ Your product '{product_name}' has been deactivated by admin and is no longer visible to buyers."
                if reason:
                    notification_message += f" Reason: {reason}"
                notification_type = "product_deactivated"
                email_subject = f"⚠️ Product Deactivated - {product_name}"
                email_title = "Product Deactivated"
                email_icon = "⚠️"
                email_color = "#dc3545"
                reason_text = f"<p><strong>Reason:</strong> {reason}</p>" if reason else ""
            
            # Create in-app notification
            cursor.execute("""
                INSERT INTO notifications (seller_email, message, type, is_read, created_at)
                VALUES (%s, %s, %s, FALSE, NOW())
            """, (seller_email, notification_message, notification_type))
            
            connection.commit()
            print(f"✅ In-app notification created for seller: {seller_email}")
            
            # Send email notification
            try:
                msg = Message(
                    subject=email_subject,
                    sender=app.config["MAIL_DEFAULT_SENDER"],
                    recipients=[seller_email]
                )
                
                msg.html = f"""
                <!DOCTYPE html>
                <html>
                <head>
                    <style>
                        body {{ font-family: Arial, sans-serif; line-height: 1.6; color: #333; }}
                        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
                        .header {{ background: linear-gradient(135deg, {email_color} 0%, {email_color}dd 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }}
                        .header h1 {{ margin: 0; font-size: 24px; }}
                        .content {{ background: #f9f9f9; padding: 30px; border-radius: 0 0 10px 10px; }}
                        .info-box {{ background: white; border: 1px solid #ddd; padding: 15px; margin: 20px 0; border-radius: 5px; }}
                        .footer {{ text-align: center; margin-top: 30px; color: #666; font-size: 12px; }}
                    </style>
                </head>
                <body>
                    <div class="container">
                        <div class="header">
                            <h1>{email_icon} {email_title}</h1>
                        </div>
                        <div class="content">
                            <p>Dear {seller_name},</p>
                            
                            <div class="info-box">
                                <p><strong>Product Name:</strong> {product_name}</p>
                                <p><strong>Status:</strong> {status_text.capitalize()}</p>
                                {reason_text}
                            </div>
                            
                            <p>Your product has been {status_text} by our admin team.</p>
                            {f'<p><strong>Reason provided:</strong> {reason}</p>' if reason else ''}
                            
                            <p>If you have any questions or concerns, please contact our support team.</p>
                            
                            <p>Best regards,<br>
                            <strong>MStyle E-Commerce Team</strong></p>
                        </div>
                        <div class="footer">
                            <p>This is an automated message from MStyle E-Commerce Platform</p>
                        </div>
                    </div>
                </body>
                </html>
                """
                
                mail.send(msg)
                print(f"✅ Email notification sent to seller: {seller_email}")
                
            except Exception as email_error:
                print(f"❌ Error sending email: {email_error}")
                import traceback
                traceback.print_exc()
                
        except Exception as notif_error:
            print(f"❌ Error creating notification: {notif_error}")
            import traceback
            traceback.print_exc()
            # Don't fail the request if notification fails
        
        return jsonify({
            'success': True, 
            'message': f'Product has been {status_text} successfully. Seller has been notified via email and in-app notification.',
            'product_id': product_id,
            'is_active': is_active
        })
        
    except Exception as e:
        print(f"Error toggling product status: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/checkout_single_product', methods=['POST'])
def checkout_single_product():
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please log in to checkout'})

    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        # Get product details from the form
        product_id = request.form.get('product_id')
        try:
            quantity = int(request.form.get('quantity', '1'))
        except ValueError:
            return jsonify({'success': False, 'error': 'Invalid quantity value'})
            
        size = request.form.get('size')
        selected_color = request.form.get('product_variation', '')  # Get the selected color
        color_specific_image = request.form.get('product_image', '')  # Get the color-specific image
        
        # Get promotional pricing information from form
        product_price = request.form.get('product_price')  # This is the promotional price if promotion exists
        original_price = request.form.get('original_price')
        has_promotion = request.form.get('has_promotion', 'False') == 'True'
        discount_amount = request.form.get('discount_amount', '0')
        
        # Validate inputs
        if not product_id or quantity < 1:
            return jsonify({'success': False, 'error': 'Invalid product or quantity'})

        # Get product details
        cursor.execute("SELECT * FROM products WHERE id = %s", (product_id,))
        product = cursor.fetchone()

        if not product:
            return jsonify({'success': False, 'error': 'Product not found'})

        # Convert product quantity to integer for comparison
        product_quantity = int(product['quantity'])
        
        # Check if product is in stock
        if product_quantity < quantity:
            return jsonify({'success': False, 'error': 'Insufficient stock'})

        # Clear any existing checkout items for this user
        cursor.execute("DELETE FROM checkout WHERE email = %s", (session['email'],))

        # Use promotional price if provided, otherwise fall back to product price
        try:
            if product_price and product_price.strip():
                price = float(product_price)  # Use promotional price from form
            else:
                price = float(product['price']) if product['price'] is not None else 0.0  # Fallback to regular price
        except (ValueError, TypeError):
            return jsonify({'success': False, 'error': 'Invalid product price'})

        # Use color-specific image if provided, otherwise fall back to first product image
        if color_specific_image:
            checkout_image = color_specific_image
        elif product['image']:
            checkout_image = product['image'].split(',')[0].strip()
        else:
            checkout_image = ''
        
        # Debug logging
        print(f"DEBUG - Checkout Single Product:")
        print(f"  Selected Color: {selected_color}")
        print(f"  Color Specific Image: {color_specific_image}")
        print(f"  Final Checkout Image: {checkout_image}")
        print(f"  All Product Images: {product['image']}")

        # Check if product has free shipping promotion
        shipping_fee = 50  # Default shipping fee
        cursor.execute("""
            SELECT pr.type 
            FROM promotions pr
            LEFT JOIN promotion_products pp ON pr.id = pp.promotion_id
            LEFT JOIN promotion_categories pc ON pr.id = pc.promotion_id
            LEFT JOIN products p ON (pp.product_id = p.id OR pc.category = p.category)
            WHERE pr.seller_email = %s
            AND pr.type = 'free_shipping'
            AND pr.is_active = 1
            AND CURDATE() BETWEEN pr.start_date AND pr.end_date
            AND (pp.product_id = %s OR pc.category = (SELECT category FROM products WHERE id = %s))
            LIMIT 1
        """, (product['seller_email'], product_id, product_id))
        free_shipping_promo = cursor.fetchone()
        if free_shipping_promo:
            shipping_fee = 0
            print(f"DEBUG - Free shipping applied for product: {product['name']}")

        # Add the single product to checkout
        cursor.execute("""
            INSERT INTO checkout 
            (id, name, price, quantity, variations, image, size, email, address, seller_email, product_id, shipping_fee) 
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            product_id,
            product['name'],
            price,
            quantity,
            selected_color,  # Use selected color instead of all variations
            checkout_image,  # Use color-specific image
            size,
            session['email'],
            session.get('address', ''),  # Add address from session
            product['seller_email'],
            product_id,
            shipping_fee
        ))

        connection.commit()
        
        # Set session flag to indicate this came from Buy Now
        session['checkout_source'] = 'buy_now'
        
        return jsonify({'success': True})

    except mysql.connector.Error as err:
        return jsonify({'success': False, 'error': f'Database error: {str(err)}'})
    except Exception as e:
        return jsonify({'success': False, 'error': f'An error occurred: {str(e)}'})
    finally:
        if 'connection' in locals():
            cursor.close()
            connection.close()

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/contact')
def contact():
    return render_template('contact.html')

@app.route('/privacy')
def privacy():
    return render_template('privacy.html')

@app.route('/wishlist')
def wishlist():
    if 'user_id' not in session:
        return redirect(url_for('home'))
        
    user_id = session['user_id']
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    
    # Get wishlist items for the current user
    cursor.execute("""
        SELECT p.* FROM wishlist w
        JOIN products p ON w.product_id = p.id
        WHERE w.user_id = %s
    """, (user_id,))
    wishlist_items = cursor.fetchall()
    
    # Get promotional products data for wishlist items
    promotional_products = get_promotional_products()
    
    # Get user name for header
    cursor.execute("SELECT first_name, last_name FROM users WHERE id = %s", (user_id,))
    user_data = cursor.fetchone()
    user_name = f"{user_data['first_name']} {user_data['last_name']}" if user_data else "User"
    
    cursor.close()
    conn.close()
    return render_template('wishlist.html', wishlist_items=wishlist_items, user_name=user_name, user_email=session.get('email', 'User'), promotional_products=promotional_products)

@app.route('/add-to-wishlist', methods=['POST'])
def add_to_wishlist():
    if 'user_id' not in session:
        return jsonify({'error': 'Please login first'}), 401
    
    try:
        data = request.get_json()
        user_id = session['user_id']
        product_id = data.get('product_id')
        
        print(f"Debug: user_id={user_id}, product_id={product_id}")  # Debug log
        
        if not product_id:
            return jsonify({'error': 'Product ID is required'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Ensure wishlist table exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS `wishlist` (
              `id` INT AUTO_INCREMENT PRIMARY KEY,
              `user_id` int(11) NOT NULL,
              `product_id` int(11) NOT NULL,
              `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
              UNIQUE KEY `unique_user_product` (`user_id`, `product_id`),
              INDEX `idx_user_id` (`user_id`),
              INDEX `idx_product_id` (`product_id`),
              FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE,
              FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE
            )
        """)
        conn.commit()
        
        # Check if item already exists in wishlist
        cursor.execute("SELECT id FROM wishlist WHERE user_id = %s AND product_id = %s", (user_id, product_id))
        existing_item = cursor.fetchone()
        
        if existing_item:
            # Remove from wishlist if already exists (toggle functionality)
            cursor.execute("DELETE FROM wishlist WHERE user_id = %s AND product_id = %s", (user_id, product_id))
            conn.commit()
            message = 'Item removed from wishlist'
            print(f"Debug: Item removed from wishlist")
        else:
            # Add to wishlist
            cursor.execute("INSERT INTO wishlist (user_id, product_id) VALUES (%s, %s)", (user_id, product_id))
            conn.commit()
            message = 'Item added to wishlist successfully!'
            print(f"Debug: Item added to wishlist")
        
        cursor.close()
        conn.close()
        
        response_data = {'success': True, 'message': message}
        print(f"Debug: Returning response: {response_data}")
        response = jsonify(response_data)
        response.headers['Content-Type'] = 'application/json'
        return response
        
    except Exception as e:
        print(f"Error adding to wishlist: {e}")
        import traceback
        traceback.print_exc()  # Print full error traceback
        error_response = {'success': False, 'error': f'Failed to add item to wishlist: {str(e)}'}
        print(f"Debug: Returning error response: {error_response}")
        return jsonify(error_response), 500

@app.route('/remove_from_wishlist', methods=['POST'])
def remove_from_wishlist():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    try:
        user_id = session['user_id']
        product_id = request.form.get('product_id')
        
        if not product_id:
            flash('Product ID is required', 'error')
            return redirect(url_for('wishlist'))
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Remove from wishlist
        cursor.execute("DELETE FROM wishlist WHERE user_id = %s AND product_id = %s", (user_id, product_id))
        conn.commit()
        
        cursor.close()
        conn.close()
        
        flash('Item removed from wishlist successfully!', 'success')
        return redirect(url_for('wishlist'))
        
    except Exception as e:
        print(f"Error removing from wishlist: {e}")
        flash('Failed to remove item from wishlist', 'error')
        return redirect(url_for('wishlist'))

@app.route('/test-wishlist')
def test_wishlist():
    """Test route to check wishlist table"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if table exists
        cursor.execute("SHOW TABLES LIKE 'wishlist'")
        table_exists = cursor.fetchone()
        
        if not table_exists:
            # Create the table
            cursor.execute("""
                CREATE TABLE `wishlist` (
                  `id` INT AUTO_INCREMENT PRIMARY KEY,
                  `user_id` int(11) NOT NULL,
                  `product_id` int(11) NOT NULL,
                  `created_at` timestamp DEFAULT CURRENT_TIMESTAMP,
                  UNIQUE KEY `unique_user_product` (`user_id`, `product_id`),
                  INDEX `idx_user_id` (`user_id`),
                  INDEX `idx_product_id` (`product_id`),
                  FOREIGN KEY (`user_id`) REFERENCES `users`(`id`) ON DELETE CASCADE,
                  FOREIGN KEY (`product_id`) REFERENCES `products`(`id`) ON DELETE CASCADE
                )
            """)
            conn.commit()
            result = "Wishlist table created successfully!"
        else:
            result = "Wishlist table already exists!"
        
        # Test a simple query
        cursor.execute("SELECT COUNT(*) FROM wishlist")
        count = cursor.fetchone()[0]
        result += f" Current wishlist items: {count}"
        
        cursor.close()
        conn.close()
        
        return f"<h1>Wishlist Test</h1><p>{result}</p>"
        
    except Exception as e:
        return f"<h1>Wishlist Test Error</h1><p>Error: {str(e)}</p>"

@app.route('/test-json')
def test_json():
    """Test JSON response"""
    return jsonify({'success': True, 'message': 'Test JSON response working!'})

def check_database_connection():
    """Check if database is accessible on startup"""
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("SELECT 1")
        
        # Create notifications table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                seller_email VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                type VARCHAR(50) DEFAULT 'order',
                is_read BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                order_id INT,
                INDEX idx_seller_email (seller_email),
                INDEX idx_created_at (created_at),
                INDEX idx_is_read (is_read)
            )
        """)
        
        # Create buyer_notifications table if it doesn't exist
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS buyer_notifications (
                id INT AUTO_INCREMENT PRIMARY KEY,
                buyer_email VARCHAR(255) NOT NULL,
                message TEXT NOT NULL,
                type VARCHAR(50) DEFAULT 'status_update',
                is_read BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                order_id INT,
                INDEX idx_buyer_email (buyer_email),
                INDEX idx_created_at (created_at),
                INDEX idx_is_read (is_read)
            )
        """)
        
        cursor.close()
        db.close()
        print("✓ Database connection successful")
        return True
    except Exception as e:
        print(f"✗ Database connection failed: {e}")
        print("Please ensure MySQL server is running and the 'mstyle' database exists")
        return False

# Notification API endpoints
@app.route('/api/seller/notifications')
def get_seller_notifications():
    """Get notifications for the logged-in seller"""
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    print(f"🔍 Fetching notifications for: {seller_email} (type: {user_type})")
    print(f"🔍 Full session data: {dict(session)}")
    
    # More flexible user type checking
    if not seller_email:
        print(f"❌ No email in session")
        return jsonify({'success': False, 'error': 'No email in session'}), 401
    
    # Check if user_type is seller (case insensitive) or if no user_type restriction for debugging
    if user_type and user_type.lower() != 'seller':
        print(f"❌ User type mismatch - Expected: seller, Got: {user_type}")
        return jsonify({'success': False, 'error': f'User type mismatch. Expected: seller, Got: {user_type}'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get notifications for this seller, ordered by newest first
        cursor.execute("""
            SELECT id, message, type, is_read, created_at
            FROM notifications 
            WHERE seller_email = %s 
            ORDER BY created_at DESC 
            LIMIT 20
        """, (seller_email,))
        
        notifications = cursor.fetchall()
        print(f"📋 Found {len(notifications)} notifications for {seller_email}")
        
        # Convert datetime objects to strings and use type from database
        for notification in notifications:
            if notification['created_at']:
                notification['created_at'] = notification['created_at'].isoformat()
            notification['read'] = bool(notification['is_read'])
            
            # Use the type from database, or determine from message content as fallback
            if not notification.get('type'):
                message = notification['message'].lower()
                if 'rider' in message and 'accepted' in message:
                    notification['type'] = 'rider_assigned'
                elif 'cancel' in message:
                    notification['type'] = 'cancellation'
                elif 'review' in message:
                    notification['type'] = 'review'
                elif 'low stock' in message:
                    notification['type'] = 'low_stock'
                elif 'out of stock' in message:
                    notification['type'] = 'out_of_stock'
                else:
                    notification['type'] = 'order'
        
        cursor.close()
        connection.close()
        
        print(f"✅ Returning {len(notifications)} notifications")
        return jsonify({
            'success': True,
            'notifications': notifications
        })
        
    except Exception as e:
        print(f"❌ Error fetching notifications for {seller_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/seller/notifications/mark-read', methods=['POST'])
def mark_notification_read():
    """Mark a specific notification as read"""
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    print(f"📝 Mark as read request - Seller: {seller_email}, Type: {user_type}")
    
    if not seller_email:
        print("❌ No email in session")
        return jsonify({'success': False, 'error': 'No email in session'}), 401
    
    if user_type and user_type.lower() != 'seller':
        print(f"❌ User type mismatch - Expected: seller, Got: {user_type}")
        return jsonify({'success': False, 'error': f'User type mismatch. Expected: seller, Got: {user_type}'}), 401
    
    connection = None
    cursor = None
    try:
        data = request.get_json()
        notification_id = data.get('notification_id')
        
        print(f"📝 Marking notification ID: {notification_id} as read for seller: {seller_email}")
        
        if not notification_id:
            print("❌ No notification ID provided")
            return jsonify({'success': False, 'error': 'Notification ID required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Check if notification exists and belongs to this seller
        cursor.execute("""
            SELECT id, is_read FROM notifications 
            WHERE id = %s AND seller_email = %s
        """, (notification_id, seller_email))
        
        notification = cursor.fetchone()
        
        if not notification:
            print(f"❌ Notification {notification_id} not found for seller {seller_email}")
            return jsonify({'success': False, 'error': 'Notification not found'}), 404
        
        print(f"📋 Found notification - ID: {notification[0]}, Currently read: {notification[1]}")
        
        # Mark notification as read (only if it belongs to this seller)
        cursor.execute("""
            UPDATE notifications 
            SET is_read = TRUE 
            WHERE id = %s AND seller_email = %s
        """, (notification_id, seller_email))
        
        affected_rows = cursor.rowcount
        print(f"💾 Updated {affected_rows} rows")
        
        connection.commit()
        
        print(f"✅ Notification {notification_id} marked as read successfully")
        return jsonify({'success': True, 'affected_rows': affected_rows})
        
    except Exception as e:
        print(f"❌ Error marking notification as read: {str(e)}")
        import traceback
        traceback.print_exc()
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/api/seller/notifications/mark-all-read', methods=['POST'])
def mark_all_notifications_read():
    """Mark all notifications as read for the logged-in seller"""
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    print(f"🔍 Mark all as read - Email: {seller_email}, User type: {user_type}")
    print(f"🔍 Full session data: {dict(session)}")
    
    if not seller_email:
        print(f"❌ No email in session")
        return jsonify({'success': False, 'error': 'No email in session. Please log in.'}), 401
    
    # More flexible user type checking - only check if user_type exists
    if user_type and user_type.lower() != 'seller':
        print(f"❌ User type mismatch - Expected: seller, Got: {user_type}")
        return jsonify({'success': False, 'error': f'Unauthorized. User type: {user_type}'}), 401
    
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Mark all notifications as read for this seller
        cursor.execute("""
            UPDATE notifications 
            SET is_read = TRUE 
            WHERE seller_email = %s AND is_read = FALSE
        """, (seller_email,))
        
        affected_rows = cursor.rowcount
        connection.commit()
        
        print(f"✅ Marked {affected_rows} notifications as read for seller: {seller_email}")
        return jsonify({'success': True, 'affected_rows': affected_rows})
        
    except Exception as e:
        print(f"Error marking all notifications as read: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/api/seller/notifications/delete', methods=['POST'])
def delete_notification():
    """Delete a specific notification"""
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    print(f"🗑️ Delete notification request - Seller: {seller_email}, Type: {user_type}")
    print(f"🔍 Full session data: {dict(session)}")
    
    # More flexible authentication - check if user_type contains 'seller' (case insensitive)
    if not seller_email:
        print(f"❌ No email in session")
        return jsonify({'success': False, 'error': 'No email in session. Please log in.'}), 401
    
    if user_type and user_type.lower() != 'seller':
        print(f"❌ User type mismatch - Expected: seller, Got: {user_type}")
        return jsonify({'success': False, 'error': f'Access denied. User type: {user_type}'}), 401
    
    connection = None
    cursor = None
    try:
        data = request.get_json()
        notification_id = data.get('notification_id')
        
        print(f"🔍 Delete request data: {data}")
        print(f"📋 Notification ID to delete: {notification_id}")
        
        if not notification_id:
            return jsonify({'success': False, 'error': 'Notification ID required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # First check if notification exists and belongs to this seller
        cursor.execute("""
            SELECT id, seller_email, message FROM notifications 
            WHERE id = %s AND seller_email = %s
        """, (notification_id, seller_email))
        
        notification = cursor.fetchone()
        
        if not notification:
            print(f"❌ Notification {notification_id} not found for seller {seller_email}")
            return jsonify({'success': False, 'error': 'Notification not found or unauthorized'}), 404
        
        print(f"📋 Found notification to delete: ID={notification[0]}, Seller={notification[1]}")
        
        # Delete notification
        cursor.execute("""
            DELETE FROM notifications 
            WHERE id = %s AND seller_email = %s
        """, (notification_id, seller_email))
        
        deleted_count = cursor.rowcount
        print(f"💾 Deleted {deleted_count} rows")
        
        connection.commit()
        
        print(f"✅ Notification {notification_id} deleted successfully for seller: {seller_email}")
        return jsonify({'success': True, 'deleted_count': deleted_count})
        
    except Exception as e:
        print(f"❌ Error deleting notification: {str(e)}")
        import traceback
        traceback.print_exc()
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/api/seller/notifications/delete-all', methods=['POST'])
def delete_all_notifications():
    """Delete all notifications for the logged-in seller"""
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    print(f"🗑️ Delete all notifications request - Seller: {seller_email}, Type: {user_type}")
    print(f"🔍 Full session data: {dict(session)}")
    
    # More flexible authentication
    if not seller_email:
        print(f"❌ No email in session")
        return jsonify({'success': False, 'error': 'No email in session. Please log in.'}), 401
    
    if user_type and user_type.lower() != 'seller':
        print(f"❌ User type mismatch - Expected: seller, Got: {user_type}")
        return jsonify({'success': False, 'error': f'Access denied. User type: {user_type}'}), 401
    
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # First count how many notifications exist
        cursor.execute("""
            SELECT COUNT(*) FROM notifications 
            WHERE seller_email = %s
        """, (seller_email,))
        
        count_before = cursor.fetchone()[0]
        print(f"📊 Found {count_before} notifications to delete for seller: {seller_email}")
        
        # Delete all notifications for this seller
        cursor.execute("""
            DELETE FROM notifications 
            WHERE seller_email = %s
        """, (seller_email,))
        
        deleted_count = cursor.rowcount
        print(f"💾 Actually deleted {deleted_count} notifications")
        
        connection.commit()
        
        print(f"✅ {deleted_count} notifications deleted successfully for seller: {seller_email}")
        return jsonify({'success': True, 'deleted_count': deleted_count})
        
    except Exception as e:
        print(f"❌ Error deleting all notifications: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

# Buyer Notification API endpoints
@app.route('/api/buyer/notifications')
def get_buyer_notifications():
    """Get notifications for the logged-in buyer"""
    buyer_email = session.get('email')
    user_type = session.get('user_type')
    
    print(f"🔍 Fetching buyer notifications for: {buyer_email} (type: {user_type})")
    print(f"🔍 Full session data: {dict(session)}")
    
    # More flexible user type checking
    if not buyer_email:
        print(f"❌ No email in session")
        return jsonify({'success': False, 'error': 'No email in session'}), 401
    
    # Check if user_type is buyer (case insensitive) or allow for debugging
    if user_type and user_type.lower() != 'buyer':
        print(f"❌ User type mismatch - Expected: buyer, Got: {user_type}")
        return jsonify({'success': False, 'error': f'User type mismatch. Expected: buyer, Got: {user_type}'}), 401
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get notifications for this buyer, ordered by newest first
        cursor.execute("""
            SELECT id, message, type, is_read, created_at, order_id
            FROM buyer_notifications 
            WHERE buyer_email = %s 
            ORDER BY created_at DESC 
            LIMIT 20
        """, (buyer_email,))
        
        notifications = cursor.fetchall()
        print(f"📋 Found {len(notifications)} buyer notifications for {buyer_email}")
        
        # Convert datetime objects to strings for JSON serialization
        for notification in notifications:
            if notification['created_at']:
                notification['created_at'] = notification['created_at'].isoformat()
            notification['read'] = bool(notification['is_read'])
        
        cursor.close()
        connection.close()
        
        print(f"✅ Returning {len(notifications)} buyer notifications")
        return jsonify({
            'success': True,
            'notifications': notifications
        })
        
    except Exception as e:
        print(f"❌ Error fetching buyer notifications for {buyer_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/buyer/notifications/mark-read', methods=['POST'])
def mark_buyer_notification_read():
    """Mark a specific buyer notification as read"""
    buyer_email = session.get('email')
    user_type = session.get('user_type')
    
    if not buyer_email or (user_type and user_type.lower() != 'buyer'):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    connection = None
    cursor = None
    try:
        data = request.get_json()
        notification_id = data.get('notification_id')
        
        if not notification_id:
            return jsonify({'success': False, 'error': 'Notification ID required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Mark notification as read (only if it belongs to this buyer)
        cursor.execute("""
            UPDATE buyer_notifications 
            SET is_read = TRUE 
            WHERE id = %s AND buyer_email = %s
        """, (notification_id, buyer_email))
        
        affected_rows = cursor.rowcount
        connection.commit()
        
        print(f"✅ Buyer notification {notification_id} marked as read")
        return jsonify({'success': True, 'affected_rows': affected_rows})
        
    except Exception as e:
        print(f"❌ Error marking buyer notification as read: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/api/buyer/notifications/mark-all-read', methods=['POST'])
def mark_all_buyer_notifications_read():
    """Mark all notifications as read for the logged-in buyer"""
    buyer_email = session.get('email')
    user_type = session.get('user_type')
    
    if not buyer_email or (user_type and user_type.lower() != 'buyer'):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Mark all notifications as read for this buyer
        cursor.execute("""
            UPDATE buyer_notifications 
            SET is_read = TRUE 
            WHERE buyer_email = %s AND is_read = FALSE
        """, (buyer_email,))
        
        affected_rows = cursor.rowcount
        connection.commit()
        
        print(f"✅ Marked {affected_rows} buyer notifications as read")
        return jsonify({'success': True, 'affected_rows': affected_rows})
        
    except Exception as e:
        print(f"Error marking all buyer notifications as read: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/api/buyer/notifications/delete', methods=['POST'])
def delete_buyer_notification():
    """Delete a specific buyer notification"""
    buyer_email = session.get('email')
    user_type = session.get('user_type')
    
    if not buyer_email or (user_type and user_type.lower() != 'buyer'):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    connection = None
    cursor = None
    try:
        data = request.get_json()
        notification_id = data.get('notification_id')
        
        if not notification_id:
            return jsonify({'success': False, 'error': 'Notification ID required'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Delete notification (only if it belongs to this buyer)
        cursor.execute("""
            DELETE FROM buyer_notifications 
            WHERE id = %s AND buyer_email = %s
        """, (notification_id, buyer_email))
        
        deleted_count = cursor.rowcount
        
        # Check if any row was affected
        if deleted_count == 0:
            return jsonify({'success': False, 'error': 'Notification not found or unauthorized'}), 404
        
        connection.commit()
        
        print(f"✅ Buyer notification {notification_id} deleted for buyer: {buyer_email}")
        return jsonify({'success': True, 'deleted_count': deleted_count})
        
    except Exception as e:
        print(f"❌ Error deleting buyer notification: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

@app.route('/api/buyer/notifications/delete-all', methods=['POST'])
def delete_all_buyer_notifications():
    """Delete all notifications for the logged-in buyer"""
    buyer_email = session.get('email')
    user_type = session.get('user_type')
    
    if not buyer_email or (user_type and user_type.lower() != 'buyer'):
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    connection = None
    cursor = None
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Delete all notifications for this buyer
        cursor.execute("""
            DELETE FROM buyer_notifications 
            WHERE buyer_email = %s
        """, (buyer_email,))
        
        deleted_count = cursor.rowcount
        connection.commit()
        
        print(f"✅ {deleted_count} buyer notifications deleted for buyer: {buyer_email}")
        return jsonify({'success': True, 'deleted_count': deleted_count})
        
    except Exception as e:
        print(f"❌ Error deleting all buyer notifications: {str(e)}")
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

def create_order_notification(seller_email, order_details):
    """Create a notification in the database when an order is placed"""
    connection = None
    cursor = None
    try:
        print(f"🔔 Creating notification for seller: {seller_email}")
        print(f"📦 Order details: {order_details}")
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create a summary message for the notification
        total_items = len(order_details)
        total_amount = sum(float(item['total_price']) for item in order_details)
        customer_email = order_details[0]['email'] if order_details else 'Unknown'
        
        if total_items == 1:
            item = order_details[0]
            message = f"New order: {item['name']} (Qty: {item['quantity']}) - ₱{total_amount:.2f} from {customer_email}"
        else:
            message = f"New order: {total_items} items - ₱{total_amount:.2f} from {customer_email}"
        
        print(f"📝 Notification message: {message}")
        
        # Insert notification
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type, is_read)
            VALUES (%s, %s, %s, FALSE)
        """, (seller_email, message, 'order'))
        
        # Get the inserted notification ID for confirmation
        notification_id = cursor.lastrowid
        print(f"💾 Notification inserted with ID: {notification_id}")
        
        connection.commit()
        
        print(f"✅ Notification created successfully for seller: {seller_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating notification for {seller_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        if connection:
            try:
                connection.rollback()
            except:
                pass
        return False
    finally:
        if cursor:
            cursor.close()
        if connection:
            connection.close()

def create_cancellation_notification(seller_email, order_name, reason, customer_email, order_id=None):
    """Create a notification in the database when an order is cancelled"""
    try:
        print(f"🚫 Creating cancellation notification for seller: {seller_email}")
        print(f"📦 Order: {order_name}, Reason: {reason}, Customer: {customer_email}")
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create cancellation message - include "cancelled" keyword so it's detected as cancellation type
        message = f"Order cancelled: {order_name} by {customer_email}. Reason: {reason}"
        
        print(f"📝 Cancellation notification message: {message}")
        
        # Insert notification with type
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type, is_read, created_at)
            VALUES (%s, %s, %s, FALSE, NOW())
        """, (seller_email, message, 'cancellation'))
        
        connection.commit()
        
        # Get the inserted notification ID for confirmation
        notification_id = cursor.lastrowid
        print(f"💾 Cancellation notification inserted with ID: {notification_id}")
        
        cursor.close()
        connection.close()
        
        print(f"✅ Cancellation notification created successfully for seller: {seller_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating cancellation notification for {seller_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def send_order_status_update_email(customer_email, order_details, new_status, seller_info=None):
    """Send order status update email to customer"""
    try:
        print(f"📧 Sending order status update email to customer: {customer_email}")
        print(f"📦 Order: {order_details['name']}, New Status: {new_status}")
        
        msg = Message(
            f'Order Status Update - {new_status}',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[customer_email]
        )
        
        # Create status-specific messages
        status_messages = {
            'Pending': {
                'title': 'Order Confirmed',
                'message': 'Your order has been confirmed and is being prepared.',
                'next_step': 'We will notify you once your order has been shipped.'
            },
            'Shipped': {
                'title': 'Order Shipped',
                'message': 'Great news! Your order has been shipped and is on its way to you.',
                'next_step': 'You should receive your order within 3-7 business days. We will notify you once it has been delivered.'
            },
            'Delivered': {
                'title': 'Order Delivered',
                'message': 'Your order has been successfully delivered!',
                'next_step': 'We hope you love your purchase! Please consider leaving a review.'
            }
        }
        
        status_info = status_messages.get(new_status, {
            'title': 'Order Status Updated',
            'message': f'Your order status has been updated to: {new_status}',
            'next_step': 'Thank you for your patience.'
        })
        
        # Format order details
        try:
            order_total = float(order_details.get('total_price', 0)) if order_details.get('total_price') else 0.0
        except (ValueError, TypeError):
            order_total = 0.0
        
        msg.body = f"""Hello!

{status_info['title']} - Order Update

ORDER DETAILS:
Product: {order_details['name']}
Quantity: {order_details['quantity']}
"""
        
        if order_details.get('variations'):
            msg.body += f"Color: {order_details['variations']}\n"
        if order_details.get('size'):
            msg.body += f"Size: {order_details['size']}\n"
            
        msg.body += f"""Total: ₱{order_total:.2f}
Order Date: {order_details.get('date', 'N/A')}

STATUS UPDATE:
{status_info['message']}

NEXT STEPS:
{status_info['next_step']}

DELIVERY ADDRESS:
{order_details.get('address', 'Address not available')}

Thank you for choosing MStyle!

Best regards,
MStyle Team
"""
        
        mail.send(msg)
        print(f"✅ Order status update email sent to customer: {customer_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error sending order status update email to {customer_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def notify_riders_of_new_order(order_id, order_details, seller_email):
    """Notify all available riders about a new confirmed order"""
    try:
        print(f"🏍️ Notifying riders about confirmed order {order_id}")
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get all active riders
        cursor.execute("""
            SELECT email, first_name, last_name 
            FROM users 
            WHERE user_type = 'Rider' 
            AND email IS NOT NULL
        """)
        
        riders = cursor.fetchall()
        
        if not riders:
            print("⚠️ No riders found in the system")
            cursor.close()
            connection.close()
            return False
        
        print(f"📧 Found {len(riders)} riders to notify")
        
        # Get seller information
        cursor.execute("""
            SELECT first_name, last_name, business_name, address, phone_number 
            FROM users 
            WHERE email = %s
        """, (seller_email,))
        
        seller_info = cursor.fetchone()
        seller_name = seller_info['business_name'] if seller_info and seller_info['business_name'] else f"{seller_info['first_name']} {seller_info['last_name']}" if seller_info else "Seller"
        seller_address = seller_info['address'] if seller_info else "Address not available"
        
        # Format order total
        try:
            order_total = float(order_details.get('total_price', 0)) if order_details.get('total_price') else 0.0
        except (ValueError, TypeError):
            order_total = 0.0
        
        # Send email and create in-app notification for each rider
        riders_notified = 0
        for rider in riders:
            try:
                # Send email notification
                msg = Message(
                    f'New Delivery Available - Order #{order_id}',
                    sender=app.config['MAIL_DEFAULT_SENDER'],
                    recipients=[rider['email']]
                )
                
                msg.body = f"""Hello {rider['first_name']}!

A new delivery order is now available for pickup!

ORDER DETAILS:
Order ID: #{order_id}
Product: {order_details['name']}
Quantity: {order_details['quantity']}
"""
                
                if order_details.get('variations'):
                    msg.body += f"Color: {order_details['variations']}\n"
                if order_details.get('size'):
                    msg.body += f"Size: {order_details['size']}\n"
                    
                msg.body += f"""Total Value: ₱{order_total:.2f}

PICKUP LOCATION:
Seller: {seller_name}
Address: {seller_address}

DELIVERY ADDRESS:
{order_details.get('address', 'Address not available')}

ACTION REQUIRED:
Log in to your rider dashboard to accept this delivery order.

Note: This order is available on a first-come, first-served basis.

Thank you for being part of MStyle!

Best regards,
MStyle Team
"""
                
                mail.send(msg)
                print(f"✅ Email sent to rider: {rider['email']}")
                
                # Create in-app notification for rider
                try:
                    notification_message = f"New delivery available! Order #{order_id} - {order_details['name']} (₱{order_total:.2f}). Pickup from {seller_name}."
                    cursor.execute("""
                        INSERT INTO rider_notifications (rider_email, message, order_id, is_read, created_at)
                        VALUES (%s, %s, %s, FALSE, NOW())
                    """, (rider['email'], notification_message, order_id))
                    connection.commit()
                    print(f"✅ In-app notification created for rider: {rider['email']}")
                except Exception as notif_error:
                    print(f"⚠️ Failed to create in-app notification for rider {rider['email']}: {str(notif_error)}")
                
                riders_notified += 1
                
            except Exception as rider_email_error:
                print(f"❌ Failed to send email to rider {rider['email']}: {str(rider_email_error)}")
                continue
        
        cursor.close()
        connection.close()
        
        print(f"✅ Successfully notified {riders_notified} out of {len(riders)} riders")
        return riders_notified > 0
        
    except Exception as e:
        print(f"❌ Error notifying riders: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def create_buyer_notification(customer_email, order_details, status, order_id=None):
    """Create a notification in the database for buyer when order status is updated"""
    try:
        print(f"🔔 Creating buyer notification for customer: {customer_email}")
        print(f"📦 Order: {order_details['name']}, Status: {status}")
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create status-specific message for buyer
        status_messages = {
            'Pending': f"Your order '{order_details['name']}' has been confirmed and is being prepared.",
            'Shipped': f"Great news! Your order '{order_details['name']}' has been shipped and is on the way.",
            'Delivered': f"Your order '{order_details['name']}' has been delivered successfully!"
        }
        
        message = status_messages.get(status, f"Your order '{order_details['name']}' status has been updated to: {status}")
        
        # Determine notification type
        notification_type = 'status_update'
        if status == 'Delivered':
            notification_type = 'delivered'
        elif status == 'Shipped':
            notification_type = 'shipped'
        
        print(f"📝 Buyer notification message: {message}")
        
        # Insert notification (using buyer_email instead of seller_email)
        cursor.execute("""
            INSERT INTO buyer_notifications (buyer_email, message, type, is_read, order_id)
            VALUES (%s, %s, %s, FALSE, %s)
        """, (customer_email, message, notification_type, order_id))
        
        # Get the inserted notification ID for confirmation
        notification_id = cursor.lastrowid
        print(f"💾 Buyer notification inserted with ID: {notification_id}")
        
        # Commit the transaction to save the notification
        connection.commit()
        print(f"✅ Buyer notification committed to database")
        
        cursor.close()
        connection.close()
        
        print(f"✅ Buyer notification created successfully for customer: {customer_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating buyer notification for {customer_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

@app.route('/test-notifications')
def test_notifications():
    """Test route to create sample notifications (for development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    try:
        # Get current seller email from session, or use test email
        seller_email = session.get('email', 'seller@test.com')
        
        # Create a test notification
        test_order = [{
            'name': 'Test Product - Premium T-Shirt',
            'quantity': 2,
            'total_price': 1299.99,
            'email': 'customer@test.com',
            'variations': 'Blue',
            'size': 'Large'
        }]
        
        print(f"🧪 Creating test notification for seller: {seller_email}")
        
        success = create_order_notification(seller_email, test_order)
        
        if success:
            return f"✅ Test notification created for {seller_email}<br><br>Check your notifications dropdown!"
        else:
            return "❌ Failed to create test notification"
            
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/test-notifications-for-seller/<seller_email>')
def test_notifications_for_seller(seller_email):
    """Test route to create notifications for a specific seller (for development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    try:
        # Create a test notification for specific seller
        test_order = [{
            'name': 'Test Order - Casual Shirt',
            'quantity': 1,
            'total_price': 899.50,
            'email': 'testcustomer@example.com',
            'variations': 'Red',
            'size': 'Medium'
        }]
        
        print(f"🧪 Creating test notification for specific seller: {seller_email}")
        
        success = create_order_notification(seller_email, test_order)
        
        if success:
            return f"✅ Test notification created for {seller_email}<br><br>The seller should see this in their notifications dropdown!"
        else:
            return "❌ Failed to create test notification"
            
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/test-cancellation-notification')
def test_cancellation_notification():
    """Test route to create sample cancellation notifications (for development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    try:
        # Get current seller email from session, or use test email
        seller_email = session.get('email', 'seller@test.com')
        
        # Create a test cancellation notification
        order_name = 'Test Product - Premium Jacket'
        reason = 'Changed my mind about the purchase'
        customer_email = 'customer@test.com'
        
        print(f"🧪 Creating test cancellation notification for seller: {seller_email}")
        
        success = create_cancellation_notification(seller_email, order_name, reason, customer_email)
        
        if success:
            return f"✅ Test cancellation notification created for {seller_email}<br><br>Check your notifications dropdown for the cancellation!"
        else:
            return "❌ Failed to create test cancellation notification"
            
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/test-cancellation-for-seller/<seller_email>')
def test_cancellation_for_seller(seller_email):
    """Test route to create cancellation notifications for a specific seller (for development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    try:
        # Create a test cancellation notification for specific seller
        order_name = 'Test Product - Business Suit'
        reason = "Size doesn't fit properly"
        customer_email = 'testcustomer@example.com'
        
        print(f"🧪 Creating test cancellation notification for specific seller: {seller_email}")
        
        success = create_cancellation_notification(seller_email, order_name, reason, customer_email)
        
        if success:
            return f"✅ Test cancellation notification created for {seller_email}<br><br>The seller should see this cancellation in their notifications dropdown!"
        else:
            return "❌ Failed to create test cancellation notification"
            
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/test-notifications-page')
def test_notifications_page():
    """Test page for notifications system (for development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    return render_template('test_notifications.html')

@app.route('/debug-auth')
def debug_auth():
    """Debug route to check authentication status for notifications"""
    if not app.debug:
        return "Not available in production", 404
    
    seller_email = session.get('email')
    user_type = session.get('user_type')
    
    auth_status = {
        'email': seller_email,
        'user_type': user_type,
        'has_email': bool(seller_email),
        'is_seller': user_type and user_type.lower() == 'seller',
        'full_session': dict(session)
    }
    
    result = f"""
    <h2>Authentication Debug</h2>
    <div style="background: #f0f0f0; padding: 15px; border-radius: 5px;">
        <h3>Authentication Status:</h3>
        <ul>
            <li><strong>Email:</strong> {auth_status['email'] or 'Not set'}</li>
            <li><strong>User Type:</strong> {auth_status['user_type'] or 'Not set'}</li>
            <li><strong>Has Email:</strong> {'✅ Yes' if auth_status['has_email'] else '❌ No'}</li>
            <li><strong>Is Seller:</strong> {'✅ Yes' if auth_status['is_seller'] else '❌ No'}</li>
        </ul>
        
        <h3>Full Session Data:</h3>
        <pre>{auth_status['full_session']}</pre>
        
        <h3>API Access Status:</h3>
        <ul>
            <li><strong>Can access notifications API:</strong> {'✅ Yes' if auth_status['has_email'] and auth_status['is_seller'] else '❌ No'}</li>
            <li><strong>Can delete notifications:</strong> {'✅ Yes' if auth_status['has_email'] and auth_status['is_seller'] else '❌ No'}</li>
        </ul>
    </div>
    
    <h3>Quick Actions:</h3>
    <p><a href="/debug-session">View Session Details</a></p>
    <p><a href="/debug-notifications">View All Notifications</a></p>
    <p><a href="/test-notifications-page">Test Notifications</a></p>
    <p><a href="/set-test-session">Set Test Seller Session</a></p>
    """
    
    return result

@app.route('/set-test-session')
def set_test_session():
    """Set a test seller session for debugging (development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    # Set test session data
    session['email'] = 'test-seller@example.com'
    session['user_type'] = 'seller'
    session['user_id'] = 999
    session['first_name'] = 'Test Seller'
    
    return """
    <h2>✅ Test Seller Session Set</h2>
    <p>Session has been set with test seller data:</p>
    <ul>
        <li><strong>Email:</strong> test-seller@example.com</li>
        <li><strong>User Type:</strong> seller</li>
        <li><strong>User ID:</strong> 999</li>
        <li><strong>First Name:</strong> Test Seller</li>
    </ul>
    
    <p>You can now test the notifications system:</p>
    <ul>
        <li><a href="/debug-auth">Check Authentication Status</a></li>
        <li><a href="/test-notifications">Create Test Notification</a></li>
        <li><a href="/api/seller/notifications">Test Notifications API</a></li>
        <li><a href="/test-status-update-email">Test Status Update Email</a></li>
    </ul>
    
    <p><strong>Note:</strong> This is for testing only. In production, users must log in properly.</p>
    """



@app.route('/test-status-update-email')
def test_status_update_email():
    """Test route to send a sample order status update email (for development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    try:
        # Sample order details
        test_order = {
            'name': 'Premium Business Suit',
            'quantity': 1,
            'total_price': 2499.99,
            'variations': 'Navy Blue',
            'size': 'Large',
            'date': '2024-01-15',
            'address': '123 Main Street, Brgy. San Antonio, Makati City, Metro Manila, 1200'
        }
        
        test_customer_email = 'customer@test.com'
        test_status = request.args.get('status', 'Shipped')
        
        print(f"🧪 Testing status update email for: {test_customer_email}")
        
        success = send_order_status_update_email(test_customer_email, test_order, test_status)
        
        if success:
            return f"""
            <h2>✅ Test Status Update Email Sent</h2>
            <p><strong>Customer Email:</strong> {test_customer_email}</p>
            <p><strong>Order:</strong> {test_order['name']}</p>
            <p><strong>New Status:</strong> {test_status}</p>
            <p><strong>Total:</strong> ₱{test_order['total_price']:.2f}</p>
            
            <p>Check the email inbox for the status update notification!</p>
            
            <h3>Test Other Statuses:</h3>
            <ul>
                <li><a href="/test-status-update-email?status=Pending">Test Pending Status</a></li>
                <li><a href="/test-status-update-email?status=Shipped">Test Shipped Status</a></li>
                <li><a href="/test-status-update-email?status=Delivered">Test Delivered Status</a></li>
            </ul>
            """
        else:
            return "❌ Failed to send test status update email"
            
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/debug-notifications')
def debug_notifications():
    """Debug route to check notifications in database (for development only)"""
    if not app.debug:
        return "Not available in production", 404
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get all notifications
        cursor.execute("""
            SELECT id, seller_email, message, type, is_read, created_at, order_id
            FROM notifications 
            ORDER BY created_at DESC 
            LIMIT 50
        """)
        
        notifications = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        # Format for display
        result = f"<h2>All Notifications in Database:</h2>"
        result += f"<p><strong>Current Session:</strong> {dict(session)}</p><br>"
        
        if notifications:
            result += f"<p><strong>Total notifications found:</strong> {len(notifications)}</p><br>"
            for notif in notifications:
                result += f"""
                <div style="border: 1px solid #ccc; padding: 10px; margin: 5px; background: #f9f9f9;">
                    <strong>ID:</strong> {notif['id']}<br>
                    <strong>Seller:</strong> {notif['seller_email']}<br>
                    <strong>Message:</strong> {notif['message']}<br>
                    <strong>Type:</strong> {notif['type']}<br>
                    <strong>Read:</strong> {notif['is_read']}<br>
                    <strong>Created:</strong> {notif['created_at']}<br>
                </div>
                """
        else:
            result += "<p>No notifications found in database.</p>"
        
        return result
        
    except Exception as e:
        return f"Error: {str(e)}"

@app.route('/api/notifications-bypass/<seller_email>')
def get_notifications_bypass(seller_email):
    """Debug route to get notifications for any seller (bypasses authentication)"""
    if not app.debug:
        return jsonify({'success': False, 'error': 'Not available in production'}), 404
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get notifications for specified seller
        cursor.execute("""
            SELECT id, message, type, is_read, created_at, order_id
            FROM notifications 
            WHERE seller_email = %s 
            ORDER BY created_at DESC 
            LIMIT 20
        """, (seller_email,))
        
        notifications = cursor.fetchall()
        print(f"📋 Found {len(notifications)} notifications for {seller_email} (bypass mode)")
        
        # Convert datetime objects to strings for JSON serialization
        for notification in notifications:
            if notification['created_at']:
                notification['created_at'] = notification['created_at'].isoformat()
            notification['read'] = bool(notification['is_read'])
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'notifications': notifications,
            'debug_info': {
                'seller_email': seller_email,
                'count': len(notifications),
                'bypass_mode': True
            }
        })
        
    except Exception as e:
        print(f"❌ Error fetching notifications for {seller_email} (bypass): {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500

def send_order_completion_notification(seller_email, order_details, customer_email):
    """Send notification to seller when buyer confirms order receipt"""
    try:
        print(f"📧 Sending order completion notification to seller: {seller_email}")
        
        msg = Message(
            'Order Completed - Customer Confirmed Receipt',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[seller_email]
        )
        
        try:
            order_total = float(order_details.get('total_price', 0)) if order_details.get('total_price') else 0.0
        except (ValueError, TypeError):
            order_total = 0.0
        
        msg.body = f"""Hello!

Great news! Your customer has confirmed receipt of their order.

ORDER COMPLETED:
Product: {order_details['name']}
Quantity: {order_details['quantity']}
Customer: {customer_email}
Total: ₱{order_total:.2f}

The order has been marked as completed and the inventory has been updated.

Thank you for being a valued MStyle seller!

Best regards,
MStyle Team
"""
        
        mail.send(msg)
        print(f"✅ Order completion notification sent to seller: {seller_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error sending completion notification to {seller_email}: {str(e)}")
        return False

def auto_complete_delivered_orders():
    """Auto-complete orders that have been delivered for more than 7 days without buyer confirmation"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Find orders that should be auto-completed
        from datetime import datetime
        current_time = datetime.now()
        
        cursor.execute("""
            SELECT id, name, quantity, product_id, seller_email, email as customer_email, total_price
            FROM orders 
            WHERE status = 'Delivered' 
            AND auto_complete_at <= %s 
            AND is_auto_completed = FALSE
        """, (current_time,))
        
        orders_to_complete = cursor.fetchall()
        
        if not orders_to_complete:
            print("📦 No orders to auto-complete")
            return 0
        
        completed_count = 0
        
        for order in orders_to_complete:
            try:
                # Update order status to Completed and mark as auto-completed
                cursor.execute("""
                    UPDATE orders 
                    SET status = 'Completed', is_auto_completed = TRUE, received_at = %s
                    WHERE id = %s
                """, (current_time, order['id']))
                
                # Update product inventory
                cursor.execute("""
                    UPDATE products 
                    SET quantity = quantity - %s 
                    WHERE id = %s
                """, (int(order['quantity']), order['product_id']))
                
                connection.commit()
                
                # Send notification to seller
                try:
                    send_auto_completion_notification(order['seller_email'], order, order['customer_email'])
                except Exception as email_error:
                    print(f"❌ Failed to send auto-completion notification: {str(email_error)}")
                
                completed_count += 1
                print(f"✅ Auto-completed order {order['id']}: {order['name']}")
                
            except Exception as order_error:
                print(f"❌ Failed to auto-complete order {order['id']}: {str(order_error)}")
                connection.rollback()
        
        cursor.close()
        connection.close()
        
        print(f"📦 Auto-completed {completed_count} orders")
        return completed_count
        
    except Exception as e:
        print(f"❌ Error in auto_complete_delivered_orders: {str(e)}")
        return 0

def send_auto_completion_notification(seller_email, order_details, customer_email):
    """Send notification to seller when order is auto-completed"""
    try:
        msg = Message(
            'Order Auto-Completed - 7 Days Delivery Confirmation',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[seller_email]
        )
        
        try:
            order_total = float(order_details.get('total_price', 0)) if order_details.get('total_price') else 0.0
        except (ValueError, TypeError):
            order_total = 0.0
        
        msg.body = f"""Hello!

Your order has been automatically marked as completed after 7 days of delivery.

ORDER AUTO-COMPLETED:
Product: {order_details['name']}
Quantity: {order_details['quantity']}
Customer: {customer_email}
Total: ₱{order_total:.2f}

Since the customer did not report any issues within 7 days of delivery, 
the order has been automatically completed and the inventory has been updated.

Thank you for being a valued MStyle seller!

Best regards,
MStyle Team
"""
        
        mail.send(msg)
        print(f"✅ Auto-completion notification sent to seller: {seller_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error sending auto-completion notification to {seller_email}: {str(e)}")
        return False

def send_review_notification_email(seller_email, order_details, rating, review_text, customer_email):
    """Send email notification to seller when customer submits a review"""
    try:
        print(f"📧 Sending review notification email to seller: {seller_email}")
        
        msg = Message(
            f'New {rating}-Star Review Received!',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[seller_email]
        )
        
        # Create star display
        stars = "⭐" * int(rating)
        
        msg.body = f"""Hello!

Great news! You've received a new review for your product.

NEW REVIEW DETAILS:
Product: {order_details['name']}
Rating: {stars} ({rating}/5 stars)
Customer: {customer_email}

Review:
"{review_text}"

This review will help other customers discover your products and build trust in your brand.

Keep up the excellent work!

Best regards,
MStyle Team
"""
        
        mail.send(msg)
        print(f"✅ Review notification email sent to seller: {seller_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error sending review notification email to {seller_email}: {str(e)}")
        return False

def create_review_notification(seller_email, order_details, rating, review_text, customer_email, order_id):
    """Create a notification in the database for seller when customer submits a review"""
    try:
        print(f"🔔 Creating review notification for seller: {seller_email}")
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create star display for notification
        stars = "⭐" * int(rating)
        
        # Create notification message - include "review" keyword so it can be detected
        message = f"New {rating}-star review received for '{order_details['name']}' from customer {customer_email}. Review: \"{review_text[:100]}{'...' if len(review_text) > 100 else ''}\""
        
        print(f"📝 Review notification message: {message}")
        
        # Insert notification with type
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type, is_read, created_at)
            VALUES (%s, %s, %s, FALSE, NOW())
        """, (seller_email, message, 'review'))
        
        connection.commit()
        
        # Get the inserted notification ID for confirmation
        notification_id = cursor.lastrowid
        print(f"💾 Review notification inserted with ID: {notification_id}")
        
        cursor.close()
        connection.close()
        
        print(f"✅ Review notification created successfully for seller: {seller_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating review notification for {seller_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def send_issue_report_email(order_details, report_against, issue_type, issue_description, customer_email, issue_id):
    """Send email notification to admin/customer service when customer reports an issue"""
    try:
        print(f"📧 Sending issue report email for order {order_details['id']}")
        
        # Send to customer service email (you can change this to your customer service email)
        customer_service_email = 'stylemens2025@gmail.com'  # Change to your customer service email
        
        # Create subject with report_against information
        report_against_display = {
            'seller': 'Seller',
            'delivery': 'Delivery Service',
            'product': 'Product Quality',
            'platform': 'Platform',
            'other': 'Other'
        }.get(report_against, report_against.title())
        
        msg = Message(
            f'Issue Report #{issue_id} - {report_against_display} - {issue_type}',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[customer_service_email]
        )
        
        msg.body = f"""URGENT: Customer Issue Report

ISSUE DETAILS:
Issue ID: #{issue_id}
Report Against: {report_against_display}
Issue Type: {issue_type}
Order ID: {order_details['id']}
Product: {order_details.get('product_name', order_details.get('name', 'N/A'))}
Customer: {customer_email}
Seller: {order_details.get('seller_email', 'N/A')}

ISSUE DESCRIPTION:
{issue_description}

ORDER INFORMATION:
- Order Date: {order_details.get('date', 'N/A')}
- Order Status: {order_details.get('status', 'N/A')}
- Total Price: ₱{order_details.get('total_price', 0)}

PRIORITY LEVEL:
{
'HIGH - Seller Issue' if report_against == 'seller' else
'MEDIUM - Delivery Issue' if report_against == 'delivery' else
'HIGH - Product Quality Issue' if report_against == 'product' else
'LOW - Platform Issue' if report_against == 'platform' else
'MEDIUM - Other Issue'
}

Please review this issue and contact the customer as soon as possible.

Customer Service Dashboard: [Add your admin dashboard URL here]

Best regards,
MStyle System
"""
        
        mail.send(msg)
        print(f"✅ Issue report email sent to customer service: {customer_service_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error sending issue report email: {str(e)}")
        return False

def create_issue_notification(seller_email, order_details, report_against, issue_type, issue_description, customer_email, issue_id):
    """Create a notification in the database for seller when customer reports an issue"""
    try:
        print(f"🔔 Creating issue notification for seller: {seller_email}")
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create notification message with report_against information
        report_against_display = {
            'seller': 'against you (seller)',
            'delivery': 'about delivery service',
            'product': 'about product quality',
            'platform': 'about platform',
            'other': 'other issue'
        }.get(report_against, report_against)
        
        message = f"Customer {customer_email} reported an issue {report_against_display} for order #{order_details['id']} ({order_details.get('product_name', order_details.get('name', 'Product'))}). Issue: {issue_type} - {issue_description[:100]}{'...' if len(issue_description) > 100 else ''}"
        
        print(f"📝 Issue notification message: {message}")
        
        # Insert notification with type
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type, is_read, created_at)
            VALUES (%s, %s, %s, FALSE, NOW())
        """, (seller_email, message, 'issue'))
        
        connection.commit()
        
        # Get the inserted notification ID for confirmation
        notification_id = cursor.lastrowid
        print(f"💾 Issue notification inserted with ID: {notification_id}")
        
        cursor.close()
        connection.close()
        
        print(f"✅ Issue notification created successfully for seller: {seller_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating issue notification for {seller_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def send_issue_status_update_email(customer_email, customer_name, issue_id, issue_type, product_name, new_status, admin_response=''):
    """Send email notification to customer when admin updates issue status"""
    try:
        print(f"📧 Sending issue status update email to customer: {customer_email}")
        
        # Create status-specific messages
        status_messages = {
            'pending': {
                'title': 'Issue Report Received',
                'message': 'We have received your issue report and it is pending review.',
                'next_step': 'Our team will review your report and get back to you soon.'
            },
            'in_progress': {
                'title': 'Issue Under Investigation',
                'message': 'Your issue report is currently being investigated by our team.',
                'next_step': 'We are working to resolve this matter as quickly as possible.'
            },
            'resolved': {
                'title': 'Issue Resolved',
                'message': 'Your issue has been resolved!',
                'next_step': 'If you have any further concerns, please don\'t hesitate to contact us.'
            },
            'closed': {
                'title': 'Issue Closed',
                'message': 'Your issue report has been closed.',
                'next_step': 'Thank you for your patience. If you need further assistance, please submit a new report.'
            }
        }
        
        status_info = status_messages.get(new_status, {
            'title': 'Issue Status Updated',
            'message': f'Your issue status has been updated to: {new_status}',
            'next_step': 'Thank you for your patience.'
        })
        
        msg = Message(
            f'Issue Report Update - {status_info["title"]}',
            sender=app.config['MAIL_DEFAULT_SENDER'],
            recipients=[customer_email]
        )
        
        msg.body = f"""Hello {customer_name},

{status_info['title']}

ISSUE REPORT DETAILS:
Issue ID: #{issue_id}
Issue Type: {issue_type.replace('_', ' ').title()}
Product: {product_name}

STATUS UPDATE:
{status_info['message']}
"""
        
        if admin_response:
            msg.body += f"""
ADMIN RESPONSE:
{admin_response}
"""
        
        msg.body += f"""
NEXT STEPS:
{status_info['next_step']}

If you have any questions or concerns, please don't hesitate to contact our customer support team.

Thank you for your patience and understanding.

Best regards,
MStyle Customer Service Team
"""
        
        mail.send(msg)
        print(f"✅ Issue status update email sent to customer: {customer_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error sending issue status update email to {customer_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

def create_issue_status_notification(customer_email, issue_id, issue_type, product_name, new_status, admin_response='', order_id=None):
    """Create in-app notification for user (buyer/seller/rider) when admin updates issue status"""
    try:
        print(f"🔔 Creating issue status notification for user: {customer_email}")
        print(f"📋 Issue ID: {issue_id}, Status: {new_status}, Product: {product_name}")
        
        # Create status-specific messages
        status_messages = {
            'pending': f"Your issue report #{issue_id} for '{product_name}' is pending review.",
            'in_progress': f"Your issue report #{issue_id} for '{product_name}' is being investigated by our team.",
            'resolved': f"Great news! Your issue report #{issue_id} for '{product_name}' has been resolved.",
            'closed': f"Your issue report #{issue_id} for '{product_name}' has been closed."
        }
        
        message = status_messages.get(new_status, f"Your issue report #{issue_id} status has been updated to: {new_status}")
        
        if admin_response:
            message += f" Admin response: {admin_response[:100]}{'...' if len(admin_response) > 100 else ''}"
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        print(f"📝 Issue status notification message: {message}")
        
        # Determine user type to insert into correct notification table
        cursor.execute("SELECT email, user_type FROM users WHERE email = %s", (customer_email,))
        user = cursor.fetchone()
        
        if not user:
            print(f"⚠️ WARNING: User not found in users table: {customer_email}")
            print(f"⚠️ Defaulting to buyer_notifications table")
            user_type = 'Buyer'
        else:
            user_type = user['user_type']
            print(f"👤 Found user: {user['email']}, Type: '{user_type}' (raw)")
            print(f"👤 Type length: {len(user_type)}, Type repr: {repr(user_type)}")
        
        # Normalize user_type for comparison (strip whitespace and check case-insensitive)
        user_type_normalized = user_type.strip().lower() if user_type else ''
        
        print(f"👤 Normalized type: '{user_type_normalized}'")
        
        # Insert into appropriate notification table based on user type
        # Check case-insensitive to handle 'Rider', 'rider', 'RIDER', etc.
        if user_type_normalized == 'rider':
            print(f"🚴 ✅ CONFIRMED: Inserting into rider_notifications table for Rider")
            cursor.execute("""
                INSERT INTO rider_notifications (rider_email, message, order_id, is_read, created_at)
                VALUES (%s, %s, %s, FALSE, NOW())
            """, (customer_email, message, order_id))
            print(f"🚴 ✅ Successfully inserted into rider_notifications")
        elif user_type_normalized == 'seller':
            print(f"🏪 ✅ CONFIRMED: Inserting into notifications table for Seller")
            cursor.execute("""
                INSERT INTO notifications (seller_email, message, type, is_read, created_at)
                VALUES (%s, %s, %s, FALSE, NOW())
            """, (customer_email, message, 'issue_update'))
            print(f"🏪 ✅ Successfully inserted into notifications")
        else:
            # For Buyer and Admin - use buyer_notifications table
            print(f"👥 ✅ CONFIRMED: Inserting into buyer_notifications table for '{user_type}' (normalized: '{user_type_normalized}')")
            cursor.execute("""
                INSERT INTO buyer_notifications (buyer_email, message, type, is_read, order_id, created_at)
                VALUES (%s, %s, %s, FALSE, %s, NOW())
            """, (customer_email, message, 'issue_update', order_id))
            print(f"👥 ✅ Successfully inserted into buyer_notifications")
        
        connection.commit()
        
        # Get the inserted notification ID for confirmation
        notification_id = cursor.lastrowid
        print(f"💾 Issue status notification inserted with ID: {notification_id}")
        
        cursor.close()
        connection.close()
        
        print(f"✅ Issue status notification created successfully for {user_type}: {customer_email}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating issue status notification for {customer_email}: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

# Route to manually trigger auto-completion (for testing/admin use)
@app.route('/admin/auto-complete-orders')
def admin_auto_complete_orders():
    """Admin route to manually trigger auto-completion of orders"""
    # Add admin authentication check here if needed
    completed_count = auto_complete_delivered_orders()
    return f"Auto-completed {completed_count} orders"

#----------------------------------------------------------------------
# ORDER MONITORING ROUTES
#----------------------------------------------------------------------

@app.route('/order_monitoring')
def order_monitoring():
    """Admin route to monitor all orders"""
    # Check if user is admin
    if 'email' not in session or session.get('user_type') != 'Admin':
        flash('Access denied. Admin privileges required.', 'danger')
        return redirect(url_for('login'))
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get filter parameters
        search_query = request.args.get('search', '').strip()
        status_filter = request.args.get('status', '')
        payment_method_filter = request.args.get('payment_method', '')
        date_from = request.args.get('date_from', '')
        date_to = request.args.get('date_to', '')
        page = request.args.get('page', 1, type=int)
        per_page = 20
        
        # Build query with filters
        query = """
            SELECT 
                o.id as order_id,
                o.date as order_date,
                COALESCE(CONCAT(u.first_name, ' ', u.last_name), 'Unknown Buyer') as buyer_name,
                COALESCE(CONCAT(s.first_name, ' ', s.last_name), 'Unknown Seller') as seller_name,
                CAST(o.total_price AS DECIMAL(10,2)) as total_amount,
                o.payment_method,
                o.status as order_status,
                COALESCE(CONCAT(r.first_name, ' ', r.last_name), NULL) as rider_name,
                o.delivered_at,
                o.received_at,
                o.auto_complete_at,
                o.is_auto_completed
            FROM orders o
            LEFT JOIN users u ON o.email = u.email
            LEFT JOIN users s ON o.seller_email = s.email
            LEFT JOIN users r ON o.rider_email = r.email
            WHERE 1=1
        """
        
        params = []
        
        # Apply search filter
        if search_query:
            query += """ AND (
                o.id LIKE %s OR
                CONCAT(u.first_name, ' ', u.last_name) LIKE %s OR
                u.email LIKE %s OR
                CONCAT(s.first_name, ' ', s.last_name) LIKE %s OR
                s.email LIKE %s
            )"""
            search_pattern = f"%{search_query}%"
            params.extend([search_pattern, search_pattern, search_pattern, search_pattern, search_pattern])
        
        # Apply filters
        if status_filter:
            if status_filter == 'completed':
                # Completed means received_at or auto_complete_at is not null
                query += " AND (o.received_at IS NOT NULL OR o.auto_complete_at IS NOT NULL)"
            elif status_filter == 'cancelled':
                # Cancelled includes both 'rejected' and 'cancelled' status (case-insensitive)
                query += " AND LOWER(o.status) IN ('rejected', 'cancelled')"
            else:
                query += " AND LOWER(o.status) = LOWER(%s)"
                params.append(status_filter)
        
        if payment_method_filter:
            query += " AND o.payment_method = %s"
            params.append(payment_method_filter)
        
        if date_from:
            query += " AND DATE(o.date) >= %s"
            params.append(date_from)
        
        if date_to:
            query += " AND DATE(o.date) <= %s"
            params.append(date_to)
        
        # Get total count for pagination
        count_query = f"SELECT COUNT(*) as total FROM ({query}) as filtered_orders"
        cursor.execute(count_query, params)
        total_orders = cursor.fetchone()['total']
        
        # Calculate pagination
        total_pages = max(1, (total_orders + per_page - 1) // per_page)
        offset = (page - 1) * per_page
        
        # Add ordering and pagination
        query += " ORDER BY o.date DESC LIMIT %s OFFSET %s"
        params.extend([per_page, offset])
        
        # Execute main query
        cursor.execute(query, params)
        orders = cursor.fetchall()
        
        print(f"DEBUG: Found {len(orders)} orders")
        print(f"DEBUG: Total pages: {total_pages}, Current page: {page}")
        
        # Get order statistics
        cursor.execute("""
            SELECT 
                COUNT(*) as total_orders,
                SUM(CASE WHEN LOWER(status) = 'pending' THEN 1 ELSE 0 END) as pending_orders,
                SUM(CASE WHEN LOWER(status) = 'shipped' THEN 1 ELSE 0 END) as shipped_orders,
                SUM(CASE WHEN LOWER(status) = 'delivered' THEN 1 ELSE 0 END) as delivered_orders,
                SUM(CASE WHEN received_at IS NOT NULL OR auto_complete_at IS NOT NULL THEN 1 ELSE 0 END) as completed_orders,
                SUM(CASE WHEN LOWER(status) IN ('rejected', 'cancelled') THEN 1 ELSE 0 END) as cancelled_orders
            FROM orders
        """)
        stats = cursor.fetchone()
        
        # Debug: Check actual status values
        cursor.execute("SELECT DISTINCT status FROM orders")
        distinct_statuses = cursor.fetchall()
        print(f"DEBUG: Distinct order statuses in database: {[s['status'] for s in distinct_statuses]}")
        print(f"DEBUG: Stats - Total: {stats['total_orders']}, Cancelled: {stats['cancelled_orders']}")
        
        # Get available riders for assignment
        cursor.execute("""
            SELECT id, CONCAT(first_name, ' ', last_name) as name, email,
                   CASE 
                       WHEN email IN (SELECT DISTINCT rider_email FROM orders WHERE status IN ('Shipped', 'Out for Delivery'))
                       THEN 'Busy'
                       ELSE 'Available'
                   END as status
            FROM users 
            WHERE UPPER(user_type) = 'RIDER'
            ORDER BY first_name, last_name
        """)
        riders = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        return render_template('order_monitoring.html',
                             orders=orders,
                             riders=riders,
                             stats=stats,
                             current_page=page,
                             total_pages=total_pages,
                             prev_page=page - 1 if page > 1 else None,
                             next_page=page + 1 if page < total_pages else None)
        
    except Exception as e:
        print(f"Error in order_monitoring: {e}")
        import traceback
        traceback.print_exc()
        flash(f'Error loading order monitoring data: {str(e)}', 'danger')
        
        # Try to close connections if they exist
        try:
            if 'cursor' in locals() and cursor:
                cursor.close()
            if 'connection' in locals() and connection:
                connection.close()
        except:
            pass
            
        return redirect(url_for('admin_dashboard'))

@app.route('/admin/order/<int:order_id>/details')
def admin_get_order_details(order_id):
    """Get detailed information about a specific order"""
    if 'email' not in session or session.get('user_type') != 'Admin':
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get order details
        cursor.execute("""
            SELECT 
                o.id as order_id,
                o.date as order_date,
                o.status,
                o.delivered_at,
                o.received_at,
                o.auto_complete_at,
                o.is_auto_completed,
                COALESCE(CONCAT(u.first_name, ' ', u.last_name), 'Unknown Buyer') as buyer_name,
                u.email as buyer_email,
                u.phone_number as buyer_phone,
                o.address as delivery_address,
                COALESCE(CONCAT(s.first_name, ' ', s.last_name), 'Unknown Seller') as seller_name,
                s.email as seller_email,
                s.phone_number as seller_phone,
                o.total_price,
                o.payment_method,
                COALESCE(CONCAT(r.first_name, ' ', r.last_name), NULL) as rider_name,
                r.email as rider_email,
                r.phone_number as rider_phone,
                o.name as product_name,
                o.quantity,
                o.image as product_image,
                o.variations,
                o.size
            FROM orders o
            LEFT JOIN users u ON o.email = u.email
            LEFT JOIN users s ON o.seller_email = s.email
            LEFT JOIN users r ON o.rider_email = r.email
            WHERE o.id = %s
        """, (order_id,))
        
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'error': 'Order not found'}), 404
        
        # Format the response - handle varchar to numeric conversion
        try:
            total_amount = float(order['total_price']) if order['total_price'] else 0.0
        except (ValueError, TypeError):
            total_amount = 0.0
            
        try:
            quantity = int(order['quantity']) if order['quantity'] else 1
        except (ValueError, TypeError):
            quantity = 1
        
        response = {
            'order_id': order['order_id'],
            'order_date': order['order_date'].strftime('%Y-%m-%d %H:%M:%S') if order['order_date'] else '',
            'status': order['status'],
            'delivered_at': order['delivered_at'].strftime('%Y-%m-%d %H:%M:%S') if order['delivered_at'] else None,
            'received_at': order['received_at'].strftime('%Y-%m-%d %H:%M:%S') if order['received_at'] else None,
            'auto_complete_at': order['auto_complete_at'].strftime('%Y-%m-%d %H:%M:%S') if order['auto_complete_at'] else None,
            'is_auto_completed': order['is_auto_completed'],
            'buyer_name': order['buyer_name'],
            'buyer_email': order['buyer_email'],
            'buyer_phone': order['buyer_phone'] or 'N/A',
            'delivery_address': order['delivery_address'] or 'N/A',
            'seller_name': order['seller_name'],
            'seller_email': order['seller_email'],
            'seller_phone': order['seller_phone'] or 'N/A',
            'total_amount': f"{total_amount:.2f}",
            'payment_method': order['payment_method'],
            'rider_name': order['rider_name'] or 'Not Assigned',
            'rider_email': order['rider_email'] or 'N/A',
            'rider_phone': order['rider_phone'] or 'N/A',
            'items': [{
                'product_name': order['product_name'],
                'quantity': quantity,
                'price': f"{total_amount / quantity:.2f}" if quantity > 0 else "0.00",
                'subtotal': f"{total_amount:.2f}",
                'variations': order['variations'] or 'N/A',
                'size': order['size'] or 'N/A'
            }]
        }
        
        cursor.close()
        connection.close()
        
        return jsonify(response)
        
    except Exception as e:
        print(f"Error getting order details: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': 'Internal server error'}), 500

@app.route('/admin/order/update-status', methods=['POST'])
def admin_update_order_status():
    """Update order status"""
    if 'email' not in session or session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    try:
        order_id = request.form.get('order_id')
        new_status = request.form.get('status')
        notes = request.form.get('notes', '')
        
        if not order_id or not new_status:
            return jsonify({'success': False, 'message': 'Missing required fields'})
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get order details for notification
        cursor.execute("""
            SELECT o.email, o.seller_email, o.name as product_name
            FROM orders o
            WHERE o.id = %s
        """, (order_id,))
        
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'success': False, 'message': 'Order not found'})
        
        # Update order status
        cursor.execute("""
            UPDATE orders 
            SET status = %s
            WHERE id = %s
        """, (new_status, order_id))
        
        # Create notification for buyer
        notification_message = f"Your order #{order_id} ({order['product_name']}) status has been updated to: {new_status}"
        if notes:
            notification_message += f". Note: {notes}"
        
        cursor.execute("""
            INSERT INTO buyer_notifications (buyer_email, message, type, order_id)
            VALUES (%s, %s, 'status_update', %s)
        """, (order['email'], notification_message, order_id))
        
        # Create notification for seller
        seller_notification = f"Order #{order_id} ({order['product_name']}) status has been updated to: {new_status} by admin"
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type)
            VALUES (%s, %s, %s)
        """, (order['seller_email'], seller_notification, 'order'))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'message': 'Order status updated successfully'})
        
    except Exception as e:
        print(f"Error updating order status: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': 'Internal server error'}), 500

@app.route('/admin/order/assign-rider', methods=['POST'])
def assign_rider_to_order():
    """Assign a rider to an order"""
    if 'email' not in session or session.get('user_type') != 'Admin':
        return jsonify({'success': False, 'message': 'Unauthorized'}), 403
    
    try:
        order_id = request.form.get('order_id')
        rider_id = request.form.get('rider_id')
        
        if not order_id or not rider_id:
            return jsonify({'success': False, 'message': 'Missing required fields'})
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get rider email
        cursor.execute("""
            SELECT email, CONCAT(first_name, ' ', last_name) as rider_name
            FROM users 
            WHERE id = %s AND UPPER(user_type) = 'RIDER'
        """, (rider_id,))
        
        rider = cursor.fetchone()
        
        if not rider:
            return jsonify({'success': False, 'message': 'Rider not found'})
        
        # Get order details
        cursor.execute("""
            SELECT o.email, o.seller_email, o.name as product_name, o.address
            FROM orders o
            WHERE o.id = %s
        """, (order_id,))
        
        order = cursor.fetchone()
        
        if not order:
            return jsonify({'success': False, 'message': 'Order not found'})
        
        # Assign rider to order
        cursor.execute("""
            UPDATE orders 
            SET rider_email = %s
            WHERE id = %s
        """, (rider['email'], order_id))
        
        # Create notification for rider
        rider_notification = f"You have been assigned to deliver order #{order_id} ({order['product_name']}) to {order['address']}"
        cursor.execute("""
            INSERT INTO rider_notifications (rider_email, message, order_id)
            VALUES (%s, %s, %s)
        """, (rider['email'], rider_notification, order_id))
        
        # Create notification for buyer
        buyer_notification = f"Rider {rider['rider_name']} has been assigned to your order #{order_id}"
        cursor.execute("""
            INSERT INTO buyer_notifications (buyer_email, message, type, order_id)
            VALUES (%s, %s, 'rider_assigned', %s)
        """, (order['email'], buyer_notification, order_id))
        
        # Create notification for seller
        seller_notification = f"Rider {rider['rider_name']} has been assigned to order #{order_id}"
        cursor.execute("""
            INSERT INTO notifications (seller_email, message, type)
            VALUES (%s, %s, %s)
        """, (order['seller_email'], seller_notification, 'rider_assigned'))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({'success': True, 'message': 'Rider assigned successfully'})
        
    except Exception as e:
        print(f"Error assigning rider: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'message': 'Internal server error'}), 500

@app.route('/export_orders')
def export_orders():
    """Export orders to CSV"""
    if 'email' not in session or session.get('user_type') != 'Admin':
        flash('Access denied. Admin privileges required.', 'danger')
        return redirect(url_for('login'))
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get all orders
        cursor.execute("""
            SELECT 
                o.id as order_id,
                o.date as order_date,
                COALESCE(CONCAT(u.first_name, ' ', u.last_name), 'Unknown Buyer') as buyer_name,
                u.email as buyer_email,
                COALESCE(CONCAT(s.first_name, ' ', s.last_name), 'Unknown Seller') as seller_name,
                s.email as seller_email,
                CAST(o.total_price AS DECIMAL(10,2)) as total_amount,
                o.payment_method,
                o.status as order_status,
                COALESCE(CONCAT(r.first_name, ' ', r.last_name), NULL) as rider_name,
                o.name as product_name,
                o.quantity,
                o.address
            FROM orders o
            LEFT JOIN users u ON o.email = u.email
            LEFT JOIN users s ON o.seller_email = s.email
            LEFT JOIN users r ON o.rider_email = r.email
            ORDER BY o.date DESC
        """)
        
        orders = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        # Create CSV content
        import csv
        from io import StringIO
        
        output = StringIO()
        writer = csv.writer(output)
        
        # Write header
        writer.writerow([
            'Order ID', 'Order Date', 'Buyer Name', 'Buyer Email',
            'Seller Name', 'Seller Email', 'Product Name', 'Quantity',
            'Total Amount', 'Payment Method', 'Order Status', 
            'Assigned Rider', 'Delivery Address'
        ])
        
        # Write data
        for order in orders:
            writer.writerow([
                order['order_id'],
                order['order_date'].strftime('%Y-%m-%d %H:%M:%S') if order['order_date'] else '',
                order['buyer_name'] or 'N/A',
                order['buyer_email'] or 'N/A',
                order['seller_name'] or 'N/A',
                order['seller_email'] or 'N/A',
                order['product_name'] or 'N/A',
                order['quantity'] or 'N/A',
                f"₱{float(order['total_amount']):.2f}" if order['total_amount'] else '₱0.00',
                order['payment_method'] or 'N/A',
                order['order_status'] or 'N/A',
                order['rider_name'] or 'Not Assigned',
                order['address'] or 'N/A'
            ])
        
        # Create response
        from flask import make_response
        output.seek(0)
        response = make_response(output.getvalue())
        response.headers['Content-Type'] = 'text/csv'
        response.headers['Content-Disposition'] = f'attachment; filename=orders_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        
        return response
        
    except Exception as e:
        print(f"Error exporting orders: {e}")
        import traceback
        traceback.print_exc()
        flash('Error exporting orders', 'danger')
        return redirect(url_for('order_monitoring'))

# ==================== BUYER-SELLER MESSAGING API ROUTES ====================

@app.route('/api/messages/conversation', methods=['GET'])
def get_conversation():
    """Get conversation messages between buyer and seller"""
    # Check if user is logged in
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        user_email = session.get('email')
        user_type = session.get('user_type')
        
        seller_email = request.args.get('seller_email')
        buyer_email = request.args.get('buyer_email')
        product_id = request.args.get('product_id')
        
        # Debug logging
        print(f"DEBUG get_conversation - User: {user_email}, Type: {user_type}")
        print(f"DEBUG get_conversation - Params: seller_email={seller_email}, buyer_email={buyer_email}, product_id={product_id}")
        
        # Determine conversation participants based on user type (case-insensitive)
        if user_type and user_type.lower() == 'seller':
            # Seller is viewing conversation with buyer
            if not buyer_email:
                return jsonify({'success': False, 'error': 'Buyer email is required for sellers'}), 400
            seller_email = user_email
            print(f"DEBUG - Seller viewing conversation: seller={seller_email}, buyer={buyer_email}")
        else:
            # Buyer is viewing conversation with seller
            if not seller_email:
                return jsonify({'success': False, 'error': 'Seller email is required for buyers'}), 400
            buyer_email = user_email
            print(f"DEBUG - Buyer viewing conversation: seller={seller_email}, buyer={buyer_email}")
        
        # Generate conversation ID
        conversation_id = f"{buyer_email}_{seller_email}_{product_id if product_id else 'general'}"
        
        # Get or create conversation
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            SELECT id FROM conversations 
            WHERE conversation_id = %s
        """, (conversation_id,))
        
        conversation = cursor.fetchone()
        
        if not conversation:
            # Create new conversation
            cursor.execute("""
                INSERT INTO conversations (conversation_id, buyer_email, seller_email, product_id)
                VALUES (%s, %s, %s, %s)
            """, (conversation_id, buyer_email, seller_email, product_id if product_id else None))
            connection.commit()
        
        # Get buyer and seller names and profile pictures
        cursor.execute("""
            SELECT CONCAT(first_name, ' ', last_name) as name, profile_picture
            FROM users
            WHERE email = %s
        """, (buyer_email,))
        buyer_data = cursor.fetchone()
        buyer_name = buyer_data[0] if buyer_data else 'Buyer'
        buyer_profile_picture = buyer_data[1] if buyer_data and buyer_data[1] else None
        
        cursor.execute("""
            SELECT COALESCE(business_name, CONCAT(first_name, ' ', last_name)) as name, profile_picture
            FROM users
            WHERE email = %s
        """, (seller_email,))
        seller_data = cursor.fetchone()
        seller_name = seller_data[0] if seller_data else 'Seller'
        seller_profile_picture = seller_data[1] if seller_data and seller_data[1] else None
        
        # Get messages
        cursor.execute("""
            SELECT id, sender_email, receiver_email, sender_type, message_text, is_read, created_at
            FROM buyer_seller_messages
            WHERE conversation_id = %s
            ORDER BY created_at ASC
        """, (conversation_id,))
        
        messages = cursor.fetchall()
        cursor.close()
        connection.close()
        
        # Format messages
        formatted_messages = []
        for msg in messages:
            formatted_messages.append({
                'id': msg[0],
                'sender_email': msg[1],
                'receiver_email': msg[2],
                'sender_type': msg[3],
                'message_text': msg[4],
                'is_read': bool(msg[5]),
                'created_at': msg[6].isoformat() if msg[6] else None
            })
        
        return jsonify({
            'success': True,
            'conversation_id': conversation_id,
            'messages': formatted_messages,
            'buyer_name': buyer_name,
            'seller_name': seller_name,
            'buyer_profile_picture': buyer_profile_picture,
            'seller_profile_picture': seller_profile_picture
        })
        
    except Exception as e:
        print(f"Error getting conversation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/messages/send', methods=['POST'])
def send_message():
    """Send a message from buyer to seller"""
    # Check if user is logged in
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        data = request.get_json()
        seller_email = data.get('seller_email')
        message_text = data.get('message_text')
        product_id = data.get('product_id')
        
        if not seller_email or not message_text:
            return jsonify({'success': False, 'error': 'Missing required fields'}), 400
        
        buyer_email = session.get('email')
        
        # Generate conversation ID
        conversation_id = f"{buyer_email}_{seller_email}_{product_id if product_id else 'general'}"
        
        # Insert message
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            INSERT INTO buyer_seller_messages 
            (conversation_id, sender_email, receiver_email, sender_type, message_text)
            VALUES (%s, %s, %s, %s, %s)
        """, (conversation_id, buyer_email, seller_email, 'buyer', message_text))
        
        # Update conversation last_message_at
        cursor.execute("""
            UPDATE conversations 
            SET last_message_at = CURRENT_TIMESTAMP
            WHERE conversation_id = %s
        """, (conversation_id,))
        
        connection.commit()
        message_id = cursor.lastrowid
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'message_id': message_id,
            'message': 'Message sent successfully'
        })
        
    except Exception as e:
        print(f"Error sending message: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/messages/mark-read', methods=['POST'])
def mark_messages_read():
    """Mark messages as read for both buyer and seller"""
    # Check if user is logged in
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        data = request.get_json()
        buyer_email = data.get('buyer_email')
        seller_email = data.get('seller_email')
        product_id = data.get('product_id')
        conversation_id = data.get('conversation_id')
        
        current_user_email = session.get('email')
        user_type = session.get('user_type', '').lower()
        
        # If conversation_id is provided, use it directly
        if conversation_id:
            conv_id = conversation_id
        else:
            # Build conversation_id based on user type
            if user_type == 'seller':
                if not buyer_email:
                    return jsonify({'success': False, 'error': 'Buyer email is required for sellers'}), 400
                seller_email = current_user_email
            else:  # buyer
                if not seller_email:
                    return jsonify({'success': False, 'error': 'Seller email is required for buyers'}), 400
                buyer_email = current_user_email
            
            # Build conversation_id
            if product_id:
                conv_id = f"{buyer_email}_{seller_email}_{product_id}"
            else:
                conv_id = f"{buyer_email}_{seller_email}_general"
        
        # Mark all messages in this conversation as read where current user is receiver
        connection = get_db_connection()
        cursor = connection.cursor()
        
        cursor.execute("""
            UPDATE buyer_seller_messages
            SET is_read = TRUE
            WHERE conversation_id = %s 
            AND receiver_email = %s 
            AND is_read = FALSE
        """, (conv_id, current_user_email))
        
        affected_rows = cursor.rowcount
        connection.commit()
        
        print(f"✅ Marked {affected_rows} messages as read for {user_type}: {current_user_email} in conversation: {conv_id}")
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'message': 'Messages marked as read',
            'affected_rows': affected_rows
        })
        
    except Exception as e:
        print(f"❌ Error marking messages as read: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/seller/messages', methods=['GET'])
def get_seller_messages():
    """Get all conversations for seller (for dropdown)"""
    # Check if user is logged in
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    user_email = session.get('email')
    user_type = session.get('user_type')
    
    # Debug logging
    print(f"DEBUG - User Email: {user_email}, User Type: {user_type}")
    
    # Check if user is a seller - case insensitive check
    if user_type and user_type.lower() != 'seller':
        return jsonify({
            'success': False, 
            'error': f'Only sellers can access this. Your user_type is: {user_type}'
        }), 403
    
    try:
        seller_email = session.get('email')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get seller name and profile picture first
        cursor.execute("""
            SELECT COALESCE(business_name, CONCAT(first_name, ' ', last_name)) as seller_name,
                   profile_picture
            FROM users
            WHERE email = %s
        """, (seller_email,))
        seller_data = cursor.fetchone()
        seller_name = seller_data[0] if seller_data else 'Seller'
        seller_profile_picture = seller_data[1] if seller_data and seller_data[1] else None
        
        # Get buyer-seller conversations
        cursor.execute("""
            SELECT DISTINCT 
                c.conversation_id, 
                c.buyer_email, 
                c.product_id, 
                c.last_message_at,
                p.name as product_name,
                CONCAT(u.first_name, ' ', u.last_name) as buyer_name,
                (SELECT COUNT(*) FROM buyer_seller_messages 
                 WHERE conversation_id = c.conversation_id 
                 AND receiver_email = %s AND is_read = FALSE) as unread_count,
                (SELECT message_text FROM buyer_seller_messages 
                 WHERE conversation_id = c.conversation_id 
                 ORDER BY created_at DESC LIMIT 1) as last_message,
                u.profile_picture as buyer_profile_picture,
                'buyer' as conversation_type
            FROM conversations c
            LEFT JOIN products p ON c.product_id = p.id
            LEFT JOIN users u ON c.buyer_email = u.email
            WHERE c.seller_email = %s
            ORDER BY c.last_message_at DESC
            LIMIT 10
        """, (seller_email, seller_email))
        
        buyer_conversations = cursor.fetchall()
        
        # Get seller-rider conversations
        cursor.execute("""
            SELECT DISTINCT 
                m.order_id,
                o.rider_email,
                MAX(m.created_at) as last_message_at,
                CONCAT(u.first_name, ' ', u.last_name) as rider_name,
                u.profile_picture as rider_profile_picture,
                (SELECT COUNT(*) FROM seller_rider_messages 
                 WHERE order_id = m.order_id 
                 AND receiver_email = %s AND is_read = FALSE) as unread_count,
                (SELECT message FROM seller_rider_messages 
                 WHERE order_id = m.order_id 
                 ORDER BY created_at DESC LIMIT 1) as last_message,
                'rider' as conversation_type
            FROM seller_rider_messages m
            INNER JOIN orders o ON m.order_id = o.id
            LEFT JOIN users u ON o.rider_email = u.email
            WHERE o.seller_email = %s
            GROUP BY m.order_id, o.rider_email, u.first_name, u.last_name, u.profile_picture
        """, (seller_email, seller_email))
        
        rider_conversations = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        # Format and combine conversations
        formatted_conversations = []
        
        # Add buyer conversations
        for conv in buyer_conversations:
            formatted_conversations.append({
                'conversation_id': conv[0],
                'buyer_email': conv[1],
                'product_id': conv[2],
                'last_message_at': conv[3].isoformat() if conv[3] else None,
                'product_name': conv[4],
                'buyer_name': conv[5],
                'unread_count': conv[6],
                'last_message': conv[7],
                'buyer_profile_picture': conv[8],
                'conversation_type': 'buyer',
                'seller_name': seller_name,
                'seller_profile_picture': seller_profile_picture
            })
        
        # Add rider conversations
        for conv in rider_conversations:
            formatted_conversations.append({
                'conversation_id': f"rider_order_{conv[0]}",
                'order_id': conv[0],
                'rider_email': conv[1],
                'last_message_at': conv[2].isoformat() if conv[2] else None,
                'rider_name': conv[3] or 'Rider',
                'rider_profile_picture': conv[4],
                'unread_count': conv[5],
                'last_message': conv[6],
                'conversation_type': 'rider',
                'seller_name': seller_name,
                'seller_profile_picture': seller_profile_picture
            })
        
        # Sort by last message time
        formatted_conversations.sort(key=lambda x: x['last_message_at'] or '', reverse=True)
        
        # Limit to 20 most recent
        formatted_conversations = formatted_conversations[:20]
        
        return jsonify({
            'success': True,
            'conversations': formatted_conversations
        })
        
    except Exception as e:
        print(f"Error getting seller messages: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/seller/conversations/delete', methods=['POST'])
def delete_seller_conversation():
    """Delete a conversation and all its messages"""
    # Check if user is logged in as seller
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    user_type = session.get('user_type')
    if user_type and user_type.lower() != 'seller':
        return jsonify({'success': False, 'error': 'Only sellers can delete conversations'}), 403
    
    try:
        data = request.get_json()
        conversation_id = data.get('conversation_id')
        
        if not conversation_id:
            return jsonify({'success': False, 'error': 'Conversation ID is required'}), 400
        
        seller_email = session.get('email')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify that this conversation belongs to the seller
        cursor.execute("""
            SELECT id FROM conversations 
            WHERE conversation_id = %s AND seller_email = %s
        """, (conversation_id, seller_email))
        
        conversation = cursor.fetchone()
        
        if not conversation:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Conversation not found or access denied'}), 404
        
        # Delete all messages in this conversation
        cursor.execute("""
            DELETE FROM buyer_seller_messages 
            WHERE conversation_id = %s
        """, (conversation_id,))
        
        messages_deleted = cursor.rowcount
        
        # Delete the conversation
        cursor.execute("""
            DELETE FROM conversations 
            WHERE conversation_id = %s AND seller_email = %s
        """, (conversation_id, seller_email))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Deleted conversation {conversation_id} with {messages_deleted} messages")
        
        return jsonify({
            'success': True,
            'message': 'Conversation deleted successfully',
            'messages_deleted': messages_deleted
        })
        
    except Exception as e:
        print(f"Error deleting conversation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/seller/conversations/delete-all', methods=['POST'])
def delete_all_seller_conversations():
    """Delete all conversations for the seller"""
    # Check if user is logged in as seller
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    user_type = session.get('user_type')
    if user_type and user_type.lower() != 'seller':
        return jsonify({'success': False, 'error': 'Only sellers can delete conversations'}), 403
    
    try:
        seller_email = session.get('email')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get all conversation IDs for this seller
        cursor.execute("""
            SELECT conversation_id FROM conversations 
            WHERE seller_email = %s
        """, (seller_email,))
        
        conversations = cursor.fetchall()
        conversation_ids = [conv[0] for conv in conversations]
        
        if not conversation_ids:
            cursor.close()
            connection.close()
            return jsonify({
                'success': True,
                'message': 'No conversations to delete',
                'deleted_count': 0
            })
        
        # Delete all messages for these conversations
        cursor.execute("""
            DELETE FROM buyer_seller_messages 
            WHERE conversation_id IN ({})
        """.format(','.join(['%s'] * len(conversation_ids))), conversation_ids)
        
        messages_deleted = cursor.rowcount
        
        # Delete all conversations for this seller
        cursor.execute("""
            DELETE FROM conversations 
            WHERE seller_email = %s
        """, (seller_email,))
        
        conversations_deleted = cursor.rowcount
        
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Deleted {conversations_deleted} conversations with {messages_deleted} messages for seller {seller_email}")
        
        return jsonify({
            'success': True,
            'message': 'All conversations deleted successfully',
            'deleted_count': conversations_deleted,
            'messages_deleted': messages_deleted
        })
        
    except Exception as e:
        print(f"Error deleting all conversations: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/buyer/conversations/delete', methods=['POST'])
def delete_buyer_conversation():
    """Delete a conversation and all its messages (buyer side)"""
    # Check if user is logged in as buyer
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        data = request.get_json()
        conversation_id = data.get('conversation_id')
        
        if not conversation_id:
            return jsonify({'success': False, 'error': 'Conversation ID is required'}), 400
        
        buyer_email = session.get('email')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify that this conversation belongs to the buyer
        cursor.execute("""
            SELECT id FROM conversations 
            WHERE conversation_id = %s AND buyer_email = %s
        """, (conversation_id, buyer_email))
        
        conversation = cursor.fetchone()
        
        if not conversation:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Conversation not found or access denied'}), 404
        
        # Delete all messages in this conversation
        cursor.execute("""
            DELETE FROM buyer_seller_messages 
            WHERE conversation_id = %s
        """, (conversation_id,))
        
        messages_deleted = cursor.rowcount
        
        # Delete the conversation
        cursor.execute("""
            DELETE FROM conversations 
            WHERE conversation_id = %s AND buyer_email = %s
        """, (conversation_id, buyer_email))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Deleted conversation {conversation_id} with {messages_deleted} messages")
        
        return jsonify({
            'success': True,
            'message': 'Conversation deleted successfully',
            'messages_deleted': messages_deleted
        })
        
    except Exception as e:
        print(f"Error deleting buyer conversation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/buyer/conversations/delete-all', methods=['POST'])
def delete_all_buyer_conversations():
    """Delete all conversations for the buyer"""
    # Check if user is logged in as buyer
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        buyer_email = session.get('email')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get all conversation IDs for this buyer
        cursor.execute("""
            SELECT conversation_id FROM conversations 
            WHERE buyer_email = %s
        """, (buyer_email,))
        
        conversations = cursor.fetchall()
        conversation_ids = [conv[0] for conv in conversations]
        
        if not conversation_ids:
            cursor.close()
            connection.close()
            return jsonify({
                'success': True,
                'message': 'No conversations to delete',
                'deleted_count': 0
            })
        
        # Delete all messages for these conversations
        cursor.execute("""
            DELETE FROM buyer_seller_messages 
            WHERE conversation_id IN ({})
        """.format(','.join(['%s'] * len(conversation_ids))), conversation_ids)
        
        messages_deleted = cursor.rowcount
        
        # Delete all conversations for this buyer
        cursor.execute("""
            DELETE FROM conversations 
            WHERE buyer_email = %s
        """, (buyer_email,))
        
        conversations_deleted = cursor.rowcount
        
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Deleted {conversations_deleted} conversations with {messages_deleted} messages for buyer {buyer_email}")
        
        return jsonify({
            'success': True,
            'message': 'All conversations deleted successfully',
            'deleted_count': conversations_deleted,
            'messages_deleted': messages_deleted
        })
        
    except Exception as e:
        print(f"Error deleting all buyer conversations: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/messages/send-seller-reply', methods=['POST'])
def send_seller_reply():
    """Send a reply from seller to buyer"""
    # Check if user is logged in as seller
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    user_type = session.get('user_type')
    if user_type and user_type.lower() != 'seller':
        return jsonify({'success': False, 'error': 'Only sellers can send replies'}), 403
    
    try:
        data = request.get_json()
        buyer_email = data.get('buyer_email')
        message_text = data.get('message_text')
        product_id = data.get('product_id')
        
        if not buyer_email or not message_text:
            return jsonify({'success': False, 'error': 'Missing required fields'}), 400
        
        seller_email = session.get('email')
        
        # Generate conversation ID
        conversation_id = f"{buyer_email}_{seller_email}_{product_id if product_id else 'general'}"
        
        # Insert message
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Create conversation if it doesn't exist
        cursor.execute("""
            INSERT INTO conversations (conversation_id, buyer_email, seller_email, product_id, last_message_at)
            VALUES (%s, %s, %s, %s, CURRENT_TIMESTAMP)
            ON DUPLICATE KEY UPDATE last_message_at = CURRENT_TIMESTAMP
        """, (conversation_id, buyer_email, seller_email, product_id))
        
        # Insert message
        cursor.execute("""
            INSERT INTO buyer_seller_messages 
            (conversation_id, sender_email, receiver_email, sender_type, message_text)
            VALUES (%s, %s, %s, %s, %s)
        """, (conversation_id, seller_email, buyer_email, 'seller', message_text))
        
        connection.commit()
        message_id = cursor.lastrowid
        
        # Get seller name for notification
        cursor.execute("SELECT business_name FROM users WHERE email = %s", (seller_email,))
        seller_result = cursor.fetchone()
        seller_name = seller_result[0] if seller_result else 'Seller'
        
        cursor.close()
        connection.close()
        
        # Create notification for buyer (optional - you can implement this later)
        print(f"✅ Seller {seller_name} sent message to buyer {buyer_email}")
        
        return jsonify({
            'success': True,
            'message_id': message_id,
            'message': 'Reply sent successfully'
        })
        
    except Exception as e:
        print(f"Error sending seller reply: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/buyer/messages', methods=['GET'])
def get_buyer_messages():
    """Get all conversations for buyer (both seller and rider conversations)"""
    # Check if user is logged in
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        buyer_email = session.get('email')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get seller conversations for buyer
        cursor.execute("""
            SELECT DISTINCT 
                c.conversation_id, 
                c.seller_email, 
                c.product_id, 
                c.last_message_at,
                p.name as product_name,
                u.business_name as seller_name,
                (SELECT COUNT(*) FROM buyer_seller_messages 
                 WHERE conversation_id = c.conversation_id 
                 AND receiver_email = %s AND is_read = FALSE) as unread_count,
                (SELECT message_text FROM buyer_seller_messages 
                 WHERE conversation_id = c.conversation_id 
                 ORDER BY created_at DESC LIMIT 1) as last_message,
                u.profile_picture as seller_profile_picture,
                'seller' as conversation_type
            FROM conversations c
            LEFT JOIN products p ON c.product_id = p.id
            LEFT JOIN users u ON c.seller_email = u.email
            WHERE c.buyer_email = %s
        """, (buyer_email, buyer_email))
        
        seller_conversations = cursor.fetchall()
        
        # Get rider conversations for buyer (from orders with messages)
        cursor.execute("""
            SELECT DISTINCT 
                CONCAT('rider_order_', m.order_id) as conversation_id,
                o.rider_email,
                m.order_id,
                MAX(m.created_at) as last_message_at,
                CONCAT('Order #', m.order_id) as order_info,
                CONCAT(u.first_name, ' ', u.last_name) as rider_name,
                (SELECT COUNT(*) FROM buyer_rider_messages 
                 WHERE order_id = m.order_id 
                 AND receiver_email = %s AND is_read = FALSE) as unread_count,
                (SELECT message FROM buyer_rider_messages 
                 WHERE order_id = m.order_id 
                 ORDER BY created_at DESC LIMIT 1) as last_message,
                u.profile_picture as rider_profile_picture,
                'rider' as conversation_type
            FROM buyer_rider_messages m
            INNER JOIN orders o ON m.order_id = o.id
            LEFT JOIN users u ON o.rider_email = u.email
            WHERE o.email = %s
            GROUP BY m.order_id, o.rider_email, u.first_name, u.last_name, u.profile_picture
        """, (buyer_email, buyer_email))
        
        rider_conversations = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        # Format and combine conversations
        formatted_conversations = []
        
        # Add seller conversations
        for conv in seller_conversations:
            formatted_conversations.append({
                'conversation_id': conv[0],
                'seller_email': conv[1],
                'product_id': conv[2],
                'last_message_at': conv[3].isoformat() if conv[3] else None,
                'product_name': conv[4],
                'seller_name': conv[5] or 'Seller',
                'unread_count': conv[6],
                'last_message': conv[7],
                'seller_profile_picture': conv[8],
                'conversation_type': 'seller'
            })
        
        # Add rider conversations
        for conv in rider_conversations:
            formatted_conversations.append({
                'conversation_id': conv[0],
                'rider_email': conv[1],
                'order_id': conv[2],
                'last_message_at': conv[3].isoformat() if conv[3] else None,
                'product_name': conv[4],  # Using order info as product_name for consistency
                'seller_name': conv[5] or 'Rider',  # Using rider_name as seller_name for consistency
                'unread_count': conv[6],
                'last_message': conv[7],
                'seller_profile_picture': conv[8],  # Using rider picture
                'conversation_type': 'rider',
                'rider_name': conv[5] or 'Rider',
                'rider_profile_picture': conv[8]
            })
        
        # Sort all conversations by last_message_at
        formatted_conversations.sort(key=lambda x: x['last_message_at'] or '', reverse=True)
        
        # Limit to 20 most recent
        formatted_conversations = formatted_conversations[:20]
        
        return jsonify({
            'success': True,
            'conversations': formatted_conversations
        })
        
    except Exception as e:
        print(f"Error getting buyer messages: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/buyer/rider-messages', methods=['GET'])
def get_buyer_rider_messages():
    """Get chat messages between buyer and rider for a specific order"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        buyer_email = session.get('email')
        order_id = request.args.get('order_id')
        
        if not order_id:
            return jsonify({'success': False, 'error': 'Missing order_id'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get order and rider info
        cursor.execute("""
            SELECT o.rider_email, 
                   CONCAT(u.first_name, ' ', u.last_name) as rider_name,
                   u.profile_picture as rider_profile_picture
            FROM orders o
            LEFT JOIN users u ON o.rider_email = u.email
            WHERE o.id = %s AND o.email = %s
        """, (order_id, buyer_email))
        
        order_data = cursor.fetchone()
        
        if not order_data:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found'}), 404
        
        rider_email = order_data['rider_email']
        rider_name = order_data['rider_name'] or 'Rider'
        rider_profile_pic = order_data['rider_profile_picture']
        
        # Get buyer info
        cursor.execute("""
            SELECT CONCAT(first_name, ' ', last_name) as buyer_name,
                   profile_picture as buyer_profile_picture
            FROM users
            WHERE email = %s
        """, (buyer_email,))
        
        buyer_data = cursor.fetchone()
        buyer_name = buyer_data['buyer_name'] if buyer_data else 'Buyer'
        buyer_profile_picture = buyer_data['buyer_profile_picture'] if buyer_data else None
        
        # Get messages for this order
        cursor.execute("""
            SELECT sender_email, receiver_email, message, created_at
            FROM buyer_rider_messages
            WHERE order_id = %s
            ORDER BY created_at ASC
        """, (order_id,))
        
        messages = cursor.fetchall()
        
        # Format messages
        formatted_messages = []
        for msg in messages:
            formatted_messages.append({
                'sender_email': msg['sender_email'],
                'receiver_email': msg['receiver_email'],
                'message': msg['message'],
                'created_at': msg['created_at'].isoformat() if msg['created_at'] else None
            })
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'messages': formatted_messages,
            'rider_name': rider_name,
            'rider_email': rider_email,
            'rider_profile_picture': rider_profile_pic,
            'buyer_name': buyer_name,
            'buyer_email': buyer_email,
            'buyer_profile_picture': buyer_profile_picture,
            'order_id': order_id
        })
        
    except Exception as e:
        print(f"Error getting rider messages: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/buyer/rider-messages/mark-read', methods=['POST'])
def mark_buyer_rider_messages_read():
    """Mark buyer-rider messages as read for a specific order (buyer side)"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    buyer_email = session.get('email')
    data = request.get_json()
    order_id = data.get('order_id')
    
    if not order_id:
        return jsonify({'success': False, 'error': 'Missing order_id'}), 400
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify the order belongs to this buyer
        cursor.execute("""
            SELECT id FROM orders
            WHERE id = %s AND email = %s
        """, (order_id, buyer_email))
        
        order = cursor.fetchone()
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or unauthorized'}), 404
        
        # Mark all messages as read where buyer is the receiver
        cursor.execute("""
            UPDATE buyer_rider_messages
            SET is_read = TRUE
            WHERE order_id = %s AND receiver_email = %s AND is_read = FALSE
        """, (order_id, buyer_email))
        
        affected_rows = cursor.rowcount
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Marked {affected_rows} buyer-rider messages as read for order {order_id}")
        
        return jsonify({
            'success': True,
            'affected_rows': affected_rows
        })
        
    except Exception as e:
        print(f"Error marking buyer-rider messages as read: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/buyer/send-rider-message', methods=['POST'])
def send_buyer_rider_message():
    """Send a message from buyer to rider"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        buyer_email = session.get('email')
        data = request.get_json()
        order_id = data.get('order_id')
        message = data.get('message')
        
        if not order_id or not message:
            return jsonify({'success': False, 'error': 'Missing required fields (order_id and message)'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Get rider email from the order
        cursor.execute("""
            SELECT rider_email
            FROM orders
            WHERE id = %s AND email = %s
        """, (order_id, buyer_email))
        
        order = cursor.fetchone()
        if not order or not order['rider_email']:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or no rider assigned'}), 404
        
        rider_email = order['rider_email']
        
        # Insert message
        cursor.execute("""
            INSERT INTO buyer_rider_messages 
            (order_id, sender_email, receiver_email, message, created_at)
            VALUES (%s, %s, %s, %s, NOW())
        """, (order_id, buyer_email, rider_email, message))
        
        connection.commit()
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'message': 'Message sent successfully'
        })
        
    except Exception as e:
        print(f"Error sending rider message: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

# ==================== SELLER-RIDER MESSAGING API ROUTES ====================

@app.route('/api/messages/seller-rider-conversation', methods=['GET'])
def get_seller_rider_conversation():
    """Get conversation messages between seller and rider for a specific order"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        seller_email = session.get('email')
        rider_email = request.args.get('rider_email')
        order_id = request.args.get('order_id')
        
        if not rider_email or not order_id:
            return jsonify({'success': False, 'error': 'Missing rider_email or order_id'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Verify the order belongs to this seller
        cursor.execute("""
            SELECT id FROM orders
            WHERE id = %s AND seller_email = %s
        """, (order_id, seller_email))
        
        order = cursor.fetchone()
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or unauthorized'}), 404
        
        # Get rider info
        cursor.execute("""
            SELECT first_name, last_name, profile_picture
            FROM users
            WHERE email = %s
        """, (rider_email,))
        
        rider_data = cursor.fetchone()
        
        # Get seller info
        cursor.execute("""
            SELECT business_name, profile_picture
            FROM users
            WHERE email = %s
        """, (seller_email,))
        
        seller_data = cursor.fetchone()
        
        # Get all messages for this order between seller and rider
        cursor.execute("""
            SELECT id, order_id, sender_email, receiver_email, message as message_text, 
                   is_read, created_at,
                   CASE 
                       WHEN sender_email = %s THEN 'seller'
                       WHEN sender_email = %s THEN 'rider'
                       ELSE 'unknown'
                   END as sender_type
            FROM seller_rider_messages
            WHERE order_id = %s
            AND ((sender_email = %s AND receiver_email = %s) 
                 OR (sender_email = %s AND receiver_email = %s))
            ORDER BY created_at ASC
        """, (seller_email, rider_email, order_id, seller_email, rider_email, rider_email, seller_email))
        
        messages = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'messages': messages,
            'rider_name': f"{rider_data['first_name']} {rider_data['last_name']}" if rider_data else None,
            'rider_email': rider_email,
            'rider_profile_picture': rider_data['profile_picture'] if rider_data else None,
            'seller_name': seller_data['business_name'] if seller_data and seller_data['business_name'] else None,
            'seller_email': seller_email,
            'seller_profile_picture': seller_data['profile_picture'] if seller_data else None,
            'order_id': order_id,
            'conversation_id': f"{rider_email}_{seller_email}_{order_id}"
        })
        
    except Exception as e:
        print(f"Error getting seller-rider conversation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/messages/send-seller-rider-message', methods=['POST'])
def send_seller_rider_message():
    """Send a message from seller to rider"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        seller_email = session.get('email')
        data = request.get_json()
        rider_email = data.get('rider_email')
        order_id = data.get('order_id')
        message_text = data.get('message_text')
        
        if not rider_email or not order_id or not message_text:
            return jsonify({'success': False, 'error': 'Missing required fields'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify the order belongs to this seller
        cursor.execute("""
            SELECT id FROM orders
            WHERE id = %s AND seller_email = %s AND rider_email = %s
        """, (order_id, seller_email, rider_email))
        
        order = cursor.fetchone()
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or unauthorized'}), 404
        
        # Insert message
        cursor.execute("""
            INSERT INTO seller_rider_messages 
            (order_id, sender_email, receiver_email, message, created_at)
            VALUES (%s, %s, %s, %s, NOW())
        """, (order_id, seller_email, rider_email, message_text))
        
        connection.commit()
        message_id = cursor.lastrowid
        cursor.close()
        connection.close()
        
        print(f"✅ Seller {seller_email} sent message to rider {rider_email} for order {order_id}")
        
        return jsonify({
            'success': True,
            'message_id': message_id,
            'message': 'Message sent successfully'
        })
        
    except Exception as e:
        print(f"Error sending seller-rider message: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/seller/rider-messages/mark-read', methods=['POST'])
def mark_seller_rider_messages_read():
    """Mark seller-rider messages as read for a specific order for seller"""
    print("🔔 Mark seller-rider messages as read endpoint called")
    
    if 'email' not in session:
        print("❌ No email in session")
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    seller_email = session.get('email')
    print(f"📧 Seller email: {seller_email}")
    
    data = request.get_json()
    print(f"📦 Request data: {data}")
    
    order_id = data.get('order_id')
    print(f"📦 Order ID: {order_id}")
    
    if not order_id:
        print("❌ Missing order_id")
        return jsonify({'success': False, 'error': 'Missing order_id'}), 400
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # First, check how many unread messages exist
        cursor.execute("""
            SELECT COUNT(*) FROM seller_rider_messages
            WHERE order_id = %s AND receiver_email = %s AND is_read = FALSE
        """, (order_id, seller_email))
        
        unread_count = cursor.fetchone()[0]
        print(f"📊 Found {unread_count} unread messages for order {order_id}")
        
        # Mark all seller-rider messages as read where seller is the receiver
        cursor.execute("""
            UPDATE seller_rider_messages
            SET is_read = TRUE
            WHERE order_id = %s AND receiver_email = %s AND is_read = FALSE
        """, (order_id, seller_email))
        
        affected_rows = cursor.rowcount
        connection.commit()
        cursor.close()
        connection.close()
        
        print(f"✅ Marked {affected_rows} seller-rider messages as read for order {order_id}")
        
        return jsonify({
            'success': True,
            'affected_rows': affected_rows,
            'unread_count_before': unread_count
        })
        
    except Exception as e:
        print(f"Error marking seller-rider messages as read: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/messages/send-rider-seller-message', methods=['POST'])
def send_rider_seller_message():
    """Send a message from rider to seller"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        rider_email = session.get('email')
        data = request.get_json()
        seller_email = data.get('seller_email')
        order_id = data.get('order_id')
        message_text = data.get('message_text')
        
        if not seller_email or not order_id or not message_text:
            return jsonify({'success': False, 'error': 'Missing required fields'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Verify the order is assigned to this rider
        cursor.execute("""
            SELECT id FROM orders
            WHERE id = %s AND seller_email = %s AND rider_email = %s
        """, (order_id, seller_email, rider_email))
        
        order = cursor.fetchone()
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or unauthorized'}), 404
        
        # Insert message
        cursor.execute("""
            INSERT INTO seller_rider_messages 
            (order_id, sender_email, receiver_email, message, created_at)
            VALUES (%s, %s, %s, %s, NOW())
        """, (order_id, rider_email, seller_email, message_text))
        
        connection.commit()
        message_id = cursor.lastrowid
        cursor.close()
        connection.close()
        
        print(f"✅ Rider {rider_email} sent message to seller {seller_email} for order {order_id}")
        
        return jsonify({
            'success': True,
            'message_id': message_id,
            'message': 'Message sent successfully'
        })
        
    except Exception as e:
        print(f"Error sending rider-seller message: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/messages/rider-seller-conversation', methods=['GET'])
def get_rider_seller_conversation():
    """Get conversation messages between rider and seller for a specific order"""
    if 'email' not in session:
        return jsonify({'success': False, 'error': 'Please login first'}), 401
    
    try:
        rider_email = session.get('email')
        seller_email = request.args.get('seller_email')
        order_id = request.args.get('order_id')
        
        if not seller_email or not order_id:
            return jsonify({'success': False, 'error': 'Missing seller_email or order_id'}), 400
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Verify the order is assigned to this rider
        cursor.execute("""
            SELECT id FROM orders
            WHERE id = %s AND rider_email = %s
        """, (order_id, rider_email))
        
        order = cursor.fetchone()
        if not order:
            cursor.close()
            connection.close()
            return jsonify({'success': False, 'error': 'Order not found or unauthorized'}), 404
        
        # Get seller info
        cursor.execute("""
            SELECT COALESCE(business_name, CONCAT(first_name, ' ', last_name)) as seller_name, 
                   profile_picture
            FROM users
            WHERE email = %s
        """, (seller_email,))
        
        seller_data = cursor.fetchone()
        
        # Get rider info
        cursor.execute("""
            SELECT CONCAT(first_name, ' ', last_name) as rider_name, profile_picture
            FROM users
            WHERE email = %s
        """, (rider_email,))
        
        rider_data = cursor.fetchone()
        
        # Get all messages for this order between rider and seller
        cursor.execute("""
            SELECT id, order_id, sender_email, receiver_email, message as message_text, 
                   is_read, created_at,
                   CASE 
                       WHEN sender_email = %s THEN 'rider'
                       WHEN sender_email = %s THEN 'seller'
                       ELSE 'unknown'
                   END as sender_type
            FROM seller_rider_messages
            WHERE order_id = %s
            AND ((sender_email = %s AND receiver_email = %s) 
                 OR (sender_email = %s AND receiver_email = %s))
            ORDER BY created_at ASC
        """, (rider_email, seller_email, order_id, rider_email, seller_email, seller_email, rider_email))
        
        messages = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        return jsonify({
            'success': True,
            'messages': messages,
            'seller_name': seller_data['seller_name'] if seller_data else None,
            'seller_email': seller_email,
            'seller_profile_picture': seller_data['profile_picture'] if seller_data else None,
            'rider_name': rider_data['rider_name'] if rider_data else None,
            'rider_email': rider_email,
            'rider_profile_picture': rider_data['profile_picture'] if rider_data else None,
            'conversation_id': f"{seller_email}_{rider_email}_{order_id}"
        })
        
    except Exception as e:
        print(f"Error getting rider-seller conversation: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

# ==================== END SELLER-RIDER MESSAGING API ROUTES ====================

@app.route('/messages')
def messages_inbox():
    """View all conversations (for both buyers and sellers)"""
    # Check if user is logged in
    if 'email' not in session:
        flash('Please login first', 'warning')
        return redirect(url_for('login'))
    
    try:
        user_email = session.get('email')
        user_type = session.get('user_type')
        
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get all conversations for this user
        if user_type == 'seller':
            cursor.execute("""
                SELECT DISTINCT c.conversation_id, c.buyer_email, c.seller_email, 
                       c.product_id, c.last_message_at, p.name as product_name,
                       u.first_name, u.last_name,
                       (SELECT COUNT(*) FROM buyer_seller_messages 
                        WHERE conversation_id = c.conversation_id 
                        AND receiver_email = %s AND is_read = FALSE) as unread_count
                FROM conversations c
                LEFT JOIN products p ON c.product_id = p.id
                LEFT JOIN users u ON c.buyer_email = u.email
                WHERE c.seller_email = %s
                ORDER BY c.last_message_at DESC
            """, (user_email, user_email))
        else:
            cursor.execute("""
                SELECT DISTINCT c.conversation_id, c.buyer_email, c.seller_email, 
                       c.product_id, c.last_message_at, p.name as product_name,
                       s.business_name,
                       (SELECT COUNT(*) FROM buyer_seller_messages 
                        WHERE conversation_id = c.conversation_id 
                        AND receiver_email = %s AND is_read = FALSE) as unread_count
                FROM conversations c
                LEFT JOIN products p ON c.product_id = p.id
                LEFT JOIN sellers s ON c.seller_email = s.email
                WHERE c.buyer_email = %s
                ORDER BY c.last_message_at DESC
            """, (user_email, user_email))
        
        conversations = cursor.fetchall()
        cursor.close()
        connection.close()
        
        return render_template('messages_inbox.html', 
                             conversations=conversations,
                             user_type=user_type)
        
    except Exception as e:
        print(f"Error loading messages inbox: {e}")
        import traceback
        traceback.print_exc()
        flash('Error loading messages', 'danger')
        return redirect(url_for('homepage'))

@app.route('/debug-session')
def debug_session():
    """Debug endpoint to check session data"""
    session_data = {
        'email': session.get('email'),
        'user_type': session.get('user_type'),
        'user_id': session.get('user_id'),
        'all_session_keys': list(session.keys())
    }
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Debug Session</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            .info {{ background: #f0f0f0; padding: 15px; border-radius: 5px; margin: 10px 0; }}
            h2 {{ color: #1a1a1a; border-bottom: 2px solid #d4af37; padding-bottom: 10px; }}
        </style>
    </head>
    <body>
        <h1>🔍 Session Debug Info</h1>
        <div class="info">
            <h2>Current Session Data:</h2>
            <p><strong>Email:</strong> {session_data['email']}</p>
            <p><strong>User Type:</strong> {session_data['user_type']}</p>
            <p><strong>User ID:</strong> {session_data['user_id']}</p>
            <p><strong>All Session Keys:</strong> {', '.join(session_data['all_session_keys'])}</p>
        </div>
        
        <h2>What should it be?</h2>
        <p>For sellers, <code>user_type</code> should be: <strong>'seller'</strong></p>
        <p>For buyers, <code>user_type</code> should be: <strong>'buyer'</strong></p>
        
        <h2>Fix:</h2>
        <p>If you're a seller but user_type is wrong, try:</p>
        <ol>
            <li>Logout completely</li>
            <li>Login again using your seller credentials</li>
            <li>Make sure you're logging in through the seller login page</li>
        </ol>
        
        <p><a href="/debug-conversations">View Conversations</a> | <a href="/test-messaging-setup">Status Page</a></p>
    </body>
    </html>
    """
    
    return html

@app.route('/debug-conversations')
def debug_conversations():
    """Debug endpoint to see all conversations in database"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Get all conversations
        cursor.execute("""
            SELECT conversation_id, buyer_email, seller_email, product_id, last_message_at
            FROM conversations
            ORDER BY last_message_at DESC
        """)
        conversations = cursor.fetchall()
        
        # Get all messages
        cursor.execute("""
            SELECT id, conversation_id, sender_email, receiver_email, sender_type, message_text, created_at
            FROM buyer_seller_messages
            ORDER BY created_at DESC
        """)
        messages = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Debug Conversations</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 20px; }
                table { border-collapse: collapse; width: 100%; margin: 20px 0; }
                th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
                th { background-color: #d4af37; color: white; }
                tr:nth-child(even) { background-color: #f2f2f2; }
                h2 { color: #1a1a1a; border-bottom: 2px solid #d4af37; padding-bottom: 10px; }
            </style>
        </head>
        <body>
            <h1>🔍 Debug Conversations & Messages</h1>
            
            <h2>Conversations Table</h2>
            <table>
                <tr>
                    <th>Conversation ID</th>
                    <th>Buyer Email</th>
                    <th>Seller Email</th>
                    <th>Product ID</th>
                    <th>Last Message At</th>
                </tr>
        """
        
        for conv in conversations:
            html += f"""
                <tr>
                    <td>{conv[0]}</td>
                    <td>{conv[1]}</td>
                    <td>{conv[2]}</td>
                    <td>{conv[3] or 'N/A'}</td>
                    <td>{conv[4]}</td>
                </tr>
            """
        
        html += """
            </table>
            
            <h2>Messages Table</h2>
            <table>
                <tr>
                    <th>ID</th>
                    <th>Conversation ID</th>
                    <th>Sender</th>
                    <th>Receiver</th>
                    <th>Type</th>
                    <th>Message</th>
                    <th>Created At</th>
                </tr>
        """
        
        for msg in messages:
            html += f"""
                <tr>
                    <td>{msg[0]}</td>
                    <td>{msg[1]}</td>
                    <td>{msg[2]}</td>
                    <td>{msg[3]}</td>
                    <td>{msg[4]}</td>
                    <td>{msg[5]}</td>
                    <td>{msg[6]}</td>
                </tr>
            """
        
        html += """
            </table>
            <p><a href="/test-messaging-setup">Back to Status Page</a></p>
        </body>
        </html>
        """
        
        return html
        
    except Exception as e:
        import traceback
        return f"<h2>Error:</h2><pre>{traceback.format_exc()}</pre>"

@app.route('/test-messaging-setup')
def test_messaging_setup():
    """Test if messaging tables exist and are working"""
    try:
        connection = get_db_connection()
        cursor = connection.cursor()
        
        # Check if tables exist
        cursor.execute("SHOW TABLES LIKE 'buyer_seller_messages'")
        messages_table = cursor.fetchone()
        
        cursor.execute("SHOW TABLES LIKE 'conversations'")
        conversations_table = cursor.fetchone()
        
        # Get sample data
        message_count = 0
        conversation_count = 0
        
        if messages_table:
            cursor.execute("SELECT COUNT(*) FROM buyer_seller_messages")
            message_count = cursor.fetchone()[0]
        
        if conversations_table:
            cursor.execute("SELECT COUNT(*) FROM conversations")
            conversation_count = cursor.fetchone()[0]
        
        cursor.close()
        connection.close()
        
        result = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Messaging System Status</title>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    max-width: 800px;
                    margin: 50px auto;
                    padding: 20px;
                    background: #f5f5f5;
                }}
                .container {{
                    background: white;
                    padding: 30px;
                    border-radius: 10px;
                    box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                }}
                h2 {{
                    color: #1a1a1a;
                    border-bottom: 3px solid #d4af37;
                    padding-bottom: 10px;
                }}
                .status {{
                    margin: 20px 0;
                    padding: 15px;
                    border-radius: 5px;
                    background: #f8f9fa;
                }}
                .success {{
                    color: #28a745;
                    font-weight: bold;
                }}
                .error {{
                    color: #dc3545;
                    font-weight: bold;
                }}
                code {{
                    background: #e9ecef;
                    padding: 2px 6px;
                    border-radius: 3px;
                    font-family: monospace;
                }}
                ol {{
                    line-height: 1.8;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <h2>📬 Messaging System Status</h2>
                
                <div class="status">
                    <p><strong>buyer_seller_messages table:</strong> 
                        <span class="{'success' if messages_table else 'error'}">
                            {'✅ EXISTS' if messages_table else '❌ NOT FOUND'}
                        </span>
                    </p>
                    <p><strong>conversations table:</strong> 
                        <span class="{'success' if conversations_table else 'error'}">
                            {'✅ EXISTS' if conversations_table else '❌ NOT FOUND'}
                        </span>
                    </p>
                    <p><strong>Total messages:</strong> {message_count}</p>
                    <p><strong>Total conversations:</strong> {conversation_count}</p>
                </div>
                
                <h3>📋 Instructions:</h3>
                <ol>
                    <li>If tables don't exist, run: <code>python create_messaging_tables.py</code></li>
                    <li>Make sure you're logged in as a <strong>buyer</strong> to send messages</li>
                    <li>Make sure you're logged in as a <strong>seller</strong> to view messages</li>
                    <li>Go to a product page and click "Contact Seller" to test</li>
                </ol>
                
                <h3>🔗 Quick Links:</h3>
                <ul>
                    <li><a href="/">Homepage</a></li>
                    <li><a href="/login">Login</a></li>
                    <li><a href="/messages">Messages Inbox</a></li>
                </ul>
            </div>
        </body>
        </html>
        """
        
        return result
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Messaging System Error</title>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    max-width: 800px;
                    margin: 50px auto;
                    padding: 20px;
                    background: #f5f5f5;
                }}
                .container {{
                    background: white;
                    padding: 30px;
                    border-radius: 10px;
                    box-shadow: 0 2px 10px rgba(0,0,0,0.1);
                }}
                h2 {{
                    color: #dc3545;
                }}
                pre {{
                    background: #f8f9fa;
                    padding: 15px;
                    border-radius: 5px;
                    overflow-x: auto;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <h2>❌ Error checking messaging setup</h2>
                <pre>{error_details}</pre>
                <p><a href="/">Back to Homepage</a></p>
            </div>
        </body>
        </html>
        """

if __name__ == '__main__':
    # Check database connection before starting the app
    if check_database_connection():
        # Initialize database tables
        initialize_database_tables()
        # Add cancellation columns if they don't exist
        add_cancellation_columns()

        # Run server so phone can access it
        app.run(
            host="0.0.0.0",   # Allows other devices on same WiFi
            port=5000,        # You can change if needed
            debug=True,
            threaded=True,
            use_reloader=False
        )
    else:
        print("Cannot start application - database connection failed")
        print("Please check your MySQL server and database configuration")


