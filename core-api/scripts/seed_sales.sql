-- Seed demo data for core_db.sales (consumer electronics)
-- Usage:
--   docker compose exec -T postgres psql -U postgres -d core_db < scripts/seed_sales.sql

CREATE TABLE IF NOT EXISTS sales (
    id BIGSERIAL PRIMARY KEY,
    sale_date DATE NOT NULL,
    sale_datetime TIMESTAMP NOT NULL,
    product_name VARCHAR(255) NOT NULL,
    product_type VARCHAR(100) NOT NULL,
    brand VARCHAR(100) NOT NULL,
    seller_name VARCHAR(150) NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(12, 2) NOT NULL,
    total_amount NUMERIC(12, 2) NOT NULL,
    customer_region VARCHAR(100),
    payment_method VARCHAR(50)
);

TRUNCATE TABLE sales RESTART IDENTITY;

WITH random_sales AS (
    SELECT
        gs,
        (CURRENT_DATE - (floor(random() * 90))::int) AS sale_date,
        (1 + floor(random() * 6))::int AS type_idx,
        (1 + floor(random() * 8))::int AS seller_idx,
        (1 + floor(random() * 6))::int AS region_idx,
        (1 + floor(random() * 4))::int AS payment_idx,
        (1 + floor(random() * 5))::int AS quantity,
        round((random() * 10000)::numeric, 2) AS time_seed
    FROM generate_series(1, 1500) AS gs
),
expanded AS (
    SELECT
        rs.*,
        (ARRAY['TV', 'Audio', 'Laptop', 'Smartphone', 'Accessories', 'Gaming'])[rs.type_idx] AS product_type,
        (ARRAY['Ana Perez', 'Carlos Gomez', 'Maria Lopez', 'Jorge Ramirez', 'Lucia Torres', 'Pedro Sanchez', 'Sofia Herrera', 'Diego Morales'])[rs.seller_idx] AS seller_name,
        (ARRAY['Norte', 'Centro', 'Sur', 'Este', 'Oeste', 'Online'])[rs.region_idx] AS customer_region,
        (ARRAY['Tarjeta', 'Efectivo', 'Transferencia', 'Billetera digital'])[rs.payment_idx] AS payment_method,
        (TIME '08:00:00' + (floor(random() * 720) || ' minutes')::interval) AS sale_time
    FROM random_sales rs
),
priced AS (
    SELECT
        e.sale_date,
        (e.sale_date + e.sale_time) AS sale_datetime,
        e.product_type,
        CASE e.product_type
            WHEN 'TV' THEN (ARRAY['Smart TV 43"', 'Smart TV 55"', 'Smart TV 65"', 'OLED TV 55"'])[1 + floor(random() * 4)::int]
            WHEN 'Audio' THEN (ARRAY['Wireless Earbuds', 'Bluetooth Speaker', 'Soundbar', 'Over-Ear Headphones'])[1 + floor(random() * 4)::int]
            WHEN 'Laptop' THEN (ARRAY['Ultrabook 14"', 'Laptop 15"', 'Gaming Laptop 16"', 'Chromebook 14"'])[1 + floor(random() * 4)::int]
            WHEN 'Smartphone' THEN (ARRAY['Smartphone 128GB', 'Smartphone 256GB', 'Smartphone Pro', 'Smartphone Lite'])[1 + floor(random() * 4)::int]
            WHEN 'Accessories' THEN (ARRAY['USB-C Charger 65W', 'Power Bank 20000mAh', 'Wireless Mouse', 'Mechanical Keyboard'])[1 + floor(random() * 4)::int]
            WHEN 'Gaming' THEN (ARRAY['Game Console', 'Wireless Controller', 'Gaming Monitor 27"', 'VR Headset'])[1 + floor(random() * 4)::int]
        END AS product_name,
        CASE e.product_type
            WHEN 'TV' THEN (ARRAY['Samsung', 'LG', 'Sony', 'TCL'])[1 + floor(random() * 4)::int]
            WHEN 'Audio' THEN (ARRAY['Sony', 'JBL', 'Bose', 'Sennheiser'])[1 + floor(random() * 4)::int]
            WHEN 'Laptop' THEN (ARRAY['Dell', 'Lenovo', 'HP', 'Apple'])[1 + floor(random() * 4)::int]
            WHEN 'Smartphone' THEN (ARRAY['Apple', 'Samsung', 'Xiaomi', 'Motorola'])[1 + floor(random() * 4)::int]
            WHEN 'Accessories' THEN (ARRAY['Anker', 'Logitech', 'Belkin', 'Ugreen'])[1 + floor(random() * 4)::int]
            WHEN 'Gaming' THEN (ARRAY['Sony', 'Microsoft', 'Nintendo', 'ASUS'])[1 + floor(random() * 4)::int]
        END AS brand,
        e.seller_name,
        e.quantity,
        round((
            CASE e.product_type
                WHEN 'TV' THEN 250 + random() * 1750
                WHEN 'Audio' THEN 30 + random() * 470
                WHEN 'Laptop' THEN 450 + random() * 2550
                WHEN 'Smartphone' THEN 180 + random() * 1320
                WHEN 'Accessories' THEN 10 + random() * 190
                WHEN 'Gaming' THEN 40 + random() * 960
            END
        )::numeric, 2) AS unit_price,
        e.customer_region,
        e.payment_method
    FROM expanded e
)
INSERT INTO sales (
    sale_date,
    sale_datetime,
    product_name,
    product_type,
    brand,
    seller_name,
    quantity,
    unit_price,
    total_amount,
    customer_region,
    payment_method
)
SELECT
    sale_date,
    sale_datetime,
    product_name,
    product_type,
    brand,
    seller_name,
    quantity,
    unit_price,
    round((quantity * unit_price)::numeric, 2) AS total_amount,
    customer_region,
    payment_method
FROM priced;

SELECT COUNT(*) AS inserted_rows FROM sales;
SELECT product_type, COUNT(*) AS transactions, SUM(total_amount) AS total_sales
FROM sales
GROUP BY product_type
ORDER BY total_sales DESC;
