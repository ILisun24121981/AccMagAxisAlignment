# src/axis_align/views/logic/plot_view.py — Часть 1 из 5
import os
import sys
import subprocess
from pathlib import Path
from typing import Optional
import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore
from PyQt6.QtWidgets import (
    QFrame,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QDialog,
    QApplication,
    QSplitter,
)

from axis_align.views.generated.ui_plot_view import Ui_AlignmentPlotView


class BoundedViewBox(pg.ViewBox):
    """ViewBox из acc_radial: ограничивает отдаление колёсиком мыши в 5 шагов без сдвига центра."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._max_zoom_span: tuple[float, float] | None = None

    def set_max_zoom_span(self, max_w: float | None, max_h: float | None) -> None:
        if max_w is None or max_h is None:
            self._max_zoom_span = None
        else:
            self._max_zoom_span = (float(max_w), float(max_h))

    def wheelEvent(self, ev, axis=None) -> None:
        if ev.delta() < 0 and self._max_zoom_span is not None:
            (x0, x1), (y0, y1) = self.viewRange()
            cur_w = abs(x1 - x0)
            cur_h = abs(y1 - y0)
            max_w, max_h = self._max_zoom_span
            if cur_w >= max_w * 0.98 and cur_h >= max_h * 0.98:
                ev.accept()
                return
        super().wheelEvent(ev, axis=axis)


class DraggableEdgeLabel(pg.InfLineLabel):
    """Маркер-флажок из acc_radial: двигается вдоль линии и тащит границу в пределах диапазона."""

    def mouseDragEvent(self, ev) -> None:
        if self.line.movable and ev.button() == QtCore.Qt.MouseButton.LeftButton:
            vb = self.getViewBox()
            if vb is not None:
                view_pos = vb.mapSceneToView(ev.scenePos())
                x_val = float(view_pos.x())
                b_min, b_max = self.line.maxRange
                if b_min is not None:
                    x_val = max(x_val, float(b_min))
                if b_max is not None:
                    x_val = min(x_val, float(b_max))
                self.line.setValue(x_val)
            if ev.isFinish():
                self.line.sigPositionChangeFinished.emit(self.line)
        super().mouseDragEvent(ev)
# src/axis_align/views/logic/plot_view.py — Часть 2 из 5
class AlignmentPlotView(QDialog, Ui_AlignmentPlotView):
    """Пассивный графический компонент (View) в стиле и с графическими механиками acc_radial."""

    def __init__(self, sensor_type: str = "acc", parent=None):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setupUi(self)

        self.sensor_type = sensor_type if sensor_type in ("acc", "mag") else "acc"

        if hasattr(self, "main_splitter"):
            line_h = self.log_output.fontMetrics().lineSpacing()
            margins = self.log_output.contentsMargins()
            six_lines_h = line_h * 6 + margins.top() + margins.bottom() + 12
            total_h = max(self.height(), 800)
            self.main_splitter.setStretchFactor(0, 4)
            self.main_splitter.setStretchFactor(1, 1)
            self.main_splitter.setSizes([total_h - six_lines_h, six_lines_h])

        self._old_bg = pg.getConfigOption("background")
        self._old_fg = pg.getConfigOption("foreground")
        self._old_aa = pg.getConfigOption("antialias")

        pg.setConfigOption("background", "#1e1e1e")
        pg.setConfigOption("foreground", "#d4d4d4")
        pg.setConfigOptions(antialias=True)

        self.on_gyro_fix_callback = None
        self.on_unapply_callback = None
        self.on_load_matrix_callback = None
        self.on_finish_step1_callback = None
        self.on_execute_callback = None
        self.on_save_callback = None
        self.on_back_callback = None

        self.selected_range = (0, 0)
        self._fixed_gyro_limits: Optional[tuple[float, float]] = None
        self.user_decision = "reject"

        self.p_gyro = None
        self.region = None
        self._left_edge_label = None
        self._right_edge_label = None
        self.p_gyro_widget = None
        self.compare_splitter = None

        self._current_abs_path: Optional[Path] = None
        self._device_number_cache = "-"

        for lbl in (self.lbl_device, self.lbl_file_title, self.lbl_file_link):
            lbl.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
            lbl.setStyleSheet("font-size: 13px; color: #000000;")

        self.lbl_file_link.linkActivated.connect(self._open_folder_containing_json)
        self.btn_change_file.clicked.connect(
            lambda: self.on_load_matrix_callback and self.on_load_matrix_callback()
        )
        self.btn_change_file.setVisible(False)

        self.loc = {
            "Russian": {
                "window_title_acc": "Интерактивный модуль выравнивания осей Акселерометра (AxisAlign)",
                "window_title_mag": "Интерактивный модуль выравнивания осей Магнетометра (AxisAlign)",
                "stage_filter": "Этап 1: Фильтрация вращения",
                "status_filter": "Перетащите бирюзовую рамку на участок покоя и зафиксируйте ноль гироскопа.",
                "stage_align_tpl": "Этап {n}: Выравнивание",
                "status_align": "Данные загружены. Запустите расчет выравнивания.",
                "stage_save_tpl": "Этап {n}: Сохранение результата",
                "status_save": "Оцените графики «До / После» и сохраните результат.",
                "btn_gyro": "Задать ноль гироскопа",
                "btn_unapply": "Убрать примененную калибровку",
                "btn_change_file": "Сменить файл калибровки",
                "btn_finish": "Завершить этап",
                "btn_execute": "Выполнить",
                "btn_save_result": "Сохранить результат",
                "btn_back": "Назад",
                "gyro_title": "1. Перетащите бирюзовую рамку на участок ПОКОЯ гироскопа",
                "2d_before": "До коррекции (2D Проекции XY / XZ)",
                "2d_after": "После коррекции (2D Проекции XY / XZ)",
                "time_x_before": "До коррекции: Ось X vs Время",
                "time_x_after": "После коррекции: Ось X_corr vs Время",
                "time_yz_before": "До коррекции: Оси Y, Z vs Время",
                "time_yz_after": "После коррекции: Оси Y_corr, Z_corr vs Время",
                "range_lbl": "Выбранный интервал",
                "limits_lbl": "Границы покоя",
                "dev_lbl": "Номер прибора:",
                "file_lbl": "Файл калибровки:",
            },
            "English": {
                "window_title_acc": "Interactive Accelerometer Axis Alignment Module (AxisAlign)",
                "window_title_mag": "Interactive Magnetometer Axis Alignment Module (AxisAlign)",
                "stage_filter": "Stage 1: Rotation Filtering",
                "status_filter": "Drag the teal region onto the static interval and set gyro zero.",
                "stage_align_tpl": "Stage {n}: Axis Alignment",
                "status_align": "Pre-alignment data loaded. Run alignment calculation.",
                "stage_save_tpl": "Stage {n}: Save Result",
                "status_save": "Evaluate Before / After plots and save the result.",
                "btn_gyro": "Set Gyro Zero",
                "btn_unapply": "Remove Applied Calibration",
                "btn_change_file": "Change Calibration File",
                "btn_finish": "Finish Stage",
                "btn_execute": "Execute",
                "btn_save_result": "Save Result",
                "btn_back": "Back",
                "gyro_title": "1. Drag the teal region onto the STATIC gyro interval",
                "2d_before": "Before Correction (2D Projections XY / XZ)",
                "2d_after": "After Correction (2D Projections XY / XZ)",
                "time_x_before": "Before Correction: Axis X vs Time",
                "time_x_after": "After Correction: Axis X_corr vs Time",
                "time_yz_before": "Before Correction: Axes Y, Z vs Time",
                "time_yz_after": "After Correction: Axes Y_corr, Z_corr vs Time",
                "range_lbl": "Selected interval",
                "limits_lbl": "Static limits",
                "dev_lbl": "Device Number:",
                "file_lbl": "Calibration File:",
            },
        }
        self.lp = self.loc["Russian"]
# src/axis_align/views/logic/plot_view.py — Часть 3 из 5
    def setup_ui(self, lang: str = "Russian", sensor_type: Optional[str] = None) -> None:
        if sensor_type in ("acc", "mag"):
            self.sensor_type = sensor_type
        self.lp = self.loc.get(lang, self.loc["English"])
        title_key = "window_title_mag" if self.sensor_type == "mag" else "window_title_acc"
        self.setWindowTitle(self.lp[title_key])
        self.btn_change_file.setText(self.lp["btn_change_file"])
        self._clear_session_header()
        self._center_window()

    def _add_back_button(self) -> None:
        self.btn_back = QPushButton(self.lp["btn_back"])
        self.btn_back.setMinimumHeight(34)
        self.btn_back.setStyleSheet(
            "QPushButton { background-color: #6c757d; color: white; font-weight: bold; font-size: 12px; border-radius: 6px; }"
            "QPushButton:hover { background-color: #5a6268; }"
        )
        self.btn_back.clicked.connect(lambda: self.on_back_callback and self.on_back_callback())
        self.bottom_btn_box.addWidget(self.btn_back)

    def remove_unapply_btn(self) -> None:
        if hasattr(self, "btn_unapply") and self.btn_unapply:
            self.btn_unapply.setParent(None)
            self.btn_unapply.deleteLater()
            self.btn_unapply = None

    def set_gyro_limits_text(self, g_min: Optional[float], g_max: Optional[float]) -> None:
        """Обновляет текст карточки: интервал + строка границ покоя."""
        self._fixed_gyro_limits = (g_min, g_max) if (g_min is not None and g_max is not None) else None
        self._refresh_range_card_text()

    def _refresh_range_card_text(self) -> None:
        if not hasattr(self, "lbl_range") or not self.lbl_range:
            return
        start, end = self.selected_range
        lines = [f"{self.lp['range_lbl']}:", f"{{{start}:{end}}}"]
        if self._fixed_gyro_limits is not None:
            g_min, g_max = self._fixed_gyro_limits
            lines.append(f"{self.lp['limits_lbl']}: [{g_min:.4f} : {g_max:.4f}]")
        self.lbl_range.setText("\n".join(lines))

    def set_filter_stage_ui(self) -> None:
        """Этап 1 (только для акселерометра): Фильтрация вращения."""
        self._clear_btn_box()
        self._fixed_gyro_limits = None

        self.lbl_stage.setText(self.lp["stage_filter"])
        self.lbl_status.setText(self.lp["status_filter"])
        if self._current_abs_path is not None:
            self.btn_change_file.setVisible(True)

        self.btn_gyro = QPushButton(self.lp["btn_gyro"])
        self.btn_gyro.setMinimumHeight(40)
        self.btn_gyro.setStyleSheet(
            "QPushButton { background-color: #e67e22; color: white; font-weight: bold; font-size: 13px; border-radius: 6px; }"
            "QPushButton:hover { background-color: #d35400; }"
        )
        self.btn_gyro.clicked.connect(lambda: self.on_gyro_fix_callback and self.on_gyro_fix_callback())
        self.btn_box.addWidget(self.btn_gyro)

        range_card = QFrame()
        range_card.setObjectName("range_card")
        range_card.setStyleSheet(
            "QFrame#range_card { border: 1px solid #3c3c3c; border-radius: 6px; background-color: #252526; }"
        )
        card_layout = QVBoxLayout(range_card)
        card_layout.setContentsMargins(10, 8, 10, 8)

        self.lbl_range = QLabel(f"{self.lp['range_lbl']}:\n--")
        self.lbl_range.setMinimumHeight(36)
        self.lbl_range.setWordWrap(True)
        self.lbl_range.setStyleSheet("color: #4ec9b0; font-size: 11px; font-weight: normal;")
        self.lbl_range.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.lbl_range)
        self.btn_box.addWidget(range_card)

        self.btn_finish1 = QPushButton(self.lp["btn_finish"])
        self.btn_finish1.setMinimumHeight(38)
        self.btn_finish1.setStyleSheet(
            "QPushButton { background-color: #198754; color: white; font-weight: bold; font-size: 12px; border-radius: 6px; }"
            "QPushButton:hover { background-color: #157347; }"
        )
        self.btn_finish1.setVisible(False)
        self.btn_finish1.clicked.connect(lambda: self.on_finish_step1_callback and self.on_finish_step1_callback())
        self.btn_box.addWidget(self.btn_finish1)

    def set_align_stage_ui(self, show_unapply: bool = True) -> None:
        """Этап выравнивания (Этап 2 для acc, Этап 1 для mag)."""
        self._clear_btn_box()
        is_mag = self.sensor_type == "mag"
        stage_num = 1 if is_mag else 2

        self.lbl_stage.setText(self.lp["stage_align_tpl"].format(n=stage_num))
        self.lbl_status.setText(self.lp["status_align"])
        self.btn_change_file.setVisible(True)

        if show_unapply:
            self.btn_unapply = QPushButton(self.lp["btn_unapply"])
            self.btn_unapply.setMinimumHeight(36)
            self.btn_unapply.setStyleSheet(
                "QPushButton { background-color: #3c3c3c; color: #ffffff; border: 1px solid #555555; font-weight: bold; font-size: 12px; border-radius: 6px; }"
                "QPushButton:hover { background-color: #4d4d4d; }"
            )
            self.btn_unapply.clicked.connect(lambda: self.on_unapply_callback and self.on_unapply_callback())
            self.btn_box.addWidget(self.btn_unapply)

        self.btn_execute = QPushButton(self.lp["btn_execute"])
        self.btn_execute.setMinimumHeight(40)
        self.btn_execute.setStyleSheet(
            "QPushButton { background-color: #e67e22; color: white; font-weight: bold; font-size: 13px; border-radius: 6px; }"
            "QPushButton:hover { background-color: #d35400; }"
        )
        self.btn_execute.clicked.connect(lambda: self.on_execute_callback and self.on_execute_callback())
        self.btn_box.addWidget(self.btn_execute)

        if not is_mag:
            self._add_back_button()

    def set_save_stage_ui(self) -> None:
        """Этап сохранения результата (Этап 3 для acc, Этап 2 для mag) — после нажатия Выполнить."""
        self._clear_btn_box()
        is_mag = self.sensor_type == "mag"
        stage_num = 2 if is_mag else 3

        self.lbl_stage.setText(self.lp["stage_save_tpl"].format(n=stage_num))
        self.lbl_status.setText(self.lp["status_save"])
        self.btn_change_file.setVisible(False)

        self.btn_save = QPushButton(self.lp["btn_save_result"])
        self.btn_save.setMinimumHeight(40)
        self.btn_save.setStyleSheet(
            "QPushButton { background-color: #198754; color: white; font-weight: bold; font-size: 13px; border-radius: 6px; }"
            "QPushButton:hover { background-color: #157347; }"
        )
        self.btn_save.clicked.connect(lambda: self.on_save_callback and self.on_save_callback())
        self.btn_box.addWidget(self.btn_save)

        self._add_back_button()

    def display_session_header(self, device_number: str, file_path: Path) -> None:
        """Обновляет верхний info_bar с единым выравниванием и размером шрифта как в acc_radial."""
        self._device_number_cache = device_number
        self._current_abs_path = Path(file_path).resolve()
        filename_only = self._current_abs_path.name

        self.lbl_device.setText(
            f"<b>{self.lp['dev_lbl']}</b> <span style='color: #1A237E; font-weight: bold;'>{device_number}</span>"
        )
        self.lbl_file_title.setText(f"<b>{self.lp['file_lbl']}</b>")
        self.lbl_file_link.setText(
            f"<a href='#' style='color: #3498db; text-decoration: underline; font-weight: bold;'>{filename_only}</a>"
        )
        self.btn_change_file.setVisible(True)

    def _clear_session_header(self) -> None:
        self._current_abs_path = None
        self._device_number_cache = "-"
        self.lbl_device.setText(f"<b>{self.lp['dev_lbl']}</b> -")
        self.lbl_file_title.setText(f"<b>{self.lp['file_lbl']}</b>")
        self.lbl_file_link.setText("-")
        self.btn_change_file.setVisible(False)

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
# src/axis_align/views/logic/plot_view.py — Часть 4 из 5
    @staticmethod
    def _apply_1d_zoom_limits(plot_widget: pg.PlotWidget, x_arr: np.ndarray, y_arrays: list[np.ndarray]) -> None:
        vb = plot_widget.getViewBox()
        if vb is None or len(x_arr) == 0:
            return

        x_min, x_max = float(np.min(x_arr)), float(np.max(x_arr))
        y_min = min(float(np.min(arr)) for arr in y_arrays if len(arr) > 0)
        y_max = max(float(np.max(arr)) for arr in y_arrays if len(arr) > 0)

        base_w = max(x_max - x_min, 1e-3) * 1.05
        base_h = max(y_max - y_min, 1e-3) * 1.08
        zoom_5_steps = 1.125 ** 5

        if isinstance(vb, BoundedViewBox):
            vb.set_max_zoom_span(base_w * zoom_5_steps, base_h * zoom_5_steps)
        plot_widget.autoRange()

    @staticmethod
    def _make_splitter(orientation: QtCore.Qt.Orientation, handle_width: int = 6, collapsible: bool = False) -> QSplitter:
        splitter = QSplitter(orientation)
        splitter.setHandleWidth(handle_width)
        splitter.setChildrenCollapsible(collapsible)
        splitter.setStyleSheet(
            "QSplitter::handle { background-color: #3c3c3c; border-radius: 2px; }"
            "QSplitter::handle:hover { background-color: #3498db; }"
        )
        return splitter

    def display_gyro_plot(self, gyro_data: np.ndarray) -> None:
        self._clear_graphs_layout()

        self.p_gyro_widget = pg.PlotWidget(viewBox=BoundedViewBox())
        self.p_gyro_widget.getViewBox().setDefaultPadding(0.0)
        self.p_gyro_widget.setViewportUpdateMode(
            self.p_gyro_widget.ViewportUpdateMode.BoundingRectViewportUpdate
        )

        self.p_gyro = self.p_gyro_widget.getPlotItem()
        self.p_gyro.setTitle(self.lp["gyro_title"])
        self.p_gyro.showGrid(x=True, y=True, alpha=0.3)
        self.p_gyro.getAxis("left").setWidth(62)
        self.graphs_layout.addWidget(self.p_gyro_widget)

        n_pts = len(gyro_data)
        x_idx = np.arange(n_pts, dtype=float)
        self.p_gyro.plot(x_idx, gyro_data, pen=pg.mkPen("#569cd6", width=1.5), antialias=False)

        if n_pts > 0:
            self._apply_1d_zoom_limits(self.p_gyro_widget, x_idx, [gyro_data])
            self.p_gyro.setXRange(0, n_pts, padding=0)
            self.p_gyro.enableAutoRange(enable=False)

        self.region = pg.LinearRegionItem(
            values=(0, max(100, n_pts // 10)),
            brush=(78, 201, 176, 55),
            movable=True,
            pen=pg.mkPen(color="#4ec9b0", width=3),
            hoverPen=pg.mkPen(color="#ff9800", width=5),
        )
        self.region.setZValue(10)
        self.region.setBounds([0, n_pts])

        left_line, right_line = self.region.lines
        left_line.mouseWidth = 14
        right_line.mouseWidth = 14

        self._left_edge_label = DraggableEdgeLabel(
            left_line,
            text=" ◄ ",
            position=0.85,
            color="#1e1e1e",
            fill="#4ec9b0",
            border=pg.mkPen("#ffffff", width=1),
            movable=True,
        )
        self._right_edge_label = DraggableEdgeLabel(
            right_line,
            text=" ► ",
            position=0.85,
            color="#1e1e1e",
            fill="#4ec9b0",
            border=pg.mkPen("#ffffff", width=1),
            movable=True,
        )

        self.p_gyro.addItem(self.region)
        self.region.sigRegionChanged.connect(self._on_region_changed)
        self._on_region_changed()
# src/axis_align/views/logic/plot_view.py — Часть 5 из 5
    def _build_column_plots(
        self,
        data_arr: np.ndarray,
        t_arr: np.ndarray,
        title_2d: str,
        title_x: str,
        title_yz: str,
        x_color: str,
        y_lim: float,
    ) -> QSplitter:
        """Создает вертикальный QSplitter из 3 графиков (2D, X(t), YZ(t)) с исходным масштабом 2D."""
        col_splitter = self._make_splitter(QtCore.Qt.Orientation.Vertical, handle_width=6, collapsible=False)

        p_2d = pg.PlotWidget(viewBox=BoundedViewBox())
        p_2d.setTitle(title_2d)
        p_2d.showGrid(x=True, y=True, alpha=0.3)
        p_2d.getAxis("left").setWidth(62)
        p_2d.plot(
            data_arr[:, 0], data_arr[:, 1], pen=None, symbol="o", symbolSize=3, symbolBrush=(244, 71, 71, 160), symbolPen=None
        )
        p_2d.plot(
            data_arr[:, 0], data_arr[:, 2], pen=None, symbol="o", symbolSize=3, symbolBrush=(78, 201, 176, 160), symbolPen=None
        )
        self._apply_1d_zoom_limits(p_2d, data_arr[:, 0], [np.array([-y_lim, y_lim])])
        p_2d.setYRange(-y_lim, y_lim, padding=0)

        p_x = pg.PlotWidget(viewBox=BoundedViewBox())
        p_x.getViewBox().setDefaultPadding(0.0)
        p_x.setTitle(title_x)
        p_x.showGrid(x=True, y=True, alpha=0.3)
        p_x.getAxis("left").setWidth(62)
        p_x.plot(t_arr, data_arr[:, 0], pen=pg.mkPen(x_color, width=1.5), antialias=False)
        self._apply_1d_zoom_limits(p_x, t_arr, [data_arr[:, 0]])

        p_yz = pg.PlotWidget(viewBox=BoundedViewBox())
        p_yz.getViewBox().setDefaultPadding(0.0)
        p_yz.setTitle(title_yz)
        p_yz.showGrid(x=True, y=True, alpha=0.3)
        p_yz.getAxis("left").setWidth(62)
        p_yz.setXLink(p_x)
        p_yz.plot(t_arr, data_arr[:, 1], pen=pg.mkPen("#f44747", width=1.5), antialias=False)
        p_yz.plot(t_arr, data_arr[:, 2], pen=pg.mkPen("#c586c0", width=1.5), antialias=False)
        self._apply_1d_zoom_limits(p_yz, t_arr, [np.array([-y_lim, y_lim])])
        p_yz.setYRange(-y_lim, y_lim, padding=0)

        col_splitter.addWidget(p_2d)
        col_splitter.addWidget(p_x)
        col_splitter.addWidget(p_yz)
        col_splitter.setStretchFactor(0, 1)
        col_splitter.setStretchFactor(1, 1)
        col_splitter.setStretchFactor(2, 1)
        col_splitter.setSizes([240, 240, 240])
        return col_splitter

    def display_calibration_plots(
        self, step1_data: np.ndarray, corrected_data: np.ndarray = None, mask: np.ndarray = None
    ) -> None:
        self._clear_graphs_layout()

        max_val_y = float(np.max(np.abs(step1_data[:, 1:3]))) if len(step1_data) > 0 else 1.0
        if corrected_data is not None and len(corrected_data) > 0:
            max_val_y = max(max_val_y, float(np.max(np.abs(corrected_data[:, 1:3]))))
        rounded_limit_y = float(max(1, int(np.ceil(max_val_y / 1000.0) * 1000.0)))

        self.compare_splitter = self._make_splitter(QtCore.Qt.Orientation.Horizontal, handle_width=6, collapsible=True)
        self.graphs_layout.addWidget(self.compare_splitter)

        t_vector = np.arange(len(step1_data), dtype=float)
        col_before = self._build_column_plots(
            data_arr=step1_data,
            t_arr=t_vector,
            title_2d=self.lp["2d_before"],
            title_x=self.lp["time_x_before"],
            title_yz=self.lp["time_yz_before"],
            x_color="#569cd6",
            y_lim=rounded_limit_y,
        )
        self.compare_splitter.addWidget(col_before)

        if corrected_data is not None:
            t_after = t_vector[mask] if mask is not None else np.arange(len(corrected_data), dtype=float)
            col_after = self._build_column_plots(
                data_arr=corrected_data,
                t_arr=t_after,
                title_2d=self.lp["2d_after"],
                title_x=self.lp["time_x_after"],
                title_yz=self.lp["time_yz_after"],
                x_color="#4ec9b0",
                y_lim=rounded_limit_y,
            )
            self.compare_splitter.addWidget(col_after)

            col_before.splitterMoved.connect(
                lambda pos, idx: col_after.setSizes(col_before.sizes())
            )
            col_after.splitterMoved.connect(
                lambda pos, idx: col_before.setSizes(col_after.sizes())
            )

            total_w = max(self.compare_splitter.width(), 1000)
            self.compare_splitter.setSizes([total_w // 2, total_w // 2])

    def append_log(self, text: str) -> None:
        self.log_output.append(f"ℹ️ {text}")
        sb = self.log_output.verticalScrollBar()
        if sb:
            sb.setValue(sb.maximum())
        self.log_output.repaint()
        QApplication.processEvents()

    def append_error(self, text: str) -> None:
        self.log_output.append(f'<span style="color:#ff4d4d; font-weight:bold;">⚠️ {text}</span>')
        sb = self.log_output.verticalScrollBar()
        if sb:
            sb.setValue(sb.maximum())
        self.log_output.repaint()
        QApplication.processEvents()

    def show_finish1_btn(self, visible: bool = True) -> None:
        if hasattr(self, "btn_finish1") and self.btn_finish1:
            self.btn_finish1.setVisible(visible)

    def _clear_btn_box(self) -> None:
        for layout in (self.btn_box, self.bottom_btn_box):
            for i in reversed(range(layout.count())):
                w = layout.itemAt(i).widget()
                if w:
                    w.setParent(None)
                    w.deleteLater()

    def _clear_graphs_layout(self) -> None:
        self._left_edge_label = None
        self._right_edge_label = None
        self.compare_splitter = None
        for i in reversed(range(self.graphs_layout.count())):
            w = self.graphs_layout.itemAt(i).widget()
            if w:
                w.setParent(None)
                w.deleteLater()

    def _on_region_changed(self) -> None:
        if self.region:
            min_x, max_x = self.region.getRegion()
            new_range = (int(max(0, min_x)), int(max_x))
            if new_range != self.selected_range:
                self.selected_range = new_range
                self._refresh_range_card_text()

    def _center_window(self) -> None:
        app = QApplication.instance()
        screen = app.primaryScreen().geometry() if app else None
        if screen:
            self.move((screen.width() - self.width()) // 2, (screen.height() - self.height()) // 2)

    def closeEvent(self, event) -> None:
        self.on_gyro_fix_callback = None
        self.on_unapply_callback = None
        self.on_load_matrix_callback = None
        self.on_finish_step1_callback = None
        self.on_execute_callback = None
        self.on_save_callback = None
        self.on_back_callback = None

        self._left_edge_label = None
        self._right_edge_label = None
        self.compare_splitter = None

        if self.p_gyro:
            self.p_gyro.clear()
            self.p_gyro = None
        self.region = None

        pg.setConfigOption("background", self._old_bg)
        pg.setConfigOption("foreground", self._old_fg)
        pg.setConfigOptions(antialias=self._old_aa)

        super().closeEvent(event)
