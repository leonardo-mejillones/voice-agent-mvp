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

CREATE INDEX IF NOT EXISTS idx_sales_sale_date ON sales (sale_date);
CREATE INDEX IF NOT EXISTS idx_sales_product_type ON sales (product_type);
CREATE INDEX IF NOT EXISTS idx_sales_seller_name ON sales (seller_name);
