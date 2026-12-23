
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import engine, get_db


def test_database_connection():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))

        assert result.scalar_one() == 1


def test_get_db_yields_session():
    db_generator = get_db()
    db = next(db_generator)

    try:
        assert isinstance(db, Session)
        assert db.get_bind() is engine
    finally:
        db_generator.close()
