import hashlib
import hmac
import logging
import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import requests

from app.config import Config
from app.models import Quote, db
from app.utils import generate_qr_base64, parse_positive_amount

logger = logging.getLogger(__name__)


def mavapay_request(
    method: str, endpoint: str, *, include_api_key: bool = True, **kwargs
) -> tuple[dict, int]:
    headers = kwargs.pop("headers", {})
    if include_api_key and Config.MAVAPAY_API_KEY:
        headers.setdefault("X-API-KEY", Config.MAVAPAY_API_KEY)
    headers.setdefault("Content-Type", "application/json")
    url = f"{Config.MAVAPAY_BASE_URL}/{endpoint.lstrip('/')}"
    try:
        resp = requests.request(
            method, url, headers=headers, timeout=Config.REQUEST_TIMEOUT, **kwargs
        )
        return resp.json(), resp.status_code
    except requests.RequestException as exc:
        logger.error("MavaPay request error: %s", exc)
        return {"error": "Upstream payment provider unavailable"}, 502
    except ValueError:
        return {"error": "Invalid response from payment provider"}, 502


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    if not Config.MAVAPAY_WEBHOOK_SECRET or not signature_header:
        return False
    expected = hmac.new(
        Config.MAVAPAY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def real_banks(currency: str) -> tuple[dict, int]:
    currency = currency.upper()

    country_codes = {
        "NGN": "NG",
        "ZAR": "ZA",
    }

    country = country_codes.get(currency)

    if not country:
        return {"error": "Bank codes are only supported for NGN and ZAR"}, 400

    return mavapay_request(
        "GET",
        "/bank/bankcode",
        include_api_key=False,
        params={"country": country},
    )


def real_verify_account(body: dict) -> tuple[dict, int]:
    currency = str(body.get("currency", "ZAR")).upper()
    if currency not in Config.SUPPORTED_CURRENCIES:
        return {"error": "Unsupported currency"}, 400
    payload = {
        "bankCode": str(body.get("bankCode", "")).strip(),
        "accountNumber": str(body.get("accountNumber", "")).strip(),
        "currency": currency,
    }
    if not payload["bankCode"] or not payload["accountNumber"]:
        return {"error": "bankCode and accountNumber are required"}, 400
    return mavapay_request("POST", "/verify-account", json=payload)


def real_quote(body: dict) -> tuple[dict, int]:
    amount = parse_positive_amount(body.get("amount"))
    currency = str(body.get("currency", "ZAR")).upper()
    if amount is None or currency not in Config.SUPPORTED_CURRENCIES:
        return {"error": "Invalid amount or unsupported currency"}, 400

    bank_code = str(body.get("bankCode", "")).strip()
    account_number = str(body.get("accountNumber", "")).strip()
    account_name = str(body.get("accountName", "Supplier")).strip()
    if not bank_code or not account_number or not account_name:
        return {"error": "bankCode, accountNumber and verified accountName are required"}, 400

    payload = {
        "amount": str(amount),
        "currency": currency,
        "autopayout": True,
        "beneficiary": {
            "bankCode": bank_code,
            "accountNumber": account_number,
            "accountName": account_name,
        },
    }

    idem_key = str(uuid.uuid4())
    res, status = mavapay_request(
        "POST", "/quote", json=payload,
        headers={"Idempotency-Key": idem_key},
    )
    if status >= 400:
        return res, status

    quote_data = res.get("data", res)
    invoice = quote_data.get("invoice") or quote_data.get("paymentRequest", "")
    tx_hash = str(quote_data.get("hash") or quote_data.get("id") or "")
    if not invoice or not tx_hash:
        return {"error": "MavaPay returned incomplete quote"}, 502

    base_sats = int(quote_data.get("amountInSats") or quote_data.get("sats") or 0)
    total_sats = int(
        (Decimal(base_sats) * (Decimal("1") + Config.PLATFORM_FEE_RATE)).to_integral_value()
    )

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=Config.QUOTE_EXPIRY_MINUTES)

    db.session.add(Quote(
        tx_hash=tx_hash,
        idempotency_key=idem_key,
        is_demo=False,
        supplier_name=account_name,
        bank_code=bank_code,
        account_number=account_number,
        currency=currency,
        amount_fiat=str(amount),
        amount_sats=total_sats,
        expires_at=expires_at,
    ))
    db.session.commit()

    return {
        "demo": False,
        "invoice": invoice,
        "qr_base64": generate_qr_base64(invoice),
        "exchangeRate": quote_data.get("exchangeRate"),
        "amountInSats": total_sats,
        "hash": tx_hash,
        "expires_at": expires_at.isoformat(),
    }, 200


def real_status(tx_hash: str) -> tuple[dict, int]:
    res, status = mavapay_request("GET", f"/transaction/{tx_hash}")
    if status >= 400:
        return res, status
    tx_data = res.get("data", res)
    raw_state = str(tx_data.get("state") or tx_data.get("status") or "pending").lower()
    normalized = "complete" if raw_state in Config.COMPLETE_STATES else raw_state
    return {"state": normalized}, 200