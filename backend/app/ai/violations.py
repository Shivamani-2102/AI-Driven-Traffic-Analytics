from datetime import datetime, timezone

def check_wrong_way(track, direction, allowed, min_px=40, confirm=10):
    if len(track.history) < confirm: return None
    if abs(track.history[-1][0] - track.history[-confirm][0]) < min_px: return None
    if direction != allowed:
        return {"type": "WRONG_WAY", "confidence": 0.8,
                "message": f"Wrong-way vehicle detected: Track #{track.id} moving {direction}"}
    return None

def check_illegal_parking(track, in_restricted_zone, threshold_frames, min_conf=0.5):
    if in_restricted_zone and track.stationary_frames >= threshold_frames and track.conf >= min_conf:
        return {"type": "ILLEGAL_PARKING", "confidence": min(0.9, track.conf + 0.1),
                "message": f"Illegal parking: Track #{track.id} stationary in no-parking zone"}
    return None

def check_overspeed(track, est_kmh, speed_limit):
    if est_kmh > speed_limit:
        return {"type": "OVER_SPEED", "confidence": 0.75,
                "message": f"Over-speed: Track #{track.id} at {est_kmh:.0f} km/h (limit {speed_limit:.0f})"}
    return None

def check_accident_candidate(tracks, speed_drop_thresh=25.0):
    """Heuristic 'Accident Candidate Detection' baseline — NOT a validated
    accident classifier. Uses sudden velocity drop + proximity overlap."""
    ids = list(tracks.values())
    for i, a in enumerate(ids):
        for b in ids[i+1:]:
            if a.stationary_frames > 5 and getattr(a, "prev_speed", 0) > speed_drop_thresh:
                ax1, ay1, ax2, ay2 = a.box; bx1, by1, bx2, by2 = b.box
                if ax1 < bx2 and bx1 < ax2 and ay1 < by2 and by1 < ay2:
                    return {"severity": "HIGH_CONFIDENCE", "confidence": 0.6,
                            "involved": [a.id, b.id]}
        a.prev_speed = getattr(a, "speed_px", 0)
    return None

def now(): return datetime.now(timezone.utc)
