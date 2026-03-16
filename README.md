# Course Schedule Generator

A tool that takes a course list, professor availability, and scheduling constraints to generate optimized multi-semester course schedules.

## Features

- **Multi-semester scheduling** — plan across Fall/Spring semesters for multiple years
- **Constraint satisfaction** — respects professor availability, room capacity, time conflicts, and max teaching loads
- **Smart assignment scoring** — prefers professor-preferred days, matches credit hours to time patterns (3cr→MWF, 4cr→TTH), minimizes wasted room capacity
- **Multiple sections** — courses can request multiple sections, each independently scheduled
- **Prerequisites tracking** — model prerequisite chains (used for informational purposes)
- **Deterministic output** — set a random seed for reproducible schedules
- **JSON input/output** — easily integrate with other tools or generate input programmatically

## Quick Start

```bash
# Run with built-in example data
python cli.py

# Generate an example input file to customize
python cli.py --example > my_schedule.json

# Edit my_schedule.json, then generate a schedule
python cli.py --input my_schedule.json

# Output as JSON
python cli.py --input my_schedule.json --format json --output result.json
```

## Input Format

The input is a JSON file with four sections:

### `courses` — list of courses to schedule

| Field | Required | Default | Description |
|---|---|---|---|
| `code` | yes | | Course code (e.g., "CS101") |
| `name` | yes | | Course name |
| `credits` | no | 3 | Credit hours |
| `enrollment` | no | 30 | Expected enrollment |
| `semesters_offered` | no | ["Fall","Spring"] | Which semester types |
| `prerequisites` | no | [] | List of prerequisite course codes |
| `preferred_time_patterns` | no | null | ["MWF"] or ["TTH"] preference |
| `sections_needed` | no | 1 | Number of sections to schedule |

### `professors` — teaching staff and availability

| Field | Required | Default | Description |
|---|---|---|---|
| `name` | yes | | Professor name |
| `qualified_courses` | no | [] | Course codes they can teach |
| `max_courses_per_semester` | no | 3 | Max teaching load |
| `available_days` | no | all weekdays | Days available (e.g., ["Mon","Wed","Fri"]) |
| `earliest_start` | no | 8 | Earliest start hour (24h) |
| `latest_end` | no | 17 | Latest end hour (24h) |
| `preferred_days` | no | null | Preferred teaching days |
| `semesters_active` | no | ["Fall","Spring"] | Which semesters they teach |

### `rooms` — available classrooms

| Field | Required | Description |
|---|---|---|
| `name` | yes | Room identifier |
| `capacity` | yes | Max number of students |

### `constraints` — global scheduling rules

| Field | Default | Description |
|---|---|---|
| `semesters` | ["Fall 2026","Spring 2027"] | Semesters to schedule |
| `prefer_mwf_for_3_credit` | true | Prefer MWF pattern for 3-credit courses |
| `prefer_tth_for_4_credit` | true | Prefer TTH pattern for 4-credit courses |
| `avoid_8am` | false | Penalize 8 AM time slots |
| `balance_load_across_semesters` | true | Try to balance course load |

## How the Scheduler Works

1. **Assigns courses to semesters** based on each course's `semesters_offered` field
2. **Sorts courses by difficulty** — courses with fewer available professors/rooms/slots are scheduled first (most-constrained-first heuristic)
3. **Scores candidate assignments** using a weighted function that considers:
   - Professor day preferences
   - Credit-to-time-pattern matching
   - 8 AM avoidance (if enabled)
   - Room capacity efficiency (minimize wasted seats)
   - Professor schedule spread (avoid clustering on one day)
4. **Picks the best valid assignment** that causes no conflicts

## Running Tests

```bash
python -m pytest test_scheduler.py -v
```

## Requirements

- Python 3.10+
- No external dependencies (stdlib only)
- pytest for running tests
