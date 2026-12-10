from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class Quote(db.Model):
    __tablename__ = "quotes"

    id = db.Column(db.Integer, primary_key=True)
    tx_hash = db.Column(db.String(128), unique=True, nullable=False, index=True)
    is_demo = db.Column(db.Boolean, default=False, nullable=False)
    supplier_name = db.Column(db.String(160), nullable=False)
    bank_code = db.Column(db.String(64), nullable=False)
    account_number = db.Column(db.String(64), nullable=False)
    currency = db.Column(db.String(8), nullable=False)
    amount_fiat = db.Column(db.String(32), nullable=False)
    amount_sats = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(32), default="pending", nullable=False)
    idempotency_key = db.Column(db.String(64), unique=True, nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at = db.Column(db.DateTime, nullable=False)

class CompletedPayout(db.Model):
    __tablename__ = "completed_payouts"

    id = db.Column(db.Integer, primary_key=True)
    tx_hash = db.Column(db.String(128), unique=True, nullable=False, index=True)
    settlement_ref = db.Column(db.String(128), nullable=True)
    supplier = db.Column(db.String(160), nullable=False)
    currency = db.Column(db.String(8), nullable=False)
    amount_fiat = db.Column(db.String(32), nullable=False)
    amount_sats = db.Column(db.Integer, nullable=False)
    timestamp = db.Column(db.String(40), nullable=False)


def record_payout_once(tx_hash: str, settlement_ref: str = "") -> bool:
    """Idempotently move a settled Quote into CompletedPayout."""
    existing = CompletedPayout.query.filter_by(tx_hash=tx_hash).first()
    if existing:
        return True

    quote = Quote.query.filter_by(tx_hash=tx_hash).first()
    if not quote:
        return False
        
    # Check expiry (allow if it was already marked complete before expiry)
    now = datetime.now(timezone.utc)
    if quote.expires_at and now > quote.expires_at.replace(tzinfo=timezone.utc) and quote.status != "complete":
        return False

    quote.status = "complete"
    payout = CompletedPayout(
        tx_hash=quote.tx_hash,
        settlement_ref=settlement_ref or quote.tx_hash,
        supplier=quote.supplier_name,
        currency=quote.currency,
        amount_fiat=quote.amount_fiat,
        amount_sats=quote.amount_sats,
        timestamp=now.strftime("%Y-%m-%d %H:%M UTC"),
    )
    db.session.add(payout)
    db.session.commit()
    return True