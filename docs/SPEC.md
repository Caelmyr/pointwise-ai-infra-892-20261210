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
| `report` | `yard`, `bed`; optionally add `against`, `checks`, `sources`, `coverage`, `bounds`, or `fingerprints`. Reports include excluded candidates and comparable measures. |
| `recipe` | `yard`, `bed`, `work`. Shows whether the whole bed can fill the order at the grade limit. |
| `seal` | `yard`, `bed`, `work`, `bag`. Commits an original whole-bed packing without additional ingredients after inspection. |
| `receive` | `yard`, `bag`, `seal`, `work`, `site`, `receipt`. Stores the site acceptance against the exact packing terms. |
| `ledger` | `yard`; optionally `bed`, `bag`, `receipt`, `site`, or `check`. `verify` or `mass` applies to a receipt. |

Screen bins are `fine`, `mid`, and `coarse`. Identical deliveries replay with their original digest. Identical evidence repeats across delivery IDs do not add weight. Current differing evidence is visible as a conflict. A scan reports partial grade measurements explicitly. A sealed bag persists the exact selected source and grade components, and a later revision does not modify an already receipted bag.
