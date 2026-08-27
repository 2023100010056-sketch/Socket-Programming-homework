import socket
import os
import sys


def recv_line(conn):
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
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(min(65536, n - len(buf)))
        if not chunk:
            raise ConnectionError("connection closed while reading data")
        buf += chunk
    return bytes(buf)


def cmd_list(sock):
    sock.sendall(b"LIST\n")
    resp = recv_line(sock)
    if resp is None:
        print("Connection closed by server")
        return
    if not resp.startswith("OK"):
        print(resp)
        return
    size = int(resp.split(" ", 1)[1])
    body = recv_exact(sock, size).decode("utf-8") if size else ""
    if not body:
        print("(empty directory)")
        return
    print(f"{'TYPE':<6}{'NAME':<30}{'SIZE'}")
    for line in body.split("\n"):
        kind, name, fsize = line.split("\t")
        print(f"{kind:<6}{name:<30}{fsize}")


def cmd_upload(sock, local_path):
    if not os.path.isfile(local_path):
        print(f"Local file not found: {local_path}")
        return
    filename = os.path.basename(local_path)
    size = os.path.getsize(local_path)
    sock.sendall(f"UPLOAD {filename} {size}\n".encode("utf-8"))
    ready = recv_line(sock)
    if ready != "READY":
        print(f"Server refused: {ready}")
        return
    with open(local_path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            sock.sendall(chunk)
    print(recv_line(sock))


def cmd_download(sock, filename, save_dir="."):
    sock.sendall(f"DOWNLOAD {filename}\n".encode("utf-8"))
    resp = recv_line(sock)
    if resp is None:
        print("Connection closed by server")
        return
    if not resp.startswith("OK"):
        print(resp)
        return
    size = int(resp.split(" ", 1)[1])
    data = recv_exact(sock, size)
    dest = os.path.join(save_dir, os.path.basename(filename))
    with open(dest, "wb") as f:
        f.write(data)
    print(f"Downloaded '{filename}' -> {dest} ({size} bytes)")


def main():
    if len(sys.argv) < 3:
        print("Usage: python client.py <host> <port>")
        sys.exit(1)
    host, port = sys.argv[1], int(sys.argv[2])

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.connect((host, port))
    print(f"Connected to {host}:{port}")
    print("Commands: list | upload <local_path> | download <filename> [save_dir] | quit")

    try:
        while True:
            raw = input("ftp> ").strip()
            if not raw:
                continue
            parts = raw.split(" ")
            cmd = parts[0].lower()

            if cmd == "list":
                cmd_list(sock)
            elif cmd == "upload" and len(parts) >= 2:
                cmd_upload(sock, parts[1])
            elif cmd == "download" and len(parts) >= 2:
                save_dir = parts[2] if len(parts) >= 3 else "."
                cmd_download(sock, parts[1], save_dir)
            elif cmd == "quit":
                sock.sendall(b"QUIT\n")
                print(recv_line(sock))
                break
            else:
                print("Unknown command or missing argument")
    except (KeyboardInterrupt, ConnectionError):
        pass
    finally:
        sock.close()


if __name__ == "__main__":
    main()
