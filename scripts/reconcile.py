import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.config import Config
from app.models import Quote, record_payout_once
from app.services.mavapay import mavapay_request

STUCK_THRESHOLD = timedelta(minutes=5)

def reconcile():
    app = create_app()
    with app.app_context():
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        open_quotes = Quote.query.filter(
            Quote.is_demo.is_(False),
            Quote.status.in_(["pending", "processing"]),
            Quote.created_at >= cutoff,
        ).all()

        missed = 0
        stuck = 0
        errors = 0

        for q in open_quotes:
            payload, status = mavapay_request("GET", f"/transaction/{q.tx_hash}")
            if status >= 500:
                errors += 1
                print(f"API ERROR {status}: tx {q.tx_hash}")
                continue
            if status >= 400:
                continue

            data = payload.get("data", payload)
            remote_state = str(data.get("state") or data.get("status") or "").lower()

            if remote_state in Config.COMPLETE_STATES:
                settlement_ref = data.get("reference") or data.get("sessionId") or q.tx_hash
                record_payout_once(q.tx_hash, settlement_ref=settlement_ref)
                missed += 1
                print(f"RECONCILED MISSED WEBHOOK: tx {q.tx_hash} | Sats: {q.amount_sats}")
                continue

            age = datetime.now(timezone.utc) - q.created_at.replace(tzinfo=timezone.utc)
            if q.status == "processing" and age > STUCK_THRESHOLD:
                stuck += 1
                print(f"STUCK >5MIN: tx {q.tx_hash} | Age: {age.seconds // 60}m | Supplier: {q.supplier_name}")

        print(f"[reconcile] checked={len(open_quotes)} missed={missed} stuck={stuck} errors={errors}")

if __name__ == "__main__":
    reconcile()
    