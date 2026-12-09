from datetime import date, time
from io import BytesIO
from uuid import uuid4

from openpyxl import load_workbook

from app.core.security import create_access_token
from app.models import DutyShift, Person, Room, ShiftDefinition, Station
from app.models.enums import Role


def _auth(pid, role, room_id):
    return {"Authorization": f"Bearer {create_access_token(pid, role.value, room_id)}"}


async def _seed(session):
    st = Station(name=f"台-{uuid4().hex[:8]}")
    session.add(st)
    await session.flush()
    room = Room(station_id=st.id, name="中波机房")
    session.add(room)
    await session.flush()
    director = Person(room_id=room.id, name="张建国", role=Role.director)
    maintainer = Person(room_id=room.id, name="陈静", role=Role.maintenance)
    op_a = Person(room_id=room.id, name="李强", role=Role.operator)
    op_b = Person(room_id=room.id, name="王芳", role=Role.operator)
    session.add_all([director, maintainer, op_a, op_b])
    await session.flush()
    early = ShiftDefinition(room_id=room.id, name="早班", start_time=time(0, 0), end_time=time(8, 0))
    mid = ShiftDefinition(room_id=room.id, name="中班", start_time=time(8, 0), end_time=time(16, 0))
    late = ShiftDefinition(room_id=room.id, name="晚班", start_time=time(16, 0), end_time=time(0, 0))
    session.add_all([early, mid, late])
    await session.flush()
    # 11月2日（周一）：原排班人李强，实际换给王芳
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 2), shift_def_id=early.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0),
                          original_person_id=op_a.id, actual_person_id=op_b.id))
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 2), shift_def_id=mid.id, slot_index=0,
                          shift_name="中班", start_time=time(8, 0), end_time=time(16, 0),
                          original_person_id=op_b.id, actual_person_id=op_b.id))
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 2), shift_def_id=late.id, slot_index=0,
                          shift_name="晚班", start_time=time(16, 0), end_time=time(0, 0),
                          original_person_id=op_b.id, actual_person_id=op_b.id))
    # 11月7日（周六）
    session.add(DutyShift(room_id=room.id, duty_date=date(2026, 11, 7), shift_def_id=early.id, slot_index=0,
                          shift_name="早班", start_time=time(0, 0), end_time=time(8, 0),
                          original_person_id=op_a.id, actual_person_id=op_a.id))
    await session.commit()
    return room, op_a


async def test_export_month_xlsx(client, session):
    room, op = await _seed(session)
    resp = await client.get("/api/v1/roster/export", params={"month": "2026-11"},
                            headers=_auth(op.id, Role.operator, room.id))
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "2026%E5%B9%B411%E6%9C%88" in resp.headers["content-disposition"]

    ws = load_workbook(BytesIO(resp.content)).active
    assert ws.title == "11月"
    assert ws["A1"].value == "2026年11月中波机房值班表"
    assert "A1:G1" in {str(r) for r in ws.merged_cells.ranges}
    assert ws["A2"].value == "日期"
    assert ws["B2"].value == "星期"
    assert ws["C2"].value == "早班\n00:00--08:00"
    assert ws["D2"].value == "中班\n08:00--16:00"
    assert ws["E2"].value == "晚班\n16:00--24:00"
    assert ws["F2"].value == "检修班"
    assert ws["G2"].value == "备注"
    assert ws.max_row == 32  # 标题 + 表头 + 30 天

    # 11月1日 周日
    assert ws.cell(3, 1).value == 1
    assert ws.cell(3, 2).value == "日"
    assert ws.cell(3, 3).value is None
    assert ws.cell(3, 6).value is None

    # 11月2日 周一：导出原排班人，而非实际值班人
    assert ws.cell(4, 1).value == 2
    assert ws.cell(4, 2).value == "一"
    assert ws.cell(4, 3).value == "李强"
    assert ws.cell(4, 6).value == "张建国 陈静"
    assert ws.cell(4, 7).value is None

    # 11月7日 周六：检修班留空
    assert ws.cell(9, 2).value == "六"
    assert ws.cell(9, 6).value is None


async def test_export_invalid_month(client, session):
    room, op = await _seed(session)
    resp = await client.get("/api/v1/roster/export", params={"month": "2026/11"},
                            headers=_auth(op.id, Role.operator, room.id))
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "bad_month"


async def test_export_empty_month_falls_back_to_shift_defs(client, session):
    room, op = await _seed(session)
    resp = await client.get("/api/v1/roster/export", params={"month": "2025-01"},
                            headers=_auth(op.id, Role.operator, room.id))
    assert resp.status_code == 200
    ws = load_workbook(BytesIO(resp.content)).active
    assert ws["C2"].value == "早班\n00:00--08:00"
    assert ws["D2"].value == "中班\n08:00--16:00"
    assert ws["E2"].value == "晚班\n16:00--24:00"
    assert ws.max_row == 33  # 2025-01 共 31 天
