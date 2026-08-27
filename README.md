# Custom FTP Server (raw TCP sockets)

A minimal File Transfer Protocol built from scratch on top of raw TCP
sockets (Python's `socket` module — no `ftplib`, no HTTP). Clients can
list the server's shared directory, upload files, and download files.

## Files

| File         | Purpose                                      |
|--------------|-----------------------------------------------|
| `server.py`  | Multi-client threaded server                  |
| `client.py`  | Interactive command-line client               |

Uploaded files are stored in `server_files/`, created automatically next
to `server.py` the first time it runs.

## Running it

Terminal 1 — start the server:
```bash
python3 server.py
```
Listens on `0.0.0.0:5050` by default (edit `HOST`/`PORT` at the top of
`server.py` to change).

Terminal 2 — connect a client:
```bash
python3 client.py 127.0.0.1 5050
```
Then at the `ftp>` prompt:
```
ftp> list
ftp> upload ./notes.txt
ftp> download notes.txt ./downloads
ftp> quit
```
You can run several client instances at once — the server handles each
on its own thread.

## Protocol design

Everything after the initial connection is plain bytes on the TCP
stream — there's no library-level framing, so the protocol has to
define its own message boundaries:

- **Commands** are ASCII text lines terminated by `\n`.
- **Bulk data** (a directory listing body, or a file's contents) is sent
  as a raw byte stream immediately following a response line that
  announces its exact length. The receiver reads exactly that many
  bytes with `recv_exact()`, so the transfer never depends on a
  delimiter that might collide with binary file content.

### Commands (client → server)

| Command                        | Effect                                   |
|---------------------------------|-------------------------------------------|
| `LIST`                          | Request directory contents                |
| `UPLOAD <filename> <size>`      | Announce an upload; raw bytes follow      |
| `DOWNLOAD <filename>`           | Request a file's raw bytes                |
| `QUIT`                          | Close the session                         |

### Responses (server → client)

| Response          | Meaning                                              |
|--------------------|-------------------------------------------------------|
| `OK <n>\n`         | Success; `n` raw bytes of payload follow immediately  |
| `OK <text>\n`      | Success, no payload (e.g. upload confirmation)        |
| `READY\n`          | Server is ready to receive upload bytes               |
| `ERR <text>\n`     | Failure, with a human-readable reason                 |

### Example exchange — download

```
client → DOWNLOAD notes.txt\n
server → OK 42\n
server → <42 raw bytes of file content>
```

### Example exchange — upload

```
client → UPLOAD notes.txt 42\n
server → READY\n
client → <42 raw bytes of file content>
server → OK uploaded 'notes.txt' (42 bytes)\n
```

## Design notes / safeguards

- **Path traversal protection** — the server takes `os.path.basename()`
  of any client-supplied filename before touching the filesystem, so a
  request like `UPLOAD ../../etc/passwd 4` can only ever write inside
  `server_files/`, never outside it.
- **Binary-safe** — transfers are length-prefixed and read with
  `recv_exact()`, so arbitrary binary files (images, zips, etc.)
  round-trip byte-for-byte identically, not just text.
- **Concurrent clients** — each accepted connection is handed to its
  own daemon thread, so one slow transfer doesn't block other clients.
- **No authentication** — this is a learning/demo protocol. For real
  use you'd add login, TLS, per-user roots, and rate limiting.

## Testing performed

- Empty-directory `LIST`, then `LIST` after an upload.
- Text file upload → download → `diff` against the original (identical).
- 25.6 KB binary file (all 256 byte values, repeated) upload → download
  → `diff` against the original (identical), confirming the protocol
  is binary-safe, not just text-safe.
- Path traversal attempt (`../../../etc/passwd_test`) confirmed the
  file was written inside `server_files/`, not at the real path.
- Download of a nonexistent file correctly returns `ERR file not found`.
