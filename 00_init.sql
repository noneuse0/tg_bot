CREATE TABLE info_email(
	ID SERIAL PRIMARY KEY,
	email VARCHAR(100) NOT NULL
);

CREATE TABLE info_phonenumber(
	ID SERIAL PRIMARY KEY,
	phonenumber VARCHAR(15) NOT NULL
);


INSERT INTO info_email(email)
VALUES
('test1@mail.ru'),
('test2@gmail.com'),
('test3@ya.ru');

INSERT INTO info_phonenumber(phonenumber)
VALUES
('8 924 300 20 10'),
('8 914 900 80 70'),
('8 914 914 14 41');

CREATE USER replicator WITH REPLICATION ENCRYPTED PASSWORD '1234';
SELECT pg_create_physical_replication_slot('replication_slot');
