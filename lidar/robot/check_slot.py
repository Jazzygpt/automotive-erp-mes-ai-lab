"""Sends the simulated robot to one rack slot, scans it, and says what is there.

Usage: check_slot.py <folder> <slot> [<slot> ...]     for example  check_slot.py /work R2C1

The answer comes only from the robot's lidar. This program never opens truth.json.
If the robot cannot get there or cannot see, the answer is UNKNOWN with the reason, never a guess.
"""
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rclpy
from action_msgs.msg import GoalStatus
from builtin_interfaces.msg import Duration
from geometry_msgs.msg import Point
from lifecycle_msgs.srv import GetState
from nav2_msgs.action import DriveOnHeading, NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from tf2_msgs.msg import TFMessage
from tf2_ros import Buffer, TransformException, TransformListener

SLOT_W = 1.0
RUN_UP = 0.25           # start this far before the slot, and drive this far past it
PASS_SPEED = 0.15       # metres per second while scanning
TIME_LIMIT = 180        # simulated seconds allowed for one drive
MATCH_WITHIN = 0.12     # a wall or rack seen this close to its place on the map counts as a match
MIN_MATCH = 0.75        # normal runs scored 0.88 to 1.0, runs that started 1 m out 0.52 to 0.62


def read_map(folder):
    """Centres of all wall and rack squares on the map, in metres."""
    info = dict(line.split(": ", 1) for line in (folder / "map.yaml").read_text().splitlines())
    cell, origin = float(info["resolution"]), json.loads(info["origin"])
    head, w, h, _, pixels = (folder / "map.pgm").read_bytes().split(maxsplit=4)
    row, col = np.nonzero(np.frombuffer(pixels, np.uint8).reshape(int(h), int(w)) == 0)
    return np.stack([origin[0] + (col + 0.5) * cell, origin[1] + (int(h) - row - 0.5) * cell], 1)


class Robot(Node):
    def __init__(self, solid):
        super().__init__("check_slot", parameter_overrides=[Parameter("use_sim_time", value=True)])
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.go = ActionClient(self, NavigateToPose, "navigate_to_pose")
        self.straight = ActionClient(self, DriveOnHeading, "drive_on_heading")
        self.scanning, self.waiting, self.dots, self.dropped = False, [], [], 0
        self.route, self.real, self.solid, self.around = [], None, solid, None
        self.create_subscription(LaserScan, "scan", lambda m: setattr(self, "around", m), 5)
        self.create_subscription(LaserScan, "rack_scan", self.on_scan, 20)
        self.create_subscription(TFMessage, "/model/robot/pose", self.on_real, 10)

    def on_real(self, msg):
        """The simulator's true position. Only used afterwards to measure the robot's error."""
        t = msg.transforms[0].transform.translation
        self.real = (t.x, t.y)

    def where(self):
        t = self.tf.lookup_transform("map", "base_link", Time()).transform.translation
        return t.x, t.y

    def map_match(self):
        """Share of what the navigation lidar sees that is where the map says it should be."""
        end = time.time() + 10
        self.around = None
        while time.time() < end:
            rclpy.spin_once(self, timeout_sec=0.1)
            scan = self.around
            if scan is None:
                continue
            try:
                tf = self.tf.lookup_transform("map", "scan", Time.from_msg(scan.header.stamp)).transform
            except TransformException:
                continue
            r = np.array(scan.ranges)
            ok = np.isfinite(r) & (r > scan.range_min) & (r < scan.range_max)
            if ok.sum() < 50:
                return 0.0
            a = scan.angle_min + np.arange(len(r)) * scan.angle_increment + 2 * math.atan2(tf.rotation.z, tf.rotation.w)
            seen = np.stack([tf.translation.x + r * np.cos(a), tf.translation.y + r * np.sin(a)], 1)[ok]
            gap = np.sqrt(((seen[:, None] - self.solid[None]) ** 2).sum(2)).min(1)
            return float((gap < MATCH_WITHIN).mean())
        return 0.0

    def on_scan(self, scan):
        if self.scanning:
            self.waiting.append(scan)

    def place_dots(self):
        """Turn each fan of distances into dots in the room, using where the robot was at that moment."""
        later = []
        for scan in self.waiting:
            try:
                tf = self.tf.lookup_transform("map", "rack_scan", Time.from_msg(scan.header.stamp)).transform
            except TransformException:
                later.append(scan)
                continue
            r = np.array(scan.ranges)
            a = scan.angle_min + np.arange(len(r)) * scan.angle_increment
            ok = np.isfinite(r) & (r > scan.range_min) & (r < scan.range_max)
            local = np.stack([r[ok] * np.cos(a[ok]), r[ok] * np.sin(a[ok]), np.zeros(ok.sum())])
            q, t = tf.rotation, tf.translation
            x, y, z, w = q.x, q.y, q.z, q.w
            turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                             [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                             [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            self.dots.append((turn @ local).T + [t.x, t.y, t.z])
        self.waiting = later

    def now(self):
        return self.get_clock().now().nanoseconds / 1e9

    def wait_ready(self):
        end = time.time() + 180
        for name in ("amcl", "bt_navigator"):
            ask = self.create_client(GetState, f"{name}/get_state")
            while time.time() < end:
                if ask.wait_for_service(1.0):
                    reply = ask.call_async(GetState.Request())
                    rclpy.spin_until_future_complete(self, reply, timeout_sec=5)
                    if reply.result() and reply.result().current_state.label == "active":
                        break
                time.sleep(0.5)
        while time.time() < end:
            rclpy.spin_once(self, timeout_sec=0.2)
            try:
                self.where()
                return
            except TransformException:
                pass
        raise RuntimeError("the simulated robot did not start in 3 minutes")

    def run(self, client, goal):
        """Do one action. Returns True only if it finished as asked."""
        if not client.wait_for_server(timeout_sec=30):
            return False
        sent = client.send_goal_async(goal)
        rclpy.spin_until_future_complete(self, sent, timeout_sec=30)
        handle = sent.result()
        if handle is None or not handle.accepted:
            return False
        done, start = handle.get_result_async(), self.now()
        while not done.done():
            rclpy.spin_once(self, timeout_sec=0.1)
            if self.scanning:
                self.place_dots()
            try:
                self.route.append(self.where())
            except TransformException:
                pass
            if self.now() - start > TIME_LIMIT:
                stop = handle.cancel_goal_async()
                rclpy.spin_until_future_complete(self, stop, timeout_sec=10)
                return False
        return done.result().status == GoalStatus.STATUS_SUCCEEDED

    def drive_to(self, x, y):
        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = "map"
        goal.pose.pose.position.x, goal.pose.pose.position.y = x, y
        goal.pose.pose.orientation.w = 1.0            # facing along the rack, rack on the left
        goal.behavior_tree = str(Path(__file__).with_name("drive.xml"))
        return self.run(self.go, goal)

    def scan_past(self, metres):
        goal = DriveOnHeading.Goal(target=Point(x=metres), speed=PASS_SPEED,
                                   time_allowance=Duration(sec=int(3 * metres / PASS_SPEED)))
        self.waiting, self.dots, self.scanning = [], [], True
        finished = self.run(self.straight, goal)
        self.scanning = False
        end = time.time() + 3
        while self.waiting and time.time() < end:     # let the last few scans find their position
            rclpy.spin_once(self, timeout_sec=0.1)
            self.place_dots()
        return finished


def detect(folder, dots, slot):
    """Run the existing slot detector on what the robot saw."""
    lines = "\n".join(f"{x:.4f} {y:.4f} {z:.4f}" for x, y, z in dots)
    (folder / "scan.pcd").write_text(
        "# .PCD v0.7\nVERSION 0.7\nFIELDS x y z\nSIZE 4 4 4\nTYPE F F F\nCOUNT 1 1 1\n"
        f"WIDTH {len(dots)}\nHEIGHT 1\nVIEWPOINT 0 0 0 1 0 0 0\nPOINTS {len(dots)}\nDATA ascii\n{lines}\n")
    clean = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    subprocess.run([os.getenv("SLOT_DETECT", "slot_detect")], cwd=folder, check=True, env=clean)
    return next(s for s in json.loads((folder / "result.json").read_text())["slots"] if s["id"] == slot)


def check(robot, folder, slot):
    col = int(slot[3]) - 1
    start, robot.route = robot.now(), []
    seen, reason = {"id": slot, "state": "UNKNOWN", "fill": None, "hidden": 1.0, "dots": 0}, ""
    dots, match = np.empty((0, 3)), None
    if not robot.drive_to(col * SLOT_W - RUN_UP, 0.0):
        reason = "robot could not reach the slot"
    else:
        match = robot.map_match()
        finished = robot.scan_past(SLOT_W + 2 * RUN_UP)
        match = min(match, robot.map_match())
        dots = np.concatenate(robot.dots) if robot.dots else dots
        if len(dots):
            seen = detect(folder, dots, slot)
        if not finished and seen["state"] == "EMPTY":  # half a look is not enough to say EMPTY
            seen.update(state="UNKNOWN", fill=None)
        if match < MIN_MATCH:                          # it scanned something, but maybe not this slot
            seen.update(state="UNKNOWN", fill=None)
            reason = "what the robot sees does not match its map"
        elif seen["state"] == "UNKNOWN":
            reason = "something blocks the view" if finished else "robot had to stop during the scan"
    x, y = robot.where()
    error = math.dist((x, y), robot.real) if robot.real else None
    stamp = datetime.now(timezone.utc)
    return {
        "scan": {"schema_version": "zebline.lidar.scan.v1", "scan_id": f"robot-{stamp:%Y%m%dT%H%M%S%f}-{slot}",
                 "scanned_at": stamp.isoformat(), "source_id": "robot-sim", "cell_id": "cell01", "simulated": True,
                 "slots": [seen]},
        "reason": reason, "map_match": None if match is None else round(match, 2), "sim_seconds": round(robot.now() - start, 1),
        "position_error_m": None if error is None else round(error, 3),
        "route": [[round(a, 3), round(b, 3)] for a, b in robot.route[::3]],
        "dots": np.round(dots[::4], 3).tolist(),
    }


def main(folder, slots):
    folder = Path(folder)
    for s in slots:
        if not re.fullmatch(r"R[1-3]C[1-4]", s):
            sys.exit(f"There is no slot {s}. Use R1C1 to R3C4")
    rclpy.init()
    robot = Robot(read_map(folder))
    try:
        robot.wait_ready()
        for s in slots:
            r = check(robot, folder, s)
            (folder / f"check_{s}.json").write_text(json.dumps(r))
            one = r["scan"]["slots"][0]
            print(f"   {s}  {one['state']:<9}{r['sim_seconds']:>6.0f} s   {r['reason']}", flush=True)
    finally:
        robot.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
