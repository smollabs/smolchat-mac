import time

import pytest

from app.database import ChatDatabase, suggest_title
from app.formatting import segment_message, strip_reasoning


@pytest.fixture
def db(paths):
    d = ChatDatabase(paths.database)
    yield d
    d.close()


def test_create_and_list_conversations(db):
    a = db.create_conversation("First")
    time.sleep(0.01)
    b = db.create_conversation("Second")
    ids = [c.id for c in db.list_conversations()]
    assert ids == [b.id, a.id]  # most recent first


def test_messages_round_trip_and_touch_conversation(db):
    conv = db.create_conversation("Chat")
    before = db.get_conversation(conv.id).updated_at
    time.sleep(0.01)
    db.add_message(conv.id, "user", "Hello")
    m = db.add_message(conv.id, "assistant", "Hi!", "smollm2-360m-instruct", {"tokens": 2})
    msgs = db.messages(conv.id)
    assert [(x.role, x.content) for x in msgs] == [("user", "Hello"), ("assistant", "Hi!")]
    assert msgs[1].metadata == {"tokens": 2}
    assert msgs[1].model_id == "smollm2-360m-instruct"
    assert db.get_conversation(conv.id).updated_at > before

    db.update_message(m.id, "Hi there!", metadata={"tokens": 3})
    assert db.messages(conv.id)[1].content == "Hi there!"
    db.delete_message(m.id)
    assert db.count_messages(conv.id) == 1


def test_rename_model_selection_and_delete_cascade(db):
    conv = db.create_conversation("Old")
    db.add_message(conv.id, "user", "x")
    db.rename_conversation(conv.id, "  New   title ")
    db.set_conversation_model(conv.id, "smollm3-3b", "manual")
    got = db.get_conversation(conv.id)
    assert got.title == "New title"
    assert (got.model_id, got.model_mode) == ("smollm3-3b", "manual")
    assert got.title_is_auto is False
    with pytest.raises(ValueError):
        db.set_conversation_model(conv.id, "", "bogus")
    db.delete_conversation(conv.id)
    assert db.get_conversation(conv.id) is None
    assert db.messages(conv.id) == []


def test_search_matches_titles_and_message_text(db):
    a = db.create_conversation("Cooking ideas")
    b = db.create_conversation("Work")
    db.add_message(b.id, "user", "Explain 100% of the regex_magic")
    assert [c.id for c in db.list_conversations("cook")] == [a.id]
    assert [c.id for c in db.list_conversations("regex_magic")] == [b.id]
    assert [c.id for c in db.list_conversations("100%")] == [b.id]
    assert db.list_conversations("nothing-here") == []


def test_persists_across_reopen(paths):
    d1 = ChatDatabase(paths.database)
    conv = d1.create_conversation("Persisted", "smollm2-135m-instruct", "manual")
    d1.add_message(conv.id, "user", "remember me")
    d1.close()
    d2 = ChatDatabase(paths.database)
    got = d2.get_conversation(conv.id)
    assert got.model_mode == "manual" and got.model_id == "smollm2-135m-instruct"
    assert d2.messages(conv.id)[0].content == "remember me"
    d2.close()


def test_suggest_title():
    assert suggest_title("what is the capital of France? And why?") == "What is the capital of France?"
    long = suggest_title("please write a very long story about a dragon who learns to code in rust")
    assert len(long) <= 49 and long.endswith("…")
    assert suggest_title("   ") == "New chat"


def test_segment_message_code_and_thinking():
    text = "<think>plan it</think>Here:\n```python\ndef f():\n    return 1\n```\nDone."
    segs = segment_message(text)
    assert [s["kind"] for s in segs] == ["think", "text", "code", "text"]
    assert segs[2]["lang"] == "python" and "def" in segs[2]["html"]
    assert segs[0]["open"] is False
    # streaming: unterminated code fence and think block
    assert segment_message("```js\nlet x")[-1]["open"] is True
    assert segment_message("<think>still going")[0]["open"] is True
    assert strip_reasoning("<think>a</think>answer") == "answer"


def test_update_message_preserves_metadata_when_omitted(db):
    conv = db.create_conversation("Chat")
    meta = {"images": ["/tmp/sample.png"], "extra": 1}
    msg = db.add_message(conv.id, "user", "Original", metadata=meta)

    db.update_message(msg.id, "Edited")
    updated = db.messages(conv.id)[0]
    assert updated.content == "Edited"
    assert updated.metadata == meta


def test_delete_messages_after_truncates_and_isolates_conversations(db):
    conv1 = db.create_conversation("First")
    u1 = db.add_message(conv1.id, "user", "Q1")
    a1 = db.add_message(conv1.id, "assistant", "A1")
    u2 = db.add_message(conv1.id, "user", "Q2")
    a2 = db.add_message(conv1.id, "assistant", "A2")

    conv2 = db.create_conversation("Second")
    other_u = db.add_message(conv2.id, "user", "Other Q")
    other_a = db.add_message(conv2.id, "assistant", "Other A")

    # Wrong conversation or missing ID must be a no-op
    assert db.delete_messages_after(conv1.id, other_u.id) == []
    assert db.delete_messages_after(conv1.id, 999_999) == []
    assert db.count_messages(conv1.id) == 4
    assert db.count_messages(conv2.id) == 2

    before = db.get_conversation(conv1.id).updated_at
    time.sleep(0.01)
    removed = db.delete_messages_after(conv1.id, u1.id)
    assert [m.id for m in removed] == [a1.id, u2.id, a2.id]
    assert [m.id for m in db.messages(conv1.id)] == [u1.id]
    assert db.get_conversation(conv1.id).updated_at > before

    # Other conversation is untouched
    assert [m.id for m in db.messages(conv2.id)] == [other_u.id, other_a.id]

    # Deleting after the last message is a no-op
    assert db.delete_messages_after(conv1.id, u1.id) == []
    assert [m.id for m in db.messages(conv1.id)] == [u1.id]
