from flask import Blueprint, jsonify, request
from app import limiter
from app.models import record_payout_once
from app.services.demo import demo_banks, demo_mark_paid, demo_quote, demo_status, demo_verify_account
from app.services.mavapay import real_banks, real_quote, real_status, real_verify_account
from app.utils import is_demo_mode

api_bp = Blueprint("api", __name__, url_prefix="/api")

@api_bp.get("/banks")
def get_banks():
    currency = request.args.get("currency", "ZAR").upper()
    fn = demo_banks if is_demo_mode(request.args.get("demo") == "true") else real_banks
    payload, status = fn(currency)
    return jsonify(payload), status

@api_bp.post("/verify-account")
@limiter.limit("10 per minute")
def verify_account():
    body = request.get_json(silent=True) or {}
    fn = demo_verify_account if is_demo_mode(bool(body.get("demo"))) else real_verify_account
    payload, status = fn(body)
    return jsonify(payload), status

@api_bp.post("/quote")
@limiter.limit("10 per minute")
def create_quote():
    body = request.get_json(silent=True) or {}
    fn = demo_quote if is_demo_mode(bool(body.get("demo"))) else real_quote
    payload, status = fn(body)
    return jsonify(payload), status

@api_bp.post("/demo/pay/<tx_hash>")
def trigger_demo_pay(tx_hash: str):
    if not is_demo_mode(True):
        return jsonify({"error": "Not available in production"}), 403
    if demo_mark_paid(tx_hash):
        return jsonify({"ok": True})
    return jsonify({"error": "Unknown demo hash"}), 404

@api_bp.get("/status/<tx_hash>")
def get_status(tx_hash: str):
    payload, status = demo_status(tx_hash) if tx_hash.startswith("demo_") else real_status(tx_hash)
    if status == 200 and payload.get("state") == "complete":
        record_payout_once(tx_hash)
    return jsonify(payload), status