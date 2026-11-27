"""Competition management workspace; does not own or modify the timing engine."""
from PyQt6 import QtCore, QtWidgets
from ui.components.dashboard import button


class TournamentManager(QtWidgets.QDialog):
    load_team = QtCore.pyqtSignal(object)
    standalone = QtCore.pyqtSignal()

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("Competition Manager · Micromouse")
        self.resize(1080, 690)
        self.setMinimumSize(680, 450)
        self._busy = False
        self._active_session = False
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        title = QtWidgets.QLabel("Competition Manager")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        self.event = QtWidgets.QComboBox()
        self.round = QtWidgets.QComboBox()
        self.event.setAccessibleName("Competition")
        self.round.setAccessibleName("Round")
        top = QtWidgets.QHBoxLayout()
        for label, combo, action in (("Competition",self.event,self.new_event),("Round",self.round,self.new_round)):
            top.addWidget(QtWidgets.QLabel(label))
            top.addWidget(combo,1)
            add = button("New")
            add.clicked.connect(action)
            top.addWidget(add)
        layout.addLayout(top)
        self.tabs = QtWidgets.QTabWidget()
        layout.addWidget(self.tabs,1)
        queue_page = QtWidgets.QWidget()
        q = QtWidgets.QVBoxLayout(queue_page)
        self.queue = self.table(["Order","Team","Session status"])
        q.addWidget(self.queue,1)
        row = QtWidgets.QHBoxLayout()
        self.load_button = button("Load selected team","primary")
        self.load_button.clicked.connect(self.load_selected)
        self.mutations = []
        for title, fn in (("Add team",self.add_team),("Import Excel",self.import_teams),
                          ("Move up",lambda:self.move(-1)),("Move down",lambda:self.move(1))):
            btn = button(title)
            btn.clicked.connect(fn)
            self.mutations.append(btn)
            row.addWidget(btn)
        row.addStretch()
        row.addWidget(self.load_button)
        q.addLayout(row)
        self.tabs.addTab(queue_page,"Teams & queue")
        review_page = QtWidgets.QWidget()
        q = QtWidgets.QVBoxLayout(review_page)
        q.addWidget(QtWidgets.QLabel("Only confirmed valid runs count toward the leaderboard. Measurements cannot be edited."))
        self.runs = self.table(["ID","Team","Run","Measured (s)","Decision"])
        q.addWidget(self.runs,1)
        row = QtWidgets.QHBoxLayout()
        self.approve = button("Confirm valid","primary")
        self.invalidate = button("Invalidate","danger")
        self.approve.clicked.connect(lambda:self.review("valid"))
        self.invalidate.clicked.connect(lambda:self.review("invalid"))
        row.addStretch()
        row.addWidget(self.approve)
        row.addWidget(self.invalidate)
        q.addLayout(row)
        self.tabs.addTab(review_page,"Run review")
        ranking_page = QtWidgets.QWidget()
        q = QtWidgets.QVBoxLayout(ranking_page)
        q.addWidget(QtWidgets.QLabel("Ranking: fastest confirmed run, rounded to milliseconds; equal times share rank."))
        self.ranking = self.table(["Rank","Team","Best (s)","Valid","Pending"])
        q.addWidget(self.ranking,1)
        row = QtWidgets.QHBoxLayout()
        export = button("Export round XLSX","primary")
        export.clicked.connect(self.export_round)
        row.addStretch()
        row.addWidget(export)
        q.addLayout(row)
        self.tabs.addTab(ranking_page,"Leaderboard")
        self.notice = QtWidgets.QLabel()
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        bottom = QtWidgets.QHBoxLayout()
        self.resolve_button = button("Resolve interrupted session")
        self.resolve_button.clicked.connect(self.resolve)
        refresh = button("Refresh")
        refresh.clicked.connect(self.refresh_safe)
        close = button("Back to referee")
        close.clicked.connect(self.hide)
        bottom.addWidget(self.resolve_button)
        self.standalone_button = button("Standalone timer")
        self.standalone_button.clicked.connect(self.use_standalone)
        bottom.addWidget(self.standalone_button)
        bottom.addStretch()
        bottom.addWidget(refresh)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        self.event.currentIndexChanged.connect(self.event_changed)
        self.round.currentIndexChanged.connect(self.refresh_safe)
        self.refresh_events()

    @staticmethod
    def table(headers):
        table = QtWidgets.QTableWidget(0,len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        return table

    @staticmethod
    def populate(table, rows):
        selected = table.currentItem()
        selected_id = selected.data(QtCore.Qt.ItemDataRole.UserRole) if selected else None
        table.setUpdatesEnabled(False)
        try:
            table.setRowCount(len(rows))
            table.clearContents()
            for i,(key, values) in enumerate(rows):
                for j,value in enumerate(values):
                    cell = QtWidgets.QTableWidgetItem(str(value))
                    cell.setData(QtCore.Qt.ItemDataRole.UserRole,key)
                    table.setItem(i,j,cell)
                if key == selected_id:
                    table.selectRow(i)
        finally:
            table.setUpdatesEnabled(True)

    def guarded(self, fn):
        try:
            fn()
        except Exception as exc:
            self.notice.setText("Operation failed · " + str(exc))

    def selected(self, table):
        item = table.currentItem()
        if item is None:
            raise ValueError("Select a row first.")
        return item.data(QtCore.Qt.ItemDataRole.UserRole)

    def set_active(self, active):
        self._active_session = active
        self.load_button.setEnabled(not active and self.round.currentData() is not None)
        self.standalone_button.setEnabled(not active)
        self.resolve_button.setEnabled(not active and bool(self.store.open_sessions()))
        for btn in self.mutations:
            btn.setEnabled(not active)

    @staticmethod
    def fill_combo(combo, items, chosen=None):
        with QtCore.QSignalBlocker(combo):
            combo.clear()
            for row in items:
                combo.addItem(row["name"],row["id"])
            index = combo.findData(chosen)
            if index >= 0:
                combo.setCurrentIndex(index)

    def refresh_events(self, chosen=None):
        self.fill_combo(self.event,self.store.events(),chosen or self.event.currentData())
        self.refresh_rounds()

    def refresh_rounds(self, chosen=None):
        event = self.event.currentData()
        self.fill_combo(self.round,self.store.rounds(event) if event else [],chosen or self.round.currentData())
        self.refresh()

    def event_changed(self, *_):
        self.guarded(self.refresh_rounds)

    def refresh_safe(self,*_):
        self.guarded(self.refresh)

    def refresh(self):
        round_id = self.round.currentData()
        queue = self.store.queue(round_id) if round_id else []
        runs = self.store.runs(round_id) if round_id else []
        ranking = self.store.leaderboard(round_id) if round_id else []
        self.populate(self.queue,[(r["id"],(r["position"],r["name"],r["status"])) for r in queue])
        self.populate(self.runs,[(r["id"],(r["id"],r["team"],r["run_no"],f'{r["elapsed_s"]:.3f}',r["status"])) for r in runs])
        self.populate(self.ranking,[(r["team_id"],(r["rank"] or "—",r["team"],
                       "—" if r["best_ms"] is None else f'{r["best_ms"]/1000:.3f}',r["valid_runs"],r["pending_runs"])) for r in ranking])
        opens = self.store.open_sessions()
        self.notice.setText(f"{len(queue)} teams · {len(runs)} measured runs · {sum(r['status']=='pending' for r in runs)} pending review"
                            + (" · Open session requires resolution before another can start" if opens and not self._active_session else ""))
        self.set_active(self._active_session)

    def new_event(self):
        def op():
            name,ok = QtWidgets.QInputDialog.getText(self,"New competition","Competition name")
            if ok:
                self.refresh_events(self.store.create_event(name))
        self.guarded(op)

    def new_round(self):
        def op():
            event = self.event.currentData()
            if event is None:
                raise ValueError("Create a competition first.")
            name,ok = QtWidgets.QInputDialog.getText(self,"New round","Round name")
            if not ok:
                return
            minutes,ok = QtWidgets.QInputDialog.getInt(self,"Session duration","Minutes per team",10,1,180)
            if ok:
                self.refresh_rounds(self.store.create_round(event,name,minutes))
        self.guarded(op)

    def add_team(self):
        def op():
            event = self.event.currentData()
            if event is None:
                raise ValueError("Create a competition first.")
            name,ok = QtWidgets.QInputDialog.getText(self,"Add team","Team name")
            if ok:
                added,_ = self.store.add_teams(event,[name])
                self.refresh()
                if not added:
                    self.notice.setText("That team already exists.")
        self.guarded(op)

    def import_teams(self):
        def op():
            event = self.event.currentData()
            if event is None:
                raise ValueError("Create a competition first.")
            path,_ = QtWidgets.QFileDialog.getOpenFileName(self,"Import team list","","Excel (*.xlsx)")
            if path:
                added, skipped = self.store.import_teams(event,path)
                self.refresh()
                self.notice.setText(f"Imported {added} teams · {skipped} duplicates skipped")
        self.guarded(op)

    def move(self,direction):
        def op():
            self.store.move_team(self.event.currentData(),self.selected(self.queue),direction)
            self.refresh()
        self.guarded(op)

    def load_selected(self):
        def op():
            if self._active_session:
                raise ValueError("Finish the current session first.")
            team_id = self.selected(self.queue)
            round_id = self.round.currentData()
            team = next(r for r in self.store.queue(round_id) if r["id"] == team_id)
            rnd = next(r for r in self.store.rounds(self.event.currentData()) if r["id"] == round_id)
            self.load_team.emit({"team_id":team_id,"round_id":round_id,"name":team["name"],
                                 "duration":rnd["duration"],"round":rnd["name"],"event":self.event.currentText()})
            self.hide()
        self.guarded(op)

    def use_standalone(self):
        if not self._active_session:
            self.standalone.emit()
            self.hide()

    def review(self,status):
        def op():
            run_id = self.selected(self.runs)
            reason,ok = QtWidgets.QInputDialog.getText(self,"Review run","Reason",
                         text="Referee confirmed" if status=="valid" else "")
            if ok:
                self.store.review(run_id,status,reason)
                self.refresh()
        self.guarded(op)

    def resolve(self):
        def op():
            if self._active_session:
                raise ValueError("Stop the active session first.")
            opens = self.store.open_sessions()
            if not opens:
                return
            names = [f'{r["team"]} · {r["round_name"]} · {r["started_at"]}' for r in opens]
            choice,ok = QtWidgets.QInputDialog.getItem(self,"Recover session","Mark an abandoned session interrupted (keeps all runs)",names,0,False)
            if ok:
                self.store.end_session(opens[names.index(choice)]["id"],interrupted=True)
                self.refresh()
        self.guarded(op)

    def export_round(self):
        def op():
            round_id = self.round.currentData()
            if round_id is None:
                raise ValueError("Select a round.")
            path,_ = QtWidgets.QFileDialog.getSaveFileName(self,"Export results","round-results.xlsx","Excel (*.xlsx)")
            if path:
                if not path.lower().endswith(".xlsx"):
                    path += ".xlsx"
                self.store.export(round_id,path)
                self.notice.setText("Exported leaderboard, measured runs and review audit.")
        self.guarded(op)
