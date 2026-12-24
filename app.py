import math
import os
import secrets

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
import hmac

app = Flask(__name__)
secret_key = os.environ.get("SECRET_KEY")
if not secret_key:
    raise RuntimeError("Set the SECRET_KEY environment variable before starting the app.")

app.config.update(
    SECRET_KEY=secret_key,
    SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", "sqlite:///bank.db"),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    MAX_CONTENT_LENGTH=1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "true").lower() == "true",
)
db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)


class Account(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    acc_no = db.Column(db.Integer, nullable=False)
    balance = db.Column(db.Float, nullable=False, default=0)
    type = db.Column(db.String(20), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)


class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    acc_no = db.Column(db.Integer, nullable=False)
    type = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)


def is_logged_in():
    return isinstance(session.get("user_id"), int)


@app.before_request
def protect_post_requests():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    if request.method == "POST":
        supplied = request.form.get("csrf_token", "")
        expected = session.get("csrf_token", "")
        if not supplied or not expected or not hmac.compare_digest(supplied, expected):
            abort(400, description="Invalid or missing CSRF token.")


def positive_amount(raw_value):
    try:
        amount = float(raw_value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(amount) or amount <= 0:
        return None
    return round(amount, 2)


@app.errorhandler(413)
def request_too_large(_error):
    flash("The submitted form is too large.", "error")
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        valid_password = False
        if user:
            try:
                valid_password = check_password_hash(user.password, password)
            except (ValueError, TypeError):
                valid_password = False
            # Upgrade legacy plaintext passwords after a successful legacy login.
            if not valid_password and hmac.compare_digest(user.password, password):
                user.password = generate_password_hash(password)
                db.session.commit()
                valid_password = True
        if user and valid_password:
            session.clear()
            session["user_id"] = user.id
            session["csrf_token"] = secrets.token_urlsafe(32)
            flash("Login successful!", "success")
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "error")
    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not 3 <= len(username) <= 50 or len(password) < 10:
            flash("Use a username of 3–50 characters and a password of at least 10 characters.", "error")
            return redirect(url_for("signup"))
        if User.query.filter_by(username=username).first():
            flash("Username already exists.", "error")
            return redirect(url_for("signup"))
        db.session.add(User(username=username, password=generate_password_hash(password)))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Username already exists.", "error")
            return redirect(url_for("signup"))
        flash("Signup successful. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("signup.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    if not is_logged_in():
        return redirect(url_for("login"))
    accounts = Account.query.filter_by(user_id=session["user_id"]).all()
    return render_template("dashboard.html", accounts=accounts)


@app.route("/create", methods=["GET", "POST"])
def create():
    if not is_logged_in():
        return redirect(url_for("login"))
    if request.method == "POST":
        try:
            acc_no = int(request.form.get("acc_no", ""))
            balance = float(request.form.get("balance", ""))
        except (TypeError, ValueError):
            flash("Enter a valid account number and balance.", "error")
            return redirect(url_for("create"))
        account_type = request.form.get("type", "").lower()
        if acc_no <= 0 or not math.isfinite(balance) or balance < 0 or account_type not in {"savings", "checking"}:
            flash("Invalid account details.", "error")
            return redirect(url_for("create"))
        if Account.query.filter_by(acc_no=acc_no, user_id=session["user_id"]).first():
            flash("That account number already exists in your profile.", "error")
            return redirect(url_for("create"))
        db.session.add(Account(acc_no=acc_no, balance=round(balance, 2), type=account_type, user_id=session["user_id"]))
        db.session.commit()
        flash("Account created successfully!", "success")
        return redirect(url_for("dashboard"))
    return render_template("create.html")


def process_transaction(kind):
    if not is_logged_in():
        return redirect(url_for("login"))
    account_number = request.form.get("acc_no", "")
    account = Account.query.filter_by(acc_no=account_number, user_id=session["user_id"]).first()
    amount = positive_amount(request.form.get("amount"))
    if not account:
        flash("Account not found.", "error")
        return redirect(url_for(kind))
    if amount is None:
        flash("Enter an amount greater than zero.", "error")
        return redirect(url_for(kind))
    if kind == "withdraw":
        remaining = account.balance - amount
        if account.type == "savings" and remaining < 500:
            flash("Minimum balance ₹500 required.", "error")
            return redirect(url_for(kind))
        if account.type == "checking" and remaining < -1000:
            flash("Overdraft limit ₹1000 exceeded.", "error")
            return redirect(url_for(kind))
        account.balance = round(remaining, 2)
        transaction_type = "Withdraw"
    else:
        account.balance = round(account.balance + amount, 2)
        transaction_type = "Deposit"
    db.session.add(Transaction(acc_no=account.acc_no, type=transaction_type, amount=amount, user_id=session["user_id"]))
    db.session.commit()
    flash(f"{transaction_type} successful!", "success")
    return redirect(url_for("dashboard"))


@app.route("/deposit", methods=["GET", "POST"])
def deposit():
    if not is_logged_in():
        return redirect(url_for("login"))
    if request.method == "POST":
        return process_transaction("deposit")
    return render_template("deposit.html")


@app.route("/withdraw", methods=["GET", "POST"])
def withdraw():
    if not is_logged_in():
        return redirect(url_for("login"))
    if request.method == "POST":
        return process_transaction("withdraw")
    return render_template("withdraw.html")


@app.route("/history")
def history():
    if not is_logged_in():
        return redirect(url_for("login"))
    transactions = Transaction.query.filter_by(user_id=session["user_id"]).order_by(Transaction.id.desc()).all()
    return render_template("history.html", transactions=transactions)


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
