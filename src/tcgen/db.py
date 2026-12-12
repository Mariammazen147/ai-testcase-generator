"""SQLite persistence for saved suites (SQLAlchemy 2.0 style).

A suite is stored as one JSON document plus a few columns used by the history list.
Suites are always read and written as a whole, so splitting cases into their own
table would add joins without any benefit for this app.
"""

from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import DateTime, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from tcgen.models import TestSuite


class Base(DeclarativeBase):
    pass


class SuiteRecord(Base):
    __tablename__ = "suites"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    provider: Mapped[str] = mapped_column(String(100))
    case_count: Mapped[int]
    coverage_percent: Mapped[float]
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    payload: Mapped[str] = mapped_column(Text)


class SuiteSummary(BaseModel):
    id: int
    title: str
    provider: str
    case_count: int
    coverage_percent: float
    saved_at: datetime


class SuiteRepository:
    def __init__(self, database_url: str) -> None:
        if database_url.startswith("sqlite:///"):
            # Create the folder for the SQLite file (e.g. /data in Docker) if needed.
            Path(database_url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(database_url)
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(self.engine, expire_on_commit=False)

    def close(self) -> None:
        self.engine.dispose()

    def save(self, suite: TestSuite) -> int:
        record = SuiteRecord(
            title=suite.title,
            provider=suite.provider,
            case_count=len(suite.cases),
            coverage_percent=suite.coverage_percent,
            saved_at=datetime.now(UTC),
            payload=suite.model_dump_json(),
        )
        with self.session.begin() as session:
            session.add(record)
        return record.id

    def history(self, limit: int = 50) -> list[SuiteSummary]:
        query = select(SuiteRecord).order_by(SuiteRecord.id.desc()).limit(limit)
        with self.session() as session:
            return [
                SuiteSummary.model_validate(record, from_attributes=True)
                for record in session.scalars(query)
            ]

    def get(self, suite_id: int) -> TestSuite | None:
        with self.session() as session:
            record = session.get(SuiteRecord, suite_id)
            return TestSuite.model_validate_json(record.payload) if record else None

    def delete(self, suite_id: int) -> bool:
        with self.session.begin() as session:
            record = session.get(SuiteRecord, suite_id)
            if record is None:
                return False
            session.delete(record)
            return True
