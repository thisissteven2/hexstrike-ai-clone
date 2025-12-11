#!/usr/bin/env python3
"""
HexStrike Security Assessment CLI with Dynamic MCP Server Integration

Communicates with hexstrike_mcp.py server to discover and execute available tools.
Gemini AI intelligently selects tools based on user requests.
"""

import argparse
import json
import subprocess
import sys
import os
import requests
import time
import threading
import queue
from typing import Optional, Dict, List, Any

try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False

GEMINI_API_KEY = os.getenv("GOOGLE_API_KEY", "AIzaSyAuNNbbONGQzxI1m5yI1zL9GZdSc9ugI8c")
HEXSTRIKE_SERVER = "http://localhost:8888"

class MCPServerClient:
    """HexStrike MCP Server client - dynamically discovers and communicates with server via MCP protocol"""

    def __init__(self, mcp_script_path: str = "hexstrike_mcp.py", server_url: str = "http://localhost:8888"):
        self.mcp_script = mcp_script_path
        self.server_url = server_url
        self.process: Optional[subprocess.Popen] = None
        self.available_tools: List[Dict[str, str]] = []
        self.request_id = 1

        self._stdout_queue: queue.Queue = queue.Queue()
        self._reader_thread: Optional[threading.Thread] = None
        self._stop_reader: threading.Event = threading.Event()

    def _stdout_reader(self):
        """Continuously read lines from subprocess stdout and put them into a queue"""
        try:
            while not self._stop_reader.is_set() and self.is_server_running():
                line = self.process.stdout.readline()
                if line:
                    self._stdout_queue.put(line)
                else:
                    # EOF reached or process exited
                    break
        except Exception as e:
            print(f"[DEBUG] MCP stdout reader error: {e}", file=sys.stderr)

    def start_server(self) -> bool:
        """Start hexstrike_mcp.py as MCP stdio subprocess"""
        try:
            self.process = subprocess.Popen(
                [sys.executable, self.mcp_script, "--server", self.server_url],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1
            )
            print("[MCP] Server process started (stdio mode)")
            time.sleep(1)  # Give server time to initialize

            # Start stdout reader thread
            self._stop_reader.clear()
            self._reader_thread = threading.Thread(target=self._stdout_reader, daemon=True)
            self._reader_thread.start()

            return True
        except Exception as e:
            print(f"[ERROR] Failed to start MCP server: {e}")
            return False

    def stop_server(self):
        """Stop the MCP server and reader thread"""
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
                print("[MCP] Server stopped")
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
        # Signal reader thread to stop and join
        self._stop_reader.set()
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=2)

    def is_server_running(self) -> bool:
        """Check if MCP server process is running"""
        if not self.process:
            return False
        return self.process.poll() is None

    def _read_response(self, timeout=10) -> Optional[str]:
        """Read one line from the MCP stdout queue with timeout"""
        try:
            line = self._stdout_queue.get(timeout=timeout)
            return line
        except queue.Empty:
            return None

    def _send_mcp_request(self, method: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """Send JSON-RPC 2.0 request to MCP server via stdio and wait for response"""
        if not self.process or not self.is_server_running():
            return {"error": "Server not running"}

        try:
            request = {
                "jsonrpc": "2.0",
                "id": self.request_id,
                "method": method
            }

            # Only include params if they exist and are not empty
            if params:
                request["params"] = params

            self.request_id += 1

            request_str = json.dumps(request)
            print(f"[DEBUG] Sending MCP request: {request_str}", file=sys.stderr)
            self.process.stdin.write(request_str + "\n")
            self.process.stdin.flush()

            response_str = self._read_response(timeout=10)
            if response_str is None:
                return {"error": "No response from server (timeout)"}

            print(f"[DEBUG] Got MCP response: {response_str.strip()}", file=sys.stderr)
            try:
                return json.loads(response_str)
            except json.JSONDecodeError as e:
                return {"error": f"Invalid JSON response: {e}"}
        except Exception as e:
            print(f"[DEBUG] MCP request error: {e}", file=sys.stderr)
            return {"error": str(e)}

    def discover_tools(self) -> List[Dict[str, str]]:
        """Dynamically discover available tools from MCP Server via tools/list"""
        try:
            # Pass empty params dictionary explicitly
            response = self._send_mcp_request("tools/list", params={})

            if "error" in response and isinstance(response.get("error"), dict):
                error_data = response["error"]
                print(f"[WARNING] MCP Error {error_data.get('code')}: {error_data.get('message')}")
                print("[INFO] Using fallback tool list...")
                self.available_tools = self._get_fallback_tools()
            elif "error" in response:
                print(f"[WARNING] Tool discovery failed: {response.get('error')}")
                print("[INFO] Using fallback tool list...")
                self.available_tools = self._get_fallback_tools()
            elif "result" in response:
                result = response.get("result", {})
                if isinstance(result, dict) and "tools" in result:
                    tools = result.get("tools", [])
                elif isinstance(result, list):
                    tools = result
                else:
                    tools = []

                self.available_tools = tools
                print(f"[MCP] Discovered {len(tools)} tools dynamically from server")
            else:
                print(f"[WARNING] Unexpected response format: {response}")
                self.available_tools = self._get_fallback_tools()

            return self.available_tools
        except Exception as e:
            print(f"[ERROR] Discovery failed: {e}, using fallback...")
            self.available_tools = self._get_fallback_tools()
            return self.available_tools

    def _get_fallback_tools(self) -> List[Dict[str, str]]:
        """Fallback tools list - registered in hexstrike_mcp.py via @mcp.tool() decorators"""
        return [
            {"name": "nmap_scan", "description": "Execute enhanced Nmap scan with service detection"},
            {"name": "gobuster_scan", "description": "Execute Gobuster for directory, DNS, or vhost enumeration"},
            {"name": "http_framework_test", "description": "HTTP security headers and framework detection"},
            {"name": "nuclei_scan", "description": "Template-based vulnerability scanning"},
            {"name": "nikto_scan", "description": "Web server vulnerability scanning"},
            {"name": "analyze_target_intelligence", "description": "Target profiling and risk assessment"},
            {"name": "hexstrike_burpsuite_alternative", "description": "Comprehensive web application security testing"},
            {"name": "hexstrike_masscan", "description": "High-speed Internet-scale port scanning"},
            {"name": "hexstrike_feroxbuster", "description": "Recursive content discovery"},
            {"name": "metasploit_module_search", "description": "Search Metasploit exploit modules"},
            {"name": "cve_search", "description": "Search CVE database"},
            {"name": "subdomain_enumeration", "description": "Comprehensive subdomain discovery"},
        ]

    def get_tool_names(self) -> List[str]:
        """Get list of available tool names"""
        return [tool.get("name") for tool in self.available_tools if tool.get("name")]

    def get_tool_descriptions(self) -> Dict[str, str]:
        """Get mapping of tool names to descriptions"""
        return {tool.get("name"): tool.get("description", "")
                for tool in self.available_tools if tool.get("name")}

    def call_tool(self, tool_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool via MCP server using tools/call RPC"""
        try:
            response = self._send_mcp_request("tools/call", {
                "name": tool_name,
                "arguments": params
            })

            if "error" in response:
                return {
                    "success": False,
                    "error": response.get("error")
                }
            elif "result" in response:
                return {
                    "success": True,
                    "tool": tool_name,
                    "result": response["result"]
                }
            else:
                return {
                    "success": False,
                    "error": "Unexpected response format"
                }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }


def call_gemini_with_user_prompt(user_prompt: str, available_tools: List[str], tool_descriptions: Dict[str, str]) -> dict:
    """Call Gemini with available tools from MCP server"""
    if not GEMINI_AVAILABLE or not GEMINI_API_KEY:
        return {
            "success": False,
            "error": "Gemini not available. Install: pip install google-generativeai"
        }
    
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel("gemini-2.5-flash")
        
        # Build tools description
        tools_list = "\n".join([f"- {tool}: {tool_descriptions.get(tool, 'N/A')}" 
                               for tool in available_tools])
        
        prompt = f"""You are a penetration testing expert and security tool orchestrator.

Available HexStrike tools:
{tools_list}

User request: {user_prompt}

Analyze the user request and determine which HexStrike tools should be used to fulfill it.
Select only tools that are available in the list above.

Respond in JSON format:
{{
    "selected_tools": ["tool1", "tool2"],
    "execution_plan": "step-by-step plan",
    "reasoning": "why these tools are selected",
    "target": "inferred target (IP, domain, URL, or 'unknown')",
    "tool_parameters": {{"tool1": {{"target": "value", "param": "value"}}}},
    "risk_level": "low|medium|high|critical"
}}
Only respond with valid JSON."""

        response = model.generate_content(prompt)
        
        try:
            result = json.loads(response.text)
            result["success"] = True
            return result
        except json.JSONDecodeError:
            text = response.text.strip()
            # Try to extract JSON from markdown code blocks
            if "```" in text:
                parts = text.split("```")
                for part in parts:
                    if part.startswith("json"):
                        text = part[4:]
                    try:
                        result = json.loads(text.strip())
                        result["success"] = True
                        return result
                    except:
                        continue
            
            result = json.loads(text)
            result["success"] = True
            return result
            
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


def main():
    parser = argparse.ArgumentParser(description="HexStrike Security Assessment CLI")
    parser.add_argument("--target", type=str, default="example.com", help="Default assessment target")
    args = parser.parse_args()

    print("="*60)
    print("HexStrike Security Assessment CLI")
    print("="*60)
    print()
    
    # Initialize MCP server client
    mcp_client = MCPServerClient()
    
    print("[INIT] Starting MCP server...")
    if not mcp_client.start_server():
        print("[ERROR] Failed to start MCP server")
        return
    
    # Wait for server process to be ready
    time.sleep(2)
    if not mcp_client.is_server_running():
        print("[ERROR] Server process exited unexpectedly")
        return
    
    print("[INIT] Loading available tools...")
    tools = mcp_client.discover_tools()
    tool_names = mcp_client.get_tool_names()
    tool_descriptions = mcp_client.get_tool_descriptions()
    
    print("\nAvailable Tools:")
    for tool in tools[:5]:
        print(f"  - {tool.get('name', 'unknown')}: {tool.get('description', 'N/A')[:50]}...")
    if len(tools) > 5:
        print(f"  ... and {len(tools)-5} more")
    print()
    
    print("Options:")
    print("  1) Quick assessment (HTTP test)")
    print("  2) Custom request (Gemini AI)")
    print("  q) Exit")
    print()

    try:
        while True:
            sys.stdout.flush()
            try:
                choice = input("\nSelect operation (1/2/q): ").strip()
            except EOFError:
                break
            
            if not choice:
                print("Invalid option. Try 1, 2, or q.")
                continue
            
            if choice == "1":
                sys.stdout.flush()
                try:
                    tgt = input(f"Target (default {args.target}): ").strip() or args.target
                except EOFError:
                    break
                
                if not tgt:
                    continue
                
                print()
                print("[EXEC] Testing HTTP security headers...")
                result = mcp_client.call_tool("http_framework_test", {
                    "url": f"https://{tgt}" if not tgt.startswith("http") else tgt,
                    "method": "GET"
                })
                
                if result.get("success"):
                    print("[SUCCESS] Assessment completed")
                    result_data = result.get("result", {})
                    if isinstance(result_data, dict):
                        for k, v in list(result_data.items())[:3]:
                            print(f"  {k}: {str(v)[:100]}")
                else:
                    print(f"[ERROR] {result.get('error', 'Unknown error')}")
                print()
                
            elif choice == "2":
                print("\n" + "="*60)
                print("Custom Security Assessment")
                print("="*60)
                print("Describe what you want to test or analyze.")
                print("Type 'done' on a new line when finished.")
                print()
                
                lines = []
                while True:
                    sys.stdout.flush()
                    try:
                        line = input("> ").strip()
                    except EOFError:
                        break
                    
                    if line.lower() == 'done':
                        break
                    if line:
                        lines.append(line)
                
                user_request = "\n".join(lines).strip()
                if not user_request:
                    print("Empty request, skipping...")
                    continue
                
                print(f"\n[GEMINI] Analyzing request...")
                sys.stdout.flush()
                gemini_result = call_gemini_with_user_prompt(user_request, tool_names, tool_descriptions)
                
                if not gemini_result.get("success"):
                    print(f"[ERROR] Analysis failed: {gemini_result.get('error')}")
                    continue
                
                print(f"\n" + "="*60)
                print("Analysis Results")
                print("="*60)
                target_result = str(gemini_result.get('target', 'unknown')).strip()
                print(f"Target: {target_result}")
                risk = str(gemini_result.get('risk_level', 'unknown')).strip()
                print(f"Risk Level: {risk}")
                selected = gemini_result.get('selected_tools', [])
                if isinstance(selected, str):
                    selected = [selected]
                print(f"Tools Selected: {', '.join(selected)}")
                plan = str(gemini_result.get('execution_plan', 'N/A')).strip()
                if len(plan) > 200:
                    print(f"\nPlan: {plan[:200]}...")
                else:
                    print(f"\nPlan: {plan}")
                print("="*60)
                sys.stdout.flush()
                
                target = str(gemini_result.get('target', 'unknown')).strip()
                if target == 'unknown':
                    print("\nCould not determine target. Provide more details.")
                    continue
                
                sys.stdout.flush()
                try:
                    confirm = input(f"\nProceed with {target}? (yes/no): ").strip().lower()
                except EOFError:
                    break
                
                if confirm not in ['yes', 'y']:
                    print("Assessment cancelled.")
                    continue
                
                print(f"\n[EXEC] Running assessment...\n")
                
                # Execute tools
                selected_tools = gemini_result.get('selected_tools', [])
                tool_params = gemini_result.get('tool_parameters', {})
                
                for tool_name in selected_tools:
                    if tool_name not in tool_names:
                        print(f"[SKIP] Tool '{tool_name}' not available")
                        continue
                    
                    params = tool_params.get(tool_name, {})
                    
                    # Ensure target is set
                    if "target" not in params and "url" not in params:
                        params["target"] = target
                    
                    # Add tool-specific defaults
                    if tool_name == "nmap_scan":
                        params.setdefault("scan_type", "-sV")
                        params.setdefault("ports", "")
                        params.setdefault("additional_args", "")
                    elif tool_name == "gobuster_scan":
                        if "url" not in params and "target" in params:
                            params["url"] = params.pop("target")
                        params.setdefault("mode", "dir")
                        params.setdefault("wordlist", "/usr/share/wordlists/dirb/common.txt")
                    
                    print(f"[TOOL] Running {tool_name}...")
                    result = mcp_client.call_tool(tool_name, params)
                    
                    if result.get("success"):
                        print(f"  [OK] Completed")
                        result_data = result.get("result", {})
                        if isinstance(result_data, dict):
                            for k, v in list(result_data.items())[:2]:
                                if k not in ["raw_output", "full_output"]:
                                    print(f"    {k}: {str(v)[:80]}")
                    else:
                        print(f"  [ERROR] {result.get('error', 'Unknown error')}")
                
                print("\n" + "="*60)
                print("Assessment Complete")
                print("="*60 + "\n")
                
            elif choice.lower() == "q":
                break
            else:
                if choice:
                    print("Invalid option. Try 1, 2, or q.")
    finally:
        mcp_client.stop_server()


if __name__ == "__main__":
    main()

