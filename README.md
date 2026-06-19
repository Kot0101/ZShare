# ZShare LAN Shared IDE

ZShare is a small two-person LAN collaborative Python IDE. It uses a client/server architecture, JSON-lines over asyncio TCP, and operation-level document synchronization. Clients never send the full file on every keystroke: edits are sent as `insert`, `delete`, or `replace` operations with document versions.

## Architecture

```text
zshare/
  app.py                # Client launcher
  server_app.py         # Server launcher
  common/
    protocol.py         # JSON message helpers and dataclasses
    text_ops.py         # Operation apply/transform/rebase logic
  server/
    server.py           # Async TCP server, rooms, documents, autosave
    state.py            # Document/session state models
  client/
    main_window.py      # Dark PySide6 IDE shell
    network.py          # Qt-friendly TCP client running in a worker thread
    editor.py           # Code editor, cursor overlays, local edit capture
    syntax.py           # Minimal Python syntax highlighter
    theme.py            # Dark theme stylesheet
```

## Protocol summary

Transport is newline-delimited JSON over TCP. Every message contains `type`, `room`, and a generated `msg_id` where useful.

Important client events:

- `hello`: join a room with a display name.
- `open_file`: request a file snapshot.
- `edit`: send one operation, based on a known document version.
- `cursor`: send cursor/selection positions.
- `save_snapshot`: explicitly persist the current server document.

Important server events:

- `welcome`: assigned client id and room state.
- `file_snapshot`: full text only on open, reconnect, or safe resync.
- `op_ack`: confirms the sender operation and its committed version.
- `remote_op`: broadcasts committed operations to other clients only.
- `cursor`: broadcasts cursor/selection state.
- `op_reject`: asks the client to resync safely if an operation cannot be rebased.

## Synchronization model

The server is the source of truth. Each document has a monotonically increasing version and a bounded operation history. The editor captures Qt `contentsChange` events and sends structured operations, not full-document diffs. If a client submits an operation based on an old version, the server rebases it over all committed operations since that version. The implementation uses a practical OT-style transform for linear text ranges:

- inserts shift later positions;
- deletes shrink/shift overlapping ranges;
- replaces are represented as delete+insert at the same range;
- same-position concurrent inserts are deterministically ordered by client id and operation id.

This is intentionally small and practical for two LAN users. Clients queue local operations and send one in-flight edit at a time, while remote operations are projected over optimistic local edits before display. Regular remote edits are applied through `QTextCursor` range changes instead of resetting the full editor text; full snapshots are used only for open/reconnect/safe resync. If a rebase is impossible because history was compacted, the server rejects the operation and sends a fresh snapshot instead of risking data loss.

## Install

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
```

## Run on one machine

Terminal 1:

```bash
python -m zshare.server_app --host 0.0.0.0 --port 8765 --root ./shared_project
```

Terminal 2:

```bash
python -m zshare.app
```

Open a second client and connect to the same IP/port/room. On Radmin/LAN, use the host machine's Radmin/LAN IP.

## Two-user test scenario

1. Start the server with a small Python project directory.
2. Start client A as `Alice`, connect to `host:8765`, room `main`.
3. Start client B as `Bob`, connect to the same room.
4. Open the same `.py` file on both clients.
5. Type quickly in different places: both clients should converge.
6. Type at the same line at the same time: both edits should appear in deterministic order, not overwrite each other.
7. Move cursors and selections: remote colored cursors should update.
8. Disconnect one client, keep editing on the other, reconnect, and open the file again: the server snapshot should restore current truth.

## Production hardening still needed

- Authentication and per-room authorization.
- TLS or VPN-only deployment guidance.
- File rename/delete/create UI and server operations.
- Larger, persistent operation journal with crash recovery.
- More advanced language support and LSP integration.
- Stronger CRDT/OT formal testing for more than two users.
- Binary file filtering and project permission sandboxing.
