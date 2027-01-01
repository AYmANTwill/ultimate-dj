"""Questions after a set: few, varied, about what was really heard."""
from app.engine import debrief
from app.engine.set_story import Move, Play


def _play(moves=(), start=0.0, end=150.0, title="A"):
    return Play("/a", title, 1, start, [
        Move(t, action, 1.0, "drop", heard, False)
        for t, action, heard in moves], start, end)


def _kinds(*plays, limit=5):
    return [q.kind for q in debrief.questions(list(plays), limit)]


def test_a_plain_passage_raises_no_question():
    assert _kinds(_play([(5, "hot cue 1", True), (60, "loop 4", True),
                         (70, "loop exit", True)])) == []


def test_bursts_count_only_when_the_room_heard_them():
    jumps = [(50 + i, "jump -8") for i in range(5)]
    assert _kinds(_play([(*j, True) for j in jumps])) == ["jumps"]
    assert _kinds(_play([(*j, False) for j in jumps])) == []


def test_a_loop_kept_until_the_exit_is_asked_about():
    question, = debrief.questions([_play([(60, "loop 4", True)])])
    assert question.kind == "exit loop"
    assert "90 s" in question.text and "1:00" in question.text


def test_a_loop_too_long_to_be_true_is_not_asked_about():
    loop = [(10, "loop 4", True)]
    assert "exit loop" not in _kinds(_play(loop, end=384))


def test_a_long_stretch_of_two_basses_is_asked_about():
    plays = [_play(title="Old"), _play(start=100, end=300, title="New")]
    question, = debrief.questions(plays, basses=[(105.0, 12.0), (120.0, 45.0)])
    assert question.kind == "two basses" and question.t == 120
    assert "« New »" in question.text and "45 s" in question.text
    assert debrief.questions(plays, basses=[(105.0, 12.0)]) == []


def test_titles_are_read_as_people_say_them():
    title = "12 - [DIRW11] Gloria Estefan - Conga (Edit) [FREE DOWNLOAD]"
    question, = debrief.questions([_play(end=10, title=title)])
    assert "« Gloria Estefan - Conga (Edit) »" in question.text


def test_different_patterns_come_first_and_five_is_the_most():
    loops = [_play([(200 * i + 20, "loop 4", True)], 200 * i, 200 * i + 150,
                   f"L{i}") for i in range(8)]
    short = _play(start=5000, end=5030, title="S")
    asked = debrief.questions([*loops, short])
    assert len(asked) == 5 and "short play" in [q.kind for q in asked]
    assert [q.t for q in asked] == sorted(q.t for q in asked)
