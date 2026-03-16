#!/usr/bin/env python3
"""
Command-line interface for the Course Scheduler.

Usage:
    python cli.py --input schedule_input.json [--output schedule_output.json] [--seed 42] [--format text|json]
    python cli.py --example              # Generate an example input file
"""

from __future__ import annotations

import argparse
import json
import sys

from models import (
    Course,
    Day,
    MultiSemesterSchedule,
    Professor,
    Room,
    ScheduleConstraints,
    ScheduledCourse,
    SemesterSchedule,
    TimeSlot,
)
from scheduler import Scheduler, SchedulerInput


# ── JSON Parsing ──────────────────────────────────────────────────────────────

DAY_MAP = {
    "Monday": Day.MONDAY, "Tuesday": Day.TUESDAY, "Wednesday": Day.WEDNESDAY,
    "Thursday": Day.THURSDAY, "Friday": Day.FRIDAY,
    "Mon": Day.MONDAY, "Tue": Day.TUESDAY, "Wed": Day.WEDNESDAY,
    "Thu": Day.THURSDAY, "Fri": Day.FRIDAY,
}


def parse_input(data: dict) -> SchedulerInput:
    """Parse a JSON-like dict into SchedulerInput."""
    courses = [_parse_course(c) for c in data["courses"]]
    professors = [_parse_professor(p) for p in data["professors"]]
    rooms = [_parse_room(r) for r in data["rooms"]]
    constraints = _parse_constraints(data.get("constraints", {}))
    return SchedulerInput(courses=courses, professors=professors, rooms=rooms, constraints=constraints)


def _parse_course(d: dict) -> Course:
    return Course(
        code=d["code"],
        name=d["name"],
        credits=d.get("credits", 3),
        enrollment=d.get("enrollment", 30),
        semesters_offered=d.get("semesters_offered", ["Fall", "Spring"]),
        prerequisites=d.get("prerequisites", []),
        preferred_time_patterns=d.get("preferred_time_patterns"),
        sections_needed=d.get("sections_needed", 1),
    )


def _parse_professor(d: dict) -> Professor:
    return Professor(
        name=d["name"],
        max_courses_per_semester=d.get("max_courses_per_semester", 3),
        qualified_courses=d.get("qualified_courses", []),
        available_days=[DAY_MAP[day] for day in d.get("available_days", ["Mon", "Tue", "Wed", "Thu", "Fri"])],
        earliest_start=d.get("earliest_start", 8),
        latest_end=d.get("latest_end", 17),
        preferred_days=[DAY_MAP[day] for day in d["preferred_days"]] if d.get("preferred_days") else None,
        semesters_active=d.get("semesters_active", ["Fall", "Spring"]),
    )


def _parse_room(d: dict) -> Room:
    return Room(name=d["name"], capacity=d["capacity"])


def _parse_constraints(d: dict) -> ScheduleConstraints:
    return ScheduleConstraints(
        semesters=d.get("semesters", ["Fall 2026", "Spring 2027"]),
        max_courses_per_student_per_day=d.get("max_courses_per_student_per_day", 3),
        min_gap_between_classes_minutes=d.get("min_gap_between_classes_minutes", 10),
        prefer_mwf_for_3_credit=d.get("prefer_mwf_for_3_credit", True),
        prefer_tth_for_4_credit=d.get("prefer_tth_for_4_credit", True),
        avoid_8am=d.get("avoid_8am", False),
        balance_load_across_semesters=d.get("balance_load_across_semesters", True),
    )


# ── JSON Output ───────────────────────────────────────────────────────────────

def schedule_to_dict(schedule: MultiSemesterSchedule) -> dict:
    """Convert a schedule to a JSON-serializable dict."""
    return {
        "semesters": [
            {
                "semester": sem.semester,
                "courses": [
                    {
                        "code": sc.course.code,
                        "name": sc.course.name,
                        "section": sc.section,
                        "professor": sc.professor.name,
                        "time": str(sc.time_slot),
                        "room": sc.room.name,
                        "enrollment": sc.course.enrollment,
                        "room_capacity": sc.room.capacity,
                    }
                    for sc in sorted(
                        sem.scheduled_courses,
                        key=lambda s: (s.time_slot.days[0].value, s.time_slot.start_hour, s.course.code),
                    )
                ],
            }
            for sem in schedule.semesters
        ]
    }


def print_schedule_text(schedule: MultiSemesterSchedule) -> None:
    """Print a nicely formatted text schedule."""
    for sem in schedule.semesters:
        print(f"\n{'=' * 70}")
        print(f"  {sem.semester} — {len(sem.scheduled_courses)} courses scheduled")
        print(f"{'=' * 70}")

        by_day: dict[Day, list[ScheduledCourse]] = {}
        for sc in sem.scheduled_courses:
            for day in sc.time_slot.days:
                by_day.setdefault(day, []).append(sc)

        for day in Day.weekdays():
            courses = by_day.get(day, [])
            if not courses:
                continue
            courses.sort(key=lambda s: (s.time_slot.start_hour, s.time_slot.start_minute))
            print(f"\n  {day.value}:")
            print(f"  {'─' * 66}")
            for sc in courses:
                sec = f" §{sc.section}" if sc.course.sections_needed > 1 else ""
                time_str = (
                    f"{sc.time_slot.start_hour}:{sc.time_slot.start_minute:02d}"
                    f"-{sc.time_slot.end_hour}:{sc.time_slot.end_minute:02d}"
                )
                print(
                    f"  {time_str:>11}  {sc.course.code}{sec:<10} "
                    f"{sc.course.name:<30} {sc.professor.name:<18} {sc.room.name}"
                )

        # Summary stats
        profs_used = {sc.professor.name for sc in sem.scheduled_courses}
        rooms_used = {sc.room.name for sc in sem.scheduled_courses}
        print(f"\n  Summary: {len(profs_used)} professors, {len(rooms_used)} rooms used")


# ── Example Data ──────────────────────────────────────────────────────────────

EXAMPLE_INPUT = {
    "courses": [
        {"code": "CS101", "name": "Intro to Computer Science", "credits": 3, "enrollment": 120, "semesters_offered": ["Fall"], "sections_needed": 2},
        {"code": "CS201", "name": "Data Structures", "credits": 3, "enrollment": 80, "prerequisites": ["CS101"]},
        {"code": "CS301", "name": "Algorithms", "credits": 3, "enrollment": 50, "prerequisites": ["CS201"]},
        {"code": "CS350", "name": "Operating Systems", "credits": 4, "enrollment": 40, "preferred_time_patterns": ["TTH"]},
        {"code": "CS410", "name": "Machine Learning", "credits": 3, "enrollment": 60, "semesters_offered": ["Spring"]},
        {"code": "MATH101", "name": "Calculus I", "credits": 4, "enrollment": 100, "semesters_offered": ["Fall", "Spring"], "sections_needed": 2},
        {"code": "MATH201", "name": "Linear Algebra", "credits": 3, "enrollment": 60, "prerequisites": ["MATH101"]},
        {"code": "MATH301", "name": "Probability & Statistics", "credits": 3, "enrollment": 45},
        {"code": "ENG101", "name": "English Composition", "credits": 3, "enrollment": 30, "sections_needed": 3},
        {"code": "PHYS101", "name": "Physics I", "credits": 4, "enrollment": 80, "preferred_time_patterns": ["TTH"]},
    ],
    "professors": [
        {"name": "Dr. Smith", "qualified_courses": ["CS101", "CS201"], "max_courses_per_semester": 2, "preferred_days": ["Mon", "Wed", "Fri"]},
        {"name": "Dr. Johnson", "qualified_courses": ["CS301", "CS410"], "max_courses_per_semester": 2, "earliest_start": 10},
        {"name": "Dr. Williams", "qualified_courses": ["CS201", "CS350"], "max_courses_per_semester": 2, "available_days": ["Tue", "Thu"]},
        {"name": "Dr. Brown", "qualified_courses": ["MATH101", "MATH201", "MATH301"], "max_courses_per_semester": 3},
        {"name": "Dr. Davis", "qualified_courses": ["MATH101", "MATH301"], "max_courses_per_semester": 2},
        {"name": "Dr. Wilson", "qualified_courses": ["ENG101"], "max_courses_per_semester": 3},
        {"name": "Dr. Taylor", "qualified_courses": ["PHYS101", "MATH201"], "max_courses_per_semester": 2, "preferred_days": ["Tue", "Thu"]},
        {"name": "Dr. Anderson", "qualified_courses": ["CS101", "CS301"], "max_courses_per_semester": 2, "semesters_active": ["Fall"]},
    ],
    "rooms": [
        {"name": "Room 101", "capacity": 30},
        {"name": "Room 102", "capacity": 40},
        {"name": "Room 201", "capacity": 60},
        {"name": "Room 202", "capacity": 60},
        {"name": "Lecture Hall A", "capacity": 100},
        {"name": "Lecture Hall B", "capacity": 150},
    ],
    "constraints": {
        "semesters": ["Fall 2026", "Spring 2027", "Fall 2027", "Spring 2028"],
        "prefer_mwf_for_3_credit": True,
        "prefer_tth_for_4_credit": True,
        "avoid_8am": True,
        "balance_load_across_semesters": True,
    },
}


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Course Schedule Generator — generate multi-semester course schedules"
    )
    parser.add_argument("--input", "-i", help="Path to JSON input file")
    parser.add_argument("--output", "-o", help="Path to write JSON output")
    parser.add_argument("--seed", "-s", type=int, default=42, help="Random seed for reproducibility")
    parser.add_argument("--format", "-f", choices=["text", "json"], default="text", help="Output format")
    parser.add_argument("--example", action="store_true", help="Generate example input JSON and exit")

    args = parser.parse_args()

    if args.example:
        print(json.dumps(EXAMPLE_INPUT, indent=2))
        return

    if not args.input:
        print("No input file specified. Using built-in example data.")
        print("(Use --example to generate an input file, or --input to load one)\n")
        data = EXAMPLE_INPUT
    else:
        with open(args.input) as f:
            data = json.load(f)

    scheduler_input = parse_input(data)
    scheduler = Scheduler(scheduler_input, seed=args.seed)
    schedule = scheduler.generate()

    if args.format == "json" or args.output:
        output = json.dumps(schedule_to_dict(schedule), indent=2)
        if args.output:
            with open(args.output, "w") as f:
                f.write(output)
            print(f"Schedule written to {args.output}")
        if args.format == "json":
            print(output)
    else:
        print_schedule_text(schedule)


if __name__ == "__main__":
    main()
