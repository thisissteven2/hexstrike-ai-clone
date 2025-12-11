# HexStrike MCP Integration

## Overview

`hexstrike_cli_mcp.py` is the proper implementation of the HexStrike CLI that communicates with the MCP server via JSON-RPC 2.0 protocol over stdio, exactly like VS Code Copilot.

## Architecture

### Traditional (Old) Approach
```
hexstrike_cli.py (direct implementations)
  ├── http_framework_test_direct()
  ├── analyze_target_intelligence_direct()
  └── nmap_scan_direct()
```

❌ Problem: Tools implemented twice - once in CLI, once in MCP server

### MCP Integration (New) Approach
```
hexstrike_cli_mcp.py
  ↓ (JSON-RPC 2.0 via stdio)
hexstrike_mcp.py (single implementation)
  ├── mcp_hexstrike_nmap_advanced_scan
  ├── mcp_hexstrike_http_framework_test
  ├── mcp_hexstrike_nuclei_scan
  ├── mcp_hexstrike_httpx_probe
  └── ... 100+ more tools
```

✅ Benefits:
- Single source of truth for tool implementations
- CLI acts as orchestrator (like VS Code Copilot)
- Can swap implementations without changing CLI
- Proper MCP protocol adherence
- Scalable to multiple clients

## How It Works

### 1. Server Startup
```python
MCPServerClient.start_server()
```
Spawns `hexstrike_mcp.py --server stdio` as subprocess with:
- stdin pipe for JSON-RPC requests
- stdout pipe for JSON-RPC responses

### 2. Tool Discovery
```python
MCPServerClient.discover_tools()
```
Sends JSON-RPC request:
```json
{
  "jsonrpc": "2.0",
  "method": "tools/list",
  "id": 1
}
```

Gets response with all available tools and descriptions.

### 3. Gemini AI Selection
```python
call_gemini_with_user_prompt(user_request, available_tools)
```
- Passes list of available tools to Gemini
- Gemini analyzes user request and selects appropriate tools
- Returns tool names and parameters

### 4. Tool Execution
```python
MCPServerClient.call_tool(tool_name, params)
```
Sends JSON-RPC request:
```json
{
  "jsonrpc": "2.0",
  "method": "tools/call",
  "params": {
    "name": "mcp_hexstrike_nmap_advanced_scan",
    "arguments": {"target": "example.com"}
  },
  "id": 2
}
```

## Usage

### Quick Assessment
```bash
python hexstrike_cli_mcp.py
# Select option 1
# Enter target domain
```

### Custom Security Request with Gemini AI
```bash
python hexstrike_cli_mcp.py
# Select option 2
# Describe what you want (e.g., "perform an nmap scan on example.com")
# Type 'done' when finished
# Confirm execution
```

Gemini will:
1. Analyze your request
2. Select appropriate tools from available options
3. Determine target and parameters
4. Return execution plan

You confirm, and CLI executes the tools via MCP server.

## JSON-RPC 2.0 Protocol

All communication uses JSON-RPC 2.0 specification:

### Request Format
```json
{
  "jsonrpc": "2.0",
  "method": "method_name",
  "params": {...},
  "id": 1
}
```

### Response Format (Success)
```json
{
  "jsonrpc": "2.0",
  "result": {...},
  "id": 1
}
```

### Response Format (Error)
```json
{
  "jsonrpc": "2.0",
  "error": {
    "code": -32600,
    "message": "Invalid Request"
  },
  "id": 1
}
```

## Adding New Tools

1. Implement tool in `hexstrike_mcp.py`
2. Register it in the FastMCP framework
3. CLI automatically discovers it via `tools/list`
4. Gemini can now select it for assessments

No CLI changes needed!

## Debugging

### Enable server debug output
Check `hexstrike_mcp.py` stderr:
```bash
python hexstrike_cli_mcp.py 2>&1 | grep -E "\[MCP\]|ERROR"
```

### Manual MCP communication
```python
client = MCPServerClient()
client.start_server()

# Get tools
tools = client.discover_tools()
print(tools)

# Call a tool
result = client.call_tool("mcp_hexstrike_http_framework_test", {
    "url": "https://example.com",
    "method": "GET"
})
print(result)

client.stop_server()
```

## Future Enhancements

- [ ] Persistent server across multiple CLI invocations
- [ ] Tool result caching
- [ ] Multi-target batch execution
- [ ] Report generation and export
- [ ] Integration with VS Code extension
