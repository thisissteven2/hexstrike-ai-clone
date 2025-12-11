#!/usr/bin/env python3
import json
import subprocess
import asyncio
import sys
import os

# ============================================================
#  1. AUTO-DETECT MCP CLIENT CLASS (SDK VERSION AGNOSTIC)
# ============================================================
def load_mcp_client_class():
    """
    Detect which MCP stdio client class exists in the installed SDK.
    Tries all known names across all MCP releases.
    """
    candidates = [
        ("mcp.client.stdio", "StdioClient"),
        ("mcp.client.stdio.stdio_client", "StdioClient"),
        ("mcp.client.stdio.stdio_client", "Client"),
        ("mcp.client.stdio.stdio_client", "MCPStdioClient"),
    ]

    for module, name in candidates:
        try:
            mod = __import__(module, fromlist=[name])
            cls = getattr(mod, name)
            print(f"[MCP] Loaded client class: {module}.{name}")
            return cls
        except Exception:
            continue

    raise Exception("❌ Cannot find any valid MCP stdio client class in your environment.")

StdioClient = load_mcp_client_class()

# ============================================================
#  2. GEMINI CLIENT
# ============================================================
import google.generativeai as genai
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

gemini = genai.GenerativeModel("gemini-1.5-flash")

# ============================================================
#  3. AGENT LOGIC
# ============================================================
async def run_agent():

    print("\n🚀 Starting MCP Agent for HexStrike")
    print("🔌 Connecting to MCP server...\n")

    # START HEXSTRIKE MCP PROCESS AS STDIO SERVER
    process = await asyncio.create_subprocess_exec(
        "python",
        "hexstrike_mcp.py",
        "--server", "http://127.0.0.1:8888",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE
    )

    client = StdioClient(process.stdout, process.stdin)
    await client.start()

    print("✅ Connected to HexStrike MCP server.\n")

    # ===================================================
    # STEP 1: LIST ALL AVAILABLE TOOLS
    # ===================================================
    tools_response = await client.list_tools()
    tools = tools_response.get("tools", [])
    print(f"🛠️  Retrieved {len(tools)} tools from MCP server.")

    # Build Gemini-readable schema
    tool_schema = []
    for t in tools:
        tool_schema.append({
            "name": t["name"],
            "description": t.get("description", ""),
            "inputSchema": t.get("inputSchema", {}),
        })

    print("🧠 Tool schema prepared.\n")

    # ===================================================
    # MAIN LOOP
    # ===================================================
    while True:
        user_prompt = input("\n💬 Enter your pentest request: ")

        # Ask Gemini to plan steps
        system_prompt = f"""
You are an AI cybersecurity agent.

You have access to these MCP tools (JSON):
{json.dumps(tool_schema, indent=2)}

User request: "{user_prompt}"

Your job:
1. Determine which tools must be executed.
2. Provide arguments for each tool.
3. Return structured JSON:

{{
   "steps": [
       {{
          "tool": "tool_name",
          "arguments": {{ ... }}
       }}
   ]
}}
"""

        try:
            gemini_response = gemini.generate_content(system_prompt)
            print("\n🤖 Gemini plan:\n")
            print(gemini_response.text)

            print("\n❓ Run these steps? (y/n)")
            if input("> ").lower() != "y":
                continue

            plan = json.loads(gemini_response.text)
            steps = plan["steps"]

        except Exception as e:
            print(f"❌ Gemini error: {e}")
            continue

        # ===================================================
        # EXECUTE TOOLS
        # ===================================================
        for step in steps:
            tool = step["tool"]
            args = step["arguments"]

            print(f"\n▶️ Running Tool: {tool}")
            print(f"   Args: {args}")

            try:
                result = await client.call_tool(tool, args)
                print("\n📌 RESULT:\n")
                print(json.dumps(result, indent=2))

            except Exception as e:
                print(f"❌ Tool execution error: {e}")

# ============================================================
#  RUN THE AGENT
# ============================================================
if __name__ == "__main__":
    asyncio.run(run_agent())
