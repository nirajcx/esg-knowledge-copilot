\getenv api_password API_PASSWORD
\getenv worker_password WORKER_PASSWORD
CREATE ROLE esg_api LOGIN PASSWORD :'api_password';
CREATE ROLE esg_worker LOGIN PASSWORD :'worker_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
