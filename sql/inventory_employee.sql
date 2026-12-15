-- 库存 + 员工权限：两张表，配合 systems/inventory.py、systems/employee.py
DROP TABLE IF EXISTS inventory;
CREATE TABLE inventory (
  id           BIGSERIAL PRIMARY KEY,
  sku          TEXT NOT NULL,
  color        TEXT,                       -- 颜色/规格
  spec         TEXT,
  qty          INT NOT NULL DEFAULT 0 CHECK (qty >= 0),
  reserved     INT NOT NULL DEFAULT 0,     -- 已预占未确认
  warehouse    TEXT DEFAULT 'main',
  updated_at   TIMESTAMPTZ DEFAULT now(),
  UNIQUE (sku, color, spec, warehouse)
);

-- 幂等键：同一笔单同一规格只能预占一次
DROP TABLE IF EXISTS inventory_reserves;
CREATE TABLE inventory_reserves (
  order_no   TEXT NOT NULL,
  sku        TEXT NOT NULL,
  qty        INT  NOT NULL,
  status     TEXT NOT NULL DEFAULT 'reserved',   -- reserved / confirmed / released
  created_at TIMESTAMPTZ DEFAULT now(),
  PRIMARY KEY (order_no, sku)
);

DROP TABLE IF EXISTS employees;
CREATE TABLE employees (
  employee_id TEXT PRIMARY KEY,
  name        TEXT,
  role        TEXT,          -- staff_l1 / staff_l2 / admin
  active      BOOLEAN DEFAULT TRUE
);

INSERT INTO employees (employee_id, name, role) VALUES
 ('E001', '小张', 'staff_l1'),
 ('E002', '小李', 'staff_l2'),
 ('E003', '管理员', 'admin')
ON CONFLICT (employee_id) DO NOTHING;
