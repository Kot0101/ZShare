from zshare.common.text_ops import TextOp, apply_op, rebase_op


def test_apply_insert_delete_replace():
    assert apply_op("abc", TextOp("insert", 1, 1, "X")) == "aXbc"
    assert apply_op("abc", TextOp("delete", 1, 2)) == "ac"
    assert apply_op("abc", TextOp("replace", 1, 2, "YY")) == "aYYc"


def test_rebase_insert_after_insert():
    prior = TextOp("insert", 0, 0, "A", "alice", "1", 0)
    incoming = TextOp("insert", 0, 0, "B", "bob", "1", 0)
    rebased = rebase_op(incoming, [prior])
    assert rebased.start == 1
    assert apply_op(apply_op("", prior), rebased) == "AB"


def test_rebase_delete_after_insert_before_range():
    prior = TextOp("insert", 0, 0, "X", "alice", "1", 0)
    incoming = TextOp("delete", 1, 3, "", "bob", "1", 0)
    rebased = rebase_op(incoming, [prior])
    assert (rebased.start, rebased.end) == (2, 4)
    assert apply_op(apply_op("abcd", prior), rebased) == "Xad"


def test_rebase_overlapping_delete_is_safe():
    prior = TextOp("delete", 1, 3, "", "alice", "1", 0)
    incoming = TextOp("replace", 2, 4, "Z", "bob", "1", 0)
    rebased = rebase_op(incoming, [prior])
    assert (rebased.start, rebased.end) == (1, 2)
    assert apply_op(apply_op("abcd", prior), rebased) == "aZ"
