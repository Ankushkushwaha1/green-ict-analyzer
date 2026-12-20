"""Energy formulas, and the rules that work out suited values for a plan."""
import math

# Every input of the app: (default, lowest, highest)
FIELDS = {
    "emission_factor": (0.70, 0.01, None),
    "wifi_power": (12.0, 1.0, None),
    "four_g_intensity": (0.0200, 0.0001, None),
    "five_g_intensity": (0.0100, 0.0001, None),
    "fibre_intensity": (0.0050, 0.0001, None),
    "routers": (1, 1, None),
    "wifi_hours": (12.0, 1.0, 24.0),
    "wifi_off_hours": (2.0, 0.0, 24.0),
    "mobile_data": (5.0, 0.0, None),
    "four_g_share": (50, 0, 100),
    "five_g_share": (30, 0, 100),
    "computers": (40, 1, None),
    "computer_power": (120.0, 1.0, None),
    "active_hours": (6.0, 0.0, 24.0),
    "idle_hours": (2.0, 0.0, 24.0),
    "sleep_power": (5.0, 0.0, None),
    "sleep_hours": (2.0, 0.0, 24.0),
}

# The inputs that describe the plan. All the others describe the situation today.
PLAN_FIELDS = {
    "wifi": ["wifi_off_hours"],
    "mobile": ["four_g_share", "five_g_share"],
    "lab": ["sleep_hours"],
}


# ---------- Formulas ----------
def energy_use(v):
    """Energy in kWh per day for each area, as (before, after)."""
    wifi_watts = v["routers"] * v["wifi_power"]
    wifi_off = min(v["wifi_off_hours"], v["wifi_hours"])

    fibre_share = 100 - v["four_g_share"] - v["five_g_share"]
    energy_per_gb = (
        v["four_g_share"] / 100 * v["four_g_intensity"]
        + v["five_g_share"] / 100 * v["five_g_intensity"]
        + fibre_share / 100 * v["fibre_intensity"]
    )

    lab_after = (
        v["computer_power"] * (v["active_hours"] + v["idle_hours"] - v["sleep_hours"])
        + v["sleep_power"] * v["sleep_hours"]
    )
    return {
        "wifi": (wifi_watts * v["wifi_hours"] / 1000, wifi_watts * (v["wifi_hours"] - wifi_off) / 1000),
        "mobile": (v["mobile_data"] * v["four_g_intensity"], v["mobile_data"] * energy_per_gb),
        "lab": (
            v["computers"] * v["computer_power"] * (v["active_hours"] + v["idle_hours"]) / 1000,
            v["computers"] * lab_after / 1000,
        ),
    }


def saving(v, area="all"):
    """Energy saved in kWh per day, for one area or for all of them."""
    use = energy_use(v)
    return sum(before - after for name, (before, after) in use.items() if area in ("all", name))


def energy_before(v, area="all"):
    return sum(before for name, (before, _) in energy_use(v).items() if area in ("all", name))


def saving_percent(v):
    total = energy_before(v)
    return saving(v) / total * 100 if total > 0 else 0


# ---------- Suited values ----------
def change(v, area, part):
    """Plan values for one area. part = 1 is the biggest sensible change, 0 is no change."""
    if area == "mobile":
        # The less energy a network needs per GB, the more data it gets.
        weight = {net: 1 / v[f"{net}_intensity"] for net in ("four_g", "five_g", "fibre")}
        best_4g, best_5g = (int(100 * weight[net] / sum(weight.values())) for net in ("four_g", "five_g"))
        return {"four_g_share": int(100 - part * (100 - best_4g)), "five_g_share": int(part * best_5g)}

    if area == "wifi":
        field, most = "wifi_off_hours", free_wifi_hours(v)
    else:
        field, most = "sleep_hours", v["idle_hours"]
    quarters = math.ceil(round(part * most * 4, 6))  # whole quarter hours, rounded up
    return {field: min(most, quarters / 4)}


def free_wifi_hours(v):
    """Hours when the WiFi is on but the lab is closed."""
    return max(0.0, v["wifi_hours"] - v["active_hours"] - v["idle_hours"])


def part_needed(v, areas, kwh):
    """How much of the biggest change is needed to save this many kWh."""
    nothing, everything = dict(v), dict(v)
    for area in areas:
        nothing.update(change(v, area, 0))
        everything.update(change(v, area, 1))
    possible = saving(everything) - saving(nothing)
    return (kwh - saving(nothing)) / possible if possible > 0 else 1.0


def suited_values(form, given, targets):
    """Complete the numbers from a file so that they suit its plan.

    form    - the numbers in the form now
    given   - the numbers found in the file
    targets - wanted saving in %: "all", one area, or "sleep" (% of the idle hours)

    Returns all values, and for each one that was worked out the reason:
    a text key from the language files with its numbers.
    """
    v, why = {**form, **given}, {}

    def put(values, reason, **numbers):
        v.update(values)
        why.update(dict.fromkeys(values, (reason, numbers)))

    # Hours that the file leaves out must still fit with the ones it gives.
    if "idle_hours" not in given and v["sleep_hours"] > v["idle_hours"] and "sleep_hours" in given:
        put({"idle_hours": v["sleep_hours"]}, "why_fit")
    if v["active_hours"] + v["idle_hours"] > 24:
        if "idle_hours" not in given:
            put({"idle_hours": 24 - v["active_hours"]}, "why_fit")
        elif "active_hours" not in given:
            put({"active_hours": 24 - v["idle_hours"]}, "why_fit")

    # Network shares: two known shares give the third, one known share leaves the rest on 4G.
    fibre = v.pop("fibre_share", None)
    if fibre is not None and "four_g_share" not in given:
        five = given.get("five_g_share", 0)
        put({"four_g_share": max(0, 100 - fibre - five)}, "why_rest")
        if "five_g_share" not in given:
            put({"five_g_share": 0}, "why_rest")
    elif fibre is not None and "five_g_share" not in given:
        put({"five_g_share": max(0, 100 - fibre - v["four_g_share"])}, "why_rest_5g")
    elif "four_g_share" in given and "five_g_share" not in given:
        rest = 100 - v["four_g_share"]
        five, fib = 1 / v["five_g_intensity"], 1 / v["fibre_intensity"]
        put({"five_g_share": int(rest * five / (five + fib))}, "why_share")
    elif "five_g_share" in given and "four_g_share" not in given:
        put({"four_g_share": 100 - v["five_g_share"]}, "why_rest")

    # Plan values that the file does not give.
    open_areas = [a for a, fields in PLAN_FIELDS.items() if not any(f in given or f in why for f in fields)]

    if "sleep" in targets and "lab" in open_areas:
        put(change(v, "lab", min(1, targets["sleep"] / 100)), "why_sleep_part", target=targets["sleep"])
        open_areas.remove("lab")
    if "wifi" in targets and "wifi" in open_areas:
        put({"wifi_off_hours": v["wifi_hours"] * min(1, targets["wifi"] / 100)}, "why_area", target=targets["wifi"])
        open_areas.remove("wifi")
    for area in ("mobile", "lab"):
        if area in targets and area in open_areas:
            others = saving(v) - saving(v, area)
            kwh = others + targets[area] / 100 * energy_before(v, area)
            part = min(1, max(0, part_needed(v, [area], kwh)))
            put(change(v, area, part), "why_area", target=targets[area])
            open_areas.remove(area)

    part, target = 1, targets.get("all")
    if target is not None and open_areas:
        part = part_needed(v, open_areas, target / 100 * energy_before(v))
    if part > 0:
        reasons = {"wifi": "why_wifi", "mobile": "why_share", "lab": "why_sleep"}
        for area in open_areas:
            reason = "why_target" if part < 1 else reasons[area]
            put(change(v, area, min(1, part)), reason, target=target, wifi=v["wifi_hours"],
                lab=v["active_hours"] + v["idle_hours"], free=free_wifi_hours(v))
    elif v["sleep_hours"] > v["idle_hours"]:
        # The target is already reached, so the rest stays as it is, as long as it fits.
        put({"sleep_hours": v["idle_hours"]}, "why_fit")

    for field in FIELDS:
        v[field] = type(FIELDS[field][0])(v[field])  # whole numbers stay whole
    return v, why
