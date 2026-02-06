# Verifiable Procurement Demo

Powered by [Jolt Atlas zkML](https://github.com/ICME-Lab/jolt-atlas)

## How It Works (Plain English)

Imagine you receive a vendor quote for new software licenses. Today, someone
reads the PDF, types the details into a form, checks a spreadsheet for budget,
emails a manager, waits for approval, then manually creates a ticket in
ServiceNow. That process takes hours or days, and nobody can prove afterward
that the rules were actually followed.

This demo replaces that entire chain with a single automated pipeline:

1. **AI reads the quote.** Claude (Anthropic's LLM) extracts the vendor name,
   dollar amount, category, and urgency from an unstructured document. No human
   re-keys anything.

2. **The system checks internal records.** A database lookup pulls the vendor's
   trust tier, contract status, compliance history, and the department's
   remaining budget. The AI decision is grounded in the organization's own data,
   not just what the vendor wrote.

3. **A neural network applies the policy rules.** A small trained model (64
   inputs, 4 outputs) evaluates all 9 risk factors in milliseconds and makes a
   routing decision:
   - **Auto-approve** routine, low-risk purchases instantly.
   - **Route to a manager** for mid-range items that need human judgment.
   - **Escalate to a VP** for large or high-risk requests.
   - **Block** policy violations outright (blacklisted vendors, exhausted
     budgets, too many compliance violations).

4. **A cryptographic proof proves the AI followed the rules.** This is the key
   innovation. Jolt Atlas generates a zero-knowledge SNARK — a mathematical
   receipt that proves the neural network evaluated all 9 factors correctly on
   exactly those inputs. Anyone (an auditor, a regulator, a compliance team) can
   verify the proof independently, without seeing the model weights or the
   underlying data. It's not a log entry that could be tampered with — it's a
   cryptographic guarantee.

5. **Everything lands in ServiceNow.** The decision, confidence score, model
   hash, and proof file are pushed to a ServiceNow `sc_req_item` record via the
   REST API. The complete audit trail — from vendor quote to AI decision to
   cryptographic proof — lives in your system of record.

The result: a $4,500 Jira renewal from a trusted vendor auto-approves in under
6 seconds with a cryptographic proof attached. A $285,000 emergency
sole-source from an unrated vendor with 3 violations is blocked instantly.
Managers and VPs only see the cases that actually need human judgment.

## Why This Matters

- **Speed.** Routine purchases clear in seconds, not days.
- **Consistency.** The same rules apply to every request, every time. No
  exceptions slip through because someone was busy.
- **Provable compliance.** Every decision carries a cryptographic receipt. An
  auditor can verify it years later without accessing the model or the data.
- **Privacy.** The zero-knowledge proof reveals only the decision. Vendor
  scores, budget numbers, and model weights stay private.
- **Humans where it matters.** The system handles clear-cut cases
  autonomously. People focus on the ambiguous middle — the cases where
  judgment adds real value.

## Web UI

A presentation-mode web interface walks through 4 demo scenarios, showing each
pipeline step with animations and a live API console:

```bash
# Start the web UI
python3 web/app.py
```

Open `http://127.0.0.1:5001` in a browser (or set `FLASK_PORT` to use a
different port). Click **Start Presentation** to run all 4 scenarios in
sequence.

### Presentation Timing

Each pipeline step shows two phases: an **action animation** (5.6s) followed by
a **result card** (11s). An intro card (9s) introduces each scenario. The full
4-scenario run takes roughly 7-8 minutes.

Step-specific animations:

| Step | Animation |
|------|-----------|
| Quote | Document scanner beam sweeps across text lines |
| Extract | Field rows slide in with checkmarks |
| Enrich | Database nodes radiate from a central hub |
| Classify | Neural network wave propagates layer-by-layer with persistent glow |
| Prove | Scrolling hex hash with progress bar and lock icon |
| Deliver | Packet flies to ServiceNow destination |

Each action screen includes a dark API console that fades in after the
crossfade completes, showing the real network calls for that step.

### Live Data

Everything displayed in the UI is live:

- **Proof data is real.** Jolt Atlas generates an actual SNARK proof file for
  each scenario. The proof file name, size, model hash, elapsed time, and
  verification status shown in the UI come from the real proof output.
- **ServiceNow records are real.** The RITM numbers, sys_ids, and record URLs
  shown in the UI come from actual REST API calls to the configured ServiceNow
  instance. Proof files are attached to each record via the Attachment API.
- **The API console shows real calls.** SQL queries, Jolt Atlas commands, and
  ServiceNow HTTP requests displayed in the console reflect the actual
  operations the pipeline performed.

ServiceNow credentials are loaded automatically from `.env` (see
[Configuration](#configuration) below).

## Quick Start

```bash
# 1. Train the model (generates network.onnx, vocab.json, meta.json)
cd model && python3 gen.py && cd ..

# 2. Initialize the vendor/budget database
python3 -m python.orchestrator --init-db

# 3. Run a scenario (instant dry-run, no proof)
python3 -m python.orchestrator --scenario 0 --dry-run

# 4. Run a scenario with proof generation
python3 -m python.orchestrator --scenario 0 --prove

# 5. Run all four scenarios
./scripts/demo.sh --prove

# 6. Parse a real quote via Claude API (requires ANTHROPIC_API_KEY)
export ANTHROPIC_API_KEY="sk-ant-..."
python3 -m python.orchestrator --quote sample_quotes/quote_atlassian.txt --dept engineering --dry-run

# 7. Full pipeline: quote + proof + ServiceNow (credentials loaded from .env)
python3 -m python.orchestrator --quote sample_quotes/quote_atlassian.txt --dept engineering --prove --snow
```

## Architecture

```
                          ┌──────────────────────────┐
  Vendor Quote (.txt)  →  │  Claude API (Sonnet 4)   │  → vendor_name, amount,
                          │  pdf_parser.py            │    category, urgency
                          └────────────┬─────────────┘
                                       │
                    ┌──────────────────┤
                    ↓                  ↓
          ┌─────────────────┐  ┌───────────────────┐
          │  SQLite DB       │  │  quote_extractor   │
          │  vendors table   │  │  build_quote_      │
          │  departments     │  │  from_parts()      │
          └────────┬────────┘  └────────┬───────────┘
                   │  vendor_tier,      │
                   │  contract_status,  │  QuoteData
                   │  budget_remaining  │  (all 9 features)
                   └────────┬───────────┘
                            ↓
                  ┌─────────────────────┐
                  │  Feature Encoder     │  → 64-dim one-hot vector
                  │  encoder.py          │     (integer-scaled × 128)
                  └────────┬────────────┘
                           ↓
                  ┌─────────────────────┐
                  │  Policy Gate MLP     │  64 → 32 → 16 → 4
                  │  (ONNX)              │
                  │  + Jolt Atlas zkML   │  → Decision + Cryptographic Proof
                  └────────┬────────────┘
                           ↓
                  ┌─────────────────────┐
                  │  ServiceNow          │  sc_req_item record
                  │  (optional)          │  + proof attachment
                  └─────────────────────┘
```

## How the Policy Rules Work

The model is trained on synthetic procurement requests whose labels come from
deterministic rules based on FAR (Federal Acquisition Regulation) thresholds:

| FAR Category | Dollar Range | Amount Buckets |
|---|---|---|
| Micro-purchase | < $10,000 | 0-5 |
| Simplified acquisition | $10,000 - $250,000 | 6-12 |
| Above simplified | > $250,000 | 13-15 |

**BLOCK** — purchase is rejected outright:
- Debarred/blacklisted vendor (FAR 9.4)
- Department budget exhausted
- 3 or more prior compliance violations (FAR 9.1)
- Above $250K with unrated vendor and no contract
- Emergency sole-source above $250K
- Sole-source above $250K with 2+ violations

**NEEDS_VP** — requires VP-level approval:
- Any purchase above $250K (FAR part 15 threshold)
- Sole-source in simplified range with constrained budget
- High urgency in simplified range near budget limit
- Simplified purchase $100K+ with unrated vendor

**AUTO_APPROVE** — within policy, no human review needed:
- Micro-purchase with good vendor, active/preferred contract, budget available, clean record
- Very small (< $2,500) with decent vendor and budget
- Micro-purchase with preferred contract, clean record, healthy budget
- Micro-purchase with competitive sourcing, high-tier vendor, clean record

**NEEDS_MANAGER** — everything else gets routed to a manager.

## 4 Output Classes

| Class | Meaning | ServiceNow State |
|---|---|---|
| AUTO_APPROVE | Within policy, no human needed | approved |
| NEEDS_MANAGER | Requires manager sign-off | requested |
| NEEDS_VP | Requires VP sign-off | requested |
| BLOCK | Policy violation, reject | rejected |

## 9 Input Features

| Feature | Buckets | Indices | Source |
|---|---|---|---|
| amount | 16 | 0-15 | Quote (Claude) |
| vendor_tier | 8 | 16-23 | Database |
| category | 8 | 24-31 | Quote (Claude) |
| contract_status | 4 | 32-35 | Database |
| urgency | 4 | 36-39 | Quote (Claude) |
| budget_remaining | 8 | 40-47 | Database |
| prior_violations | 4 | 48-51 | Database |
| sole_source | 4 | 52-55 | Database |
| historical_spend | 8 | 56-63 | Database |

Five features come from internal records (the vendor/budget database), four come
from the quote itself (extracted by Claude). This split means the AI's decision
is grounded in both the document and the organization's own data.

## Demo Scenarios

Four hardcoded scenarios exercise each decision path without needing the
Claude API:

| # | Amount | Vendor | Category | Expected |
|---|---|---|---|---|
| 0 | $4,500 | Atlassian Pty Ltd (gold) | it_software | AUTO_APPROVE |
| 1 | $285,000 | Shadowy Consulting LLC (unrated) | consulting | BLOCK |
| 2 | $47,000 | Acme Corp (silver) | it_hardware | NEEDS_MANAGER |
| 3 | $180,000 | BigBrand Agency (bronze) | marketing | NEEDS_VP |

```bash
python3 -m python.orchestrator --list           # show all scenarios
python3 -m python.orchestrator --scenario 2 --dry-run
```

## Sample Quotes

Four text-format vendor quotes in `sample_quotes/` match the demo scenarios and
are designed to be parsed by Claude:

| File | Vendor | Amount | Expected Decision |
|---|---|---|---|
| `quote_atlassian.txt` | Atlassian Pty Ltd | $4,500 | AUTO_APPROVE |
| `quote_shadowy.txt` | Shadowy Consulting LLC | $285,000 | BLOCK |
| `quote_acme.txt` | Acme Corp | $47,000 | NEEDS_MANAGER |
| `quote_bigbrand.txt` | BigBrand Agency | $180,000 | NEEDS_VP |

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
python3 -m python.orchestrator --quote sample_quotes/quote_atlassian.txt --dept engineering --dry-run
```

## Vendor and Budget Database

A SQLite database at `data/procurement.db` holds vendor master data and
department budgets. Initialize or reset it with:

```bash
python3 -m python.orchestrator --init-db
# or
./scripts/init_db.sh
```

**Departments:**

| ID | Budget | Spent YTD | Remaining |
|---|---|---|---|
| engineering | $2,000,000 | $850,000 | 57.5% |
| marketing | $1,500,000 | $675,000 | 55.0% |
| facilities | $800,000 | $240,000 | 70.0% |
| it_ops | $3,000,000 | $1,200,000 | 60.0% |
| consulting | $1,000,000 | $970,000 | 3.0% |
| hr | $500,000 | $100,000 | 80.0% |

**Vendors:**

| Name | Tier | Contract | Violations | Sourcing | Default Dept |
|---|---|---|---|---|---|
| Atlassian Pty Ltd | gold | preferred | 0 | competitive | engineering |
| Shadowy Consulting LLC | unrated | none | 3 | emergency_sole | consulting |
| Acme Corp | silver | none | 0 | limited | it_ops |
| BigBrand Agency | bronze | active | 1 | sole_source | marketing |
| Dell Technologies | platinum | preferred | 0 | competitive | it_ops |
| AWS | strategic | preferred | 0 | competitive | engineering |
| Deloitte | gold | active | 0 | limited | consulting |
| Staples | silver | active | 0 | competitive | facilities |

When a quote is auto-approved, the orchestrator automatically deducts the amount
from the department budget and adds it to the vendor's YTD spend.

## ServiceNow Integration

The demo is configured for a live Zurich-release PDI at
`https://dev204727.service-now.com`. See
[docs/servicenow_setup.md](docs/servicenow_setup.md) for full setup
instructions. Quick version:

```bash
# Verify connectivity (credentials loaded from .env)
python3 scripts/verify_snow.py

# Run with ServiceNow
python3 -m python.orchestrator --scenario 0 --prove --snow
```

## CLI Reference

```
python3 -m python.orchestrator [OPTIONS]

Scenario mode:
  --scenario N          Demo scenario index (0-3)
  --list                List all scenarios and exit

Quote mode (requires ANTHROPIC_API_KEY):
  --quote PATH          Vendor quote file for Claude API extraction
  --dept ID             Department for budget lookup (e.g., engineering, it_ops)
  --urgency LEVEL       Override extracted urgency (low/medium/high/emergency)

Proof and output:
  --prove               Generate a zero-knowledge proof
  --dry-run             Classify only, skip proof generation

Integration:
  --snow                Push results to ServiceNow
  --no-snow             Skip ServiceNow (default)

Database:
  --init-db             Initialize or reset the procurement database and exit
```

## File Structure

```
procurement/
├── python/                     # Core Python modules
│   ├── config.py               # Configuration, paths, environment validation
│   ├── db.py                   # SQLite vendor/budget database
│   ├── encoder.py              # Feature encoding (QuoteData → 64-dim vector)
│   ├── orchestrator.py         # CLI entry point (scenario + quote modes)
│   ├── pdf_parser.py           # Claude API quote extraction with sanitization
│   ├── pipeline.py             # SSE pipeline generator for web UI
│   ├── quote_extractor.py      # Demo scenarios + build_quote_from_parts()
│   └── servicenow_client.py    # ServiceNow REST API client with retry logic
│
├── web/                        # Flask web application
│   ├── app.py                  # Flask server with /health endpoint
│   ├── templates/
│   │   └── index.html          # Main UI template
│   └── static/
│       ├── css/styles.css      # Stylesheet with loading states
│       └── js/app.js           # Frontend JavaScript
│
├── model/                      # ML model files
│   ├── gen.py                  # Training script (FAR-based policy rules)
│   ├── network.onnx            # Trained ONNX model
│   ├── network.meta.toml       # Jolt Atlas sidecar metadata
│   ├── vocab.json              # Feature vocabulary
│   └── meta.json               # Model metadata
│
├── tests/                      # Test suite
│   ├── conftest.py             # Pytest fixtures
│   ├── test_db.py              # Database tests
│   ├── test_encoder.py         # Encoder tests
│   ├── test_quote_extractor.py # Quote extractor tests
│   └── test_servicenow_client.py # ServiceNow client tests
│
├── config/                     # Configuration files
│   └── scenarios.json          # Demo scenario definitions
│
├── sample_quotes/              # Sample vendor quotes for testing
│   ├── quote_atlassian.txt     # $4,500 Jira renewal (AUTO_APPROVE)
│   ├── quote_shadowy.txt       # $285K consulting (BLOCK)
│   ├── quote_acme.txt          # $47K Dell servers (NEEDS_MANAGER)
│   └── quote_bigbrand.txt      # $180K marketing campaign (NEEDS_VP)
│
├── scripts/                    # Utility scripts
│   ├── build_assets.py         # CSS/JS minification
│   ├── demo.sh                 # Run all scenarios
│   ├── init_db.sh              # Initialize database
│   ├── test_roundtrip.sh       # Smoke test: encode → prove → verify
│   ├── train_model.sh          # Train + export ONNX
│   └── verify_snow.py          # ServiceNow connectivity check
│
├── docs/                       # Documentation
│   └── servicenow_setup.md     # ServiceNow setup guide
│
├── data/                       # Runtime data (gitignored)
│   └── procurement.db          # SQLite database (created by --init-db)
│
├── .github/workflows/          # CI/CD
│   └── ci.yml                  # GitHub Actions workflow
│
├── pyproject.toml              # Project metadata and tool configuration
├── requirements.txt            # Production dependencies (pinned)
├── requirements-dev.txt        # Development dependencies
├── .pre-commit-config.yaml     # Pre-commit hooks configuration
├── Dockerfile                  # Multi-stage Docker build
├── .dockerignore               # Docker build exclusions
├── LICENSE                     # MIT License
├── CONTRIBUTING.md             # Contribution guidelines
└── README.md                   # This file
```

## Prerequisites

- Python 3.10+ with PyTorch, ONNX, NumPy
- Jolt Atlas built in release mode (`cargo build --release -p clawguard` in jolt-atlas)
- SRS file at `<jolt-atlas-dir>/dory_srs_22_variables.srs`

### Installation

```bash
# Clone the repository
git clone https://github.com/hshadab/procurement.git
cd procurement

# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# For development (includes testing and linting tools)
pip install -r requirements-dev.txt
```

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for detailed development guidelines.

### Running Tests

```bash
# Run all tests
pytest -v

# Run with coverage report
pytest --cov=python --cov=web --cov-report=term-missing

# Run specific test file
pytest tests/test_encoder.py -v
```

### Linting and Type Checking

```bash
# Lint with Ruff
ruff check python/ web/

# Format code
ruff format python/ web/

# Type check with mypy
mypy python/ --ignore-missing-imports
```

### Pre-commit Hooks

Install pre-commit hooks to automatically run linting and formatting on commit:

```bash
pip install pre-commit
pre-commit install
```

## Docker

Build and run the application in a Docker container:

```bash
# Build the image
docker build -t procurement-demo .

# Run the container
docker run -p 5001:5001 procurement-demo

# Run with environment variables
docker run -p 5001:5001 \
  -e SNOW_INSTANCE=https://your-instance.service-now.com \
  -e SNOW_USER=admin \
  -e SNOW_PASSWORD=secret \
  procurement-demo
```

The Docker image uses a multi-stage build for a smaller final image and runs as a
non-root user for security. A health check endpoint at `/health` is used for
container orchestration.

## CI/CD

GitHub Actions runs the following checks on every push and pull request:

- **Lint & Type Check**: Ruff linter and mypy type checker
- **Tests**: pytest on Python 3.10, 3.11, and 3.12 with coverage
- **Security Scan**: pip-audit for dependency vulnerabilities
- **Docker Build**: Builds and tests the Docker image

See [.github/workflows/ci.yml](.github/workflows/ci.yml) for the full workflow.

## Configuration

### `.env` file

Credentials and settings can be stored in a `.env` file in the project root
(already in `.gitignore`). The file is loaded automatically at startup —
values set via `export` take precedence over `.env`.

```bash
# .env (example)
SNOW_INSTANCE=https://dev204727.service-now.com
SNOW_USER=admin
SNOW_PASSWORD=your_password
```

### Feature encoding and `vocab.json`

The feature encoder (`python/encoder.py`) loads bucket boundaries, feature
layout, and categorical name mappings from `model/vocab.json` at import time.
This file is generated by the training script (`model/gen.py`) and is the
canonical source of truth. If `vocab.json` is missing, hardcoded defaults are
used as a fallback so the module still works without a trained model.

### Startup validation

Both the CLI orchestrator and the web pipeline call `config.validate_paths()`
at startup to log warnings if the ONNX model or Jolt Atlas binary are missing.

## Environment Variables

All variables below can also be set in `.env` instead of `export`.

| Variable | Required | Description |
|---|---|---|
| `JOLT_ATLAS_DIR` | No | Path to jolt-atlas checkout (default: sibling of project root) |
| `ANTHROPIC_API_KEY` | For quote mode | Claude API key for document extraction |
| `SNOW_INSTANCE` | For ServiceNow | Instance URL (e.g. `https://dev204727.service-now.com`) |
| `SNOW_USER` | For ServiceNow | Instance username (e.g. `admin`) |
| `SNOW_PASSWORD` | For ServiceNow | Instance password |
| `FLASK_HOST` | No | Web UI bind address (default: `127.0.0.1`) |
| `FLASK_PORT` | No | Web UI port (default: `5001`) |
| `FLASK_DEBUG` | No | Enable debug mode (default: `0`) |
