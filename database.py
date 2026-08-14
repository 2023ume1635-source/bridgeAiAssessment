import sqlite3
import os

DB_NAME = "bridgeai.db"

def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def setup_database():
    
    conn = get_connection()
    cursor = conn.cursor()
   
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT UNIQUE,
        brand TEXT,          -- Intel, AMD, Qualcomm, Apple
        oem TEXT,            -- Dell, HP, Lenovo, Acer, Asus, MSI, Apple, or None
        website TEXT,        -- Newegg, Mercado Libre
        country TEXT,        -- US, Brazil
        product_type TEXT,   -- Notebook, Desktop, Component, Tablet, Workstation
        model_name TEXT,
        processor TEXT,
        graphics TEXT,
        ram TEXT,
        storage TEXT,
        base_price REAL
    )
    ''')
    

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS price_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER,
        timestamp TEXT,      -- Saved as 'YYYY-MM-DD HH:MM:SS'
        current_price REAL,
        promo_active INTEGER, -- 1 for active sale, 0 for regular price
        promo_text TEXT,
        discount REAL,        -- Percentage discount (e.g., 0.15 for 15% off)
        FOREIGN KEY (product_id) REFERENCES products(id)
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS retailer_audits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER,
        timestamp TEXT,
        s1 INTEGER,          -- Listing Title brand match (1 or 0)
        s2 INTEGER,          -- Listing Tile badge presence (1 or 0)
        p1 INTEGER,          -- Product Page title brand match (1 or 0)
        p2 INTEGER,          -- Product Page badge presence (1 or 0)
        p3 INTEGER,          -- Spec Table processor line mention (1 or 0)
        p4 INTEGER,          -- Brand-led Rich Media presence (1 or 0)
        p5 INTEGER,          -- OEM Rich Media presence (1 or 0)
        compliance_score REAL, -- Combined average score out of 100
        FOREIGN KEY (product_id) REFERENCES products(id)
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS banners (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        website TEXT,
        country TEXT,
        timestamp TEXT,
        brand TEXT,
        banner_image_url TEXT,
        destination_link TEXT,
        discount_offered TEXT,
        special_badges TEXT
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS share_of_voice (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        website TEXT,
        country TEXT,
        keyword TEXT,
        timestamp TEXT,
        brand TEXT,
        rank INTEGER,        -- Position (1 to 15)
        page_number INTEGER
    )
    ''')
    
    conn.commit()
    conn.close()
    print("[Database] SQLite database tables ready.")

def save_product(url, brand, oem, website, country, product_type, model_name, processor, graphics, ram, storage, base_price):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO products (url, brand, oem, website, country, product_type, model_name, processor, graphics, ram, storage, base_price)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                base_price = excluded.base_price,
                processor = excluded.processor,
                graphics = excluded.graphics,
                ram = excluded.ram,
                storage = excluded.storage
        ''', (url, brand, oem, website, country, product_type, model_name, processor, graphics, ram, storage, base_price))
        conn.commit()
        
        cursor.execute("SELECT id FROM products WHERE url = ?", (url,))
        product_id = cursor.fetchone()[0]
        return product_id
    finally:
        conn.close()

def save_price_log(product_id, timestamp, current_price, promo_active, promo_text, discount):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO price_logs (product_id, timestamp, current_price, promo_active, promo_text, discount)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (product_id, timestamp, current_price, promo_active, promo_text, discount))
    conn.commit()
    conn.close()

def save_retailer_audit(product_id, timestamp, s1, s2, p1, p2, p3, p4, p5, compliance_score):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO retailer_audits (product_id, timestamp, s1, s2, p1, p2, p3, p4, p5, compliance_score)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (product_id, timestamp, s1, s2, p1, p2, p3, p4, p5, compliance_score))
    conn.commit()
    conn.close()

if __name__ == "__main__":
    setup_database()
