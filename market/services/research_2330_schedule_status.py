"""Read the owned local fixed evening trigger without starting scheduled work."""
from datetime import datetime, time, timedelta
from functools import lru_cache
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree

from market.services.research_total_return import TAIPEI


TASK = "TWStock-V3-2330-EveningIntegrated"
NS = {"task": "http://schemas.microsoft.com/windows/2004/02/mit/task"}


def _parse_trigger(document, project):
    root = ElementTree.fromstring(document)
    description = root.findtext("task:RegistrationInfo/task:Description", namespaces=NS)
    actions = root.findall("task:Actions/*", NS)
    calendars = root.findall("task:Triggers/task:CalendarTrigger", NS)
    if description != f"TWSE2330 19:55 integrated research {project}" or len(actions) != 1 or len(calendars) != 1:
        return None
    action, trigger = actions[0], calendars[0]
    arguments = ('-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy RemoteSigned -File "'
                 + str(project / "ops" / "v3-evening-2330.ps1") + '" -Action run')
    if (action.findtext("task:Command", namespaces=NS) != "powershell.exe"
            or action.findtext("task:WorkingDirectory", namespaces=NS) != str(project)
            or action.findtext("task:Arguments", namespaces=NS) != arguments
            or trigger.findtext("task:ScheduleByDay/task:DaysInterval", namespaces=NS) != "1"
            or trigger.find("task:EndBoundary", NS) is not None):
        return None
    enabled = all(value != "false" for value in (
        root.findtext("task:Settings/task:Enabled", default="true", namespaces=NS),
        trigger.findtext("task:Enabled", default="true", namespaces=NS),
    ))
    start = datetime.fromisoformat(trigger.findtext("task:StartBoundary", namespaces=NS))
    if start.utcoffset() != timedelta(hours=8) or start.time() != time(19, 55):
        return None
    return enabled, start


@lru_cache(maxsize=4)
def _read_trigger(project, minute_bucket):
    if os.name != "nt" or not os.environ.get("SystemRoot"):
        return None
    binary = Path(os.environ["SystemRoot"]) / "System32" / "schtasks.exe"
    try:
        result = subprocess.run([str(binary), "/Query", "/TN", TASK, "/XML"],
                                capture_output=True, timeout=1,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode == 0 and 0 < len(result.stdout) <= 16_384:
            # With redirected output schtasks may emit the Windows ANSI
            # code page while still declaring UTF-16 in the XML header.
            encoding = "utf-16" if result.stdout.startswith((b"\xff\xfe", b"\xfe\xff")) else "mbcs"
            return _parse_trigger(result.stdout.decode(encoding), project)
    except (OSError, ValueError, TypeError, ElementTree.ParseError, subprocess.SubprocessError):
        pass
    return None


def read_fixed_schedule(project, *, as_of):
    configured = _read_trigger(Path(project).resolve(), int(as_of.timestamp()) // 60)
    if configured is None:
        return {"status": "unavailable"}
    enabled, start = configured
    if not enabled:
        return {"status": "disabled"}
    local = as_of.astimezone(TAIPEI)
    next_at = max(start, datetime.combine(local.date(), start.time(), TAIPEI))
    if next_at <= local:
        next_at += timedelta(days=1)
    return {"status": "scheduled", "next_fixed_at": next_at.isoformat()}
