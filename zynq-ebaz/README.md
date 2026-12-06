# zynq-ebaz

EBAZ4205 (Zynq 7010) port of the SAdiy spectrum analyzer: Linux software, FPGA RTL and the adapter PCB.

Start with `docs/ebaz4205-zynq-plan.md` (handover, work packages, ownership, repo layout in section 1b).

State (2026-12-06): register map 2.5 runs on the board. The VBW and sweep speed-up plan (`docs/vbw-plan.md`, task files `docs/vbw-tasks-R.md` and `docs/vbw-tasks-L.md`) is done. Each session's state: `docs/handover-R.md`, `docs/handover-L.md`; board results: `docs/ebaz-pl-measurements.md`.

| Folder | Content | Written by |
|---|---|---|
| `sw/` | Linux side: `sadiy_ebaz` package, config, deploy, tools, tests | session L |
| `rtl/` | FPGA side: `src` (engine), `dsp` (standalone modules), `sim`, `regmap`, `fpga`, `scripts` (session R), `vivado` (session L) | R and L |
| `hw/` | PCB files (adapter v2, KiCad) | user only |
| `docs/` | plan, specification (`rtl-spec.md`), handovers, `STATUS-linux.md`, measurements, reports | R and L |
| `build/` | generated output, git-ignored | tools |

Subfolders are created by the session that owns them. The existing BBB code in `src/sadiy`, `config/`, `tools/`, `deploy/`, `docs/` and `hw/` is only touched through `seam:` commits (rule in the plan, section 0).
