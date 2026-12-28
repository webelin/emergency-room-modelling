"""Animated view of one simulation run, created with vidigi.

The animation is built from the logs of a finished run, so it does not influence the simulation.
"""
import html
import math
import webbrowser
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.offline import get_plotlyjs
from vidigi.animation import animate_activity_log
from vidigi.utils import ArrivalPosition, EventPosition, ExitPosition, create_event_position_df

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"
PAGE_TEMPLATE = Path(__file__).resolve().parent / "animation_page.html"

PATIENT_ICONS = {1: "🩻", 2: "🦵", 3: "🦴", 4: "🩹"}
PATIENT_LABELS = {
    1: "Type 1: X-ray",
    2: "Type 2: plaster removal",
    3: "Type 3: plaster renewal + X-ray",
    4: "Type 4: wound dressing",
}
PRIORITY_COLOR = "#FFC400"
PRIORITY_SIZE = 27
INVISIBLE_ICON = "\ufeff"


@dataclass
class Room:
    """Positions of the patients, the queue and the name of a room."""
    label: str
    label_position: tuple[int, int]
    capacity: int  # number of patients who can be treated at the same time
    staff_icon: str
    last_place: tuple[int, int]  # the other places are on the left of it
    queue_front: tuple[int, int]
    queue_direction: str  # side on which the next patients line up
    path: list[tuple[int, int]]  # way from the entrance to the places
    queue_path: list[tuple[int, int]]  # way from the entrance to the line on which the queue is reached


PLACE_GAP = 70  # distance between two places in a room
STAFF_OFFSET = -48  # the staff stands below the patient
PATIENT_GAP = 38  # distance between two waiting patients
QUEUE_ROW = 4  # patients per row of a queue
QUEUE_ROW_GAP = 40

START_TIME = "07:30:00"
MINUTE_DURATION = 1000  # milliseconds per frame when playing the animation at speed 1
WALK_STEPS = 10  # steps of a walk between two frames, must be at least the number of corners + 1

# The floor plan is traced from figure 1 of the project specification
CANVAS_WIDTH, CANVAS_HEIGHT = 1500, 1100
PIXELS_PER_UNIT = 0.6

ENTRANCE = (117, 555)
EXIT = (175, 397)

# Corners and crossings of the paths
REGISTRATION_CORNER = (117, 858)
WAITING_CORNER = (632, 858)
WARD_CROSSING = (632, 588)
EXIT_CROSSING = (632, 397)
XRAY_CROSSING = (362, 397)

TO_WAITING_AREA = [ENTRANCE, REGISTRATION_CORNER, WAITING_CORNER]
TO_EXIT = [*TO_WAITING_AREA, EXIT_CROSSING, EXIT]

ROOMS = {
    "Registration": Room(
        "Registration", (130, 605), 1, "🧑‍💼", (170, 800), (180, 690), "left",
        path=[ENTRANCE, (117, 800)], queue_path=[ENTRANCE],
    ),
    "CW1": Room(
        "Casualty Ward CW1", (421, 480), 2, "🧑‍⚕️", (455, 614), (602, 755), "left",
        path=[*TO_WAITING_AREA, WARD_CROSSING, (500, 588)], queue_path=TO_WAITING_AREA,
    ),
    "CW2": Room(
        "Casualty Ward CW2", (800, 480), 2, "🧑‍⚕️", (835, 614), (662, 755), "right",
        path=[*TO_WAITING_AREA, WARD_CROSSING, (720, 588)], queue_path=TO_WAITING_AREA,
    ),
    "XRay": Room(
        "X-raying", (362, 48), 2, "☢️", (397, 190), (332, 310), "left",
        path=[*TO_WAITING_AREA, EXIT_CROSSING, XRAY_CROSSING, (362, 235)],
        queue_path=[*TO_WAITING_AREA, EXIT_CROSSING, XRAY_CROSSING],
    ),
    "Plaster": Room(
        "Plaster Room", (625, 48), 1, "🧑‍⚕️", (632, 190), (665, 310), "right",
        path=[*TO_WAITING_AREA, (632, 235)], queue_path=TO_WAITING_AREA,
    ),
}

WAITING_AREA_CENTER = (610, 860)
WAITING_AREA_RADIUS = 212

# Lines through the given points. The gaps between them are the doors
WALLS = [
    # Registration
    [(75, 649), (38, 649), (38, 942), (415, 942)],
    [(168, 649), (218, 649), (218, 818)],
    [(218, 895), (218, 942)],
    [(218, 774), (416, 774)],
    # Casualty wards
    [(543, 615), (543, 659), (300, 659), (300, 510), (543, 510), (543, 550)],
    [(680, 615), (680, 660), (920, 660), (920, 510), (680, 510), (680, 550)],
    # X-ray and plaster room
    [(300, 268), (233, 268), (233, 78), (757, 78), (757, 268), (683, 268)],
    [(420, 268), (563, 268)],
    [(492, 268), (492, 78)],
]
PATHS = [
    [(117, 625), REGISTRATION_CORNER, WAITING_CORNER, (632, 235)],
    [(500, 588), (720, 588)],
    [EXIT_CROSSING, (205, 397)],
    [XRAY_CROSSING, (362, 235)],
]
# Position and direction of the arrows on the paths
ARROWS = [
    ((117, 645), (0, 1)),
    ((330, 858), (1, 0)),
    ((575, 588), (-1, 0)),
    ((695, 588), (1, 0)),
    ((632, 455), (0, -1)),
    ((250, 397), (-1, 0)),
    ((362, 262), (0, -1)),
    ((632, 262), (0, -1)),
]


def assign_places(visits):
    """Give every visit the number of a free place (doctor, X-ray unit, ...) in its room."""
    free_from = {name: [0.0] * room.capacity for name, room in ROOMS.items()}
    for visit in sorted(visits, key=lambda visit: visit["start"]):
        places = free_from[visit["room"]]
        place = next((i for i, time in enumerate(places) if time <= visit["start"]), None)
        if place is None:
            raise ValueError(f"More patients in {visit['room']} than ROOMS allows")
        places[place] = visit["end"]
        visit["place"] = place + 1


def mark_prioritised(visits):
    """Mark every visit that started before the visit of someone who joined the same queue earlier."""
    for visit in visits:
        visit["prioritised"] = any(
            other["room"] == visit["room"]
            and other["waiting_since"] < visit["waiting_since"]
            and other["start"] > visit["start"]
            for other in visits
        )


def create_visits(logs):
    """Return one entry per patient and treatment, with the patients numbered by arrival."""
    patients = []
    for patient_type, patient_logs, _, total_time in logs:
        # Rounding errors must not put the arrival after the start of the registration
        arrival = min(patient_logs[-1].timestamp - total_time, patient_logs[0].timestamp)
        patients.append({"type": int(patient_type), "logs": patient_logs, "arrival": arrival})
    patients.sort(key=lambda patient: patient["arrival"])

    visits = []
    for patient_id, patient in enumerate(patients, start=1):
        waiting_since = patient["arrival"]
        for start_log, end_log in zip(patient["logs"][::2], patient["logs"][1::2]):
            visits.append({
                "patient": patient_id,
                "type": patient["type"],
                "room": start_log.ward or start_log.station,
                "waiting_since": waiting_since,
                "start": start_log.timestamp,
                "end": end_log.timestamp,
            })
            waiting_since = end_log.timestamp

    assign_places(visits)
    mark_prioritised(visits)
    return visits


def create_event_log(visits):
    """Convert the visits into the event table that vidigi expects."""
    events = []
    first_visits = {visit["patient"]: visit for visit in reversed(visits)}
    last_visits = {visit["patient"]: visit for visit in visits}
    for patient_id, first_visit in first_visits.items():
        patient_info = (patient_id, first_visit["type"], "arrival_departure")
        events.append((*patient_info, "arrival", first_visit["waiting_since"], None))
        events.append((*patient_info, "depart", last_visits[patient_id]["end"], None))
    for visit in visits:
        patient_info = (visit["patient"], visit["type"])
        events.append((*patient_info, "queue", f"{visit['room']} queue", visit["waiting_since"], None))
        events.append((*patient_info, "resource_use", visit["room"], visit["start"], visit["place"]))

    event_log = pd.DataFrame(
        events, columns=["entity_id", "patient_type", "event_type", "event", "time", "resource_id"]
    )
    # For events at the same time, the last row counts: arrival, then queue, then treatment, then departure
    order = event_log["event_type"].map({"arrival_departure": 0, "queue": 1, "resource_use": 2})
    event_log["order"] = order.where(event_log["event"] != "depart", 3)
    event_log = event_log.sort_values(["time", "order", "entity_id"], kind="stable")
    return event_log.drop(columns="order").reset_index(drop=True)


def create_positions():
    """Return the positions of all rooms and queues for vidigi."""
    positions = [
        ArrivalPosition(x=ENTRANCE[0], y=ENTRANCE[1]),
        ExitPosition(x=EXIT[0], y=EXIT[1]),
    ]
    for name, room in ROOMS.items():
        x, y = room.queue_front
        positions.append(
            EventPosition(
                event=f"{name} queue", x=x, y=y, label=f"{room.label} queue", direction=room.queue_direction
            )
        )
        x, y = room.last_place
        positions.append(
            EventPosition(event=name, x=x, y=y, label=room.label, resource=name, resource_icon=room.staff_icon)
        )
    return create_event_position_df(positions)


def draw_line(figure, points, **line):
    """Draw a line through all points behind the patients."""
    path = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    figure.add_shape(type="path", path=path, line=line, layer="below")


def waiting_area_wall(start, end):
    """Return points on the round wall of the waiting area between two angles in degrees."""
    (x, y), radius = WAITING_AREA_CENTER, WAITING_AREA_RADIUS
    return [
        (x + radius * math.cos(math.radians(angle)), y + radius * math.sin(math.radians(angle)))
        for angle in range(start, end + 1)
    ]


def draw_floor_plan(figure):
    """Draw the walls, paths and names of the emergency room."""
    for points in PATHS:
        draw_line(figure, points, color="#B5B5B5", width=2, dash="dot")
    for (x, y), (dx, dy) in ARROWS:
        tip = (x + 14 * dx, y + 14 * dy)
        sides = [(x - 8 * dy, y - 8 * dx), (x + 8 * dy, y + 8 * dx)]
        draw_line(figure, [sides[0], tip, sides[1]], color="#8A8A8A", width=2)

    # The waiting area is open towards the registration and towards the wards
    round_walls = [waiting_area_wall(-71, 166), waiting_area_wall(196, 252)]
    for points in WALLS + round_walls:
        draw_line(figure, points, color="black", width=2)

    room_labels = [(room.label_position, room.label) for room in ROOMS.values()]
    room_labels += [((610, 1010), "Waiting Area"), ((95, 397), "Exit"), ((117, 515), "Entrance")]
    for (x, y), label in room_labels:
        figure.add_annotation(
            x=x, y=y, text=label, showarrow=False, font=dict(family="Times New Roman, serif", size=16, color="black")
        )
    for x, label in [(545, "for CW1"), (712, "for CW2")]:
        figure.add_annotation(x=x, y=718, text=label, showarrow=False, font=dict(size=11, color="gray"))


def draw_legend(figure, show_priority):
    """Explain the icons on the right of the floor plan."""
    lines = [f"{icon}  {PATIENT_LABELS[patient_type]}" for patient_type, icon in PATIENT_ICONS.items()]
    if show_priority:
        lines += [
            "",
            f"<span style='color:{PRIORITY_COLOR}'>⬤</span>  Prioritised: treated before someone",
            "who joined the queue earlier",
        ]
    figure.add_annotation(
        x=1010, y=942, text="<br>".join(lines), showarrow=False, align="left", xanchor="left", yanchor="top"
    )


def highlight_prioritised(figure, visits, minutes_per_frame):
    """Draw a circle behind prioritised patients, from joining the queue until the end of the treatment."""
    prioritised = [visit for visit in visits if visit["prioritised"]]
    traces = [(0, figure.data[0])]
    traces += [(i * minutes_per_frame, frame.data[0]) for i, frame in enumerate(figure.frames)]
    for minute, trace in traces:
        highlighted = {
            visit["patient"] for visit in prioritised if visit["waiting_since"] <= minute < visit["end"]
        }
        opacity = [1 if patient_id in highlighted else 0 for patient_id in trace.ids]
        trace.marker = dict(color=PRIORITY_COLOR, size=PRIORITY_SIZE, opacity=opacity)


def clock_time(minutes):
    """Convert minutes after the start of the simulation to the time of the day (hh:mm:ss)."""
    if pd.isna(minutes):  # placeholder of vidigi for frames without patients
        return ""
    time = pd.Timedelta(START_TIME) + pd.Timedelta(minutes=minutes)
    return f"{time.components.hours:02d}:{time.components.minutes:02d}:{time.components.seconds:02d}"


def show_clock_times(figure, visits):
    """Show the start of an event as time of the day when hovering over a patient."""
    # At the entrance and the exit, vidigi shows the time of another event
    correct_times = {
        "arrival": {visit["patient"]: visit["waiting_since"] for visit in reversed(visits)},
        "depart": {visit["patient"]: visit["end"] for visit in visits},
    }
    for trace in [figure.data[0], *(frame.data[0] for frame in figure.frames)]:
        customdata = np.array(trace.customdata, dtype=object)
        for row, event in zip(customdata, trace.hovertext):
            if event in correct_times:
                minute = row[1] + row[4]
                row[1] = correct_times[event][row[0]]
                row[4] = max(minute - row[1], 0)  # new patients are drawn shortly before they arrive
        customdata[:, 1] = [clock_time(minutes) for minutes in customdata[:, 1]]
        trace.customdata = customdata
        trace.hovertemplate = trace.hovertemplate.replace("%{customdata[1]:.2f} minutes", "%{customdata[1]}")


def way_from_entrance(event, position):
    """Return the corners of the way from the entrance to the position of a patient."""
    if event == "arrival":
        return [ENTRANCE]
    if event == "depart":
        return TO_EXIT
    if event in ROOMS:
        return [*ROOMS[event].path, position]
    queue_path = ROOMS[event.removesuffix(" queue")].queue_path
    return [*queue_path, (queue_path[-1][0], position[1]), position]


def same_direction(start, a, b):
    """Check if a and b are in the same direction from start."""
    ax, ay, bx, by = a[0] - start[0], a[1] - start[1], b[0] - start[0], b[1] - start[1]
    return ax * by == ay * bx and ax * bx + ay * by > 0


def find_route(old_event, old_position, new_event, new_position):
    """Return the corners of the way between two positions along the paths."""
    if old_event == new_event:
        return [old_position, new_position]  # moving up in the queue

    old_way = way_from_entrance(old_event, old_position)
    new_way = way_from_entrance(new_event, new_position)
    shared = 0
    while shared < min(len(old_way), len(new_way)) and old_way[shared] == new_way[shared]:
        shared += 1
    old_rest, new_rest = old_way[shared:], new_way[shared:]

    # Walk back to the last shared corner, unless both ways continue in the same direction from there
    corner = old_way[shared - 1]
    if old_rest and new_rest and same_direction(corner, old_rest[0], new_rest[0]):
        return [*reversed(old_rest), *new_rest]
    return [*reversed(old_rest), corner, *new_rest]


def split_route(route):
    """Return the positions after each of the WALK_STEPS steps. Every corner is one of them."""
    legs = [(start, end) for start, end in zip(route, route[1:]) if start != end]
    steps = [1] * len(legs)
    while legs and sum(steps) < WALK_STEPS:
        longest = max(range(len(legs)), key=lambda i: math.dist(*legs[i]) / steps[i])
        steps[longest] += 1
    return [
        (x1 + (x2 - x1) * step / n_steps, y1 + (y2 - y1) * step / n_steps)
        for ((x1, y1), (x2, y2)), n_steps in zip(legs, steps)
        for step in range(1, n_steps + 1)
    ]


def add_walks(figure):
    """Add steps between the frames, so that patients walk along the paths instead of in a straight line."""
    frames = []
    for frame, next_frame in zip(figure.frames, figure.frames[1:]):
        old, new = frame.data[0], next_frame.data[0]
        next_stops = {
            patient_id: (event, (x, y)) for patient_id, event, x, y in zip(new.ids, new.hovertext, new.x, new.y)
        }
        walks = []
        for patient_id, event, x, y in zip(old.ids, old.hovertext, old.x, old.y):
            next_event, next_position = next_stops.get(patient_id, (event, (x, y)))
            if next_position == (x, y):
                walks.append([(x, y)] * WALK_STEPS)
            else:
                walks.append(split_route(find_route(event, (x, y), next_event, next_position)))

        # New patients are already added without an icon, otherwise plotly lets them fly in from the corner
        current_ids = set(old.ids)
        newcomers = [i for i, patient_id in enumerate(new.ids) if patient_id not in current_ids]
        walks += [[(new.x[i], new.y[i])] * WALK_STEPS for i in newcomers]
        first_step = dict(
            ids=[*old.ids, *(new.ids[i] for i in newcomers)],
            text=[*old.text, *[INVISIBLE_ICON] * len(newcomers)],
            customdata=[*old.customdata, *(new.customdata[i] for i in newcomers)],
            marker=dict(color=PRIORITY_COLOR, size=PRIORITY_SIZE, opacity=[*old.marker.opacity, *[0] * len(newcomers)]),
        )

        frames.append(frame)
        for step in range(1, WALK_STEPS):  # the last step is the next frame
            positions = [walk[step - 1] for walk in walks]
            data = dict(type="scatter", x=[round(x, 1) for x, _ in positions], y=[round(y, 1) for _, y in positions])
            if step == 1 and newcomers:
                data.update(first_step)
            # Everything that is not given stays as in the step before
            frames.append(dict(name=f"{frame.name} step {step}", data=[data]))
    figure.frames = [*frames, figure.frames[-1]]


def animate_run(logs, end=150, minutes_per_frame=1, title="Emergency room"):
    """Create the animation of one run from 07:30 until `end` minutes later (None = whole day).

    The animation covers at most 24 hours, because its frames are named after the time of the day.
    """
    visits = create_visits(logs)
    event_log = create_event_log(visits)
    if end is None:
        end = math.ceil(event_log["time"].max())
    end = min(end, 24 * 60 - 1)

    # Only keep patients who are visible in at least one frame. Every patient gets the icon of their type.
    stays = event_log.groupby("entity_id")["time"].agg(["min", "max"])
    first_frames = (stays["min"] / minutes_per_frame).apply(math.ceil) * minutes_per_frame
    visible = stays.index[(first_frames <= stays["max"]) & (first_frames <= end)]
    event_log = event_log[event_log["entity_id"].isin(visible)]
    types = event_log.groupby("entity_id")["patient_type"].first()

    figure = animate_activity_log(
        event_log=event_log,
        event_position_df=create_positions(),
        scenario={name: room.capacity for name, room in ROOMS.items()},
        every_x_time_units=minutes_per_frame,
        limit_duration=end,
        custom_entity_icon_list=[PATIENT_ICONS[patient_type] for patient_type in types],
        step_snapshot_max=QUEUE_ROW * math.ceil(len(types) / QUEUE_ROW),  # always draw every waiting patient
        wrap_queues_at=QUEUE_ROW,
        gap_between_entities=PATIENT_GAP,
        gap_between_resources=PLACE_GAP,
        entity_resource_offset_y=STAFF_OFFSET,
        resource_opacity=1,
        display_stage_labels=False,
        gap_between_queue_rows=QUEUE_ROW_GAP,
        entity_icon_size=19,
        resource_icon_size=19,
        start_date="2026-01-01",
        start_time=START_TIME,
        time_display_units="%H:%M",
        frame_duration=MINUTE_DURATION // WALK_STEPS,
        frame_transition_duration=MINUTE_DURATION // WALK_STEPS,
        override_x_max=CANVAS_WIDTH,
        override_y_max=CANVAS_HEIGHT,
        plot_bgcolor="white",
    )
    draw_floor_plan(figure)
    draw_legend(figure, show_priority=any(visit["prioritised"] for visit in visits))
    highlight_prioritised(figure, visits, minutes_per_frame)
    show_clock_times(figure, visits)
    add_walks(figure)

    # Fixed size, so that the waiting area stays round
    margin = dict(l=20, r=20, t=50, b=130, autoexpand=False)
    figure.update_layout(
        title=title,
        margin=margin,
        sliders=[dict(pad=dict(t=20))],
        updatemenus=[dict(pad=dict(t=30))],
        width=CANVAS_WIDTH * PIXELS_PER_UNIT + margin["l"] + margin["r"],
        height=CANVAS_HEIGHT * PIXELS_PER_UNIT + margin["t"] + margin["b"],
    )
    return figure


def show_animation(figures, name, start_rate):
    """Save the animations as one page in results/<name>.html and open it in the browser.

    `figures` contains one animation per arrival rate. The page starts with `start_rate`.
    """
    # "</" would end the script element too early
    figure_scripts = [
        f'<script type="application/json" id="figure-{rate}">' + figure.to_json().replace("</", "<\\/") + "</script>"
        for rate, figure in figures.items()
    ]
    page = PAGE_TEMPLATE.read_text(encoding="utf-8")
    page = page.replace("{{TITLE}}", html.escape(figures[start_rate].layout.title.text))
    page = page.replace("{{START_RATE}}", str(start_rate))
    page = page.replace("{{STEP_DURATION}}", str(MINUTE_DURATION / WALK_STEPS))
    page = page.replace("{{FIGURES}}", "\n".join(figure_scripts))
    page = page.replace("{{PLOTLY}}", get_plotlyjs())

    RESULTS_DIR.mkdir(exist_ok=True)
    path = RESULTS_DIR / f"{name}.html"
    path.write_text(page, encoding="utf-8")
    webbrowser.open(path.as_uri())
    print(f"Saved as {path.relative_to(RESULTS_DIR.parent)}")
