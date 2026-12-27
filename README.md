# MiniDB: a relational database engine from scratch

SQL API (FastAPI) -> lexer/parser -> executor -> B-Tree -> pager (4 KB pages).

## Run
    pip install -r requirements.txt
    uvicorn --factory minidb.api:create_app
Open http://127.0.0.1:8000/docs, or:

    curl -X POST localhost:8000/query -H "Content-Type: application/json" \
      -d '{"sql":"CREATE TABLE users (id INT PRIMARY KEY, name TEXT)"}'

## Test
    python -m pytest --cov=minidb

## SQL
CREATE TABLE, INSERT, SELECT, UPDATE, DELETE, ALTER TABLE ADD/DROP COLUMN.
WHERE supports = != < <= > >=, AND, OR, parentheses. Types: INT, FLOAT, TEXT.

## Limits
- The index is used only for equality on the primary key; other queries scan.
- No joins, transactions across statements, or crash recovery (no write-ahead log).
- Rows are capped at 400 bytes. No authentication: run locally only.
