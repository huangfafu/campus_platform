-- MySQL 8.0 认证插件修复脚本
-- 将root用户改为使用mysql_native_password认证方式

-- 方法1: 修改root用户（推荐）
ALTER USER 'root'@'localhost' IDENTIFIED WITH mysql_native_password BY 'your_password_here';
FLUSH PRIVILEGES;

-- 方法2: 如果上面的方法不行，使用这个（替换密码）
-- ALTER USER 'root'@'localhost' IDENTIFIED BY 'your_password_here';
-- FLUSH PRIVILEGES;

-- 验证修改结果
SELECT user, host, plugin FROM mysql.user WHERE user='root';
