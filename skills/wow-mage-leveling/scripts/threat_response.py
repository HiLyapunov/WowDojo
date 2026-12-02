"""Read the visible addon indicator and dispatch interruptible keyboard input."""
import time
from PIL import ImageGrab
import server


class Adds(Exception):
    pass


def decode(rgb):
    r,g,b = rgb
    flags = round((g-16)/12)
    if min(abs(r-68), abs(r-148)) > 3 or abs(b-228)>3 or not 0<=flags<=15 or abs(16+12*flags-g)>3:
        return None
    return r>100, flags


class Threat:
    def __init__(self, dc, pixel):
        self.dc, self.pixel = dc, pixel
        box = (875, 0, 1045, 70)
        im = ImageGrab.grab(box).convert("RGB")
        for y in range(2, im.height-2):
            for x in range(2, im.width-2):
                sample = decode(im.getpixel((x,y)))
                if sample and all(decode(im.getpixel((x+dx,y+dy)))==sample for dx,dy in ((-2,0),(2,0),(0,-2),(0,2))):
                    self.xy = (x+box[0], y)
                    self.beat, self.changed = sample[0], time.monotonic()
                    for _ in range(32):
                        self.read()
                        if self.beat != sample[0]: return
                        time.sleep(.015)
                    raise RuntimeError("Threat indicator heartbeat missing")
        raise RuntimeError("Threat addon not visible; reload the UI before pulling")

    def read(self):
        p = self.pixel(self.dc,*self.xy)
        data = decode((p&255, (p>>8)&255, (p>>16)&255))
        if data is None: raise RuntimeError("Threat indicator obscured")
        beat, flags = data
        if beat != self.beat: self.beat, self.changed = beat,time.monotonic()
        if time.monotonic()-self.changed>.65: raise RuntimeError("Stale threat indicator")
        return flags


def hold(vk, seconds, poll):
    poll()
    flags = 1 if vk == 37 else 0
    key = server.Input(1, server.Payload(keyboard=server.Keyboard(key=vk, flags=flags)))
    server.send(key)
    try:
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            time.sleep(.015)
            poll()
    finally:
        key.payload.keyboard.flags |= 2
        server.send(key)


def escape_route(poll):
    # Pull setup establishes a clear corridor behind the mage. Forward movement
    # interrupts casting; the brief backstep also cancels a stationary cast.
    flags=poll()
    if not flags & 1: return
    def active():
        f = poll()
        if not f & 1: raise Disengaged()
        return f
    try:
        hold(ord("S"), .08, active)
        if active() & 4: hold(ord("R"), .04, active)
        hold(37, 1, active)  # Verified LEFT binding and 180 deg/s turn speed.
        hold(ord("W"), 8, active)
    except Disengaged:
        return
    print("Retreat corridor exhausted; inspect terrain immediately", flush=True)


class Disengaged(Exception):
    pass
