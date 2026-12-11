"""Optional sheer shirt on the recreate mannequin.

Recipes with no ``performer.shirt`` are unchanged: the top colour stays
painted on the body. A shirt is a separate shell over a skin-coloured body,
with opaque trim. Its opacity is one number for the whole shot, or one
number per frame, so a shot can step the cloth down and show what is behind it.
"""


def _unit(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= float(value) <= 1:
        raise ValueError(f"{where} must be from 0 to 1.")
    return float(value)


def _rgb(value, where):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{where} must be three components from 0 to 1.")
    return [_unit(channel, where) for channel in value]


def normalize_shirt(shirt):
    """Raise ValueError when a shirt block is malformed. Return a checked copy."""
    if shirt is None:
        return None
    if not isinstance(shirt, dict):
        raise ValueError("performer.shirt must be an object.")
    unknown = set(shirt)-{"opacity", "color", "trim", "clearance_m"}
    if unknown:
        raise ValueError(f"Unknown shirt fields: {sorted(unknown)}")
    opacity = shirt.get("opacity", 1.)
    if isinstance(opacity, (list, tuple)):
        if not opacity:
            raise ValueError("Shirt opacity list is empty.")
        opacity = [_unit(value, "Shirt opacity") for value in opacity]
    else:
        opacity = _unit(opacity, "Shirt opacity")
    checked = {"opacity": opacity}
    if "color" in shirt:
        checked["color"] = _rgb(shirt["color"], "Shirt color")
    if "trim" in shirt:
        checked["trim"] = _rgb(shirt["trim"], "Shirt trim")
    if "clearance_m" in shirt:
        clearance = shirt["clearance_m"]
        if isinstance(clearance, bool) or not isinstance(clearance, (int, float)) or not 0 <= float(clearance) <= .05:
            raise ValueError("Shirt clearance must be from 0 to 0.05 metres.")
        checked["clearance_m"] = float(clearance)
    return checked


def studio_color(scene):
    """The flat studio backdrop, or None when the shot keeps the outdoor sky."""
    if not isinstance(scene, dict) or scene.get("studio") is None:
        return None
    return _rgb(scene["studio"], "Studio colour")


def frame_opacity(shirt, index, override=None):
    """Opacity for one frame. ``override`` replaces the recipe for a single render.

    A number applies to every frame. A list is per frame; past the end, the last
    value holds. ``override`` 0 is a real opacity, not "absent".
    """
    if override is not None:
        return _unit(override, "Shirt opacity")
    if not shirt:
        return None
    opacity = shirt.get("opacity", 1.) if isinstance(shirt, dict) else shirt
    if isinstance(opacity, (list, tuple)):
        if not opacity:
            raise ValueError("Shirt opacity list is empty.")
        return _unit(opacity[min(index, len(opacity)-1)], "Shirt opacity")
    return _unit(opacity, "Shirt opacity")


def opacity_ramp(start=1., stop=.12, steps=5):
    """Inclusive endpoints, decreasing. Used by the shirt study, not required in a hand-written recipe."""
    if isinstance(steps, bool) or not isinstance(steps, int) or not 2 <= steps <= 64:
        raise ValueError("Shirt opacity steps must be from 2 to 64.")
    start, stop = _unit(start, "Shirt opacity"), _unit(stop, "Shirt opacity")
    if stop > start:
        raise ValueError("An opacity study decreases; stop must be at or below start.")
    return [round(start+(stop-start)*i/(steps-1), 4) for i in range(steps)]
