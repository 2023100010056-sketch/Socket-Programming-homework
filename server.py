import socket
import threading
import os

HOST = "0.0.0.0"
PORT = 5050
SERVER_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server_files")

os.makedirs(SERVER_ROOT, exist_ok=True)


def recv_line(conn):
    """Read raw bytes from the socket one at a time until '\n' is seen.
    Returns the decoded, stripped line, or None if the peer closed the connection."""
    data = bytearray()
    while True:
        chunk = conn.recv(1)
        if not chunk:
            return None
        if chunk == b"\n":
            break
        data += chunk
    return data.decode("utf-8", errors="replace").strip()


def recv_exact(conn, n):
    """Read exactly n raw bytes from the socket, looping until satisfied."""
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(min(65536, n - len(buf)))
        if not chunk:
            raise ConnectionError("connection closed while reading data")
        buf += chunk
    return bytes(buf)


def safe_path(filename):
    """Strip any directory components so clients can't escape SERVER_ROOT
    (prevents path traversal like '../../etc/passwd')."""
    filename = os.path.basename(filename)
    return os.path.join(SERVER_ROOT, filename)


def handle_list(conn):
    entries = sorted(os.listdir(SERVER_ROOT))
    lines = []
    for name in entries:
        full = os.path.join(SERVER_ROOT, name)
        if os.path.isdir(full):
            lines.append(f"DIR\t{name}\t0")
        else:
            lines.append(f"FILE\t{name}\t{os.path.getsize(full)}")
    body = "\n".join(lines).encode("utf-8")
    conn.sendall(f"OK {len(body)}\n".encode("utf-8"))
    if body:
        conn.sendall(body)


def handle_upload(conn, args):
    try:
        filename, size_str = args.rsplit(" ", 1)
        size = int(size_str)
    except ValueError:
        conn.sendall(b"ERR malformed UPLOAD command, expected: UPLOAD <filename> <size>\n")
        return

    dest = safe_path(filename)
    conn.sendall(b"READY\n")
    try:
        data = recv_exact(conn, size)
    except ConnectionError as e:
        # can't reply, peer is already gone
        print(f"    upload aborted: {e}")
        return

    with open(dest, "wb") as f:
        f.write(data)
    conn.sendall(f"OK uploaded '{filename}' ({size} bytes)\n".encode("utf-8"))


def handle_download(conn, args):
    filename = args.strip()
    path = safe_path(filename)
    if not os.path.isfile(path):
        conn.sendall(b"ERR file not found\n")
        return
    size = os.path.getsize(path)
    conn.sendall(f"OK {size}\n".encode("utf-8"))
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            conn.sendall(chunk)


def handle_client(conn, addr):
    print(f"[+] connected: {addr}")
    try:
        while True:
            line = recv_line(conn)
            if line is None:
                break
            if not line:
                continue
            parts = line.split(" ", 1)
            cmd = parts[0].upper()
            args = parts[1] if len(parts) > 1 else ""

            if cmd == "LIST":
                handle_list(conn)
            elif cmd == "UPLOAD":
                handle_upload(conn, args)
            elif cmd == "DOWNLOAD":
                handle_download(conn, args)
            elif cmd == "QUIT":
                conn.sendall(b"OK bye\n")
                break
            else:
                conn.sendall(b"ERR unknown command\n")
    except (ConnectionError, OSError) as e:
        print(f"[!] error with {addr}: {e}")
    finally:
        conn.close()
        print(f"[-] disconnected: {addr}")


def main():
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((HOST, PORT))
    server_sock.listen(5)
    print(f"[*] server listening on {HOST}:{PORT}")
    print(f"[*] serving files from: {SERVER_ROOT}")
    try:
        while True:
            conn, addr = server_sock.accept()
            threading.Thread(target=handle_client, args=(conn, addr), daemon=True).start()
    except KeyboardInterrupt:
        print("\n[*] shutting down")
    finally:
        server_sock.close()


if __name__ == "__main__":
    main()
