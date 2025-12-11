import subprocess
import json
import threading
import queue
import time

def start_mcp_server():
    proc = subprocess.Popen(
        ["python", "hexstrike_mcp.py", "--server", "http://127.0.0.1:8888"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    return proc

def read_stdout(q, proc):
    while True:
        line = proc.stdout.readline()
        if line == "":
            break
        q.put(line)

def send_mcp_request(proc, q, method, params=None):
    if params is None:
        params = {}
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": method,
        "params": params,
    }
    proc.stdin.write(json.dumps(request) + "\n")
    proc.stdin.flush()

    # Wait for response line(s)
    start_time = time.time()
    buffer = ""
    while time.time() - start_time < 10:
        try:
            line = q.get(timeout=0.1)
            buffer += line
            # Try to parse JSON from buffer
            try:
                response = json.loads(buffer)
                return response
            except json.JSONDecodeError:
                continue
        except queue.Empty:
            continue
    return None

def main():
    proc = start_mcp_server()
    q = queue.Queue()
    t = threading.Thread(target=read_stdout, args=(q, proc), daemon=True)
    t.start()

    response = send_mcp_request(proc, q, "tools/list", {})
    if response:
        print("Tools discovered:")
        tools = response.get("result", {}).get("tools", [])
        for tool in tools:
            print(f"Tool: {tool.get('name')}")
            print("Parameters:")
            for param_name, param_info in tool.get("parameters", {}).items():
                print(f" - {param_name}: {param_info.get('description', '')} ({param_info.get('type', '')})")
            print()
    else:
        print("No response or invalid JSON")

    proc.terminate()
    proc.wait()

if __name__ == "__main__":
    main()
