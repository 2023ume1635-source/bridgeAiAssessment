import sqlite3
import random
from datetime import datetime, timedelta

def init_db(db_path='bridgeai.db'):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 1. Products table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        url TEXT UNIQUE,
        brand TEXT,
        oem TEXT,
        website TEXT,
        country TEXT,
        product_type TEXT,
        model_name TEXT,
        processor TEXT,
        graphics TEXT,
        ram TEXT,
        storage TEXT,
        base_price REAL
    )
    ''')
    
    # 2. Price logs table (3x daily tracking)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS price_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER,
        timestamp DATETIME,
        current_price REAL,
        promo_active INTEGER,
        promo_text TEXT,
        discount REAL,
        FOREIGN KEY (product_id) REFERENCES products(id)
    )
    ''')
    
    # 3. Retailer audits table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS retailer_audits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER,
        timestamp DATETIME,
        s1 INTEGER,
        s2 INTEGER,
        p1 INTEGER,
        p2 INTEGER,
        p3 INTEGER,
        p4 INTEGER,
        p5 INTEGER,
        compliance_score REAL,
        FOREIGN KEY (product_id) REFERENCES products(id)
    )
    ''')
    
    # 4. Banner tracking table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS banners (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        website TEXT,
        country TEXT,
        timestamp DATETIME,
        brand TEXT,
        banner_image_url TEXT,
        destination_link TEXT,
        discount_offered TEXT,
        special_badges TEXT
    )
    ''')
    
    # 5. Share of Voice (Search keyword rankings)
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS share_of_voice (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        website TEXT,
        country TEXT,
        keyword TEXT,
        timestamp DATETIME,
        brand TEXT,
        rank INTEGER,
        page_number INTEGER
    )
    ''')
    
    conn.commit()
    conn.close()

def populate_mock_data(db_path='bridgeai.db'):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Clear existing data
    cursor.execute("DELETE FROM products")
    cursor.execute("DELETE FROM price_logs")
    cursor.execute("DELETE FROM retailer_audits")
    cursor.execute("DELETE FROM banners")
    cursor.execute("DELETE FROM share_of_voice")
    
    brands = ['Intel', 'AMD', 'Qualcomm', 'Apple']
    oems = {
        'Intel': ['Dell', 'HP', 'Lenovo', 'Acer', 'Asus', 'MSI'],
        'AMD': ['Dell', 'HP', 'Lenovo', 'Acer', 'Asus', 'MSI'],
        'Qualcomm': ['Dell', 'HP', 'Lenovo', 'Asus'],
        'Apple': ['Apple']
    }
    
    websites_countries = [('Newegg', 'US'), ('Mercado Libre', 'Brazil')]
    product_types = ['Notebook', 'Desktop', 'Component']
    
    processors = {
        'Intel': ['Core i9-14900HX', 'Core Ultra 7 155H', 'Core i7-14700K', 'Core Ultra 9 185H'],
        'AMD': ['Ryzen 9 7945HX', 'Ryzen 7 8840HS', 'Ryzen 7 7800X3D', 'Ryzen 9 8945HS'],
        'Qualcomm': ['Snapdragon X Elite X1E-84-100', 'Snapdragon X Elite X1E-78-100', 'Snapdragon X Plus'],
        'Apple': ['M3 Max', 'M3 Pro', 'M3', 'M4']
    }
    
    graphics = {
        'Intel': ['NVIDIA RTX 4080', 'NVIDIA RTX 4060', 'Intel Arc Graphics', 'NVIDIA RTX 4070'],
        'AMD': ['NVIDIA RTX 4070', 'AMD Radeon 780M', 'NVIDIA RTX 4060', 'AMD Radeon RX 7900 XTX'],
        'Qualcomm': ['Qualcomm Adreno GPU'],
        'Apple': ['16-Core GPU', '30-Core GPU', '10-Core GPU']
    }
    
    # Generate products
    product_list = []
    pid = 1
    
    for brand in brands:
        for web, country in websites_countries:
            # Generate Notebooks
            for i in range(4):
                oem = random.choice(oems[brand])
                proc = random.choice(processors[brand])
                gpu = random.choice(graphics[brand])
                ram = random.choice(['16GB DDR5', '32GB DDR5', '64GB LPDDR5X'])
                storage = random.choice(['1TB NVMe SSD', '2TB NVMe SSD', '512GB SSD'])
                base_price = random.randint(900, 2400) if country == 'US' else random.randint(5000, 15000)
                
                model_name = f"{oem} Gaming Elite Book {brand} {random.randint(10, 99)}"
                url = f"https://www.{web.lower().replace(' ', '')}.com/dp/{brand.lower()}-{oem.lower()}-{pid}"
                
                cursor.execute('''
                INSERT INTO products (id, url, brand, oem, website, country, product_type, model_name, processor, graphics, ram, storage, base_price)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (pid, url, brand, oem, web, country, 'Notebook', model_name, proc, gpu, ram, storage, base_price))
                
                product_list.append((pid, brand, 'Notebook', base_price, web, country))
                pid += 1
                
            # Generate Desktops
            for i in range(2):
                if brand == 'Qualcomm':
                    continue # Qualcomm notebooks mostly, fewer/no gaming desktops
                oem = random.choice(oems[brand])
                proc = random.choice(processors[brand])
                gpu = random.choice(graphics[brand])
                ram = random.choice(['16GB DDR5', '32GB DDR5'])
                storage = random.choice(['1TB NVMe SSD', '2TB NVMe SSD'])
                base_price = random.randint(1200, 3200) if country == 'US' else random.randint(7000, 18000)
                
                model_name = f"{oem} Predator Desktop {brand} Power {random.randint(100, 999)}"
                url = f"https://www.{web.lower().replace(' ', '')}.com/dp/{brand.lower()}-{oem.lower()}-{pid}"
                
                cursor.execute('''
                INSERT INTO products (id, url, brand, oem, website, country, product_type, model_name, processor, graphics, ram, storage, base_price)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (pid, url, brand, oem, web, country, 'Desktop', model_name, proc, gpu, ram, storage, base_price))
                
                product_list.append((pid, brand, 'Desktop', base_price, web, country))
                pid += 1
                
            # Generate Components (CPU/GPU) - standalone components have no OEM
            if brand in ['Intel', 'AMD'] and web == 'Newegg':
                for i in range(2):
                    proc = random.choice(processors[brand])
                    base_price = random.randint(250, 600)
                    model_name = f"{brand} Retail Boxed {proc} Processor"
                    url = f"https://www.{web.lower().replace(' ', '')}.com/dp/{brand.lower()}-cpu-{pid}"
                    
                    cursor.execute('''
                    INSERT INTO products (id, url, brand, oem, website, country, product_type, model_name, processor, graphics, ram, storage, base_price)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (pid, url, brand, 'None', web, country, 'Component', model_name, proc, 'N/A', 'N/A', 'N/A', base_price))
                    
                    product_list.append((pid, brand, 'Component', base_price, web, country))
                    pid += 1

    # Generate Time Series Data (30 Days)
    end_date = datetime.now()
    start_date = end_date - timedelta(days=30)
    
    current_time = start_date
    while current_time <= end_date:
        # Determine how many times we track per day
        # In actual system, 3x daily. For historic database, we can do once-a-day for days 0-27, and 3x a day for the final 3 days.
        is_recent = (end_date - current_time).days <= 3
        hours_to_add = [8, 14, 20] if is_recent else [12]
        
        for hour in hours_to_add:
            timestamp = current_time.replace(hour=hour, minute=0, second=0)
            
            # 1. Price Logs & Audits per product
            for pid, brand, ptype, base_p, web, country in product_list:
                # Add price log
                promo_active = 1 if random.random() < 0.25 else 0 # 25% chance of promo
                discount = round(random.uniform(0.05, 0.20), 2) if promo_active else 0.0
                current_price = round(base_p * (1.0 - discount), 2)
                
                # Small daily fluctuation (independent of promo)
                price_noise = round(random.uniform(-0.02, 0.02) * base_p, 2)
                current_price = round(current_price + price_noise, 2)
                
                promo_text = f"Save {int(discount*100)}% Instant!" if promo_active else ""
                
                cursor.execute('''
                INSERT INTO price_logs (product_id, timestamp, current_price, promo_active, promo_text, discount)
                VALUES (?, ?, ?, ?, ?, ?)
                ''', (pid, timestamp, current_price, promo_active, promo_text, discount))
                
                # Add compliance audit
                # Apple usually has 95%-100% compliance.
                # Intel/AMD around 80%-90%.
                # Qualcomm around 70%-85% (newer products).
                compliance_base = 0.95 if brand == 'Apple' else (0.85 if brand in ['Intel', 'AMD'] else 0.75)
                
                s1 = 1 if random.random() < compliance_base else 0
                s2 = 1 if random.random() < (compliance_base - 0.05) else 0
                p1 = 1 if random.random() < compliance_base else 0
                p2 = 1 if random.random() < (compliance_base - 0.1) else 0
                p3 = 1 if random.random() < (compliance_base + 0.05) else 0
                p4 = 1 if random.random() < (compliance_base - 0.1) else 0
                p5 = 1 if random.random() < (compliance_base - 0.05) else 0
                
                # Standalone components don't have OEM rich media (p5), we default it to 1 or skip in score. Let's make it 1 for components.
                if ptype == 'Component':
                    p5 = 1
                
                score = round((s1 + s2 + p1 + p2 + p3 + p4 + p5) / 7.0 * 100.0, 1)
                
                cursor.execute('''
                INSERT INTO retailer_audits (product_id, timestamp, s1, s2, p1, p2, p3, p4, p5, compliance_score)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (pid, timestamp, s1, s2, p1, p2, p3, p4, p5, score))
                
        # Move to next day
        current_time += timedelta(days=1)
        
    # Generate Banners (1 daily per platform-country combination)
    current_time = start_date
    banner_promos = {
        'Intel': ("Intel Core Ultra Gaming Days", "Up to $300 Off Intel Powered laptops", "Intel Evo Badge"),
        'AMD': ("AMD Ryzen Power Play", "Special discounts on Ryzen 7000/8000 PCs", "Ryzen AI Badge"),
        'Qualcomm': ("Qualcomm Snapdragon Copilot+ Launch", "Discover Snapdragon X Elite Notebooks", "Copilot+ PC Badge"),
        'Apple': ("MacBook Pro Supercharged", "Get Mac for Gaming and Work", "Apple Silicon M3")
    }
    
    while current_time <= end_date:
        for web, country in websites_countries:
            # 1 main banner per day, randomly assigned to one brand
            selected_brand = random.choice(brands)
            title, desc, badge = banner_promos[selected_brand]
            
            cursor.execute('''
            INSERT INTO banners (website, country, timestamp, brand, banner_image_url, destination_link, discount_offered, special_badges)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (web, country, current_time.replace(hour=10), selected_brand, 
                  f"/static/images/banners/{selected_brand.lower()}_banner.png", 
                  f"https://www.{web.lower()}.com/featured-{selected_brand.lower()}", 
                  desc, badge))
            
        current_time += timedelta(days=1)

    # Generate Share of Voice (Search rankings)
    keywords = {
        'US': ['gaming laptop', 'gaming pc', 'intel core ultra', 'ryzen laptop', 'copilot pc'],
        'Brazil': ['notebook gaming', 'pc gamer', 'processador amd', 'intel core', 'notebook apple']
    }
    
    current_time = start_date
    while current_time <= end_date:
        for web, country in websites_countries:
            kws = keywords[country]
            for kw in kws:
                # Top 15 organic search spots
                slots = list(range(1, 16))
                random.shuffle(slots)
                
                # Assign rankings to brands
                for brand in brands:
                    # Give each brand 2-3 spots in top 15
                    num_spots = random.randint(1, 3)
                    for _ in range(num_spots):
                        if not slots:
                            break
                        rank = slots.pop()
                        page = 1 if rank <= 10 else 2
                        
                        cursor.execute('''
                        INSERT INTO share_of_voice (website, country, keyword, timestamp, brand, rank, page_number)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        ''', (web, country, kw, current_time.replace(hour=11), brand, rank, page))
                        
        current_time += timedelta(days=2) # Save once every two days to reduce DB size but keep trends
        
    conn.commit()
    conn.close()
    print("Database successfully initialized and seeded with 30 days of 3x daily logs!")

if __name__ == '__main__':
    init_db()
    populate_mock_data()
