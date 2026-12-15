-- orders 表：订单 + 物流 + 签收时间（7 天无理由要用）
DROP TABLE IF EXISTS orders;

CREATE TABLE orders (
  id          BIGSERIAL PRIMARY KEY,
  order_no    TEXT UNIQUE NOT NULL,
  user_id     TEXT NOT NULL,
  sku         TEXT,
  qty         INT DEFAULT 1,
  amount      NUMERIC(10,2),
  status      TEXT,                 -- 待发货 / 已发货 / 已签收 / 退款中
  tracking_no TEXT,
  sign_time   TIMESTAMPTZ,          -- 签收时间（7 天从这里算）
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_orders_user ON orders(user_id);

-- 三条样例（第 3 条签收 10 天前，用来测“超 7 天”）
INSERT INTO orders (order_no, user_id, sku, qty, amount, status, tracking_no, sign_time)
VALUES
 ('202611280001', 'u1', 'A19759056799', 1, 180.00, '已签收', 'SF1234567890', now() - interval '2 days'),
 ('202611280002', 'u1', 'A18164178225', 2, 340.00, '已发货', 'SF1234567891', NULL),
 ('202611200003', 'u1', 'A14113994476', 1, 99.00,  '已签收', 'SF1234567892', now() - interval '10 days');
