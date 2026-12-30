 .\tests\audit_wallet.py

上线前跑一遍：python tests\audit_wallet.py，balance 列必须全 OK
## _bump_cumulative 封板 2026-12-29
python tests\test_bump_cumulative.py  应 10/10
# 回滚点 (支付上线满一个账期后清理)
src\core\billing.py.bak_20261228
src\core\payment.py.bak_20261227_041058
src\core\payment.py.bak_dbl2
