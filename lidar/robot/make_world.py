"""Builds the simulated warehouse: the same rack and cartons as rack_sim, plus walls and a robot.

Usage: make_world.py <folder> [none | view:<slot> | detour | wall | lost]
Writes world.sdf (what exists) and map.pgm + map.yaml (what the robot is told: walls and rack only).
Units: metres. x = along the rack, y = towards the rack, z = up. Same axes as rack_sim.cpp.
"""
import json
import os
import sys
from pathlib import Path

COLS, ROWS, SLOT_W, SLOT_H, DEPTH = 4, 3, 1.0, 0.8, 0.8
RACK_Y, FIRST_SHELF, BEAM = 2.0, 0.2, 0.05
ROOM = (-3.0, 7.0, -2.0, 4.0)                 # inside of the walls: x from, x to, y from, y to
HOME = (-2.0, -1.0)                           # where the robot waits ("lost" really starts it 1 m further on)
WALL = 0.1
MAP_CELL = 0.05


def box(name, lo, hi, colour):
    size = [h - l for l, h in zip(lo, hi)]
    mid = [(l + h) / 2 for l, h in zip(lo, hi)]
    shape = f"<geometry><box><size>{size[0]:.4f} {size[1]:.4f} {size[2]:.4f}</size></box></geometry>"
    return (f'<model name="{name}"><static>true</static><pose>{mid[0]:.4f} {mid[1]:.4f} {mid[2]:.4f} 0 0 0</pose>'
            f'<link name="l"><collision name="c">{shape}</collision><visual name="v">{shape}'
            f"<material><ambient>{colour}</ambient><diffuse>{colour}</diffuse></material></visual></link></model>\n")


def fixed_boxes():
    """Walls and rack: things that are on the robot's map."""
    x0, x1, y0, y1 = ROOM
    grey, blue, orange = "0.75 0.75 0.75 1", "0.1 0.25 0.6 1", "0.9 0.45 0.1 1"
    yield "wall_w", (x0 - WALL, y0 - WALL, 0), (x0, y1 + WALL, 1), grey
    yield "wall_e", (x1, y0 - WALL, 0), (x1 + WALL, y1 + WALL, 1), grey
    yield "wall_s", (x0, y0 - WALL, 0), (x1, y0, 1), grey
    yield "wall_n", (x0, y1, 0), (x1, y1 + WALL, 4), grey
    top = FIRST_SHELF + ROWS * SLOT_H
    for c in range(COLS + 1):
        for i, y in enumerate((RACK_Y, RACK_Y + DEPTH - BEAM)):
            yield f"post_{c}_{i}", (c * SLOT_W - BEAM / 2, y, 0), (c * SLOT_W + BEAM / 2, y + BEAM, top), blue
    for r in range(ROWS + 1):
        z = FIRST_SHELF + r * SLOT_H
        yield f"shelf_{r}", (0, RACK_Y, z - BEAM), (COLS * SLOT_W, RACK_Y + DEPTH, z), orange


def cartons(truth):
    for s in truth["slots"]:
        if s["occupied"]:
            r, c = int(s["id"][1]) - 1, int(s["id"][3]) - 1
            x, z = c * SLOT_W, FIRST_SHELF + r * SLOT_H
            yield (f"carton_{s['id']}", (x + 0.1, RACK_Y + 0.1, z),
                   (x + SLOT_W - 0.1, RACK_Y + DEPTH - 0.1, z + s["fill"] * SLOT_H), "0.72 0.53 0.32 1")


def surprise(kind):
    """Something in the way that is NOT on the robot's map."""
    red = "0.8 0.1 0.1 1"
    if kind in ("none", "lost"):
        return
    if kind.startswith("view:"):              # tall stack between the robot's lane and one column
        c = int(kind[-1]) - 1
        yield "stack", (c * SLOT_W - 0.1, 1.2, 0), (c * SLOT_W + SLOT_W + 0.1, 1.6, 2.4), red
    elif kind == "detour":                    # pallet on the direct route, with room to go round
        yield "pallet", (-0.6, -0.9, 0), (0.2, 0.3, 0.8), red
    elif kind == "wall":                      # aisle completely closed
        yield "barrier", (-0.9, ROOM[2], 0), (-0.7, ROOM[3], 0.8), red
    else:
        raise SystemExit(f"Unknown obstacle {kind}")


def lidar(name, pose, rate, samples, lo, hi, far, noise):
    return f"""<sensor name="{name}" type="gpu_lidar"><pose>{pose}</pose><topic>{name}</topic>
<gz_frame_id>{name}</gz_frame_id><update_rate>{rate}</update_rate><always_on>true</always_on><lidar>
<scan><horizontal><samples>{samples}</samples><resolution>1</resolution><min_angle>{lo}</min_angle>
<max_angle>{hi}</max_angle></horizontal></scan><range><min>0.15</min><max>{far}</max></range>
<noise><type>gaussian</type><mean>0</mean><stddev>{noise}</stddev></noise></lidar></sensor>"""


def robot(shift=0.0):
    def part(name, shape, pose, colour, solid=True):
        geo = f"<geometry>{shape}</geometry>"
        hit = f'<collision name="{name}_c"><pose>{pose}</pose>{geo}</collision>' if solid else ""
        return (f'{hit}<visual name="{name}_v"><pose>{pose}</pose>{geo}<material><ambient>{colour}</ambient>'
                f"<diffuse>{colour}</diffuse></material></visual>")

    def link(name, pose, mass, inertia, body):
        i = "".join(f"<{k}>{v}</{k}>" for k, v in zip(("ixx", "iyy", "izz"), inertia))
        return (f'<link name="{name}"><pose>{pose}</pose><inertial><mass>{mass}</mass><inertia>{i}</inertia>'
                f"</inertial>{body}</link>")

    dark, white = "0.15 0.15 0.18 1", "0.9 0.9 0.92 1"
    slip = "<surface><friction><ode><mu>0</mu><mu2>0</mu2></ode></friction></surface>"
    ball = "<geometry><sphere><radius>0.04</radius></sphere></geometry>"
    casters = "".join(f'<collision name="caster{i}"><pose>{x} 0 0.04 0 0 0</pose>{ball}{slip}</collision>'
                      for i, x in enumerate((-0.2, 0.2)))
    # The navigation lidar looks out through the gap between chassis and top, 17.5 cm up,
    # which is the height of the lowest shelf: the rack shows up as one solid edge.
    body = (casters + part("chassis", "<box><size>0.5 0.32 0.09</size></box>", "0 0 0.105 0 0 0", dark)
            + part("top", "<box><size>0.5 0.4 0.12</size></box>", "0 0 0.26 0 0 0", white)
            + part("mast", "<cylinder><radius>0.025</radius><length>1.03</length></cylinder>", "-0.1 0 0.835 0 0 0", dark)
            + lidar("scan", "0 0 0.175 0 0 0", 8, 360, -3.14159, 3.12414, 12, 0.01)
            + lidar("rack_scan", "0 0 1.4 1.570796 0 1.570796", 10, 181, -0.785398, 0.785398, 12, 0.03))
    wheels = joints = ""
    for side, y in (("left", 0.19), ("right", -0.19)):
        wheels += link(f"{side}_wheel", f"0 {y} 0.07 -1.570796 0 0", 1, (0.002, 0.002, 0.003),
                       part(side, "<cylinder><radius>0.07</radius><length>0.04</length></cylinder>", "0 0 0 0 0 0", dark))
        joints += (f'<joint name="{side}_joint" type="revolute"><parent>base_link</parent><child>{side}_wheel</child>'
                   "<axis><xyz>0 0 1</xyz><limit><lower>-1e16</lower><upper>1e16</upper></limit></axis></joint>")
    return (f'<model name="robot"><pose>{HOME[0] + shift} {HOME[1]} 0.001 0 0 0</pose>'
            + link("base_link", "0 0 0 0 0 0", 30, (0.8, 1.0, 1.0), body) + wheels + joints
            + '<plugin filename="gz-sim-diff-drive-system" name="gz::sim::systems::DiffDrive">'
              "<left_joint>left_joint</left_joint><right_joint>right_joint</right_joint>"
              "<wheel_separation>0.38</wheel_separation><wheel_radius>0.07</wheel_radius>"
              "<odom_publish_frequency>30</odom_publish_frequency><topic>cmd_vel</topic><odom_topic>odom</odom_topic>"
              "<tf_topic>tf</tf_topic><frame_id>odom</frame_id><child_frame_id>base_link</child_frame_id>"
              "<max_linear_acceleration>0.8</max_linear_acceleration><min_linear_acceleration>-1.2</min_linear_acceleration>"
              "</plugin>"
              '<plugin filename="gz-sim-pose-publisher-system" name="gz::sim::systems::PosePublisher">'
              "<publish_model_pose>true</publish_model_pose><publish_link_pose>false</publish_link_pose>"
              "<publish_nested_model_pose>true</publish_nested_model_pose><publish_sensor_pose>false</publish_sensor_pose>"
              "<use_pose_vector_msg>true</use_pose_vector_msg><update_frequency>10</update_frequency></plugin></model>\n")


def camera(folder):
    """Optional film camera, high in the corner behind the robot. Slow without a graphics card."""
    return (f'<model name="film"><static>true</static><pose>-2.6 -1.7 3.6 0 0.52 0.62</pose><link name="l">'
            '<sensor name="film" type="camera"><update_rate>5</update_rate><always_on>true</always_on><camera>'
            "<horizontal_fov>1.35</horizontal_fov><image><width>960</width><height>540</height></image>"
            f'<clip><near>0.1</near><far>40</far></clip><save enabled="true"><path>{folder}/film</path></save>'
            "</camera></sensor></link></model>\n")


def write_map(folder):
    x0, y0 = ROOM[0] - 0.5, ROOM[2] - 0.5
    w, h = round((ROOM[1] - ROOM[0] + 1) / MAP_CELL), round((ROOM[3] - ROOM[2] + 1) / MAP_CELL)
    solid = [(lo, hi) for name, lo, hi, _ in fixed_boxes() if name.startswith("wall")]
    solid.append(((0, RACK_Y, 0), (COLS * SLOT_W, RACK_Y + DEPTH, 1)))
    rows = bytearray()
    for j in range(h - 1, -1, -1):
        for i in range(w):
            x, y = x0 + (i + 0.5) * MAP_CELL, y0 + (j + 0.5) * MAP_CELL
            rows.append(0 if any(lo[0] <= x <= hi[0] and lo[1] <= y <= hi[1] for lo, hi in solid) else 254)
    (folder / "map.pgm").write_bytes(f"P5 {w} {h} 255\n".encode() + bytes(rows))
    (folder / "map.yaml").write_text(f"image: map.pgm\nresolution: {MAP_CELL}\norigin: [{x0}, {y0}, 0]\n"
                                     "negate: 0\noccupied_thresh: 0.65\nfree_thresh: 0.196\n")


def main(folder, kind="none"):
    folder = Path(folder)
    truth = json.loads((folder / "truth.json").read_text())
    things = [*fixed_boxes(), *cartons(truth), *surprise(kind)]
    systems = "".join(f'<plugin filename="gz-sim-{f}-system" name="gz::sim::systems::{n}">{x}</plugin>' for f, n, x in (
        ("physics", "Physics", ""), ("scene-broadcaster", "SceneBroadcaster", ""),
        ("sensors", "Sensors", "<render_engine>ogre2</render_engine>")))
    film = camera(folder) if os.getenv("FILM") else ""
    (folder / "world.sdf").write_text(
        '<?xml version="1.0"?>\n<sdf version="1.10"><world name="warehouse">'
        "<physics name='p' type='ignored'><max_step_size>0.004</max_step_size><real_time_factor>1</real_time_factor></physics>"
        f"{systems}<scene><ambient>0.6 0.6 0.6 1</ambient><background>0.9 0.93 0.96 1</background><shadows>false</shadows></scene>"
        '<light type="directional" name="sun"><cast_shadows>false</cast_shadows><pose>0 0 10 0 0 0</pose>'
        "<diffuse>0.7 0.7 0.7 1</diffuse><direction>0.4 0.5 -0.9</direction></light>\n"
        + box("floor", (-4, -3, -0.1), (8, 5, 0), "0.55 0.56 0.58 1")
        + "".join(box(*t) for t in things) + robot(1.0 if kind == "lost" else 0.0) + film + "</world></sdf>\n")
    write_map(folder)


if __name__ == "__main__":
    if not 2 <= len(sys.argv) <= 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
