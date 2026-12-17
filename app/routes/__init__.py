from ..auth.routes import auth_blueprint
from ..library.routes import library_blueprint
from ..streaming.routes import streaming_blueprint


def register_routes(app):
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(library_blueprint)
    app.register_blueprint(streaming_blueprint)
