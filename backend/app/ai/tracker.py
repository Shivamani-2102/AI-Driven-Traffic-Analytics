"""Lightweight IoU+centroid tracker (ByteTrack-compatible interface).
If ultralytics ByteTrack is available via model.track(), pipeline uses it; this
baseline keeps the app runnable without extra deps."""
import numpy as np
from collections import defaultdict

class Track:
    def __init__(self, tid, cls, box):
        self.id, self.cls, self.box = tid, cls, box
        self.centroid = self._c(box)
        self.history = [self.centroid]
        self.speed = 0.0
        self.frames = 1
        self.stationary_frames = 0

    def _c(self, b): return ((b[0]+b[2])/2, (b[1]+b[3])/2)

class SimpleTracker:
    def __init__(self, iou_thr=0.3, max_lost=15):
        self.tracks, self.next_id, self.iou_thr, self.max_lost = {}, 1, iou_thr, max_lost

    def _iou(self, a, b):
        x1, y1 = max(a[0], b[0]), max(a[1], b[1])
        x2, y2 = min(a[2], b[2]), min(a[3], b[3])
        inter = max(0, x2-x1) * max(0, y2-y1)
        A = (a[2]-a[0])*(a[3]-a[1]); B = (b[2]-b[0])*(b[3]-b[1])
        return inter / (A + B - inter + 1e-6)

    def update(self, detections):
        assigned = set()
        for t in self.tracks.values():
            best, bi = self.iou_thr, -1
            for i, d in enumerate(detections):
                if i in assigned: continue
                if d["cls"] != t.cls: continue
                v = self._iou(t.box, d["box"])
                if v > best: best, bi = v, i
            if bi >= 0:
                assigned.add(bi)
                new_c = t._c(detections[bi]["box"])
                t.speed_px = np.linalg.norm(np.array(new_c) - np.array(t.centroid))
                t.centroid = new_c; t.box = detections[bi]["box"]
                t.history.append(new_c); t.history = t.history[-50:]
                t.frames += 1
                t.conf = detections[bi]["conf"]
                t.stationary_frames = t.stationary_frames + 1 if t.speed_px < 2 else 0
            else:
                t.frames -= 1
        for i, d in enumerate(detections):
            if i not in assigned:
                self.tracks[self.next_id] = Track(self.next_id, d["cls"], d["box"])
                self.tracks[self.next_id].conf = d["conf"]
                self.next_id += 1
        self.tracks = {k: v for k, v in self.tracks.items() if v.frames > -self.max_lost}
        return self.tracks

    def direction(self, track):
        if len(track.history) < 8: return "UNKNOWN"
        dx = track.history[-1][0] - track.history[-8][0]
        dy = track.history[-1][1] - track.history[-8][1]
        if abs(dx) > abs(dy): return "EAST" if dx > 0 else "WEST"
        return "SOUTH" if dy > 0 else "NORTH"
