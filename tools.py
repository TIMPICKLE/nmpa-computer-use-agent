# ============================================================
# Computer Use Tool Definitions
# These are exposed as function-calling tools so the model can
# return structured actions (click, type, scroll, etc.)
# ============================================================

COMPUTER_USE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "click",
            "description": "Click the mouse at the given screen coordinates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate (pixels from left)"},
                    "y": {"type": "integer", "description": "Y coordinate (pixels from top)"},
                    "button": {"type": "string", "enum": ["left", "right"], "description": "Mouse button", "default": "left"},
                },
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "double_click",
            "description": "Double-click at the given screen coordinates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                },
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "type_text",
            "description": "Type text string at the current cursor position. Use for entering search queries, form fields, URLs, etc. Supports Chinese and other Unicode text.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Text to type"},
                },
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "key_press",
            "description": "Press a key or key combination. Use + to combine keys. Examples: 'enter', 'ctrl+l', 'alt+tab', 'escape', 'backspace', 'space', 'f5', 'ctrl+a', 'ctrl+c', 'ctrl+v'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "keys": {"type": "string", "description": "Key or key combo, e.g. 'enter', 'ctrl+l', 'alt+f4'"},
                },
                "required": ["keys"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scroll",
            "description": "Scroll the mouse wheel at given coordinates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate (default center)"},
                    "y": {"type": "integer", "description": "Y coordinate (default center)"},
                    "direction": {"type": "string", "enum": ["up", "down"], "description": "Scroll direction"},
                    "amount": {"type": "integer", "description": "Number of scroll clicks (default 3)", "default": 3},
                },
                "required": ["direction"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "drag",
            "description": "Drag mouse from one point to another (hold left button).",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_x": {"type": "integer", "description": "Start X"},
                    "start_y": {"type": "integer", "description": "Start Y"},
                    "end_x": {"type": "integer", "description": "End X"},
                    "end_y": {"type": "integer", "description": "End Y"},
                },
                "required": ["start_x", "start_y", "end_x", "end_y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_mouse",
            "description": "Move the mouse to coordinates without clicking. Useful for hovering over elements.",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "X coordinate"},
                    "y": {"type": "integer", "description": "Y coordinate"},
                },
                "required": ["x", "y"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wait",
            "description": "Wait for a specified number of seconds. Use when a page is loading or an animation is playing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "seconds": {"type": "number", "description": "Seconds to wait", "default": 2.0},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "done",
            "description": "Signal that the task is complete. Include a summary of what was accomplished and any data extracted as a JSON string.",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "Summary of task completion"},
                    "data": {"type": "string", "description": "Extracted data as JSON string or structured text"},
                },
                "required": ["summary"],
            },
        },
    },
]


def get_tools():
    return COMPUTER_USE_TOOLS


def get_tool_names():
    return [t["function"]["name"] for t in COMPUTER_USE_TOOLS]