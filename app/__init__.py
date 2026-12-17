from flask import Flask


def create_app():
    """Build and configure the Flask application."""
    from .web.presentation import human
    from .auth.routes import auth_blueprint
    from .library.routes import library_blueprint
    from .streaming.routes import streaming_blueprint

    app = Flask(__name__)
    app.add_template_filter(human, "human")
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(library_blueprint)
    app.register_blueprint(streaming_blueprint)
    return app
