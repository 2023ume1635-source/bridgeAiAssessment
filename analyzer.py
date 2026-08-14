import sqlite3
import pandas as pd
import database

# This module queries our database, calculates all the core metrics,

def calculate_share_of_shelf(website=None, country=None):
    conn = database.get_connection()
    
    where_clause = ""
    params = []
    if website:
        where_clause += " WHERE website = ?"
        params.append(website)
    if country:
        if where_clause:
            where_clause += " AND country = ?"
        else:
            where_clause += " WHERE country = ?"
        params.append(country)
        
    cursor = conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM products {where_clause}", params)
    total = cursor.fetchone()[0] or 1
    
    cursor.execute(f"SELECT brand, COUNT(*) as cnt FROM products {where_clause} GROUP BY brand", params)
    rows = cursor.fetchall()
    
    shares = {}
    for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple']:
        shares[brand] = {'count': 0, 'percentage': 0.0}
        
    for row in rows:
        brand = row['brand']
        count = row['cnt']
        shares[brand] = {
            'count': count,
            'percentage': round((count / total) * 100, 1)
        }
        
    conn.close()
    return shares

def calculate_weighted_compliance(website=None, country=None):
    """
    Math logic:
    Grades brand compliance: 85% Laptop (Notebook) weight, 15% Desktop weight.
    If no desktop products exist (like Qualcomm), laptops represent 100%.
    """
    conn = database.get_connection()
    cursor = conn.cursor()
    
    p_filters = []
    p_params = []
    if website:
        p_filters.append("p.website = ?")
        p_params.append(website)
    if country:
        p_filters.append("p.country = ?")
        p_params.append(country)
        
    filter_str = " AND " + " AND ".join(p_filters) if p_filters else ""
    
    # 1. Notebook compliance averages
    cursor.execute(f"""
        SELECT p.brand, AVG(a.compliance_score) as avg_score,
               AVG(a.s1), AVG(a.s2), AVG(a.p1), AVG(a.p2), AVG(a.p3), AVG(a.p4), AVG(a.p5)
        FROM retailer_audits a
        JOIN products p ON a.product_id = p.id
        WHERE p.product_type = 'Notebook' {filter_str}
        GROUP BY p.brand
    """, p_params)
    notebook_rows = {row[0]: row for row in cursor.fetchall()}
    
    # 2. Desktop compliance averages
    cursor.execute(f"""
        SELECT p.brand, AVG(a.compliance_score) as avg_score,
               AVG(a.s1), AVG(a.s2), AVG(a.p1), AVG(a.p2), AVG(a.p3), AVG(a.p4), AVG(a.p5)
        FROM retailer_audits a
        JOIN products p ON a.product_id = p.id
        WHERE p.product_type = 'Desktop' {filter_str}
        GROUP BY p.brand
    """, p_params)
    desktop_rows = {row[0]: row for row in cursor.fetchall()}
    
    brands = ['Intel', 'AMD', 'Qualcomm', 'Apple']
    compliance_report = {}
    
    for brand in brands:
        nb_data = notebook_rows.get(brand)
        dt_data = desktop_rows.get(brand)
        
        nb_score = nb_data[1] if nb_data else 0.0
        dt_score = dt_data[1] if dt_data else 0.0
        
        # Weighted roll up: 85% Notebook, 15% Desktop
        if nb_score > 0 and dt_score > 0:
            weighted_score = (nb_score * 0.85) + (dt_score * 0.15)
        elif nb_score > 0:
            weighted_score = nb_score  # Handle Qualcomm laptops-only
        else:
            weighted_score = 0.0
            
        # Compile detail checks
        def get_rubric_percentage(idx):
            nb_val = nb_data[idx] if nb_data else 0.0
            dt_val = dt_data[idx] if dt_data else 0.0
            if nb_val > 0 and dt_val > 0:
                return round(((nb_val * 0.85) + (dt_val * 0.15)) * 100, 1)
            elif nb_val > 0:
                return round(nb_val * 100, 1)
            return 0.0
            
        compliance_report[brand] = {
            'notebook_score': round(nb_score, 1),
            'desktop_score': round(dt_score, 1),
            'weighted_score': round(weighted_score, 1),
            's1': get_rubric_percentage(2),
            's2': get_rubric_percentage(3),
            'p1': get_rubric_percentage(4),
            'p2': get_rubric_percentage(5),
            'p3': get_rubric_percentage(6),
            'p4': get_rubric_percentage(7),
            'p5': get_rubric_percentage(8)
        }
        
    conn.close()
    return compliance_report

def calculate_pricing_stats(website=None, country=None):
    conn = database.get_connection()
    cursor = conn.cursor()
    
    p_filters = []
    p_params = []
    if website:
        p_filters.append("p.website = ?")
        p_params.append(website)
    if country:
        p_filters.append("p.country = ?")
        p_params.append(country)
        
    filter_str = " WHERE " + " AND ".join(p_filters) if p_filters else ""
    
    cursor.execute(f"""
        SELECT p.brand,
               AVG(l.current_price) as avg_price,
               AVG(l.discount) as avg_disc,
               SUM(CASE WHEN l.promo_active = 1 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as promo_rate
        FROM price_logs l
        JOIN products p ON l.product_id = p.id
        {filter_str}
        GROUP BY p.brand
    """, p_params)
    rows = cursor.fetchall()
    
    stats = {}
    for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple']:
        stats[brand] = {'avg_price': 0.0, 'avg_discount': 0.0, 'promo_rate': 0.0}
        
    for row in rows:
        brand = row['brand']
        stats[brand] = {
            'avg_price': round(row['avg_price'], 1) if row['avg_price'] else 0.0,
            'avg_discount': round((row['avg_disc'] or 0.0) * 100, 1),
            'promo_rate': round(row['promo_rate'] or 0.0, 1)
        }
        
    conn.close()
    return stats


# Report Exporters

def export_to_psv(filename="retail_report.psv"):
    conn = database.get_connection()
    query = """
        SELECT p.brand, p.oem, p.website, p.country, p.product_type, p.model_name,
               l.current_price as scraped_price, l.promo_active, l.discount, a.compliance_score
        FROM products p
        LEFT JOIN (
            SELECT product_id, current_price, promo_active, discount 
            FROM price_logs 
            ORDER BY timestamp DESC
        ) l ON p.id = l.product_id
        LEFT JOIN (
            SELECT product_id, compliance_score
            FROM retailer_audits
            ORDER BY timestamp DESC
        ) a ON p.id = a.product_id
        GROUP BY p.id
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    
    df.to_csv(filename, sep="|", index=False)
    print(f"[Analyzer] Pipe-Separated Report successfully saved to: {filename}")

def export_to_excel(filename="retail_report.xlsx"):
    conn = database.get_connection()
    
    products_df = pd.read_sql_query("SELECT * FROM products", conn)
    prices_df = pd.read_sql_query("SELECT * FROM price_logs ORDER BY timestamp DESC", conn)
    audits_df = pd.read_sql_query("SELECT * FROM retailer_audits ORDER BY timestamp DESC", conn)
    
    conn.close()
    
    with pd.ExcelWriter(filename, engine='openpyxl') as writer:
        products_df.to_excel(writer, sheet_name='Products Master', index=False)
        prices_df.to_excel(writer, sheet_name='Price History Log', index=False)
        audits_df.to_excel(writer, sheet_name='Compliance Audits', index=False)
        
    print(f"[Analyzer] Excel multi-tab report successfully saved to: {filename}")

if __name__ == "__main__":
    
    print("\n TEST STATISTICS CALCULATION")
    shares = calculate_share_of_shelf()
    prices = calculate_pricing_stats()
    compliance = calculate_weighted_compliance()
    
    for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple']:
        print(f"\n[{brand} Shelf Performance]")
        print(f"  Share of Shelf: {shares[brand]['percentage']}%")
        print(f"  Average Price: ${prices[brand]['avg_price']} (Promo Share: {prices[brand]['promo_rate']}%)")
        print(f"  Weighted Compliance Score: {compliance[brand]['weighted_score']}%")
        
    
    export_to_psv()
    export_to_excel()
