from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
import os
import base64
from datetime import date, datetime
import calendar

app = Flask(__name__)
app.secret_key = 'your_secret_key'

# Update these as per your MySQL setup
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'your_mysql_password',
    'database': 'finance_db'
}

UPLOAD_FOLDER = 'static/uploads/customers'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db_connection():
    return mysql.connector.connect(**db_config)

@app.route('/')
def home():
    return redirect('/login')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE username=%s AND password=%s", (username, password))
        user = cursor.fetchone()
        cursor.close()
        conn.close()
        if user:
            session['user_id'] = user['id']
            session['role'] = user['role']
            return redirect('/dashboard')
        else:
            flash("Invalid credentials", "danger")
    return render_template('login.html')



@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/login')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT COUNT(*) AS count FROM customers")
    total_customers = cursor.fetchone()['count']

    cursor.execute("SELECT COUNT(*) AS count FROM loans")
    total_loans = cursor.fetchone()['count']

    cursor.execute("SELECT IFNULL(SUM(amount), 0) AS total FROM loans")
    total_loan_amount = cursor.fetchone()['total']

    cursor.execute("SELECT IFNULL(SUM(amount), 0) AS total FROM recoveries")
    total_recovered = cursor.fetchone()['total']

    cursor.execute("""
        SELECT r.payment_date, c.name AS customer_name, r.amount
        FROM recoveries r
        JOIN loans l ON r.loan_id = l.id
        JOIN customers c ON l.customer_id = c.id
        ORDER BY r.payment_date DESC
        LIMIT 5
    """)
    recent_recoveries = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('dashboard.html',
                           total_customers=total_customers,
                           total_loans=total_loans,
                           total_loan_amount=total_loan_amount,
                           total_recovered=total_recovered,
                           recent_recoveries=recent_recoveries)


@app.route('/')
def index():
    return redirect(url_for('view_customers'))

@app.route('/customers')
def view_customers():
    if 'user_id' not in session:
        return redirect('/login')

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM customers ORDER BY id DESC")
    customers = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template('customers.html', customers=customers)

@app.route('/customers/add', methods=['GET', 'POST'])
def add_customer():
    if 'user_id' not in session:
        return redirect('/login')

    if request.method == 'POST':
        name = request.form['name']
        phone = request.form['phone']
        address = request.form['address']
        email = request.form.get('email')
        city = request.form.get('city')
        district = request.form.get('district')
        state = request.form.get('state')
        pincode = request.form.get('pincode')
        disable_sms = 1 if request.form.get('disable_sms') == 'yes' else 0

        photo_data_url = request.form.get('snapshot1')
        photo_filename = None

        if photo_data_url and photo_data_url.startswith('data:image'):
            photo_bytes = base64.b64decode(photo_data_url.split(',')[1])
            photo_filename = f"{name.replace(' ', '_')}_{datetime.now().strftime('%Y%m%d%H%M%S')}.png"
            photo_path = os.path.join(UPLOAD_FOLDER, photo_filename)
            with open(photo_path, 'wb') as f:
                f.write(photo_bytes)

        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            sql = """
                INSERT INTO customers (name, phone, address, email, city, district, state, pincode, photo, disable_sms)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            values = (name, phone, address, email, city, district, state, pincode, photo_filename, disable_sms)
            cursor.execute(sql, values)
            conn.commit()
            cursor.close()
            conn.close()

            flash('Customer added successfully!', 'success')
            return redirect(url_for('view_customers'))

        except mysql.connector.Error as err:
            flash(f"Error: {err}", 'danger')

    return render_template('add_customer.html')

@app.route('/add_loan', methods=['GET', 'POST'])
def add_loan():
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    if request.method == 'POST':
        customer_id = request.form['customer_id']
        amount = request.form['amount']
        interest = request.form['interest_rate']
        duration = request.form['duration']
        plan = request.form.get('plan_type')
        date = request.form['loan_date']
        notes = request.form['notes']
        snapshot = request.form.get('loan_snapshot')

        cur.execute("""
            INSERT INTO loans (customer_id, amount, interest_rate, duration, plan_type, loan_date, notes, snapshot)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (customer_id, amount, interest, duration, plan, date, notes, snapshot))
        mysql.connection.commit()
        return redirect(url_for('view_loans'))

    cur.execute("SELECT id, name, phone FROM customers")
    customers = cur.fetchall()
    return render_template('add_loan.html', customers=customers, current_date=datetime.now().date())

@app.route('/loans')
def view_loans():
    cur = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    query = """
        SELECT l.*, c.name as customer_name, c.phone as customer_phone
        FROM loans l
        JOIN customers c ON l.customer_id = c.id
        ORDER BY l.id DESC
    """
    cur.execute(query)
    loans = cur.fetchall()
    cur.close()
    return render_template('view_loans.html', loans=loans)

@app.route('/reports')
def reports():
    selected_date = request.args.get('report_date', date.today().strftime('%Y-%m-%d'))
    year = datetime.strptime(selected_date, '%Y-%m-%d').year
    month = datetime.strptime(selected_date, '%Y-%m-%d').month

    cur = mysql.connection.cursor()

    # Daily totals
    cur.execute("SELECT IFNULL(SUM(amount), 0) FROM loans WHERE loan_date = %s", (selected_date,))
    daily_loans = cur.fetchone()[0]

    cur.execute("SELECT IFNULL(SUM(amount), 0) FROM recoveries WHERE recovery_date = %s", (selected_date,))
    daily_recovery = cur.fetchone()[0]

    # Monthly totals
    cur.execute("SELECT IFNULL(SUM(amount), 0) FROM loans WHERE MONTH(loan_date) = %s AND YEAR(loan_date) = %s", (month, year))
    monthly_loans = cur.fetchone()[0]

    cur.execute("SELECT IFNULL(SUM(amount), 0) FROM recoveries WHERE MONTH(recovery_date) = %s AND YEAR(recovery_date) = %s", (month, year))
    monthly_recovery = cur.fetchone()[0]

    # Yearly totals
    cur.execute("SELECT IFNULL(SUM(amount), 0) FROM loans WHERE YEAR(loan_date) = %s", (year,))
    yearly_loans = cur.fetchone()[0]

    cur.execute("SELECT IFNULL(SUM(amount), 0) FROM recoveries WHERE YEAR(recovery_date) = %s", (year,))
    yearly_recovery = cur.fetchone()[0]

    cur.close()

    report = {
        'daily_loans': daily_loans,
        'daily_recovery': daily_recovery,
        'monthly_loans': monthly_loans,
        'monthly_recovery': monthly_recovery,
        'yearly_loans': yearly_loans,
        'yearly_recovery': yearly_recovery
    }

    return render_template('reports.html',
                           report=report,
                           selected_date=selected_date,
                           selected_month=calendar.month_name[month],
                           selected_year=year,
                           today=date.today().strftime('%Y-%m-%d'))

# You can continue similarly for loans, recovery, reports

if __name__ == '__main__':
    app.run(debug=True)
