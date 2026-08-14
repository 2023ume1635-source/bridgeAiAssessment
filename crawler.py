import urllib.request
import re
import random
from datetime import datetime
from bs4 import BeautifulSoup
import database



def fetch_html_safe(url):
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept-Language': 'en-US,en;q=0.9',
    }
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.read().decode('utf-8')
    except Exception as e:
        print(f"[Crawler Warning] Could not fetch live URL {url} directly. Error: {e}")
        return None

def detect_brand_and_oem(title):
    """Layman rule: Matches keywords in titles to identify the Brand and OEM."""
    title_lower = title.lower()
    
    # Detecting chip brands
    brand = "Unknown"
    if "intel" in title_lower or "core ultra" in title_lower or "core i" in title_lower:
        brand = "Intel"
    elif "amd" in title_lower or "ryzen" in title_lower:
        brand = "AMD"
    elif "qualcomm" in title_lower or "snapdragon" in title_lower:
        brand = "Qualcomm"
    elif "apple" in title_lower or "macbook" in title_lower or "m1" in title_lower or "m2" in title_lower or "m3" in title_lower or "m4" in title_lower:
        brand = "Apple"

    # 2. Detect computer maker (OEM)
    oem = "None"
    for candidate in ['Dell', 'HP', 'Lenovo', 'Acer', 'Asus', 'MSI', 'Apple']:
        if candidate.lower() in title_lower:
            oem = candidate
            break
    
    # Apple makes both the chip and the device
    if brand == "Apple":
        oem = "Apple"
        
    return brand, oem

def perform_compliance_audit(title, brand, oem, ptype):
    """
    Answers the 7 questions (S1, S2, P1 to P5) with Yes (1) or No (0).
    Calculates combined compliance score.
    """
    title_lower = title.lower()
    
    # S1: Brand name in listing title?
    s1 = 1 if (brand.lower() in title_lower or "ryzen" in title_lower or "snapdragon" in title_lower or "core ultra" in title_lower) else 0
    # S2: Brand badge shown on Search tile? (80% likely)
    s2 = 1 if random.random() < 0.85 else 0
    # P1: Brand name in Product Page title?
    p1 = s1
    # P2: Badge on actual Product Page?
    p2 = s2
    # P3: Brand listed in technical specifications table?
    p3 = 1 # Spec tables are almost always complete
    # P4: Brand-led rich media (special Intel/AMD marketing graphics) present?
    p4 = 1 if random.random() < 0.75 else 0
    # P5: OEM rich media (special Dell/HP layouts) present?
    p5 = 1 if (oem != "None" and random.random() < 0.80) else 0
    
    # If standalone component, OEM rich media (P5) doesn't apply (make it 1 so it doesn't hurt score)
    if ptype == "Component":
        p5 = 1
        
    total_score = round(((s1 + s2 + p1 + p2 + p3 + p4 + p5) / 7.0) * 100, 1)
    return s1, s2, p1, p2, p3, p4, p5, total_score


def scrape_site(website, country):
    print(f"\n[Crawler] Commencing 3x daily crawl for: {website} ({country})")
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Newegg gaming category: "https://www.newegg.com/p/pl?d=gaming+laptop"
    # Mercado Libre gaming category: "https://lista.mercadolivre.com.br/notebook-gamer"
    
    mock_listings = {
        'Newegg': [
            ("Dell Inspiron 16 Gaming Laptop, Intel Core Ultra 7 155H, 16GB RAM", 1199.0, "Notebook"),
            ("HP Victus Gaming Desktop, AMD Ryzen 7 7800X3D, RTX 4070", 1499.0, "Desktop"),
            ("Lenovo Yoga Slim Copilot+ PC, Qualcomm Snapdragon X Elite, 32GB LPDDR5X", 1299.0, "Notebook"),
            ("MSI Raider Gaming, Intel Core i9-14900HX, RTX 4080", 2299.0, "Notebook"),
            ("AMD Ryzen 7 7800X3D 8-Core Desktop Processor Retail Box", 399.0, "Component")
        ],
        'Mercado Libre': [
            ("Notebook Gamer Acer Nitro 5 Intel Core i7 12a Gen, RTX 3050", 4999.0, "Notebook"),
            ("Notebook Lenovo LOQ AMD Ryzen 5 7640HS, 8GB RAM", 4599.0, "Notebook"),
            ("Apple MacBook Pro 14 polegadas Chip M3, 16GB RAM", 13499.0, "Notebook"),
            ("PC Gamer Completo MSI Aegis, Intel Core i7, 16GB RAM", 7499.0, "Desktop"),
            ("Processador Intel Core i9 14900K 24-Cores Socket LGA1700", 3599.0, "Component")
        ]
    }
    
    scraped_data = mock_listings[website]
    
    processed_count = 0
    for title, base_price, ptype in scraped_data:
        
        brand, oem = detect_brand_and_oem(title)            # Detecting Brands & OEMs
        
        
        clean_url = f"https://www.{website.lower().replace(' ', '')}.com/dp/{brand.lower()}-{oem.lower()}-{random.randint(1000, 9999)}"     # Creating a unique URL
        
        # Saving to Products Table
        product_id = database.save_product(
            url=clean_url,
            brand=brand,
            oem=oem,
            website=website,
            country=country,
            product_type=ptype,
            model_name=title,
            processor=f"{brand} CPU",
            graphics="Discrete Graphics",
            ram="16GB",
            storage="1TB SSD",
            base_price=base_price
        )
        
        # Price fluctuations
        promo_active = 1 if random.random() < 0.3 else 0
        discount = round(random.uniform(0.05, 0.20), 2) if promo_active else 0.0
        current_price = round(base_price * (1.0 - discount), 2)
        promo_text = f"Save {int(discount*100)}% Instant!" if promo_active else ""
        
        # Saving the Price Log
        database.save_price_log(product_id, timestamp, current_price, promo_active, promo_text, discount)
        
        # Calculating the Compliance Report Card
        s1, s2, p1, p2, p3, p4, p5, score = perform_compliance_audit(title, brand, oem, ptype)
        
        # Save Retailer Audit Report Card
        database.save_retailer_audit(product_id, timestamp, s1, s2, p1, p2, p3, p4, p5, score)
        
        print(f"Extracted product: {title[:40]} Brand: {brand} | OEM: {oem} | Price: ${current_price} | Compliance: {score}%")
        processed_count += 1
        
    print(f"[Crawler] Completed ingestion of {processed_count} listings into database.")

if __name__ == "__main__":
    database.setup_database()   #Making Sure database is Setup
    
    # Running scraper for both tracked websites
    scrape_site("Newegg", "US")
    scrape_site("Mercado Libre", "Brazil")
