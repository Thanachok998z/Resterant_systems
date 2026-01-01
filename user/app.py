from flask import Flask, render_template, request, redirect, session, url_for
import sqlite3
from datetime import datetime

DB = "orders.db"
app = Flask(__name__)
app.secret_key = 'dev-secret-change-me'

# ฟังก์ชันสร้างฐานข้อมูล (เรียกครั้งแรก)
def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    # สร้างตาราง orders
    c.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_number TEXT,
            customer_name TEXT,
            food_item TEXT,
            status TEXT DEFAULT 'pending'
        )
    ''')

    # สร้างตารางเมนูอาหาร
    c.execute('''
        CREATE TABLE IF NOT EXISTS menus (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            price REAL NOT NULL
        )
    ''')

    # ตารางชำระเงิน (ผูกกับหมายเลขโต๊ะและสถานะการชำระ)
    c.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            table_number TEXT NOT NULL,
            paid INTEGER NOT NULL DEFAULT 0,
            paid_at DATETIME
        )
    ''')

    # ใส่ตัวอย่างเมนูเริ่มต้นถ้าไม่มีข้อมูล
    c.execute('SELECT COUNT(*) FROM menus')
    count = c.fetchone()[0]
    if count == 0:
        c.executemany('INSERT INTO menus (name, price) VALUES (?, ?)', [
            ('coke', 25.0),
            ('pepsi', 25.0),
            ('fanta', 20.0),
            ('sprite', 20.0)
        ])
    conn.commit()
    conn.close()

# หน้าเว็บสั่งอาหาร
@app.route('/order', methods=['GET', 'POST'])
def order():
    if 'table_number' not in session or 'customer_name' not in session:
        return redirect(url_for('start'))
    if request.method == 'POST':
        table_number = session.get('table_number')
        customer_name = session.get('customer_name')
        food_items = request.form.getlist('food')
        if food_items:
            conn = sqlite3.connect(DB)
            c = conn.cursor()
            for item in food_items:
                c.execute('INSERT INTO orders (table_number, customer_name, food_item) VALUES (?, ?, ?)',
                          (table_number, customer_name, item))
            conn.commit()
            conn.close()
        return redirect(url_for('order'))

    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('SELECT name, price FROM menus ORDER BY name')
    rows = c.fetchall()
    conn.close()
    menu = [{'name': r[0], 'price': r[1]} for r in rows]
    return render_template('order.html', table=session.get('table_number'), customer=session.get('customer_name'), menu=menu)

@app.route('/')
def index():
    return redirect(url_for('start'))

@app.route('/chef')
def chef_dashboard():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    # ดึงทุกคำสั่ง
    c.execute("SELECT table_number, food_item, status FROM orders ORDER BY id")
    rows = c.fetchall()
    conn.close()

    orders_dict = {}
    for table_number, food_item, status in rows:
        d = orders_dict.get(table_number)
        if not d:
            d = {"table_number": table_number, "food_items": [], "statuses": set()}
            orders_dict[table_number] = d
        d["food_items"].append(food_item)
        d["statuses"].add(status)

    orders = []
    for d in orders_dict.values():
        st = d["statuses"]
        if 'pending' in st:
            status = 'pending'
        elif 'cooking' in st:
            status = 'cooking'
        else:
            status = 'done'
        orders.append({"table_number": d["table_number"], "food_items": d["food_items"], "status": status})
    # ส่งรายการโต๊ะทั้งหมด (1-10) เพื่อแสดงสถานะพร้อมใช้งาน
    all_tables = [str(i) for i in range(1, 11)]
    orders = [o for o in orders if o['status'] != 'done']
    return render_template('chef.html', orders=orders, all_tables=all_tables)

# Route เปลี่ยนสถานะ
@app.route('/update_status', methods=['POST'])
def update_status():
    table_number = request.form['table_number']
    new_status = request.form['new_status']

    conn = sqlite3.connect(DB)
    c = conn.cursor()
    # เปลี่ยน status ของโต๊ะทั้งหมด
    c.execute("UPDATE orders SET status = ? WHERE table_number = ?", (new_status, table_number))
    conn.commit()
    conn.close()
    return redirect('/chef')

# ปิดการใช้งานปุ่มจ่ายและเคลียร์บนแดชบอร์ดเชฟ โดยให้ redirect เฉยๆ (หน้ายังใช้งานได้สำหรับสถานะ)
@app.route('/clear_table', methods=['POST'])
def clear_table():
    return redirect('/chef')

@app.route('/pay', methods=['POST'])
def pay_table():
    return redirect('/chef')

@app.route('/start', methods=['GET'])
def start():
    # โต๊ะที่รองรับมี 10 โต๊ะเท่านั้น: 1-10
    available_tables = [str(i) for i in range(1, 11)]
    # ระบุโต๊ะที่ยังมีออเดอร์ค้าง (ไม่พร้อมใช้งาน)
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT DISTINCT table_number FROM orders")
    busy = {row[0] for row in c.fetchall()}
    conn.close()
    return render_template('start.html', tables=available_tables, busy=busy)

@app.route('/table/<table_number>', methods=['GET', 'POST'])
def table_entry(table_number):
    # ตรวจสอบว่าโต๊ะถูกต้องและสถานะว่าง
    if table_number not in [str(i) for i in range(1, 11)]:
        return redirect(url_for('start'))

    if request.method == 'POST':
        customer_name = request.form.get('customer_name', '').strip()
        if not customer_name:
            return redirect(url_for('table_entry', table_number=table_number))
        # ตรวจสอบว่าโต๊ะยังไม่ถูกใช้งาน (ไม่มีออเดอร์ค้าง)
        conn = sqlite3.connect(DB)
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM orders WHERE table_number = ?", (table_number,))
        active_count = c.fetchone()[0]
        conn.close()
        if active_count == 0:
            session['table_number'] = table_number
            session['customer_name'] = customer_name
            return redirect(url_for('order'))
        else:
            return redirect(url_for('start'))

    # GET: ถ้าไม่ว่างให้กลับหน้าเลือกโต๊ะ
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM orders WHERE table_number = ?", (table_number,))
    active_count = c.fetchone()[0]
    conn.close()
    if active_count != 0:
        return redirect(url_for('start'))
    return render_template('table.html', table_number=table_number)

@app.route('/reset_session', methods=['POST'])
def reset_session():
    session.pop('table_number', None)
    session.pop('customer_name', None)
    return redirect(url_for('start'))

@app.route('/menu', methods=['GET', 'POST'])
def manage_menu():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        price = request.form.get('price', '').strip()
        if name and price:
            try:
                price_val = float(price)
            except ValueError:
                price_val = None
            if price_val is not None:
                conn = sqlite3.connect(DB)
                c = conn.cursor()
                c.execute('INSERT OR IGNORE INTO menus (name, price) VALUES (?, ?)', (name, price_val))
                conn.commit()
                conn.close()
        return redirect('/menu')
    # GET
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('SELECT id, name, price FROM menus ORDER BY name')
    menus = [{'id': r[0], 'name': r[1], 'price': r[2]} for r in c.fetchall()]
    conn.close()
    return render_template('menu.html', menus=menus)

@app.route('/payment', methods=['GET'])
def payment_index():
    # แสดงโต๊ะที่มีรายการค้างชำระ (มีออเดอร์อยู่)
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT DISTINCT table_number FROM orders ORDER BY table_number")
    tables = [r[0] for r in c.fetchall()]
    conn.close()
    return render_template('payments.html', tables=tables)

@app.route('/payment/<table_number>', methods=['GET', 'POST'])
def payment_table(table_number):
    if request.method == 'POST':
        # บันทึกการชำระเงิน และลบออเดอร์ออกทันที
        conn = sqlite3.connect(DB)
        c = conn.cursor()
        # บันทึกใน payments (optional สำหรับประวัติ)
        c.execute("INSERT INTO payments (table_number, paid, paid_at) VALUES (?, 1, ?)", (table_number, datetime.utcnow().isoformat()))
        # ลบออเดอร์ทั้งหมดของโต๊ะออกเพื่อปล่อยโต๊ะ
        c.execute("DELETE FROM orders WHERE table_number = ?", (table_number,))
        conn.commit()
        conn.close()
        return redirect(url_for('payment_index'))

    # ดึงรายการและคิดเงิน
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute('''
        SELECT o.food_item, IFNULL(m.price, 0) AS price, COUNT(*) as qty
        FROM orders o
        LEFT JOIN menus m ON m.name = o.food_item
        WHERE o.table_number = ?
        GROUP BY o.food_item, price
        ORDER BY o.food_item
    ''', (table_number,))
    rows = c.fetchall()
    conn.close()

    items = []
    total = 0.0
    for name, price, qty in rows:
        subtotal = float(price) * int(qty)
        items.append({"name": name, "price": float(price), "qty": int(qty), "subtotal": subtotal})
        total += subtotal

    return render_template('payment.html', table_number=table_number, items=items, total=total)

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
