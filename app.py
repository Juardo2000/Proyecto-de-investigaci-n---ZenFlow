import os
from dotenv import load_dotenv
from flask import Flask
from blueprints.main_bp import main_bp
from blueprints.auth_bp import auth_bp

load_dotenv()


def create_app():
    app = Flask(__name__)
    app.secret_key = os.getenv("SECRET_KEY", "clave_secreta_zenflow_2026")

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)