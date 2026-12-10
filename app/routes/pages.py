import hmac
from functools import wraps
from flask import Blueprint, Response, render_template, request
from app.config import Config
from app.models import CompletedPayout
from app.utils import is_demo_mode

pages_bp = Blueprint("pages", __name__)

def require_admin(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth = request.authorization
        valid_user = auth and hmac.compare_digest(auth.username, Config.ADMIN_USERNAME)
        valid_pass = auth and hmac.compare_digest(auth.password, Config.ADMIN_PASSWORD)
        if not (valid_user and valid_pass):
            return Response(
                "Authentication required",
                401,
                {"WWW-Authenticate": 'Basic realm="SupplierPay Ledger"'},
            )
        return f(*args, **kwargs)
    return decorated

@pages_bp.get("/")
def index():
    return render_template("index.html", default_demo=is_demo_mode(False))

@pages_bp.get("/ledger")
@require_admin
def ledger():
    payouts = CompletedPayout.query.order_by(CompletedPayout.id.desc()).all()
    total_sats = sum(p.amount_sats for p in payouts)
    return render_template("ledger.html", payouts=payouts, total_sats=total_sats)