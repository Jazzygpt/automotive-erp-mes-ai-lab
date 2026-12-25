# ISA-95 functional mapping for the Zebline lab

This is a practical mapping of the lab to ISA-95 activities. It is not a claim of conformance, certification, an OPC UA companion-specification implementation, or a cybersecurity network-zone design.

| Level | Activity | Project mapping |
|---|---|---|
| 4 | Business planning and logistics | ERPNext work orders, items, BOMs, target and manufactured quantity, stock |
| 3 | Manufacturing operations management | PostgreSQL MES, production/quality evidence, traceability, reconciliation, work-order reporting, lidar stock checks and approved robot tasks; the help desk web app uses the same MES tables, with sample data in its demo |
| 2 | Monitoring and control | Existing virtual PLC/gateway, new simulated OPC UA source, read-only acquisition, local vision processing, lidar edge agent and simulated ROS 2 robot control |
| 1 | Sensing and actuation | Simulated sensor/counter signals and simulated lidar, and real DroidCam camera acquisition; no physical actuator control implemented |
| 0 | Physical process | Assembly/welding process and warehouse rack represented by simulation; no physical factory cell connected |

OPC UA and MQTT are communication mechanisms. Docker is a packaging/runtime choice. Neither defines an ISA-95 activity level. Node-RED's placement follows each flow's role; its MES-ingestion flow sits at the Level 2/3 interface.

## Objects and exchanges demonstrated

| ISA-95 concept | Lab representation and limits |
|---|---|
| Equipment | `cell_id`, `source_id`; a small role-based equipment mapping, not a full enterprise/site/area hierarchy |
| Material | Existing ERP item/BOM and MES serial/batch links; OPC UA samples do not invent new material traceability |
| Production request/context | `work_order` reference to an existing ERPNext Work Order; no dispatch/write-back is implemented in the addition |
| Production performance evidence | Source-session counters, state, timestamps and sequence gaps; samples are not ERP manufacturing postings |
| Quality evidence | Camera object-presence results; not a validated defect classifier |
| Personnel/capability | Not modelled in this addition |

The optional report reads the same work-order identity from ERPNext and MES. It shows context alongside evidence, with sequential reads and explicit counter baselines. Existing ERP stock entries remain under the earlier lab's integration/governance model; this addition creates none.

## Interview explanation

“I mapped the lab by manufacturing activities: ERPNext at Level 4, MES evidence and traceability at Level 3, and PLC-style acquisition at Level 2. A Docker OPC UA simulator exposes a coherent sample; a read-only collector persists it and sends it through MQTT to MES. Work-order references connect the evidence to ERPNext for investigation. I separate cumulative counters, telemetry samples and ERP postings, and preserve source quality, sequence gaps and session resets.”

## Sources

- [ISA: ISA-95 series of standards](https://www.isa.org/standards/isa-95-series-of-standards)
- [OPC Foundation: ISA-95 overview, section 4.2.3](https://reference.opcfoundation.org/specs/OPC-10030/4.2.3)

The one-page PDF is the visual companion to this mapping. OPC UA delivery was verified on the laptop lab on 12 December 2026, and the lidar stock check and simulated robot rescan on 25 December 2026. See the [validation record](VALIDATION.md).
