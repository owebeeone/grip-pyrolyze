from grip_pyrolyze import BufferedTextInput


def test_unchanged_model_keeps_native_edit():
    editor = BufferedTextInput("abc")

    assert editor.record_edit("abc!")
    assert editor.value_for_model("abc", "abc!") == "abc!"


def test_delayed_model_echo_keeps_newer_edit():
    editor = BufferedTextInput("abc")
    editor.record_edit("abc!")
    editor.record_edit("abc!?")

    assert editor.value_for_model("abc!", "abc!?") == "abc!?"
    assert editor.value_for_model("abc!?", "abc!?") == "abc!?"


def test_external_replacement_updates_the_editor_without_invalidating_again():
    editor = BufferedTextInput("abc")
    editor.record_edit("abc!")

    assert editor.value_for_model("replacement", "abc!") == "replacement"
    assert not editor.record_edit("replacement")
    assert editor.value_for_model("abc!", "replacement") == "abc!"


def test_commit_on_finish_keeps_raw_draft_through_formatted_model_updates():
    editor = BufferedTextInput("ABC", hold_draft=True)

    editor.record_edit("ABCx")
    assert editor.value_for_model("ABCX") == "ABCx"
    editor.record_edit("ABCxy")
    assert editor.value_for_model("ABCX") == "ABCxy"
    assert editor.value_for_model("ABCXY") == "ABCxy"

    assert editor.finish_edit("ABCXY") == "ABCXY"
    assert editor.value_for_model("external") == "external"
