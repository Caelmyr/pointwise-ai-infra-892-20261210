# Service contract

# Sand yard operations

Amounts are whole kilograms. Minutes are yard-local integers and intervals are half-open. IDs are case-sensitive. Hopper and gate net weights both preserve gross and tare in the evidence journal. A scale kind and calibration window constrain where a measurement can apply.

| Operation | Payload and result |
|---|---|
| `register` | `yard`, `beds` with `bed`, `run`, `window`, `hopper_scale`; `scales` with `scale`, `kind`, `calibrated`; and `work_orders` with `work`, `site`, `kg`, `fine_max_pct`, and optional reserve allowance. |
| `weigh` | `yard`, `delivery`, `rows`. Weigh rows include `ticket`, `kind` (`inbound`, `recovery` or `reserve`), `scale`, `minute`, `gross_kg`, `tare_kg` and `edition`. Inbound and recovery include `bed` and `run`. Recovery and reserve include `grade`. |
| `sample` | `yard`, `delivery`, `rows` with `bed`, `run`, `grade`, `scale`, `edition`, `minute` and either gross/tare or `blank: true`. |
| `roster` | `yard`; optionally `bed`, `kind`, `minute` or `site`. |
| `samples` | `yard`, `bed`, optionally `timeline`, `histogram`, `grade`, `revisions`, `through`, `ratio`, or `scale_factor`. |
| `evidence` | `yard`; choose `delivery` and `kind`, `ticket`, `bed`, `reserve`, `extent`, `scales`, `conflicts`, `copy`, or `compare` two deliveries. |
| `report` | `yard`, `bed`; optionally add `against`, `checks`, `sources`, `coverage`, `bounds`, `fingerprints`, `raw`, or `settlement`. `raw` gives the whole-bed inbound composition keeping screened and recovered components separate; `settlement` shows whether eligible recovery vouchers fully explain the gap. Reports include excluded candidates and comparable measures. |
| `recipe` | `yard`, `bed`, `work`. Shows whether the whole bed can fill the order at the grade limit. |
| `seal` | `yard`, `bed`, `work`, `bag`, optional `divert_recovery`. A normal seal commits an original whole-bed packing in a `closed` state. With `divert_recovery: true`, an inbound-vs-screen gap must be fully explained by eligible recovery vouchers; the vouched recovered material is retained in the yard (per grade and evidence) and only the screened bins are packed. |
| `receive` | `yard`, `bag`, `seal`, `work`, `site`, `receipt`. Stores the site acceptance against the exact packing terms. |
| `ledger` | `yard`; optionally `bed`, `bag`, `receipt`, `site`, or `check`. With `bed` plus `stock: true`, returns the physical movement account: per-grade `bagged` and `retained_in_yard` rows, each with origin and evidence. `verify` or `mass` applies to a receipt. |

Screen bins are `fine`, `mid`, and `coarse`. Identical deliveries replay with their original digest. Identical evidence repeats across delivery IDs do not add weight. Current differing evidence is visible as a conflict. A scan reports partial grade measurements explicitly. A sealed bag persists the exact selected source and grade components, and a later revision does not modify an already receipted bag.

Equal screen bin shares do not make two beds the same material. The screen histogram is a normalized profile, while each bed is scoped to its own screening `run`; a same-valued sample from another run is excluded (`wrong_run`) and keeps its own delivery digest, so each exhibit remains traceable to its source. The inbound weighbridge and the screen hoppers are independent ledgers: when inbound mass exceeds screened mass, the difference is never auto-assigned to a grade. It is explained only by eligible, run-matched recovery tickets from a calibrated recovery scale (`settlement`), and any conflicting or missing evidence leaves the gap unexplained and blocks packing. `raw` keeps screened and recovered kilograms of the same grade as separate components instead of merging them.

A diversion seal is allowed only after a complete screen scan and a fully settled gap. The bag holds exactly the screened components that satisfy the work-order mass and fine limit; the recovered components are retained in the yard with their own grade, origin and evidence. Only kilograms placed in a bag are dispatched: `ledger` with `stock: true` reconciles bagged plus retained mass back to the inbound total, and a site receipt can be accepted exactly once against the serialized seal, work and site.
