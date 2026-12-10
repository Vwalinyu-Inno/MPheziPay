import base64
import io
from decimal import Decimal, InvalidOperation
import qrcode
from app.config import Config

def is_demo_mode(req_demo_flag: bool = False) -> bool:
    """Demo is FORCED off in production, regardless of request flags."""
    if Config.APP_ENV == "production":
        return False
    has_key = (
        bool(Config.MAVAPAY_API_KEY)
        and Config.MAVAPAY_API_KEY != "your_mavapay_staging_key_here"
    )
    return req_demo_flag or not has_key

def parse_positive_amount(raw_value) -> Decimal | None:
    """Validate fiat input safely using Decimal. No floats, ever."""
    try:
        amount = Decimal(str(raw_value).strip())
        if amount <= Decimal("0") or not amount.is_finite():
            return None
        return amount.quantize(Decimal("0.01"))
    except (InvalidOperation, AttributeError):
        return None

def generate_qr_base64(data: str) -> str:
    """Encode a Lightning invoice as base64 PNG."""
    if not data:
        return ""
    img = qrcode.make(data)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")