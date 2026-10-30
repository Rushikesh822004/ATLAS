-- ATLAS Database Initialization Script
-- This runs once when the PostgreSQL container starts for the first time.

-- Enable UUID generation extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Enable pg_stat_statements for query performance monitoring
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Set database timezone
SET timezone = 'UTC';

