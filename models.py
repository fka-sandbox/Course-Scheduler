"""Data models for the course scheduler."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Day(Enum):
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    FRIDAY = "Friday"

    def __str__(self) -> str:
        return self.value

    @classmethod
    def weekdays(cls) -> list[Day]:
        return list(cls)

    @classmethod
    def mwf(cls) -> list[Day]:
        return [cls.MONDAY, cls.WEDNESDAY, cls.FRIDAY]

    @classmethod
    def tth(cls) -> list[Day]:
        return [cls.TUESDAY, cls.THURSDAY]


@dataclass
class TimeSlot:
    """A specific time window on specific days."""
    days: list[Day]
    start_hour: int  # 24-hour format, e.g. 9 = 9:00 AM
    start_minute: int  # 0 or 30
    duration_minutes: int  # e.g. 50, 75, 150

    @property
    def end_hour(self) -> int:
        total_minutes = self.start_hour * 60 + self.start_minute + self.duration_minutes
        return total_minutes // 60

    @property
    def end_minute(self) -> int:
        total_minutes = self.start_hour * 60 + self.start_minute + self.duration_minutes
        return total_minutes % 60

    def overlaps(self, other: TimeSlot) -> bool:
        """Check if two time slots overlap on any shared day."""
        shared_days = set(self.days) & set(other.days)
        if not shared_days:
            return False
        self_start = self.start_hour * 60 + self.start_minute
        self_end = self_start + self.duration_minutes
        other_start = other.start_hour * 60 + other.start_minute
        other_end = other_start + other.duration_minutes
        return self_start < other_end and other_start < self_end

    def __str__(self) -> str:
        days_str = "/".join(d.value[:3] for d in self.days)
        start = f"{self.start_hour}:{self.start_minute:02d}"
        end = f"{self.end_hour}:{self.end_minute:02d}"
        return f"{days_str} {start}-{end}"

    def __hash__(self) -> int:
        return hash((tuple(self.days), self.start_hour, self.start_minute, self.duration_minutes))

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, TimeSlot):
            return NotImplemented
        return (self.days == other.days and self.start_hour == other.start_hour
                and self.start_minute == other.start_minute
                and self.duration_minutes == other.duration_minutes)


# Common time slot patterns
STANDARD_MWF_SLOTS = [
    TimeSlot(Day.mwf(), h, 0, 50) for h in range(8, 16)
]

STANDARD_TTH_SLOTS = [
    TimeSlot(Day.tth(), h, 0, 75) for h in [8, 9, 10, 12, 13, 14, 15]
]

ALL_STANDARD_SLOTS = STANDARD_MWF_SLOTS + STANDARD_TTH_SLOTS


@dataclass
class Room:
    """A classroom with a capacity."""
    name: str
    capacity: int

    def __hash__(self) -> int:
        return hash(self.name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Room):
            return NotImplemented
        return self.name == other.name


@dataclass
class Course:
    """A course to be scheduled."""
    code: str  # e.g. "CS101"
    name: str  # e.g. "Intro to Computer Science"
    credits: int  # typically 3 or 4
    enrollment: int  # expected number of students
    semesters_offered: list[str] = field(default_factory=lambda: ["Fall", "Spring"])
    prerequisites: list[str] = field(default_factory=list)  # list of course codes
    preferred_time_patterns: Optional[list[str]] = None  # "MWF" or "TTH"
    sections_needed: int = 1

    def __hash__(self) -> int:
        return hash(self.code)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Course):
            return NotImplemented
        return self.code == other.code


@dataclass
class Professor:
    """A professor with teaching availability and preferences."""
    name: str
    max_courses_per_semester: int = 3
    qualified_courses: list[str] = field(default_factory=list)  # course codes
    available_days: list[Day] = field(default_factory=Day.weekdays)
    earliest_start: int = 8  # earliest hour they can teach
    latest_end: int = 17  # latest hour they can finish
    preferred_days: Optional[list[Day]] = None
    semesters_active: list[str] = field(default_factory=lambda: ["Fall", "Spring"])

    def can_teach_at(self, slot: TimeSlot) -> bool:
        """Check if the professor is available for a given time slot."""
        if not all(d in self.available_days for d in slot.days):
            return False
        if slot.start_hour < self.earliest_start:
            return False
        if slot.end_hour > self.latest_end or (
            slot.end_hour == self.latest_end and slot.end_minute > 0
        ):
            return False
        return True

    def prefers_slot(self, slot: TimeSlot) -> bool:
        """Check if this slot matches professor's preferred days."""
        if self.preferred_days is None:
            return True
        return all(d in self.preferred_days for d in slot.days)

    def __hash__(self) -> int:
        return hash(self.name)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Professor):
            return NotImplemented
        return self.name == other.name


@dataclass
class ScheduleConstraints:
    """Global constraints for schedule generation."""
    semesters: list[str] = field(default_factory=lambda: ["Fall 2026", "Spring 2027"])
    max_courses_per_student_per_day: int = 3
    min_gap_between_classes_minutes: int = 10
    prefer_mwf_for_3_credit: bool = True
    prefer_tth_for_4_credit: bool = True
    avoid_8am: bool = False
    balance_load_across_semesters: bool = True


@dataclass
class ScheduledCourse:
    """A course that has been assigned a time, room, and professor."""
    course: Course
    professor: Professor
    time_slot: TimeSlot
    room: Room
    semester: str
    section: int = 1

    def __str__(self) -> str:
        sec = f" (Section {self.section})" if self.course.sections_needed > 1 else ""
        return (f"{self.course.code}{sec}: {self.course.name}\n"
                f"  Professor: {self.professor.name}\n"
                f"  Time: {self.time_slot}\n"
                f"  Room: {self.room.name} (cap: {self.room.capacity})\n")


@dataclass
class SemesterSchedule:
    """A complete schedule for one semester."""
    semester: str
    scheduled_courses: list[ScheduledCourse] = field(default_factory=list)

    def professor_schedule(self, professor: Professor) -> list[ScheduledCourse]:
        return [sc for sc in self.scheduled_courses if sc.professor == professor]

    def room_schedule(self, room: Room) -> list[ScheduledCourse]:
        return [sc for sc in self.scheduled_courses if sc.room == room]

    def has_conflict(self, new: ScheduledCourse) -> bool:
        """Check if adding a new course creates a time conflict."""
        for existing in self.scheduled_courses:
            if not new.time_slot.overlaps(existing.time_slot):
                continue
            # Same room at same time
            if new.room == existing.room:
                return True
            # Same professor at same time
            if new.professor == existing.professor:
                return True
        return False

    def __str__(self) -> str:
        header = f"=== {self.semester} Schedule ({len(self.scheduled_courses)} courses) ==="
        body = "\n".join(str(sc) for sc in sorted(
            self.scheduled_courses, key=lambda s: (s.time_slot.days[0].value, s.time_slot.start_hour)
        ))
        return f"{header}\n{body}"


@dataclass
class MultiSemesterSchedule:
    """A schedule spanning multiple semesters."""
    semesters: list[SemesterSchedule] = field(default_factory=list)

    def __str__(self) -> str:
        return "\n\n".join(str(s) for s in self.semesters)
