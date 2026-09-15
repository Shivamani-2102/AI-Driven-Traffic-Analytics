"""Adaptive signal RECOMMENDATION engine (decision-support only).
HUMAN APPROVAL REQUIRED — never physical control."""
def recommend(density_n_s, density_e_w, emergency_present=False, emergency_dir=None):
    if emergency_present:
        return {"recommended_action": "PRIORITIZE EMERGENCY ROUTE",
                "green_time": 45, "reason": f"Emergency vehicle detected on {emergency_dir or 'approach'} — clear priority path",
                "priority_direction": emergency_dir or "EMERGENCY", "confidence": 0.95}
    if density_n_s > density_e_w * 1.4:
        return {"recommended_action": "INCREASE NORTH-SOUTH GREEN PHASE",
                "green_time": min(60, 25 + int(density_n_s)), "reason": f"High traffic N-S ({density_n_s:.0%} density) vs low E-W",
                "priority_direction": "NORTH-SOUTH", "confidence": 0.85}
    if density_e_w > density_n_s * 1.4:
        return {"recommended_action": "INCREASE EAST-WEST GREEN PHASE",
                "green_time": min(60, 25 + int(density_e_w)), "reason": f"High traffic E-W ({density_e_w:.0%} density) vs low N-S",
                "priority_direction": "EAST-WEST", "confidence": 0.85}
    return {"recommended_action": "MAINTAIN CURRENT CYCLE",
            "green_time": 30, "reason": "Balanced traffic on both axes",
            "priority_direction": "BALANCED", "confidence": 0.7}
