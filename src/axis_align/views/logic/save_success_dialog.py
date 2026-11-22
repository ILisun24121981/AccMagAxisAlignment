import os
import sys
import subprocess
from PyQt6.QtWidgets import QDialog
from PyQt6.QtCore import Qt

from axis_align.views.generated.ui_save_success_dialog import Ui_SaveSuccessDialog


class SaveSuccessDialog(QDialog, Ui_SaveSuccessDialog):
    """Кастомное окно успешного завершения выравнивания осей акселерометра."""

    def __init__(self, filename: str, folder_path: str, lang: str = "Russian", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.folder_path = os.path.abspath(folder_path)

        if lang == "Russian":
            self.setWindowTitle("Внимание")
            self.lbl_message.setText(
                f"Результаты выравнивания осей акселерометра успешно сохранены в общую сессию прибора:\n\n{filename}"
            )
            self.btn_open.setText("Открыть папку с результатом")
            self.btn_ok.setText("ОК")
        else:
            self.setWindowTitle("Attention")
            self.lbl_message.setText(
                f"Accelerometer axis alignment results successfully saved to device session:\n\n{filename}"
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
