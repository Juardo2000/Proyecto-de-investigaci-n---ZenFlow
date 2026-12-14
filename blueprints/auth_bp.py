import mysql.connector
from flask import Blueprint, render_template, session, redirect, url_for, request, flash, current_app
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature
from werkzeug.security import generate_password_hash, check_password_hash
from utils.db import get_db_connection
from agents.notificador import notificar_verificacion_registro

auth_bp = Blueprint("auth", __name__)


def _get_serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.secret_key)


def _obtener_shalas() -> list[dict]:
    """Obtiene la lista de shalas registradas para el selector de instructores."""
    conexion = get_db_connection()
    if not conexion:
        return []
    cursor = conexion.cursor(dictionary=True)
    try:
        cursor.execute("SELECT rif, nombre_shala FROM shalas ORDER BY nombre_shala ASC")
        return cursor.fetchall()
    except mysql.connector.Error:
        return []
    finally:
        cursor.close()
        conexion.close()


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
            # CASO 1: REGISTRO DE NUEVO USUARIO (YOGUI, INSTRUCTOR O SHALA)
            if action_type == "register":
                nombre = (request.form.get("nombre") or "").strip()
                apellido = (request.form.get("apellido") or "").strip()
                cedula = (request.form.get("cedula") or "").strip().upper()
                telefono = (request.form.get("telefono") or "").strip()
                confirm_password = request.form.get("confirm_password") or ""
                tipo_cuenta = (request.form.get("tipo_cuenta") or "yogui").strip().lower()

                if tipo_cuenta not in ("yogui", "instructor", "shala"):
                    flash("Tipo de cuenta no válido.", "danger")
                    return redirect(url_for("auth.login"))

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

                # Validaciones específicas para Instructor
                if tipo_cuenta == "instructor":
                    especialidad = (request.form.get("especialidad") or "").strip()
                    certificacion = (request.form.get("certificacion") or "").strip()
                    anos_exp_raw = (request.form.get("anos_experiencia") or "").strip()
                    rif_shala = (request.form.get("rif_shala") or "").strip().upper() or None
                    biografia = (request.form.get("biografia") or "").strip() or None

                    if not all([especialidad, certificacion, anos_exp_raw]):
                        flash("Completa especialidad, certificación y años de experiencia.", "danger")
                        return redirect(url_for("auth.login"))

                    try:
                        anos_experiencia = int(anos_exp_raw)
                        if anos_experiencia < 0 or anos_experiencia > 60:
                            raise ValueError
                    except ValueError:
                        flash("Ingresa un número válido en años de experiencia.", "danger")
                        return redirect(url_for("auth.login"))

                    if rif_shala:
                        cursor.execute("SELECT rif FROM shalas WHERE rif = %s", (rif_shala,))
                        if not cursor.fetchone():
                            flash("La Shala seleccionada no existe.", "danger")
                            return redirect(url_for("auth.login"))

                # Validaciones específicas para Shala
                nombre_shala = None
                if tipo_cuenta == "shala":
                    rif = (request.form.get("rif") or "").strip().upper()
                    nombre_shala = (request.form.get("nombre_shala") or "").strip()
                    direccion = (request.form.get("direccion") or "").strip()
                    telefono_contacto = (request.form.get("telefono_contacto") or "").strip()
                    correo_contacto = (request.form.get("correo_contacto") or "").strip().lower()
                    descripcion = (request.form.get("descripcion") or "").strip() or None

                    if not all([rif, nombre_shala, direccion, telefono_contacto, correo_contacto]):
                        flash("Completa todos los campos obligatorios de la Shala.", "danger")
                        return redirect(url_for("auth.login"))

                    cursor.execute(
                        "SELECT rif, correo_contacto FROM shalas WHERE rif = %s OR correo_contacto = %s",
                        (rif, correo_contacto),
                    )
                    if cursor.fetchone():
                        flash("El RIF o el correo de contacto de la Shala ya están registrados.", "danger")
                        return redirect(url_for("auth.login"))

                password_hash = generate_password_hash(password)

                # Inserción atómica
                cursor.execute(
                    """
                    INSERT INTO usuarios (nombre, apellido, cedula, telefono, correo, password, rol)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (nombre, apellido, cedula, telefono, correo, password_hash, tipo_cuenta),
                )

                if tipo_cuenta == "instructor":
                    cursor.execute(
                        """
                        INSERT INTO instructores (
                            cedula, rif_shala, especialidad, certificacion, anos_experiencia, biografia
                        )
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (cedula, rif_shala, especialidad, certificacion, anos_experiencia, biografia),
                    )
                elif tipo_cuenta == "shala":
                    cursor.execute(
                        """
                        INSERT INTO shalas (
                            rif, cedula_encargado, nombre_shala, direccion,
                            telefono_contacto, correo_contacto, descripcion
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            rif,
                            cedula,
                            nombre_shala,
                            direccion,
                            telefono_contacto,
                            correo_contacto,
                            descripcion,
                        ),
                    )

                conexion.commit()

                # Generar token y disparar el Agente Notificador
                token = _get_serializer().dumps(correo, salt="verificacion-correo")
                enlace = url_for("auth.verificar_correo", token=token, _external=True)

                enviado = notificar_verificacion_registro(
                    destinatario=correo,
                    nombre=nombre,
                    rol=tipo_cuenta,
                    enlace_verificacion=enlace,
                    nombre_shala=nombre_shala,
                )

                if enviado:
                    flash("¡Registro exitoso! Revisa tu correo para verificar tu cuenta.", "success")
                else:
                    flash(
                        "Cuenta registrada, pero hubo un problema enviando el correo de verificación. Revisa la consola del servidor.",
                        "warning",
                    )
                return redirect(url_for("auth.login"))

            # CASO 2: INICIO DE SESIÓN
            elif action_type == "login":
                cursor.execute("SELECT * FROM usuarios WHERE correo = %s", (correo,))
                usuario = cursor.fetchone()

                if usuario and check_password_hash(usuario["password"], password):
                    if not usuario.get("verificado"):
                        flash("Debes verificar tu correo antes de iniciar sesión.", "warning")
                        return redirect(url_for("auth.login"))

                    session["login"] = "true"
                    session["nombre"] = usuario["nombre"]
                    session["cedula"] = usuario["cedula"]

                    rol = usuario.get("rol", "yogui")
                    session["is_yogui"] = "true" if rol == "yogui" else "false"
                    session["is_instructor"] = "true" if rol == "instructor" else "false"
                    session["is_shala"] = "true" if rol == "shala" else "false"
                    session["is_admin"] = "true" if rol == "admin" else "false"

                    flash(f"¡Bienvenido de nuevo, {usuario['nombre']}!", "success")
                    return redirect(url_for("main.index"))

                flash("Correo o contraseña incorrectos.", "danger")
                return redirect(url_for("auth.login"))

        except mysql.connector.Error as err:
            conexion.rollback()
            flash(f"Error al procesar la solicitud en base de datos: {err}", "danger")
            return redirect(url_for("auth.login"))

        finally:
            cursor.close()
            conexion.close()

    shalas = _obtener_shalas()
    return render_template("login.html", shalas=shalas)


@auth_bp.route("/verificar/<token>")
def verificar_correo(token):
    try:
        correo = _get_serializer().loads(token, salt="verificacion-correo", max_age=3600)
    except SignatureExpired:
        flash("El enlace de verificación expiró. Solicita uno nuevo.", "danger")
        return redirect(url_for("auth.login"))
    except BadSignature:
        flash("El enlace de verificación no es válido.", "danger")
        return redirect(url_for("auth.login"))

    conexion = get_db_connection()
    if not conexion:
        flash("Error de conexión con la base de datos.", "danger")
        return redirect(url_for("auth.login"))

    cursor = conexion.cursor()
    try:
        cursor.execute("UPDATE usuarios SET verificado = TRUE WHERE correo = %s", (correo,))
        conexion.commit()
        flash("¡Correo verificado con éxito! Ya puedes iniciar sesión.", "success")
    except mysql.connector.Error as err:
        conexion.rollback()
        flash(f"No se pudo verificar la cuenta: {err}", "danger")
    finally:
        cursor.close()
        conexion.close()

    return redirect(url_for("auth.login"))


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return "", 200