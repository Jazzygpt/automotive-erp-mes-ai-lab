# Simulated robot that checks a rack slot

Give it a slot, such as `R2C1`. A simulated robot drives to the rack, scans the slot with its lidar, and answers `OCCUPIED`, `EMPTY` or `UNKNOWN`.

> **Everything here is simulated**, including the robot, warehouse and lidar. Nothing is sent to the MES or ERP yet, and this code must not be used to drive a real robot.

![The simulated robot drives round a pallet and scans the rack, 2x speed](images/robot.gif)

```
run_robot.cmd                          check slot R2C1
run_robot.cmd R3C3 R1C4                check these slots
run_robot.cmd R2C3 --obstacle detour   put a pallet on the route
run_robot.cmd R2C1 --obstacle wall     close the aisle
run_robot.cmd test                     full test
```

Needs Docker Desktop. No graphics card is needed.

The first run downloads about 1.2 GB into the Docker volume `zebline-ros` (5.2 GB once unpacked). Later runs skip this. If it is interrupted, run the same command again.

## How it works

1. `make_world.py` builds the warehouse. The rack, cartons and slot names are the ones `rack_sim` already uses, so the demo rack for `MFG-WO-2026-00003` is the same.
2. Nav2 plans the route and avoids obstacles. One lidar, 17.5 cm above the floor, is used for finding the way.
3. A second lidar on the mast scans the rack while the robot passes slowly.
4. `check_slot.py` places the dots in the room and gives them to the existing `slot_detect`.
5. Before answering, the robot compares what it sees with its map. Below a 75% match it answers `UNKNOWN`.

`check_slot.py` never opens the answer key. Only `exam_robot.py` compares the two.

## Results (25 December 2026, in Docker)

| Test | Result |
| --- | --- |
| 36 slots on 3 racks not used during building | 36 right, 0 wrong, 0 `UNKNOWN` |
| Tall stack hides the slot | `UNKNOWN`, something blocks the view |
| Pallet on the route, not on the map | Drove round it, right answer |
| Aisle completely closed | `UNKNOWN`, could not reach the slot |
| Robot starts 1 m from where it thinks it is | `UNKNOWN`, does not match its map |
| Error in the robot's own position | Average 4.3 cm, worst 7.5 cm |
| Time for one check | Average 25 s simulated |

## Faults found while testing

- **It drove into obstacles.** Nav2's `max_obstacle_height` defaults to 0, which made it ignore every obstacle. It pushed against the barrier with its wheels turning, believed it had moved 2.4 m, and confidently gave wrong answers. The height is now set.
- **It could be lost without knowing.** The map check was added because of that fault. The first limit, 60%, let one lost run through at 62%. Normal runs scored 88% or more, so the limit is now 75%.

## Limits

- One small warehouse with one rack, a flat floor and box-shaped cartons.
- The robot is given a correct map and its starting place.
- Obstacles do not move, and there are no people.
- Each obstacle case was run once in the final test.

Built with AI coding assistance.
