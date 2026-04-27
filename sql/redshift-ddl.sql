-- Modelo analítico propuesto para Amazon Redshift.
-- El modelo local en DuckDB mantiene las mismas tablas principales.

CREATE TABLE IF NOT EXISTS dim_user (
  user_id VARCHAR(64) NOT NULL,
  email VARCHAR(255),
  created_at DATE,
  country VARCHAR(8),
  PRIMARY KEY (user_id)
)
DISTSTYLE ALL
SORTKEY (user_id);

CREATE TABLE IF NOT EXISTS dim_product (
  sku VARCHAR(64) NOT NULL,
  name VARCHAR(255),
  category VARCHAR(100),
  price DECIMAL(12,2),
  PRIMARY KEY (sku)
)
DISTSTYLE ALL
SORTKEY (sku);

CREATE TABLE IF NOT EXISTS fact_order (
  order_id VARCHAR(64) NOT NULL,
  order_line_id VARCHAR(128) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  sku VARCHAR(64) NOT NULL,
  qty INTEGER,
  unit_price DECIMAL(12,2),
  line_amount DECIMAL(12,2),
  order_amount DECIMAL(12,2),
  currency VARCHAR(8),
  created_at TIMESTAMP,
  dt DATE,
  source VARCHAR(32),
  promo VARCHAR(64),
  PRIMARY KEY (order_line_id)
)
DISTSTYLE KEY
DISTKEY (user_id)
SORTKEY (dt, order_id);

-- Validación 1: no debería haber líneas duplicadas.
SELECT order_line_id, COUNT(*) AS rows_count
FROM fact_order
GROUP BY order_line_id
HAVING COUNT(*) > 1;

-- Validación 2: revenue por fecha y país.
SELECT
  f.dt,
  u.country,
  COUNT(DISTINCT f.order_id) AS total_orders,
  SUM(f.line_amount) AS total_revenue
FROM fact_order f
JOIN dim_user u ON u.user_id = f.user_id
GROUP BY f.dt, u.country
ORDER BY f.dt, u.country;

-- Validación 3: revenue por categoría.
SELECT
  p.category,
  SUM(f.qty) AS total_units,
  SUM(f.line_amount) AS total_revenue
FROM fact_order f
JOIN dim_product p ON p.sku = f.sku
GROUP BY p.category
ORDER BY total_revenue DESC;
