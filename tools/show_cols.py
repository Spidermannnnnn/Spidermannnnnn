import sys
sys.path.insert(0, "backend")
try:
    from src.models.wallet_record import WalletRecord
except Exception:
    from src.models.wallet import WalletRecord
print("  表名:", WalletRecord.__tablename__)
print("  字段:")
for c in WalletRecord.__table__.columns:
    print("    -", c.name, "|", str(c.type))