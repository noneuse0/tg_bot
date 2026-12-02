DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'repl_user') THEN
        EXECUTE format('CREATE ROLE repl_user WITH LOGIN REPLICATION PASSWORD %L', '{{ db_password }}');
    ELSE
        EXECUTE format('ALTER ROLE repl_user WITH LOGIN REPLICATION PASSWORD %L', '{{ db_password }}');
    END IF;

    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'tg_bot') THEN
        EXECUTE format('CREATE ROLE tg_bot WITH LOGIN PASSWORD %L', '{{ db_password }}');
    END IF;
END
$$;

SELECT 'CREATE DATABASE db_practice'
WHERE NOT EXISTS (
    SELECT FROM pg_database WHERE datname = 'db_practice'
)
\gexec

\connect db_practice


CREATE TABLE IF NOT EXISTS public.info_email (
    id SERIAL PRIMARY KEY,
    email VARCHAR(100) NOT NULL
);

CREATE TABLE IF NOT EXISTS public.info_phonenumber (
    id SERIAL PRIMARY KEY,
    phonenumber VARCHAR(15) NOT NULL
);

INSERT INTO public.info_email (email)
SELECT v.email
FROM (VALUES
    ('test1@mail.ru'),
    ('test2@gmail.com'),
    ('test3@ya.ru')
) AS v(email)
WHERE NOT EXISTS (
    SELECT 1 FROM public.info_email
);

INSERT INTO public.info_phonenumber (phonenumber)
SELECT v.phonenumber
FROM (VALUES
    ('8 924 300 20 10'),
    ('8 914 900 80 70'),
    ('8 914 914 14 41')
) AS v(phonenumber)
WHERE NOT EXISTS (
    SELECT 1 FROM public.info_phonenumber
);

GRANT SELECT, INSERT, UPDATE, DELETE
ON public.info_email, public.info_phonenumber
TO tg_bot;

GRANT USAGE, SELECT, UPDATE
ON ALL SEQUENCES IN SCHEMA public
TO tg_bot;

SELECT pg_create_physical_replication_slot('replication_slot')
WHERE NOT EXISTS (
    SELECT FROM pg_replication_slots
    WHERE slot_name = 'replication_slot'
);
