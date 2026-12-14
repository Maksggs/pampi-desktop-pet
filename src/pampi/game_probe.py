"""A short proof that the packaged game renders the current item poses."""
from .props import Status


def check_game_items(preview):
    stage = preview.stage
    preview.timer.stop()
    start = stage.now.elapsed()
    ticks = [start]
    stage.now = type("ProbeClock", (), {"elapsed": lambda self: ticks[0]})()

    def at(offset):
        ticks[0] = start + offset
        stage.fresh()

    def expect(condition, message):
        if not condition:
            raise RuntimeError(message)

    note = stage.game.note(start, carry_for=1000)
    expect(note is not None and stage.game.place_carried_note(note, start),
           "could not start a note handoff")
    at(0)
    reference, planted = stage._placed_frame()
    at(55)
    nod, still = stage._placed_frame()
    expect(stage.pose.note_place == (note, 110) and nod.image != reference.image
           and still.bottom() == planted.bottom(), "the note nod did not keep its ground anchor")
    at(110)
    paper = stage.game.props.current(note, stage.game.desk)
    expect(paper is not None and paper.status is Status.ON_GROUND
           and stage.pose.note_place == (note, 220), "note did not reach the ground at contact")
    expect(stage.game.click_item(note, ticks[0]), "grounded note did not open")
    at(350)
    toy = stage.game.toy(stage.pose.motion.ground_x, ticks[0])
    at(350)
    expect(toy is not None, "could not create a toy")
    before = stage.game.props.current(toy, stage.game.desk)
    ground = stage._item_box(before)
    at(460)
    lean, lean_box = stage._placed_frame()
    expect(lean.image != reference.image and lean_box.bottom() == planted.bottom(),
           "the toy pickup did not keep its ground anchor")
    at(570)
    carried = stage.game.props.current(toy, stage.game.desk)
    expect(carried is not None and carried.status is Status.CARRIED
           and stage._item_box(carried) == ground, "toy moved before contact")
    at(680)
    carried = stage.game.props.current(toy, stage.game.desk)
    expect(carried is not None and stage._item_box(carried).y() < ground.y(),
           "the same toy did not rise to the muzzle")
    expect(not preview.grab().toImage().isNull(), "the pickup did not render")
    return {"note_handoff": True, "toy_pickup": True}
