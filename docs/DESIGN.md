# Design

Calibrated scale roles and screening runs define evidence scope. The weigh and screen ledgers preserve independent raw observations and resolve eligible grades before the packing desk compares them to the work order. Packing stores a physical component list with a stable seal and atomically commits the whole bed. Site receipts verify the serialized seal, site and job against the issued packing.

| Component | Responsibility |
|---|---|
| `yard` | Manage sand beds, calibrated stations and work orders |
| `weigh` | Check incoming weigh tickets and independent collection evidence |
| `screens` | Track effective screened masses and quantitative profile |
| `reconciliation` | Compare screening and intake observations under a common scope |
| `yard_book` | Persist yard definitions and incoming evidence documents |
| `bagging` | Issue stable packing and site acceptance records |
| `counter` | Expose weighing, reporting and operational receipts |
