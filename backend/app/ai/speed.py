class SpeedEstimator:
    """Baseline displacement-based estimator. LABEL AS 'Estimated Speed'
    until calibrated with real-world reference measurements."""
    def __init__(self, pixels_per_meter=8.0, fps=25.0, calibration_factor=1.0):
        self.ppm, self.fps, self.cal = pixels_per_meter, fps, calibration_factor

    def kmh(self, px_per_frame: float) -> float:
        m_per_s = (px_per_frame * self.ppm) / self.fps
        return round(m_per_s * 3.6 * self.cal, 1)
