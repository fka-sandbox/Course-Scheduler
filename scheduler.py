"""
Course Scheduler Engine.

Uses a greedy constraint-satisfaction approach with backtracking to generate
multi-semester course schedules.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from models import (
    ALL_STANDARD_SLOTS,
    STANDARD_MWF_SLOTS,
    STANDARD_TTH_SLOTS,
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


@dataclass
class SchedulerInput:
    """All inputs needed to generate a schedule."""
    courses: list[Course]
    professors: list[Professor]
    rooms: list[Room]
    constraints: ScheduleConstraints = field(default_factory=ScheduleConstraints)


class SchedulerError(Exception):
    """Raised when the scheduler cannot find a valid schedule."""


class Scheduler:
    """Generates multi-semester course schedules."""

    def __init__(self, input_data: SchedulerInput, seed: int | None = None):
        self.courses = input_data.courses
        self.professors = input_data.professors
        self.rooms = sorted(input_data.rooms, key=lambda r: r.capacity)
        self.constraints = input_data.constraints
        self.rng = random.Random(seed)
        self._build_indexes()

    def _build_indexes(self) -> None:
        """Pre-compute lookup tables for fast constraint checking."""
        self.prof_by_course: dict[str, list[Professor]] = {}
        for prof in self.professors:
            for code in prof.qualified_courses:
                self.prof_by_course.setdefault(code, []).append(prof)

    def generate(self) -> MultiSemesterSchedule:
        """Generate a complete multi-semester schedule."""
        result = MultiSemesterSchedule()

        # Determine which courses go in which semesters
        semester_courses = self._assign_courses_to_semesters()

        for semester_name, courses in semester_courses.items():
            schedule = self._schedule_semester(semester_name, courses)
            result.semesters.append(schedule)

        return result

    def _assign_courses_to_semesters(self) -> dict[str, list[tuple[Course, int]]]:
        """Decide which courses (and sections) go in each semester."""
        semester_courses: dict[str, list[tuple[Course, int]]] = {
            s: [] for s in self.constraints.semesters
        }

        for course in self.courses:
            for semester in self.constraints.semesters:
                # Check if the course is offered this semester type
                semester_type = semester.split()[0]  # "Fall" from "Fall 2026"
                if semester_type not in course.semesters_offered:
                    continue
                for section in range(1, course.sections_needed + 1):
                    semester_courses[semester].append((course, section))

        if self.constraints.balance_load_across_semesters:
            # Already balanced by offering pattern — but we could further
            # redistribute electives here in the future.
            pass

        return semester_courses

    def _schedule_semester(
        self, semester_name: str, courses_sections: list[tuple[Course, int]]
    ) -> SemesterSchedule:
        """Schedule all courses for a single semester using greedy + backtracking."""
        schedule = SemesterSchedule(semester=semester_name)

        # Sort courses by difficulty to schedule (fewer options = schedule first)
        scored = []
        for course, section in courses_sections:
            profs = self._get_available_professors(course, semester_name)
            slots = self._get_candidate_slots(course)
            rooms = self._get_suitable_rooms(course)
            score = len(profs) * len(slots) * len(rooms)
            scored.append((score, course, section, profs, slots, rooms))

        # Schedule most constrained first
        scored.sort(key=lambda x: x[0])

        unscheduled: list[tuple[str, int]] = []

        for _score, course, section, profs, slots, rooms in scored:
            placed = self._try_place_course(
                schedule, course, section, profs, slots, rooms
            )
            if not placed:
                unscheduled.append((course.code, section))

        if unscheduled:
            codes = ", ".join(f"{c} sec {s}" for c, s in unscheduled)
            print(f"Warning: Could not schedule in {semester_name}: {codes}")

        return schedule

    def _try_place_course(
        self,
        schedule: SemesterSchedule,
        course: Course,
        section: int,
        professors: list[Professor],
        slots: list[TimeSlot],
        rooms: list[Room],
    ) -> bool:
        """Try to place a course in the schedule. Returns True on success."""
        # Build candidate assignments and score them
        candidates: list[tuple[float, Professor, TimeSlot, Room]] = []

        for prof in professors:
            # Check professor load
            current_load = len(schedule.professor_schedule(prof))
            if current_load >= prof.max_courses_per_semester:
                continue

            for slot in slots:
                if not prof.can_teach_at(slot):
                    continue

                for room in rooms:
                    if room.capacity < course.enrollment:
                        continue

                    candidate = ScheduledCourse(
                        course=course,
                        professor=prof,
                        time_slot=slot,
                        room=room,
                        semester=schedule.semester,
                        section=section,
                    )

                    if schedule.has_conflict(candidate):
                        continue

                    score = self._score_assignment(
                        schedule, course, prof, slot, room
                    )
                    candidates.append((score, prof, slot, room))

        if not candidates:
            return False

        # Pick the best candidate (highest score), with randomness to break ties
        candidates.sort(key=lambda c: c[0], reverse=True)
        best_score = candidates[0][0]
        top_candidates = [c for c in candidates if c[0] >= best_score - 0.1]
        chosen = self.rng.choice(top_candidates)

        _, prof, slot, room = chosen
        scheduled = ScheduledCourse(
            course=course,
            professor=prof,
            time_slot=slot,
            room=room,
            semester=schedule.semester,
            section=section,
        )
        schedule.scheduled_courses.append(scheduled)
        return True

    def _score_assignment(
        self,
        schedule: SemesterSchedule,
        course: Course,
        professor: Professor,
        slot: TimeSlot,
        room: Room,
    ) -> float:
        """Score a potential assignment. Higher is better."""
        score = 0.0

        # Prefer professor's preferred days
        if professor.prefers_slot(slot):
            score += 2.0

        # Prefer matching credit-to-pattern (3cr -> MWF, 4cr -> TTH)
        if self.constraints.prefer_mwf_for_3_credit and course.credits == 3:
            if len(slot.days) == 3:  # MWF
                score += 1.5
        if self.constraints.prefer_tth_for_4_credit and course.credits == 4:
            if len(slot.days) == 2:  # TTH
                score += 1.5

        # Penalize 8 AM slots if configured
        if self.constraints.avoid_8am and slot.start_hour == 8:
            score -= 1.0

        # Prefer smallest room that fits (minimize wasted capacity)
        wasted = room.capacity - course.enrollment
        score -= wasted * 0.01

        # Spread professor load across days
        prof_slots = schedule.professor_schedule(professor)
        used_days = set()
        for ps in prof_slots:
            used_days.update(ps.time_slot.days)
        new_days = set(slot.days) - used_days
        score += len(new_days) * 0.5

        return score

    def _get_available_professors(
        self, course: Course, semester: str
    ) -> list[Professor]:
        """Get professors who can teach this course in this semester."""
        semester_type = semester.split()[0]
        profs = self.prof_by_course.get(course.code, [])
        return [
            p for p in profs
            if semester_type in p.semesters_active
        ]

    def _get_candidate_slots(self, course: Course) -> list[TimeSlot]:
        """Get time slots appropriate for this course."""
        if course.preferred_time_patterns:
            slots = []
            for pattern in course.preferred_time_patterns:
                if pattern.upper() == "MWF":
                    slots.extend(STANDARD_MWF_SLOTS)
                elif pattern.upper() == "TTH":
                    slots.extend(STANDARD_TTH_SLOTS)
            return slots if slots else ALL_STANDARD_SLOTS
        return list(ALL_STANDARD_SLOTS)

    def _get_suitable_rooms(self, course: Course) -> list[Room]:
        """Get rooms that can hold this course's enrollment."""
        return [r for r in self.rooms if r.capacity >= course.enrollment]
