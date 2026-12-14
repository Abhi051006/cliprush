from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def init_db():
    Base.metadata.create_all(bind=engine)
    with engine.connect() as conn:
        for col_sql in [
            "ALTER TABLE clips ADD COLUMN tier VARCHAR(30) DEFAULT 'tier1'",
            "ALTER TABLE clips ADD COLUMN burn_subtitles BOOLEAN DEFAULT 1",
            "ALTER TABLE clips ADD COLUMN instagram_media_id VARCHAR(100)",
            "ALTER TABLE clips ADD COLUMN instagram_url VARCHAR(500)",
            "ALTER TABLE clips ADD COLUMN instagram_scheduled_at DATETIME",
            "ALTER TABLE clips ADD COLUMN instagram_status VARCHAR(40)"
        ]:
            try:
                conn.execute(text(col_sql))
                conn.commit()
            except Exception:
                pass

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
