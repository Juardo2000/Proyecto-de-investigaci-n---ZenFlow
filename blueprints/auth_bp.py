from flask import Blueprint, render_template, session, redirect, url_for, request, flash
from werkzeug.security import generate_password_hash, check_password_hash
from utils.db import get_db_connection

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        action_type = request.form.get("action_type")
        correo = (request.form.get("correo") or "").strip().lower()
        password = request.form.get("password") or ""

        conexion = get_db_connection()
        if not conexion:
            flash("Error de conexión con la base de datos", "danger")
            return redirect(url_for("auth.login"))

        cursor = conexion.cursor(dictionary=True)
        try:
            # CASO 1: REGISTRO DE NUEVO USUARIO
            if action_type == "register":
                nombre = (request.form.get("nombre") or "").strip()
                apellido = (request.form.get("apellido") or "").strip()
                cedula = (request.form.get("cedula") or "").strip().upper()
                telefono = (request.form.get("telefono") or "").strip()
                confirm_password = request.form.get("confirm_password") or ""

                if password != confirm_password:
                    flash("Las contraseñas no coinciden.", "danger")
                    return redirect(url_for("auth.login"))

                cursor.execute(
                    "SELECT cedula, correo FROM usuarios WHERE correo = %s OR cedula = %s",
                    (correo, cedula),
                )
                if cursor.fetchone():
                    flash("El correo o la cédula ya se encuentran registrados.", "danger")
                    return redirect(url_for("auth.login"))

                password_hash = generate_password_hash(password)
                cursor.execute(
                    """
                    INSERT INTO usuarios (nombre, apellido, cedula, telefono, correo, password, rol)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (nombre, apellido, cedula, telefono, correo, password_hash, "yogui"),
                )
                conexion.commit()

                flash("¡Registro exitoso! Se ha simulado el envío del correo de verificación.", "success")
                return redirect(url_for("auth.login"))

            # CASO 2: INICIO DE SESIÓN
            elif action_type == "login":
                cursor.execute("SELECT * FROM usuarios WHERE correo = %s", (correo,))
                usuario = cursor.fetchone()

                if usuario and check_password_hash(usuario["password"], password):
                    session["login"] = "true"
                    session["nombre"] = usuario["nombre"]
                    session["cedula"] = usuario["cedula"]

                    rol = usuario.get("rol", "yogui")
                    session["is_yogui"] = "true" if rol == "yogui" else "false"
                    session["is_instructor"] = "true" if rol == "instructor" else "false"
                    session["is_admin"] = "true" if rol == "admin" else "false"

                    flash(f"¡Bienvenido de nuevo, {usuario['nombre']}!", "success")
                    return redirect(url_for("main.index"))

                flash("Correo o contraseña incorrectos.", "danger")
                return redirect(url_for("auth.login"))

        finally:
            cursor.close()
            conexion.close()

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return "", 200