# Lidar stock check

**Does the rack really hold what ERP says it holds?** This module scans a rack with lidar, works out which slots are full, delivers the result to the MES without losing it, and compares it with ERPNext stock. It produces a list for a person to check. The check never changes ERP.

> **What is real and what is simulated:** the rack scans are **simulated**. ERPNext, the MES database, MQTT and Node-RED are the real services of this lab. The detector in `real-data/` was tested on **real recorded lidar** from a public dataset. No physical sensor has been used.

```mermaid
flowchart LR
    SIM["Simulated rack scan (C++)"] --> DET["Slot detector (C++, PCL)"]
    DET --> EDGE["Edge agent (Rust, SQLite)"]
    EDGE -->|MQTT| NR["Node-RED"]
    NR --> MES["PostgreSQL MES"]
    NR -.->|signed only when stored| EDGE
    MES --> CHECK["Stock check (Python, read-only)"]
    ERP["ERPNext stock"] --> CHECK
    CHECK --> LIST["List for a person"]
```

## From mismatch to answer

![The simulated robot checking a slot](robot/images/robot.gif)

When ERP and lidar disagree, the MES creates a task, a person approves it, and a **simulated** robot drives to the slot and scans again. Claude then suggests a likely cause, which fixed rules can refuse. See [robot/](robot/README.md), [rescan/](rescan/README.md) and [investigation/](investigation/README.md).

## Results

| Part | Test | Result |
| --- | --- | --- |
| Slot detector | 500 unseen simulated racks (6,000 slots), 3 cm noise, two objects in the aisle | 0 wrong answers; 18.9% answered `UNKNOWN` |
| Edge agent | Network cut, MES down, process killed 5 times, acknowledgements lost, bad input | 60 of 60 scans stored, 0 missing, 0 doubled |
| MES link | Live lab: 20 scans | 20 stored and acknowledged, 240 slots |
| Stock check | Live lab, work order `MFG-WO-2026-00003`, 3 mistakes planted | 3 of 3 caught, 0 false alarms, 1 hidden slot sent for rescan |
| Stock check logic | 500 simulated racks, 898 planted mistakes | 800 caught, 98 hidden from view and sent for rescan, 0 false alarms |
| Robot | 36 slots on 3 unseen simulated racks | 36 right; blocked, closed-off and lost cases answered `UNKNOWN` ([details](robot/README.md)) |
| Robot rescan tasks | Live lab, 4 mismatches, 3 approved and 1 rejected | 2 confirmed, 1 cleared, rejected slot not visited ([details](rescan/README.md)) |
| **Real lidar** | **3,277 real warehouse scans, 6,364 labelled objects** | **52.3% found cleanly** |

![Simulated rack: detector against the answer key](images/simulated_rack.png)

### Real scans, in detail

| Object | Found |
| --- | ---: |
| Small robot platform | 97% |
| Forklift | 88% |
| Cargo bike | 84% |
| Large robot platform | 61% |
| Metal box | 20% |

84% of the misses have one cause: objects that touch are grouped into one, because dots are grouped by distance. Splitting them by shape, or a trained model, is the next thing to try. Full output: [real-data/RESULT.txt](real-data/RESULT.txt).

| Worked | Failed |
| --- | --- |
| ![Real scan where all objects were found](images/real_good.png) | ![Real scan where a metal box was merged with its neighbours](images/real_failed.png) |

## Design decisions

- **`UNKNOWN` is an answer.** A blocked view is never reported as an empty slot.
- **Sent is not delivered.** The agent writes each scan to disk first, and marks it delivered only when the database confirms it is stored. Repeats carry the same ID and are stored once.
- **ERP is read-only for the check.** It uses GET requests only. The one-time demo setup (`setup_erp.py`) does write: it adds rack locations and moves finished parts from an existing work order, after the operator agrees. It can be undone.
- **A slot ERP does not know is an error, never zero stock.** Old scans are refused too.

A fault worth knowing about: with a noisier sensor the first detector reported cartons that were not there. The cause was the 5 cm shelf thickness missing from the search area. Fixing it removed all 569 false reports in the 3 cm test.

## Run it

Needs Docker Desktop on Windows. Run from this folder. The first build is large (about 4 GB).

```powershell
docker build -t zebline-lidar .
docker run --rm -v "${PWD}:/data" zebline-lidar 100 0.03 2     # simulated racks, noise in metres, objects in the aisle

docker build -t zebline-edge edge-agent
docker run --rm zebline-edge                                    # delivery failure test

.\mes-link\connect_mes.cmd                                      # needs the running lab: adds 2 tables and 1 Node-RED tab
.\erp-check\check_stock.cmd                                     # needs an ERPNext API key in erp-check\erp.env
.\erp-check\check_stock.cmd undo                                # moves the demo parts back
.\real-data\run_real.cmd                                        # downloads 3.2 GB of real scans
```

`erp.env` holds the ERPNext key. It is ignored by Git and must stay that way.

## Limits

- One simulated rack layout with box-shaped cartons, and a slot detector that is given that layout.
- The real-data detector finds objects but does not name them. False alarms were not measured, because most things in that warehouse have no label.
- The real scans come from one warehouse and neighbouring scans look alike, so they are not 3,277 independent places.
- The delivery test killed the process. It did not test a power cut.

## Data and credits

Real scans: [lidar-warehouse-dataset](https://github.com/anavsgmbh/lidar-warehouse-dataset), G. Abdelhalim, K. Simon, R. Bensch, S. Parimi, B. A. Qureshi, *Automated AI-based Annotation Framework for 3D Object Detection from LIDAR Data in Industrial Areas*, SAE Technical Paper 2024-01-2999, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The dataset is not included here. `images/real_good.png` and `images/real_failed.png` are plots made from it and are shared under the same licence.

Built with AI coding assistance.
