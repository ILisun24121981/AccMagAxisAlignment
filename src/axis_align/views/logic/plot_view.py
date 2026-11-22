# src/axis_align/views/logic/plot_view.py — Часть 1 из 3
import os
import sys
import subprocess
from pathlib import Path
from typing import Optional
import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore
from PyQt6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QDialog,
    QApplication,
    QSizePolicy,
)

from axis_align.views.generated.ui_plot_view import Ui_AlignmentPlotView


class AlignmentPlotView(QDialog, Ui_AlignmentPlotView):
    """Пассивный графический компонент (View) для интерактивного анализа выравнивания осей."""

    def __init__(self, sensor_type: str = "acc", parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"

        self._old_bg = pg.getConfigOption("background")
        self._old_fg = pg.getConfigOption("foreground")
        self._old_aa = pg.getConfigOption("antialias")

        pg.setConfigOption("background", "#1e1e1e")
        pg.setConfigOption("foreground", "w")
        pg.setConfigOptions(antialias=True)

        self.on_gyro_fix_callback = None
        self.on_unapply_callback = None
        self.on_load_matrix_callback = None
        self.on_finish_step1_callback = None
        self.on_execute_callback = None
        self.on_save_callback = None
        self.on_back_callback = None

        self.selected_range = (0, 0)
        self.user_decision = "reject"

        self.p_gyro = None
        self.region = None
        self.p_gyro_widget = None
        self.widget_before = None
        self.widget_after = None

        self._current_abs_path: Optional[Path] = None

        # Постоянная шапка фиксированной высоты над графиками (чтобы графики не прыгали)
        self.session_header_widget = QWidget()
        self.session_header_widget.setFixedHeight(42)
        self.session_header_widget.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        header_hbox = QHBoxLayout(self.session_header_widget)
        header_hbox.setContentsMargins(5, 4, 5, 4)
        header_hbox.setSpacing(25)

        self.lbl_device_header = QLabel("")
        self.lbl_file_header = QLabel("")
        self.lbl_file_header.setOpenExternalLinks(False)
        self.lbl_file_header.linkActivated.connect(self._open_folder_containing_json)

        header_hbox.addWidget(self.lbl_device_header)
        header_hbox.addWidget(self.lbl_file_header)
        header_hbox.addStretch()

        self.right_layout.insertWidget(0, self.session_header_widget)

        self.loc = {
            "Russian": {
                "window_title_acc": "Интерактивный модуль выравнивания осей Акселерометра",
                "window_title_mag": "Интерактивный модуль выравнивания осей Магнетометра",
                "stage_filter": "Этап 1: Фильтрация вращения",
                "status_filter": "Фиксация отсутствия вращения",
                "stage_prepare_tpl": "Этап {n}: Подготовка данных",
                "status_prepare": "Подготовьте данные к выравниванию",
                "stage_align_tpl": "Этап {n}: Выравнивание",
                "status_align": "Данные до выравнивания загружены",
                "stage_save_tpl": "Этап {n}: Сохранение результата",
                "status_save": "Оцените результат выравнивания",
                "btn_gyro": "Задать ноль гироскопа",
                "btn_unapply": "Убрать примененную калибровку",
                "btn_apply": "Выбрать файл калибровки",
                "btn_finish": "Завершить этап",
                "btn_execute": "Выполнить",
                "btn_save_result": "Сохранить результат",
                "btn_back": "Назад",
                "gyro_title": "Показания контролируемой оси гироскопа",
                "2d_before": "До коррекции (2D Проекции)",
                "2d_after": "После коррекции (2D Проекции)",
                "time_x_before": "До коррекции: Ось X vs Время",
                "time_x_after": "После коррекции: Ось X_corr vs Время",
                "time_yz_before": "До коррекции: Оси Y, Z vs Время",
                "time_yz_after": "После коррекции: Оси Y_corr, Z_corr vs Время",
                "range_lbl": "Выбранный интервал",
                "dev_lbl": "Номер прибора:",
                "file_lbl": "Файл калибровки:",
            },
            "English": {
                "window_title_acc": "Interactive Accelerometer Axis Alignment Module",
                "window_title_mag": "Interactive Magnetometer Axis Alignment Module",
                "stage_filter": "Stage 1: Rotation Filtering",
                "status_filter": "Static Interval Selection",
                "stage_prepare_tpl": "Stage {n}: Data Preparation",
                "status_prepare": "Prepare data for axis alignment",
                "stage_align_tpl": "Stage {n}: Axis Alignment",
                "status_align": "Pre-alignment data loaded",
                "stage_save_tpl": "Stage {n}: Save Result",
                "status_save": "Evaluate the alignment result",
                "btn_gyro": "Set Gyro Zero",
                "btn_unapply": "Remove Applied Calibration",
                "btn_apply": "Select Calibration File",
                "btn_finish": "Finish Stage",
                "btn_execute": "Execute",
                "btn_save_result": "Save Result",
                "btn_back": "Back",
                "gyro_title": "Monitored Gyro Axis Readings",
                "2d_before": "Before Correction (2D Projections)",
                "2d_after": "After Correction (2D Projections)",
                "time_x_before": "Before Correction: Axis X vs Time",
                "time_x_after": "After Correction: Axis X_corr vs Time",
                "time_yz_before": "Before Correction: Axes Y, Z vs Time",
                "time_yz_after": "After Correction: Axes Y_corr, Z_corr vs Time",
                "range_lbl": "Selected interval",
                "dev_lbl": "Device Number:",
                "file_lbl": "Calibration file:",
            },
        }
        self.lp = self.loc["Russian"]

# src/axis_align/views/logic/plot_view.py — Часть 2 из 3
    def setup_ui(self, lang: str = "Russian", sensor_type: Optional[str] = None) -> None:
        if sensor_type in ("acc", "mag"):
            self.sensor_type = sensor_type
        self.lp = self.loc.get(lang, self.loc["English"])
        title_key = "window_title_mag" if self.sensor_type == "mag" else "window_title_acc"
        self.setWindowTitle(self.lp[title_key])
        self._center_window()

    def _add_back_button(self) -> None:
        self.btn_back = QPushButton(self.lp["btn_back"])
        self.btn_back.setMinimumHeight(38)
        self.btn_back.clicked.connect(lambda: self.on_back_callback and self.on_back_callback())
        self.btn_box.addWidget(self.btn_back)

    def remove_unapply_btn(self) -> None:
        if hasattr(self, "btn_unapply") and self.btn_unapply:
            self.btn_unapply.setParent(None)
            self.btn_unapply.deleteLater()
            self.btn_unapply = None

    def set_filter_stage_ui(self) -> None:
        """Этап 1 (только для акселерометра): Фильтрация вращения."""
        self._clear_btn_box()
        self._clear_session_header()

        self.lbl_stage.setText(self.lp["stage_filter"])
        self.lbl_status.setText(self.lp["status_filter"])

        self.btn_gyro = QPushButton(self.lp["btn_gyro"])
        self.btn_gyro.setMinimumHeight(45)
        self.btn_gyro.clicked.connect(lambda: self.on_gyro_fix_callback and self.on_gyro_fix_callback())
        self.btn_box.addWidget(self.btn_gyro)

        self.lbl_range = QLabel(f"{self.lp['range_lbl']}:\n--")
        self.lbl_range.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.btn_box.addWidget(self.lbl_range)

        self.btn_finish1 = QPushButton(self.lp["btn_finish"])
        self.btn_finish1.setMinimumHeight(38)
        self.btn_finish1.setVisible(False)
        self.btn_finish1.clicked.connect(lambda: self.on_finish_step1_callback and self.on_finish_step1_callback())
        self.btn_box.addWidget(self.btn_finish1)

    def set_prepare_stage_ui(self, show_unapply: bool = True) -> None:
        """Этап подготовки данных (Этап 2 для acc, Этап 1 для mag)."""
        self._clear_btn_box()
        is_mag = self.sensor_type == "mag"
        stage_num = 1 if is_mag else 2

        self.lbl_stage.setText(self.lp["stage_prepare_tpl"].format(n=stage_num))
        self.lbl_status.setText(self.lp["status_prepare"])

        if show_unapply:
            self.btn_unapply = QPushButton(self.lp["btn_unapply"])
            self.btn_unapply.setMinimumHeight(38)
            self.btn_unapply.clicked.connect(lambda: self.on_unapply_callback and self.on_unapply_callback())
            self.btn_box.addWidget(self.btn_unapply)

        self.btn_apply = QPushButton(self.lp["btn_apply"])
        self.btn_apply.setMinimumHeight(42)
        self.btn_apply.clicked.connect(lambda: self.on_load_matrix_callback and self.on_load_matrix_callback())
        self.btn_box.addWidget(self.btn_apply)

        if not is_mag:
            self._add_back_button()

    def set_align_stage_ui(self) -> None:
        """Этап выравнивания (Этап 3 для acc, Этап 2 для mag) — после выбора файла."""
        self._clear_btn_box()
        is_mag = self.sensor_type == "mag"
        stage_num = 2 if is_mag else 3

        self.lbl_stage.setText(self.lp["stage_align_tpl"].format(n=stage_num))
        self.lbl_status.setText(self.lp["status_align"])

        self.btn_execute = QPushButton(self.lp["btn_execute"])
        self.btn_execute.setMinimumHeight(42)
        self.btn_execute.setStyleSheet(
            "background-color: #2980b9; color: white; font-weight: bold; border-radius: 4px;"
        )
        self.btn_execute.clicked.connect(lambda: self.on_execute_callback and self.on_execute_callback())
        self.btn_box.addWidget(self.btn_execute)

        if not is_mag:
            self._add_back_button()

    def set_save_stage_ui(self) -> None:
        """Этап сохранения результата (Этап 4 для acc, Этап 3 для mag) — после нажатия Выполнить."""
        self._clear_btn_box()
        is_mag = self.sensor_type == "mag"
        stage_num = 3 if is_mag else 4

        self.lbl_stage.setText(self.lp["stage_save_tpl"].format(n=stage_num))
        self.lbl_status.setText(self.lp["status_save"])

        self.btn_save = QPushButton(self.lp["btn_save_result"])
        self.btn_save.setMinimumHeight(45)
        self.btn_save.setStyleSheet(
            "background-color: #27ae60; color: white; font-weight: bold; border-radius: 4px;"
        )
        self.btn_save.clicked.connect(lambda: self.on_save_callback and self.on_save_callback())
        self.btn_box.addWidget(self.btn_save)

        self._add_back_button()

    def display_session_header(self, device_number: str, file_path: Path) -> None:
        """Обновляет постоянную шапку без изменения её высоты (графики не прыгают)."""
        self._current_abs_path = Path(file_path).resolve()
        filename_only = self._current_abs_path.name

        self.lbl_device_header.setText(
            f"<span style='font-size: 16px; font-weight: bold;'>{self.lp['dev_lbl']} "
            f"<span style='color: #3498db;'>{device_number}</span></span>"
        )
        self.lbl_file_header.setText(
            f"<span style='font-size: 13px;'><b>{self.lp['file_lbl']}</b> "
            f"<a href='#' style='color: #3498db;'>{filename_only}</a></span>"
        )

    def _clear_session_header(self) -> None:
        self._current_abs_path = None
        self.lbl_device_header.setText("")
        self.lbl_file_header.setText("")

    def _open_folder_containing_json(self) -> None:
        if self._current_abs_path is None:
            return
        folder_path = self._current_abs_path.parent
        if folder_path.exists():
            if sys.platform == "win32":
                os.startfile(folder_path)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder_path])
            else:
                subprocess.Popen(["xdg-open", folder_path])

# src/axis_align/views/logic/plot_view.py — Часть 3 из 3
    def display_gyro_plot(self, gyro_data: np.ndarray) -> None:
        self._clear_graphs_layout()

        self.p_gyro_widget = pg.PlotWidget()
        self.p_gyro = self.p_gyro_widget.getPlotItem()
        self.p_gyro.setTitle(self.lp["gyro_title"])
        self.p_gyro.showGrid(x=True, y=True)
        self.p_gyro.getAxis("left").setWidth(65)
        self.graphs_layout.addWidget(self.p_gyro_widget)

        curve = self.p_gyro.plot(gyro_data, pen=pg.mkPen("#3498db", width=1.2))
        curve.setClipToView(True)
        curve.setDownsampling(auto=True, method="peak")

        self.p_gyro.setXRange(0, len(gyro_data), padding=0)
        self.p_gyro.enableAutoRange(axis="x", enable=False)

        self.region = pg.LinearRegionItem(
            brush=(230, 126, 34, 50),
            movable=True,
            pen=pg.mkPen("#e67e22", width=1.5),
            hoverPen=pg.mkPen("#f1c40f", width=3.0),
        )
        self.region.setBounds([0, len(gyro_data)])
        self.region.setRegion([0, max(100, len(gyro_data) // 10)])
        self.p_gyro.addItem(self.region)
        self.region.sigRegionChanged.connect(self._on_region_changed)
        self._on_region_changed()

    def display_calibration_plots(
        self, step1_data: np.ndarray, corrected_data: np.ndarray = None, mask: np.ndarray = None
    ) -> None:
        self._clear_graphs_layout()

        self.widget_before = pg.GraphicsLayoutWidget()
        self.graphs_layout.addWidget(self.widget_before, stretch=1)

        p_2d_b = self.widget_before.addPlot(row=0, col=0, title=self.lp["2d_before"])
        p_x_b = self.widget_before.addPlot(row=1, col=0, title=self.lp["time_x_before"])
        p_yz_b = self.widget_before.addPlot(row=2, col=0, title=self.lp["time_yz_before"])
        p_yz_b.setXLink(p_x_b)

        p_2d_b.showGrid(x=True, y=True)
        p_2d_b.plot(step1_data[:, 0], step1_data[:, 1], pen=None, symbol="o", symbolSize=3, symbolBrush="r")
        p_2d_b.plot(step1_data[:, 0], step1_data[:, 2], pen=None, symbol="o", symbolSize=3, symbolBrush="g")

        t_vector = np.arange(len(step1_data))
        p_x_b.showGrid(x=True, y=True)
        p_x_b.plot(t_vector, step1_data[:, 0], pen=pg.mkPen("#54a0ff", width=2))
        p_yz_b.showGrid(x=True, y=True)
        p_yz_b.plot(t_vector, step1_data[:, 1], pen=pg.mkPen("r", width=2))
        p_yz_b.plot(t_vector, step1_data[:, 2], pen=pg.mkPen("#ff69b4", width=2))

        max_val_y = np.max(np.abs(step1_data[:, 1:3]))
        if corrected_data is not None:
            max_val_y = max(max_val_y, np.max(np.abs(corrected_data[:, 1:3])))
        rounded_limit_y = max(1, int(np.ceil(max_val_y / 1000.0) * 1000.0))

        p_2d_b.setYRange(-rounded_limit_y, rounded_limit_y, padding=0)
        p_yz_b.setYRange(-rounded_limit_y, rounded_limit_y, padding=0)

        if corrected_data is not None:
            self.widget_after = pg.GraphicsLayoutWidget()
            self.graphs_layout.addWidget(self.widget_after, stretch=1)

            p_2d_a = self.widget_after.addPlot(row=0, col=0, title=self.lp["2d_after"])
            p_x_a = self.widget_after.addPlot(row=1, col=0, title=self.lp["time_x_after"])
            p_yz_a = self.widget_after.addPlot(row=2, col=0, title=self.lp["time_yz_after"])
            p_yz_a.setXLink(p_x_a)

            p_2d_a.showGrid(x=True, y=True)
            p_2d_a.plot(corrected_data[:, 0], corrected_data[:, 1], pen=None, symbol="o", symbolSize=3, symbolBrush="r")
            p_2d_a.plot(corrected_data[:, 0], corrected_data[:, 2], pen=None, symbol="o", symbolSize=3, symbolBrush="g")

            t_after = t_vector[mask] if mask is not None else np.arange(len(corrected_data))
            p_x_a.showGrid(x=True, y=True)
            p_x_a.plot(t_after, corrected_data[:, 0], pen=pg.mkPen("#54a0ff", width=2))
            p_yz_a.showGrid(x=True, y=True)
            p_yz_a.plot(t_after, corrected_data[:, 1], pen=pg.mkPen("r", width=2))
            p_yz_a.plot(t_after, corrected_data[:, 2], pen=pg.mkPen("#ff69b4", width=2))

            p_2d_a.setYRange(-rounded_limit_y, rounded_limit_y, padding=0)
            p_yz_a.setYRange(-rounded_limit_y, rounded_limit_y, padding=0)

    def append_log(self, text: str) -> None:
        self.log_output.append(f"ℹ️ {text}")
        QApplication.processEvents()

    def append_error(self, text: str) -> None:
        self.log_output.append(f'<span style="color:#ff4d4d; font-weight:bold;">⚠️ {text}</span>')
        QApplication.processEvents()

    def show_finish1_btn(self, visible: bool = True) -> None:
        if hasattr(self, "btn_finish1") and self.btn_finish1:
            self.btn_finish1.setVisible(visible)

    def _clear_btn_box(self) -> None:
        for i in reversed(range(self.btn_box.count())):
            w = self.btn_box.itemAt(i).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _clear_graphs_layout(self) -> None:
        for i in reversed(range(self.graphs_layout.count())):
            w = self.graphs_layout.itemAt(i).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _on_region_changed(self) -> None:
        if self.region:
            min_x, max_x = self.region.getRegion()
            self.selected_range = (int(max(0, min_x)), int(max_x))
            if hasattr(self, "lbl_range") and self.lbl_range:
                start, end = self.selected_range
                self.lbl_range.setText(f"{self.lp['range_lbl']}:\n{{{start}:{end}}}")

    def _center_window(self) -> None:
        app = QApplication.instance()
        screen = app.primaryScreen().geometry() if app else None
        if screen:
            self.move((screen.width() - self.width()) // 2, (screen.height() - self.height()) // 2)

    def closeEvent(self, event) -> None:
        self.on_gyro_fix_callback = None
        self.on_load_matrix_callback = None
        self.on_finish_step1_callback = None
        self.on_execute_callback = None
        self.on_save_callback = None
        self.on_back_callback = None

        if self.p_gyro:
            self.p_gyro.clear()
            self.p_gyro = None
        self.region = None

        pg.setConfigOption("background", self._old_bg)
        pg.setConfigOption("foreground", self._old_fg)
        pg.setConfigOptions(antialias=self._old_aa)

        super().closeEvent(event)
