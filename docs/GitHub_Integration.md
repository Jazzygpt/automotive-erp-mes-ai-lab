# Git history and Windows runtime layout

Repository: [Jazzygpt/automotive-erp-mes-ai-lab](https://github.com/Jazzygpt/automotive-erp-mes-ai-lab).
The December addition was prepared on `feature/vision-opcua-isa95`, based on published main `ede1f35`. The earlier multi-agent and reconciliation sprints remain in the existing history.

## Source and runtime locations

| Source in this repository | Windows runtime destination |
|---|---|
| Contents of `vision/` | `C:\Dev\zebline-local-vision` |
| `opcua-source/` | `C:\Dev\zebline-local-vision\opcua-source` |
| `docs/` | Repository documentation; optionally copy alongside the runtime |

The existing Windows Git checkout is `C:\Dev\automotive-assembly-lab\repository`. The runtime folder is separate; Git does not automatically synchronize changes made there. Preserve local `.env` files, model weights and results when copying reviewed source updates.

The owner's earlier checkout showed untracked `erpnext/`, `mcp-server/.env.example` and `welding_opcua_proof/`. Those files were not available for review and are not included in this addition. Do not add them accidentally or delete them while switching branches.

## Review and publish source changes

Review the branch diff before merging. Stage only intentional source files; do not stage credentials, camera images, model downloads, SQLite databases or operational reports. The repository ignores these runtime files.

From a checkout with the feature branch available:

```powershell
git diff main...feature/vision-opcua-isa95 --stat
```

```powershell
git diff main...feature/vision-opcua-isa95
```

Publish from an authenticated checkout:

```powershell
git push -u origin feature/vision-opcua-isa95
```

Open a pull request into `main`. Report the component checks in [VALIDATION.md](VALIDATION.md) separately from laptop acceptance. A Git commit or push does not deploy the Docker services or establish a camera-to-MES connection.

## Acceptance before claiming a live integration

Follow [the camera connection steps](Finish_Vision_Connection.md) and [the OPC UA runbook](../opcua-source/README.md). Capture evidence of the stored row, matching application acknowledgement and duplicate/restart behavior. Read-only ERP reporting needs local credentials and the correct Frappe site URL. No physical PLC connection or automatic ERP posting is included in this addition.
