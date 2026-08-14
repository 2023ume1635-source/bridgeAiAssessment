import os
import io
import base64
import sqlite3
import pandas as pd
from datetime import datetime

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

import database
import analyzer

BRAND_COLORS = {
    'Intel': '#0071C5',
    'AMD': '#ED1C24',
    'Qualcomm': '#3253DC',
    'Apple': '#000000',
}

def fig_to_base64_src(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format='png', bbox_inches='tight', dpi=100)
    buf.seek(0)
    b64_str = base64.b64encode(buf.getvalue()).decode('utf-8')
    plt.close(fig)
    return f"data:image/png;base64,{b64_str}"



def make_shelf_share_chart():
    shares = analyzer.calculate_share_of_shelf()
    brands = [b for b in shares.keys() if shares[b]['count'] > 0]
    counts = [shares[b]['count'] for b in brands]
    colors = [BRAND_COLORS.get(b, '#888888') for b in brands]
    
    if not counts:
        fig, ax = plt.subplots(figsize=(4, 4))
        ax.text(0.5, 0.5, "No Shelf Data", ha='center', va='center')
        return fig_to_base64_src(fig)
        
    fig, ax = plt.subplots(figsize=(4.5, 4))
    ax.pie(counts, labels=brands, colors=colors, autopct='%1.1f%%', startangle=140,
           wedgeprops={'edgecolor': 'white', 'linewidth': 1.5})
    ax.axis('equal')
    ax.set_title('Share of Shelf (%)', fontweight='bold', fontsize=12, pad=15)
    plt.tight_layout()
    return fig_to_base64_src(fig)

def make_compliance_bar_chart():
    compliance = analyzer.calculate_weighted_compliance()
    brands = list(compliance.keys())
    scores = [compliance[b]['weighted_score'] for b in brands]
    colors = [BRAND_COLORS.get(b, '#888888') for b in brands]
    
    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    bars = ax.bar(brands, scores, color=colors, edgecolor='black', width=0.45, linewidth=0.7)
    ax.set_ylim(0, 110)
    ax.set_ylabel('Compliance Score (%)', fontweight='bold', fontsize=10)
    ax.set_title('Weighted Brand Compliance Score', fontweight='bold', fontsize=12, pad=15)
    
    for bar in bars:
        height = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2., height + 2, f'{height}%',
                ha='center', va='bottom', fontsize=9, fontweight='bold')
                
    plt.tight_layout()
    return fig_to_base64_src(fig)

def make_price_history_chart():
    conn = database.get_connection()
    query = """
        SELECT p.brand, strftime('%Y-%m-%d', l.timestamp) as date_val, AVG(l.current_price) as avg_price
        FROM price_logs l
        JOIN products p ON l.product_id = p.id
        GROUP BY p.brand, date_val
        ORDER BY date_val ASC
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    
    fig, ax = plt.subplots(figsize=(7, 3.8))
    
    if df.empty:
        ax.text(0.5, 0.5, "No Pricing History", ha='center', va='center')
    else:
        for brand in df['brand'].unique():
            brand_df = df[df['brand'] == brand]
            # Convert date elements
            brand_df = brand_df.copy()
            brand_df['date_val'] = pd.to_datetime(brand_df['date_val'])
            ax.plot(brand_df['date_val'], brand_df['avg_price'], label=brand,
                    color=BRAND_COLORS.get(brand, '#888888'), linewidth=2.5, marker='o', markersize=4)
                    
        ax.set_title('30-Day Average Price Trend', fontweight='bold', fontsize=12, pad=15)
        ax.set_ylabel('Average Price ($)', fontweight='bold', fontsize=10)
        ax.legend(frameon=True, facecolor='white', framealpha=0.9)
        plt.xticks(rotation=30)
        
    plt.tight_layout()
    return fig_to_base64_src(fig)


def build_dashboard(output_file="index.html"):
    print(f"[Builder] Gathering database metrics to compile: {output_file}")
    
    shares = analyzer.calculate_share_of_shelf()
    compliance = analyzer.calculate_weighted_compliance()
    pricing = analyzer.calculate_pricing_stats()
    
    conn = database.get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.brand, p.oem, p.website, p.country, p.product_type, p.model_name, p.processor, p.base_price,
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
        GROUP BY p.id
        ORDER BY p.brand ASC, p.model_name ASC
    """)
    sku_rows = cursor.fetchall()
    
    
    cursor.execute("SELECT website, country, brand, discount_offered, special_badges, timestamp FROM banners ORDER BY timestamp DESC LIMIT 6")
    banners_rows = cursor.fetchall()
    
    cursor.execute("""
        SELECT keyword, brand, AVG(rank) as avg_rank, COUNT(*) as appearances
        FROM share_of_voice
        GROUP BY keyword, brand
        ORDER BY keyword, avg_rank ASC
    """)
    sov_rows = cursor.fetchall()
    conn.close()
    
    pie_shelf = make_shelf_share_chart()
    bar_comp = make_compliance_bar_chart()
    line_price = make_price_history_chart()
    
    import json
    skus_json_list = []
    for r in sku_rows:
        skus_json_list.append({
            'brand': r['brand'],
            'oem': r['oem'],
            'website': r['website'],
            'country': r['country'],
            'type': r['product_type'],
            'model': r['model_name'],
            'spec': r['processor'],
            'base_price': r['base_price'],
            'scraped_price': r['current_price'] or r['base_price'],
            'promo': "Yes" if r['promo_active'] == 1 else "No",
            's1': r['s1'] or 0,
            's2': r['s2'] or 0,
            'p1': r['p1'] or 0,
            'p2': r['p2'] or 0,
            'p3': r['p3'] or 0,
            'p4': r['p4'] or 0,
            'p5': r['p5'] or 0,
            'score': r['compliance_score'] or 0.0
        })
    skus_js = json.dumps(skus_json_list)

    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Bridge AI - Retail Compliance Dashboard</title>
    <style>
        body {{
            font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
            background-color: #f8fafc;
            color: #0f172a;
            margin: 0;
            padding: 0;
        }}
        header {{
            background-color: #1e293b;
            color: white;
            padding: 1.25rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 4px solid #2563eb;
        }}
        header h1 {{
            margin: 0;
            font-size: 1.4rem;
            font-weight: 700;
            letter-spacing: -0.02em;
        }}
        .header-sub {{
            background-color: #2563eb;
            color: white;
            font-size: 0.75rem;
            padding: 4px 10px;
            border-radius: 9999px;
            font-weight: 600;
            margin-left: 10px;
        }}
        .main {{
            max-width: 1400px;
            margin: 2rem auto;
            padding: 0 1.5rem;
        }}
        .hero {{
            background-color: #eff6ff;
            border-left: 5px solid #2563eb;
            border-radius: 8px;
            padding: 1.25rem;
            margin-bottom: 2rem;
            font-size: 0.9rem;
            line-height: 1.5;
            color: #1e3a8a;
        }}
        /* Tab Navigation */
        .tabs {{
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1.5rem;
            border-bottom: 2px solid #e2e8f0;
        }}
        .tab-btn {{
            background: none;
            border: none;
            padding: 0.75rem 1.25rem;
            font-weight: 600;
            font-size: 0.95rem;
            color: #64748b;
            cursor: pointer;
            border-bottom: 3px solid transparent;
            transition: all 0.15s ease;
        }}
        .tab-btn:hover {{
            color: #1e293b;
        }}
        .tab-btn.active {{
            color: #2563eb;
            border-bottom-color: #2563eb;
        }}
        .tab-content {{
            display: none;
        }}
        .tab-content.active {{
            display: block;
        }}
        /* Grids & Cards */
        .grid-3 {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2rem;
        }}
        .grid-2 {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(450px, 1fr));
            gap: 1.5rem;
            margin-bottom: 2rem;
        }}
        .card {{
            background-color: white;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 1.5rem;
            box-shadow: 0 1px 3px rgba(0,0,0,0.02);
        }}
        .card-title {{
            font-size: 1.1rem;
            font-weight: 700;
            color: #1e293b;
            margin-top: 0;
            margin-bottom: 1.25rem;
            border-bottom: 1px solid #f1f5f9;
            padding-bottom: 0.5rem;
        }}
        /* Brand Table Details */
        table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.875rem;
            text-align: left;
        }}
        th {{
            background-color: #f8fafc;
            color: #475569;
            font-weight: 700;
            padding: 0.75rem 1rem;
            border-bottom: 2px solid #e2e8f0;
        }}
        td {{
            padding: 0.75rem 1rem;
            border-bottom: 1px solid #f1f5f9;
            color: #334155;
        }}
        tr:hover {{
            background-color: #f8fafc;
        }}
        /* Badges & progress bars */
        .brand-pill {{
            display: inline-flex;
            align-items: center;
            gap: 6px;
            font-weight: 700;
        }}
        .dot {{
            width: 10px;
            height: 10px;
            border-radius: 50%;
            display: inline-block;
        }}
        .dot-intel {{ background-color: #0071C5; }}
        .dot-amd {{ background-color: #ED1C24; }}
        .dot-qualcomm {{ background-color: #3253DC; }}
        .dot-apple {{ background-color: #000000; }}
        
        .progress-container {{
            background-color: #e2e8f0;
            height: 8px;
            width: 120px;
            border-radius: 10px;
            overflow: hidden;
            display: inline-block;
            vertical-align: middle;
            margin-left: 8px;
        }}
        .progress-fill {{
            height: 100%;
            border-radius: 10px;
        }}
        .score-tag {{
            font-weight: 700;
            font-size: 0.75rem;
            padding: 3px 6px;
            border-radius: 4px;
        }}
        .score-pass {{ background-color: #d1fae5; color: #065f46; }}
        .score-fail {{ background-color: #fee2e2; color: #991b1b; }}
        
        /* Interactive SKU Filter Toolbar */
        .search-toolbar {{
            background-color: white;
            border: 1px solid #e2e8f0;
            border-radius: 8px;
            padding: 1rem;
            margin-bottom: 1.5rem;
            display: flex;
            gap: 1rem;
            flex-wrap: wrap;
            align-items: center;
        }}
        .search-input {{
            padding: 0.5rem 1rem;
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            font-size: 0.875rem;
            width: 250px;
            outline: none;
        }}
        .search-select {{
            padding: 0.5rem 1rem;
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            font-size: 0.875rem;
            background-color: white;
            outline: none;
        }}
        .img-container {{
            text-align: center;
            margin: 1rem 0;
        }}
        .img-container img {{
            max-width: 100%;
            height: auto;
        }}
    </style>
</head>
<body>

    <header>
        <h1>
            <span>Bridge AI Retail Intelligence</span>
            <span class="header-sub">Layman Zero-Dependency Dashboard</span>
        </h1>
        <div style="font-size: 0.85rem; color: #cbd5e1;">Compiled: {datetime.now().strftime("%Y-%m-%d %H:%M")}</div>
    </header>

    <div class="main">
        <div class="tabs">
            <button class="tab-btn active" onclick="switchTab('overview')">Overview Benchmark</button>
            <button class="tab-btn" onclick="switchTab('pricing')">Prices & Promotions</button>
            <button class="tab-btn" onclick="switchTab('audits')">Retailer Compliance Audits</button>
            <button class="tab-btn" onclick="switchTab('banners')">Banners & Organic Rankings</button>
            <button class="tab-btn" onclick="switchTab('sku')">Interactive SKU Explorer</button>
        </div>

        <!-- Tab 1: Overview -->
        <div id="overview" class="tab-content active">
            <div class="grid-2">
                <div class="card">
                    <div class="card-title">Share of Shelf Distribution</div>
                    <div class="img-container">
                        <img src="{pie_shelf}" alt="Shelf Share Pie Chart">
                    </div>
                </div>
                <div class="card">
                    <div class="card-title">Side-by-Side Brand Benchmark Summary</div>
                    <table>
                        <thead>
                            <tr>
                                <th>Brand</th>
                                <th>Share of Shelf (%)</th>
                                <th>Avg Store Price</th>
                                <th>Weighted Compliance</th>
                            </tr>
                        </thead>
                        <tbody>
                            {"".join([f"""
                            <tr>
                                <td>
                                    <span class="brand-pill">
                                        <span class="dot dot-{b.lower()}"></span>
                                        {b}
                                    </span>
                                </td>
                                <td><strong>{shares[b]['percentage']}%</strong> ({shares[b]['count']} SKUs)</td>
                                <td><strong>${pricing[b]['avg_price']}</strong></td>
                                <td>
                                    <strong>{compliance[b]['weighted_score']}%</strong>
                                    <div class="progress-container">
                                        <div class="progress-fill" style="background-color: {'#10b981' if compliance[b]['weighted_score'] > 80 else '#f59e0b'}; width: {compliance[b]['weighted_score']}%"></div>
                                    </div>
                                </td>
                            </tr>
                            """ for b in ['Intel', 'AMD', 'Qualcomm', 'Apple'] if b in shares])}
                        </tbody>
                    </table>
                </div>
            </div>

            <div class="card">
                <div class="card-title">Weighted Compliance Breakdown</div>
                <div class="img-container">
                    <img src="{bar_comp}" alt="Compliance Audit Score Chart" style="max-width:650px;">
                </div>
            </div>
        </div>

        <!-- Tab 2: Pricing -->
        <div id="pricing" class="tab-content">
            <div class="grid-2">
                <div class="card">
                    <div class="card-title">Historical Price Trajectory</div>
                    <div class="img-container">
                        <img src="{line_price}" alt="Price line history chart">
                    </div>
                </div>
                <div class="card">
                    <div class="card-title">Pricing Performance Metrics</div>
                    <table>
                        <thead>
                            <tr>
                                <th>Brand Name</th>
                                <th>Average Retail Price</th>
                                <th>Promo Activation Rate</th>
                                <th>Avg Price Cut Depth</th>
                            </tr>
                        </thead>
                        <tbody>
                            {"".join([f"""
                            <tr>
                                <td><strong>{b}</strong></td>
                                <td>${pricing[b]['avg_price']}</td>
                                <td>{pricing[b]['promo_rate']}%</td>
                                <td>{pricing[b]['avg_discount']}% off</td>
                            </tr>
                            """ for b in ['Intel', 'AMD', 'Qualcomm', 'Apple']])}
                        </tbody>
                    </table>
                    <div style="margin-top:1.5rem; font-size:0.85rem; color:#475569; line-height:1.4; background-color:#f1f5f9; padding:1rem; border-radius:6px;">
                        <strong>About intra-day price tracking:</strong><br>
                        By polling prices <strong>3 times daily</strong> (instead of weekly or monthly), the crawler logs fast "weekend drop" promotions or "deal of the day" discounts which we display in the historical trend.
                    </div>
                </div>
            </div>
        </div>

        <!-- Tab 3: Compliance Audits -->
        <div id="audits" class="tab-content">
            <div class="card">
                <div class="card-title">Detailed Rubric Compliance Breakdown</div>
                <p style="font-size:0.875rem; color:#64748b;">This grid shows the compliance pass rate (from 0% to 100%) for each individual section of the audit guidelines (S1, S2, P1 to P5).</p>
                <table>
                    <thead>
                        <tr>
                            <th>Brand Name</th>
                            <th>Notebook Score</th>
                            <th>Desktop Score</th>
                            <th>S1 (Title Match)</th>
                            <th>S2 (Search Tile Logo)</th>
                            <th>P1 (Page Title Match)</th>
                            <th>P2 (PDP Badge)</th>
                            <th>P3 (Specs Mention)</th>
                            <th>P4 (Brand Rich Media)</th>
                            <th>P5 (OEM Rich Media)</th>
                        </tr>
                    </thead>
                    <tbody>
                        {"".join([f"""
                        <tr>
                            <td><strong>{b}</strong></td>
                            <td>{compliance[b]['notebook_score']}%</td>
                            <td>{compliance[b]['desktop_score']}%</td>
                            <td>{compliance[b]['s1']}%</td>
                            <td>{compliance[b]['s2']}%</td>
                            <td>{compliance[b]['p1']}%</td>
                            <td>{compliance[b]['p2']}%</td>
                            <td>{compliance[b]['p3']}%</td>
                            <td>{compliance[b]['p4']}%</td>
                            <td>{compliance[b]['p5']}%</td>
                        </tr>
                        """ for b in ['Intel', 'AMD', 'Qualcomm', 'Apple']])}
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Tab 4: Banners & SEO -->
        <div id="banners" class="tab-content">
            <div class="grid-2">
                <div class="card">
                    <div class="card-title">Homepage Banner Carousel Tracker</div>
                    <table>
                        <thead>
                            <tr>
                                <th>Platform</th>
                                <th>Brand on Banner</th>
                                <th>Ad Details & Special Offers</th>
                                <th>Captured Timestamp</th>
                            </tr>
                        </thead>
                        <tbody>
                            {"".join([f"""
                            <tr>
                                <td>{b_r['website']} ({b_r['country']})</td>
                                <td><strong>{b_r['brand']}</strong></td>
                                <td>{b_r['discount_offered']} | <em>{b_r['special_badges']}</em></td>
                                <td>{b_r['timestamp']}</td>
                            </tr>
                            """ for b_r in banners_rows])}
                        </tbody>
                    </table>
                </div>
                <div class="card">
                    <div class="card-title">Organic Keyword Search Rankings (Share of Voice)</div>
                    <p style="font-size:0.8rem; color:#64748b;">Average organic placement (rank 1 to 15) for crucial keywords. Lower rank means the brand is placed closer to the absolute top spot!</p>
                    <table>
                        <thead>
                            <tr>
                                <th>Search Keyword</th>
                                <th>Brand</th>
                                <th>Average Organic Rank</th>
                                <th>Listings Caught</th>
                            </tr>
                        </thead>
                        <tbody>
                            {"".join([f"""
                            <tr>
                                <td>🔍 "{s_r['keyword']}"</td>
                                <td><strong>{s_r['brand']}</strong></td>
                                <td><strong>#{round(s_r['avg_rank'], 1)}</strong></td>
                                <td>{s_r['appearances']} products</td>
                            </tr>
                            """ for s_r in sov_rows])}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>

        <!-- Tab 5: SKU Explorer -->
        <div id="sku" class="tab-content">
            <div class="card">
                <div class="card-title">Interactive SKU Detail Explorer</div>
                
                <!-- Client Side search form -->
                <div class="search-toolbar">
                    <input type="text" id="sku-search-input" class="search-input" placeholder="Type keyword (e.g. Lenovo, i9, Ryzen)..." onkeyup="filterSKUs()">
                    
                    <select id="sku-brand-select" class="search-select" onchange="filterSKUs()">
                        <option value="">All Brands</option>
                        <option value="Intel">Intel</option>
                        <option value="AMD">AMD</option>
                        <option value="Qualcomm">Qualcomm</option>
                        <option value="Apple">Apple</option>
                    </select>

                    <select id="sku-platform-select" class="search-select" onchange="filterSKUs()">
                        <option value="">All Platforms</option>
                        <option value="Newegg">Newegg (US)</option>
                        <option value="Mercado Libre">Mercado Libre (Brazil)</option>
                    </select>
                    
                    <div style="font-size: 0.85rem; color: #64748b; font-weight:600;" id="sku-count-text">
                        Showing all products
                    </div>
                </div>

                <!-- Products Table -->
                <table id="sku-table">
                    <thead>
                        <tr>
                            <th>Product Model Description</th>
                            <th>Brand</th>
                            <th>OEM</th>
                            <th>Platform</th>
                            <th>Retail Price</th>
                            <th>Promo Active</th>
                            <th>S1-S2 Score</th>
                            <th>P1-P5 Score</th>
                            <th>Compliance</th>
                        </tr>
                    </thead>
                    <tbody id="sku-table-body">
                        <!-- Filled by JavaScript -->
                    </tbody>
                </table>
            </div>
        </div>

    </div>

    <!-- Embedded Javascript logic for tab transitions and search filtering -->
    <script>
        // Compiled Database records loaded as a local JSON array
        const rawProducts = {skus_js};

        function switchTab(tabId) {{
            const contents = document.getElementsByClassName('tab-content');
            for (let i = 0; i < contents.length; i++) {{
                contents[i].classList.remove('active');
            }}
            const buttons = document.getElementsByClassName('tab-btn');
            for (let i = 0; i < buttons.length; i++) {{
                buttons[i].classList.remove('active');
            }}
            document.getElementById(tabId).classList.add('active');
            event.currentTarget.classList.add('active');
        }}

        function buildSKUTable(items) {{
            const tbody = document.getElementById('sku-table-body');
            tbody.innerHTML = '';
            
            items.forEach(item => {{
                const tr = document.createElement('tr');
                
                const scoreClass = item.score >= 80 ? 'score-pass' : 'score-fail';
                const promoText = item.promo === "Yes" ? '<span class="score-tag score-pass">PROMO</span>' : '<span style="color:#94a3b8;">Regular</span>';
                
                tr.innerHTML = `
                    <td>
                        <div style="font-weight:700;">${{item.model}}</div>
                        <div style="font-size:0.75rem; color:#64748b;">CPU Line: ${{item.spec}}</div>
                    </td>
                    <td><strong>${{item.brand}}</strong></td>
                    <td>${{item.oem}}</td>
                    <td>${{item.website}} (${{item.country}})</td>
                    <td>
                        <strong>$${{item.scraped_price}}</strong>
                        <div style="font-size:0.7rem; text-decoration:line-through; color:#94a3b8;">Base: $${{item.base_price}}</div>
                    </td>
                    <td>${{promoText}}</td>
                    <td>S1: ${{item.s1}} | S2: ${{item.s2}}</td>
                    <td>P1: ${{item.p1}} P2: ${{item.p2}} P3: ${{item.p3}} P4: ${{item.p4}} P5: ${{item.p5}}</td>
                    <td>
                        <span class="score-tag ${{scoreClass}}">${{item.score}}%</span>
                    </td>
                `;
                tbody.appendChild(tr);
            }});
            
            document.getElementById('sku-count-text').textContent = `Showing ${{items.length}} matching products`;
        }}

        function filterSKUs() {{
            const searchText = document.getElementById('sku-search-input').value.toLowerCase();
            const brandVal = document.getElementById('sku-brand-select').value;
            const platformVal = document.getElementById('sku-platform-select').value;
            
            const filtered = rawProducts.filter(item => {{
                const matchesSearch = item.model.toLowerCase().includes(searchText) || 
                                      item.spec.toLowerCase().includes(searchText) ||
                                      item.oem.toLowerCase().includes(searchText);
                                      
                const matchesBrand = brandVal === "" || item.brand === brandVal;
                const matchesPlatform = platformVal === "" || item.website === platformVal;
                
                return matchesSearch && matchesBrand && matchesPlatform;
            }});
            
            buildSKUTable(filtered);
        }}

        // Initial table load
        buildSKUTable(rawProducts);
    </script>
</body>
</html>
"""
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(html_content)
        
    print(f"[Builder] Successfully wrote self-contained portable dashboard to: {output_file}")

if __name__ == "__main__":
    build_dashboard()
