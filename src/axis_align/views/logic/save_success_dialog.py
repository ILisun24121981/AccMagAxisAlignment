# src/axis_align/views/logic/save_success_dialog.py — Часть 1 из 1
import os
import sys
import subprocess
from PyQt6.QtWidgets import QDialog
from PyQt6.QtCore import Qt

from axis_align.views.generated.ui_save_success_dialog import Ui_SaveSuccessDialog


class SaveSuccessDialog(QDialog, Ui_SaveSuccessDialog):
    """Кастомное окно успешного завершения выравнивания осей (acc или mag)."""

    def __init__(
        self,
        filename: str,
        folder_path: str,
        lang: str = "Russian",
        sensor_type: str = "acc",
        parent=None,
    ):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.folder_path = os.path.abspath(folder_path)
        is_mag = sensor_type == "mag"

        if lang == "Russian":
            sensor_ru = "магнетометра" if is_mag else "акселерометра"
            self.setWindowTitle("Внимание")
            self.lbl_message.setText(
                f"Результаты выравнивания осей {sensor_ru} успешно сохранены в общую сессию прибора:\n\n{filename}"
            )
            self.btn_open.setText("Открыть папку с результатом")
            self.btn_ok.setText("ОК")
        else:
            sensor_en = "Magnetometer" if is_mag else "Accelerometer"
            self.setWindowTitle("Attention")
            self.lbl_message.setText(
                f"{sensor_en} axis alignment results successfully saved to device session:\n\n{filename}"
            )
            self.btn_open.setText("Open Containing Folder")
            self.btn_ok.setText("OK")

        self.btn_ok.clicked.connect(self.accept)
        self.btn_open.clicked.connect(self.handle_open_folder)

    def handle_open_folder(self) -> None:
        try:
            if os.path.exists(self.folder_path):
                if os.name == "nt":
                    os.startfile(self.folder_path)
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", self.folder_path])
                else:
                    subprocess.Popen(["xdg-open", self.folder_path])
        except Exception as e:
            print(f"[Модуль] Не удалось открыть директорию: {e}")
        self.accept()
