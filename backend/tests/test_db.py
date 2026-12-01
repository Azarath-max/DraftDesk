from app import db


class FakeSession:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def test_get_db_always_closes_the_session(monkeypatch):
    fake = FakeSession()
    monkeypatch.setattr(db, "SessionLocal", lambda: fake)

    generator = db.get_db()
    assert next(generator) is fake
    try:
        next(generator)
    except StopIteration:
        pass
    assert fake.closed is True
