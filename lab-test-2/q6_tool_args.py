"""Q6: check tool arguments against the tool's schema (Labs 12a and 12b).

Aider: ALLOWED for this question.

An MCP tool advertises an inputSchema. A host or server must not trust
the model's arguments: here you check them against a small subset of
JSON Schema, and wrap the tool call as an MCP tools/call result.

Part A (graded): implement check_arguments and call_tool. Hidden tests
use their own schemas and tools, and check more cases than the examples.

Part B (not graded, but required -- spend exactly 1 of your 5 live
calls here): run this file. It offers TOOLS to the model and runs the
tool call it picks through your call_tool.

Keep any code you use to try things out inside the `if __name__ == "__main__":` block at the bottom.
"""
import json

from live_client import get_client

TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool,
         "array": list, "object": dict}

TICKETS = {23: {"status": "unresolved", "age_days": 8}, 42: {"status": "unresolved", "age_days": 5}}

TOOLS = {
    "check_ticket_status": {
        "description": "Status and age in days of one ticket.",
        "inputSchema": {"type": "object",
                        "properties": {"ticket_id": {"type": "integer", "minimum": 1}},
                        "required": ["ticket_id"], "additionalProperties": False},
        "fn": lambda ticket_id: TICKETS[ticket_id],
    },
    "search_tickets": {
        "description": "Ids of tickets with the given status.",
        "inputSchema": {"type": "object",
                        "properties": {"status": {"type": "string",
                                                  "enum": ["resolved", "unresolved"]}},
                        "required": ["status"], "additionalProperties": False},
        "fn": lambda status: sorted(t for t, v in TICKETS.items() if v["status"] == status),
    },
}


def check_arguments(schema, arguments):
    """Return a list of error strings; [] means `arguments` is valid.

    `schema` is {"type": "object", "properties": {name: rules},
    "required": [names] (optional), "additionalProperties": bool (optional,
    default True)}. rules may hold "type" (a key of TYPES), "enum" (list),
    "minimum", "maximum" (numbers) and "maxLength" (int, for strings).

    - If `arguments` is not a dict, return exactly ["arguments must be an object"].
    - First, for each name in "required", in that order, missing from
      arguments: "missing required argument: <name>".
    - Then, for each key of arguments in sorted order, at most ONE error,
      the first that applies in this order:
        * key not in properties and additionalProperties is False:
          "unexpected argument: <key>" (a key not in properties is otherwise
          not checked at all);
        * "type" given and the value is not of that type:
          "argument <key> must be <type>". A bool is NOT an integer or a
          number here; an int IS a number;
        * "enum" given and the value is not in it:
          "argument <key> must be one of <enum>" (the list as Python prints it);
        * "minimum" given and value < minimum: "argument <key> must be >= <minimum>";
        * "maximum" given and value > maximum: "argument <key> must be <= <maximum>";
        * "maxLength" given and len(value) > maxLength:
          "argument <key> is longer than <maxLength>".

    Example: check_arguments(TOOLS["check_ticket_status"]["inputSchema"],
                             {"ticket_id": True, "x": 1})
      -> ["argument ticket_id must be integer", "unexpected argument: x"]
    """
    errors = []

    if not isinstance(arguments, dict):
        return ["arguments must be an object"]

    required = schema.get("required", [])
    for name in required:
        if name not in arguments:
            errors.append(f"missing required argument: {name}")

    for key in sorted(arguments.keys()):
        value = arguments[key]
        rules = schema["properties"].get(key, {})

        if key not in schema["properties"] and not schema.get("additionalProperties", True):
            errors.append(f"unexpected argument: {key}")
            continue

        if "type" in rules:
            type_ = rules["type"]
            if not isinstance(value, TYPES[type_]):
                errors.append(f"argument {key} must be {type_.__name__}")
                continue

        if "enum" in rules and value not in rules["enum"]:
            errors.append(f"argument {key} must be one of {rules['enum']}")
            continue

        if "minimum" in rules and value < rules["minimum"]:
            errors.append(f"argument {key} must be >= {rules['minimum']}")
            continue

        if "maximum" in rules and value > rules["maximum"]:
            errors.append(f"argument {key} must be <= {rules['maximum']}")
            continue

        if "maxLength" in rules and len(value) > rules["maxLength"]:
            errors.append(f"argument {key} is longer than {rules['maxLength']}")
            continue

    return errors


def call_tool(name, arguments, tools=TOOLS):
    """Run one tool call and return an MCP tools/call result:
        {"content": [{"type": "text", "text": <text>}], "isError": <bool>}

    - Unknown name: isError True, text "unknown tool: <name>".
    - check_arguments gives errors: isError True, text = the errors joined
      with "; ". The tool's fn is NOT called.
    - Otherwise call tools[name]["fn"](**arguments): isError False, text =
      json.dumps(the value it returned).
    - If fn raises: isError True, text = "tool failed: " + str(the exception).
    Never raise.
    """
    if name not in tools:
        return {"content": [{"type": "text", "text": f"unknown tool: {name}"}], "isError": True}

    errors = check_arguments(tools[name]["inputSchema"], arguments)
    if errors:
        return {"content": [{"type": "text", "text": "; ".join(errors)}], "isError": True}

    try:
        result = tools[name]["fn"](**arguments)
        return {"content": [{"type": "text", "text": json.dumps(result)}], "isError": False}
    except Exception as e:
        return {"content": [{"type": "text", "text": f"tool failed: {str(e)}"}], "isError": True}


def tools_for_model(tools):
    """Given, finished: TOOLS -> OpenAI tools."""
    return [{"type": "function", "function": {"name": n, "description": t["description"],
                                              "parameters": t["inputSchema"]}}
            for n, t in tools.items()]


if __name__ == "__main__":
    print(check_arguments(TOOLS["check_ticket_status"]["inputSchema"], {"ticket_id": True, "x": 1}))
    reply = get_client().chat.completions.create(
        model="main", temperature=0, tools=tools_for_model(TOOLS),
        messages=[{"role": "user", "content": "Which tickets are unresolved?"}])
    for tc in reply.choices[0].message.tool_calls or []:
        print(tc.function.name, tc.function.arguments)
        print(call_tool(tc.function.name, json.loads(tc.function.arguments)))
