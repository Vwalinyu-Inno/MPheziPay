import uuid
from decimal import Decimal
from datetime import datetime, timezone, timedelta
from app.models import Quote, db
from app.utils import generate_qr_base64, parse_positive_amount
from app.config import Config

DEMO_TXS: dict[str, dict] = {}
DEMO_RATES = {"ZAR": 3100, "KES": 430, "NGN": 35}
DEMO_BANKS = {
    "ZAR": [{"code": "FNB", "name": "First National Bank"}, {"code": "ABSA", "name": "Absa Bank"}],
    "KES": [{"code": "EQBL", "name": "Equity Bank Kenya"}, {"code": "MPESA", "name": "M-Pesa"}],
    "NGN": [{"code": "GTB", "name": "GTBank"}, {"code": "ACCESS", "name": "Access Bank"}],
}

def demo_banks(currency: str) -> tuple[dict, int]:
    return {"data": DEMO_BANKS.get(currency, DEMO_BANKS["ZAR"])}, 200

def demo_verify_account(body: dict) -> tuple[dict, int]:
    acct = str(body.get("accountNumber", "0000"))
    bank = str(body.get("bankCode", "BANK"))
    return {"data": {"accountName": f"Verified Supplier ({bank}-{acct[-4:]})"}}, 200

def demo_quote(body: dict) -> tuple[dict, int]:
    amount = parse_positive_amount(body.get("amount"))
    currency = str(body.get("currency", "ZAR")).upper()
    if amount is None:
        return {"error": "Invalid amount"}, 400

    rate = DEMO_RATES.get(currency, 3000)
    sats = int((amount * Decimal(rate)).to_integral_value())
    tx_hash = f"demo_{uuid.uuid4().hex[:16]}"
    invoice = f"lnbcrt{sats}n1p0demo0supplierpay0mw0{tx_hash}"
    account_name = str(body.get("accountName", "Demo Supplier")).strip()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=Config.QUOTE_EXPIRY_MINUTES)

    DEMO_TXS[tx_hash] = {"state": "pending", "polls": 0}
    db.session.add(Quote(
        tx_hash=tx_hash,
        is_demo=True,
        supplier_name=account_name,
        bank_code=str(body.get("bankCode", "DEMO")),
        account_number=str(body.get("accountNumber", "0000")),
        currency=currency,
        amount_fiat=str(amount),
        amount_sats=sats,
        expires_at=expires_at
    ))
    db.session.commit()

    return {
        "demo": True,
        "invoice": invoice,
        "qr_base64": generate_qr_base64(invoice),
        "exchangeRate": rate,
        "amountInSats": sats,
        "hash": tx_hash,
        "expires_at": expires_at.isoformat()
    }, 200

def demo_mark_paid(tx_hash: str) -> bool:
    if tx_hash not in DEMO_TXS:
        return False
    DEMO_TXS[tx_hash]["state"] = "processing"
    return True

def demo_status(tx_hash: str) -> tuple[dict, int]:
    tx = DEMO_TXS.get(tx_hash)
    if tx is None:
        return {"state": "unknown"}, 404
    if tx["state"] == "processing":
        tx["polls"] += 1
        if tx["polls"] >= 2:
            tx["state"] = "complete"
    return {"state": tx["state"]}, 200