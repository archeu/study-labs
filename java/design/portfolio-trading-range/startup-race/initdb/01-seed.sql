-- 靶场的种子数据：首次启动时由镜像的 docker-entrypoint 执行。
-- 这段时间里数据库是一个“临时实例”，只开本地 unix socket，不开 TCP。
CREATE TABLE product (id bigint PRIMARY KEY, name text NOT NULL, stock int NOT NULL);
INSERT INTO product SELECT g, 'sku-' || g, 50 FROM generate_series(1, 1000000) g;
CREATE INDEX idx_product_name ON product (name);
