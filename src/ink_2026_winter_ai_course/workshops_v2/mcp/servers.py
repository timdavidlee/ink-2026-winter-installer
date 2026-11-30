"""Run the two vendor servers on fixed ports, so you can call them with curl.

    uv run lab mcp servers.py     # Sauda CRM on port 8001, Tabys Intel on port 8002; Ctrl+C stops

You don't need this to run the lab: before each measurement the plumbing starts its own copies
on free ports. In a real company these servers would be at the vendors' own URLs.
"""

import time

from ink_2026_winter_ai_course.workshops_v2.mcp._plumbing import serving
from ink_2026_winter_ai_course.workshops_v2.mcp.crm import VENDOR as CRM_VENDOR
from ink_2026_winter_ai_course.workshops_v2.mcp.crm import build_crm_server
from ink_2026_winter_ai_course.workshops_v2.mcp.intel import VENDOR as INTEL_VENDOR
from ink_2026_winter_ai_course.workshops_v2.mcp.intel import build_intel_server

if __name__ == "__main__":
    with serving(build_crm_server(), 8001) as crm, serving(build_intel_server(), 8002) as intel:
        print(f"{CRM_VENDOR}: {crm} (25 tools)")
        print(f"{INTEL_VENDOR}: {intel} (2 tools)")
        print("Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
