from datetime import datetime
from xml.sax.saxutils import escape

from market.services import research_2330_schedule_status as status


def test_only_owned_enabled_daily_trigger_has_a_fixed_next_time(tmp_path, monkeypatch):
    project = tmp_path.resolve()
    root = escape(str(project))
    script = escape(str(project / "ops" / "v3-evening-2330.ps1"))
    xml = f"""<Task xmlns="{status.NS['task']}">
      <RegistrationInfo><Description>TWSE2330 19:55 integrated research {root}</Description></RegistrationInfo>
      <Settings><Enabled>true</Enabled></Settings>
      <Triggers><CalendarTrigger><StartBoundary>2026-11-28T19:55:00+08:00</StartBoundary>
        <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
      </CalendarTrigger><LogonTrigger /></Triggers>
      <Actions><Exec><Command>powershell.exe</Command><WorkingDirectory>{root}</WorkingDirectory>
        <Arguments>-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "{script}" -Action run</Arguments>
      </Exec></Actions>
    </Task>"""
    prior = datetime.fromisoformat("2026-11-29T19:54:59+08:00")
    boundary = datetime.fromisoformat("2026-11-29T19:55:00+08:00")
    monkeypatch.setattr(status, "_read_trigger", lambda path, _: status._parse_trigger(xml.encode(), path))
    assert status.read_fixed_schedule(project, as_of=prior) == {
        "status": "scheduled", "next_fixed_at": "2026-11-29T19:55:00+08:00",
    }
    assert status.read_fixed_schedule(project, as_of=boundary)["next_fixed_at"] == "2026-11-30T19:55:00+08:00"
    assert status.read_fixed_schedule(project / "other", as_of=prior) == {"status": "unavailable"}
    xml = xml.replace("<Enabled>true</Enabled>", "<Enabled>false</Enabled>")
    assert status.read_fixed_schedule(project, as_of=prior) == {"status": "disabled"}
