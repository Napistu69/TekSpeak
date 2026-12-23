import time


def wait_for(pred, timeout=5.0, app=None):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if app is not None:
            app.processEvents()
        if pred():
            return True
        time.sleep(0.005)
    return pred()
