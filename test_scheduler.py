"""Tests for the course scheduler."""

import json
import subprocess
import sys

from models import (
    ALL_STANDARD_SLOTS,
    Course,
    Day,
    Professor,
    Room,
    ScheduleConstraints,
    ScheduledCourse,
    SemesterSchedule,
    TimeSlot,
)
from scheduler import Scheduler, SchedulerInput


# ── TimeSlot Tests ────────────────────────────────────────────────────────────

def test_timeslot_overlap_same_days():
    a = TimeSlot(Day.mwf(), 9, 0, 50)
    b = TimeSlot(Day.mwf(), 9, 30, 50)
    assert a.overlaps(b)
    assert b.overlaps(a)


def test_timeslot_no_overlap_different_days():
    a = TimeSlot(Day.mwf(), 9, 0, 50)
    b = TimeSlot(Day.tth(), 9, 0, 75)
    assert not a.overlaps(b)


def test_timeslot_no_overlap_sequential():
    a = TimeSlot(Day.mwf(), 9, 0, 50)
    b = TimeSlot(Day.mwf(), 10, 0, 50)
    assert not a.overlaps(b)


def test_timeslot_adjacent_no_overlap():
    """Slots that end and start at the same time should not overlap."""
    a = TimeSlot(Day.mwf(), 9, 0, 60)  # 9:00-10:00
    b = TimeSlot(Day.mwf(), 10, 0, 50)  # 10:00-10:50
    assert not a.overlaps(b)


def test_timeslot_end_time():
    slot = TimeSlot(Day.mwf(), 9, 30, 50)
    assert slot.end_hour == 10
    assert slot.end_minute == 20


def test_timeslot_str():
    slot = TimeSlot(Day.mwf(), 9, 0, 50)
    s = str(slot)
    assert "Mon" in s
    assert "Wed" in s
    assert "Fri" in s
    assert "9:00" in s


# ── Professor Tests ───────────────────────────────────────────────────────────

def test_professor_can_teach_at():
    prof = Professor(
        name="Dr. Test",
        available_days=[Day.MONDAY, Day.WEDNESDAY, Day.FRIDAY],
        earliest_start=9,
        latest_end=15,
    )
    good_slot = TimeSlot(Day.mwf(), 10, 0, 50)
    assert prof.can_teach_at(good_slot)

    early_slot = TimeSlot(Day.mwf(), 8, 0, 50)
    assert not prof.can_teach_at(early_slot)

    late_slot = TimeSlot(Day.mwf(), 15, 0, 50)
    assert not prof.can_teach_at(late_slot)

    wrong_days = TimeSlot(Day.tth(), 10, 0, 75)
    assert not prof.can_teach_at(wrong_days)


def test_professor_prefers_slot():
    prof = Professor(name="Dr. Pref", preferred_days=[Day.MONDAY, Day.WEDNESDAY, Day.FRIDAY])
    assert prof.prefers_slot(TimeSlot(Day.mwf(), 10, 0, 50))
    assert not prof.prefers_slot(TimeSlot(Day.tth(), 10, 0, 75))


# ── SemesterSchedule Conflict Tests ──────────────────────────────────────────

def _make_scheduled(code, prof_name, slot, room_name, room_cap=50):
    return ScheduledCourse(
        course=Course(code=code, name=code, credits=3, enrollment=30),
        professor=Professor(name=prof_name, qualified_courses=[code]),
        time_slot=slot,
        room=Room(name=room_name, capacity=room_cap),
        semester="Fall 2026",
    )


def test_no_room_conflict():
    sched = SemesterSchedule(semester="Fall 2026")
    sc1 = _make_scheduled("CS101", "Dr. A", TimeSlot(Day.mwf(), 9, 0, 50), "Room 1")
    sc2 = _make_scheduled("CS201", "Dr. B", TimeSlot(Day.mwf(), 9, 0, 50), "Room 2")
    sched.scheduled_courses.append(sc1)
    assert not sched.has_conflict(sc2)


def test_room_conflict():
    sched = SemesterSchedule(semester="Fall 2026")
    sc1 = _make_scheduled("CS101", "Dr. A", TimeSlot(Day.mwf(), 9, 0, 50), "Room 1")
    sc2 = _make_scheduled("CS201", "Dr. B", TimeSlot(Day.mwf(), 9, 0, 50), "Room 1")
    sched.scheduled_courses.append(sc1)
    assert sched.has_conflict(sc2)


def test_professor_conflict():
    sched = SemesterSchedule(semester="Fall 2026")
    sc1 = _make_scheduled("CS101", "Dr. A", TimeSlot(Day.mwf(), 9, 0, 50), "Room 1")
    sc2 = _make_scheduled("CS201", "Dr. A", TimeSlot(Day.mwf(), 9, 0, 50), "Room 2")
    sched.scheduled_courses.append(sc1)
    assert sched.has_conflict(sc2)


# ── Full Scheduler Tests ─────────────────────────────────────────────────────

def _simple_input() -> SchedulerInput:
    courses = [
        Course(code="CS101", name="Intro CS", credits=3, enrollment=30),
        Course(code="CS201", name="Data Structures", credits=3, enrollment=25),
    ]
    professors = [
        Professor(name="Dr. A", qualified_courses=["CS101", "CS201"], max_courses_per_semester=2),
    ]
    rooms = [Room(name="Room 1", capacity=40)]
    constraints = ScheduleConstraints(semesters=["Fall 2026"])
    return SchedulerInput(courses=courses, professors=professors, rooms=rooms, constraints=constraints)


def test_basic_scheduling():
    inp = _simple_input()
    sched = Scheduler(inp, seed=42)
    result = sched.generate()
    assert len(result.semesters) == 1
    assert len(result.semesters[0].scheduled_courses) == 2
    # No time conflicts
    courses = result.semesters[0].scheduled_courses
    assert not courses[0].time_slot.overlaps(courses[1].time_slot)


def test_multi_semester():
    courses = [
        Course(code="CS101", name="Intro CS", credits=3, enrollment=30, semesters_offered=["Fall"]),
        Course(code="CS201", name="Data Structures", credits=3, enrollment=25, semesters_offered=["Spring"]),
    ]
    professors = [
        Professor(name="Dr. A", qualified_courses=["CS101", "CS201"]),
    ]
    rooms = [Room(name="Room 1", capacity=40)]
    constraints = ScheduleConstraints(semesters=["Fall 2026", "Spring 2027"])
    inp = SchedulerInput(courses=courses, professors=professors, rooms=rooms, constraints=constraints)
    sched = Scheduler(inp, seed=42)
    result = sched.generate()
    assert len(result.semesters) == 2
    assert len(result.semesters[0].scheduled_courses) == 1  # CS101 in Fall
    assert len(result.semesters[1].scheduled_courses) == 1  # CS201 in Spring
    assert result.semesters[0].scheduled_courses[0].course.code == "CS101"
    assert result.semesters[1].scheduled_courses[0].course.code == "CS201"


def test_multiple_sections():
    courses = [
        Course(code="ENG101", name="English", credits=3, enrollment=25, sections_needed=3),
    ]
    professors = [
        Professor(name="Dr. A", qualified_courses=["ENG101"], max_courses_per_semester=3),
    ]
    rooms = [Room(name="Room 1", capacity=30), Room(name="Room 2", capacity=30)]
    constraints = ScheduleConstraints(semesters=["Fall 2026"])
    inp = SchedulerInput(courses=courses, professors=professors, rooms=rooms, constraints=constraints)
    sched = Scheduler(inp, seed=42)
    result = sched.generate()
    # Should schedule 3 sections
    assert len(result.semesters[0].scheduled_courses) == 3


def test_respects_professor_max_load():
    courses = [
        Course(code=f"CS{i}", name=f"Course {i}", credits=3, enrollment=20)
        for i in range(5)
    ]
    professors = [
        Professor(name="Dr. Busy", qualified_courses=[f"CS{i}" for i in range(5)], max_courses_per_semester=2),
    ]
    rooms = [Room(name="Room 1", capacity=30)]
    constraints = ScheduleConstraints(semesters=["Fall 2026"])
    inp = SchedulerInput(courses=courses, professors=professors, rooms=rooms, constraints=constraints)
    sched = Scheduler(inp, seed=42)
    result = sched.generate()
    # Only 2 courses should be scheduled (professor max load)
    assert len(result.semesters[0].scheduled_courses) == 2


def test_no_qualified_professor():
    courses = [Course(code="HIST101", name="History", credits=3, enrollment=20)]
    professors = [Professor(name="Dr. CS", qualified_courses=["CS101"])]
    rooms = [Room(name="Room 1", capacity=30)]
    constraints = ScheduleConstraints(semesters=["Fall 2026"])
    inp = SchedulerInput(courses=courses, professors=professors, rooms=rooms, constraints=constraints)
    sched = Scheduler(inp, seed=42)
    result = sched.generate()
    # Course can't be scheduled — no qualified professor
    assert len(result.semesters[0].scheduled_courses) == 0


def test_deterministic_with_seed():
    inp = _simple_input()
    result1 = Scheduler(inp, seed=123).generate()
    result2 = Scheduler(inp, seed=123).generate()
    s1 = [(sc.course.code, str(sc.time_slot), sc.room.name) for sc in result1.semesters[0].scheduled_courses]
    s2 = [(sc.course.code, str(sc.time_slot), sc.room.name) for sc in result2.semesters[0].scheduled_courses]
    assert s1 == s2


# ── CLI Tests ─────────────────────────────────────────────────────────────────

def test_cli_example_flag():
    result = subprocess.run(
        [sys.executable, "cli.py", "--example"],
        capture_output=True, text=True, cwd="/home/user/Course-Scheduler",
    )
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert "courses" in data
    assert "professors" in data
    assert "rooms" in data


def test_cli_default_run():
    result = subprocess.run(
        [sys.executable, "cli.py", "--format", "text"],
        capture_output=True, text=True, cwd="/home/user/Course-Scheduler",
    )
    assert result.returncode == 0
    assert "Fall 2026" in result.stdout


def test_cli_json_output(tmp_path):
    outfile = tmp_path / "schedule.json"
    result = subprocess.run(
        [sys.executable, "cli.py", "--format", "json", "--output", str(outfile)],
        capture_output=True, text=True, cwd="/home/user/Course-Scheduler",
    )
    assert result.returncode == 0
    data = json.loads(outfile.read_text())
    assert "semesters" in data


# ── Run all tests ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
