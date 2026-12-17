from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from functools import wraps

app = Flask(__name__)

# Secret key for login sessions
app.secret_key = "inventory-management-secret-key"

DATABASE = "inventory.db"


# =========================================================
# DATABASE CONNECTION
# =========================================================

def get_db_connection():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


# =========================================================
# CREATE DATABASE TABLES
# =========================================================

def create_tables():

    connection = get_db_connection()

    # Users table
    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    # Categories table
    connection.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    """)

    # Products table
    connection.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0,
            min_stock INTEGER NOT NULL DEFAULT 5,
            description TEXT,
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    """)

    # Stock transactions table
    connection.execute("""
        CREATE TABLE IF NOT EXISTS stock_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            transaction_type TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    """)

    # Create default admin
    existing_user = connection.execute(
        "SELECT * FROM users WHERE username = ?",
        ("admin",)
    ).fetchone()

    if existing_user is None:

        connection.execute(
            """
            INSERT INTO users (username, password)
            VALUES (?, ?)
            """,
            ("admin", "admin123")
        )

    connection.commit()
    connection.close()


# =========================================================
# LOGIN REQUIRED DECORATOR
# =========================================================

def login_required(function):

    @wraps(function)
    def decorated_function(*args, **kwargs):

        if "user_id" not in session:
            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return decorated_function


# =========================================================
# LOGIN
# =========================================================

@app.route("/", methods=["GET", "POST"])
def login():

    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        username = request.form["username"]
        password = request.form["password"]

        connection = get_db_connection()

        user = connection.execute(
            """
            SELECT * FROM users
            WHERE username = ? AND password = ?
            """,
            (username, password)
        ).fetchone()

        connection.close()

        if user:

            session["user_id"] = user["id"]
            session["username"] = user["username"]

            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


# =========================================================
# LOGOUT
# =========================================================

@app.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("login"))


# =========================================================
# DASHBOARD
# =========================================================

@app.route("/dashboard")
@login_required
def dashboard():

    connection = get_db_connection()

    total_products = connection.execute(
        "SELECT COUNT(*) AS count FROM products"
    ).fetchone()["count"]

    total_categories = connection.execute(
        "SELECT COUNT(*) AS count FROM categories"
    ).fetchone()["count"]

    total_stock = connection.execute(
        "SELECT COALESCE(SUM(quantity), 0) AS total FROM products"
    ).fetchone()["total"]

    low_stock = connection.execute(
        """
        SELECT COUNT(*) AS count
        FROM products
        WHERE quantity <= min_stock
        """
    ).fetchone()["count"]

    recent_products = connection.execute(
        """
        SELECT
            products.*,
            categories.name AS category_name
        FROM products
        JOIN categories
        ON products.category_id = categories.id
        ORDER BY products.id DESC
        LIMIT 5
        """
    ).fetchall()

    connection.close()

    return render_template(
        "dashboard.html",
        total_products=total_products,
        total_categories=total_categories,
        total_stock=total_stock,
        low_stock=low_stock,
        recent_products=recent_products
    )


# =========================================================
# PRODUCTS - VIEW / SEARCH
# =========================================================

@app.route("/products")
@login_required
def products():

    search = request.args.get("search", "").strip()

    connection = get_db_connection()

    if search:

        products = connection.execute(
            """
            SELECT
                products.*,
                categories.name AS category_name
            FROM products
            JOIN categories
            ON products.category_id = categories.id
            WHERE products.name LIKE ?
            OR categories.name LIKE ?
            ORDER BY products.id DESC
            """,
            (f"%{search}%", f"%{search}%")
        ).fetchall()

    else:

        products = connection.execute(
            """
            SELECT
                products.*,
                categories.name AS category_name
            FROM products
            JOIN categories
            ON products.category_id = categories.id
            ORDER BY products.id DESC
            """
        ).fetchall()

    connection.close()

    return render_template(
        "products.html",
        products=products,
        search=search
    )


# =========================================================
# ADD PRODUCT
# =========================================================

@app.route("/products/add", methods=["GET", "POST"])
@login_required
def add_product():

    connection = get_db_connection()

    categories = connection.execute(
        "SELECT * FROM categories ORDER BY name"
    ).fetchall()

    if request.method == "POST":

        name = request.form["name"].strip()
        category_id = request.form["category_id"]
        price = request.form["price"]
        quantity = request.form["quantity"]
        min_stock = request.form["min_stock"]
        description = request.form["description"].strip()

        if not name:
            flash("Product name is required.", "error")
            connection.close()

            return render_template(
                "add_product.html",
                categories=categories
            )

        connection.execute(
            """
            INSERT INTO products
            (
                name,
                category_id,
                price,
                quantity,
                min_stock,
                description
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                category_id,
                price,
                quantity,
                min_stock,
                description
            )
        )

        connection.commit()
        connection.close()

        flash("Product added successfully.", "success")

        return redirect(url_for("products"))

    connection.close()

    return render_template(
        "add_product.html",
        categories=categories
    )


# =========================================================
# EDIT PRODUCT
# =========================================================

@app.route("/products/edit/<int:product_id>", methods=["GET", "POST"])
@login_required
def edit_product(product_id):

    connection = get_db_connection()

    product = connection.execute(
        "SELECT * FROM products WHERE id = ?",
        (product_id,)
    ).fetchone()

    categories = connection.execute(
        "SELECT * FROM categories ORDER BY name"
    ).fetchall()

    if product is None:

        connection.close()

        flash("Product not found.", "error")

        return redirect(url_for("products"))

    if request.method == "POST":

        name = request.form["name"]
        category_id = request.form["category_id"]
        price = request.form["price"]
        quantity = request.form["quantity"]
        min_stock = request.form["min_stock"]
        description = request.form["description"]

        connection.execute(
            """
            UPDATE products
            SET
                name = ?,
                category_id = ?,
                price = ?,
                quantity = ?,
                min_stock = ?,
                description = ?
            WHERE id = ?
            """,
            (
                name,
                category_id,
                price,
                quantity,
                min_stock,
                description,
                product_id
            )
        )

        connection.commit()
        connection.close()

        flash("Product updated successfully.", "success")

        return redirect(url_for("products"))

    connection.close()

    return render_template(
        "edit_product.html",
        product=product,
        categories=categories
    )


# =========================================================
# DELETE PRODUCT
# =========================================================

@app.route("/products/delete/<int:product_id>")
@login_required
def delete_product(product_id):

    connection = get_db_connection()

    connection.execute(
        "DELETE FROM stock_transactions WHERE product_id = ?",
        (product_id,)
    )

    connection.execute(
        "DELETE FROM products WHERE id = ?",
        (product_id,)
    )

    connection.commit()
    connection.close()

    flash("Product deleted successfully.", "success")

    return redirect(url_for("products"))


# =========================================================
# CATEGORIES
# =========================================================

@app.route("/categories")
@login_required
def categories():

    connection = get_db_connection()

    categories = connection.execute(
        """
        SELECT
            categories.*,
            COUNT(products.id) AS product_count
        FROM categories
        LEFT JOIN products
        ON categories.id = products.category_id
        GROUP BY categories.id
        ORDER BY categories.name
        """
    ).fetchall()

    connection.close()

    return render_template(
        "categories.html",
        categories=categories
    )


# =========================================================
# ADD CATEGORY
# =========================================================

@app.route("/categories/add", methods=["GET", "POST"])
@login_required
def add_category():

    if request.method == "POST":

        name = request.form["name"].strip()

        if not name:

            flash("Category name is required.", "error")

            return render_template("add_category.html")

        connection = get_db_connection()

        existing = connection.execute(
            "SELECT * FROM categories WHERE LOWER(name) = LOWER(?)",
            (name,)
        ).fetchone()

        if existing:

            connection.close()

            flash("Category already exists.", "error")

            return render_template("add_category.html")

        connection.execute(
            "INSERT INTO categories (name) VALUES (?)",
            (name,)
        )

        connection.commit()
        connection.close()

        flash("Category added successfully.", "success")

        return redirect(url_for("categories"))

    return render_template("add_category.html")


# =========================================================
# DELETE CATEGORY
# =========================================================

@app.route("/categories/delete/<int:category_id>")
@login_required
def delete_category(category_id):

    connection = get_db_connection()

    product_count = connection.execute(
        """
        SELECT COUNT(*) AS count
        FROM products
        WHERE category_id = ?
        """,
        (category_id,)
    ).fetchone()["count"]

    if product_count > 0:

        connection.close()

        flash(
            "Cannot delete a category that contains products.",
            "error"
        )

        return redirect(url_for("categories"))

    connection.execute(
        "DELETE FROM categories WHERE id = ?",
        (category_id,)
    )

    connection.commit()
    connection.close()

    flash("Category deleted successfully.", "success")

    return redirect(url_for("categories"))


# =========================================================
# STOCK MANAGEMENT
# =========================================================

@app.route("/stock", methods=["GET", "POST"])
@login_required
def stock():

    connection = get_db_connection()

    products = connection.execute(
        """
        SELECT
            products.*,
            categories.name AS category_name
        FROM products
        JOIN categories
        ON products.category_id = categories.id
        ORDER BY products.name
        """
    ).fetchall()

    if request.method == "POST":

        product_id = request.form["product_id"]
        transaction_type = request.form["transaction_type"]
        quantity = int(request.form["quantity"])

        if quantity <= 0:

            connection.close()

            flash("Quantity must be greater than zero.", "error")

            return redirect(url_for("stock"))

        product = connection.execute(
            "SELECT * FROM products WHERE id = ?",
            (product_id,)
        ).fetchone()

        if product is None:

            connection.close()

            flash("Product not found.", "error")

            return redirect(url_for("stock"))

        current_quantity = product["quantity"]

        if transaction_type == "IN":

            new_quantity = current_quantity + quantity

        else:

            if quantity > current_quantity:

                connection.close()

                flash(
                    "Stock out quantity cannot exceed available stock.",
                    "error"
                )

                return redirect(url_for("stock"))

            new_quantity = current_quantity - quantity

        connection.execute(
            """
            UPDATE products
            SET quantity = ?
            WHERE id = ?
            """,
            (new_quantity, product_id)
        )

        connection.execute(
            """
            INSERT INTO stock_transactions
            (
                product_id,
                transaction_type,
                quantity
            )
            VALUES (?, ?, ?)
            """,
            (
                product_id,
                transaction_type,
                quantity
            )
        )

        connection.commit()
        connection.close()

        flash("Stock updated successfully.", "success")

        return redirect(url_for("stock"))

    connection.close()

    return render_template(
        "stock.html",
        products=products
    )


# =========================================================
# RUN APPLICATION
# =========================================================

if __name__ == "__main__":

    create_tables()

    app.run(debug=True)