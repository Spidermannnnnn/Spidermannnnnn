## 表名备忘 (PG 保留字坑)
- 用户表是 `users`, 不是 `user` (user 是 PG 保留字, 等价于 current_user)
- 同类保留字: order / group / table / column
- 写原始 SQL 前先确认: python -c "from src.models.user import User; print(User.__tablename__)"

## password_hash 格式 (别再误判)
- 实际前缀: `$pbkdf2-sha256$29000$...` (连字符, 不是下划线)
- passlib 的 scheme 名是 pbkdf2_sha256 (下划线), 序列化到库里是 pbkdf2-sha256 (连字符)
- 判算法要用: WHERE password_hash LIKE '$pbkdf2-sha256$%'
- 写错成 '$pbkdf2$%' 会把全部正常哈希误判成明文
