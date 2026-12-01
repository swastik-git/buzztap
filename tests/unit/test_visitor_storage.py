from buzztap.domain.control import Visitor
from buzztap.storage.visitors import SqliteVisitorStore


def test_a_person_needs_one_notice(database, clock):
    store = SqliteVisitorStore(database, clock)
    assert store.needs_notice(Visitor(7, "A")) and store.needs_notice(Visitor(7, "A"))
    store.mark_notified(7)
    assert not store.needs_notice(Visitor(7, "A")) and store.total() == 1
