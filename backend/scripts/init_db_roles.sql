-- Create the database
CREATE DATABASE desksphere_db;

-- Create a dedicated non-superuser app role that enforces RLS
CREATE ROLE desksphere_app WITH LOGIN PASSWORD 'change_me_strong_password' NOBYPASSRLS NOSUPERUSER NOCREATEDB NOCREATEROLE;

-- Connect to the new database and grant permissions
\c desksphere_db
GRANT CONNECT ON DATABASE desksphere_db TO desksphere_app;
GRANT USAGE, CREATE ON SCHEMA public TO desksphere_app;
