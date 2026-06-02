import os, json, uuid, hashlib, smtplib
from datetime import datetime, date, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify, send_from_directory, abort)
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'webry-crm-secret-2024-change-in-prod')

DATA_DIR = 'data'
UPLOAD_DIR = os.path.join('static', 'uploads')
ALLOWED_EXT = {'png', 'jpg', 'jpeg', 'pdf', 'doc', 'docx', 'xlsx', 'csv', 'txt'}

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

KEYS = ['settings', 'clients', 'invoices', 'expenses', 'income',
        'subscriptions', 'projects', 'tasks', 'employees']
FILES = {k: os.path.join(DATA_DIR, f'{k}.json') for k in KEYS}

DEFAULT_SETTINGS = {
    'password_hash': hashlib.sha256(b'admin').hexdigest(),
    'smtp_host': '', 'smtp_port': 587,
    'smtp_user': '', 'smtp_password': '', 'smtp_from': '',
    'company_name': 'Webry CRM', 'due_days': 30
}

EXPENSE_CATEGORIES = [
    'Software & Tools', 'Hardware', 'Marketing & Ads', 'Office Supplies',
    'Utilities', 'Salaries & Wages', 'Freelancers', 'Travel',
    'Legal & Professional', 'Insurance', 'Subscriptions', 'Miscellaneous'
]

INCOME_CATEGORIES = [
    'Project Payment', 'Consulting', 'Retainer', 'Product Sale',
    'Affiliate', 'Licensing', 'Grant', 'Investment', 'Other'
]

SUB_CATEGORIES = [
    'SaaS / Software', 'Cloud Hosting', 'Marketing Tools', 'Design Tools',
    'Communication', 'Analytics', 'Security', 'Storage',
    'Development Tools', 'Finance', 'Other'
]

# ─── HELPERS ──────────────────────────────────────────────────────────────────

def load(key):
    if not os.path.exists(FILES[key]):
        return DEFAULT_SETTINGS.copy() if key == 'settings' else []
    try:
        with open(FILES[key]) as f:
            return json.load(f)
    except Exception:
        return DEFAULT_SETTINGS.copy() if key == 'settings' else []

def save(key, data):
    with open(FILES[key], 'w') as f:
        json.dump(data, f, indent=2, default=str)

def nid():
    return str(uuid.uuid4())

def now_str():
    return datetime.now().isoformat()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXT

def fmt_money(v):
    try:
        return f"${float(v):,.2f}"
    except Exception:
        return "$0.00"

app.jinja_env.globals['fmt_money'] = fmt_money

def login_required(f):
    @wraps(f)
    def deco(*a, **kw):
        if 'logged_in' not in session:
            return redirect(url_for('login'))
        return f(*a, **kw)
    return deco

def send_email(to_addr, subject, body_html, settings=None):
    if not settings:
        settings = load('settings')
    if not settings.get('smtp_host'):
        return False, 'SMTP not configured in Settings.'
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = settings.get('smtp_from') or settings.get('smtp_user', '')
        msg['To'] = to_addr
        msg.attach(MIMEText(body_html, 'html'))
        with smtplib.SMTP(settings['smtp_host'], int(settings.get('smtp_port', 587))) as srv:
            srv.ehlo()
            srv.starttls()
            srv.login(settings['smtp_user'], settings['smtp_password'])
            srv.sendmail(msg['From'], [to_addr], msg.as_string())
        return True, 'Email sent successfully.'
    except Exception as e:
        return False, str(e)

def next_invoice_number():
    invoices = load('invoices')
    prefix = 'INV-' + datetime.now().strftime('%Y%m') + '-'
    existing = [i['invoice_number'] for i in invoices
                if i.get('invoice_number', '').startswith(prefix)]
    nums = []
    for n in existing:
        try:
            nums.append(int(n.split('-')[-1]))
        except Exception:
            pass
    seq = max(nums) + 1 if nums else 1
    return f"{prefix}{seq:04d}"

def get_client_name(client_id, clients=None):
    if not clients:
        clients = load('clients')
    for c in clients:
        if c['id'] == client_id:
            return c['name']
    return 'Unknown'

# ─── AUTH ─────────────────────────────────────────────────────────────────────

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'logged_in' in session:
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        pw = request.form.get('password', '')
        s = load('settings')
        if hashlib.sha256(pw.encode()).hexdigest() == s.get('password_hash', ''):
            session['logged_in'] = True
            flash('Welcome to Webry CRM!', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid password. Try again.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# ─── DASHBOARD ────────────────────────────────────────────────────────────────

@app.route('/')
@login_required
def dashboard():
    expenses    = load('expenses')
    income_list = load('income')
    subs        = load('subscriptions')
    projects    = load('projects')
    tasks       = load('tasks')
    invoices    = load('invoices')
    clients     = load('clients')
    today       = date.today()

    total_expense = sum(float(e.get('amount', 0)) for e in expenses)
    total_income  = sum(float(i.get('amount', 0)) for i in income_list)
    net_profit    = total_income - total_expense

    active_subs = [s for s in subs if s.get('active', True)]
    monthly_sub_cost = sum(
        float(s.get('amount', 0)) if s.get('billing') == 'monthly'
        else float(s.get('amount', 0)) / 12
        for s in active_subs
    )

    # Upcoming renewals (within 30 days)
    upcoming_renewals = []
    for s in active_subs:
        if s.get('next_due'):
            try:
                due = date.fromisoformat(s['next_due'])
                days_left = (due - today).days
                if days_left <= 30:
                    upcoming_renewals.append({**s, 'days_left': days_left})
            except Exception:
                pass
    upcoming_renewals.sort(key=lambda x: x['days_left'])

    active_projects    = [p for p in projects if p.get('status') == 'Active']
    completed_projects = [p for p in projects if p.get('status') == 'Completed']

    # Recent transactions
    transactions = []
    for e in expenses:
        transactions.append({**e, 'type': 'expense'})
    for i in income_list:
        transactions.append({**i, 'type': 'income'})
    transactions.sort(key=lambda x: x.get('date', ''), reverse=True)
    recent_transactions = transactions[:5]

    # Monthly chart (last 6 months)
    months_labels, chart_income, chart_expense = [], [], []
    for offset in range(5, -1, -1):
        ref = (today.replace(day=1) - timedelta(days=offset * 28)).replace(day=1)
        key = ref.strftime('%Y-%m')
        months_labels.append(ref.strftime('%b %Y'))
        chart_income.append(round(
            sum(float(x.get('amount', 0)) for x in income_list if x.get('date', '').startswith(key)), 2))
        chart_expense.append(round(
            sum(float(x.get('amount', 0)) for x in expenses  if x.get('date', '').startswith(key)), 2))

    exp_cats = {}
    for e in expenses:
        c = e.get('category', 'Other')
        exp_cats[c] = round(exp_cats.get(c, 0) + float(e.get('amount', 0)), 2)

    inc_cats = {}
    for i in income_list:
        c = i.get('category', 'Other')
        inc_cats[c] = round(inc_cats.get(c, 0) + float(i.get('amount', 0)), 2)

    # AI Insights
    insights = []
    if net_profit < 0:
        insights.append({'type': 'danger',  'icon': 'triangle-exclamation',
            'title': 'Negative Balance',
            'text': f'Expenses exceed income by {fmt_money(abs(net_profit))}. Review spending immediately.'})
    elif total_income > 0 and (net_profit / total_income) < 0.1:
        insights.append({'type': 'warning', 'icon': 'chart-line',
            'title': 'Low Profit Margin',
            'text': f'Margin is {net_profit/total_income*100:.1f}%. Consider cutting costs.'})
    else:
        insights.append({'type': 'success', 'icon': 'circle-check',
            'title': 'Financial Health',
            'text': f'Net profit of {fmt_money(net_profit)}. Keep up the great work!'})

    if monthly_sub_cost > 0:
        insights.append({'type': 'info', 'icon': 'credit-card',
            'title': 'Monthly Subscription Burn',
            'text': f'{fmt_money(monthly_sub_cost)}/mo across {len(active_subs)} active subscriptions.'})

    overdue_subs = [s for s in upcoming_renewals if s['days_left'] < 0]
    if overdue_subs:
        names = ', '.join(s['name'] for s in overdue_subs[:3])
        insights.append({'type': 'danger', 'icon': 'bell',
            'title': f'{len(overdue_subs)} Overdue Subscription(s)',
            'text': f'Past due: {names}'})

    due_soon = [s for s in upcoming_renewals if 0 <= s['days_left'] <= 7]
    if due_soon:
        names = ', '.join(s['name'] for s in due_soon[:3])
        insights.append({'type': 'warning', 'icon': 'clock',
            'title': f'{len(due_soon)} Subscription(s) Due This Week',
            'text': f'Renewing soon: {names}'})

    overdue_proj = [p for p in active_projects
                    if p.get('deadline') and date.fromisoformat(p['deadline']) < today]
    if overdue_proj:
        names = ', '.join(p['name'] for p in overdue_proj[:3])
        insights.append({'type': 'danger', 'icon': 'diagram-project',
            'title': f'{len(overdue_proj)} Overdue Project(s)',
            'text': f'Past deadline: {names}'})

    leads = [c for c in clients if c.get('status') == 'Lead']
    if leads:
        insights.append({'type': 'info', 'icon': 'user-plus',
            'title': f'{len(leads)} Lead(s) Awaiting Conversion',
            'text': f'Follow up to convert {len(leads)} lead(s) to active clients.'})

    cur_m  = today.strftime('%Y-%m')
    last_m = (today.replace(day=1) - timedelta(days=1)).strftime('%Y-%m')
    cur_e  = sum(float(e.get('amount', 0)) for e in expenses if e.get('date', '').startswith(cur_m))
    last_e = sum(float(e.get('amount', 0)) for e in expenses if e.get('date', '').startswith(last_m))
    if last_e > 0 and cur_e > last_e * 1.3:
        insights.append({'type': 'warning', 'icon': 'arrow-trend-up',
            'title': 'Expense Spike Detected',
            'text': f'This month {fmt_money(cur_e)} vs last month {fmt_money(last_e)} (+{(cur_e/last_e-1)*100:.0f}%).'})

    # Task deadline alerts
    proj_map = {p['id']: p['name'] for p in projects}
    task_alerts = []
    for t in tasks:
        if t.get('status') == 'Done' or not t.get('deadline'):
            continue
        try:
            dl   = date.fromisoformat(t['deadline'])
            days = (dl - today).days
            if days < 0 or days <= 3:
                task_alerts.append({
                    **t,
                    'days': days,
                    'alert': 'overdue' if days < 0 else 'warning',
                    'project_name': proj_map.get(t.get('project_id'), 'N/A')
                })
        except Exception:
            pass
    task_alerts.sort(key=lambda x: x['days'])

    # Invoice stats
    inv_paid    = sum(float(i.get('total', 0)) for i in invoices if i.get('status') == 'Paid')
    inv_unpaid  = sum(float(i.get('total', 0)) for i in invoices
                      if i.get('status') in ['Draft', 'Sent'])
    inv_overdue = [i for i in invoices if i.get('status') == 'Overdue']

    return render_template('dashboard.html',
        total_expense=total_expense, total_income=total_income, net_profit=net_profit,
        monthly_sub_cost=monthly_sub_cost, active_subs_count=len(active_subs),
        upcoming_renewals=upcoming_renewals[:5],
        active_projects_count=len(active_projects), completed_projects_count=len(completed_projects),
        active_projects_list=active_projects[:5],
        recent_transactions=recent_transactions,
        months_labels=json.dumps(months_labels),
        chart_income=json.dumps(chart_income),
        chart_expense=json.dumps(chart_expense),
        exp_cats=json.dumps(exp_cats),
        inc_cats=json.dumps(inc_cats),
        insights=insights[:6], task_alerts=task_alerts[:5],
        inv_paid=inv_paid, inv_unpaid=inv_unpaid, inv_overdue_count=len(inv_overdue),
        total_clients=len(clients)
    )

# ─── CLIENTS ──────────────────────────────────────────────────────────────────

@app.route('/clients')
@login_required
def clients():
    all_clients = load('clients')
    q      = request.args.get('q', '').lower()
    status = request.args.get('status', '')
    data   = sorted(all_clients, key=lambda c: c.get('name', '').lower())
    if q:
        data = [c for c in data if q in c.get('name', '').lower()
                or q in c.get('email', '').lower()
                or q in c.get('company', '').lower()]
    if status:
        data = [c for c in data if c.get('status') == status]
    total   = len(all_clients)
    leads   = sum(1 for c in all_clients if c.get('status') == 'Lead')
    active  = sum(1 for c in all_clients if c.get('status') == 'Active')
    return render_template('clients.html', clients=data, total=total,
                           leads=leads, active=active, q=q, status_filter=status)

@app.route('/clients/new', methods=['GET', 'POST'])
@login_required
def client_new():
    if request.method == 'POST':
        clients = load('clients')
        clients.append({
            'id': nid(), 'name': request.form['name'],
            'phone': request.form.get('phone', ''),
            'email': request.form.get('email', ''),
            'company': request.form.get('company', ''),
            'address': request.form.get('address', ''),
            'status': request.form.get('status', 'Lead'),
            'notes': request.form.get('notes', ''),
            'created_at': now_str()
        })
        save('clients', clients)
        flash('Client added successfully.', 'success')
        return redirect(url_for('clients'))
    return render_template('client_form.html', client=None, action='New')

@app.route('/clients/<cid>/edit', methods=['GET', 'POST'])
@login_required
def client_edit(cid):
    clients = load('clients')
    c = next((x for x in clients if x['id'] == cid), None)
    if not c:
        abort(404)
    if request.method == 'POST':
        c.update({
            'name': request.form['name'],
            'phone': request.form.get('phone', ''),
            'email': request.form.get('email', ''),
            'company': request.form.get('company', ''),
            'address': request.form.get('address', ''),
            'status': request.form.get('status', 'Lead'),
            'notes': request.form.get('notes', ''),
        })
        save('clients', clients)
        flash('Client updated.', 'success')
        return redirect(url_for('clients'))
    return render_template('client_form.html', client=c, action='Edit')

@app.route('/clients/<cid>/delete', methods=['POST'])
@login_required
def client_delete(cid):
    clients = load('clients')
    clients = [c for c in clients if c['id'] != cid]
    save('clients', clients)
    flash('Client deleted.', 'info')
    return redirect(url_for('clients'))

# ─── INVOICES ─────────────────────────────────────────────────────────────────

@app.route('/invoices')
@login_required
def invoices():
    all_inv = load('invoices')
    status  = request.args.get('status', '')
    q       = request.args.get('q', '').lower()
    data    = sorted(all_inv, key=lambda i: i.get('date', ''), reverse=True)
    if status:
        data = [i for i in data if i.get('status') == status]
    if q:
        data = [i for i in data if q in i.get('invoice_number', '').lower()
                or q in i.get('client_name', '').lower()]
    total_inv  = sum(float(i.get('total', 0)) for i in all_inv)
    total_paid = sum(float(i.get('total', 0)) for i in all_inv if i.get('status') == 'Paid')
    total_unpaid = sum(float(i.get('total', 0)) for i in all_inv
                       if i.get('status') in ['Draft', 'Sent'])
    overdue_count = sum(1 for i in all_inv if i.get('status') == 'Overdue')
    return render_template('invoices.html', invoices=data,
                           total_inv=total_inv, total_paid=total_paid,
                           total_unpaid=total_unpaid, overdue_count=overdue_count,
                           status_filter=status, q=q)

@app.route('/invoices/new', methods=['GET', 'POST'])
@login_required
def invoice_new():
    clients = load('clients')
    settings = load('settings')
    if request.method == 'POST':
        due_days = int(request.form.get('due_days', settings.get('due_days', 30)))
        inv_date = request.form.get('date', date.today().isoformat())
        due_date = (date.fromisoformat(inv_date) + timedelta(days=due_days)).isoformat()

        items = []
        descs = request.form.getlist('item_desc[]')
        qtys  = request.form.getlist('item_qty[]')
        rates = request.form.getlist('item_rate[]')
        for d, q, r in zip(descs, qtys, rates):
            if d.strip():
                try:
                    qty   = float(q) if q else 1
                    rate  = float(r) if r else 0
                    items.append({'description': d, 'qty': qty, 'rate': rate,
                                  'total': round(qty * rate, 2)})
                except Exception:
                    pass
        total = sum(it['total'] for it in items)

        client_id = request.form.get('client_id', '')
        client_name = request.form.get('client_name_manual', '')
        client_phone = request.form.get('client_phone', '')
        client_address = request.form.get('client_address', '')
        if client_id:
            cl = next((c for c in clients if c['id'] == client_id), None)
            if cl:
                client_name    = cl['name']
                client_phone   = cl.get('phone', '')
                client_address = cl.get('address', '')

        inv_list = load('invoices')
        inv_list.append({
            'id': nid(),
            'invoice_number': next_invoice_number(),
            'client_id': client_id,
            'client_name': client_name,
            'client_phone': client_phone,
            'client_address': client_address,
            'client_email': request.form.get('client_email', ''),
            'date': inv_date,
            'due_date': due_date,
            'due_days': due_days,
            'status': request.form.get('status', 'Draft'),
            'items': items,
            'total': round(total, 2),
            'notes': request.form.get('notes', ''),
            'created_at': now_str()
        })
        save('invoices', inv_list)
        flash('Invoice created.', 'success')
        return redirect(url_for('invoices'))
    return render_template('invoice_form.html', invoice=None, clients=clients,
                           action='New', default_due=settings.get('due_days', 30))

@app.route('/invoices/<iid>/edit', methods=['GET', 'POST'])
@login_required
def invoice_edit(iid):
    inv_list = load('invoices')
    inv = next((i for i in inv_list if i['id'] == iid), None)
    if not inv:
        abort(404)
    clients = load('clients')
    settings = load('settings')
    if request.method == 'POST':
        due_days = int(request.form.get('due_days', 30))
        inv_date = request.form.get('date', date.today().isoformat())
        due_date = (date.fromisoformat(inv_date) + timedelta(days=due_days)).isoformat()

        items = []
        for d, q, r in zip(request.form.getlist('item_desc[]'),
                           request.form.getlist('item_qty[]'),
                           request.form.getlist('item_rate[]')):
            if d.strip():
                try:
                    qty  = float(q) if q else 1
                    rate = float(r) if r else 0
                    items.append({'description': d, 'qty': qty, 'rate': rate,
                                  'total': round(qty * rate, 2)})
                except Exception:
                    pass
        total = sum(it['total'] for it in items)

        client_id = request.form.get('client_id', '')
        if client_id:
            cl = next((c for c in clients if c['id'] == client_id), None)
            if cl:
                inv['client_name']    = cl['name']
                inv['client_phone']   = cl.get('phone', '')
                inv['client_address'] = cl.get('address', '')
        inv['client_id']      = client_id
        inv['client_email']   = request.form.get('client_email', inv.get('client_email', ''))
        inv['date']           = inv_date
        inv['due_date']       = due_date
        inv['due_days']       = due_days
        inv['status']         = request.form.get('status', inv['status'])
        inv['items']          = items
        inv['total']          = round(total, 2)
        inv['notes']          = request.form.get('notes', '')
        save('invoices', inv_list)
        flash('Invoice updated.', 'success')
        return redirect(url_for('invoices'))
    return render_template('invoice_form.html', invoice=inv, clients=clients,
                           action='Edit', default_due=settings.get('due_days', 30))

@app.route('/invoices/<iid>/view')
@login_required
def invoice_view(iid):
    inv_list = load('invoices')
    inv = next((i for i in inv_list if i['id'] == iid), None)
    if not inv:
        abort(404)
    settings = load('settings')
    return render_template('invoice_view.html', invoice=inv, settings=settings)

@app.route('/invoices/<iid>/delete', methods=['POST'])
@login_required
def invoice_delete(iid):
    inv_list = load('invoices')
    inv_list = [i for i in inv_list if i['id'] != iid]
    save('invoices', inv_list)
    flash('Invoice deleted.', 'info')
    return redirect(url_for('invoices'))

@app.route('/invoices/<iid>/status', methods=['POST'])
@login_required
def invoice_status(iid):
    inv_list = load('invoices')
    inv = next((i for i in inv_list if i['id'] == iid), None)
    if not inv:
        abort(404)
    new_status = request.form.get('status')
    if new_status in ['Draft', 'Sent', 'Paid', 'Overdue', 'Cancelled']:
        inv['status'] = new_status
        save('invoices', inv_list)
        flash(f'Invoice marked as {new_status}.', 'success')
    return redirect(request.referrer or url_for('invoices'))

@app.route('/invoices/<iid>/email', methods=['POST'])
@login_required
def invoice_email(iid):
    inv_list = load('invoices')
    inv = next((i for i in inv_list if i['id'] == iid), None)
    if not inv:
        abort(404)
    settings = load('settings')
    to_addr = inv.get('client_email') or settings.get('smtp_from', '')
    if not to_addr:
        flash('No email address found for this invoice.', 'warning')
        return redirect(url_for('invoice_view', iid=iid))
    body = render_template('invoice_email.html', invoice=inv, settings=settings)
    ok, msg = send_email(to_addr, f"Invoice {inv['invoice_number']}", body, settings)
    flash(msg, 'success' if ok else 'danger')
    if ok:
        inv['status'] = 'Sent'
        save('invoices', inv_list)
    return redirect(url_for('invoice_view', iid=iid))

# ─── EXPENSES ─────────────────────────────────────────────────────────────────

@app.route('/expenses')
@login_required
def expenses():
    data     = load('expenses')
    clients  = load('clients')
    cat      = request.args.get('cat', '')
    q        = request.args.get('q', '').lower()
    filtered = sorted(data, key=lambda x: x.get('date', ''), reverse=True)
    if cat:
        filtered = [e for e in filtered if e.get('category') == cat]
    if q:
        filtered = [e for e in filtered if q in e.get('description', '').lower()
                    or q in e.get('category', '').lower()]
    total = sum(float(e.get('amount', 0)) for e in data)
    return render_template('expenses.html', expenses=filtered, total=total,
                           categories=EXPENSE_CATEGORIES, cat_filter=cat, q=q,
                           clients=clients)

@app.route('/expenses/new', methods=['GET', 'POST'])
@login_required
def expense_new():
    clients = load('clients')
    if request.method == 'POST':
        data = load('expenses')
        attachment = ''
        f = request.files.get('attachment')
        if f and f.filename and allowed_file(f.filename):
            fn = secure_filename(f'{nid()}_{f.filename}')
            f.save(os.path.join(UPLOAD_DIR, fn))
            attachment = fn
        data.append({
            'id': nid(),
            'date': request.form.get('date', date.today().isoformat()),
            'category': request.form.get('category', 'Miscellaneous'),
            'amount': float(request.form.get('amount', 0)),
            'client': request.form.get('client', 'Internal'),
            'description': request.form.get('description', ''),
            'notes': request.form.get('notes', ''),
            'attachment': attachment,
            'created_at': now_str()
        })
        save('expenses', data)
        flash('Expense recorded.', 'success')
        return redirect(url_for('expenses'))
    return render_template('expense_form.html', expense=None, action='New',
                           categories=EXPENSE_CATEGORIES, clients=clients)

@app.route('/expenses/<eid>/edit', methods=['GET', 'POST'])
@login_required
def expense_edit(eid):
    data    = load('expenses')
    clients = load('clients')
    e = next((x for x in data if x['id'] == eid), None)
    if not e:
        abort(404)
    if request.method == 'POST':
        f = request.files.get('attachment')
        if f and f.filename and allowed_file(f.filename):
            fn = secure_filename(f'{nid()}_{f.filename}')
            f.save(os.path.join(UPLOAD_DIR, fn))
            e['attachment'] = fn
        e.update({
            'date': request.form.get('date', e['date']),
            'category': request.form.get('category', e['category']),
            'amount': float(request.form.get('amount', e['amount'])),
            'client': request.form.get('client', e['client']),
            'description': request.form.get('description', ''),
            'notes': request.form.get('notes', ''),
        })
        save('expenses', data)
        flash('Expense updated.', 'success')
        return redirect(url_for('expenses'))
    return render_template('expense_form.html', expense=e, action='Edit',
                           categories=EXPENSE_CATEGORIES, clients=clients)

@app.route('/expenses/<eid>/delete', methods=['POST'])
@login_required
def expense_delete(eid):
    data = load('expenses')
    data = [e for e in data if e['id'] != eid]
    save('expenses', data)
    flash('Expense deleted.', 'info')
    return redirect(url_for('expenses'))

# ─── INCOME ───────────────────────────────────────────────────────────────────

@app.route('/income')
@login_required
def income():
    data     = load('income')
    clients  = load('clients')
    cat      = request.args.get('cat', '')
    q        = request.args.get('q', '').lower()
    filtered = sorted(data, key=lambda x: x.get('date', ''), reverse=True)
    if cat:
        filtered = [i for i in filtered if i.get('category') == cat]
    if q:
        filtered = [i for i in filtered if q in i.get('description', '').lower()
                    or q in i.get('category', '').lower()]
    total = sum(float(i.get('amount', 0)) for i in data)
    return render_template('income.html', income=filtered, total=total,
                           categories=INCOME_CATEGORIES, cat_filter=cat, q=q,
                           clients=clients)

@app.route('/income/new', methods=['GET', 'POST'])
@login_required
def income_new():
    clients = load('clients')
    if request.method == 'POST':
        data = load('income')
        data.append({
            'id': nid(),
            'date': request.form.get('date', date.today().isoformat()),
            'category': request.form.get('category', 'Other'),
            'amount': float(request.form.get('amount', 0)),
            'client': request.form.get('client', ''),
            'description': request.form.get('description', ''),
            'notes': request.form.get('notes', ''),
            'created_at': now_str()
        })
        save('income', data)
        flash('Income recorded.', 'success')
        return redirect(url_for('income'))
    return render_template('income_form.html', income_item=None, action='New',
                           categories=INCOME_CATEGORIES, clients=clients)

@app.route('/income/<iid>/edit', methods=['GET', 'POST'])
@login_required
def income_edit(iid):
    data    = load('income')
    clients = load('clients')
    item = next((x for x in data if x['id'] == iid), None)
    if not item:
        abort(404)
    if request.method == 'POST':
        item.update({
            'date': request.form.get('date', item['date']),
            'category': request.form.get('category', item['category']),
            'amount': float(request.form.get('amount', item['amount'])),
            'client': request.form.get('client', ''),
            'description': request.form.get('description', ''),
            'notes': request.form.get('notes', ''),
        })
        save('income', data)
        flash('Income updated.', 'success')
        return redirect(url_for('income'))
    return render_template('income_form.html', income_item=item, action='Edit',
                           categories=INCOME_CATEGORIES, clients=clients)

@app.route('/income/<iid>/delete', methods=['POST'])
@login_required
def income_delete(iid):
    data = load('income')
    data = [i for i in data if i['id'] != iid]
    save('income', data)
    flash('Income record deleted.', 'info')
    return redirect(url_for('income'))

# ─── SUBSCRIPTIONS ────────────────────────────────────────────────────────────

@app.route('/subscriptions')
@login_required
def subscriptions():
    data = load('subscriptions')
    today = date.today()
    enriched = []
    for s in data:
        s2 = dict(s)
        if s.get('active', True) and s.get('next_due'):
            try:
                dl = date.fromisoformat(s['next_due'])
                days = (dl - today).days
                if days < 0:
                    s2['status_label'] = 'overdue'
                    s2['status_class'] = 'danger'
                elif days == 0:
                    s2['status_label'] = 'Due today!'
                    s2['status_class'] = 'warning'
                elif days <= 7:
                    s2['status_label'] = f'{days}d left'
                    s2['status_class'] = 'warning'
                else:
                    s2['status_label'] = 'ok'
                    s2['status_class'] = 'success'
                s2['days_left'] = days
            except Exception:
                s2['status_label'] = 'ok'
                s2['status_class'] = 'success'
        else:
            s2['status_label'] = 'inactive' if not s.get('active', True) else 'N/A'
            s2['status_class'] = 'secondary'
        enriched.append(s2)

    enriched.sort(key=lambda x: x.get('days_left', 9999))
    active = [s for s in data if s.get('active', True)]
    monthly_total = sum(
        float(s.get('amount', 0)) if s.get('billing') == 'monthly'
        else float(s.get('amount', 0)) / 12
        for s in active
    )
    yearly_total = sum(
        float(s.get('amount', 0)) * 12 if s.get('billing') == 'monthly'
        else float(s.get('amount', 0))
        for s in active
    )
    return render_template('subscriptions.html', subscriptions=enriched,
                           monthly_total=monthly_total, yearly_total=yearly_total,
                           categories=SUB_CATEGORIES)

@app.route('/subscriptions/new', methods=['GET', 'POST'])
@login_required
def subscription_new():
    if request.method == 'POST':
        data = load('subscriptions')
        data.append({
            'id': nid(),
            'name': request.form['name'],
            'category': request.form.get('category', 'Other'),
            'amount': float(request.form.get('amount', 0)),
            'billing': request.form.get('billing', 'monthly'),
            'next_due': request.form.get('next_due', ''),
            'active': True,
            'notes': request.form.get('notes', ''),
            'created_at': now_str()
        })
        save('subscriptions', data)
        flash('Subscription added.', 'success')
        return redirect(url_for('subscriptions'))
    return render_template('subscription_form.html', sub=None, action='New',
                           categories=SUB_CATEGORIES)

@app.route('/subscriptions/<sid>/edit', methods=['GET', 'POST'])
@login_required
def subscription_edit(sid):
    data = load('subscriptions')
    s = next((x for x in data if x['id'] == sid), None)
    if not s:
        abort(404)
    if request.method == 'POST':
        s.update({
            'name': request.form['name'],
            'category': request.form.get('category', s['category']),
            'amount': float(request.form.get('amount', s['amount'])),
            'billing': request.form.get('billing', s['billing']),
            'next_due': request.form.get('next_due', s.get('next_due', '')),
            'notes': request.form.get('notes', ''),
        })
        save('subscriptions', data)
        flash('Subscription updated.', 'success')
        return redirect(url_for('subscriptions'))
    return render_template('subscription_form.html', sub=s, action='Edit',
                           categories=SUB_CATEGORIES)

@app.route('/subscriptions/<sid>/delete', methods=['POST'])
@login_required
def subscription_delete(sid):
    data = load('subscriptions')
    data = [s for s in data if s['id'] != sid]
    save('subscriptions', data)
    flash('Subscription deleted.', 'info')
    return redirect(url_for('subscriptions'))

@app.route('/subscriptions/<sid>/toggle', methods=['POST'])
@login_required
def subscription_toggle(sid):
    data = load('subscriptions')
    s = next((x for x in data if x['id'] == sid), None)
    if s:
        s['active'] = not s.get('active', True)
        save('subscriptions', data)
        state = 'activated' if s['active'] else 'deactivated'
        flash(f'Subscription {state}.', 'success')
    return redirect(url_for('subscriptions'))

@app.route('/subscriptions/<sid>/email', methods=['POST'])
@login_required
def subscription_email(sid):
    data = load('subscriptions')
    s = next((x for x in data if x['id'] == sid), None)
    if not s:
        abort(404)
    settings = load('settings')
    to_addr = settings.get('smtp_from') or settings.get('smtp_user', '')
    if not to_addr:
        flash('Configure SMTP in Settings to send emails.', 'warning')
        return redirect(url_for('subscriptions'))
    body = f"""
    <h2>Subscription Renewal Reminder</h2>
    <p>Your subscription <strong>{s['name']}</strong> is due on <strong>{s.get('next_due','N/A')}</strong>.</p>
    <p>Amount: <strong>${float(s.get('amount',0)):,.2f} / {s.get('billing','monthly')}</strong></p>
    <p>Category: {s.get('category','')}</p>
    """
    ok, msg = send_email(to_addr, f"Subscription Due: {s['name']}", body, settings)
    flash(msg, 'success' if ok else 'danger')
    return redirect(url_for('subscriptions'))

# ─── PROJECTS ─────────────────────────────────────────────────────────────────

STATUS_ORDER = {'Active': 0, 'On Hold': 1, 'Completed': 2, 'Cancelled': 3}

@app.route('/projects')
@login_required
def projects():
    data    = load('projects')
    tasks   = load('tasks')
    clients = load('clients')
    client_map = {c['id']: c['name'] for c in clients}
    today = date.today()
    enriched = []
    for p in data:
        p_tasks = [t for t in tasks if t.get('project_id') == p['id']]
        done    = sum(1 for t in p_tasks if t.get('status') == 'Done')
        total_t = len(p_tasks)
        pct     = int(done / total_t * 100) if total_t else 0
        overdue = (p.get('deadline') and
                   p.get('status') == 'Active' and
                   date.fromisoformat(p['deadline']) < today)
        enriched.append({**p,
            'task_count': total_t, 'done_count': done, 'pct': pct,
            'client_name': client_map.get(p.get('client_id', ''), '—'),
            'overdue': overdue
        })
    enriched.sort(key=lambda x: STATUS_ORDER.get(x.get('status', ''), 9))
    return render_template('projects.html', projects=enriched, clients=clients)

@app.route('/projects/new', methods=['GET', 'POST'])
@login_required
def project_new():
    clients = load('clients')
    if request.method == 'POST':
        data = load('projects')
        data.append({
            'id': nid(),
            'name': request.form['name'],
            'client_id': request.form.get('client_id', ''),
            'status': request.form.get('status', 'Active'),
            'budget': float(request.form.get('budget', 0) or 0),
            'deadline': request.form.get('deadline', ''),
            'description': request.form.get('description', ''),
            'created_at': now_str()
        })
        save('projects', data)
        flash('Project created.', 'success')
        return redirect(url_for('projects'))
    return render_template('project_form.html', project=None, action='New', clients=clients)

@app.route('/projects/<pid>/edit', methods=['GET', 'POST'])
@login_required
def project_edit(pid):
    data    = load('projects')
    clients = load('clients')
    p = next((x for x in data if x['id'] == pid), None)
    if not p:
        abort(404)
    if request.method == 'POST':
        p.update({
            'name': request.form['name'],
            'client_id': request.form.get('client_id', ''),
            'status': request.form.get('status', p['status']),
            'budget': float(request.form.get('budget', 0) or 0),
            'deadline': request.form.get('deadline', ''),
            'description': request.form.get('description', ''),
        })
        save('projects', data)
        flash('Project updated.', 'success')
        return redirect(url_for('project_detail', pid=pid))
    return render_template('project_form.html', project=p, action='Edit', clients=clients)

@app.route('/projects/<pid>/delete', methods=['POST'])
@login_required
def project_delete(pid):
    data = load('projects')
    data = [p for p in data if p['id'] != pid]
    save('projects', data)
    tasks = load('tasks')
    tasks = [t for t in tasks if t.get('project_id') != pid]
    save('tasks', tasks)
    flash('Project and all its tasks deleted.', 'info')
    return redirect(url_for('projects'))

@app.route('/projects/<pid>')
@login_required
def project_detail(pid):
    data    = load('projects')
    tasks   = load('tasks')
    clients = load('clients')
    employees = load('employees')
    p = next((x for x in data if x['id'] == pid), None)
    if not p:
        abort(404)
    client_map = {c['id']: c['name'] for c in clients}
    p_tasks = [t for t in tasks if t.get('project_id') == pid]
    today   = date.today()
    for t in p_tasks:
        if t.get('deadline') and t.get('status') != 'Done':
            try:
                dl   = date.fromisoformat(t['deadline'])
                days = (dl - today).days
                t['days_left'] = days
                t['deadline_class'] = 'danger' if days < 0 else ('warning' if days <= 3 else 'muted')
            except Exception:
                t['days_left'] = None
                t['deadline_class'] = 'muted'
        else:
            t['days_left'] = None
            t['deadline_class'] = 'muted'
    by_status = {
        'Todo':        [t for t in p_tasks if t.get('status') == 'Todo'],
        'In Progress': [t for t in p_tasks if t.get('status') == 'In Progress'],
        'Review':      [t for t in p_tasks if t.get('status') == 'Review'],
        'Done':        [t for t in p_tasks if t.get('status') == 'Done'],
    }
    done_count = len(by_status['Done'])
    pct = int(done_count / len(p_tasks) * 100) if p_tasks else 0
    p['client_name'] = client_map.get(p.get('client_id', ''), '—')
    return render_template('project_detail.html', project=p, by_status=by_status,
                           all_tasks=p_tasks, pct=pct, done_count=done_count,
                           employees=employees)

@app.route('/projects/<pid>/tasks/new', methods=['POST'])
@login_required
def task_new(pid):
    tasks = load('tasks')
    tasks.append({
        'id': nid(),
        'project_id': pid,
        'title': request.form['title'],
        'status': request.form.get('status', 'Todo'),
        'assignee': request.form.get('assignee', ''),
        'priority': request.form.get('priority', 'Medium'),
        'deadline': request.form.get('deadline', ''),
        'notes': request.form.get('notes', ''),
        'created_at': now_str()
    })
    save('tasks', tasks)
    flash('Task added.', 'success')
    return redirect(url_for('project_detail', pid=pid))

@app.route('/projects/<pid>/tasks/<tid>/edit', methods=['POST'])
@login_required
def task_edit(pid, tid):
    tasks = load('tasks')
    t = next((x for x in tasks if x['id'] == tid), None)
    if not t:
        abort(404)
    t.update({
        'title': request.form['title'],
        'status': request.form.get('status', t['status']),
        'assignee': request.form.get('assignee', ''),
        'priority': request.form.get('priority', t['priority']),
        'deadline': request.form.get('deadline', ''),
        'notes': request.form.get('notes', ''),
    })
    save('tasks', tasks)
    flash('Task updated.', 'success')
    return redirect(url_for('project_detail', pid=pid))

@app.route('/projects/<pid>/tasks/<tid>/delete', methods=['POST'])
@login_required
def task_delete(pid, tid):
    tasks = load('tasks')
    tasks = [t for t in tasks if t['id'] != tid]
    save('tasks', tasks)
    flash('Task deleted.', 'info')
    return redirect(url_for('project_detail', pid=pid))

# ─── EMPLOYEES ────────────────────────────────────────────────────────────────

@app.route('/employees')
@login_required
def employees():
    data  = load('employees')
    tasks = load('tasks')
    today = date.today()
    enriched = []
    for emp in data:
        emp_tasks = [t for t in tasks if t.get('assignee') == emp.get('name')]
        open_tasks = [t for t in emp_tasks if t.get('status') != 'Done']
        overdue = [t for t in open_tasks
                   if t.get('deadline') and date.fromisoformat(t['deadline']) < today]
        enriched.append({**emp, 'task_count': len(open_tasks), 'overdue_count': len(overdue)})
    enriched.sort(key=lambda x: x.get('name', '').lower())
    return render_template('employees.html', employees=enriched)

@app.route('/employees/new', methods=['GET', 'POST'])
@login_required
def employee_new():
    if request.method == 'POST':
        data = load('employees')
        data.append({
            'id': nid(),
            'name': request.form['name'],
            'role': request.form.get('role', ''),
            'email': request.form.get('email', ''),
            'phone': request.form.get('phone', ''),
            'notes': request.form.get('notes', ''),
            'created_at': now_str()
        })
        save('employees', data)
        flash('Employee added.', 'success')
        return redirect(url_for('employees'))
    return render_template('employee_form.html', employee=None, action='New')

@app.route('/employees/<eid>/edit', methods=['GET', 'POST'])
@login_required
def employee_edit(eid):
    data = load('employees')
    emp = next((x for x in data if x['id'] == eid), None)
    if not emp:
        abort(404)
    if request.method == 'POST':
        emp.update({
            'name': request.form['name'],
            'role': request.form.get('role', ''),
            'email': request.form.get('email', ''),
            'phone': request.form.get('phone', ''),
            'notes': request.form.get('notes', ''),
        })
        save('employees', data)
        flash('Employee updated.', 'success')
        return redirect(url_for('employees'))
    return render_template('employee_form.html', employee=emp, action='Edit')

@app.route('/employees/<eid>/delete', methods=['POST'])
@login_required
def employee_delete(eid):
    data = load('employees')
    data = [e for e in data if e['id'] != eid]
    save('employees', data)
    flash('Employee removed.', 'info')
    return redirect(url_for('employees'))

@app.route('/employees/<eid>')
@login_required
def employee_detail(eid):
    data = load('employees')
    emp  = next((x for x in data if x['id'] == eid), None)
    if not emp:
        abort(404)
    tasks    = load('tasks')
    projects = load('projects')
    today    = date.today()
    proj_map = {p['id']: p['name'] for p in projects}
    emp_tasks = [t for t in tasks if t.get('assignee') == emp.get('name')]
    for t in emp_tasks:
        t['project_name'] = proj_map.get(t.get('project_id'), 'N/A')
        if t.get('deadline') and t.get('status') != 'Done':
            try:
                dl   = date.fromisoformat(t['deadline'])
                days = (dl - today).days
                t['days_left'] = days
                t['deadline_class'] = 'danger' if days < 0 else ('warning' if days <= 3 else 'muted')
            except Exception:
                t['days_left'] = None
                t['deadline_class'] = 'muted'
        else:
            t['days_left'] = None
            t['deadline_class'] = 'muted'
    emp_tasks.sort(key=lambda x: (x.get('status') == 'Done', x.get('deadline', '9999')))
    return render_template('employee_detail.html', employee=emp, tasks=emp_tasks)

# ─── SETTINGS ─────────────────────────────────────────────────────────────────

@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    s = load('settings')
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'password':
            current = request.form.get('current_password', '')
            new_pw  = request.form.get('new_password', '')
            confirm = request.form.get('confirm_password', '')
            if hashlib.sha256(current.encode()).hexdigest() != s.get('password_hash', ''):
                flash('Current password is incorrect.', 'danger')
            elif new_pw != confirm:
                flash('New passwords do not match.', 'danger')
            elif len(new_pw) < 6:
                flash('Password must be at least 6 characters.', 'danger')
            else:
                s['password_hash'] = hashlib.sha256(new_pw.encode()).hexdigest()
                save('settings', s)
                flash('Password updated successfully.', 'success')
        elif action == 'smtp':
            s.update({
                'smtp_host': request.form.get('smtp_host', ''),
                'smtp_port': int(request.form.get('smtp_port', 587)),
                'smtp_user': request.form.get('smtp_user', ''),
                'smtp_password': request.form.get('smtp_password', s.get('smtp_password', '')),
                'smtp_from': request.form.get('smtp_from', ''),
            })
            save('settings', s)
            flash('SMTP settings saved.', 'success')
        elif action == 'general':
            s.update({
                'company_name': request.form.get('company_name', 'Webry CRM'),
                'due_days': int(request.form.get('due_days', 30)),
            })
            save('settings', s)
            flash('General settings saved.', 'success')
    return render_template('settings.html', settings=s)

@app.route('/settings/test-email', methods=['POST'])
@login_required
def test_email():
    s = load('settings')
    to_addr = s.get('smtp_from') or s.get('smtp_user', '')
    if not to_addr:
        flash('No sender address configured.', 'warning')
        return redirect(url_for('settings'))
    ok, msg = send_email(to_addr, 'Webry CRM – Test Email',
                         '<h2>Test Email</h2><p>SMTP is working correctly!</p>', s)
    flash(msg, 'success' if ok else 'danger')
    return redirect(url_for('settings'))

# ─── STATIC / PWA ─────────────────────────────────────────────────────────────

@app.route('/manifest.json')
def manifest():
    return send_from_directory('static', 'manifest.json')

@app.route('/sw.js')
def service_worker():
    return send_from_directory('static', 'sw.js',
                               mimetype='application/javascript')

if __name__ == '__main__':
    app.run(debug=True, port=5000)
