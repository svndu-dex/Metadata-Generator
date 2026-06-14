"""
Metadata Generator Tab
Generate metadata previews in bulk, review them, then write to EXIF/IPTC.
"""
from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QDragEnterEvent, QDropEvent, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from workers import MetadataWorker

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tiff", ".tif", ".webp"}


class DropZone(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setObjectName("drop_zone")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(140)
        self._callback = None

        inner = QVBoxLayout(self)
        inner.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Drop images or folders here")
        title.setObjectName("drop_zone_title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel("JPG · PNG · TIFF or use Add Files / Add Folder above")
        subtitle.setObjectName("drop_zone_sub")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        inner.addWidget(title)
        inner.addWidget(subtitle)

    def set_callback(self, fn):
        self._callback = fn

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        paths = []
        for url in event.mimeData().urls():
            local = url.toLocalFile()
            if os.path.isdir(local):
                for file_path in Path(local).rglob("*"):
                    if file_path.suffix.lower() in IMAGE_EXTS:
                        paths.append(str(file_path))
            elif Path(local).suffix.lower() in IMAGE_EXTS:
                paths.append(local)
        if paths and self._callback:
            self._callback(paths)


class MetadataTab(QWidget):
    def __init__(self, app_state: dict, parent=None):
        super().__init__(parent)
        self.app_state = app_state
        self.image_paths: list[str] = []
        self.results: dict[str, dict] = {}
        self.worker = None
        self.worker_mode = "preview"
        self.last_csv_path = ""
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        topbar = QWidget()
        topbar.setFixedHeight(60)
        topbar.setStyleSheet("border-bottom: 1px solid #263244;")
        tb = QHBoxLayout(topbar)
        tb.setContentsMargins(20, 0, 20, 0)

        title_block = QVBoxLayout()
        title_block.setSpacing(2)
        title = QLabel("Metadata generator")
        title.setObjectName("page_title")
        subtitle = QLabel("Generate, preview, and export SEO metadata with image copies and CSV output")
        subtitle.setObjectName("page_sub")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        tb.addLayout(title_block)
        tb.addStretch()

        self.btn_add_files = QPushButton("Add files")
        self.btn_add_files.setObjectName("secondary_btn")
        self.btn_add_folder = QPushButton("Add folder")
        self.btn_add_folder.setObjectName("secondary_btn")
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setObjectName("secondary_btn")
        self.btn_remove = QPushButton("Remove selected")
        self.btn_remove.setObjectName("secondary_btn")
        self.btn_remove.setEnabled(False)
        self.btn_run = QPushButton("Preview metadata")
        self.btn_run.setObjectName("primary_btn")
        self.btn_apply = QPushButton("Apply metadata")
        self.btn_apply.setObjectName("secondary_btn")
        self.btn_apply.setEnabled(False)
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.setObjectName("danger_btn")
        self.btn_stop.setVisible(False)

        for btn in [
            self.btn_add_files,
            self.btn_add_folder,
            self.btn_clear,
            self.btn_remove,
            self.btn_run,
            self.btn_apply,
            self.btn_stop,
        ]:
            tb.addWidget(btn)

        root.addWidget(topbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(16, 16, 8, 16)
        lv.setSpacing(10)

        self.drop_zone = DropZone()
        self.drop_zone.set_callback(self.add_images)
        lv.addWidget(self.drop_zone)

        output_row = QHBoxLayout()
        output_lbl = QLabel("Output folder:")
        output_lbl.setStyleSheet("font-size:12px; color:#90A0B5;")
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("Leave blank to create a metadata_output folder beside each source batch")
        self.output_edit.setText(self.app_state.get("config", {}).get("output_folder", ""))
        self.btn_output = QPushButton("Browse")
        self.btn_output.setObjectName("secondary_btn")
        output_row.addWidget(output_lbl)
        output_row.addWidget(self.output_edit, 1)
        output_row.addWidget(self.btn_output)
        lv.addLayout(output_row)

        self.auto_apply_check = QCheckBox("Auto apply metadata when images are added")
        self.auto_apply_check.setChecked(True)
        self.auto_apply_check.setStyleSheet("font-size:12px; color:#D7E0EA;")
        lv.addWidget(self.auto_apply_check)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("font-size:11px; color:#90A0B5;")
        lv.addWidget(self.progress_bar)
        lv.addWidget(self.progress_label)

        self.file_list = QListWidget()
        self.file_list.setAlternatingRowColors(False)
        self.file_list.currentRowChanged.connect(self._on_list_select)
        lv.addWidget(self.file_list)

        self.count_label = QLabel("0 images")
        self.count_label.setStyleSheet("font-size:11px; color:#90A0B5;")
        lv.addWidget(self.count_label)

        splitter.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 16, 16, 16)
        rv.setSpacing(12)

        self.preview_tabs = QTabWidget()
        self.preview_tabs.setStyleSheet(
            """
            QTabBar::tab {
                padding: 8px 20px;
                font-size: 13px;
                color: #90A0B5;
                border: none;
                border-bottom: 2px solid transparent;
                background: transparent;
            }
            QTabBar::tab:selected {
                color: #F4F7FB;
                border-bottom: 2px solid #58A6FF;
                font-weight: 500;
            }
            QTabWidget::pane { border: none; border-top: 1px solid #263244; }
            """
        )

        image_preview_scroll = QScrollArea()
        image_preview_scroll.setWidgetResizable(True)
        image_preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        image_inner = QWidget()
        image_layout = QVBoxLayout(image_inner)
        image_layout.setContentsMargins(0, 12, 0, 0)
        image_layout.setSpacing(12)

        self.preview_title = QLabel("Select an image to preview metadata")
        self.preview_title.setObjectName("page_sub")
        image_layout.addWidget(self.preview_title)

        self.thumb_label = QLabel()
        self.thumb_label.setFixedHeight(220)
        self.thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumb_label.setStyleSheet("background:#121924; border:1px solid #263244; border-radius:8px;")
        image_layout.addWidget(self.thumb_label)

        panel = QGroupBox()
        panel.setStyleSheet(
            "QGroupBox { background:#141C27; border:1px solid #263244; border-radius:10px; padding:12px; }"
        )
        pv = QVBoxLayout(panel)
        pv.setSpacing(10)

        title_lbl = QLabel("Title (0/200)")
        title_lbl.setObjectName("meta_label")
        self.title_lbl = title_lbl
        self.title_edit = QLineEdit()
        self.title_edit.setReadOnly(True)
        self.title_edit.setPlaceholderText("—")

        desc_lbl = QLabel("Description (0/100)")
        desc_lbl.setObjectName("meta_label")
        self.desc_lbl = desc_lbl
        self.desc_edit = QTextEdit()
        self.desc_edit.setReadOnly(True)
        self.desc_edit.setFixedHeight(70)
        self.desc_edit.setPlaceholderText("—")

        cat_lbl = QLabel("Category")
        cat_lbl.setObjectName("meta_label")
        self.cat_edit = QLineEdit()
        self.cat_edit.setReadOnly(True)
        self.cat_edit.setPlaceholderText("—")

        kw_lbl = QLabel("Keywords (0/50)")
        kw_lbl.setObjectName("meta_label")
        self.kw_lbl = kw_lbl
        self.kw_edit = QTextEdit()
        self.kw_edit.setReadOnly(True)
        self.kw_edit.setFixedHeight(100)
        self.kw_edit.setPlaceholderText("—")

        status_lbl = QLabel("Status")
        status_lbl.setObjectName("meta_label")
        self.status_lbl = QLabel("—")
        self.status_lbl.setStyleSheet("font-size:12px; color:#90A0B5;")

        for widget in [
            title_lbl,
            self.title_edit,
            desc_lbl,
            self.desc_edit,
            cat_lbl,
            self.cat_edit,
            kw_lbl,
            self.kw_edit,
            status_lbl,
            self.status_lbl,
        ]:
            pv.addWidget(widget)

        self.btn_rerun = QPushButton("Refresh this preview")
        self.btn_rerun.setObjectName("secondary_btn")
        self.btn_rerun.setEnabled(False)
        pv.addWidget(self.btn_rerun)

        image_layout.addWidget(panel)
        image_layout.addStretch()
        image_preview_scroll.setWidget(image_inner)

        bulk_preview = QWidget()
        bulk_layout = QVBoxLayout(bulk_preview)
        bulk_layout.setContentsMargins(0, 12, 0, 0)
        bulk_layout.setSpacing(10)

        bulk_hint = QLabel("Review generated metadata here. Applied items export metadata-ready files and a CSV manifest.")
        bulk_hint.setWordWrap(True)
        bulk_hint.setStyleSheet(
            "font-size:12px; color:#90A0B5; background:#141C27; "
            "border:1px solid #263244; border-radius:8px; padding:10px;"
        )
        bulk_layout.addWidget(bulk_hint)

        bulk_actions = QHBoxLayout()
        bulk_actions.addStretch()
        self.btn_bulk_remove = QPushButton("Remove selected")
        self.btn_bulk_remove.setObjectName("secondary_btn")
        self.btn_bulk_remove.setEnabled(False)
        bulk_actions.addWidget(self.btn_bulk_remove)
        bulk_layout.addLayout(bulk_actions)

        self.bulk_table = QTableWidget(0, 6)
        self.bulk_table.setHorizontalHeaderLabels(["Preview", "Image", "Title", "Category", "Keywords", "Status"])
        self.bulk_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.bulk_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.bulk_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.bulk_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.bulk_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.bulk_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.bulk_table.verticalHeader().setVisible(False)
        self.bulk_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.bulk_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.bulk_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.bulk_table.itemSelectionChanged.connect(self._sync_table_to_list)
        bulk_layout.addWidget(self.bulk_table, 1)

        self.preview_tabs.addTab(image_preview_scroll, "Image preview")
        self.preview_tabs.addTab(bulk_preview, "Bulk preview")
        rv.addWidget(self.preview_tabs, 1)

        splitter.addWidget(right)
        splitter.setSizes([320, 560])
        root.addWidget(splitter, 1)

        self.btn_add_files.clicked.connect(self._pick_files)
        self.btn_add_folder.clicked.connect(self._pick_folder)
        self.btn_clear.clicked.connect(self._clear)
        self.btn_remove.clicked.connect(self._remove_selected)
        self.btn_run.clicked.connect(self._run_preview)
        self.btn_apply.clicked.connect(self._apply_all)
        self.btn_stop.clicked.connect(self._stop)
        self.btn_rerun.clicked.connect(self._rerun_selected)
        self.btn_bulk_remove.clicked.connect(self._remove_selected)
        self.btn_output.clicked.connect(self._pick_output_folder)
        self.output_edit.editingFinished.connect(self._save_output_folder)

    def add_images(self, paths: list[str]):
        existing = set(self.image_paths)
        new = [path for path in paths if path not in existing]
        self.image_paths.extend(new)
        for path in new:
            item = QListWidgetItem(f"  {Path(path).name}")
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.file_list.addItem(item)
            self._add_bulk_row(path)
        self._update_count_label()
        self._update_action_buttons()

        if self.file_list.currentRow() < 0 and self.file_list.count() > 0:
            self.file_list.setCurrentRow(0)

        if new and self.auto_apply_check.isChecked():
            self._start_auto_apply(new)

    def _pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select images", "", "Images (*.jpg *.jpeg *.png *.tiff *.tif *.webp)"
        )
        if paths:
            self.add_images(paths)

    def _pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select folder")
        if folder:
            paths = [str(path) for path in Path(folder).rglob("*") if path.suffix.lower() in IMAGE_EXTS]
            self.add_images(paths)

    def _pick_output_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select output folder", self.output_edit.text().strip())
        if folder:
            self.output_edit.setText(folder)
            self._save_output_folder()

    def _save_output_folder(self):
        folder = self.output_edit.text().strip()
        cfg = self.app_state.setdefault("config", {})
        cfg["output_folder"] = folder
        try:
            from config import save_config

            save_config(cfg)
        except Exception:
            pass

    def _current_output_folder(self) -> str:
        return self.output_edit.text().strip()

    def _update_count_label(self):
        count = len(self.image_paths)
        self.count_label.setText(f"{count} image{'s' if count != 1 else ''}")

    def _update_action_buttons(self):
        has_selection = self.file_list.currentRow() >= 0 or self.bulk_table.currentRow() >= 0
        self.btn_remove.setEnabled(has_selection)
        self.btn_bulk_remove.setEnabled(has_selection)
        self.btn_apply.setEnabled(any(not result.get("error") for result in self.results.values()))

    def _clear(self):
        self.image_paths.clear()
        self.results.clear()
        self.file_list.clear()
        self.bulk_table.setRowCount(0)
        self._update_count_label()
        self._clear_preview()
        self._update_action_buttons()

    def _clear_preview(self):
        self.thumb_label.clear()
        self.title_edit.clear()
        self.desc_edit.clear()
        self.cat_edit.clear()
        self.kw_edit.clear()
        self.title_lbl.setText("Title (0/200)")
        self.desc_lbl.setText("Description (0/100)")
        self.kw_lbl.setText("Keywords (0/50)")
        self.status_lbl.setText("—")
        self.status_lbl.setStyleSheet("font-size:12px; color:#90A0B5;")
        self.btn_rerun.setEnabled(False)
        self.preview_title.setText("Select an image to preview metadata")

    def _update_preview_counts(self, title: str, description: str, keywords: list[str]):
        self.title_lbl.setText(f"Title ({len(title)}/200)")
        self.desc_lbl.setText(f"Description ({len(description)}/100)")
        self.kw_lbl.setText(f"Keywords ({len(keywords)}/50)")

    def _add_bulk_row(self, path: str):
        row = self.bulk_table.rowCount()
        self.bulk_table.insertRow(row)
        self.bulk_table.setRowHeight(row, 72)

        thumb = QLabel()
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setStyleSheet("background:#121924; border:1px solid #263244; border-radius:6px;")
        thumb.setFixedSize(72, 56)
        pixmap = QPixmap(path)
        if not pixmap.isNull():
            thumb.setPixmap(
                pixmap.scaled(
                    64,
                    48,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            thumb.setText("N/A")
        self.bulk_table.setCellWidget(row, 0, thumb)

        image_item = QTableWidgetItem(Path(path).name)
        image_item.setData(Qt.ItemDataRole.UserRole, path)
        self.bulk_table.setItem(row, 1, image_item)
        self.bulk_table.setItem(row, 2, QTableWidgetItem("—"))
        self.bulk_table.setItem(row, 3, QTableWidgetItem("—"))
        self.bulk_table.setItem(row, 4, QTableWidgetItem("0"))
        self.bulk_table.setItem(row, 5, QTableWidgetItem("pending"))

    def _set_bulk_row(self, path: str, meta: dict):
        try:
            row = self.image_paths.index(path)
        except ValueError:
            return

        self.bulk_table.item(row, 2).setText(meta.get("title", "") or "—")
        self.bulk_table.item(row, 3).setText(meta.get("category", "") or "—")
        self.bulk_table.item(row, 4).setText(str(len(meta.get("keywords", []))))

        status_item = self.bulk_table.item(row, 5)
        if meta.get("error"):
            status_item.setText("preview error")
            status_item.setForeground(QColor("#E24B4A"))
        elif meta.get("applied"):
            status_item.setText("written")
            status_item.setForeground(QColor("#9DDB87"))
        elif meta.get("write_error"):
            status_item.setText("write error")
            status_item.setForeground(QColor("#E24B4A"))
        else:
            status_item.setText("ready")
            status_item.setForeground(QColor("#58A6FF"))

    def _remove_selected(self):
        row = self.file_list.currentRow()
        if row < 0:
            row = self.bulk_table.currentRow()
        if row < 0 or row >= len(self.image_paths):
            return

        removed_path = self.image_paths.pop(row)
        self.results.pop(removed_path, None)
        self.file_list.takeItem(row)
        self.bulk_table.removeRow(row)
        self._update_count_label()

        if not self.image_paths:
            self.bulk_table.clearSelection()
            self._clear_preview()
            self._update_action_buttons()
            return

        next_row = min(row, len(self.image_paths) - 1)
        self.file_list.setCurrentRow(next_row)
        self._update_action_buttons()

    def _sync_table_to_list(self):
        row = self.bulk_table.currentRow()
        if row >= 0 and row != self.file_list.currentRow():
            self.file_list.setCurrentRow(row)
        self._update_action_buttons()

    def _on_list_select(self, row: int):
        if row < 0 or row >= len(self.image_paths):
            self.bulk_table.clearSelection()
            self._clear_preview()
            self._update_action_buttons()
            return

        if row != self.bulk_table.currentRow():
            self.bulk_table.blockSignals(True)
            self.bulk_table.selectRow(row)
            self.bulk_table.blockSignals(False)

        path = self.image_paths[row]
        self.preview_title.setText(Path(path).name)

        pixmap = QPixmap(path)
        if not pixmap.isNull():
            pixmap = pixmap.scaled(520, 210, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            self.thumb_label.setPixmap(pixmap)
        else:
            self.thumb_label.setText("No preview")

        result = self.results.get(path)
        if result:
            title = result.get("title", "")
            description = result.get("description", "")
            keywords = result.get("keywords", [])
            self.title_edit.setText(title)
            self.desc_edit.setText(description)
            self.cat_edit.setText(result.get("category", ""))
            self.kw_edit.setText(", ".join(keywords))
            self._update_preview_counts(title, description, keywords)
            if result.get("error"):
                self.status_lbl.setText(f"Error: {result['error']}")
                self.status_lbl.setStyleSheet("font-size:12px; color:#FFB3B0;")
            elif result.get("applied"):
                output_path = result.get("output_path", "") or path
                self.status_lbl.setText(f"Written to {output_path} with {len(keywords)} keywords")
                self.status_lbl.setStyleSheet("font-size:12px; color:#9DDB87;")
            elif result.get("write_error"):
                self.status_lbl.setText(f"Write error: {result['write_error']}")
                self.status_lbl.setStyleSheet("font-size:12px; color:#FFB3B0;")
            else:
                self.status_lbl.setText(f"Preview ready with {len(keywords)} keywords")
                self.status_lbl.setStyleSheet("font-size:12px; color:#58A6FF;")
        else:
            self.title_edit.clear()
            self.desc_edit.clear()
            self.cat_edit.clear()
            self.kw_edit.clear()
            self._update_preview_counts("", "", [])
            self.status_lbl.setText("Not processed yet")
            self.status_lbl.setStyleSheet("font-size:12px; color:#90A0B5;")

        self.btn_rerun.setEnabled(True)
        self._update_action_buttons()

    def _run_preview(self):
        model = self.app_state.get("gemini_model")
        if not model:
            QMessageBox.warning(self, "API not configured", "Please add your Gemini API key in API Settings first.")
            return
        if not self.image_paths:
            QMessageBox.information(self, "No images", "Add some images first.")
            return

        if self.file_list.currentRow() < 0 and self.file_list.count() > 0:
            self.file_list.setCurrentRow(0)

        self.worker_mode = "preview"
        self.worker = MetadataWorker(self.image_paths, model, 50, apply_metadata=False)
        self.worker.progress.connect(self._on_progress)
        self.worker.result.connect(self._on_result)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

        self.btn_run.setEnabled(False)
        self.btn_apply.setEnabled(False)
        self.btn_stop.setVisible(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(self.image_paths))
        self.progress_bar.setValue(0)
        self.progress_label.setText("Generating metadata preview for selected images...")
        self.preview_tabs.setCurrentIndex(1)

    def _apply_all(self):
        model = self.app_state.get("gemini_model")
        if not model:
            QMessageBox.warning(self, "API not configured", "Please add your Gemini API key in API Settings first.")
            return

        ready_paths = [path for path in self.image_paths if self.results.get(path) and not self.results[path].get("error")]
        if not ready_paths:
            QMessageBox.information(self, "No preview", "Generate preview metadata for your images first.")
            return

        reply = QMessageBox.question(
            self,
            "Apply metadata",
            f"This will write metadata for {len(ready_paths)} image files and create a CSV manifest. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        self.worker_mode = "apply"
        self.worker = MetadataWorker(
            ready_paths,
            model,
            50,
            apply_metadata=True,
            preview_results=self.results,
            output_folder=self._current_output_folder(),
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.result.connect(self._on_result)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

        self.btn_run.setEnabled(False)
        self.btn_apply.setEnabled(False)
        self.btn_stop.setVisible(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(ready_paths))
        self.progress_bar.setValue(0)
        self.progress_label.setText("Writing metadata and exporting CSV...")
        self.preview_tabs.setCurrentIndex(1)

    def _stop(self):
        if self.worker:
            self.worker.cancel()

    def _rerun_selected(self):
        row = self.file_list.currentRow()
        if row < 0:
            return

        model = self.app_state.get("gemini_model")
        if not model:
            QMessageBox.warning(self, "API not configured", "Please add your Gemini API key in API Settings first.")
            return

        path = self.image_paths[row]

        self.worker_mode = "preview"
        self.worker = MetadataWorker([path], model, 50, apply_metadata=False)
        self.worker.result.connect(self._on_result)
        self.worker.finished.connect(lambda: self._on_list_select(row))
        self.worker.start()
        self.status_lbl.setText("Refreshing preview...")

    def _start_auto_apply(self, paths: list[str]):
        model = self.app_state.get("gemini_model")
        if not model:
            self.progress_label.setText("Images added. Add your Gemini API key in API Settings to auto-apply metadata.")
            return
        if self.worker and self.worker.isRunning():
            self.progress_label.setText("Images added. Auto-apply will wait until the current task finishes.")
            return

        self.worker_mode = "auto_apply"
        self.worker = MetadataWorker(
            paths,
            model,
            50,
            apply_metadata=True,
            preview_results=self.results,
            output_folder=self._current_output_folder(),
        )
        self.worker.progress.connect(self._on_progress)
        self.worker.result.connect(self._on_result)
        self.worker.finished.connect(self._on_finished)
        self.worker.start()

        self.btn_run.setEnabled(False)
        self.btn_apply.setEnabled(False)
        self.btn_stop.setVisible(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(len(paths))
        self.progress_bar.setValue(0)
        self.progress_label.setText("Generating and applying metadata for new images...")
        self.preview_tabs.setCurrentIndex(1)

    def _on_progress(self, current: int, total: int, filename: str):
        self.progress_bar.setValue(current)
        action = "Previewing" if self.worker_mode == "preview" else "Applying"
        self.progress_label.setText(f"{action} {current}/{total}: {filename}")

        row = current - 1
        if self.worker_mode == "apply":
            for index, path in enumerate(self.image_paths):
                if Path(path).name == filename:
                    row = index
                    break

        if 0 <= row < self.file_list.count():
            item = self.file_list.item(row)
            item.setText(f"  {action}  {filename}")
            item.setForeground(QColor("#BA7517"))

    def _on_result(self, path: str, meta: dict):
        self.results[path] = meta
        self._set_bulk_row(path, meta)

        try:
            row = self.image_paths.index(path)
            item = self.file_list.item(row)
            name = Path(path).name
            if meta.get("error"):
                item.setText(f"  Error  {name}")
                item.setForeground(QColor("#E24B4A"))
            elif meta.get("applied"):
                item.setText(f"  Written  {name}")
                item.setForeground(QColor("#9DDB87"))
            elif meta.get("write_error"):
                item.setText(f"  Write error  {name}")
                item.setForeground(QColor("#E24B4A"))
            else:
                item.setText(f"  Ready  {name}")
                item.setForeground(QColor("#58A6FF"))
        except ValueError:
            return

        if self.file_list.currentRow() == row:
            self._on_list_select(row)

    def _on_finished(self):
        self.btn_run.setEnabled(True)
        self.btn_stop.setVisible(False)
        self.last_csv_path = getattr(self.worker, "csv_path_written", "") if self.worker else ""
        csv_error = getattr(self.worker, "csv_error", "") if self.worker else ""

        if self.worker_mode == "preview":
            ready = sum(1 for path, result in self.results.items() if path in self.image_paths and result and not result.get("error"))
            self.progress_label.setText(
                f"Preview ready for {ready}/{len(self.image_paths)} images. Review them in Bulk preview, then click Apply metadata."
            )
        else:
            written = sum(1 for path, result in self.results.items() if path in self.image_paths and result.get("applied"))
            if self.last_csv_path:
                self.progress_label.setText(
                    f"Metadata written to {written} image{'s' if written != 1 else ''}. CSV saved to {self.last_csv_path}."
                )
            elif csv_error:
                self.progress_label.setText(
                    f"Metadata written to {written} image{'s' if written != 1 else ''}, but CSV export failed: {csv_error}"
                )
            else:
                self.progress_label.setText(f"Metadata written to {written} image{'s' if written != 1 else ''}.")

        self._update_action_buttons()
