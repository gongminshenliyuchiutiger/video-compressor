import sys
import os
import platform
import subprocess

from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QListWidget, QFileDialog, QLabel, QProgressBar, QMessageBox,
                             QComboBox, QGroupBox, QMenu, QCheckBox, QLineEdit, QDoubleSpinBox)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QIcon, QDragEnterEvent, QDropEvent

from compressor import compress_video

import concurrent.futures

class WorkerThread(QThread):
    progress_update = pyqtSignal(int)
    item_finished = pyqtSignal(int, bool, str, int, int)  # index, success, message, orig_size, new_size
    all_finished = pyqtSignal()

    def __init__(self, items, compression_level, downsample=False, target_size_mb=0, custom_output_dir=None):
        super().__init__()
        self.items = items
        self.compression_level = compression_level
        self.downsample = downsample
        self.target_size_mb = target_size_mb
        self.custom_output_dir = custom_output_dir
        self.is_running = True
        self.executor = None

    def process_item(self, i, item):
        if not self.is_running:
            return

        input_path = item['path']
        filename = os.path.basename(input_path)
        base_name, _ = os.path.splitext(filename)
        output_filename = base_name + ".mp4" # Force mp4
        
        # Determine output path
        if self.custom_output_dir:
             output_dir = self.custom_output_dir
        else:
            directory = os.path.dirname(input_path)
            output_dir = os.path.join(directory, "output")
        
        try:
            os.makedirs(output_dir, exist_ok=True)
            output_path = os.path.join(output_dir, output_filename)
            
            # Map Compression Level to CRF
            # 0: Fast (Low Quality) -> CRF 28
            # 1: Standard (Balanced) -> CRF 23
            # 2: Max (High Quality) -> CRF 18
            crf_map = {0: 28, 1: 23, 2: 18}
            crf = crf_map.get(self.compression_level, 23)

            suc, msg, orig, new = compress_video(
                input_path, 
                output_path, 
                crf=crf, 
                target_size_mb=self.target_size_mb, 
                downscale=self.downsample
            )

            self.item_finished.emit(i, suc, msg, orig, new)
        except Exception as e:
            self.item_finished.emit(i, False, str(e), 0, 0)

    def run(self):
        total = len(self.items)
        # Use ThreadPoolExecutor for parallel processing
        # Adjust max_workers as needed, 4 is usually a safe default for I/O + CPU mix
        # FFmpeg is CPU heavy, so we limit strict parallelism to avoid freezing the system
        max_workers = min(os.cpu_count() or 2, 2) 
        
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            self.executor = executor
            futures = {executor.submit(self.process_item, i, item): i for i, item in enumerate(self.items)}
            
            completed_count = 0
            for future in concurrent.futures.as_completed(futures):
                if not self.is_running:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break
                
                completed_count += 1
                self.progress_update.emit(int(completed_count / total * 100))
        
        self.all_finished.emit()

    def stop(self):
        self.is_running = False
        if self.executor:
            self.executor.shutdown(wait=False, cancel_futures=True)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("影片壓縮工具 (Video Compressor)")
        self.resize(700, 650) # Taller for new options
        self.setAcceptDrops(True) # Enable Drag and Drop
        
        # Central Widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(15)

        # --- File Selection Area ---
        list_group = QGroupBox("影片列表 (Drag & Drop Video Files)") 
        list_layout = QVBoxLayout(list_group)

        self.file_list = QListWidget()
        self.file_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        list_layout.addWidget(self.file_list)

        # List Control Buttons
        list_btn_layout = QHBoxLayout()
        
        self.btn_add_files = QPushButton("加入檔案 (Add Files)") 
        self.btn_add_files.clicked.connect(self.add_files)
        list_btn_layout.addWidget(self.btn_add_files)
        
        self.btn_add_folder = QPushButton("加入資料夾 (Add Folder)") 
        self.btn_add_folder.clicked.connect(self.add_folder)
        list_btn_layout.addWidget(self.btn_add_folder)
        
        self.btn_remove = QPushButton("移除選取 (Remove)") 
        self.btn_remove.clicked.connect(self.remove_selected)
        list_btn_layout.addWidget(self.btn_remove)
        
        self.btn_clear = QPushButton("清空列表 (Clear All)") 
        self.btn_clear.clicked.connect(self.clear_all)
        list_btn_layout.addWidget(self.btn_clear)
        
        list_layout.addLayout(list_btn_layout)
        main_layout.addWidget(list_group)

        # --- Settings Area ---
        settings_group = QGroupBox("設定 (Settings)")
        settings_layout = QVBoxLayout(settings_group) 

        # Mode Selection
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("壓縮模式 (Mode):"))
        self.combo_level = QComboBox()
        self.combo_level.addItems(["快速壓縮 (Fast / Low Quality)", "標準均衡 (Balanced)", "高品質 (High Quality)"])
        self.combo_level.setCurrentIndex(1) # Default to Standard
        self.combo_level.setToolTip("快速: CRF 28\n標準: CRF 23\n高品質: CRF 18")
        mode_layout.addWidget(self.combo_level)
        
        self.chk_downsample = QCheckBox("縮小至 720p (Resize to 720p)")
        self.chk_downsample.setToolTip("若影片高於 720p，將縮小至 720p 以節省空間。\nScales down to 720p height if larger.")
        mode_layout.addWidget(self.chk_downsample)
        mode_layout.addStretch()
        settings_layout.addLayout(mode_layout)

        # Target Size Selection
        target_layout = QHBoxLayout()
        self.chk_target = QCheckBox("指定目標大小 (Target Size MB):")
        self.chk_target.setToolTip("若啟用，將自動計算位元率以達到目標大小 (可能犧牲畫質)。\nCalculates bitrate to fit target size.")
        self.chk_target.toggled.connect(self.toggle_target_spin)
        target_layout.addWidget(self.chk_target)

        self.spin_target = QDoubleSpinBox()
        self.spin_target.setRange(0.1, 5000.0)
        self.spin_target.setSingleStep(1.0)
        self.spin_target.setValue(10.0)
        self.spin_target.setEnabled(False) # Disabled by default
        self.spin_target.setSuffix(" MB")
        target_layout.addWidget(self.spin_target)
        
        target_layout.addStretch()
        settings_layout.addLayout(target_layout)
        
        # Output Directory Selection
        output_layout = QHBoxLayout()
        output_layout.addWidget(QLabel("輸出路徑 (Output):"))
        self.line_output = QLineEdit()
        self.line_output.setPlaceholderText("預設：原始資料夾下的 output (Default: Source/output)")
        self.line_output.setReadOnly(True)
        output_layout.addWidget(self.line_output)
        
        self.btn_browse_output = QPushButton("選擇 (Browse)")
        self.btn_browse_output.clicked.connect(self.browse_output)
        output_layout.addWidget(self.btn_browse_output)
        
        self.btn_reset_output = QPushButton("重置 (Reset)")
        self.btn_reset_output.clicked.connect(self.reset_output)
        output_layout.addWidget(self.btn_reset_output)
        
        settings_layout.addLayout(output_layout)

        main_layout.addWidget(settings_group)

        # --- Action Area ---
        action_layout = QVBoxLayout()
        
        btn_layout = QHBoxLayout()
        self.btn_compress = QPushButton("開始壓縮 (Start Compression)")
        self.btn_compress.setObjectName("btn_action") # For styling
        self.btn_compress.clicked.connect(self.start_compression)
        btn_layout.addWidget(self.btn_compress)
        
        self.btn_cancel = QPushButton("取消 (Cancel)")
        self.btn_cancel.setObjectName("btn_cancel")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.clicked.connect(self.cancel_compression)
        btn_layout.addWidget(self.btn_cancel)
        
        action_layout.addLayout(btn_layout)

        # Apply Modern Styles
        self.setStyleSheet("""
            QWidget {
                font-family: 'Segoe UI', sans-serif;
                font-size: 14px;
            }
            QGroupBox {
                font-weight: bold;
                border: 1px solid #ccc;
                border-radius: 6px;
                margin-top: 6px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 3px;
            }
            QPushButton {
                padding: 6px 12px;
                border: 1px solid #bbb;
                border-radius: 4px;
                background-color: #f0f0f0;
            }
            QPushButton:hover {
                background-color: #e0e0e0;
            }
            QPushButton#btn_action {
                background-color: #0078d7;
                color: white;
                font-weight: bold;
                padding: 10px;
                font-size: 16px;
                border: none;
            }
            QPushButton#btn_action:hover {
                background-color: #0063b1;
            }
            QPushButton#btn_action:disabled {
                background-color: #cccccc;
            }
            QPushButton#btn_cancel {
                background-color: #d9534f;
                color: white;
                font-weight: bold;
                padding: 10px;
                font-size: 16px;
                border: none;
            }
            QPushButton#btn_cancel:hover {
                background-color: #c9302c;
            }
            QPushButton#btn_cancel:disabled {
                background-color: #e0e0e0;
                color: #aaa;
            }
            QProgressBar {
                border: 1px solid #bbb;
                border-radius: 4px;
                text-align: center;
            }
            QProgressBar::chunk {
                background-color: #0078d7;
            }
            QListWidget {
                border: 1px solid #ccc;
                border-radius: 4px;
            }
            QLineEdit {
                padding: 4px;
                border: 1px solid #ccc;
                border-radius: 4px;
            }
        """)

        # Progress
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        action_layout.addWidget(self.progress_bar)
        
        status_layout = QHBoxLayout()
        self.status_label = QLabel("就緒 (Ready)")
        status_layout.addWidget(self.status_label)
        
        status_layout.addStretch()
        
        self.btn_open_output = QPushButton("開啟輸出資料夾")
        self.btn_open_output.setEnabled(False) # Default disabled
        self.btn_open_output.clicked.connect(self.open_last_output_folder)
        status_layout.addWidget(self.btn_open_output)

        action_layout.addLayout(status_layout)
        main_layout.addLayout(action_layout)

        # Copyright Label
        self.copyright_label = QLabel("Copyright © Liyuchiutiger Gongminshen")
        self.copyright_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.copyright_label.setStyleSheet("color: gray; font-size: 10px; margin-top: 5px;")
        main_layout.addWidget(self.copyright_label)

        # Data
        self.files_data = [] 
        self.last_output_dir = None
        self.custom_output_dir = None
        self.video_extensions = ('.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv', '.webm', '.m4v')

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        for f in files:
            if os.path.isfile(f) and f.lower().endswith(self.video_extensions):
                self._add_single_file(f)
            elif os.path.isdir(f):
                self._add_folder_recursive(f)

    def _add_single_file(self, path):
        if path not in [x['path'] for x in self.files_data]:
            self.files_data.append({'path': path})
            self.file_list.addItem(path)

    def _add_folder_recursive(self, folder_path):
        for root, dirs, files in os.walk(folder_path):
            # Skip output folders
            if os.path.basename(root) == "output":
                continue
            for file in files:
                if file.lower().endswith(self.video_extensions):
                    self._add_single_file(os.path.join(root, file))

    def add_files(self):
        filter_str = "Video Files (*.mp4 *.avi *.mov *.mkv *.flv *.wmv *.webm *.m4v);;All Files (*)"
        files, _ = QFileDialog.getOpenFileNames(self, "選擇影片檔案", "", filter_str)
        if files:
            for f in files:
                self._add_single_file(f)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "選擇資料夾")
        if folder:
            self._add_folder_recursive(folder)

    def remove_selected(self):
        # Need to remove items from back to front to avoid index shifting issues
        selected_items = self.file_list.selectedItems()
        if not selected_items:
            return
            
        # Map items to rows
        rows_to_remove = sorted([self.file_list.row(item) for item in selected_items], reverse=True)
        
        for row in rows_to_remove:
            self.file_list.takeItem(row)
            self.files_data.pop(row)

    def clear_all(self):
        self.file_list.clear()
        self.files_data = []

    def browse_output(self):
        folder = QFileDialog.getExistingDirectory(self, "選擇輸出資料夾 (Select Output Folder)")
        if folder:
            self.custom_output_dir = folder
            self.line_output.setText(folder)

    def reset_output(self):
        self.custom_output_dir = None
        self.line_output.clear()

    def cancel_compression(self):
        if hasattr(self, 'thread') and self.thread.isRunning():
            self.thread.stop()
            self.status_label.setText("正在取消... (Cancelling...)")
            self.btn_cancel.setEnabled(False)

    def toggle_target_spin(self, checked):
        self.spin_target.setEnabled(checked)

    def start_compression(self):
        if not self.files_data:
            QMessageBox.warning(self, "提示", "請先加入檔案！ (Please add files first!)") 
            return

        self.toggle_interface(False)
        self.progress_bar.setValue(0)
        self.status_label.setText("正在壓縮... (Compressing...)")
        self.btn_open_output.setEnabled(False)
        self.btn_cancel.setEnabled(True) # Enable Cancel
        self.last_output_dir = None # Reset

        # Get Compression Level
        level = self.combo_level.currentIndex()
        downsample = self.chk_downsample.isChecked()
        
        target_size = 0
        if self.chk_target.isChecked():
            target_size = self.spin_target.value()

        self.thread = WorkerThread(self.files_data, level, downsample, target_size, self.custom_output_dir)
        self.thread.progress_update.connect(self.progress_bar.setValue)
        self.thread.item_finished.connect(self.on_item_finished)
        self.thread.all_finished.connect(self.on_all_finished)
        self.thread.start()

    def toggle_interface(self, enabled):
        self.btn_add_files.setEnabled(enabled)
        self.btn_add_folder.setEnabled(enabled)
        self.btn_remove.setEnabled(enabled)
        self.btn_clear.setEnabled(enabled)
        self.btn_compress.setEnabled(enabled)
        self.combo_level.setEnabled(enabled)
        self.chk_downsample.setEnabled(enabled)
        self.chk_target.setEnabled(enabled)
        self.spin_target.setEnabled(enabled and self.chk_target.isChecked())
        self.file_list.setEnabled(enabled)
        self.btn_browse_output.setEnabled(enabled)
        self.btn_reset_output.setEnabled(enabled)
        
        # Cancel button is inverse
        self.btn_cancel.setEnabled(not enabled)

    def format_size(self, size_bytes):
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        else:
            return f"{size_bytes / (1024 * 1024):.1f} MB"

    def on_item_finished(self, index, success, message, orig_size, new_size):
        item = self.file_list.item(index)
        original_path = self.files_data[index]['path']
        
        if success:
            str_orig = self.format_size(orig_size)
            str_new = self.format_size(new_size)
            item.setText(f"[完成 Done] {original_path} ({str_orig} -> {str_new})") 
            item.setForeground(Qt.GlobalColor.darkGreen)
            
            # Store output dir for "Open Folder" button logic
            # We assume the last successful compression's output dir is relevant
            directory = os.path.dirname(original_path)
            self.last_output_dir = os.path.join(directory, "output")
        else:
            item.setText(f"[失敗 Failed] {original_path} - {message}") 
            item.setForeground(Qt.GlobalColor.red)

    def on_all_finished(self):
        self.status_label.setText("壓縮完成！ (Completed!)")
        self.toggle_interface(True)
        
        if self.last_output_dir and os.path.exists(self.last_output_dir):
            self.btn_open_output.setEnabled(True)
        
        QMessageBox.information(self, "完成", "所有任務已完成。\nAll tasks completed.")

    def open_last_output_folder(self):
        if self.last_output_dir and os.path.exists(self.last_output_dir):
            if platform.system() == "Windows":
                os.startfile(self.last_output_dir)
            elif platform.system() == "Darwin":  # macOS
                subprocess.call(["open", self.last_output_dir])
            else:  # Linux
                subprocess.call(["xdg-open", self.last_output_dir])
        else:
            QMessageBox.warning(self, "錯誤", "找不到輸出資料夾。\nOutput folder not found.")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
