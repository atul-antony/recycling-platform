-- 08: read access for the group. The build drops and recreates every schema,
-- so grants are re-applied on every build. They apply only if the group role
-- exists (create it once on the shared server; see README "Shared database").
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'recycling_readers') THEN
        EXECUTE 'GRANT USAGE ON SCHEMA stg, dw, audit, bi TO recycling_readers';
        EXECUTE 'GRANT SELECT ON ALL TABLES IN SCHEMA stg, dw, audit, bi TO recycling_readers';
    END IF;
END
$$;
