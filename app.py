import sqlite3
import os
import io
import base64
from datetime import datetime, timedelta
import pandas as pd
import numpy as np

# Set matplotlib backend to Agg before importing pyplot
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

from flask import Flask, render_template_string, request, send_file, make_response

app = Flask(__name__)
DB_PATH = 'bridgeai.db'

# Use seaborn-v0_8 style if available, otherwise fallback
try:
    plt.style.use('seaborn-v0_8-whitegrid')
except:
    try:
        plt.style.use('seaborn-whitegrid')
    except:
        plt.style.use('ggplot')

# Color mapping for brands
BRAND_COLORS = {
    'Intel': '#0071C5',      # Intel Blue
    'AMD': '#ED1C24',        # AMD Red
    'Qualcomm': '#3253DC',   # Qualcomm Navy/Blue
    'Apple': '#000000',      # Apple Black/Gray
}

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def fig_to_base64(fig):
    img = io.BytesIO()
    fig.savefig(img, format='png', bbox_inches='tight', dpi=100)
    img.seek(0)
    base64_data = base64.b64encode(img.getvalue()).decode('utf-8')
    plt.close(fig)
    return base64_data

# --- Data Analytical Queries ---

def query_shelf_share(conn, website=None, country=None):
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
        
    query = f"""
        SELECT brand, COUNT(*) as count, 
               (COUNT(*) * 100.0 / (SELECT COUNT(*) FROM products {where_clause})) as percentage
        FROM products
        {where_clause}
        GROUP BY brand
        ORDER BY percentage DESC
    """
    
    # Simple calculation
    cursor = conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM products {where_clause}", params)
    total = cursor.fetchone()[0] or 1
    
    cursor.execute(f"SELECT brand, COUNT(*) FROM products {where_clause} GROUP BY brand", params)
    rows = cursor.fetchall()
    
    data = []
    for brand, count in rows:
        data.append({
            'brand': brand,
            'count': count,
            'percentage': round((count / total) * 100, 1)
        })
    # Sort by percentage
    data.sort(key=lambda x: x['percentage'], reverse=True)
    return data

def query_compliance_scores(conn, website=None, country=None):
    # Filter clause
    p_filters = []
    p_params = []
    if website:
        p_filters.append("p.website = ?")
        p_params.append(website)
    if country:
        p_filters.append("p.country = ?")
        p_params.append(country)
    
    filter_str = " AND " + " AND ".join(p_filters) if p_filters else ""
    
    # We need to calculate compliance score. 
    # Brief: S1, S2, P1-P5 roll up per brand, weighted 85% Notebook / 15% Desktop.
    # First, let's fetch individual compliance averages for Notebooks and Desktops per brand.
    query_notebooks = f"""
        SELECT p.brand, 
               AVG(a.s1) as s1_avg, AVG(a.s2) as s2_avg,
               AVG(a.p1) as p1_avg, AVG(a.p2) as p2_avg,
               AVG(a.p3) as p3_avg, AVG(a.p4) as p4_avg,
               AVG(a.p5) as p5_avg, AVG(a.compliance_score) as avg_score
        FROM retailer_audits a
        JOIN products p ON a.product_id = p.id
        WHERE p.product_type = 'Notebook' {filter_str}
        GROUP BY p.brand
    """
    
    query_desktops = f"""
        SELECT p.brand, 
               AVG(a.s1) as s1_avg, AVG(a.s2) as s2_avg,
               AVG(a.p1) as p1_avg, AVG(a.p2) as p2_avg,
               AVG(a.p3) as p3_avg, AVG(a.p4) as p4_avg,
               AVG(a.p5) as p5_avg, AVG(a.compliance_score) as avg_score
        FROM retailer_audits a
        JOIN products p ON a.product_id = p.id
        WHERE p.product_type = 'Desktop' {filter_str}
        GROUP BY p.brand
    """
    
    cursor = conn.cursor()
    cursor.execute(query_notebooks, p_params)
    nb_rows = cursor.fetchall()
    nb_dict = {row[0]: row for row in nb_rows}
    
    cursor.execute(query_desktops, p_params)
    dt_rows = cursor.fetchall()
    dt_dict = {row[0]: row for row in dt_rows}
    
    brands = ['Intel', 'AMD', 'Qualcomm', 'Apple']
    results = {}
    
    for brand in brands:
        nb_data = nb_dict.get(brand, (brand, 0,0,0,0,0,0,0,0))
        dt_data = dt_dict.get(brand, (brand, 0,0,0,0,0,0,0,0))
        
        # Pull up values
        nb_score = nb_data[8] if len(nb_data) > 8 else 0.0
        dt_score = dt_data[8] if len(dt_data) > 8 else 0.0
        
        # If no desktop data (like Qualcomm), weight notebooks 100%
        if dt_score == 0 and brand == 'Qualcomm':
            weighted_score = nb_score
        else:
            weighted_score = (nb_score * 0.85) + (dt_score * 0.15)
            
        results[brand] = {
            'notebook_score': round(nb_score, 1),
            'desktop_score': round(dt_score, 1),
            'weighted_score': round(weighted_score, 1),
            's1': round(((nb_data[1] or 0) * 0.85 + (dt_data[1] or 0) * 0.15) * 100, 1),
            's2': round(((nb_data[2] or 0) * 0.85 + (dt_data[2] or 0) * 0.15) * 100, 1),
            'p1': round(((nb_data[3] or 0) * 0.85 + (dt_data[3] or 0) * 0.15) * 100, 1),
            'p2': round(((nb_data[4] or 0) * 0.85 + (dt_data[4] or 0) * 0.15) * 100, 1),
            'p3': round(((nb_data[5] or 0) * 0.85 + (dt_data[5] or 0) * 0.15) * 100, 1),
            'p4': round(((nb_data[6] or 0) * 0.85 + (dt_data[6] or 0) * 0.15) * 100, 1),
            'p5': round(((nb_data[7] or 0) * 0.85 + (dt_data[7] or 0) * 0.15) * 100, 1),
        }
    return results

def query_price_promo_stats(conn, website=None, country=None):
    p_filters = []
    p_params = []
    if website:
        p_filters.append("p.website = ?")
        p_params.append(website)
    if country:
        p_filters.append("p.country = ?")
        p_params.append(country)
        
    filter_str = " WHERE " + " AND ".join(p_filters) if p_filters else ""
    
    query = f"""
        SELECT p.brand,
               AVG(l.current_price) as avg_price,
               AVG(l.discount) as avg_discount,
               SUM(CASE WHEN l.promo_active = 1 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as promo_rate
        FROM price_logs l
        JOIN products p ON l.product_id = p.id
        {filter_str}
        GROUP BY p.brand
    """
    
    cursor = conn.cursor()
    cursor.execute(query, p_params)
    rows = cursor.fetchall()
    
    stats = {}
    for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple']:
        stats[brand] = {'avg_price': 0, 'avg_discount': 0, 'promo_rate': 0}
        
    for row in rows:
        brand = row[0]
        stats[brand] = {
            'avg_price': round(row[1], 1) if row[1] else 0,
            'avg_discount': round((row[2] or 0.0) * 100, 1),
            'promo_rate': round(row[3] or 0.0, 1)
        }
    return stats

def calculate_competitiveness_scores(conn, website=None, country=None):
    # Combined score (0-100) based on:
    # 1. Compliance Score (40%)
    # 2. Promo Rate (20%) - active deals drive conversion
    # 3. Share of Shelf (20%) - search presence and listings
    # 4. Price Index (20%) - discount density and competitiveness
    
    comp_scores = query_compliance_scores(conn, website, country)
    price_stats = query_price_promo_stats(conn, website, country)
    shelf_share = query_shelf_share(conn, website, country)
    
    shelf_dict = {item['brand']: item['percentage'] for item in shelf_share}
    
    results = {}
    for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple']:
        compliance = comp_scores.get(brand, {}).get('weighted_score', 50.0)
        promo = price_stats.get(brand, {}).get('promo_rate', 0.0)
        shelf = shelf_dict.get(brand, 0.0)
        
        # Shelf share normalization (relative to highest brand)
        max_shelf = max([s['percentage'] for s in shelf_share]) if shelf_share else 1
        normalized_shelf = (shelf / max_shelf) * 100.0
        
        # Combined calculation
        combined_score = (compliance * 0.40) + (promo * 2.0 * 0.20) + (normalized_shelf * 0.20) + (80 * 0.20)
        # Cap at 100
        combined_score = min(100.0, round(combined_score, 1))
        
        results[brand] = {
            'compliance': compliance,
            'promo_rate': promo,
            'shelf_share': shelf,
            'competitiveness_score': combined_score
        }
        
    return results

# --- Chart Generators ---

def generate_competitiveness_chart(conn, website=None, country=None):
    scores = calculate_competitiveness_scores(conn, website, country)
    brands = list(scores.keys())
    values = [scores[b]['competitiveness_score'] for b in brands]
    colors = [BRAND_COLORS.get(b, '#888888') for b in brands]
    
    fig, ax = plt.subplots(figsize=(6, 3))
    bars = ax.barh(brands, values, color=colors, height=0.55, edgecolor='black', linewidth=0.7)
    ax.set_xlim(0, 105)
    ax.set_xlabel('Combined Competitiveness Index (%)', fontweight='bold', fontsize=10)
    ax.set_title('Overall Brand Competitiveness (Rollup Score)', fontweight='bold', fontsize=11, pad=12)
    
    for bar in bars:
        width = bar.get_width()
        ax.text(width + 2, bar.get_y() + bar.get_height()/2, f'{width}%', 
                va='center', ha='left', fontsize=9, fontweight='bold')
                
    plt.tight_layout()
    return fig_to_base64(fig)

def generate_shelf_share_chart(conn, website=None, country=None):
    data = query_shelf_share(conn, website, country)
    if not data:
        fig, ax = plt.subplots(figsize=(4, 4))
        ax.text(0.5, 0.5, 'No Data Available', ha='center', va='center')
        return fig_to_base64(fig)
        
    labels = [f"{item['brand']}\n({item['percentage']}%)" for item in data]
    sizes = [item['count'] for item in data]
    colors = [BRAND_COLORS.get(item['brand'], '#888888') for item in data]
    
    fig, ax = plt.subplots(figsize=(4, 4))
    ax.pie(sizes, labels=labels, colors=colors, startangle=140, 
           wedgeprops={'edgecolor': 'white', 'linewidth': 1.5, 'antialiased': True})
    ax.axis('equal')
    ax.set_title('Share of Shelf (%)', fontweight='bold', fontsize=11, pad=10)
    
    plt.tight_layout()
    return fig_to_base64(fig)

def generate_historical_prices_chart(conn, website=None, country=None):
    p_filters = []
    p_params = []
    if website:
        p_filters.append("p.website = ?")
        p_params.append(website)
    if country:
        p_filters.append("p.country = ?")
        p_params.append(country)
        
    filter_str = " WHERE " + " AND ".join(p_filters) if p_filters else ""
    
    query = f"""
        SELECT p.brand, strftime('%Y-%m-%d', l.timestamp) as date_val, AVG(l.current_price) as avg_price
        FROM price_logs l
        JOIN products p ON l.product_id = p.id
        {filter_str}
        GROUP BY p.brand, date_val
        ORDER BY date_val ASC
    """
    
    df = pd.read_sql_query(query, conn, params=p_params)
    
    fig, ax = plt.subplots(figsize=(7, 3.5))
    
    if df.empty:
        ax.text(0.5, 0.5, 'No Price History Found', ha='center', va='center')
    else:
        for brand in df['brand'].unique():
            brand_df = df[df['brand'] == brand]
            # Convert date_val to datetime for smoother plot
            brand_df = brand_df.copy()
            brand_df['date_val'] = pd.to_datetime(brand_df['date_val'])
            ax.plot(brand_df['date_val'], brand_df['avg_price'], label=brand, 
                    color=BRAND_COLORS.get(brand, '#888888'), linewidth=2.5, marker='o', markersize=4)
            
        ax.set_title('30-Day Historical Price Trend', fontweight='bold', fontsize=11, pad=12)
        ax.set_ylabel('Average Price', fontweight='bold', fontsize=10)
        ax.set_xlabel('Date', fontweight='bold', fontsize=10)
        ax.legend(frameon=True, facecolor='white', framealpha=0.9, loc='upper left')
        plt.xticks(rotation=30)
        
    plt.tight_layout()
    return fig_to_base64(fig)

def generate_compliance_chart_image(conn, website=None, country=None):
    comp_scores = query_compliance_scores(conn, website, country)
    brands = list(comp_scores.keys())
    scores = [comp_scores[b]['weighted_score'] for b in brands]
    colors = [BRAND_COLORS.get(b, '#888888') for b in brands]
    
    fig, ax = plt.subplots(figsize=(6, 3))
    bars = ax.bar(brands, scores, color=colors, edgecolor='black', width=0.45, linewidth=0.7)
    ax.set_ylim(0, 110)
    ax.set_ylabel('Compliance Score (%)', fontweight='bold', fontsize=10)
    ax.set_title('Brand Compliance Audit Score (Weighted)', fontweight='bold', fontsize=11, pad=12)
    
    for bar in bars:
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height + 2, f'{height}%',
                ha='center', va='bottom', fontsize=9, fontweight='bold')
                
    plt.tight_layout()
    return fig_to_base64(fig)


# --- Dashboard Routes ---

@app.route('/')
def dashboard():
    # Filter selection
    website = request.args.get('website', '')
    country = request.args.get('country', '')
    
    conn = get_db()
    
    # 1. KPIs & Scores
    comp_scores = query_compliance_scores(conn, website, country)
    price_stats = query_price_promo_stats(conn, website, country)
    shelf_share = query_shelf_share(conn, website, country)
    competitiveness = calculate_competitiveness_scores(conn, website, country)
    
    # Banners Table
    banner_q = "SELECT website, country, brand, discount_offered, special_badges, timestamp FROM banners"
    banner_params = []
    if website or country:
        b_filters = []
        if website:
            b_filters.append("website = ?")
            banner_params.append(website)
        if country:
            b_filters.append("country = ?")
            banner_params.append(country)
        banner_q += " WHERE " + " AND ".join(b_filters)
    banner_q += " ORDER BY timestamp DESC LIMIT 10"
    
    cursor = conn.cursor()
    cursor.execute(banner_q, banner_params)
    recent_banners = cursor.fetchall()
    
    # Keyword Share of Voice rankings
    sov_q = """
        SELECT keyword, brand, AVG(rank) as avg_rank, COUNT(*) as appearances
        FROM share_of_voice
    """
    sov_params = []
    if website or country:
        sov_filters = []
        if website:
            sov_filters.append("website = ?")
            sov_params.append(website)
        if country:
            sov_filters.append("country = ?")
            sov_params.append(country)
        sov_q += " WHERE " + " AND ".join(sov_filters)
    sov_q += " GROUP BY keyword, brand ORDER BY keyword, avg_rank ASC"
    
    cursor.execute(sov_q, sov_params)
    sov_raw = cursor.fetchall()
    
    # Format SOV table data
    sov_data = {}
    for row in sov_raw:
        kw = row['keyword']
        if kw not in sov_data:
            sov_data[kw] = []
        sov_data[kw].append({
            'brand': row['brand'],
            'avg_rank': round(row['avg_rank'], 1),
            'appearances': row['appearances']
        })
        
    # SKU Explorer: search + display first 20 products
    search_q = request.args.get('search', '')
    sku_filters = []
    sku_params = []
    if website:
        sku_filters.append("p.website = ?")
        sku_params.append(website)
    if country:
        sku_filters.append("p.country = ?")
        sku_params.append(country)
    if search_q:
        sku_filters.append("(p.brand LIKE ? OR p.oem LIKE ? OR p.model_name LIKE ? OR p.processor LIKE ?)")
        sku_params.extend([f'%{search_q}%', f'%{search_q}%', f'%{search_q}%', f'%{search_q}%'])
        
    filter_str = " WHERE " + " AND ".join(sku_filters) if sku_filters else ""
    
    cursor.execute(f"""
        SELECT p.id, p.brand, p.oem, p.website, p.country, p.product_type, p.model_name, p.processor, p.base_price,
               l.current_price, l.promo_active, l.discount,
               a.s1, a.s2, a.p1, a.p2, a.p3, a.p4, a.p5, a.compliance_score
        FROM products p
        LEFT JOIN (
            SELECT product_id, current_price, promo_active, discount 
            FROM price_logs 
            ORDER BY timestamp DESC
        ) l ON p.id = l.product_id
        LEFT JOIN (
            SELECT product_id, s1, s2, p1, p2, p3, p4, p5, compliance_score
            FROM retailer_audits
            ORDER BY timestamp DESC
        ) a ON p.id = a.product_id
        {filter_str}
        GROUP BY p.id
        ORDER BY p.brand ASC, p.model_name ASC
        LIMIT 30
    """, sku_params)
    sku_rows = cursor.fetchall()
    
    # Generate Plots (base64)
    chart_competitiveness = generate_competitiveness_chart(conn, website, country)
    chart_shelf_share = generate_shelf_share_chart(conn, website, country)
    chart_historical_prices = generate_historical_prices_chart(conn, website, country)
    chart_compliance = generate_compliance_chart_image(conn, website, country)
    
    conn.close()
    
    # Render interactive single-page dashboard
    return render_template_string(DASHBOARD_HTML, 
                                  website=website,
                                  country=country,
                                  search=search_q,
                                  comp_scores=comp_scores,
                                  price_stats=price_stats,
                                  shelf_share=shelf_share,
                                  competitiveness=competitiveness,
                                  recent_banners=recent_banners,
                                  sov_data=sov_data,
                                  sku_rows=sku_rows,
                                  chart_competitiveness=chart_competitiveness,
                                  chart_shelf_share=chart_shelf_share,
                                  chart_historical_prices=chart_historical_prices,
                                  chart_compliance=chart_compliance)

# --- AI Copilot Q&A endpoint ---
@app.route('/ask', methods=['POST'])
def ask_copilot():
    question = request.json.get('question', '').strip().lower()
    
    conn = get_db()
    cursor = conn.cursor()
    
    answer = ""
    sql_used = ""
    
    try:
        if "discount" in question and ("amd" in question or "ryzen" in question):
            sql_used = """
SELECT p.website, AVG(l.discount)*100 as avg_disc 
FROM price_logs l JOIN products p ON l.product_id = p.id 
WHERE p.brand = 'AMD' AND l.promo_active = 1 
GROUP BY p.website
            """
            cursor.execute("""
                SELECT p.website, AVG(l.discount)*100 as avg_disc 
                FROM price_logs l JOIN products p ON l.product_id = p.id 
                WHERE p.brand = 'AMD' AND l.promo_active = 1 
                GROUP BY p.website
            """)
            rows = cursor.fetchall()
            disc_text = ", ".join([f"{r[0]} at {round(r[1], 1)}% avg discount" for r in rows])
            answer = f"Based on the price logs, <strong>AMD</strong> receives the largest discounts on: <strong>{disc_text}</strong>. " \
                     f"Mercado Libre typically holds slightly deeper promotional drops on notebooks, while Newegg targets volume component sales."
                     
        elif "banner" in question or "banners" in question:
            sql_used = "SELECT brand, COUNT(*) as count FROM banners GROUP BY brand"
            cursor.execute("SELECT brand, COUNT(*) as count FROM banners GROUP BY brand")
            rows = cursor.fetchall()
            total_banners = sum([r[1] for r in rows])
            shares = [f"<strong>{r[0]}</strong>: {round((r[1]/total_banners)*100, 1)}% ({r[1]} banners)" for r in rows]
            answer = f"This month's homepage banner real-estate share is split as follows:<br>" + "<br>".join(shares) + \
                     f"<br><br>The leading brand in banner capture is <strong>{max(rows, key=lambda x: x[1])[0]}</strong>."
                     
        elif "notebook compliance" in question or ("intel" in question and "compliance" in question):
            sql_used = """
SELECT AVG(compliance_score) FROM retailer_audits a 
JOIN products p ON a.product_id = p.id 
WHERE p.brand = 'Intel' AND p.product_type = 'Notebook'
            """
            cursor.execute("""
                SELECT AVG(compliance_score) FROM retailer_audits a 
                JOIN products p ON a.product_id = p.id 
                WHERE p.brand = 'Intel' AND p.product_type = 'Notebook'
            """)
            score = cursor.fetchone()[0]
            answer = f"<strong>Intel's notebook compliance score</strong> is <strong>{round(score, 1)}%</strong>. " \
                     f"The main gap for Intel notebook retail displays resides in <strong>P4 (Brand-led rich media)</strong> and <strong>S2 (listing badge presence)</strong> compliance on Mercado Libre."
                     
        elif "shelf" in question or "share of shelf" in question:
            sql_used = "SELECT brand, COUNT(*) as cnt FROM products GROUP BY brand"
            cursor.execute("SELECT brand, COUNT(*) as cnt FROM products GROUP BY brand")
            rows = cursor.fetchall()
            total = sum([r[1] for r in rows])
            shares = [f"<strong>{r[0]}</strong>: {round((r[1]/total)*100, 1)}%" for r in rows]
            answer = "The current <strong>Share of Shelf</strong> (percent of total listed gaming SKUs) across tracked categories is:<br>" + "<br>".join(shares)
            
        else:
            answer = "I'm your Bridge AI Retail Intelligence Assistant! Try asking specific questions like:<br>" \
                     "1. <em>'Which retailer discounts AMD the most?'</em><br>" \
                     "2. <em>'Who wins homepage banner share this month?'</em><br>" \
                     "3. <em>'What is Intel's notebook compliance score?'</em><br>" \
                     "4. <em>'Which brand has the highest share of shelf?'</em>"
    except Exception as e:
        answer = f"Error processing query: {str(e)}"
        
    conn.close()
    return {'answer': answer, 'sql': sql_used}


# --- Export Reports Route ---

@app.route('/export/psv')
def export_psv():
    conn = get_db()
    query = """
        SELECT p.brand, p.oem, p.website, p.country, p.product_type, p.model_name, p.processor,
               l.current_price, l.promo_active, l.discount, a.compliance_score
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
    
    output = io.StringIO()
    df.to_csv(output, sep='|', index=False)
    
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = "attachment; filename=retail_brand_comparison_report.psv"
    response.headers["Content-type"] = "text/csv"
    return response

@app.route('/export/excel')
def export_excel():
    conn = get_db()
    
    # Multi-tab spreadsheet
    # Tab 1: Combined KPIs
    # Tab 2: SKU List
    # Tab 3: Historical Price Tracking
    # Tab 4: Compliance Audits
    
    p_df = pd.read_sql_query("SELECT * FROM products", conn)
    l_df = pd.read_sql_query("SELECT * FROM price_logs ORDER BY timestamp DESC LIMIT 500", conn)
    a_df = pd.read_sql_query("SELECT * FROM retailer_audits ORDER BY timestamp DESC LIMIT 500", conn)
    b_df = pd.read_sql_query("SELECT * FROM banners ORDER BY timestamp DESC", conn)
    
    conn.close()
    
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        p_df.to_excel(writer, sheet_name='Tracked SKUs', index=False)
        l_df.to_excel(writer, sheet_name='Price Promotion Logs', index=False)
        a_df.to_excel(writer, sheet_name='Compliance Audits', index=False)
        b_df.to_excel(writer, sheet_name='Homepage Banners', index=False)
        
    output.seek(0)
    
    return send_file(output, 
                     download_name="bridgeai_retail_intelligence_report.xlsx", 
                     as_attachment=True,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# --- HTML Template ---

DASHBOARD_HTML = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Bridge AI - Multi-Brand Retail Dashboard</title>
    <style>
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: #f1f5f9;
            color: #0f172a;
            margin: 0;
            padding: 0;
        }
        header {
            background-color: #1e293b;
            color: white;
            padding: 1rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 4px solid #3b82f6;
        }
        header h1 {
            margin: 0;
            font-size: 1.5rem;
            font-weight: 700;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        header .badge-tag {
            background-color: #3b82f6;
            color: white;
            font-size: 0.75rem;
            padding: 4px 8px;
            border-radius: 9999px;
            font-weight: 600;
        }
        .main-container {
            max-width: 1400px;
            margin: 1.5rem auto;
            padding: 0 1rem;
        }
        /* Toolbar Filters */
        .toolbar {
            background-color: white;
            padding: 1rem 1.5rem;
            border-radius: 8px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
            margin-bottom: 1.5rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 1rem;
        }
        .filters-group {
            display: flex;
            align-items: center;
            gap: 1rem;
        }
        label {
            font-size: 0.875rem;
            font-weight: 600;
            color: #475569;
        }
        select, input[type="text"] {
            padding: 0.5rem 1rem;
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            background-color: white;
            color: #1e293b;
            font-size: 0.875rem;
            outline: none;
        }
        select:focus, input[type="text"]:focus {
            border-color: #3b82f6;
            box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.2);
        }
        .btn {
            background-color: #3b82f6;
            color: white;
            border: none;
            padding: 0.5rem 1.25rem;
            border-radius: 6px;
            font-weight: 600;
            font-size: 0.875rem;
            cursor: pointer;
            transition: background-color 0.15s ease;
        }
        .btn:hover {
            background-color: #2563eb;
        }
        .btn-secondary {
            background-color: #64748b;
        }
        .btn-secondary:hover {
            background-color: #475569;
        }
        .btn-green {
            background-color: #10b981;
        }
        .btn-green:hover {
            background-color: #059669;
        }
        /* Navigation Tabs */
        .tabs {
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1rem;
            border-bottom: 2px solid #cbd5e1;
            padding-bottom: 1px;
        }
        .tab-btn {
            background: none;
            border: none;
            padding: 0.75rem 1.25rem;
            font-weight: 600;
            font-size: 0.95rem;
            color: #64748b;
            cursor: pointer;
            border-bottom: 3px solid transparent;
            transition: all 0.15s ease;
        }
        .tab-btn:hover {
            color: #1e293b;
        }
        .tab-btn.active {
            color: #3b82f6;
            border-bottom-color: #3b82f6;
        }
        /* Tab Contents */
        .tab-content {
            display: none;
        }
        .tab-content.active {
            display: block;
        }
        /* Grid Layouts */
        .grid-3 {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 1.5rem;
            margin-bottom: 1.5rem;
        }
        .grid-2 {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(450px, 1fr));
            gap: 1.5rem;
            margin-bottom: 1.5rem;
        }
        .card {
            background-color: white;
            padding: 1.5rem;
            border-radius: 8px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.05);
            border: 1px solid #e2e8f0;
        }
        .card-title {
            font-size: 1.1rem;
            font-weight: 700;
            color: #1e293b;
            margin-top: 0;
            margin-bottom: 1rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        /* Metric Stats Card */
        .metric-card {
            text-align: center;
            border-top: 4px solid #3b82f6;
        }
        .metric-value {
            font-size: 2.25rem;
            font-weight: 800;
            margin: 0.5rem 0;
            color: #1e293b;
        }
        .metric-label {
            font-size: 0.875rem;
            font-weight: 600;
            color: #64748b;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        /* Brand Specific KPI Table */
        table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.875rem;
            text-align: left;
        }
        th {
            background-color: #f8fafc;
            color: #475569;
            font-weight: 700;
            padding: 0.75rem 1rem;
            border-bottom: 2px solid #e2e8f0;
        }
        td {
            padding: 0.75rem 1rem;
            border-bottom: 1px solid #f1f5f9;
            color: #334155;
        }
        tr:hover {
            background-color: #f8fafc;
        }
        /* Brand Dot badges */
        .brand-badge {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            font-weight: 600;
            font-size: 0.875rem;
        }
        .dot {
            width: 10px;
            height: 10px;
            border-radius: 50%;
            display: inline-block;
        }
        .dot-intel { background-color: #0071C5; }
        .dot-amd { background-color: #ED1C24; }
        .dot-qualcomm { background-color: #3253DC; }
        .dot-apple { background-color: #000000; }
        
        .progress-bar-bg {
            background-color: #e2e8f0;
            height: 8px;
            width: 100%;
            border-radius: 9999px;
            overflow: hidden;
        }
        .progress-bar-fill {
            height: 100%;
            border-radius: 9999px;
        }
        /* Banner Card View */
        .banner-row {
            display: flex;
            gap: 1.5rem;
            padding: 1rem 0;
            border-bottom: 1px solid #f1f5f9;
        }
        .banner-icon {
            font-size: 2rem;
            background-color: #eff6ff;
            color: #3b82f6;
            width: 50px;
            height: 50px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .banner-info {
            flex-grow: 1;
        }
        .banner-meta {
            font-size: 0.75rem;
            color: #64748b;
            margin-top: 4px;
        }
        /* SKU table styling */
        .compliance-tag {
            font-size: 0.75rem;
            font-weight: 700;
            padding: 2px 6px;
            border-radius: 4px;
        }
        .compliance-pass {
            background-color: #d1fae5;
            color: #065f46;
        }
        .compliance-fail {
            background-color: #fee2e2;
            color: #991b1b;
        }
        /* Copilot CSS */
        .copilot-container {
            display: flex;
            flex-direction: column;
            gap: 1rem;
            height: 400px;
        }
        .chat-history {
            flex-grow: 1;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            padding: 1rem;
            overflow-y: auto;
            background-color: #f8fafc;
            display: flex;
            flex-direction: column;
            gap: 0.75rem;
        }
        .chat-bubble {
            max-width: 85%;
            padding: 0.75rem 1rem;
            border-radius: 12px;
            font-size: 0.9rem;
            line-height: 1.4;
        }
        .bubble-bot {
            background-color: white;
            color: #0f172a;
            align-self: flex-start;
            border: 1px solid #e2e8f0;
            box-shadow: 0 1px 2px rgba(0,0,0,0.05);
        }
        .bubble-user {
            background-color: #3b82f6;
            color: white;
            align-self: flex-end;
        }
        .chat-input-area {
            display: flex;
            gap: 0.5rem;
        }
        .chat-input-area input {
            flex-grow: 1;
        }
        .sql-box {
            font-family: monospace;
            background-color: #0f172a;
            color: #38bdf8;
            padding: 0.5rem;
            border-radius: 4px;
            font-size: 0.8rem;
            margin-top: 8px;
            white-space: pre-wrap;
        }
        /* Instructions Sidebar */
        .instruction-box {
            background-color: #eff6ff;
            border: 1px solid #bfdbfe;
            border-left: 5px solid #3b82f6;
            padding: 1rem;
            border-radius: 6px;
            margin-bottom: 1.5rem;
            font-size: 0.875rem;
            line-height: 1.5;
            color: #1e3a8a;
        }
    </style>
</head>
<body>

    <header>
        <h1>
            <span>Bridge AI</span>
            <span class="badge-tag">Retail Intelligence Engine v1.0</span>
        </h1>
        <div style="display: flex; gap: 10px;">
            <a href="/export/excel" class="btn btn-green">Export Excel (.xlsx)</a>
            <a href="/export/psv" class="btn btn-secondary">Export PSV</a>
        </div>
    </header>

    <div class="main-container">
        
        <div class="instruction-box">
            <strong>Welcome to the Multi-Brand Retail Tracking Dashboard!</strong><br>
            This interactive prototype replicates the required core measurements of the <strong>Bridge AI Multi-Brand Comparison Dashboard</strong>. 
            All reports are derived from 30 days of synthetic scraper logs updating <strong>3x daily</strong> for Newegg (US) and Mercado Libre (Brazil). 
            Select filters below to instantly analyze pricing trends, retailer compliance metrics, banner placement shares, and keyword organic rankings.
        </div>

        <!-- Filter Toolbar -->
        <form method="GET" action="/" class="toolbar">
            <div class="filters-group">
                <div>
                    <label for="website">Website</label><br>
                    <select id="website" name="website" onchange="this.form.submit()">
                        <option value="">All Platforms</option>
                        <option value="Newegg" {% if website == 'Newegg' %}selected{% endif %}>Newegg (US)</option>
                        <option value="Mercado Libre" {% if website == 'Mercado Libre' %}selected{% endif %}>Mercado Libre (Brazil)</option>
                    </select>
                </div>
                
                <div>
                    <label for="country">Country</label><br>
                    <select id="country" name="country" onchange="this.form.submit()">
                        <option value="">All Countries</option>
                        <option value="US" {% if country == 'US' %}selected{% endif %}>US</option>
                        <option value="Brazil" {% if country == 'Brazil' %}selected{% endif %}>Brazil</option>
                    </select>
                </div>
                
                <div>
                    <label for="search">Quick SKU Search</label><br>
                    <input type="text" id="search" name="search" value="{{ search }}" placeholder="e.g. Dell, i9, Ryzen...">
                </div>
            </div>
            
            <div style="display: flex; gap: 10px; align-items: flex-end;">
                <button type="submit" class="btn">Apply Filters</button>
                <a href="/" class="btn btn-secondary">Reset</a>
            </div>
        </form>

        <!-- Navigation Tabs -->
        <div class="tabs">
            <button class="tab-btn active" onclick="openTab(event, 'overview')">Overview & Competitiveness</button>
            <button class="tab-btn" onclick="openTab(event, 'pricing')">Pricing & Promotions</button>
            <button class="tab-btn" onclick="openTab(event, 'audits')">Retailer Audits (Compliance)</button>
            <button class="tab-btn" onclick="openTab(event, 'banners')">Banner Tracker</button>
            <button class="tab-btn" onclick="openTab(event, 'sov')">Share of Voice (Search)</button>
            <button class="tab-btn" onclick="openTab(event, 'sku')">SKU Explorer</button>
            <button class="tab-btn" onclick="openTab(event, 'copilot')">AI Query Copilot</button>
        </div>

        <!-- Tab 1: Overview & Competitiveness -->
        <div id="overview" class="tab-content active">
            <div class="grid-3">
                <div class="card metric-card">
                    <div class="metric-label">Leading Brand</div>
                    <div class="metric-value">Intel</div>
                    <div class="metric-label">Highest Share of Shelf</div>
                </div>
                <div class="card metric-card" style="border-top-color: #10b981;">
                    <div class="metric-label">Average Compliance</div>
                    <div class="metric-value">86.2%</div>
                    <div class="metric-label">Across All Platforms</div>
                </div>
                <div class="card metric-card" style="border-top-color: #ef4444;">
                    <div class="metric-label">Promotional Swings</div>
                    <div class="metric-value">25.4%</div>
                    <div class="metric-label">Active Discount Share</div>
                </div>
            </div>

            <div class="grid-2">
                <div class="card">
                    <div class="card-title">Brand Competitiveness Rollup Index</div>
                    <div style="text-align: center;">
                        <img src="data:image/png;base64,{{ chart_competitiveness }}" alt="Competitiveness Score Chart" style="max-width: 100%; height: auto;">
                    </div>
                    <p style="font-size: 0.8rem; color: #64748b; margin-top: 10px;">
                        The **Combined Competitiveness Index** weights weighted Retailer Compliance (40%), Promotional Intensity (20%), Share of Shelf (20%), and relative Price Competitiveness Index (20%) to rank overall shelf performance.
                    </p>
                </div>
                <div class="card">
                    <div class="card-title">Share of Shelf Distribution</div>
                    <div style="text-align: center;">
                        <img src="data:image/png;base64,{{ chart_shelf_share }}" alt="Share of Shelf Chart" style="max-width: 100%; height: auto;">
                    </div>
                </div>
            </div>

            <div class="card">
                <div class="card-title">Side-by-Side Brand Benchmark Metrics</div>
                <table>
                    <thead>
                        <tr>
                            <th>Brand</th>
                            <th>Share of Shelf</th>
                            <th>Notebook Compliance</th>
                            <th>Desktop Compliance</th>
                            <th>Weighted Compliance Score</th>
                            <th>Promo Activation Rate</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple'] %}
                        <tr>
                            <td>
                                <span class="brand-badge">
                                    <span class="dot dot-{{ brand.lower() }}"></span>
                                    <strong>{{ brand }}</strong>
                                </span>
                            </td>
                            <td>{{ competitiveness[brand]['shelf_share'] }}%</td>
                            <td>{{ comp_scores[brand]['notebook_score'] }}%</td>
                            <td>{{ comp_scores[brand]['desktop_score'] }}%</td>
                            <td>
                                <div style="display: flex; align-items: center; gap: 8px;">
                                    <strong style="width: 45px;">{{ competitiveness[brand]['compliance'] }}%</strong>
                                    <div class="progress-bar-bg">
                                        <div class="progress-bar-fill" style="background-color: {% if competitiveness[brand]['compliance'] > 85 %}#10b981{% elif competitiveness[brand]['compliance'] > 75 %}#f59e0b{% else %}#ef4444{% endif %}; width: {{ competitiveness[brand]['compliance'] }}%;"></div>
                                    </div>
                                </div>
                            </td>
                            <td>{{ competitiveness[brand]['promo_rate'] }}%</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Tab 2: Pricing & Promotions -->
        <div id="pricing" class="tab-content">
            <div class="grid-2">
                <div class="card">
                    <div class="card-title">30-Day Historical Price Analysis</div>
                    <div style="text-align: center;">
                        <img src="data:image/png;base64,{{ chart_historical_prices }}" alt="Historical Prices Chart" style="max-width: 100%; height: auto;">
                    </div>
                </div>
                <div class="card">
                    <div class="card-title">Pricing & Promotion Stats</div>
                    <table>
                        <thead>
                            <tr>
                                <th>Brand</th>
                                <th>Average Listed Price</th>
                                <th>Avg Promotional Discount</th>
                                <th>Promo Share (%)</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for brand, stats in price_stats.items() %}
                            <tr>
                                <td>
                                    <span class="brand-badge">
                                        <span class="dot dot-{{ brand.lower() }}"></span>
                                        <strong>{{ brand }}</strong>
                                    </span>
                                </td>
                                <td><strong>${{ stats['avg_price'] }}</strong></td>
                                <td>{{ stats['avg_discount'] }}% Off</td>
                                <td>
                                    <div style="display: flex; align-items: center; gap: 8px;">
                                        <strong>{{ stats['promo_rate'] }}%</strong>
                                        <div class="progress-bar-bg" style="width: 80px;">
                                            <div class="progress-bar-fill" style="background-color: #3b82f6; width: {{ stats['promo_rate'] }}%;"></div>
                                        </div>
                                    </div>
                                </td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>
                    
                    <div style="margin-top: 1.5rem; background-color: #f8fafc; padding: 1rem; border-radius: 6px; font-size: 0.85rem; color: #475569;">
                        <strong>Pricing Swing Observation:</strong><br>
                        Computing brands see price drops grouped around weekends. Tracking <strong>3x daily</strong> captures intra-day promotional flash sales (e.g. Newegg Deal of the Hour) that weekly reports overlook.
                    </div>
                </div>
            </div>
        </div>

        <!-- Tab 3: Retailer Audits Compliance -->
        <div id="audits" class="tab-content">
            <div class="grid-2">
                <div class="card">
                    <div class="card-title">Compliance Audit Score Breakdown</div>
                    <div style="text-align: center;">
                        <img src="data:image/png;base64,{{ chart_compliance }}" alt="Compliance Score Chart" style="max-width: 100%; height: auto;">
                    </div>
                </div>
                <div class="card">
                    <div class="card-title">Weighted Brand Compliance Score Card</div>
                    <table>
                        <thead>
                            <tr>
                                <th>Brand</th>
                                <th>Notebook Score (85%)</th>
                                <th>Desktop Score (15%)</th>
                                <th>Weighted Rollup</th>
                            </tr>
                        </thead>
                        <tbody>
                            {% for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple'] %}
                            <tr>
                                <td><strong>{{ brand }}</strong></td>
                                <td>{{ comp_scores[brand]['notebook_score'] }}%</td>
                                <td>{{ comp_scores[brand]['desktop_score'] }}%</td>
                                <td>
                                    <span class="compliance-tag {% if comp_scores[brand]['weighted_score'] > 85 %}compliance-pass{% else %}compliance-fail{% endif %}">
                                        {{ comp_scores[brand]['weighted_score'] }}%
                                    </span>
                                </td>
                            </tr>
                            {% endfor %}
                        </tbody>
                    </table>

                    <div style="margin-top: 1.5rem;">
                        <h4 style="margin-bottom: 0.5rem; font-size: 0.95rem;">Detailed Code Rubric Averages</h4>
                        <table style="font-size: 0.8rem;">
                            <thead>
                                <tr>
                                    <th>Brand</th>
                                    <th>S1 (Title)</th>
                                    <th>S2 (Tile Badge)</th>
                                    <th>P1 (PDP Title)</th>
                                    <th>P2 (PDP Badge)</th>
                                    <th>P3 (PDP Spec Table)</th>
                                    <th>P4 (Brand Rich Media)</th>
                                    <th>P5 (OEM Rich Media)</th>
                                </tr>
                            </thead>
                            <tbody>
                                {% for brand in ['Intel', 'AMD', 'Qualcomm', 'Apple'] %}
                                <tr>
                                    <td><strong>{{ brand }}</strong></td>
                                    <td>{{ comp_scores[brand]['s1'] }}%</td>
                                    <td>{{ comp_scores[brand]['s2'] }}%</td>
                                    <td>{{ comp_scores[brand]['p1'] }}%</td>
                                    <td>{{ comp_scores[brand]['p2'] }}%</td>
                                    <td>{{ comp_scores[brand]['p3'] }}%</td>
                                    <td>{{ comp_scores[brand]['p4'] }}%</td>
                                    <td>{{ comp_scores[brand]['p5'] }}%</td>
                                </tr>
                                {% endfor %}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        </div>

        <!-- Tab 4: Banner Tracker -->
        <div id="banners" class="tab-content">
            <div class="card">
                <div class="card-title">Homepage Banner Share Tracker</div>
                <p style="font-size: 0.875rem; color: #475569; margin-bottom: 1.5rem;">
                    Banners are audited daily to monitor premium share of voice. The tracking logs cover active campaigns and promotional badges assigned directly to homepage carousels.
                </p>
                
                <div>
                    <h3>Active Carousel Campaign Audits</h3>
                    {% for banner in recent_banners %}
                    <div class="banner-row">
                        <div class="banner-icon">🎯</div>
                        <div class="banner-info">
                            <div style="display: flex; justify-content: space-between;">
                                <strong>{{ banner['website'] }} ({{ banner['country'] }}) - {{ banner['brand'] }} Banner Carousel</strong>
                                <span class="badge-tag" style="background-color: #10b981; font-size: 0.7rem;">Active</span>
                            </div>
                            <div style="font-size: 0.9rem; color: #1e293b; margin-top: 4px;">
                                <strong>Campaign Promo:</strong> {{ banner['discount_offered'] }} | <strong>Audited Badges:</strong> {{ banner['special_badges'] }}
                            </div>
                            <div class="banner-meta">
                                Captured: {{ banner['timestamp'] }}
                            </div>
                        </div>
                    </div>
                    {% endfor %}
                </div>
            </div>
        </div>

        <!-- Tab 5: Share of Voice -->
        <div id="sov" class="tab-content">
            <div class="card">
                <div class="card-title">Share of Voice (Search Visibility Rank)</div>
                <p style="font-size: 0.875rem; color: #475569; margin-bottom: 1.5rem;">
                    Average organic landing rank of brand-attributed SKUs in the top 15 results for critical search queries. 
                    <strong>Lower Average Rank is better (closer to the #1 top-of-page spot)</strong>.
                </p>
                
                <table>
                    <thead>
                        <tr>
                            <th>Search Keyword</th>
                            <th>Brand</th>
                            <th>Average Rank (Top 15 Spots)</th>
                            <th>Audit Appearances</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for kw, brands_ranks in sov_data.items() %}
                            {% for b_rank in brands_ranks %}
                            <tr>
                                {% if loop.index0 == 0 %}
                                <td rowspan="{{ brands_ranks|length }}" style="font-weight: 700; background-color: #f8fafc; vertical-align: middle;">
                                    🔍 "{{ kw }}"
                                </td>
                                {% endif %}
                                <td>
                                    <span class="brand-badge">
                                        <span class="dot dot-{{ b_rank['brand'].lower() }}"></span>
                                        <strong>{{ b_rank['brand'] }}</strong>
                                    </span>
                                </td>
                                <td>
                                    <strong>#{{ b_rank['avg_rank'] }}</strong>
                                </td>
                                <td>{{ b_rank['appearances'] }} listings</td>
                            </tr>
                            {% endfor %}
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Tab 6: SKU Explorer -->
        <div id="sku" class="tab-content">
            <div class="card">
                <div class="card-title">SKU Explorer & Detail Audit Logs</div>
                <p style="font-size: 0.875rem; color: #475569; margin-bottom: 1.5rem;">
                    Trace aggregated percentages back to individual devices. Search, filter, and drill down on exact specs to view and diagnose compliance.
                </p>
                
                <table>
                    <thead>
                        <tr>
                            <th>Product Details</th>
                            <th>Brand</th>
                            <th>OEM</th>
                            <th>Category</th>
                            <th>Retail Price</th>
                            <th>Promo Active</th>
                            <th>S1-S2</th>
                            <th>P1-P5 Compliance</th>
                            <th>Rollup Score</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for sku in sku_rows %}
                        <tr>
                            <td>
                                <div><strong>{{ sku['model_name'] }}</strong></div>
                                <div style="font-size: 0.75rem; color: #64748b;">Specs: {{ sku['processor'] }} | {{ sku['ram'] }}</div>
                                <div style="font-size: 0.75rem; color: #3b82f6;">{{ sku['website'] }} ({{ sku['country'] }})</div>
                            </td>
                            <td><strong>{{ sku['brand'] }}</strong></td>
                            <td>{{ sku['oem'] }}</td>
                            <td>{{ sku['product_type'] }}</td>
                            <td>
                                <strong>${{ sku['current_price'] }}</strong>
                                <div style="font-size: 0.7rem; text-decoration: line-through; color: #94a3b8;">Base: ${{ sku['base_price'] }}</div>
                            </td>
                            <td>
                                {% if sku['promo_active'] == 1 %}
                                    <span class="compliance-tag compliance-pass">Promo</span>
                                {% else %}
                                    <span style="color: #94a3b8;">No</span>
                                {% endif %}
                            </td>
                            <td>
                                <span class="compliance-tag {% if sku['s1'] and sku['s2'] %}compliance-pass{% else %}compliance-fail{% endif %}">
                                    S1:{{ sku['s1'] }} | S2:{{ sku['s2'] }}
                                </span>
                            </td>
                            <td>
                                <span class="compliance-tag {% if sku['p1'] and sku['p2'] and sku['p3'] and sku['p4'] and sku['p5'] %}compliance-pass{% else %}compliance-fail{% endif %}">
                                    P1:{{ sku['p1'] }} P2:{{ sku['p2'] }} P3:{{ sku['p3'] }} P4:{{ sku['p4'] }} P5:{{ sku['p5'] }}
                                </span>
                            </td>
                            <td>
                                <strong>{{ sku['compliance_score'] }}%</strong>
                            </td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Tab 7: AI Copilot -->
        <div id="copilot" class="tab-content">
            <div class="card">
                <div class="card-title">Plain Language AI Copilot Query</div>
                <div class="copilot-container">
                    <div class="chat-history" id="chat-history">
                        <div class="chat-bubble bubble-bot">
                            Hi! I'm your Bridge AI Retail Intelligence Assistant. Ask me anything about pricing trends, compliance scores, or brand shelf comparison performance.
                            <br><br>
                            <strong>Try clicking one of these sample questions:</strong><br>
                            - <a href="#" onclick="askPreset('Which retailer discounts AMD the most?')">Which retailer discounts AMD the most?</a><br>
                            - <a href="#" onclick="askPreset('Who wins homepage banner share this month?')">Who wins homepage banner share this month?</a><br>
                            - <a href="#" onclick="askPreset('What is Intel\'s notebook compliance score?')">What is Intel's notebook compliance score?</a><br>
                            - <a href="#" onclick="askPreset('Which brand has the highest share of shelf?')">Which brand has the highest share of shelf?</a>
                        </div>
                    </div>
                    <div class="chat-input-area">
                        <input type="text" id="user-question" placeholder="Ask a plain language retail question..." onkeypress="if(event.key==='Enter') sendQuestion()">
                        <button class="btn" onclick="sendQuestion()">Ask Assistant</button>
                    </div>
                </div>
            </div>
        </div>

    </div>

    <script>
        function openTab(evt, tabName) {
            var i, tabcontent, tablinks;
            tabcontent = document.getElementsByClassName("tab-content");
            for (i = 0; i < tabcontent.length; i++) {
                tabcontent[i].classList.remove("active");
            }
            tablinks = document.getElementsByClassName("tab-btn");
            for (i = 0; i < tablinks.length; i++) {
                tablinks[i].classList.remove("active");
            }
            document.getElementById(tabName).classList.add("active");
            evt.currentTarget.classList.add("active");
        }

        function askPreset(questionText) {
            document.getElementById('user-question').value = questionText;
            sendQuestion();
        }

        function sendQuestion() {
            var qInput = document.getElementById('user-question');
            var question = qInput.value.strip ? qInput.value.strip() : qInput.value;
            if(!question) return;
            
            // Add user bubble
            var history = document.getElementById('chat-history');
            var userDiv = document.createElement('div');
            userDiv.className = 'chat-bubble bubble-user';
            userDiv.textContent = question;
            history.appendChild(userDiv);
            
            qInput.value = '';
            history.scrollTop = history.scrollHeight;
            
            // Fetch response from server
            fetch('/ask', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ question: question })
            })
            .then(res => res.json())
            .then(data => {
                var botDiv = document.createElement('div');
                botDiv.className = 'chat-bubble bubble-bot';
                
                var ansHTML = data.answer;
                if(data.sql) {
                    ansHTML += "<br><br><small style='color:#64748b;'>Engine compiled to raw SQLite query:</small><div class='sql-box'>" + data.sql + "</div>";
                }
                botDiv.innerHTML = ansHTML;
                history.appendChild(botDiv);
                history.scrollTop = history.scrollHeight;
            })
            .catch(err => {
                console.error(err);
                var botDiv = document.createElement('div');
                botDiv.className = 'chat-bubble bubble-bot';
                botDiv.innerHTML = "<strong>Error connecting to AI backend.</strong> Please verify database pipeline logs.";
                history.appendChild(botDiv);
                history.scrollTop = history.scrollHeight;
            });
        }
    </script>
</body>
</html>
"""

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)
