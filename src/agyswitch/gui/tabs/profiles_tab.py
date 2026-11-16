from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from agyswitch.gui.icons import get_icon
from agyswitch.gui.style import (
    COLOR_ACCENT,
    COLOR_BORDER,
    COLOR_DANGER,
    COLOR_TEXT_MAIN,
    COLOR_TEXT_MUTED,
    get_progress_bar_qss,
)
from agyswitch.gui.workers import LoginWorker
from agyswitch.keyring import get_system_token
from agyswitch.runner import switch_profile
from agyswitch.vault import (
    Profile,
    delete_profile,
    get_active_profile,
    list_profiles,
    rename_profile,
    save_profile,
)


class LoginDialog(QDialog):
    login_success = pyqtSignal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New Google Profile Login")
        self.setMinimumWidth(440)
        self.worker: LoginWorker | None = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(18, 18, 18, 18)

        title = QLabel("Add New Antigravity Profile")
        title.setObjectName("titleLabel")
        layout.addWidget(title)

        desc = QLabel(
            "This will launch the Google OAuth flow in your default browser.\n"
            "You can choose an existing logged-in account or sign in."
        )
        desc.setObjectName("mutedLabel")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. work, personal, staging")
        form.addRow("Profile Name:", self.name_input)

        self.port_input = QLineEdit()
        self.port_input.setPlaceholderText("51123 (Default: auto-detect free port)")
        form.addRow("Local Port:", self.port_input)

        self.open_browser_cb = QCheckBox("Open browser automatically")
        self.open_browser_cb.setChecked(True)
        form.addRow("", self.open_browser_cb)

        layout.addLayout(form)

        # Progress / Status area (initially hidden)
        self.status_label = QLabel("")
        self.status_label.setObjectName("mutedLabel")
        self.status_label.setWordWrap(True)
        self.status_label.hide()
        layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate spinner
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        # Buttons
        self.btn_box = QDialogButtonBox()
        self.login_btn = QPushButton("Start Login Flow")
        self.login_btn.setObjectName("primaryBtn")
        self.cancel_btn = QPushButton("Cancel")
        self.btn_box.addButton(self.login_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_box.addButton(self.cancel_btn, QDialogButtonBox.ButtonRole.RejectRole)

        self.login_btn.clicked.connect(self._on_start_login)
        self.cancel_btn.clicked.connect(self.reject)
        layout.addWidget(self.btn_box)

    def _on_start_login(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Validation", "Please enter a profile name.")
            return

        port_val = None
        if self.port_input.text().strip():
            try:
                port_val = int(self.port_input.text().strip())
            except ValueError:
                QMessageBox.warning(self, "Validation", "Port must be a valid number.")
                return

        self.name_input.setEnabled(False)
        self.port_input.setEnabled(False)
        self.open_browser_cb.setEnabled(False)
        self.login_btn.setEnabled(False)

        self.status_label.setText(
            f"Waiting for authorization in browser for profile '{name}'...\n"
            f"Please complete sign-in in your browser."
        )
        self.status_label.show()
        self.progress_bar.show()

        self.worker = LoginWorker(
            profile_name=name,
            open_browser=self.open_browser_cb.isChecked(),
            port=port_val,
            parent=self,
        )
        self.worker.login_finished.connect(self._on_login_complete)
        self.worker.login_failed.connect(self._on_login_failed)
        self.worker.start()

    def _on_login_complete(self, profile):
        self.login_success.emit(profile)
        QMessageBox.information(
            self,
            "Login Succeeded",
            f"Successfully authenticated profile '{profile.name}' ({profile.email})!",
        )
        self.accept()

    def _on_login_failed(self, error_msg: str):
        self.name_input.setEnabled(True)
        self.port_input.setEnabled(True)
        self.open_browser_cb.setEnabled(True)
        self.login_btn.setEnabled(True)
        self.progress_bar.hide()
        self.status_label.setText(f"Login failed: {error_msg}")
        QMessageBox.critical(self, "Login Error", f"Authentication failed:\n{error_msg}")


class ImportDialog(QDialog):
    import_success = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import Machine Credentials")
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(16, 16, 16, 16)

        title = QLabel("Import System Token")
        title.setObjectName("titleLabel")
        layout.addWidget(title)

        desc = QLabel(
            "Imports the active Antigravity credentials currently stored on this machine "
            "(from Linux Secret Service or ~/.gemini/antigravity-cli/antigravity-oauth-token)."
        )
        desc.setObjectName("mutedLabel")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        form = QFormLayout()
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. system, default, imported")
        form.addRow("Profile Name:", self.name_input)
        layout.addLayout(form)

        btn_box = QDialogButtonBox()
        import_btn = QPushButton("Import Now")
        import_btn.setObjectName("primaryBtn")
        cancel_btn = QPushButton("Cancel")
        btn_box.addButton(import_btn, QDialogButtonBox.ButtonRole.AcceptRole)
        btn_box.addButton(cancel_btn, QDialogButtonBox.ButtonRole.RejectRole)

        import_btn.clicked.connect(self._on_import)
        cancel_btn.clicked.connect(self.reject)
        layout.addWidget(btn_box)

    def _on_import(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Validation", "Profile name cannot be empty.")
            return

        token_payload = get_system_token()
        if not token_payload:
            QMessageBox.critical(
                self,
                "Import Error",
                "No active Antigravity credentials found on this machine to import.",
            )
            return

        try:
            profile = Profile.from_token_payload(name, token_payload)
            save_profile(profile)
            self.import_success.emit(profile.name)
            QMessageBox.information(
                self,
                "Import Complete",
                f"Imported credentials into profile '{profile.name}' ({profile.email}).",
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Import Error", f"Failed to import: {e}")


class ProfileListItemWidget(QWidget):
    """Custom compact card widget for a profile item in the roster list."""
    switched = pyqtSignal(str)

    def __init__(self, profile: Profile, is_active: bool, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.is_active = is_active
        self._setup_ui()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(2)

        name_layout = QHBoxLayout()
        name_layout.setSpacing(6)

        self.name_label = QLabel(self.profile.name)
        self.name_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        name_layout.addWidget(self.name_label)

        if self.is_active:
            active_badge = QLabel("ACTIVE")
            active_badge.setProperty("class", "badgeActive")
            name_layout.addWidget(active_badge)
        else:
            standby_badge = QLabel("STANDBY")
            standby_badge.setProperty("class", "badgeStandby")
            name_layout.addWidget(standby_badge)

        name_layout.addStretch()
        text_layout.addLayout(name_layout)

        email_label = QLabel(self.profile.email or "No email associated")
        email_label.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        text_layout.addWidget(email_label)

        layout.addLayout(text_layout, 1)

        if not self.is_active:
            self.switch_btn = QPushButton("Switch")
            self.switch_btn.setFixedWidth(64)
            self.switch_btn.clicked.connect(lambda: self.switched.emit(self.profile.name))
            layout.addWidget(self.switch_btn)


class ProfilesTab(QWidget):
    profile_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.profiles: list[Profile] = []
        self.active_profile_name: str | None = None
        self.selected_profile: Profile | None = None
        self._quotas_cache: list[dict] = []
        self._setup_ui()
        self.reload_profiles()

    def _setup_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # ---------------- Left Panel: Profiles Roster ----------------
        left_frame = QFrame()
        left_frame.setObjectName("card")
        left_layout = QVBoxLayout(left_frame)
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(10)

        # Roster Header
        header_layout = QHBoxLayout()
        roster_title = QLabel("Profiles Roster")
        roster_title.setObjectName("sectionHeader")
        header_layout.addWidget(roster_title)
        header_layout.addStretch()
        left_layout.addLayout(header_layout)

        # Search Bar
        search_layout = QHBoxLayout()
        search_icon = QLabel()
        search_icon.setPixmap(get_icon("search", COLOR_TEXT_MUTED, 16).pixmap(16, 16))
        search_layout.addWidget(search_icon)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter profiles (Ctrl+F)...")
        self.search_input.textChanged.connect(self._filter_profiles)
        search_layout.addWidget(self.search_input)
        left_layout.addLayout(search_layout)

        # Profiles List Widget
        self.list_widget = QListWidget()
        self.list_widget.setStyleSheet(f"""
            QListWidget {{
                background-color: transparent;
                border: 1px solid {COLOR_BORDER};
                border-radius: 4px;
            }}
            QListWidget::item {{
                border-bottom: 1px solid {COLOR_BORDER};
                padding: 0px;
            }}
            QListWidget::item:selected {{
                background-color: #243044;
            }}
        """)
        self.list_widget.currentRowChanged.connect(self._on_row_changed)
        left_layout.addWidget(self.list_widget, 1)

        # Bottom Roster Buttons
        action_layout = QHBoxLayout()
        action_layout.setSpacing(6)

        self.btn_add = QPushButton("New Login")
        self.btn_add.setIcon(get_icon("plus", "#FFFFFF", 14))
        self.btn_add.setObjectName("primaryBtn")
        self.btn_add.clicked.connect(self._open_login_dialog)
        action_layout.addWidget(self.btn_add)

        self.btn_import = QPushButton("Import Active")
        self.btn_import.setIcon(get_icon("download", COLOR_TEXT_MAIN, 14))
        self.btn_import.clicked.connect(self._open_import_dialog)
        action_layout.addWidget(self.btn_import)

        left_layout.addLayout(action_layout)
        splitter.addWidget(left_frame)

        # ---------------- Right Panel: Profile Inspector ----------------
        right_frame = QFrame()
        right_frame.setObjectName("card")
        self.right_layout = QVBoxLayout(right_frame)
        self.right_layout.setContentsMargins(14, 14, 14, 14)
        self.right_layout.setSpacing(14)

        # Inspector Title & Status
        self.detail_header_layout = QHBoxLayout()
        self.detail_name_label = QLabel("Select a Profile")
        self.detail_name_label.setObjectName("titleLabel")
        self.detail_header_layout.addWidget(self.detail_name_label)

        self.detail_active_badge = QLabel("")
        self.detail_active_badge.hide()
        self.detail_header_layout.addWidget(self.detail_active_badge)

        self.detail_header_layout.addStretch()
        self.right_layout.addLayout(self.detail_header_layout)

        self.detail_email_label = QLabel("")
        self.detail_email_label.setObjectName("mutedLabel")
        self.right_layout.addWidget(self.detail_email_label)

        # Action Buttons row
        self.actions_box = QHBoxLayout()
        self.actions_box.setSpacing(8)

        self.btn_set_active = QPushButton("Set as System Active")
        self.btn_set_active.setIcon(get_icon("check", "#000000", 14))
        self.btn_set_active.setObjectName("primaryBtn")
        self.btn_set_active.clicked.connect(self._set_active_clicked)
        self.actions_box.addWidget(self.btn_set_active)

        self.btn_rename = QPushButton("Rename")
        self.btn_rename.setIcon(get_icon("edit", COLOR_TEXT_MAIN, 14))
        self.btn_rename.clicked.connect(self._rename_profile_clicked)
        self.actions_box.addWidget(self.btn_rename)

        self.btn_delete = QPushButton("Delete")
        self.btn_delete.setIcon(get_icon("trash", COLOR_DANGER, 14))
        self.btn_delete.setObjectName("dangerBtn")
        self.btn_delete.clicked.connect(self._delete_profile_clicked)
        self.actions_box.addWidget(self.btn_delete)

        self.actions_box.addStretch()
        self.right_layout.addLayout(self.actions_box)

        # Credential Information Card
        cred_card = QFrame()
        cred_card.setObjectName("cardSubtle")
        cred_layout = QVBoxLayout(cred_card)
        cred_layout.setSpacing(8)

        cred_title = QLabel("Credential Health & Storage")
        cred_title.setObjectName("sectionHeader")
        cred_layout.addWidget(cred_title)

        cred_form = QFormLayout()
        cred_form.setSpacing(6)

        self.lbl_auth_method = QLabel("-")
        self.lbl_auth_method.setObjectName("codeLabel")
        cred_form.addRow("Auth Method:", self.lbl_auth_method)

        self.lbl_token_status = QLabel("-")
        self.lbl_token_status.setObjectName("codeLabel")
        cred_form.addRow("Token Status:", self.lbl_token_status)

        self.lbl_expiry = QLabel("-")
        self.lbl_expiry.setObjectName("codeLabel")
        cred_form.addRow("Token Expiration:", self.lbl_expiry)

        cred_layout.addLayout(cred_form)
        self.right_layout.addWidget(cred_card)

        # Model Quotas Preview in Profile Inspector
        quota_card = QFrame()
        quota_card.setObjectName("cardSubtle")
        quota_layout = QVBoxLayout(quota_card)
        quota_layout.setSpacing(8)

        quota_title = QLabel("Capacity & Model Quotas Preview")
        quota_title.setObjectName("sectionHeader")
        quota_layout.addWidget(quota_title)

        self.quota_preview_table = QTableWidget()
        self.quota_preview_table.setColumnCount(4)
        self.quota_preview_table.setHorizontalHeaderLabels(["Model", "Available", "Reset In", "Weekly"])
        self.quota_preview_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.quota_preview_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.quota_preview_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.quota_preview_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.quota_preview_table.verticalHeader().setVisible(False)
        self.quota_preview_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.quota_preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        quota_layout.addWidget(self.quota_preview_table)

        self.right_layout.addWidget(quota_card, 1)

        splitter.addWidget(right_frame)
        splitter.setStretchFactor(0, 35)
        splitter.setStretchFactor(1, 65)

        main_layout.addWidget(splitter)

    def reload_profiles(self):
        self.profiles = list_profiles()
        self.active_profile_name = get_active_profile()
        self._filter_profiles(self.search_input.text())

    def _filter_profiles(self, query: str = ""):
        self.list_widget.clear()
        query = query.lower().strip()

        matched_profiles = [
            p for p in self.profiles
            if not query or query in p.name.lower() or query in p.email.lower()
        ]

        active_idx = 0
        for i, p in enumerate(matched_profiles):
            item = QListWidgetItem(self.list_widget)
            is_active = (p.name == self.active_profile_name)
            if is_active:
                active_idx = i

            widget = ProfileListItemWidget(p, is_active)
            widget.switched.connect(self._do_switch)
            item.setSizeHint(widget.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, widget)

        if matched_profiles:
            self.list_widget.setCurrentRow(active_idx)
            self._update_inspector(matched_profiles[active_idx])
        else:
            self._clear_inspector()

    def _on_row_changed(self, row: int):
        if 0 <= row < self.list_widget.count():
            item = self.list_widget.item(row)
            widget = self.list_widget.itemWidget(item)
            if isinstance(widget, ProfileListItemWidget):
                self._update_inspector(widget.profile)

    def _update_inspector(self, profile: Profile):
        self.selected_profile = profile
        is_active = (profile.name == self.active_profile_name)

        self.detail_name_label.setText(profile.name)
        self.detail_email_label.setText(profile.email or "No email detected")

        if is_active:
            self.detail_active_badge.setText("ACTIVE PROFILE")
            self.detail_active_badge.setProperty("class", "badgeActive")
            self.detail_active_badge.show()
            self.btn_set_active.setEnabled(False)
            self.btn_set_active.setText("Currently Active")
        else:
            self.detail_active_badge.hide()
            self.btn_set_active.setEnabled(True)
            self.btn_set_active.setText("Set as System Active")

        # Credential status
        self.lbl_auth_method.setText(profile.auth_method.upper())
        is_exp = profile.is_expired()
        self.lbl_token_status.setText("EXPIRED" if is_exp else "VALID / ACTIVE")
        self.lbl_token_status.setStyleSheet(
            f"color: {COLOR_DANGER if is_exp else COLOR_ACCENT}; font-weight: bold;"
        )
        self.lbl_expiry.setText(profile.expiry or "Not specified")

        # Quota preview for this profile if cached
        self._populate_quota_preview(profile.name)

    def _clear_inspector(self):
        self.selected_profile = None
        self.detail_name_label.setText("No Profile Selected")
        self.detail_email_label.setText("")
        self.detail_active_badge.hide()
        self.btn_set_active.setEnabled(False)
        self.btn_rename.setEnabled(False)
        self.btn_delete.setEnabled(False)
        self.quota_preview_table.setRowCount(0)

    def update_quotas_cache(self, quotas_data: list[dict]):
        self._quotas_cache = quotas_data
        if self.selected_profile:
            self._populate_quota_preview(self.selected_profile.name)

    def _populate_quota_preview(self, profile_name: str):
        self.quota_preview_table.setRowCount(0)
        pdata = next((q for q in self._quotas_cache if q.get("profile") == profile_name), None)
        if not pdata or not pdata.get("models"):
            self.quota_preview_table.setRowCount(1)
            item = QTableWidgetItem("No quota data fetched yet. Press Refresh (F5).")
            item.setForeground(Qt.GlobalColor.darkGray)
            self.quota_preview_table.setItem(0, 0, item)
            return

        models = pdata.get("models", [])
        self.quota_preview_table.setRowCount(len(models))

        for row, m in enumerate(models):
            name_item = QTableWidgetItem(m["name"])
            pct = m.get("percentage", 0.0)

            pct_bar = QProgressBar()
            pct_bar.setRange(0, 100)
            pct_bar.setValue(int(pct))
            pct_bar.setFormat(f"{pct:.1f}%")
            pct_bar.setStyleSheet(get_progress_bar_qss(pct))

            reset_item = QTableWidgetItem(m.get("reset_str", "-"))
            reset_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            weekly_item = QTableWidgetItem(m.get("weekly_reset_str", "-"))
            weekly_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            self.quota_preview_table.setItem(row, 0, name_item)
            self.quota_preview_table.setCellWidget(row, 1, pct_bar)
            self.quota_preview_table.setItem(row, 2, reset_item)
            self.quota_preview_table.setItem(row, 3, weekly_item)

    def _do_switch(self, profile_name: str):
        try:
            switch_profile(profile_name, verbose=False)
            self.reload_profiles()
            self.profile_changed.emit()
        except Exception as e:
            QMessageBox.critical(self, "Switch Error", f"Could not switch profile:\n{e}")

    def _set_active_clicked(self):
        if self.selected_profile:
            self._do_switch(self.selected_profile.name)

    def _rename_profile_clicked(self):
        if not self.selected_profile:
            return
        old_name = self.selected_profile.name

        dialog = QDialog(self)
        dialog.setWindowTitle(f"Rename Profile '{old_name}'")
        layout = QVBoxLayout(dialog)
        layout.setSpacing(10)

        label = QLabel(f"Enter new name for profile '{old_name}':")
        layout.addWidget(label)

        new_name_input = QLineEdit()
        new_name_input.setText(old_name)
        layout.addWidget(new_name_input)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.ButtonRole.Ok | QDialogButtonBox.ButtonRole.Cancel
        )
        btn_box.accepted.connect(dialog.accept)
        btn_box.rejected.connect(dialog.reject)
        layout.addWidget(btn_box)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name = new_name_input.text().strip()
            if not new_name or new_name == old_name:
                return
            if rename_profile(old_name, new_name):
                self.reload_profiles()
                self.profile_changed.emit()
            else:
                QMessageBox.critical(self, "Rename Error", f"Failed to rename '{old_name}'.")

    def _delete_profile_clicked(self):
        if not self.selected_profile:
            return
        name = self.selected_profile.name

        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to permanently delete profile '{name}'?\n"
            "This will remove stored credentials for this account.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            delete_profile(name)
            self.reload_profiles()
            self.profile_changed.emit()

    def _open_login_dialog(self):
        dialog = LoginDialog(self)
        dialog.login_success.connect(lambda _: (self.reload_profiles(), self.profile_changed.emit()))
        dialog.exec()

    def _open_import_dialog(self):
        dialog = ImportDialog(self)
        dialog.import_success.connect(lambda _: (self.reload_profiles(), self.profile_changed.emit()))
        dialog.exec()
