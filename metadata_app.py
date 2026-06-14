"""Standalone metadata generator application."""
from __future__ import annotations

import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from config import load_config, save_config
from gemini_client import configure
from metadata_tab import MetadataTab
from styles import STYLESHEET


class MetadataAppWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Metadata Generator")
        self.setMinimumSize(1200, 760)

        self.config = load_config()
        self.app_state: dict = {
            "config": self.config,
            "gemini_model": None,
        }

        self._build_ui()
        self._apply_styles()
        self._load_gemini_settings()

    def _build_ui(self):
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(10)

        header_layout.addWidget(QLabel("Gemini API key:"))
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setPlaceholderText("Enter Gemini API key")
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setText(self.config.get("gemini_api_key", ""))
        header_layout.addWidget(self.api_key_edit, 1)

        self.btn_save_key = QPushButton("Save API key")
        self.btn_save_key.setObjectName("primary_btn")
        self.btn_save_key.clicked.connect(self._save_api_key)
        header_layout.addWidget(self.btn_save_key)

        self.btn_test_key = QPushButton("Test connection")
        self.btn_test_key.setObjectName("secondary_btn")
        self.btn_test_key.clicked.connect(self._test_api_key)
        header_layout.addWidget(self.btn_test_key)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-size:12px; color:#90A0B5;")
        header_layout.addWidget(self.status_label)

        layout.addWidget(header)

        self.metadata_tab = MetadataTab(self.app_state)
        layout.addWidget(self.metadata_tab, 1)

        self.setCentralWidget(central)

        self._build_menu()

    def _build_menu(self):
        menu_bar = self.menuBar()
        file_menu = menu_bar.addMenu("File")

        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

    def _apply_styles(self):
        self.setStyleSheet(STYLESHEET)

    def _load_gemini_settings(self):
        api_key = self.config.get("gemini_api_key", "").strip()
        if api_key:
            try:
                self.app_state["gemini_model"] = configure(api_key, self.config.get("gemini_model", "auto"))
                self.status_label.setText(f"Gemini configured with {self.app_state['gemini_model'].model_name}")
            except Exception as exc:
                self.app_state["gemini_model"] = None
                self.status_label.setText(f"API key configured but not validated: {exc}")

    def _save_api_key(self):
        api_key = self.api_key_edit.text().strip()
        if not api_key:
            QMessageBox.warning(self, "Invalid key", "Please enter a valid Gemini API key.")
            return

        self.config["gemini_api_key"] = api_key
        save_config(self.config)
        self._apply_api_key(api_key)

    def _test_api_key(self):
        api_key = self.api_key_edit.text().strip()
        if not api_key:
            QMessageBox.warning(self, "Invalid key", "Please enter a valid Gemini API key.")
            return

        try:
            self._apply_api_key(api_key)
            QMessageBox.information(
                self,
                "Connection successful",
                f"Gemini API key is valid. Using model {self.app_state['gemini_model'].model_name}.",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Connection failed", str(exc))

    def _apply_api_key(self, api_key: str):
        self.config["gemini_api_key"] = api_key
        self.config.setdefault("gemini_model", "auto")
        self.app_state["gemini_model"] = configure(api_key, self.config["gemini_model"])
        self.status_label.setText(f"Gemini configured with {self.app_state['gemini_model'].model_name}")


def main() -> int:
    app = QApplication(sys.argv)
    window = MetadataAppWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
