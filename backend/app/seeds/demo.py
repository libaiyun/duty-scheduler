from datetime import date, time, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models import CycleTemplate, CycleTemplateSlot, CycleTemplateVersion, Person, Room, ShiftDefinition, Station
from app.models.enums import Role
from app.services.roster import expand_roster

_TABLES = [
    "audit_logs", "messages", "duty_logs", "miniapp_bind_codes", "coverages",
    "swap_items", "swap_requests", "substitute_requests", "leave_request_items",
    "leave_requests", "duty_shifts", "cycle_template_slots", "cycle_template_versions", "cycle_templates",
    "shift_definitions", "persons", "rooms", "stations", "holidays",
]


async def reset_demo(db: AsyncSession) -> dict:
    """清空并重建一套演示数据；调用方负责 commit。"""
    db.expunge_all()
    await db.execute(text("TRUNCATE " + ", ".join(_TABLES) + " RESTART IDENTITY CASCADE"))
    await db.flush()

    station = Station(name="重庆广播发射台")
    db.add(station)
    await db.flush()
    room = Room(station_id=station.id, name="中波机房")
    db.add(room)
    await db.flush()

    admin = Person(name="系统管理员", role=Role.admin, username="admin",
                   password_hash=hash_password("admin123"))
    director = Person(room_id=room.id, name="张建国", role=Role.director, username="director",
                      password_hash=hash_password("123456"), phone="13800000001")
    ops = [
        Person(room_id=room.id, name="李强", role=Role.operator, employee_no="E001",
               username="operator1", password_hash=hash_password("123456")),
        Person(room_id=room.id, name="王芳", role=Role.operator, employee_no="E002",
               username="operator2", password_hash=hash_password("123456")),
        Person(room_id=room.id, name="赵磊", role=Role.operator, employee_no="E003",
               username="operator3", password_hash=hash_password("123456")),
        Person(room_id=room.id, name="陈静", role=Role.maintenance, employee_no="M001",
               username="maintainer", password_hash=hash_password("123456")),
    ]
    db.add_all([admin, director, *ops])
    await db.flush()

    shifts = [
        ShiftDefinition(room_id=room.id, name="早班", start_time=time(0, 0), end_time=time(8, 0),
                        required_count=1, color="#409eff"),
        ShiftDefinition(room_id=room.id, name="中班", start_time=time(8, 0), end_time=time(16, 0),
                        required_count=1, color="#67c23a"),
        ShiftDefinition(room_id=room.id, name="晚班", start_time=time(16, 0), end_time=time(0, 0),
                        required_count=1, color="#e6a23c"),
    ]
    db.add_all(shifts)
    await db.flush()

    template = CycleTemplate(room_id=room.id, name="默认排班配方", created_by=director.id)
    db.add(template)
    await db.flush()
    v1 = CycleTemplateVersion(template_id=template.id, version_number=1, parent_version_id=None,
                              effective_from=date.today(), cycle_days=12, is_draft=False,
                              created_by=director.id)
    db.add(v1)
    await db.flush()
    template.current_version_id = v1.id
    # 早班 3 组循环: [李强], [王芳], [赵磊]
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[0].id,
                             sequence_index=0, person_index=0, person_id=ops[0].id))
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[0].id,
                             sequence_index=1, person_index=0, person_id=ops[1].id))
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[0].id,
                             sequence_index=2, person_index=0, person_id=ops[2].id))
    # 中班 4 组混合: [陈静], [李强], [王芳], [赵磊]
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[1].id,
                             sequence_index=0, person_index=0, person_id=ops[3].id))
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[1].id,
                             sequence_index=1, person_index=0, person_id=ops[0].id))
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[1].id,
                             sequence_index=2, person_index=0, person_id=ops[1].id))
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[1].id,
                             sequence_index=3, person_index=0, person_id=ops[2].id))
    # 晚班 3 组循环: [王芳], [赵磊], [李强]
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[2].id,
                             sequence_index=0, person_index=0, person_id=ops[1].id))
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[2].id,
                             sequence_index=1, person_index=0, person_id=ops[2].id))
    db.add(CycleTemplateSlot(version_id=v1.id, shift_def_id=shifts[2].id,
                             sequence_index=2, person_index=0, person_id=ops[0].id))
    await db.flush()

    today = date.today()
    await expand_roster(db, room.id, today, today + timedelta(days=90))

    return {
        "station_id": station.id, "room_id": room.id, "admin_id": admin.id,
        "accounts": [
            {"username": "admin", "password": "admin123", "role": "admin"},
            {"username": "director", "password": "123456", "role": "director"},
            {"username": "operator1", "password": "123456", "role": "operator"},
            {"username": "operator2", "password": "123456", "role": "operator"},
            {"username": "operator3", "password": "123456", "role": "operator"},
            {"username": "maintainer", "password": "123456", "role": "maintenance"},
        ],
    }
