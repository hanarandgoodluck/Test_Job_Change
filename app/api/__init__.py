from .collect import bp as collect_bp
from .companies import bp as companies_bp
from .jobs import bp as jobs_bp
from .market import bp as market_bp
from .monitor import bp as monitor_bp
from .offers import bp as offers_bp
from .overview import bp as overview_bp
from .resumes import bp as resumes_bp
from .scores import bp as scores_bp
from .system import bp as system_bp


def register_blueprints(app) -> None:
    app.register_blueprint(system_bp, url_prefix="/api/system")
    app.register_blueprint(collect_bp, url_prefix="/api/collect")
    app.register_blueprint(monitor_bp, url_prefix="/api/monitor")
    app.register_blueprint(scores_bp, url_prefix="/api")
    app.register_blueprint(market_bp, url_prefix="/api")
    app.register_blueprint(overview_bp, url_prefix="/api")
    app.register_blueprint(jobs_bp, url_prefix="/api")
    app.register_blueprint(companies_bp, url_prefix="/api")
    app.register_blueprint(offers_bp, url_prefix="/api")
    app.register_blueprint(resumes_bp, url_prefix="/api")