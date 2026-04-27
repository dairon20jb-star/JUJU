IF DB_ID(N'etl_juju') IS NULL
BEGIN
  CREATE DATABASE etl_juju;
END
GO

USE etl_juju;
GO

IF OBJECT_ID(N'dbo.users', N'U') IS NOT NULL DROP TABLE dbo.users;
IF OBJECT_ID(N'dbo.products', N'U') IS NOT NULL DROP TABLE dbo.products;
GO

CREATE TABLE dbo.users (
  user_id VARCHAR(64) NOT NULL PRIMARY KEY,
  email VARCHAR(255) NOT NULL,
  created_at DATE NOT NULL,
  country VARCHAR(8) NOT NULL
);

CREATE TABLE dbo.products (
  sku VARCHAR(64) NOT NULL PRIMARY KEY,
  name VARCHAR(255) NOT NULL,
  category VARCHAR(100) NOT NULL,
  price DECIMAL(12,2) NOT NULL
);
GO

INSERT INTO dbo.users (user_id, email, created_at, country) VALUES
('u_001', 'user001@example.com', '2025-01-01', 'CO'),
('u_002', 'user002@example.com', '2025-01-02', 'MX'),
('u_003', 'user003@example.com', '2025-01-03', 'CL'),
('u_004', 'user004@example.com', '2025-01-04', 'PE'),
('u_005', 'user005@example.com', '2025-01-05', 'AR'),
('u_006', 'user006@example.com', '2025-01-06', 'CO'),
('u_007', 'user007@example.com', '2025-01-07', 'MX'),
('u_008', 'user008@example.com', '2025-01-08', 'CL'),
('u_009', 'user009@example.com', '2025-01-09', 'PE'),
('u_010', 'user010@example.com', '2025-01-10', 'AR'),
('u_011', 'user011@example.com', '2025-01-11', 'CO'),
('u_012', 'user012@example.com', '2025-01-12', 'MX'),
('u_013', 'user013@example.com', '2025-01-13', 'CL'),
('u_014', 'user014@example.com', '2025-01-14', 'PE'),
('u_015', 'user015@example.com', '2025-01-15', 'AR'),
('u_016', 'user016@example.com', '2025-01-16', 'CO'),
('u_017', 'user017@example.com', '2025-01-17', 'MX'),
('u_018', 'user018@example.com', '2025-01-18', 'CL'),
('u_019', 'user019@example.com', '2025-01-19', 'PE'),
('u_020', 'user020@example.com', '2025-01-20', 'AR'),
('u_021', 'user021@example.com', '2025-01-21', 'CO'),
('u_022', 'user022@example.com', '2025-01-22', 'MX'),
('u_023', 'user023@example.com', '2025-01-23', 'CL'),
('u_024', 'user024@example.com', '2025-01-24', 'PE'),
('u_025', 'user025@example.com', '2025-01-25', 'AR'),
('u_026', 'user026@example.com', '2025-01-26', 'CO'),
('u_027', 'user027@example.com', '2025-01-27', 'MX'),
('u_028', 'user028@example.com', '2025-01-28', 'CL'),
('u_029', 'user029@example.com', '2025-01-29', 'PE'),
('u_030', 'user030@example.com', '2025-01-30', 'AR'),
('u_031', 'user031@example.com', '2025-01-31', 'CO'),
('u_032', 'user032@example.com', '2025-02-01', 'MX'),
('u_033', 'user033@example.com', '2025-02-02', 'CL'),
('u_034', 'user034@example.com', '2025-02-03', 'PE'),
('u_035', 'user035@example.com', '2025-02-04', 'AR'),
('u_036', 'user036@example.com', '2025-02-05', 'CO'),
('u_037', 'user037@example.com', '2025-02-06', 'MX'),
('u_038', 'user038@example.com', '2025-02-07', 'CL'),
('u_039', 'user039@example.com', '2025-02-08', 'PE'),
('u_040', 'user040@example.com', '2025-02-09', 'AR');

INSERT INTO dbo.products (sku, name, category, price) VALUES
('p_001', 'Product 001', 'accessories', 11.75),
('p_002', 'Product 002', 'hardware', 15.50),
('p_003', 'Product 003', 'books', 19.25),
('p_004', 'Product 004', 'office', 23.00),
('p_005', 'Product 005', 'furniture', 26.75),
('p_006', 'Product 006', 'accessories', 30.50),
('p_007', 'Product 007', 'hardware', 34.25),
('p_008', 'Product 008', 'books', 38.00),
('p_009', 'Product 009', 'office', 41.75),
('p_010', 'Product 010', 'furniture', 45.50),
('p_011', 'Product 011', 'accessories', 49.25),
('p_012', 'Product 012', 'hardware', 53.00),
('p_013', 'Product 013', 'books', 56.75),
('p_014', 'Product 014', 'office', 60.50),
('p_015', 'Product 015', 'furniture', 64.25),
('p_016', 'Product 016', 'accessories', 68.00),
('p_017', 'Product 017', 'hardware', 71.75),
('p_018', 'Product 018', 'books', 75.50),
('p_019', 'Product 019', 'office', 79.25),
('p_020', 'Product 020', 'furniture', 83.00),
('p_021', 'Product 021', 'accessories', 86.75),
('p_022', 'Product 022', 'hardware', 90.50),
('p_023', 'Product 023', 'books', 94.25),
('p_024', 'Product 024', 'office', 98.00),
('p_025', 'Product 025', 'furniture', 101.75),
('p_026', 'Product 026', 'accessories', 105.50),
('p_027', 'Product 027', 'hardware', 109.25),
('p_028', 'Product 028', 'books', 113.00),
('p_029', 'Product 029', 'office', 116.75),
('p_030', 'Product 030', 'furniture', 120.50);
GO

SELECT 'users' AS table_name, COUNT(*) AS rows_loaded FROM dbo.users
UNION ALL
SELECT 'products' AS table_name, COUNT(*) AS rows_loaded FROM dbo.products;
GO
