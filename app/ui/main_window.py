"""
Main application window powered by ttkbootstrap.
"""
import os
import sys
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Dict

import ttkbootstrap as tb
try:
    from ttkbootstrap import ScrolledFrame
except ImportError:
    try:
        from ttkbootstrap.widgets.scrolled import ScrolledFrame
    except ImportError:
        from ttkbootstrap.scrolled import ScrolledFrame

import app.database as db
from app.sync import SyncManager
from app.ui.dialogs import AccountDialog, ServerDialog
from app.ui.widgets import BlockList
from app.version import APP_DESCRIPTION, APP_NAME, APP_SUBTITLE, APP_VERSION

_STATE_IDLE = ("secondary", "#adb5bd")
_STATE_RUNNING = ("info", "#0dcaf0")
_STATE_DONE = ("success", "#198754")
_STATE_ERROR = ("danger", "#dc3545")
_STATE_STOPPED = ("warning", "#fd7e14")

_CARD_BG = "#f4f8fd"
_CARD_BORDER = "#cfe0f3"
_CARD_TEXT = "#1f2d3d"
_CARD_MUTED = "#6c7a89"
_ROW_ODD = "#ffffff"
_ROW_EVEN = "#eef4fb"


def _msg_state(msg: str) -> tuple:
    message = msg.lower()
    if "error" in message:
        return _STATE_ERROR
    if "done" in message or "completed" in message:
        return _STATE_DONE
    if "cancelled" in message or "stopped" in message:
        return _STATE_STOPPED
    if any(keyword in message for keyword in ("connecting", "syncing", "found", "starting", "empty")):
        return _STATE_RUNNING
    return _STATE_IDLE


def _asset(filename: str) -> str:
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.normpath(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets")
        )
    return os.path.join(base, filename)


class AboutDialog(tb.Toplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title(f"About {APP_NAME}")
        self.resizable(False, False)
        self.grab_set()

        tb.Frame(self, bootstyle="primary", height=5).pack(fill="x")

        body = tb.Frame(self, padding=(28, 20))
        body.pack(fill="both", expand=True)

        try:
            raw = tk.PhotoImage(file=_asset("icon.png"))
            img = raw.subsample(4, 4)
            lbl = tb.Label(body, image=img)
            lbl.image = img
            lbl.pack(pady=(0, 8))
        except Exception:
            tb.Label(body, text="Mail", font=("", 22, "bold")).pack(pady=(0, 8))

        tb.Label(body, text=APP_NAME, font=("", 16, "bold"), bootstyle="primary").pack()
        tb.Label(body, text=f"Version {APP_VERSION}", font=("", 9), bootstyle="secondary").pack(pady=(2, 4))
        tb.Label(body, text=APP_SUBTITLE, font=("", 10, "italic")).pack()

        tb.Separator(body).pack(fill="x", pady=10)
        tb.Label(body, text=APP_DESCRIPTION, wraplength=340, justify="center", font=("", 9)).pack()
        tb.Separator(body).pack(fill="x", pady=10)

        tb.Label(
            body,
            text="Credentials encrypted with AES-128 Fernet.\nData stored in: ~/.config/imap-sync-gui/",
            font=("", 8),
            bootstyle="secondary",
            justify="center",
        ).pack()

        tb.Button(body, text="Close", bootstyle="primary-outline", command=self.destroy, width=12).pack(
            pady=(16, 0)
        )

        self.transient(parent)
        self.wait_window()


class MainWindow(tb.Window):
    _COLUMNS = (
        # id, heading, width, anchor
        ("account", "Account", 230, "w"),
        ("domain", "Domain", 120, "w"),
        ("source", "Source", 120, "w"),
        ("destination", "Destination", 120, "w"),
        ("status", "Status", 95, "w"),
        ("progress", "Progress", 75, "center"),
        ("last_sync", "Last Sync", 130, "center"),
        ("activity", "Activity", 260, "w"),
    )

    def __init__(self):
        super().__init__(
            title=f"{APP_NAME}   -   {APP_SUBTITLE}",
            themename="flatly",
            size=(1280, 700),
        )
        self.minsize(1040, 560)
        self._setup_styles()

        self._sync_mgr = SyncManager()
        self._is_closing = False
        self._close_deadline_job = None
        self._close_poll_job = None
        self._rows: Dict[int, dict] = {}
        self._sort_col = None
        self._sort_rev = False
        self._syncing_selection = False

        try:
            icon = tk.PhotoImage(file=_asset("icon.png"))
            self.iconphoto(True, icon)
        except Exception:
            pass

        self._build_menu()
        self._build_ui()
        self._refresh_servers()
        self._refresh_accounts()
        self._tick_statusbar()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ------------------------------------------------------------------
    # Styling / menu
    # ------------------------------------------------------------------
    def _setup_styles(self):
        style = tb.Style()
        style.configure("Treeview", rowheight=32, font=("", 10),
                        background=_ROW_ODD, fieldbackground=_ROW_ODD, borderwidth=0)
        style.configure("Treeview.Heading", font=("", 10, "bold"), padding=(8, 8),
                        background="#dbe8f7", foreground=_CARD_TEXT)
        style.map("Treeview", background=[("selected", "#8fbdee")],
                  foreground=[("selected", "#0b2545")])
        style.configure("TNotebook.Tab", padding=(18, 8), font=("", 10, "bold"))

    def _build_menu(self):
        menubar = tk.Menu(self)

        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(label="Import Accounts from CSV...", command=self._import_csv)
        file_menu.add_separator()
        file_menu.add_command(label="Quit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label=f"About {APP_NAME}...", command=lambda: AboutDialog(self))
        menubar.add_cascade(label="Help", menu=help_menu)

        self.configure(menu=menubar)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def _build_ui(self):
        main = tb.Frame(self, padding=(8, 6, 8, 2))
        main.pack(fill="both", expand=True)

        container = tb.Panedwindow(main, orient="horizontal")
        container.pack(fill="both", expand=True)

        left = tb.Frame(container, width=400)
        container.add(left, weight=0)

        nb = tb.Notebook(left, bootstyle="primary")
        nb.pack(fill="both", expand=True)
        self._notebook = nb

        acc_tab = tb.Frame(nb, padding=(4, 6))
        nb.add(acc_tab, text="   Accounts   ")
        self._build_account_tab(acc_tab)

        srv_tab = tb.Frame(nb, padding=(4, 6))
        nb.add(srv_tab, text="   Servers   ")
        self._build_server_tab(srv_tab)

        right = tb.Frame(container, padding=(8, 0, 0, 0))
        container.add(right, weight=1)
        self._build_dashboard(right)

        sb = tb.Frame(self, bootstyle="dark", padding=(10, 3))
        sb.pack(fill="x", side="bottom")

        self._sb_accounts = tb.Label(sb, text="", bootstyle="inverse-dark", font=("", 8))
        self._sb_accounts.pack(side="left")

        self._sb_running = tb.Label(sb, text="", bootstyle="inverse-dark", font=("", 8))
        self._sb_running.pack(side="left", padx=(14, 0))

        tb.Label(sb, text=f"v{APP_VERSION}", bootstyle="inverse-dark", font=("", 8)).pack(side="right")

    def _build_dashboard(self, right):
        hdr = tb.Frame(right)
        hdr.pack(fill="x", pady=(0, 4))

        tb.Label(hdr, text="Sync Dashboard", font=("", 13, "bold"), bootstyle="primary").pack(side="left")

        toolbar = tb.Frame(hdr)
        toolbar.pack(side="right")

        tb.Button(toolbar, text="Stop All", bootstyle="warning-outline", command=self._stop_all).pack(
            side="right", padx=(2, 0))
        tb.Button(toolbar, text="Stop Selected", bootstyle="warning-outline",
                  command=self._stop_selected).pack(side="right", padx=2)
        tb.Button(toolbar, text="Start All", bootstyle="success", command=self._start_all).pack(
            side="right", padx=2)
        tb.Button(toolbar, text="Start Selected", bootstyle="success-outline",
                  command=self._start_selected).pack(side="right", padx=2)

        tb.Separator(right).pack(fill="x", pady=(0, 6))

        body = tb.Frame(right)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        cols = tuple(c[0] for c in self._COLUMNS)
        tree = tb.Treeview(body, columns=cols, show="headings", selectmode="extended")
        for cid, text, width, anchor in self._COLUMNS:
            tree.heading(cid, text=text, command=lambda c=cid: self._sort_by(c))
            tree.column(cid, width=width, anchor=anchor, minwidth=60)

        tree.tag_configure("odd", background=_ROW_ODD)
        tree.tag_configure("even", background=_ROW_EVEN)
        tree.tag_configure("running", background="#dcefff")
        tree.tag_configure("done", background="#e0f4e6")
        tree.tag_configure("error", background="#fde2e2")
        tree.tag_configure("stopped", background="#fff0d9")

        vsb = tb.Scrollbar(body, orient="vertical", command=tree.yview, bootstyle="round")
        hsb = tb.Scrollbar(body, orient="horizontal", command=tree.xview, bootstyle="round")
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        self._dash_tree = tree

        tree.bind("<<TreeviewSelect>>", self._on_dashboard_select)

        menu = tk.Menu(tree, tearoff=False)
        menu.add_command(label="Start", command=self._start_selected)
        menu.add_command(label="Stop", command=self._stop_selected)
        menu.add_separator()
        menu.add_command(label="Edit account...", command=self._edit_account)

        def select_row(event):
            iid = tree.identify_row(event.y)
            if iid and iid not in tree.selection():
                tree.selection_set(iid)

        def popup(event):
            # Open on button *release* so the release that follows the press
            # cannot immediately activate the first menu entry.
            if not tree.identify_row(event.y):
                return
            try:
                menu.tk_popup(event.x_root, event.y_root)
            finally:
                menu.grab_release()

        tree.bind("<Button-3>", select_row)
        tree.bind("<ButtonRelease-3>", popup)
        tree.bind("<Double-Button-1>", self._on_dashboard_double)

    def _tick_statusbar(self):
        if self._is_closing:
            return
        try:
            account_count = len(self._rows)
            running_count = self._sync_mgr.running_count()
            self._sb_accounts.configure(text=f"{account_count} account{'s' if account_count != 1 else ''} configured")
            if running_count:
                self._sb_running.configure(text=f"  -  {running_count} running", bootstyle="inverse-success")
            else:
                self._sb_running.configure(text="  -  Idle", bootstyle="inverse-dark")
        except tk.TclError:
            return
        self.after(2000, self._tick_statusbar)

    # ------------------------------------------------------------------
    # Servers tab
    # ------------------------------------------------------------------
    def _build_server_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        self._srv_list = BlockList(
            parent, bg="#edf8ef", sel_bg="#c8ebd0",
            border="#cfe8d5", sel_border="#2f9e5a",
            on_double=lambda _k: self._edit_server(),
        )
        self._srv_list.grid(row=0, column=0, sticky="nsew")

        btns = tb.Frame(parent, padding=(0, 8))
        btns.grid(row=1, column=0)
        tb.Button(btns, text="+ Add", bootstyle="primary", width=9, command=self._add_server).pack(side="left", padx=2)
        tb.Button(btns, text="Edit", bootstyle="secondary-outline", width=9, command=self._edit_server).pack(side="left", padx=2)
        tb.Button(btns, text="Delete", bootstyle="danger-outline", width=9, command=self._delete_server).pack(side="left", padx=2)

    def _refresh_servers(self):
        keep = self._srv_list.selected()
        self._srv_list.clear()
        for server in db.get_servers():
            self._srv_list.add(
                server["id"],
                server["name"],
                f"{server['host']}:{server['port']}   \u00b7   {'SSL' if server['use_ssl'] else 'No SSL'}",
            )
        self._srv_list.select(keep, notify=False)

    def _add_server(self):
        dlg = ServerDialog(self)
        if dlg.result:
            db.add_server(**dlg.result)
            self._refresh_servers()
            self._refresh_accounts()

    def _edit_server(self):
        sid = self._srv_list.selected()
        if sid is None:
            return
        server = db.get_server(sid)
        if not server:
            return
        dlg = ServerDialog(self, server)
        if dlg.result:
            db.update_server(server["id"], **dlg.result)
            self._refresh_servers()
            self._refresh_accounts()

    def _delete_server(self):
        sid = self._srv_list.selected()
        if sid is None:
            return
        if not messagebox.askyesno(
            "Confirm Delete",
            "Delete this server? All associated accounts will also be removed.",
            parent=self,
        ):
            return
        db.delete_server(sid)
        self._refresh_servers()
        self._refresh_accounts()

    # ------------------------------------------------------------------
    # Accounts tab
    # ------------------------------------------------------------------
    def _build_account_tab(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)

        self._acc_list = BlockList(
            parent,
            on_select=self._on_account_block_select,
            on_double=lambda _k: self._edit_account(),
        )
        self._acc_list.grid(row=0, column=0, sticky="nsew")

        btns = tb.Frame(parent, padding=(0, 8))
        btns.grid(row=1, column=0)
        tb.Button(btns, text="+ Add", bootstyle="primary", width=9, command=self._add_account).pack(side="left", padx=2)
        tb.Button(btns, text="Edit", bootstyle="secondary-outline", width=9, command=self._edit_account).pack(side="left", padx=2)
        tb.Button(btns, text="Delete", bootstyle="danger-outline", width=9, command=self._delete_account).pack(side="left", padx=2)
        tb.Button(btns, text="CSV", bootstyle="info-outline", width=9, command=self._import_csv).pack(side="left", padx=2)

    @staticmethod
    def _account_lines(acc: dict):
        if acc["src_email"].lower() == acc["dst_email"].lower():
            line1 = acc["src_email"]
        else:
            line1 = f"{acc['src_email']}   \u2192   {acc['dst_email']}"
        if acc["src_server_name"] == acc["dst_server_name"]:
            line2 = acc["src_server_name"]
        else:
            line2 = f"{acc['src_server_name']}   \u2192   {acc['dst_server_name']}"
        return line1, line2

    def _refresh_accounts(self):
        keep = self._acc_list.selected()
        accounts = db.get_accounts()

        self._acc_list.clear()
        for acc in accounts:
            line1, line2 = self._account_lines(acc)
            self._acc_list.add(acc["id"], line1, line2)
        self._acc_list.select(keep, notify=False)

        self._refresh_dashboard(accounts)

    def _add_account(self):
        dlg = AccountDialog(self)
        if dlg.result:
            db.add_account(**dlg.result)
            self._refresh_accounts()

    def _selected_account_id(self):
        aid = self._acc_list.selected()
        if aid is None:
            sel = self._dash_tree.selection()
            if sel:
                aid = int(sel[0])
        return aid

    def _edit_account(self):
        aid = self._selected_account_id()
        if aid is None:
            return
        account = db.get_account(aid)
        if not account:
            return
        dlg = AccountDialog(self, account)
        if dlg.result:
            db.update_account(account["id"], **dlg.result)
            self._refresh_accounts()

    def _delete_account(self):
        aid = self._selected_account_id()
        if aid is None:
            return
        if not messagebox.askyesno("Confirm Delete", "Delete this account?", parent=self):
            return
        db.delete_account(aid)
        self._acc_list.select(None, notify=False)
        self._refresh_accounts()

    def _import_csv(self):
        servers = db.get_servers()
        if len(servers) < 2:
            messagebox.showinfo("Import CSV", "You need at least two server profiles before importing.", parent=self)
            return
        dlg = _ServerPickerDialog(self, servers)
        if not dlg.result:
            return
        src_id, dst_id = dlg.result
        path = filedialog.askopenfilename(
            parent=self,
            title="Select CSV file",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            count = db.import_accounts_csv(path, src_id, dst_id)
            messagebox.showinfo("Import", f"Imported {count} account(s).", parent=self)
        except Exception as exc:
            messagebox.showerror("Import Error", str(exc), parent=self)
        self._refresh_accounts()

    # ------------------------------------------------------------------
    # Selection linking (left block <-> right row)
    # ------------------------------------------------------------------
    def _on_account_block_select(self, aid: int):
        if self._syncing_selection:
            return
        iid = str(aid)
        if not self._dash_tree.exists(iid):
            return
        self._syncing_selection = True
        try:
            self._dash_tree.selection_set(iid)
            self._dash_tree.focus(iid)
            self._dash_tree.see(iid)
        finally:
            self._syncing_selection = False

    def _on_dashboard_select(self, _event=None):
        if self._syncing_selection:
            return
        sel = self._dash_tree.selection()
        if not sel:
            return
        self._syncing_selection = True
        try:
            self._acc_list.select(int(sel[-1]), notify=False, see=True)
            self._notebook.select(0)
        finally:
            self._syncing_selection = False

    def _on_dashboard_double(self, event):
        if self._dash_tree.identify_row(event.y):
            self._edit_account()

    # ------------------------------------------------------------------
    # Dashboard table
    # ------------------------------------------------------------------
    @staticmethod
    def _now_stamp() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M")

    def _row_from_account(self, acc: dict, old: dict = None) -> dict:
        src_email, dst_email = acc["src_email"], acc["dst_email"]
        account = src_email if src_email.lower() == dst_email.lower() else f"{src_email} \u2192 {dst_email}"
        domain = src_email.split("@", 1)[1] if "@" in src_email else ""
        row = {
            "account": account,
            "domain": domain,
            "source": acc["src_server_name"],
            "destination": acc["dst_server_name"],
            "state": "idle",
            "status": acc.get("last_status") or "Idle",
            "progress": 100 if acc.get("last_status") == "Done" else 0,
            "last_sync": acc.get("last_sync_at") or "",
            "activity": "",
        }
        if acc.get("last_status") == "Error":
            row["state"] = "error"
        elif acc.get("last_status") == "Done":
            row["state"] = "done"
        if old and self._sync_mgr.is_running(acc["id"]):
            for k in ("state", "status", "progress", "activity"):
                row[k] = old[k]
        return row

    _STATUS_TEXT = {
        "idle": "Idle", "running": "\u25cf Running", "done": "\u2713 Done",
        "error": "\u2715 Error", "stopped": "\u25a0 Stopped",
    }

    def _tree_values(self, row: dict) -> tuple:
        status = self._STATUS_TEXT.get(row["state"], row["status"])
        return (
            row["account"], row["domain"], row["source"], row["destination"],
            status, f"{row['progress']}%", row["last_sync"] or "\u2014", row["activity"],
        )

    def _sort_value(self, row: dict, col: str):
        if col == "progress":
            return row["progress"]
        if col == "status":
            return self._STATUS_TEXT.get(row["state"], row["status"]).lower()
        if col == "last_sync":
            return row["last_sync"]
        return str(row.get(col, "")).lower()

    def _refresh_dashboard(self, accounts=None):
        if accounts is None:
            accounts = db.get_accounts()
        tree = self._dash_tree
        selected = set(tree.selection())

        old_rows = self._rows
        self._rows = {}
        tree.delete(*tree.get_children())
        for acc in accounts:
            row = self._row_from_account(acc, old_rows.get(acc["id"]))
            self._rows[acc["id"]] = row
            tree.insert("", "end", iid=str(acc["id"]), values=self._tree_values(row))

        self._apply_sort()
        self._restripe()

        keep = [i for i in selected if tree.exists(i)]
        if keep:
            self._syncing_selection = True
            try:
                tree.selection_set(keep)
            finally:
                self._syncing_selection = False

    def _restripe(self):
        for i, iid in enumerate(self._dash_tree.get_children()):
            row = self._rows.get(int(iid))
            if row is None:
                continue
            tag = row["state"] if row["state"] != "idle" else ("even" if i % 2 else "odd")
            self._dash_tree.item(iid, tags=(tag,))

    def _sort_by(self, col: str):
        if self._sort_col == col:
            self._sort_rev = not self._sort_rev
        else:
            self._sort_col, self._sort_rev = col, False
        self._apply_sort()
        self._restripe()

    def _apply_sort(self):
        tree = self._dash_tree
        for cid, text, _w, _a in self._COLUMNS:
            arrow = ""
            if cid == self._sort_col:
                arrow = "  \u25bc" if self._sort_rev else "  \u25b2"
            tree.heading(cid, text=text + arrow)
        if not self._sort_col:
            return
        items = list(tree.get_children())
        items.sort(key=lambda iid: self._sort_value(self._rows[int(iid)], self._sort_col),
                   reverse=self._sort_rev)
        for index, iid in enumerate(items):
            tree.move(iid, "", index)

    def _update_row(self, aid: int):
        row = self._rows.get(aid)
        iid = str(aid)
        if row is None or not self._dash_tree.exists(iid):
            return
        self._dash_tree.item(iid, values=self._tree_values(row))
        if self._sort_col in ("status", "progress", "last_sync"):
            self._apply_sort()
        self._restripe()

    # ------------------------------------------------------------------
    # Sync progress
    # ------------------------------------------------------------------
    def _handle_progress(self, account_id: int, folder: str, done: int, total: int, msg: str):
        if self._is_closing:
            return
        try:
            self.after(0, self._apply_progress, account_id, folder, done, total, msg)
        except tk.TclError:
            pass

    def _apply_progress(self, account_id: int, folder: str, done: int, total: int, msg: str):
        if self._is_closing:
            return
        row = self._rows.get(account_id)
        if row is None:
            return

        row["activity"] = msg
        if msg.startswith("Done"):
            stamp = self._now_stamp()
            row.update(state="done", status="Done", progress=100, last_sync=stamp)
            db.set_account_sync_result(account_id, "Done", stamp)
        elif msg.startswith("Error"):
            row.update(state="error", status="Error")
            db.set_account_sync_result(account_id, "Error")
        elif msg.startswith("Stopped"):
            row.update(state="stopped", status="Stopped")
        else:
            row.update(state="running", status="Running")
            if total > 0:
                row["progress"] = min(100, int((done / total) * 100))
        self._update_row(account_id)

    # ------------------------------------------------------------------
    # Start / stop
    # ------------------------------------------------------------------
    def _start_one(self, account: dict):
        self._sync_mgr.start(account, self._handle_progress)
        row = self._rows.get(account["id"])
        if row:
            row.update(state="running", status="Running", progress=0, activity="Starting...")
            self._update_row(account["id"])

    def _selected_ids(self):
        return [int(i) for i in self._dash_tree.selection()]

    def _start_selected(self):
        ids = self._selected_ids()
        if not ids:
            messagebox.showinfo("Start Selected", "Select one or more accounts in the table first.", parent=self)
            return
        accounts_by_id = {a["id"]: a for a in db.get_accounts()}
        for aid in ids:
            account = accounts_by_id.get(aid)
            if account:
                self._start_one(account)

    def _stop_selected(self):
        for aid in self._selected_ids():
            self._sync_mgr.stop(aid)

    def _start_all(self):
        for acc in db.get_accounts():
            self._start_one(acc)

    def _stop_all(self):
        self._sync_mgr.stop_all()

    # ------------------------------------------------------------------
    # Close handling
    # ------------------------------------------------------------------
    def _on_close(self):
        if self._is_closing:
            return
        self._is_closing = True
        self._sync_mgr.stop_all()

        try:
            self.unbind_all("<MouseWheel>")
            self.unbind_all("<Button-4>")
            self.unbind_all("<Button-5>")
        except tk.TclError:
            pass

        for child in self.winfo_children():
            self._disable_widgets(child)

        self._close_poll_job = self.after(100, self._finish_close_if_idle)
        self._close_deadline_job = self.after(2500, self._force_close)

    def _finish_close_if_idle(self):
        if self._sync_mgr.running_count() == 0:
            self._force_close()
            return
        self._close_poll_job = self.after(100, self._finish_close_if_idle)

    def _force_close(self):
        for job_attr in ("_close_poll_job", "_close_deadline_job"):
            jid = getattr(self, job_attr, None)
            if jid:
                try:
                    self.after_cancel(jid)
                except tk.TclError:
                    pass
                setattr(self, job_attr, None)
        try:
            self.quit()
        except tk.TclError:
            pass
        try:
            self.destroy()
        except tk.TclError:
            pass

    def _disable_widgets(self, widget):
        try:
            widget.configure(state="disabled")
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._disable_widgets(child)


class _ServerPickerDialog(tb.Toplevel):
    def __init__(self, parent, servers):
        super().__init__(parent)
        self.result = None
        self.title("Select Servers for Import")
        self.resizable(False, False)
        self.grab_set()

        tb.Frame(self, bootstyle="info", height=4).pack(fill="x")

        frame = tb.Frame(self, padding=(20, 16))
        frame.pack()

        names = [s["name"] for s in servers]
        ids = [s["id"] for s in servers]

        for row_i, (label, attr) in enumerate((
            ("Source Server (Plesk):", "_src"),
            ("Destination Server (cPanel):", "_dst"),
        )):
            tb.Label(frame, text=label).grid(row=row_i, column=0, sticky="e", padx=6, pady=6)
            var = tk.StringVar()
            cb = tb.Combobox(frame, textvariable=var, values=names, state="readonly", width=30, bootstyle="primary")
            cb.current(row_i if row_i < len(names) else 0)
            cb.grid(row=row_i, column=1, padx=6, pady=6)
            setattr(self, attr, var)

        btn_f = tb.Frame(frame, padding=(0, 8))
        btn_f.grid(row=2, column=0, columnspan=2)
        tb.Button(btn_f, text="OK", bootstyle="primary", width=10, command=lambda: self._ok(ids, names)).pack(
            side="left", padx=4
        )
        tb.Button(btn_f, text="Cancel", bootstyle="secondary-outline", width=10, command=self.destroy).pack(
            side="left", padx=4
        )

        self.transient(parent)
        self.wait_window()

    def _ok(self, ids, names):
        try:
            src_id = ids[names.index(self._src.get())]
            dst_id = ids[names.index(self._dst.get())]
        except ValueError:
            self.destroy()
            return
        self.result = (src_id, dst_id)
        self.destroy()
