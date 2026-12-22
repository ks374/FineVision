"""Optical control rig for a calibrated EyeLink/PsychoPy station."""
from contextlib import suppress
from math import isfinite

from .core import REFERENCES, Sample
from .task import MouseRig


class CalibratedPairRig(MouseRig):
    """Shared display for two optical stimuli in calibrated brightness units."""

    def __init__(self, win, layout, config, output, *, scope, point):
        from psychopy import visual

        self.win = win
        self.layout = layout
        self.config = config
        self.output = output
        self.rgb = {level: float(config["gray_rgb"][str(level)]) for level in REFERENCES}
        radius = float(config["patch_radius_px"])
        if (not 0 < radius <= layout.choice_radius
                or not all(-1 <= value <= 1 for value in self.rgb.values())):
            raise ValueError("Invalid optical rig calibration")
        self.patch = visual.Circle(win, radius=radius, lineColor=None, colorSpace="rgb")

    def draw_pair(self):
        for position, level in zip((self.layout.left, self.layout.right), self.levels):
            self.patch.pos = position
            self.patch.fillColor = [self.rgb[level]] * 3
            self.patch.draw()


class OpticalRig(CalibratedPairRig):
    """Standalone PyLink optical rig."""

    def __init__(self, win, layout, config, output, *, scope, point):
        super().__init__(win, layout, config, output, scope=scope, point=point)
        self.tracker = None
        self.recording = False
        self.edf_open = False
        self.remote_edf = "BR" + output.name[-6:].upper() + ".EDF"
        self.eye = config["eye"]
        if self.eye not in ("left", "right"):
            raise ValueError("Specify the calibrated left or right eye")

    def __enter__(self):
        import pylink
        from EyeLinkCoreGraphicsPsychoPy import EyeLinkCoreGraphicsPsychoPy

        if not self.config.get("eyelink_host"):
            raise ValueError("Specify the real EyeLink Host address")
        self.tracker = pylink.EyeLink(self.config["eyelink_host"])
        try:
            if self.tracker.isConnected() <= 0:
                raise RuntimeError("EyeLink host connection failed")
            self.tracker.setOfflineMode()
            if self.tracker.openDataFile(self.remote_edf) != 0:
                raise RuntimeError("Could not open EyeLink EDF")
            self.edf_open = True
            print(f"EyeLink Host EDF: {self.remote_edf}", flush=True)
            width, height = self.layout.size
            coords = f"0 0 {width-1} {height-1}"
            self.tracker.sendCommand(f"screen_pixel_coords = {coords}")
            self.tracker.sendMessage(f"DISPLAY_COORDS {coords}")
            self.tracker.sendCommand("link_sample_data = LEFT,RIGHT,GAZE,AREA,STATUS")
            self.tracker.sendCommand("file_sample_data = LEFT,RIGHT,GAZE,AREA,STATUS")
            graphics = EyeLinkCoreGraphicsPsychoPy(self.tracker, self.win)
            pylink.openGraphicsEx(graphics)
            if self.tracker.doTrackerSetup() not in (None, 0):
                raise RuntimeError("EyeLink calibration/setup exited with an error")
            if self.tracker.startRecording(1, 1, 1, 1) != 0:
                raise RuntimeError("EyeLink recording could not start")
            self.recording = True
            pylink.pumpDelay(100)
            if not self.tracker.waitForBlockStart(500, 1, 0):
                raise RuntimeError("No EyeLink link-sample stream")
            return self
        except BaseException:
            with suppress(Exception):
                self.__exit__()
            raise

    def __exit__(self, *error):
        try:
            if self.recording:
                self.tracker.stopRecording()
            if self.edf_open:
                self.tracker.setOfflineMode()
                self.tracker.closeDataFile()
                destination = self.output / "gaze.edf"
                self.tracker.receiveDataFile(self.remote_edf, str(destination))
                if not destination.is_file() or destination.stat().st_size == 0:
                    raise RuntimeError(f"EDF transfer failed; retrieve {self.remote_edf} from Host")
        finally:
            self.tracker.close()

    def sample(self):
        if self.tracker.isConnected() <= 0 or self.tracker.isRecording() != 0:
            raise RuntimeError("EyeLink recording interrupted")
        raw = self.tracker.getNewestSample()
        if raw is None:
            return None
        if self.eye == "left":
            eye = raw.getLeftEye() if raw.isLeftSample() else None
        else:
            eye = raw.getRightEye() if raw.isRightSample() else None
        if eye is None or eye.getPupilSize() <= 0:
            return None
        x, y = eye.getGaze()
        width, height = self.layout.size
        if not (isfinite(x) and isfinite(y) and 0 <= x < width and 0 <= y < height):
            return None
        return Sample(raw.getTime() / 1000, x - width / 2, height / 2 - y)

    def marker(self, message):
        self.tracker.sendMessage(message)
