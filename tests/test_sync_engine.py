from zshare.common.text_ops import TextOp, apply_op, apply_op_to_position, rebase_op, transform_op
from zshare.server.state import Document


def commit_like_server(doc: Document, op: TextOp) -> TextOp:
    pending = doc.history_after(op.base_version)
    assert pending is not None
    rebased = rebase_op(op, pending)
    doc.commit(rebased)
    return rebased


def test_simultaneous_typing_at_same_position_converges_deterministically():
    server = Document("main.py", "")
    a = TextOp("insert", 0, 0, "A", "alice", "1", 0)
    b = TextOp("insert", 0, 0, "B", "bob", "1", 0)

    committed_a = commit_like_server(server, a)
    committed_b = commit_like_server(server, b)

    client_a = apply_op("A", committed_b)
    client_b = apply_op("B", transform_op(committed_a, b))
    assert server.text == "AB"
    assert client_a == server.text
    assert client_b == server.text


def test_insert_vs_insert_conflict_same_offset_reverse_client_order():
    server = Document("main.py", "")
    zed = TextOp("insert", 0, 0, "Z", "zed", "1", 0)
    ann = TextOp("insert", 0, 0, "A", "ann", "1", 0)

    commit_like_server(server, zed)
    commit_like_server(server, ann)

    assert server.text == "AZ"


def test_insert_vs_delete_conflict_rebases_without_position_drift():
    server = Document("main.py", "abcdef")
    insert = TextOp("insert", 2, 2, "XX", "alice", "1", 0)
    delete = TextOp("delete", 1, 4, "", "bob", "1", 0)

    commit_like_server(server, insert)
    rebased_delete = commit_like_server(server, delete)

    assert (rebased_delete.start, rebased_delete.end) == (1, 6)
    assert server.text == "aef"


def test_rapid_typing_100_ordered_ops_stays_stable():
    server = Document("main.py", "")
    version = 0
    for index in range(100):
        op = TextOp("insert", index, index, "x", "alice", str(index), version)
        commit_like_server(server, op)
        version = server.version

    assert server.version == 100
    assert server.text == "x" * 100


def test_reconnect_resync_uses_authoritative_snapshot_after_history_compaction():
    doc = Document("main.py", "hello")
    for index, ch in enumerate(" world"):
        doc.commit(TextOp("insert", 5 + index, 5 + index, ch, "alice", str(index), doc.version))

    assert doc.text == "hello world"
    assert doc.history_after(doc.version) == []
    assert doc.history_after(0) is not None


def test_cursor_position_shifts_for_remote_insert_and_delete():
    cursor = 10
    cursor = apply_op_to_position(cursor, TextOp("insert", 2, 2, "abc"))
    assert cursor == 13
    cursor = apply_op_to_position(cursor, TextOp("delete", 4, 8, ""))
    assert cursor == 9


def test_future_client_version_requires_safe_resync():
    doc = Document("main.py", "abc")
    assert doc.history_after(doc.version + 1) is None
