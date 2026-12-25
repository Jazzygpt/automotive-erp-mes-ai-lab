# Stock mismatch to robot task

**Mismatch found -> task in the MES -> a person approves -> simulated robot checks -> result saved in the MES.**

> The robot, warehouse and lidar are **simulated**. The MES database, MQTT, Node-RED and ERPNext are the lab's real services. ERP is only read during a rescan. This must not be used to drive a real robot.

![Approval page during a test run](images/approval_page.png)

```
rescan.cmd                      full run
rescan.cmd --obstacle wall      full run with the aisle closed
rescan.cmd tasks                show the tasks and their history
```

Approve or reject at http://localhost:1880/lidar/rescan

## How it works

1. The existing stock check compares the fixed lidar scan with ERPNext.
2. Each mismatch, and each slot the scan could not see, becomes one task: `WAITING`.
3. A named person approves or rejects it.
4. The robot takes one approved task at a time, drives there and scans.
5. The scan goes to the MES through the existing Rust agent, MQTT and Node-RED, and is signed for.
6. ERP stock is read again, and the task is closed:

| Result | Meaning |
| --- | --- |
| `CONFIRMED` | The robot agrees the stock record is wrong. A person corrects it |
| `CLEARED` | The first scan could not see the slot. The robot could, and ERP is right |
| `NEEDS_PERSON` | No safe conclusion: blocked, lost, scans disagree, or stock changed meanwhile |

## Rules the database enforces

- No task can move without a named person's decision, whatever program asks.
- Only one open task per slot, so running the check twice cannot send the robot twice.
- The robot's answer is read from its stored scan, not from what the worker claims.
- Every step is written to `lidar.rescan_history`.

## Run in the lab, 25 December 2026

On the lab laptop, with the lab's own MES database, MQTT, Node-RED and ERPNext:

| Slot | ERP | First scan | Decision | Robot saw | Result |
| --- | ---: | --- | --- | --- | --- |
| R3C3 | 1 | EMPTY | Approved | EMPTY | `CONFIRMED`, missing stock |
| R2C1 | 1 | EMPTY | Approved | EMPTY | `CONFIRMED`, missing stock |
| R2C4 | 1 | UNKNOWN | Approved | OCCUPIED | `CLEARED`, ERP is right |
| R1C4 | 0 | OCCUPIED | Rejected | Not sent | `REJECTED` |

From approval to a confirmed answer took 89 seconds for R3C3.

| R2C1: nothing there | R2C4: the slot the first scan could not see |
| --- | --- |
| ![Robot route and scan of R2C1](images/check_R2C1.png) | ![Robot route and scan of R2C4](images/check_R2C4.png) |

## Failure tests, 25 December 2026

Run in a separate test environment with real PostgreSQL, Mosquitto and Node-RED and a **stand-in for ERPNext**.

| Test | Result |
| --- | --- |
| Four mismatches on the demo rack | 3 planted mistakes confirmed, 1 hidden slot cleared |
| Stock check run twice | No second tasks |
| Task rejected | Robot did not run |
| Approval skipped directly in the database | Refused |
| Aisle closed | `NEEDS_PERSON` |
| MQTT down | Scan kept, delivered when it came back |
| MES down | Worker waited, then finished |
| ERP down | Task on hold with the scan kept, finished when ERP came back |
| ERP stock changed during the check | `NEEDS_PERSON` |
| Worker killed halfway | Same task done again after restart |
| Stopped three times | `NEEDS_PERSON` |
| Six workers asking at once | One got the task |
| Scan from a different task | Refused |

Each case was run once.

## Limits

- The approval page has no login. The name is what the person types. Keep Node-RED on your own machine.
- One robot, one rack, and one task at a time.
- The robot checks a copy of the demo rack, not a live warehouse.

Built with AI coding assistance.
