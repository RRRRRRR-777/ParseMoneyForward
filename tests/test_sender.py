from parsemoneyforward.bot import handle_event, is_target_sender

OWNER = "Uowner"


def event(source):
    e = {"type": "message"}
    if source is not None:
        e["source"] = source
    return e


def test_閣下本人は対象():
    assert is_target_sender(event({"type": "user", "userId": OWNER}), OWNER) is True


def test_閣下以外のuserIdは対象外():
    assert is_target_sender(event({"type": "user", "userId": "Uother"}), OWNER) is False


def test_グループとルームは対象外():
    assert is_target_sender(event({"type": "group", "groupId": "G", "userId": OWNER}), OWNER) is False
    assert is_target_sender(event({"type": "room", "roomId": "R", "userId": OWNER}), OWNER) is False


def test_sourceが無いイベントは対象外():
    assert is_target_sender(event(None), OWNER) is False


def test_USER_IDが空なら誰も対象外():
    assert is_target_sender(event({"type": "user", "userId": ""}), "") is False


def test_第1段のhandle_eventは対象でも空を返す():
    assert handle_event(event({"type": "user", "userId": OWNER}), user_id=OWNER) == []
