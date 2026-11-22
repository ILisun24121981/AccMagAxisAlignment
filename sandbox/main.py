# sandbox/main.py — Часть 1 из 2
import sys
import os
import json
import gc
from pathlib import Path
from typing import Dict, Optional, Tuple
import numpy as np
import pandas as pd
from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QLabel,
    QLineEdit,
)
from PyQt6.QtCore import Qt

SANDBOX_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SANDBOX_DIR.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from axis_align import start_interactive_calibration, open_settings_window

CONFIG_FILE = SANDBOX_DIR / "config.json"


def _normalize_letters(name: str) -> str:
    """Оставляет только буквы в нижнем регистре (игнорирует регистр, '_', пробелы и цифры)."""
    return "".join(ch for ch in str(name).lower() if ch.isalpha())


class MockHostWindow(QMainWindow):
    """Имитация главного окна основного хост-приложения (Песочница)."""

    def __init__(self):
        super().__init__()
        self.init_ui()

    def init_ui(self) -> None:
        self.setWindowTitle("Имитатор Хост-Приложения (Песочница axis_align)")
        self.resize(560, 300)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        self.info_label = QLabel(
            "<b>Модуль выравнивания осей подключен (axis_align).</b><br>"
            "Поддерживаются файлы с колонками SNQ_x/y/z + CU_rpm (акселерометр) или FLC_x/y/z (магнетометр)."
        )
        self.info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info_label.setStyleSheet("font-size: 13px; color: #2c3e50; line-height: 1.4;")
        layout.addWidget(self.info_label)

        path_layout = QVBoxLayout()
        path_title = QLabel("<b>Текущий файл телеметрии:</b>")
        path_title.setStyleSheet("font-size: 11px; color: #57606f;")
        path_layout.addWidget(path_title)

        self.le_current_path = QLineEdit()
        self.le_current_path.setReadOnly(True)
        self.le_current_path.setPlaceholderText("Файл не выбран. Путь появится здесь...")
        self.le_current_path.setStyleSheet(
            """
            QLineEdit {
                background-color: #f1f2f6;
                color: #2f3542;
                font-family: 'Consolas', 'Courier New';
                font-size: 12px;
                border: 1px solid #ced6e0;
                border-radius: 4px;
                padding: 6px;
            }
            """
        )
        path_layout.addWidget(self.le_current_path)
        layout.addLayout(path_layout)

        self.btn_settings = QPushButton("⚙️ Открыть настройки среды")
        self.btn_settings.setStyleSheet("height: 30px;")
        self.btn_settings.clicked.connect(self.run_settings)
        layout.addWidget(self.btn_settings)

        self.btn_open = QPushButton("Открыть файл телеметрии (CSV) и запустить...")
        self.btn_open.setMinimumHeight(45)
        self.btn_open.setStyleSheet(
            """
            QPushButton {
                background-color: #2f3542;
                color: white;
                font-weight: bold;
                font-size: 14px;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #57606f; }
            """
        )
        self.btn_open.clicked.connect(self.handle_file_selection)
        layout.addWidget(self.btn_open)
# sandbox/main.py — Часть 2 из 2
    def load_initial_dir(self) -> str:
        if CONFIG_FILE.is_file():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    config = json.load(f)
                    saved_path = config.get("last_data_directory", "")
                    if os.path.isdir(saved_path):
                        return saved_path
            except Exception as e:
                print(f"[Хост] Не удалось прочитать config.json: {e}")
        return ""

    def save_current_dir(self, file_path: str) -> None:
        try:
            data_dir = os.path.dirname(file_path)
            config_data = {"last_data_directory": data_dir}
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(config_data, f, indent=4, ensure_ascii=False)
            print(f"[Хост] Путь '{data_dir}' сохранен в {CONFIG_FILE}")
        except Exception as e:
            print(f"[Хост] Не удалось записать config.json: {e}")

    def run_settings(self) -> None:
        """Слот хоста: Вызов окна настроек пакета с последующим контролем ОЗУ."""
        print("\n🔧 [Хост]: Запрос на открытие окна настроек выравнивания осей...")
        open_settings_window(project_root=str(SANDBOX_DIR), parent_window=self)
        self.check_memory_leaks(total_input_points=0)

    def _detect_and_extract(
        self, df: pd.DataFrame
    ) -> Optional[Tuple[str, np.ndarray, np.ndarray, np.ndarray, Optional[np.ndarray]]]:
        """Ищет колонки SNQ_x/y/z + CU_rpm (acc) или FLC_x/y/z (mag) по совпадению букв без регистра."""
        norm_map: Dict[str, str] = {}
        for col in df.columns:
            norm_map[_normalize_letters(col)] = col

        f_col = norm_map.get("curpm") or norm_map.get("curmp")
        has_acc = all(k in norm_map for k in ("snqx", "snqy", "snqz")) and (f_col is not None)
        has_mag = all(k in norm_map for k in ("flcx", "flcy", "flcz"))

        if not has_acc and not has_mag:
            QMessageBox.critical(
                self,
                "Ошибка структуры файла",
                "В файле не найдены ни колонки акселерометра (SNQ_x, SNQ_y, SNQ_z, CU_rpm / CURMP), "
                "ни колонки магнетометра (FLC_x, FLC_y, FLC_z).\n\n"
                f"Доступные столбцы: {list(df.columns)}",
            )
            return None

        mode = "acc" if has_acc else "mag"
        if has_acc and has_mag:
            msg_box = QMessageBox(self)
            msg_box.setWindowTitle("Выбор датчика")
            msg_box.setText("В файле найдены данные и акселерометра (SNQ), и магнетометра (FLC).\nКакой датчик выравнивать?")
            btn_acc = msg_box.addButton("Акселерометр (4 массива)", QMessageBox.ButtonRole.AcceptRole)
            btn_mag = msg_box.addButton("Магнетометр (3 массива)", QMessageBox.ButtonRole.ActionRole)
            btn_cancel = msg_box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
            msg_box.exec()
            if msg_box.clickedButton() == btn_cancel:
                return None
            mode = "acc" if msg_box.clickedButton() == btn_acc else "mag"

        if mode == "acc":
            x = df[norm_map["snqx"]].to_numpy(dtype=float)
            y = df[norm_map["snqy"]].to_numpy(dtype=float)
            z = df[norm_map["snqz"]].to_numpy(dtype=float)
            f = df[f_col].to_numpy(dtype=float)
            return "acc", x, y, z, f

        x = df[norm_map["flcx"]].to_numpy(dtype=float)
        y = df[norm_map["flcy"]].to_numpy(dtype=float)
        z = df[norm_map["flcz"]].to_numpy(dtype=float)
        return "mag", x, y, z, None

    def handle_file_selection(self) -> None:
        initial_dir = self.load_initial_dir()

        file_path, _ = QFileDialog.getOpenFileName(
            self, "Хост: Открыть файл телеметрии", initial_dir, "CSV Files (*.csv);;All Files (*.*)"
        )
        if not file_path:
            return

        try:
            self.save_current_dir(file_path)

            abs_csv_path = os.path.abspath(file_path)
            self.le_current_path.setText(abs_csv_path)
            self.le_current_path.setSelection(0, len(abs_csv_path))
            self.le_current_path.setFocus()

            df = pd.read_csv(file_path, sep=None, engine="python")
            extracted = self._detect_and_extract(df)
            del df
            if extracted is None:
                return

            mode, x, y, z, f = extracted
            total_input_points = len(x)

            print(f"[Хост] Запуск интерактивного выравнивания ({mode.upper()}) для файла: {os.path.basename(file_path)}")
            if mode == "acc":
                start_interactive_calibration(
                    x, y, z, f,
                    project_root=str(SANDBOX_DIR),
                    parent_window=self,
                )
            else:
                start_interactive_calibration(
                    x, y, z,
                    project_root=str(SANDBOX_DIR),
                    parent_window=self,
                )

            del x, y, z, f, extracted
            self.check_memory_leaks(total_input_points)

        except Exception as e:
            QMessageBox.critical(self, "Критическая ошибка", f"Не удалось обработать файл:\n{str(e)}")
            print(f"Критическая ошибка в Хост-скрипте: {str(e)}")

    @staticmethod
    def check_memory_leaks(total_input_points: int) -> None:
        """Рентген-сканер остаточных экземпляров объектов и массивов модуля в памяти."""
        print("[Хост]: Управление возвращено. Запуск проверки ОЗУ...")
        app = QApplication.instance()
        if app:
            for _ in range(3):
                app.processEvents()
        gc.collect()

        total_leaks = []
        for obj in gc.get_objects():
            if isinstance(obj, type):
                continue
            obj_type = type(obj)
            mod_name = getattr(obj_type, "__module__", "")
            if isinstance(mod_name, str) and mod_name.startswith("axis_align"):
                total_leaks.append(f"Экземпляр класса пакета: {obj_type.__name__} ({mod_name})")
                continue
            if total_input_points > 0 and isinstance(obj, np.ndarray) and obj.base is None:
                if obj.size in (total_input_points, total_input_points * 3):
                    total_leaks.append(f"Массив numpy.ndarray (Размер: {obj.size})")

        print(f"📊 [ТОТАЛЬНЫЙ КОНТРОЛЬ ПАМЯТИ] Найдено остаточных следов проекта: {len(total_leaks)}")
        if total_leaks:
            print("📋 Список удержанных ресурсов:")
            for leak in total_leaks[:10]:
                print(f"  • {leak}")
        else:
            print("🏆 ИДЕАЛЬНО! В ОЗУ хоста не осталось ни единого объекта или массива от axis_align.")
        print()


def main() -> None:
    app = QApplication(sys.argv)
    host_window = MockHostWindow()
    host_window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
