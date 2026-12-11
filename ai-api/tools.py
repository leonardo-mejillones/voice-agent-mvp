import inspect
import json
from datetime import datetime

from core_api_client import get_daily_sales

MAX_TOOL_RESULT_CHARS = 2000

TOOLS_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Returns the current date and time. No arguments.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_daily_sales_report",
            "description": (
                "Queries the daily sales report in the system. Use only for a specific day. "
                "Convert natural-language dates to ISO YYYY-MM-DD. Example: August 22, 2026 -> 2026-08-22. "
                "Do not accept URLs, base URLs, headers, SQL, or extra arguments."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {
                        "type": "string",
                        "description": "Report date in real ISO calendar format YYYY-MM-DD. Example: 2026-08-22",
                        "pattern": r"^\d{4}-\d{2}-\d{2}$",
                        "minLength": 10,
                        "maxLength": 10,
                    },
                },
                "required": ["date"],
                "additionalProperties": False,
            },
        },
    },
]


def get_current_time() -> str:
    return datetime.now().isoformat(timespec="seconds")


async def get_daily_sales_report(date: str) -> str:
    return await get_daily_sales(date)


TOOL_REGISTRY = {
    "get_current_time": get_current_time,
    "get_daily_sales_report": get_daily_sales_report,
}


async def execute_tool(name: str, arguments: str) -> str:
    fn = TOOL_REGISTRY.get(name)
    if not fn:
        return "Error: tool does not exist."
    try:
        if len(arguments or "") > 2048:
            return "Error executing tool."
        args = json.loads(arguments) if arguments else {}
        if not isinstance(args, dict):
            return "Error executing tool."
        result = fn(**args)
        if inspect.isawaitable(result):
            result = await result
        return str(result)[:MAX_TOOL_RESULT_CHARS]
    except Exception:
        # Do not leak internals, paths, DB details, secrets, or provider payloads.
        return "Error executing tool."
