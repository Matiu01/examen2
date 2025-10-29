from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3, os
from datetime import datetime

app = Flask(__name__, template_folder="templates", static_folder="static")
app.secret_key = "clave_blog"

DB_NAME = "blog.db"

# ---------------- CONEXIÓN BD ----------------
def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def ensure_db():
    """Crea tablas si no existen y añade la columna 'author' si faltara (migración suave)."""
    if not os.path.exists(DB_NAME):
        open(DB_NAME, "a").close()
    conn = get_db()

    # Tabla users
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password_hash TEXT,
            created_at TEXT
        )
    """)

    # Tabla posts con 'author'
    conn.execute("""
        CREATE TABLE IF NOT EXISTS posts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            content TEXT,
            author TEXT,
            user_id INTEGER,
            created_at TEXT,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    # Si ya existía sin 'author', agregar la columna
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(posts)").fetchall()]
    if "author" not in cols:
        conn.execute("ALTER TABLE posts ADD COLUMN author TEXT")

    conn.commit()
    conn.close()

# ---------------- REGISTRO ----------------
@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = generate_password_hash(request.form["password"])
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?,?,?)",
                (username, password, datetime.now().isoformat(timespec="seconds"))
            )
            conn.commit()
            flash("Usuario registrado correctamente", "success")
            return redirect(url_for("login"))
        except Exception as e:
            flash("El usuario ya existe", "danger")
        finally:
            conn.close()
    return render_template("register.html")

# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()
        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            return redirect(url_for("dashboard"))
        flash("Credenciales incorrectas", "danger")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada", "info")
    return redirect(url_for("login"))

# ---------------- PÁGINA PRINCIPAL ----------------
@app.route("/")
def index():
    conn = get_db()
    # Puedes usar el author guardado o JOIN; aquí muestro ambas opciones con preferencia a posts.author
    posts = conn.execute("""
        SELECT p.id,
               p.title,
               p.content,
               COALESCE(p.author, u.username) AS author,
               p.created_at
        FROM posts p
        LEFT JOIN users u ON p.user_id = u.id
        ORDER BY p.created_at DESC
    """).fetchall()
    conn.close()
    return render_template("index.html", posts=posts)

# ---------------- POSTS POR AUTOR (opcional) ----------------
@app.route("/autor/<string:username>")
def posts_por_autor(username):
    conn = get_db()
    posts = conn.execute("""
        SELECT p.id, p.title, p.content, p.created_at, COALESCE(p.author, u.username) AS author
        FROM posts p
        JOIN users u ON p.user_id = u.id
        WHERE COALESCE(p.author, u.username) = ?
        ORDER BY p.created_at DESC
    """, (username,)).fetchall()
    conn.close()
    return render_template("autor_posts.html", posts=posts, username=username)

# ---------------- DASHBOARD ----------------
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    posts = conn.execute("""
        SELECT id, title, content, author, created_at
        FROM posts
        WHERE user_id=?
        ORDER BY created_at DESC
    """, (session["user_id"],)).fetchall()
    conn.close()
    return render_template("dashboard.html", posts=posts, user=session["username"])

# ---------------- NUEVO POST ----------------
@app.route("/post/new", methods=["POST"])
def nuevo_post():
    if "user_id" in session:
        title = (request.form.get("title") or "").strip()
        content = (request.form.get("content") or "").strip()
        # Aceptamos name="author" o "autor" del form; si viene vacío, tomamos el usuario en sesión
        author = (request.form.get("author") or request.form.get("autor") or session.get("username") or "").strip()

        if not title or not content:
            flash("Título y contenido son obligatorios", "warning")
            return redirect(url_for("dashboard"))

        conn = get_db()
        conn.execute("""
            INSERT INTO posts (title, content, author, user_id, created_at)
            VALUES (?,?,?,?,?)
        """, (title, content, author, session["user_id"], datetime.now().isoformat(timespec="seconds")))
        conn.commit()
        conn.close()
        flash("Publicación creada", "success")
    return redirect(url_for("dashboard"))

# ---------------- EDITAR POST ----------------
@app.route("/post/edit/<int:id>", methods=["GET","POST"])
def editar_post(id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    post = conn.execute("SELECT * FROM posts WHERE id=? AND user_id=?", (id, session["user_id"])).fetchone()
    if not post:
        conn.close()
        flash("Post no encontrado", "warning")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        title = (request.form.get("title") or "").strip()
        content = (request.form.get("content") or "").strip()
        author = (request.form.get("author") or request.form.get("autor") or post["author"] or session["username"]).strip()
        conn.execute("UPDATE posts SET title=?, content=?, author=? WHERE id=?", (title, content, author, id))
        conn.commit()
        conn.close()
        flash("Publicación actualizada", "success")
        return redirect(url_for("dashboard"))

    conn.close()
    return render_template("edit_post.html", post=post)

# ---------------- ELIMINAR POST ----------------
@app.route("/post/delete/<int:id>")
def eliminar_post(id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    conn = get_db()
    conn.execute("DELETE FROM posts WHERE id=? AND user_id=?", (id, session["user_id"]))
    conn.commit()
    conn.close()
    flash("Publicación eliminada", "info")
    return redirect(url_for("dashboard"))

# ---------------- MAIN ----------------
if __name__ == "__main__":
    ensure_db()
    app.run(debug=True, port=5841)
