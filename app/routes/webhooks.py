from flask import Blueprint, jsonify, request
from app.config import Config
from app.models import record_payout_once
from app.services.mavapay import verify_webhook_signature

webhooks_bp = Blueprint("webhooks", __name__, url_prefix="/api/webhook")

@webhooks_bp.post("/mavapay")
def mavapay_webhook():
    signature = request.headers.get("X-Mavapay-Signature", "")
    if not verify_webhook_signature(request.get_data(), signature):
        return jsonify({"error": "Invalid signature"}), 401

    event = request.get_json(silent=True) or {}
    data = event.get("data", event)
    state = str(data.get("status") or data.get("state") or "").lower()
    tx_hash = str(data.get("hash") or data.get("id") or "")
    settlement_ref = str(data.get("reference") or data.get("sessionId") or tx_hash)

    if state in Config.COMPLETE_STATES and tx_hash:
        record_payout_once(tx_hash, settlement_ref=settlement_ref)

    return jsonify({"received": True}), 200