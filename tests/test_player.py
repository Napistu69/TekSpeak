from helpers import wait_for
from tekspeak.audio import NullOutput
from tekspeak.player import PAUSED, PLAYING, PREPARING, STOPPED, Player
from tekspeak.tts.engines import TestEngine

TEXT = "First sentence here. Second sentence here. Third sentence here."


def make():
    out = NullOutput()
    p = Player(TestEngine(), out, "test-a")
    p.set_text(TEXT)
    return p, out


def playing_at(p, i):
    return wait_for(lambda: p.state == PLAYING and p.index == i)


def test_play_advances_and_finishes():
    p, out = make()
    assert len(p.sentences) == 3
    p.play()
    assert playing_at(p, 0)
    out.finish()
    assert playing_at(p, 1)
    out.finish()
    assert playing_at(p, 2)
    out.finish()
    assert wait_for(lambda: p.state == STOPPED and p.finished)
    p.play()
    assert playing_at(p, 0)      # play after the end starts again from the top


def test_pause_resume():
    p, out = make()
    p.play()
    assert playing_at(p, 0)
    p.pause()
    assert p.state == PAUSED and out.state == "paused"
    p.resume()
    assert p.state == PLAYING and out.state == "playing"
    p.toggle()
    assert p.state == PAUSED
    p.toggle()
    assert p.state == PLAYING


def test_stop_keeps_position_and_play_continues_there():
    p, out = make()
    p.play()
    assert playing_at(p, 0)
    out.finish()
    assert playing_at(p, 1)
    p.stop()
    assert p.state == STOPPED and out.state == "idle" and p.index == 1
    p.play()
    assert playing_at(p, 1)


def test_next_prev():
    p, out = make()
    p.next()
    assert p.index == 1 and p.state == STOPPED
    p.prev()
    assert p.index == 0
    p.prev()
    assert p.index == 0           # stays at the start
    p.play()
    assert playing_at(p, 0)
    p.next()
    assert playing_at(p, 1)
    p.next()
    assert playing_at(p, 2)
    p.next()
    assert p.index == 2           # stays at the end
    p.prev()
    assert playing_at(p, 1)


def test_jump_starts_from_sentence():
    p, out = make()
    p.jump(2)
    assert playing_at(p, 2)
    p.jump(0)
    assert playing_at(p, 0)


def test_play_from_index():
    p, out = make()
    p.play(1)
    assert playing_at(p, 1)


def test_speed_and_volume_bounds():
    p, out = make()
    p.set_speed(5)
    assert p.speed == 2.0
    p.set_speed(0.1)
    assert p.speed == 0.5
    p.set_speed(1.25)
    assert p.speed == 1.25
    p.set_volume(150)
    assert p.volume == 100 and out.volume == 1.0
    p.set_volume(-3)
    assert p.volume == 0 and out.volume == 0.0
    p.set_volume(40)
    assert out.volume == 0.4


def test_speed_change_while_playing_restarts_sentence_faster():
    p, out = make()
    p.play()
    assert playing_at(p, 0)
    slow = out.played[-1].seconds
    p.set_speed(2.0)
    assert wait_for(lambda: p.state == PLAYING and len(out.played) >= 2)
    assert out.played[-1].seconds < slow
    assert p.index == 0


def test_nothing_to_read():
    out = NullOutput()
    p = Player(TestEngine(), out)
    p.play()
    assert p.state == STOPPED and p.error


def test_engine_error_stops_cleanly():
    class Broken(TestEngine):
        def synthesize(self, text, voice, speed):
            raise RuntimeError("boom")
    out = NullOutput()
    p = Player(Broken(), out)
    p.set_text(TEXT)
    p.play()
    assert wait_for(lambda: p.state == STOPPED and "boom" in p.error)


def test_pause_while_preparing_holds():
    import threading
    gate = threading.Event()

    class Slow(TestEngine):
        def synthesize(self, text, voice, speed):
            gate.wait(2)
            return super().synthesize(text, voice, speed)
    out = NullOutput()
    p = Player(Slow(), out)
    p.set_text(TEXT)
    p.play()
    assert p.state == PREPARING
    p.pause()
    gate.set()
    assert wait_for(lambda: out.state == "paused")
    assert p.state == PAUSED
    p.resume()
    assert p.state == PLAYING and out.state == "playing"
